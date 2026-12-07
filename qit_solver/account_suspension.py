"""Hesap askısı (K2, #366): yöneticinin tuttuğu askı listesi.

``QIT_SUSPENDED_USERS_FILE`` bir dosya yolunu gösterir (pilot: ``/etc/qit/suspended_users``, ``root:qit 0640``).
Dosyada satır başına bir kullanıcı adı (``^[a-z0-9._-]{1,64}$``) bulunur; boş satır ve ``#`` ile başlayan satır
yok sayılır. Kimlik modu ``proxy`` iken listedeki kullanıcının tüm ``/v1`` istekleri reddedilir.

* Değişken tanımsız veya boş: askı özelliği kapalıdır (``load`` ``None`` döndürür).
* Değişken tanımlı ama dosya yok, okunamıyor, düzenli dosya değil, çok büyük veya geçersiz satır içeriyor:
  ``SuspensionConfigError`` (çağıran fail-closed davranır; askıdaki bir kullanıcı yazım hatasıyla içeri girmez).
* Dosya her istekte ``stat`` edilir; içerik yalnız (inode, mtime, boyut) değişince yeniden okunur. Yönetim aracı
  dosyayı atomik olarak (geçici dosya + ``mv``) değiştirir.

Hata iletileri dosya içeriğini veya kullanıcı adını taşımaz.
"""
from __future__ import annotations

import os
import re
import stat
import threading
from typing import Callable

SUSPENDED_USERS_ENV = "QIT_SUSPENDED_USERS_FILE"
MAX_FILE_BYTES = 64 * 1024
_USER_PATTERN = re.compile(r"[a-z0-9._-]{1,64}")


class SuspensionConfigError(Exception):
    """Askı listesi tanımlı ama kullanılamıyor; ileti yalnız nedenin kısa etiketidir."""


def configured_path() -> str | None:
    path = os.getenv(SUSPENDED_USERS_ENV, "").strip()
    return path or None


def parse(text: str) -> frozenset[str]:
    users = set()
    for line in text.splitlines():
        entry = line.strip()
        if not entry or entry.startswith("#"):
            continue
        if not _USER_PATTERN.fullmatch(entry):
            raise SuspensionConfigError("invalid_line")
        users.add(entry)
    return frozenset(users)


class SuspensionList:
    """Süreç içi önbellekli askı listesi; iş parçacığı güvenli."""

    def __init__(self, on_added: Callable[[frozenset[str]], None] | None = None) -> None:
        self._lock = threading.Lock()
        self._signature: tuple | None = None
        self._users: frozenset[str] = frozenset()
        # Listeye yeni giren adlarla (ilk okumada tüm liste) bir kez çağrılır; API bellekteki kayıtları siler.
        self.on_added = on_added

    def load(self) -> frozenset[str] | None:
        """Askıdaki kullanıcılar; özellik kapalıysa ``None``."""
        path = configured_path()
        if path is None:
            return None
        try:
            info = os.stat(path)
        except OSError as exc:
            raise SuspensionConfigError("unreadable") from exc
        if not stat.S_ISREG(info.st_mode):
            raise SuspensionConfigError("not_regular_file")
        if info.st_size > MAX_FILE_BYTES:
            raise SuspensionConfigError("too_large")
        signature = (path, info.st_dev, info.st_ino, info.st_mtime_ns, info.st_size)
        with self._lock:
            if signature == self._signature:
                return self._users
            try:
                with open(path, "rb") as handle:
                    raw = handle.read(MAX_FILE_BYTES + 1)
            except OSError as exc:
                raise SuspensionConfigError("unreadable") from exc
            if len(raw) > MAX_FILE_BYTES:
                raise SuspensionConfigError("too_large")
            try:
                users = parse(raw.decode("utf-8"))
            except UnicodeDecodeError as exc:
                raise SuspensionConfigError("invalid_line") from exc
            added = users - self._users if self._signature is not None else users
            self._users, self._signature = users, signature
        if added and self.on_added is not None:
            self.on_added(added)
        return users

    def healthy(self) -> bool | None:
        """/ready için: özellik kapalıysa ``None``, aksi halde liste kullanılabilir mi."""
        try:
            return None if self.load() is None else True
        except SuspensionConfigError:
            return False


suspensions = SuspensionList()
