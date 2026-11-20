"""P6/S5/S2-o (S2O-05): Çevrimdışı / soketsiz sentetik `jeepney` API ve tel mesaj uyumluluk testleri.

Bu test paketi:
- `autouse=True` koruyucu fixture ile `socket.socket`, `socket.create_connection`,
  `socket.socketpair`, `os.open`, `os.fstat`, `os.pread`, `os.close`, `os.kill`,
  `os.killpg`, `select.poll`, `subprocess` ve `urllib` çağrılarını kesin olarak engeller.
- Gerçek D-Bus oturum veriyolu bağlantısı, `systemd` servisi, OS sinyali veya çözücü
  çalıştırmaz (`NO_REAL_RUN / REAL_OS_UNVERIFIED`).
- `JeepneySessionWireClient`'ın gerçek `jeepney` kütüphanesinin API imzaları,
  `Message.serialise()` / `Parser()` tel biçimi, `DBusConnection.send(...) -> None`
  seri eşleştirmesi, `receive(timeout=...)`, `HeaderFields`, `MessageType` ve eksik/uyumsuz
  bağımlılık fail-closed davranışı ile uyumlu olduğunu doğrular.
"""
from __future__ import annotations

import asyncio
from collections import deque
import importlib
import inspect
import itertools
import os
import select
import socket
import subprocess
import sys
from types import SimpleNamespace
from typing import Any, Callable, Deque, Dict, List, Optional, Sequence, Tuple, Union
import urllib.request

import pytest

from qit_solver.p6_s5_dual_channel_observer import (
    EVENT_JOB_REMOVED,
    EVENT_PROPERTIES_CHANGED,
    EVENT_UNIT_REMOVED,
    OUTCOME_CLEANUP_VERIFIED_MOCK,
    DualChannelCleanupObserver,
    DualChannelObserverBlockedError,
    DualChannelObserverConfig,
    DualChannelObserverConfigError,
    UnitOwnershipLock,
)
from qit_solver.p6_s5_linux_host_adapter import (
    POLLPRI_MASK,
    FdStatIdentity,
    LinuxHostAdapterConfig,
    LinuxHostDualChannelAdapter,
    LinuxHostSyscallOps,
    SingleOperationAuthorization,
)
from qit_solver.p6_s5_systemd_dbus_transport import (
    DBUS_PROPERTIES_INTERFACE,
    MSG_TYPE_ERROR,
    MSG_TYPE_SIGNAL,
    REASON_DBUS_DEPENDENCY_INCOMPATIBLE,
    REASON_DBUS_DEPENDENCY_MISSING,
    SYSTEMD_BUS_NAME,
    SYSTEMD_MANAGER_INTERFACE,
    SYSTEMD_MANAGER_PATH,
    SYSTEMD_SERVICE_INTERFACE,
    SYSTEMD_UNIT_INTERFACE,
    DbusTransportApproval,
    DbusWireMessage,
    JeepneySessionWireClient,
    OptInSystemdUserDbusTransport,
    SystemdUserDbusTransportConfig,
    systemd_unit_object_path,
)


@pytest.fixture(autouse=True)
def _block_real_sockets_os_and_subprocess(monkeypatch: pytest.MonkeyPatch) -> None:
    """Gerçek soket, OS FD/poll/sinyal, alt süreç ve ağ erişimini anında engeller."""

    def _forbid(name: str) -> Callable[..., Any]:
        def _inner(*args: Any, **kwargs: Any) -> Any:
            raise AssertionError(
                f"NO_REAL_RUN/S2O-05 İHLALİ: '{name}' çevrimdışı jeepney uyumluluk testinde engellendi."
            )

        return _inner

    monkeypatch.setattr(socket, "socket", _forbid("socket.socket"))
    monkeypatch.setattr(socket, "create_connection", _forbid("socket.create_connection"))
    if hasattr(socket, "socketpair"):
        monkeypatch.setattr(socket, "socketpair", _forbid("socket.socketpair"))
    monkeypatch.setattr(os, "open", _forbid("os.open"))
    monkeypatch.setattr(os, "fstat", _forbid("os.fstat"))
    monkeypatch.setattr(os, "pread", _forbid("os.pread"))
    monkeypatch.setattr(os, "close", _forbid("os.close"))
    monkeypatch.setattr(os, "kill", _forbid("os.kill"))
    if hasattr(os, "killpg"):
        monkeypatch.setattr(os, "killpg", _forbid("os.killpg"))
    if hasattr(select, "poll"):
        monkeypatch.setattr(select, "poll", _forbid("select.poll"))
    monkeypatch.setattr(subprocess, "Popen", _forbid("subprocess.Popen"))
    monkeypatch.setattr(subprocess, "run", _forbid("subprocess.run"))
    monkeypatch.setattr(urllib.request, "urlopen", _forbid("urllib.request.urlopen"))
    monkeypatch.setattr(asyncio, "create_subprocess_exec", _forbid("asyncio.create_subprocess_exec"))
    monkeypatch.setattr(asyncio, "create_subprocess_shell", _forbid("asyncio.create_subprocess_shell"))


def _sample_lock() -> UnitOwnershipLock:
    return UnitOwnershipLock(
        unit_name="qit-stage1-jeepney-compat-01.service",
        invocation_id="0123456789abcdef0123456789abcdef",
        control_group="/user.slice/user-1000.slice/user@1000.service/app.slice/qit-stage1-jeepney-compat-01.service",
        uid=1000,
        leader_pid=4242,
        leader_pgid=4242,
        leader_session_id=4242,
        leader_start_time_ticks=987654,
    )


class _MinimalFakeSyscalls(LinuxHostSyscallOps):
    def __init__(self, lock: UnitOwnershipLock) -> None:
        self.lock = lock
        self._mono = 100.0
        self._pread_calls = 0
        self._stat_calls = 0
        self.closed_fds: List[int] = []

    def open_readonly(self, path: str) -> int:
        return 42

    def fstat(self, fd: int) -> FdStatIdentity:
        return FdStatIdentity(st_dev=27, st_ino=555001)

    def pread(self, fd: int, size: int, offset: int) -> bytes:
        self._pread_calls += 1
        return b"populated 1\nfrozen 0\n" if self._pread_calls == 1 else b"populated 0\nfrozen 0\n"

    def poll_fd(self, fd: int, event_mask: int, timeout_ms: int) -> int:
        self._mono += 0.01
        return POLLPRI_MASK

    def close(self, fd: int) -> None:
        self.closed_fds.append(fd)

    def read_proc_stat(self, path: str, max_bytes: int) -> str:
        self._stat_calls += 1
        if self._stat_calls == 1:
            return (
                f"{self.lock.leader_pid} (sleep) S 1 {self.lock.leader_pgid} "
                f"{self.lock.leader_session_id} 0 -1 4194304 0 0 0 0 0 0 0 0 20 0 1 0 "
                f"{self.lock.leader_start_time_ticks} 0 0\n"
            )
        raise FileNotFoundError(path)

    def monotonic(self) -> float:
        self._mono += 0.01
        return self._mono


def _roundtrip_jeepney_message(ll_mod: Any, msg: Any, *, serial: int = 1) -> Any:
    """Sentetik `jeepney.low_level.Message` nesnesini gerçek D-Bus baytlarına serileştirip geri ayrıştırır."""
    raw_bytes = msg.serialise(serial=serial)
    parser = ll_mod.Parser()
    parser.add_data(raw_bytes)
    parsed = parser.get_next_message()
    assert parsed is not None
    return parsed


def _make_jeepney_signal(
    ll_mod: Any,
    *,
    path: str,
    interface: str,
    member: str,
    signature: str,
    body: Tuple[Any, ...],
    serial: int = 10,
) -> Any:
    header = ll_mod.Header(
        endianness=ll_mod.Endianness.little,
        message_type=ll_mod.MessageType.signal,
        flags=0,
        protocol_version=1,
        body_length=0,
        serial=serial,
        fields={
            ll_mod.HeaderFields.path: path,
            ll_mod.HeaderFields.interface: interface,
            ll_mod.HeaderFields.member: member,
            ll_mod.HeaderFields.signature: signature,
        },
    )
    return _roundtrip_jeepney_message(ll_mod, ll_mod.Message(header, body), serial=serial)


def _make_jeepney_method_return(
    ll_mod: Any,
    *,
    reply_serial: int,
    signature: str = "",
    body: Tuple[Any, ...] = (),
    serial: int = 100,
) -> Any:
    fields: Dict[Any, Any] = {ll_mod.HeaderFields.reply_serial: reply_serial}
    if signature:
        fields[ll_mod.HeaderFields.signature] = signature
    header = ll_mod.Header(
        endianness=ll_mod.Endianness.little,
        message_type=ll_mod.MessageType.method_return,
        flags=0,
        protocol_version=1,
        body_length=0,
        serial=serial,
        fields=fields,
    )
    return _roundtrip_jeepney_message(ll_mod, ll_mod.Message(header, body), serial=serial)


def _make_jeepney_error(
    ll_mod: Any,
    *,
    reply_serial: int,
    error_name: str,
    message_text: str = "mock error",
    serial: int = 200,
) -> Any:
    header = ll_mod.Header(
        endianness=ll_mod.Endianness.little,
        message_type=ll_mod.MessageType.error,
        flags=0,
        protocol_version=1,
        body_length=0,
        serial=serial,
        fields={
            ll_mod.HeaderFields.reply_serial: reply_serial,
            ll_mod.HeaderFields.error_name: error_name,
            ll_mod.HeaderFields.signature: "s",
        },
    )
    return _roundtrip_jeepney_message(ll_mod, ll_mod.Message(header, (message_text,)), serial=serial)


class _InMemoryJeepneyConnection:
    """Gerçek `jeepney.io.blocking.DBusConnection` sözleşmesini soketsiz taklit eden bellek-içi bağlantı.

    Önemli: Gerçek `jeepney 0.7.1` `DBusConnection.send(message, serial=None)` gibi:
    - `outgoing_serial = itertools.count(start=1)` sağlar.
    - `send(message, serial=None)` gerçek `message.serialise(serial=...)` + `Parser()` doğrulaması yapar
      ve **`None` döndürür** (S2O-05'te yakalanan `send() -> None` seri hatasının regresyon koruması).
    - `receive(*, timeout=None)` ayrıştırılmış gerçek `jeepney.low_level.Message` nesnesi döner veya
      kuyruk boşsa `TimeoutError` fırlatır.
    """

    def __init__(
        self,
        ll_mod: Any,
        *,
        on_send: Optional[Callable[[Any, int, "_InMemoryJeepneyConnection"], None]] = None,
        incoming: Sequence[Union[Any, Exception]] = (),
    ) -> None:
        self._ll = ll_mod
        self._on_send = on_send
        self.outgoing_serial = itertools.count(start=1)
        self.sent_messages: List[Tuple[int, Any]] = []
        self.incoming: Deque[Union[Any, Exception]] = deque(incoming)
        self.receive_timeouts: List[Optional[float]] = []
        self.closed = False

    def send(self, message: Any, serial: Optional[int] = None) -> None:
        used_serial = next(self.outgoing_serial) if serial is None else serial
        # Gerçek D-Bus tel serileştirmesi + geri ayrıştırma doğrulaması (soketsiz)
        parsed_out = _roundtrip_jeepney_message(self._ll, message, serial=used_serial)
        self.sent_messages.append((used_serial, parsed_out))
        if self._on_send is not None:
            self._on_send(parsed_out, used_serial, self)
        return None  # Gerçek jeepney DBusConnection.send dönüş davranışı

    def receive(self, *, timeout: Optional[float] = None) -> Any:
        self.receive_timeouts.append(timeout)
        if not self.incoming:
            raise TimeoutError("in-memory jeepney receive timeout")
        item = self.incoming.popleft()
        if isinstance(item, Exception):
            raise item
        return item

    def close(self) -> None:
        self.closed = True


def test_j01_module_import_isolation_and_offline_jeepney_no_socket() -> None:
    """J01 (S2O-05): Taşıyıcı importu jeepney yüklemez; jeepney offline importu soket açmaz."""
    # autouse fixture socket.socket'ı engellediği için herhangi bir bağlantı denemesi anında hata verir.
    # Önce JeepneySessionWireClient kurulumunun jeepney import etmediğini doğrula.
    client_default = JeepneySessionWireClient()
    assert client_default.is_connected() is False

    # Gerçek jeepney paketini çevrimdışı (soketsiz) içe aktar
    jeepney = pytest.importorskip("jeepney")
    ll_mod = importlib.import_module("jeepney.low_level")
    wrappers_mod = importlib.import_module("jeepney.wrappers")
    blocking_mod = importlib.import_module("jeepney.io.blocking")

    assert jeepney is not None
    assert ll_mod is not None
    assert wrappers_mod is not None
    assert blocking_mod is not None
    assert "jeepney" in sys.modules


def test_j02_jeepney_api_signatures_and_symbols_compatibility() -> None:
    """J02 (S2O-05): Kurulu jeepney sürümünün sembol ve imza uyumluluğu soketsiz doğrulanır."""
    pytest.importorskip("jeepney")
    blocking_mod = importlib.import_module("jeepney.io.blocking")
    ll_mod = importlib.import_module("jeepney.low_level")
    wrappers_mod = importlib.import_module("jeepney.wrappers")

    open_sig = inspect.signature(blocking_mod.open_dbus_connection)
    assert "bus" in open_sig.parameters
    assert "auth_timeout" in open_sig.parameters

    conn_cls = blocking_mod.DBusConnection
    send_sig = inspect.signature(conn_cls.send)
    assert "message" in send_sig.parameters
    assert "serial" in send_sig.parameters

    recv_sig = inspect.signature(conn_cls.receive)
    assert "timeout" in recv_sig.parameters
    assert callable(getattr(conn_cls, "close"))

    addr_sig = inspect.signature(wrappers_mod.DBusAddress)
    assert {"object_path", "bus_name", "interface"} <= set(addr_sig.parameters)

    call_sig = inspect.signature(wrappers_mod.new_method_call)
    assert {"remote_obj", "method", "signature", "body"} <= set(call_sig.parameters)

    for hf_name in ("path", "interface", "member", "error_name", "reply_serial"):
        assert hasattr(ll_mod.HeaderFields, hf_name)
    for mt_name in ("signal", "method_return", "error"):
        assert hasattr(ll_mod.MessageType, mt_name)


def test_j03_jeepney_wire_client_synthetic_serialization_and_serial_matching(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """J03 (S2O-05): JeepneySessionWireClient gerçek Message.serialise/Parser ve send()->None ile çalışır."""
    pytest.importorskip("jeepney")
    blocking_mod = importlib.import_module("jeepney.io.blocking")
    ll_mod = importlib.import_module("jeepney.low_level")

    lock = _sample_lock()
    unit_path = systemd_unit_object_path(lock.unit_name)
    inv_bytes = bytes.fromhex(lock.invocation_id)
    open_calls: List[Tuple[str, float]] = []

    def _on_send(parsed_out: Any, serial: int, conn: _InMemoryJeepneyConnection) -> None:
        member = parsed_out.header.fields.get(ll_mod.HeaderFields.member)
        if member == "StopUnit":
            # Önce araya giren senkron JobRemoved sinyali, ardından method_return
            conn.incoming.append(
                _make_jeepney_signal(
                    ll_mod,
                    path=SYSTEMD_MANAGER_PATH,
                    interface=SYSTEMD_MANAGER_INTERFACE,
                    member=EVENT_JOB_REMOVED,
                    signature="uoss",
                    body=(77, "/org/freedesktop/systemd1/job/77", lock.unit_name, "done"),
                    serial=500,
                )
            )
            conn.incoming.append(
                _make_jeepney_method_return(
                    ll_mod,
                    reply_serial=serial,
                    signature="o",
                    body=("/org/freedesktop/systemd1/job/77",),
                    serial=501,
                )
            )
        elif member == "FailCall":
            conn.incoming.append(
                _make_jeepney_error(
                    ll_mod,
                    reply_serial=serial,
                    error_name="org.freedesktop.systemd1.NoSuchUnit",
                    message_text="unit missing",
                    serial=502,
                )
            )

    fake_conn = _InMemoryJeepneyConnection(ll_mod, on_send=_on_send)

    def _fake_open_dbus_connection(*, bus: str = "SESSION", auth_timeout: float = 1.0) -> Any:
        open_calls.append((bus, auth_timeout))
        return fake_conn

    monkeypatch.setattr(blocking_mod, "open_dbus_connection", _fake_open_dbus_connection)

    client = JeepneySessionWireClient(allow_real_dbus_io=True)
    interleaved: List[DbusWireMessage] = []
    client.register_interleaved_signal_handler(interleaved.append)

    with pytest.raises(DualChannelObserverConfigError):
        client.connect(timeout_seconds=0.0)

    client.connect(timeout_seconds=1.25)
    assert client.is_connected() is True
    assert open_calls == [("SESSION", 1.25)]

    # 3a. StopUnit çağrısı: serial eşleşmesi + araya giren JobRemoved sinyali
    reply = client.call_method(
        destination=SYSTEMD_BUS_NAME,
        path=SYSTEMD_MANAGER_PATH,
        interface=SYSTEMD_MANAGER_INTERFACE,
        member="StopUnit",
        signature="ss",
        body=(lock.unit_name, "replace"),
        timeout_seconds=2.0,
    )
    assert reply == ("/org/freedesktop/systemd1/job/77",)
    assert len(interleaved) == 1
    assert interleaved[0].msg_type == MSG_TYPE_SIGNAL
    assert interleaved[0].member == EVENT_JOB_REMOVED
    assert interleaved[0].body == (77, "/org/freedesktop/systemd1/job/77", lock.unit_name, "done")

    # 3b. D-Bus MessageType.error -> RuntimeError
    with pytest.raises(RuntimeError, match="org.freedesktop.systemd1.NoSuchUnit"):
        client.call_method(
            destination=SYSTEMD_BUS_NAME,
            path=SYSTEMD_MANAGER_PATH,
            interface=SYSTEMD_MANAGER_INTERFACE,
            member="FailCall",
            timeout_seconds=1.0,
        )

    # 3c. receive(timeout=...) zaman aşımı -> call_method TimeoutError, recv_message None
    with pytest.raises(TimeoutError, match="DBUS_CALL_TIMEOUT"):
        client.call_method(
            destination=SYSTEMD_BUS_NAME,
            path=SYSTEMD_MANAGER_PATH,
            interface=SYSTEMD_MANAGER_INTERFACE,
            member="NoReplyCall",
            timeout_seconds=0.1,
        )
    assert client.recv_message(timeout_seconds=0.05) is None

    # 3d. recv_message: gerçek jeepney ile serileştirilmiş PropertiesChanged (ay InvocationID), UnitRemoved ve Error
    fake_conn.incoming.append(
        _make_jeepney_signal(
            ll_mod,
            path=unit_path,
            interface=DBUS_PROPERTIES_INTERFACE,
            member=EVENT_PROPERTIES_CHANGED,
            signature="sa{sv}as",
            body=(
                SYSTEMD_UNIT_INTERFACE,
                {
                    "ActiveState": ("s", "inactive"),
                    "SubState": ("s", "dead"),
                    "InvocationID": ("ay", inv_bytes),
                },
                [],
            ),
            serial=601,
        )
    )
    fake_conn.incoming.append(
        _make_jeepney_signal(
            ll_mod,
            path=SYSTEMD_MANAGER_PATH,
            interface=SYSTEMD_MANAGER_INTERFACE,
            member=EVENT_UNIT_REMOVED,
            signature="so",
            body=(lock.unit_name, unit_path),
            serial=602,
        )
    )
    fake_conn.incoming.append(
        _make_jeepney_error(
            ll_mod,
            reply_serial=999,
            error_name="org.freedesktop.DBus.Error.Disconnected",
            message_text="lost",
            serial=603,
        )
    )

    m_props = client.recv_message(timeout_seconds=0.1)
    assert m_props is not None
    assert m_props.msg_type == MSG_TYPE_SIGNAL
    assert m_props.member == EVENT_PROPERTIES_CHANGED
    assert m_props.body[0] == SYSTEMD_UNIT_INTERFACE
    assert m_props.body[1]["InvocationID"] == ("ay", inv_bytes)

    m_removed = client.recv_message(timeout_seconds=0.1)
    assert m_removed is not None
    assert m_removed.member == EVENT_UNIT_REMOVED
    assert m_removed.body == (lock.unit_name, unit_path)

    m_err = client.recv_message(timeout_seconds=0.1)
    assert m_err is not None
    assert m_err.msg_type == MSG_TYPE_ERROR
    assert m_err.error_name == "org.freedesktop.DBus.Error.Disconnected"

    client.close()
    assert client.is_connected() is False
    assert fake_conn.closed is True


def test_j04_end_to_end_offline_jeepney_transport_with_fragmented_props_and_getall_snapshot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """J04 (S2O-05 + S2O-06): Gerçek jeepney serileştirmesi + parçalı PropertiesChanged + GetAll snapshot."""
    pytest.importorskip("jeepney")
    blocking_mod = importlib.import_module("jeepney.io.blocking")
    ll_mod = importlib.import_module("jeepney.low_level")

    lock = _sample_lock()
    unit_path = systemd_unit_object_path(lock.unit_name)
    inv_bytes = bytes.fromhex(lock.invocation_id)
    syscalls = _MinimalFakeSyscalls(lock)

    def _on_send(parsed_out: Any, serial: int, conn: _InMemoryJeepneyConnection) -> None:
        member = parsed_out.header.fields.get(ll_mod.HeaderFields.member)
        if member in ("Subscribe", "AddMatch", "Ping", "Unsubscribe"):
            conn.incoming.append(_make_jeepney_method_return(ll_mod, reply_serial=serial, serial=serial + 1000))
        elif member == "StopUnit":
            # Senkron JobRemoved + ardından parçalı Unit/Service PropertiesChanged
            conn.incoming.append(
                _make_jeepney_signal(
                    ll_mod,
                    path=SYSTEMD_MANAGER_PATH,
                    interface=SYSTEMD_MANAGER_INTERFACE,
                    member=EVENT_JOB_REMOVED,
                    signature="uoss",
                    body=(77, "/org/freedesktop/systemd1/job/77", lock.unit_name, "done"),
                    serial=700,
                )
            )
            conn.incoming.append(
                _make_jeepney_method_return(
                    ll_mod,
                    reply_serial=serial,
                    signature="o",
                    body=("/org/freedesktop/systemd1/job/77",),
                    serial=701,
                )
            )
            conn.incoming.append(
                _make_jeepney_signal(
                    ll_mod,
                    path=unit_path,
                    interface=DBUS_PROPERTIES_INTERFACE,
                    member=EVENT_PROPERTIES_CHANGED,
                    signature="sa{sv}as",
                    body=(
                        SYSTEMD_UNIT_INTERFACE,
                        {"ActiveState": ("s", "inactive"), "SubState": ("s", "dead")},
                        [],
                    ),
                    serial=702,
                )
            )
            conn.incoming.append(
                _make_jeepney_signal(
                    ll_mod,
                    path=unit_path,
                    interface=DBUS_PROPERTIES_INTERFACE,
                    member=EVENT_PROPERTIES_CHANGED,
                    signature="sa{sv}as",
                    body=(SYSTEMD_SERVICE_INTERFACE, {"Result": ("s", "success")}, []),
                    serial=703,
                )
            )
        elif member == "GetAll":
            iface_arg = parsed_out.body[0]
            if iface_arg == SYSTEMD_UNIT_INTERFACE:
                conn.incoming.append(
                    _make_jeepney_method_return(
                        ll_mod,
                        reply_serial=serial,
                        signature="a{sv}",
                        body=(
                            {
                                "InvocationID": ("ay", inv_bytes),
                                "ActiveState": ("s", "inactive"),
                                "SubState": ("s", "dead"),
                            },
                        ),
                        serial=serial + 1000,
                    )
                )
            elif iface_arg == SYSTEMD_SERVICE_INTERFACE:
                conn.incoming.append(
                    _make_jeepney_method_return(
                        ll_mod,
                        reply_serial=serial,
                        signature="a{sv}",
                        body=({"Result": ("s", "success")},),
                        serial=serial + 1000,
                    )
                )
        elif member == "Get":
            conn.incoming.append(
                _make_jeepney_method_return(
                    ll_mod,
                    reply_serial=serial,
                    signature="v",
                    body=(("ay", inv_bytes),),
                    serial=serial + 1000,
                )
            )

    fake_conn = _InMemoryJeepneyConnection(ll_mod, on_send=_on_send)
    monkeypatch.setattr(
        blocking_mod,
        "open_dbus_connection",
        lambda *, bus="SESSION", auth_timeout=1.0: fake_conn,
    )

    auth = SingleOperationAuthorization.from_ownership_lock(
        lock, operation_id="op-jeepney-compat-01", operator_approved=True
    )
    approval = DbusTransportApproval.from_authorization(
        auth, approval_id="appr-jeepney-compat-01", dbus_transport_approved=True
    )
    transport = OptInSystemdUserDbusTransport(
        SystemdUserDbusTransportConfig(
            enabled=True,
            allow_real_dbus_io=True,
            authorization=auth,
            dbus_approval=approval,
        ),
        wire_client=None,  # Gerçek JeepneySessionWireClient yolu (soket monkeypatch ile kapalı)
        monotonic_fn=syscalls.monotonic,
    )
    adapter = LinuxHostDualChannelAdapter(
        LinuxHostAdapterConfig(enabled=True, allow_real_os_calls=False, authorization=auth),
        syscall_ops=syscalls,
        dbus_transport=transport,
    )
    report = DualChannelCleanupObserver(
        DualChannelObserverConfig(enabled=True),
        backend=adapter,
    ).observe_controlled_stop(lock)

    assert report.outcome == OUTCOME_CLEANUP_VERIFIED_MOCK
    assert report.buffered_job_removed_matched is True
    assert report.terminal_state_verified is True
    assert report.invocation_id_verified is True
    assert fake_conn.closed is True

    sent_members = [msg.header.fields.get(ll_mod.HeaderFields.member) for _, msg in fake_conn.sent_messages]
    assert sent_members[:5] == ["Subscribe", "AddMatch", "AddMatch", "AddMatch", "Ping"]
    assert "StopUnit" in sent_members
    assert sent_members.count("GetAll") == 2
    assert sent_members.count("Get") == 1
    assert sent_members[-1] == "Unsubscribe"


def test_j05_jeepney_missing_and_incompatible_dependency_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """J05 (S2O-05): Opsiyonel jeepney eksikse veya API uyumsuzsa fail-closed engellenir."""
    monkeypatch.setattr(
        importlib,
        "import_module",
        lambda name, package=None: (_ for _ in ()).throw(ModuleNotFoundError("jeepney missing")),
    )
    c1 = JeepneySessionWireClient(allow_real_dbus_io=True)
    with pytest.raises(DualChannelObserverBlockedError, match=REASON_DBUS_DEPENDENCY_MISSING):
        c1.connect(timeout_seconds=1.0)
    assert c1.is_connected() is False

    monkeypatch.setattr(
        importlib,
        "import_module",
        lambda name, package=None: SimpleNamespace(),
    )
    c2 = JeepneySessionWireClient(allow_real_dbus_io=True)
    with pytest.raises(DualChannelObserverBlockedError, match=REASON_DBUS_DEPENDENCY_INCOMPATIBLE):
        c2.connect(timeout_seconds=1.0)
    assert c2.is_connected() is False
