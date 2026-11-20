"""P6/S5/S2-o: Varsayılan olarak kapalı, ayrı onaylı opt-in `systemd --user` D-Bus taşıyıcısı (NO_REAL_RUN).

Bu modül, `qit_solver/p6_s5_linux_host_adapter.py` içindeki `SystemdDbusTransport` soyut
sözleşmesini gerçek `org.freedesktop.systemd1` oturum veriyolu (user-bus) protokolü için
uygular.

DEĞİŞTİRİLEMEZ GÜVENLİK VE KANIT SINIRLARI (PR #231 / #7025276287):
- Varsayılan durum kesinlikle kapalıdır (`enabled=False`, `allow_real_dbus_io=False`,
  `authorization=None`, `dbus_approval=None`).
- Aktivasyon için **ayrı D-Bus onay mekanizması** (`DbusTransportApproval(dbus_transport_approved=True)`)
  ile `SingleOperationAuthorization(operator_approved=True)` birlikte zorunludur ve iki kaydın
  `unit_name`, `invocation_id` ile `uid` alanları birebir eşleşmelidir.
- Gerçek oturum veriyolu I/O sürücüsü (`JeepneySessionWireClient`) ancak ek olarak
  `allow_real_dbus_io=True` verildiğinde ve çağrı anında tembel (lazy) yüklemeyle etkinleşir;
  modül içe aktarması hiçbir D-Bus kütüphanesini yüklemez ve soket açmaz.
- `systemd-run`, `os.kill`, `os.killpg`, `subprocess`, cgroup yazma veya solver çalıştırma
  bu modülde **yoktur ve yasaktır**.
- Saf mock testler `MOCK_ONLY_AGENT_REPORTED / CI_UNVERIFIED` kanıt sınıfındadır; gerçek
  Linux `systemd 249` host davranışı `REAL_OS_UNVERIFIED / STAGE1A_NOT_PASSED` olarak kalır.
- `512_MIB_UNCHANGED / 1152_BLOCKED / 108_RUN_NO_GO` sınırları korunur.
"""
from __future__ import annotations

import abc
from collections import deque
from dataclasses import dataclass
import importlib
import itertools
import math
import threading
import time
from typing import Any, Callable, Deque, Dict, List, Optional, Sequence, Tuple

from qit_solver.p6_s5_dual_channel_observer import (
    BLOCKED_CANDIDATE_1152_MIB,
    CANONICAL_PROBLEM_SHA256,
    DEFAULT_RLIMIT_AS_MIB,
    ENFORCEMENT_STATUS,
    EVENT_JOB_REMOVED,
    EVENT_PROPERTIES_CHANGED,
    EVENT_STREAM_ERROR,
    EVENT_TERMINAL_SNAPSHOT,
    EVENT_UNIT_REMOVED,
    EVIDENCE_PROVENANCE_MOCK,
    FEATURE_ENABLED_DEFAULT,
    REAL_HARD_KILL_CLEANUP_STATUS,
    REAL_OS_DUAL_CHANNEL_STATUS,
    REASON_FEATURE_DISABLED,
    STAGE1A_REAL_HOST_STATUS,
    DualChannelObserverBlockedError,
    DualChannelObserverConfigError,
)
from qit_solver.p6_s5_linux_host_adapter import (
    RawDbusSignal,
    RawDbusStopReply,
    SingleOperationAuthorization,
    SystemdDbusTransport,
    parse_systemd_job_path,
)

# =============================================================================
# Kanonik Sabitler ve D-Bus Protokol Tanımları
# =============================================================================

ALLOW_REAL_DBUS_IO_DEFAULT = False
DBUS_TRANSPORT_IMPLEMENTATION_STATUS = "OPT_IN_TRANSPORT_IMPLEMENTED_MOCK_ONLY"
REAL_DBUS_TRANSPORT_OS_STATUS = "REAL_OS_UNVERIFIED"
REASON_DBUS_DEPENDENCY_MISSING = "DBUS_DEPENDENCY_MISSING"
REASON_DBUS_DEPENDENCY_INCOMPATIBLE = "DBUS_DEPENDENCY_INCOMPATIBLE"

SYSTEMD_BUS_NAME = "org.freedesktop.systemd1"
SYSTEMD_MANAGER_PATH = "/org/freedesktop/systemd1"
SYSTEMD_MANAGER_INTERFACE = "org.freedesktop.systemd1.Manager"
SYSTEMD_UNIT_INTERFACE = "org.freedesktop.systemd1.Unit"
SYSTEMD_SERVICE_INTERFACE = "org.freedesktop.systemd1.Service"
SYSTEMD_UNIT_PATH_PREFIX = "/org/freedesktop/systemd1/unit/"

DBUS_DAEMON_BUS_NAME = "org.freedesktop.DBus"
DBUS_DAEMON_PATH = "/org/freedesktop/DBus"
DBUS_DAEMON_INTERFACE = "org.freedesktop.DBus"
DBUS_PROPERTIES_INTERFACE = "org.freedesktop.DBus.Properties"
DBUS_PEER_INTERFACE = "org.freedesktop.DBus.Peer"

MSG_TYPE_SIGNAL = "signal"
MSG_TYPE_METHOD_RETURN = "method_return"
MSG_TYPE_ERROR = "error"

ALLOWED_STOP_MODE = "replace"
DEFAULT_CONNECT_TIMEOUT_SECONDS = 2.0
DEFAULT_CALL_TIMEOUT_SECONDS = 5.0
DEFAULT_MAX_QUEUED_SIGNALS = 256
DEFAULT_MAX_PUMP_BATCH = 64


# =============================================================================
# Saf Protokol Yardımcıları (Escaping, Match Kuralları, Sinyal Ayrıştırma)
# =============================================================================

def _is_finite_mono(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value) and value >= 0.0


def systemd_unit_object_path(unit_name: str) -> str:
    """`systemd` birim adını kanonik D-Bus nesne yoluna (`/org/freedesktop/systemd1/unit/...`) dönüştürür.

    systemd D-Bus kaçış kuralı: `[A-Za-z0-9]` dışındaki her ASCII baytı `_xx`
    (küçük harfli iki basamaklı onaltılık) olarak kodlanır.
    """
    if not isinstance(unit_name, str) or not unit_name.strip():
        raise DualChannelObserverConfigError("unit_name boş olamaz.")
    encoded_parts: List[str] = []
    for raw_byte in unit_name.encode("utf-8"):
        ch = chr(raw_byte)
        if ("A" <= ch <= "Z") or ("a" <= ch <= "z") or ("0" <= ch <= "9"):
            encoded_parts.append(ch)
        else:
            encoded_parts.append(f"_{raw_byte:02x}")
    return f"{SYSTEMD_UNIT_PATH_PREFIX}{''.join(encoded_parts)}"


def build_systemd_match_rules(unit_name: str) -> Tuple[str, str, str]:
    """Hedef birim için `JobRemoved`, `UnitRemoved` ve `PropertiesChanged` D-Bus match kurallarını üretir."""
    unit_path = systemd_unit_object_path(unit_name)
    job_removed_rule = (
        f"type='signal',sender='{SYSTEMD_BUS_NAME}',"
        f"interface='{SYSTEMD_MANAGER_INTERFACE}',member='JobRemoved',"
        f"path='{SYSTEMD_MANAGER_PATH}'"
    )
    unit_removed_rule = (
        f"type='signal',sender='{SYSTEMD_BUS_NAME}',"
        f"interface='{SYSTEMD_MANAGER_INTERFACE}',member='UnitRemoved',"
        f"path='{SYSTEMD_MANAGER_PATH}'"
    )
    properties_changed_rule = (
        f"type='signal',sender='{SYSTEMD_BUS_NAME}',"
        f"interface='{DBUS_PROPERTIES_INTERFACE}',member='PropertiesChanged',"
        f"path='{unit_path}'"
    )
    return (job_removed_rule, unit_removed_rule, properties_changed_rule)


def unwrap_dbus_variant(value: Any) -> Any:
    """`jeepney` tarzı `(signature, payload)` D-Bus varyant sarmalayıcısını güvenli biçimde açar."""
    if (
        isinstance(value, tuple)
        and len(value) == 2
        and isinstance(value[0], str)
        and value[0] in ("s", "ay", "u", "i", "t", "x", "b", "o", "as")
    ):
        return value[1]
    return value


# =============================================================================
# Veri Sözleşmeleri (Ayrı Onay, Yapılandırma ve Tel Mesajı)
# =============================================================================

@dataclass(frozen=True)
class DbusTransportApproval:
    """Gerçek `systemd --user` D-Bus taşıyıcısı için ayrı ve açık yetkilendirme kaydı."""

    approval_id: str
    expected_unit_name: str
    expected_invocation_id: str
    expected_uid: int
    dbus_transport_approved: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.approval_id, str) or not self.approval_id.strip():
            raise DualChannelObserverConfigError("approval_id boş olamaz.")
        if (
            not isinstance(self.expected_unit_name, str)
            or not self.expected_unit_name.strip()
            or not self.expected_unit_name.endswith(".service")
        ):
            raise DualChannelObserverConfigError(
                f"expected_unit_name geçerli bir .service adı olmalıdır: {self.expected_unit_name!r}"
            )
        if (
            not isinstance(self.expected_invocation_id, str)
            or not self.expected_invocation_id.strip()
        ):
            raise DualChannelObserverConfigError("expected_invocation_id boş olamaz.")
        if (
            isinstance(self.expected_uid, bool)
            or not isinstance(self.expected_uid, int)
            or self.expected_uid < 0
        ):
            raise DualChannelObserverConfigError("expected_uid negatif olmayan tamsayı olmalıdır.")
        if not isinstance(self.dbus_transport_approved, bool):
            raise DualChannelObserverConfigError("dbus_transport_approved bool olmalıdır.")

    @classmethod
    def from_authorization(
        cls,
        auth: SingleOperationAuthorization,
        *,
        approval_id: str,
        dbus_transport_approved: bool = False,
    ) -> "DbusTransportApproval":
        return cls(
            approval_id=approval_id,
            expected_unit_name=auth.expected_unit_name,
            expected_invocation_id=auth.expected_invocation_id,
            expected_uid=auth.expected_uid,
            dbus_transport_approved=dbus_transport_approved,
        )


@dataclass(frozen=True)
class SystemdUserDbusTransportConfig:
    """Varsayılan olarak kapalı (`enabled=False`) opt-in `systemd --user` D-Bus taşıyıcı yapılandırması."""

    enabled: bool = FEATURE_ENABLED_DEFAULT
    allow_real_dbus_io: bool = ALLOW_REAL_DBUS_IO_DEFAULT
    authorization: Optional[SingleOperationAuthorization] = None
    dbus_approval: Optional[DbusTransportApproval] = None
    rlimit_as_mib: int = DEFAULT_RLIMIT_AS_MIB
    canonical_problem_sha256: str = CANONICAL_PROBLEM_SHA256
    connect_timeout_seconds: float = DEFAULT_CONNECT_TIMEOUT_SECONDS
    call_timeout_seconds: float = DEFAULT_CALL_TIMEOUT_SECONDS
    max_queued_signals: int = DEFAULT_MAX_QUEUED_SIGNALS
    max_pump_batch: int = DEFAULT_MAX_PUMP_BATCH

    def __post_init__(self) -> None:
        if not isinstance(self.enabled, bool):
            raise DualChannelObserverConfigError("enabled bir bool olmalıdır.")
        if not isinstance(self.allow_real_dbus_io, bool):
            raise DualChannelObserverConfigError("allow_real_dbus_io bir bool olmalıdır.")
        if self.authorization is not None and not isinstance(
            self.authorization, SingleOperationAuthorization
        ):
            raise DualChannelObserverConfigError(
                "authorization bir SingleOperationAuthorization veya None olmalıdır."
            )
        if self.dbus_approval is not None and not isinstance(
            self.dbus_approval, DbusTransportApproval
        ):
            raise DualChannelObserverConfigError(
                "dbus_approval bir DbusTransportApproval veya None olmalıdır."
            )
        if isinstance(self.rlimit_as_mib, bool) or not isinstance(self.rlimit_as_mib, int):
            raise DualChannelObserverConfigError("rlimit_as_mib tamsayı olmalıdır.")
        if self.rlimit_as_mib == BLOCKED_CANDIDATE_1152_MIB:
            raise DualChannelObserverConfigError(
                "1152_BLOCKED: 1152 MiB adayı kesin olarak engellidir; 512 MiB korunur."
            )
        if self.rlimit_as_mib != DEFAULT_RLIMIT_AS_MIB:
            raise DualChannelObserverConfigError(
                f"512_MIB_UNCHANGED: rlimit_as_mib yalnızca {DEFAULT_RLIMIT_AS_MIB} olabilir; "
                f"verilen: {self.rlimit_as_mib}"
            )
        if self.canonical_problem_sha256 != CANONICAL_PROBLEM_SHA256:
            raise DualChannelObserverConfigError(
                "Kanonik problem SHA-256 uyuşmuyor; dondurulmuş özet korunmalıdır."
            )
        for fname, max_val in (
            ("connect_timeout_seconds", 10.0),
            ("call_timeout_seconds", 30.0),
        ):
            val = getattr(self, fname)
            if (
                isinstance(val, bool)
                or not isinstance(val, (int, float))
                or not math.isfinite(val)
                or val <= 0.0
                or val > max_val
            ):
                raise DualChannelObserverConfigError(
                    f"{fname} (0, {max_val}] aralığında sonlu sayı olmalıdır: {val!r}"
                )
        for fname, upper in (("max_queued_signals", 4096), ("max_pump_batch", 512)):
            val = getattr(self, fname)
            if isinstance(val, bool) or not isinstance(val, int) or val <= 0 or val > upper:
                raise DualChannelObserverConfigError(
                    f"{fname} [1, {upper}] aralığında tamsayı olmalıdır: {val!r}"
                )


@dataclass(frozen=True)
class DbusWireMessage:
    """Düşük seviye D-Bus tel mesajı soyutlaması (sinyal / yanıt / hata)."""

    msg_type: str
    interface: Optional[str] = None
    member: Optional[str] = None
    path: Optional[str] = None
    body: Tuple[Any, ...] = ()
    error_name: Optional[str] = None
    observed_mono: Optional[float] = None


def decode_systemd_wire_signal(
    msg: DbusWireMessage,
    *,
    expected_unit_name: str,
    expected_unit_path: str,
    fallback_mono: float,
) -> Optional[RawDbusSignal]:
    """Düşük seviye D-Bus sinyalini `RawDbusSignal` kaydına çözer; eksik alan uydurmaz."""
    obs_mono = msg.observed_mono if msg.observed_mono is not None else fallback_mono

    if msg.msg_type == MSG_TYPE_ERROR:
        return RawDbusSignal(
            signal_name=EVENT_STREAM_ERROR,
            observed_mono=obs_mono,
            unit_name=expected_unit_name,
            error=msg.error_name or "DBUS_WIRE_ERROR",
        )

    if msg.msg_type != MSG_TYPE_SIGNAL:
        return None

    # 1. org.freedesktop.systemd1.Manager.JobRemoved (uoss)
    if (
        msg.interface == SYSTEMD_MANAGER_INTERFACE
        and msg.member == EVENT_JOB_REMOVED
        and msg.path == SYSTEMD_MANAGER_PATH
    ):
        if len(msg.body) < 4:
            return RawDbusSignal(
                signal_name=EVENT_STREAM_ERROR,
                observed_mono=obs_mono,
                unit_name=expected_unit_name,
                error="MALFORMED_JOB_REMOVED_BODY",
            )
        raw_job_id, raw_job_path, raw_unit_name, raw_result = msg.body[:4]
        job_id = (
            raw_job_id
            if not isinstance(raw_job_id, bool) and isinstance(raw_job_id, int)
            else None
        )
        job_path = raw_job_path if isinstance(raw_job_path, str) else None
        unit_name = raw_unit_name if isinstance(raw_unit_name, str) else ""
        job_result = raw_result if isinstance(raw_result, str) else None
        return RawDbusSignal(
            signal_name=EVENT_JOB_REMOVED,
            observed_mono=obs_mono,
            unit_name=unit_name,
            job_id=job_id,
            job_path=job_path,
            job_result=job_result,
        )

    # 2. org.freedesktop.systemd1.Manager.UnitRemoved (so)
    if (
        msg.interface == SYSTEMD_MANAGER_INTERFACE
        and msg.member == EVENT_UNIT_REMOVED
        and msg.path == SYSTEMD_MANAGER_PATH
    ):
        if len(msg.body) < 2:
            return RawDbusSignal(
                signal_name=EVENT_STREAM_ERROR,
                observed_mono=obs_mono,
                unit_name=expected_unit_name,
                error="MALFORMED_UNIT_REMOVED_BODY",
            )
        raw_unit_name = msg.body[0]
        unit_name = raw_unit_name if isinstance(raw_unit_name, str) else ""
        return RawDbusSignal(
            signal_name=EVENT_UNIT_REMOVED,
            observed_mono=obs_mono,
            unit_name=unit_name,
        )

    # 3. org.freedesktop.DBus.Properties.PropertiesChanged (sa{sv}as)
    if (
        msg.interface == DBUS_PROPERTIES_INTERFACE
        and msg.member == EVENT_PROPERTIES_CHANGED
        and msg.path == expected_unit_path
    ):
        if len(msg.body) < 3:
            return RawDbusSignal(
                signal_name=EVENT_STREAM_ERROR,
                observed_mono=obs_mono,
                unit_name=expected_unit_name,
                error="MALFORMED_PROPERTIES_CHANGED_BODY",
            )
        prop_iface, raw_changed, raw_invalidated = msg.body[:3]
        if prop_iface not in (SYSTEMD_UNIT_INTERFACE, SYSTEMD_SERVICE_INTERFACE):
            return None
        changed_dict: Dict[str, Any] = {}
        if isinstance(raw_changed, dict):
            for key, val in raw_changed.items():
                if isinstance(key, str):
                    changed_dict[key] = unwrap_dbus_variant(val)
        invalidated_tuple: Tuple[str, ...] = (
            tuple(str(item) for item in raw_invalidated)
            if isinstance(raw_invalidated, (list, tuple))
            else ()
        )
        return RawDbusSignal(
            signal_name=EVENT_PROPERTIES_CHANGED,
            observed_mono=obs_mono,
            unit_name=expected_unit_name,
            changed_properties=changed_dict,
            invalidated_properties=invalidated_tuple,
        )

    return None


# =============================================================================
# Enjekte Edilebilir Oturum Veriyolu Tel İstemcisi Soyutlaması
# =============================================================================

class DbusSessionWireClient(abc.ABC):
    """Düşük seviye `systemd --user` D-Bus oturum veriyolu istemci soyutlaması."""

    @abc.abstractmethod
    def register_interleaved_signal_handler(
        self, handler: Callable[[DbusWireMessage], None]
    ) -> None:
        """Metot çağrısı (`StopUnit` vb.) cevabı beklenirken araya giren sinyaller için geri çağrı kaydeder."""

    @abc.abstractmethod
    def connect(self, *, timeout_seconds: float) -> None:
        """Kullanıcı oturum veriyoluna (`SESSION`) bağlanır."""

    @abc.abstractmethod
    def call_method(
        self,
        *,
        destination: str,
        path: str,
        interface: str,
        member: str,
        signature: str = "",
        body: Tuple[Any, ...] = (),
        timeout_seconds: float = DEFAULT_CALL_TIMEOUT_SECONDS,
    ) -> Tuple[Any, ...]:
        """D-Bus metot çağrısı yapar ve yanıt gövdesini döndürür."""

    @abc.abstractmethod
    def recv_message(self, *, timeout_seconds: float) -> Optional[DbusWireMessage]:
        """Verilen süre içinde sıradaki D-Bus mesajını okur; zaman aşımında `None` döner."""

    @abc.abstractmethod
    def is_connected(self) -> bool:
        """Oturum veriyolu bağlantısının açık olup olmadığını döndürür."""

    @abc.abstractmethod
    def close(self) -> None:
        """Veriyolu bağlantısını idempotent biçimde kapatır."""


class JeepneySessionWireClient(DbusSessionWireClient):
    """Gerçek Linux `systemd --user` oturum veriyolu için varsayılan kapalı `jeepney` tel istemcisi.

    Not: Bu sınıfın kodda bulunması çalıştırma izni DEĞİLDİR. `allow_real_dbus_io=True`
    olmadan hiçbir metodu çalışmaz ve fail-closed `DualChannelObserverBlockedError` fırlatır.
    `jeepney` yalnızca `allow_real_dbus_io=True` ile `connect()` çağrıldığında tembel yüklenir.
    """

    def __init__(
        self,
        *,
        allow_real_dbus_io: bool = ALLOW_REAL_DBUS_IO_DEFAULT,
        monotonic_fn: Optional[Callable[[], float]] = None,
    ) -> None:
        if not isinstance(allow_real_dbus_io, bool):
            raise DualChannelObserverConfigError("allow_real_dbus_io bool olmalıdır.")
        self._allow_real_dbus_io = allow_real_dbus_io
        self._monotonic_fn: Callable[[], float] = (
            monotonic_fn if monotonic_fn is not None else time.monotonic
        )
        self._handler: Optional[Callable[[DbusWireMessage], None]] = None
        self._conn: Any = None
        self._jeepney_ll: Any = None
        self._jeepney_wrappers: Any = None
        self._connected: bool = False
        self._fallback_serial = itertools.count(start=1)

    def _guard(self, op: str) -> None:
        if not self._allow_real_dbus_io:
            raise DualChannelObserverBlockedError(
                f"NO_REAL_DBUS_IO: JeepneySessionWireClient.{op} engellendi "
                "(allow_real_dbus_io=False / NO_REAL_RUN)."
            )

    @staticmethod
    def _load_jeepney_modules() -> Tuple[Any, Any, Any]:
        """Opsiyonel `jeepney` modüllerini tembel yükler; eksik veya uyumsuzsa fail-closed engeller."""
        try:
            blocking_mod = importlib.import_module("jeepney.io.blocking")
            ll_mod = importlib.import_module("jeepney.low_level")
            wrappers_mod = importlib.import_module("jeepney.wrappers")
        except (ModuleNotFoundError, ImportError) as exc:
            raise DualChannelObserverBlockedError(
                f"{REASON_DBUS_DEPENDENCY_MISSING}: opsiyonel 'jeepney' paketi kurulu değil "
                f"veya yüklenemedi ({exc})."
            ) from exc

        try:
            open_fn = getattr(blocking_mod, "open_dbus_connection")
            hf = getattr(ll_mod, "HeaderFields")
            mt = getattr(ll_mod, "MessageType")
            addr_cls = getattr(wrappers_mod, "DBusAddress")
            call_fn = getattr(wrappers_mod, "new_method_call")
            for field_name in ("path", "interface", "member", "error_name", "reply_serial"):
                getattr(hf, field_name)
            for msg_name in ("signal", "method_return", "error"):
                getattr(mt, msg_name)
            if not (callable(open_fn) and callable(addr_cls) and callable(call_fn)):
                raise TypeError("jeepney çağrılabilir API simgeleri geçersiz")
        except (AttributeError, TypeError) as exc:
            raise DualChannelObserverBlockedError(
                f"{REASON_DBUS_DEPENDENCY_INCOMPATIBLE}: kurulu 'jeepney' API şekli "
                f"beklenen sözleşmeyle uyumlu değil ({exc})."
            ) from exc

        return blocking_mod, ll_mod, wrappers_mod

    def register_interleaved_signal_handler(
        self, handler: Callable[[DbusWireMessage], None]
    ) -> None:
        self._guard("register_interleaved_signal_handler")
        self._handler = handler

    def connect(self, *, timeout_seconds: float) -> None:
        self._guard("connect")
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not math.isfinite(timeout_seconds)
            or timeout_seconds <= 0.0
        ):
            raise DualChannelObserverConfigError(
                f"timeout_seconds pozitif sonlu sayı olmalıdır: {timeout_seconds!r}"
            )
        if self._connected and self._conn is not None:
            return
        blocking_mod, ll_mod, wrappers_mod = self._load_jeepney_modules()
        self._jeepney_ll = ll_mod
        self._jeepney_wrappers = wrappers_mod
        self._conn = blocking_mod.open_dbus_connection(
            bus="SESSION",
            auth_timeout=float(timeout_seconds),
        )
        self._connected = True

    def _to_wire_message(self, raw_msg: Any) -> DbusWireMessage:
        header = raw_msg.header
        fields = header.fields
        hf = self._jeepney_ll.HeaderFields
        mt = self._jeepney_ll.MessageType
        if header.message_type == mt.signal:
            mtype = MSG_TYPE_SIGNAL
        elif header.message_type == mt.method_return:
            mtype = MSG_TYPE_METHOD_RETURN
        else:
            mtype = MSG_TYPE_ERROR
        return DbusWireMessage(
            msg_type=mtype,
            interface=fields.get(hf.interface),
            member=fields.get(hf.member),
            path=fields.get(hf.path),
            body=tuple(raw_msg.body) if raw_msg.body is not None else (),
            error_name=fields.get(hf.error_name),
            observed_mono=self._monotonic_fn(),
        )

    def call_method(
        self,
        *,
        destination: str,
        path: str,
        interface: str,
        member: str,
        signature: str = "",
        body: Tuple[Any, ...] = (),
        timeout_seconds: float = DEFAULT_CALL_TIMEOUT_SECONDS,
    ) -> Tuple[Any, ...]:
        self._guard("call_method")
        if not self._connected or self._conn is None:
            raise ConnectionError("DBUS_NOT_CONNECTED")
        addr = self._jeepney_wrappers.DBusAddress(
            object_path=path,
            bus_name=destination,
            interface=interface,
        )
        msg = self._jeepney_wrappers.new_method_call(addr, member, signature or None, body)
        outgoing_serial = getattr(self._conn, "outgoing_serial", None)
        serial = (
            next(outgoing_serial)
            if outgoing_serial is not None
            else next(self._fallback_serial)
        )
        if isinstance(serial, bool) or not isinstance(serial, int) or serial <= 0:
            raise RuntimeError(f"INVALID_DBUS_SERIAL:{serial!r}")
        self._conn.send(msg, serial=serial)
        deadline = self._monotonic_fn() + max(0.0, timeout_seconds)
        mt = self._jeepney_ll.MessageType
        hf = self._jeepney_ll.HeaderFields

        while True:
            remaining = deadline - self._monotonic_fn()
            if remaining <= 0.0:
                raise TimeoutError(f"DBUS_CALL_TIMEOUT:{interface}.{member}")
            try:
                incoming = self._conn.receive(timeout=remaining)
            except TimeoutError as exc:
                raise TimeoutError(f"DBUS_CALL_TIMEOUT:{interface}.{member}") from exc
            mtype = incoming.header.message_type
            reply_serial = incoming.header.fields.get(hf.reply_serial)
            if mtype == mt.signal:
                if self._handler is not None:
                    self._handler(self._to_wire_message(incoming))
                continue
            if reply_serial == serial:
                if mtype == mt.error:
                    err_name = incoming.header.fields.get(hf.error_name, "DBUS_ERROR")
                    raise RuntimeError(f"{err_name}:{incoming.body!r}")
                if mtype == mt.method_return:
                    return tuple(incoming.body) if incoming.body is not None else ()
                raise RuntimeError(f"UNEXPECTED_DBUS_REPLY_TYPE:{mtype!r}")

    def recv_message(self, *, timeout_seconds: float) -> Optional[DbusWireMessage]:
        self._guard("recv_message")
        if not self._connected or self._conn is None:
            raise ConnectionError("DBUS_NOT_CONNECTED")
        try:
            incoming = self._conn.receive(timeout=max(0.0, timeout_seconds))
        except TimeoutError:
            return None
        return self._to_wire_message(incoming)

    def is_connected(self) -> bool:
        return self._connected and self._conn is not None

    def close(self) -> None:
        if not self._connected and self._conn is None:
            return
        self._connected = False
        conn = self._conn
        self._conn = None
        if conn is not None:
            conn.close()


# =============================================================================
# Opt-In Gerçek `systemd --user` D-Bus Taşıyıcısı
# =============================================================================

class OptInSystemdUserDbusTransport(SystemdDbusTransport):
    """`SystemdDbusTransport` sözleşmesini uygulayan varsayılan kapalı `systemd --user` taşıyıcısı.

    Güvenlik kapıları (tümü birlikte zorunlu):
    1. `config.enabled is True`
    2. `config.authorization` mevcut ve `operator_approved is True`
    3. `config.dbus_approval` mevcut ve `dbus_transport_approved is True`
    4. `authorization` ile `dbus_approval` (`unit_name`, `invocation_id`, `uid`) birebir eşleşir
    5. Gerçek `JeepneySessionWireClient` kullanılacaksa (`wire_client=None`) ek olarak
       `config.allow_real_dbus_io is True` zorunludur.
    """

    def __init__(
        self,
        config: Optional[SystemdUserDbusTransportConfig] = None,
        *,
        wire_client: Optional[DbusSessionWireClient] = None,
        monotonic_fn: Optional[Callable[[], float]] = None,
    ) -> None:
        self.config = config if config is not None else SystemdUserDbusTransportConfig()
        self._monotonic_fn: Callable[[], float] = (
            monotonic_fn if monotonic_fn is not None else time.monotonic
        )
        self._uses_real_wire_client = wire_client is None
        self._wire_client: DbusSessionWireClient = (
            wire_client
            if wire_client is not None
            else JeepneySessionWireClient(
                allow_real_dbus_io=self.config.allow_real_dbus_io,
                monotonic_fn=self._monotonic_fn,
            )
        )

        self._lock = threading.Lock()
        self._signal_callback: Optional[Callable[[RawDbusSignal], None]] = None
        self._pending_signals: Deque[RawDbusSignal] = deque(maxlen=self.config.max_queued_signals)
        self._subscribed: bool = False
        self._match_rules_installed: bool = False
        self._ready_barrier_passed: bool = False
        self._closed: bool = False
        self._expected_unit_path: Optional[str] = None
        self._unit_removed_seen: bool = False
        self._close_errors: List[str] = []

    @property
    def close_errors(self) -> Tuple[str, ...]:
        """Kapatma sırasında yakalanan hata kayıtları (denetim amaçlı)."""
        return tuple(self._close_errors)

    def _require_authorized(
        self,
        op: str,
        *,
        unit_name: Optional[str] = None,
        invocation_id: Optional[str] = None,
    ) -> Tuple[SingleOperationAuthorization, DbusTransportApproval]:
        if not self.config.enabled:
            raise DualChannelObserverBlockedError(
                f"{REASON_FEATURE_DISABLED}: OptInSystemdUserDbusTransport.{op} engellendi "
                "(enabled=False)."
            )
        auth = self.config.authorization
        if auth is None:
            raise DualChannelObserverBlockedError(
                f"MISSING_SINGLE_OPERATION_AUTHORIZATION: {op} için tekil operasyon "
                "yetkilendirmesi zorunludur."
            )
        if not auth.operator_approved:
            raise DualChannelObserverBlockedError(
                f"OPERATOR_APPROVAL_REQUIRED: {op} için operator_approved=True zorunludur."
            )
        approval = self.config.dbus_approval
        if approval is None:
            raise DualChannelObserverBlockedError(
                f"MISSING_DBUS_TRANSPORT_APPROVAL: {op} için ayrı DbusTransportApproval zorunludur."
            )
        if not approval.dbus_transport_approved:
            raise DualChannelObserverBlockedError(
                f"DBUS_TRANSPORT_APPROVAL_REQUIRED: {op} için dbus_transport_approved=True zorunludur."
            )
        if (
            approval.expected_unit_name != auth.expected_unit_name
            or approval.expected_invocation_id != auth.expected_invocation_id
            or approval.expected_uid != auth.expected_uid
        ):
            raise DualChannelObserverBlockedError(
                f"APPROVAL_AUTHORIZATION_MISMATCH: {op} için DbusTransportApproval ve "
                "SingleOperationAuthorization kimlikleri uyuşmuyor."
            )
        if self._uses_real_wire_client and not self.config.allow_real_dbus_io:
            raise DualChannelObserverBlockedError(
                f"NO_REAL_DBUS_IO: {op} gerçek D-Bus oturum veriyolu I/O için "
                "allow_real_dbus_io=True gerektirir."
            )
        if unit_name is not None and unit_name != auth.expected_unit_name:
            raise DualChannelObserverBlockedError(
                f"FOREIGN_UNIT_BLOCKED: yetkili birim {auth.expected_unit_name!r}, "
                f"istenen {unit_name!r}."
            )
        if invocation_id is not None and invocation_id != auth.expected_invocation_id:
            raise DualChannelObserverBlockedError(
                f"FOREIGN_INVOCATION_BLOCKED: yetkili InvocationID uyuşmuyor ({op})."
            )
        return auth, approval

    def _dispatch_wire_message(self, msg: DbusWireMessage, *, via_callback: bool) -> Optional[RawDbusSignal]:
        auth = self.config.authorization
        if auth is None:
            return None
        unit_path = self._expected_unit_path or systemd_unit_object_path(auth.expected_unit_name)
        fallback_mono = self._monotonic_fn()
        sig = decode_systemd_wire_signal(
            msg,
            expected_unit_name=auth.expected_unit_name,
            expected_unit_path=unit_path,
            fallback_mono=fallback_mono,
        )
        if sig is None:
            return None
        if sig.signal_name == EVENT_UNIT_REMOVED and sig.unit_name == auth.expected_unit_name:
            with self._lock:
                self._unit_removed_seen = True
        if via_callback:
            with self._lock:
                cb = self._signal_callback
            if cb is not None:
                cb(sig)
            else:
                with self._lock:
                    self._pending_signals.append(sig)
        return sig

    def _on_interleaved_wire_signal(self, msg: DbusWireMessage) -> None:
        """Metot cevabı (`StopUnit` vb.) beklenirken araya giren sinyali anında işler."""
        self._dispatch_wire_message(msg, via_callback=True)

    # -------------------------------------------------------------------------
    # SystemdDbusTransport Sözleşme Metotları
    # -------------------------------------------------------------------------

    def register_signal_callback(
        self, callback: Callable[[RawDbusSignal], None]
    ) -> None:
        self._require_authorized("register_signal_callback")
        if self._closed:
            raise DualChannelObserverBlockedError("DBUS_TRANSPORT_CLOSED")
        if not callable(callback):
            raise DualChannelObserverConfigError("callback çağrılabilir olmalıdır.")
        with self._lock:
            self._signal_callback = callback
            queued = list(self._pending_signals)
            self._pending_signals.clear()
        for sig in queued:
            callback(sig)

    def subscribe(self) -> None:
        auth, _ = self._require_authorized("subscribe")
        if self._closed:
            raise DualChannelObserverBlockedError("DBUS_TRANSPORT_CLOSED")
        self._expected_unit_path = systemd_unit_object_path(auth.expected_unit_name)
        self._wire_client.register_interleaved_signal_handler(self._on_interleaved_wire_signal)
        self._wire_client.connect(timeout_seconds=self.config.connect_timeout_seconds)
        self._wire_client.call_method(
            destination=SYSTEMD_BUS_NAME,
            path=SYSTEMD_MANAGER_PATH,
            interface=SYSTEMD_MANAGER_INTERFACE,
            member="Subscribe",
            signature="",
            body=(),
            timeout_seconds=self.config.call_timeout_seconds,
        )
        self._subscribed = True

    def install_match_rules(self, unit_name: str, invocation_id: str) -> None:
        self._require_authorized(
            "install_match_rules",
            unit_name=unit_name,
            invocation_id=invocation_id,
        )
        if self._closed:
            raise DualChannelObserverBlockedError("DBUS_TRANSPORT_CLOSED")
        if not self._subscribed or not self._wire_client.is_connected():
            raise RuntimeError("DBUS_SUBSCRIBE_REQUIRED_BEFORE_MATCH_RULES")

        self._expected_unit_path = systemd_unit_object_path(unit_name)
        rules = build_systemd_match_rules(unit_name)
        for rule in rules:
            self._wire_client.call_method(
                destination=DBUS_DAEMON_BUS_NAME,
                path=DBUS_DAEMON_PATH,
                interface=DBUS_DAEMON_INTERFACE,
                member="AddMatch",
                signature="s",
                body=(rule,),
                timeout_seconds=self.config.call_timeout_seconds,
            )
        self._match_rules_installed = True

        # READY bariyeri senkronizasyonu: systemd1 manager ile gidiş-dönüş Ping doğrulaması
        self._wire_client.call_method(
            destination=SYSTEMD_BUS_NAME,
            path=SYSTEMD_MANAGER_PATH,
            interface=DBUS_PEER_INTERFACE,
            member="Ping",
            signature="",
            body=(),
            timeout_seconds=self.config.call_timeout_seconds,
        )
        self._ready_barrier_passed = True

    def is_listener_ready(self) -> bool:
        self._require_authorized("is_listener_ready")
        with self._lock:
            has_cb = self._signal_callback is not None
        return (
            not self._closed
            and self._wire_client.is_connected()
            and self._subscribed
            and self._match_rules_installed
            and self._ready_barrier_passed
            and has_cb
        )

    def stop_unit(self, unit_name: str, mode: str = ALLOWED_STOP_MODE) -> RawDbusStopReply:
        self._require_authorized("stop_unit", unit_name=unit_name)
        if self._closed:
            return RawDbusStopReply(ok=False, error="DBUS_TRANSPORT_CLOSED")
        if mode != ALLOWED_STOP_MODE:
            return RawDbusStopReply(ok=False, error=f"UNSUPPORTED_STOP_MODE:{mode!r}")
        if not self.is_listener_ready():
            return RawDbusStopReply(ok=False, error="OBSERVER_NOT_READY")

        try:
            reply_body = self._wire_client.call_method(
                destination=SYSTEMD_BUS_NAME,
                path=SYSTEMD_MANAGER_PATH,
                interface=SYSTEMD_MANAGER_INTERFACE,
                member="StopUnit",
                signature="ss",
                body=(unit_name, mode),
                timeout_seconds=self.config.call_timeout_seconds,
            )
        except Exception as exc:
            return RawDbusStopReply(ok=False, error=f"{type(exc).__name__}:{exc}")

        if not reply_body or not isinstance(reply_body[0], str):
            return RawDbusStopReply(ok=False, error="INVALID_STOP_UNIT_REPLY_BODY")

        job_path = reply_body[0].strip()
        job_id = parse_systemd_job_path(job_path)
        if job_id is None:
            return RawDbusStopReply(ok=False, job_path=job_path, error="INVALID_STOP_JOB_PATH")

        return RawDbusStopReply(ok=True, job_id=job_id, job_path=job_path, error=None)

    def pump_events(self, timeout_seconds: float) -> Sequence[RawDbusSignal]:
        self._require_authorized("pump_events")
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not math.isfinite(timeout_seconds)
            or timeout_seconds < 0.0
        ):
            raise DualChannelObserverConfigError(
                f"timeout_seconds negatif olmayan sonlu sayı olmalıdır: {timeout_seconds!r}"
            )
        if self._closed or not self._wire_client.is_connected():
            return (
                RawDbusSignal(
                    signal_name=EVENT_STREAM_ERROR,
                    observed_mono=self._monotonic_fn(),
                    unit_name=(
                        self.config.authorization.expected_unit_name
                        if self.config.authorization is not None
                        else ""
                    ),
                    error="DBUS_NOT_CONNECTED",
                ),
            )

        collected: List[RawDbusSignal] = []
        with self._lock:
            while self._pending_signals:
                collected.append(self._pending_signals.popleft())

        start_mono = self._monotonic_fn()
        if not _is_finite_mono(start_mono):
            collected.append(
                RawDbusSignal(
                    signal_name=EVENT_STREAM_ERROR,
                    observed_mono=start_mono,
                    unit_name=(
                        self.config.authorization.expected_unit_name
                        if self.config.authorization is not None
                        else ""
                    ),
                    error="INVALID_CLOCK_MONOTONIC",
                )
            )
            return tuple(collected)

        deadline = start_mono + timeout_seconds
        first_read = True

        for _ in range(self.config.max_pump_batch):
            now = self._monotonic_fn()
            if not _is_finite_mono(now):
                collected.append(
                    RawDbusSignal(
                        signal_name=EVENT_STREAM_ERROR,
                        observed_mono=now,
                        unit_name=(
                            self.config.authorization.expected_unit_name
                            if self.config.authorization is not None
                            else ""
                        ),
                        error="INVALID_CLOCK_MONOTONIC",
                    )
                )
                break

            remaining = max(0.0, deadline - now)
            if timeout_seconds > 0.0 and not first_read and remaining <= 0.0:
                break
            first_read = False

            try:
                wire_msg = self._wire_client.recv_message(timeout_seconds=remaining)
            except Exception as exc:
                collected.append(
                    RawDbusSignal(
                        signal_name=EVENT_STREAM_ERROR,
                        observed_mono=self._monotonic_fn(),
                        unit_name=(
                            self.config.authorization.expected_unit_name
                            if self.config.authorization is not None
                            else ""
                        ),
                        error=f"{type(exc).__name__}:{exc}",
                    )
                )
                break

            if wire_msg is None:
                break

            sig = self._dispatch_wire_message(wire_msg, via_callback=False)
            if sig is not None:
                collected.append(sig)
                if sig.signal_name == EVENT_STREAM_ERROR:
                    break

        return tuple(collected)

    def read_terminal_snapshot(
        self,
        unit_name: str,
        invocation_id: str,
        *,
        timeout_seconds: Optional[float] = None,
    ) -> Optional[RawDbusSignal]:
        """S2O-06: `UnitRemoved` öncesinde kimliği (`InvocationID` ön+son) doğrulanmış `GetAll` snapshot okur.

        Sıra:
        1. `org.freedesktop.DBus.Properties.GetAll("org.freedesktop.systemd1.Unit")`
           -> `InvocationID`, `ActiveState`, `SubState`
        2. `org.freedesktop.DBus.Properties.GetAll("org.freedesktop.systemd1.Service")`
           -> `Result`
        3. `org.freedesktop.DBus.Properties.Get("org.freedesktop.systemd1.Unit", "InvocationID")`
           -> iki arayüz okuması arasında birim yaşam döngüsü değişmediğinin kanıtı (`InvocationIDPost`)

        `UnitRemoved` öncesinde veya sırasında geldiyse ya da herhangi bir D-Bus hatası
        (`NoSuchUnit`, zaman aşımı vb.) / eksik yanıt oluştuysa `None` döner (fail-closed).
        """
        self._require_authorized(
            "read_terminal_snapshot",
            unit_name=unit_name,
            invocation_id=invocation_id,
        )
        if (
            self._closed
            or not self._wire_client.is_connected()
            or not self._ready_barrier_passed
        ):
            return None
        with self._lock:
            if self._unit_removed_seen:
                return None

        budget = self.config.call_timeout_seconds
        if timeout_seconds is not None:
            if (
                isinstance(timeout_seconds, bool)
                or not isinstance(timeout_seconds, (int, float))
                or not math.isfinite(timeout_seconds)
                or timeout_seconds <= 0.0
            ):
                return None
            budget = min(budget, float(timeout_seconds))

        start_mono = self._monotonic_fn()
        if not _is_finite_mono(start_mono):
            return None
        deadline = start_mono + budget
        unit_path = self._expected_unit_path or systemd_unit_object_path(unit_name)

        def _rem() -> float:
            now = self._monotonic_fn()
            if not _is_finite_mono(now):
                return 0.0
            return max(0.0, deadline - now)

        try:
            rem1 = _rem()
            if rem1 <= 0.0:
                return None
            unit_reply = self._wire_client.call_method(
                destination=SYSTEMD_BUS_NAME,
                path=unit_path,
                interface=DBUS_PROPERTIES_INTERFACE,
                member="GetAll",
                signature="s",
                body=(SYSTEMD_UNIT_INTERFACE,),
                timeout_seconds=rem1,
            )
            with self._lock:
                if self._unit_removed_seen:
                    return None
            if not unit_reply or not isinstance(unit_reply[0], dict):
                return None
            unit_props = unit_reply[0]

            rem2 = _rem()
            if rem2 <= 0.0:
                return None
            service_reply = self._wire_client.call_method(
                destination=SYSTEMD_BUS_NAME,
                path=unit_path,
                interface=DBUS_PROPERTIES_INTERFACE,
                member="GetAll",
                signature="s",
                body=(SYSTEMD_SERVICE_INTERFACE,),
                timeout_seconds=rem2,
            )
            with self._lock:
                if self._unit_removed_seen:
                    return None
            if not service_reply or not isinstance(service_reply[0], dict):
                return None
            service_props = service_reply[0]

            rem3 = _rem()
            if rem3 <= 0.0:
                return None
            post_inv_reply = self._wire_client.call_method(
                destination=SYSTEMD_BUS_NAME,
                path=unit_path,
                interface=DBUS_PROPERTIES_INTERFACE,
                member="Get",
                signature="ss",
                body=(SYSTEMD_UNIT_INTERFACE, "InvocationID"),
                timeout_seconds=rem3,
            )
            with self._lock:
                if self._unit_removed_seen:
                    return None
            if not post_inv_reply:
                return None
        except Exception:
            return None

        changed_props: Dict[str, Any] = {}
        if "InvocationID" in unit_props:
            changed_props["InvocationID"] = unwrap_dbus_variant(unit_props["InvocationID"])
        if "ActiveState" in unit_props:
            changed_props["ActiveState"] = unwrap_dbus_variant(unit_props["ActiveState"])
        if "SubState" in unit_props:
            changed_props["SubState"] = unwrap_dbus_variant(unit_props["SubState"])
        if "Result" in service_props:
            changed_props["Result"] = unwrap_dbus_variant(service_props["Result"])
        changed_props["InvocationIDPost"] = unwrap_dbus_variant(post_inv_reply[0])

        obs_mono = self._monotonic_fn()
        if not _is_finite_mono(obs_mono):
            return None

        return RawDbusSignal(
            signal_name=EVENT_TERMINAL_SNAPSHOT,
            observed_mono=obs_mono,
            unit_name=unit_name,
            changed_properties=changed_props,
        )

    def close(self) -> None:
        if self._closed:
            return
        if not self._subscribed and not self._wire_client.is_connected():
            self._require_authorized("close")

        self._closed = True
        self._ready_barrier_passed = False
        self._match_rules_installed = False

        if self._subscribed and self._wire_client.is_connected():
            self._subscribed = False
            try:
                self._wire_client.call_method(
                    destination=SYSTEMD_BUS_NAME,
                    path=SYSTEMD_MANAGER_PATH,
                    interface=SYSTEMD_MANAGER_INTERFACE,
                    member="Unsubscribe",
                    signature="",
                    body=(),
                    timeout_seconds=min(1.0, self.config.call_timeout_seconds),
                )
            except Exception as exc:
                self._close_errors.append(f"unsubscribe:{type(exc).__name__}:{exc}")
        else:
            self._subscribed = False

        try:
            self._wire_client.close()
        except Exception as exc:
            self._close_errors.append(f"wire_close:{type(exc).__name__}:{exc}")


def build_dbus_transport_boundary_summary() -> Dict[str, Any]:
    """Opt-in `systemd --user` D-Bus taşıyıcısının kanıt sınırlarını dürüstçe özetler."""
    return {
        "transport_status": DBUS_TRANSPORT_IMPLEMENTATION_STATUS,
        "real_os_dbus_status": REAL_DBUS_TRANSPORT_OS_STATUS,
        "feature_enabled_by_default": FEATURE_ENABLED_DEFAULT,
        "allow_real_dbus_io_by_default": ALLOW_REAL_DBUS_IO_DEFAULT,
        "separate_approval_required": True,
        "configured_rlimit_as_mib": DEFAULT_RLIMIT_AS_MIB,
        "blocked_candidate_mib": BLOCKED_CANDIDATE_1152_MIB,
        "canonical_problem_sha256": CANONICAL_PROBLEM_SHA256,
        "real_os_dual_channel_status": REAL_OS_DUAL_CHANNEL_STATUS,
        "stage1a_real_host_status": STAGE1A_REAL_HOST_STATUS,
        "real_hard_kill_cleanup_status": REAL_HARD_KILL_CLEANUP_STATUS,
        "enforcement_status": ENFORCEMENT_STATUS,
        "evidence_provenance": EVIDENCE_PROVENANCE_MOCK,
        "gates_kept_closed": (
            "REAL_OS_UNVERIFIED",
            "NO_REAL_RUN",
            "NO_REAL_DBUS_IO",
            "NO_SYSTEMD_RUN",
            "NO_OS_SIGNAL",
            "NO_STAGE_1B",
            "NO_REAL_SOLVER",
            "512_MIB_UNCHANGED",
            "1152_BLOCKED",
            "108_RUN_NO_GO",
            "NEW_HUMAN_APPROVAL_REQUIRED",
        ),
    }
