"""Process-local, single-worker ownership and immutable canonical snapshots."""
from __future__ import annotations

import hashlib
import json
import secrets
import threading
import time
from collections import OrderedDict


class SnapshotError(Exception):
    def __init__(self, code: str, status: int = 409):
        self.code, self.status = code, status


def canonical_bytes(problem: dict) -> bytes:
    return json.dumps(problem, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


# Sunucu tarafı oturum/kayıt ömrü; API çerezinin max_age değeri de bunu kullanır.
SESSION_TTL_SECONDS = 1800

# Kapasite (K2, #366; sahip kararı 4 Aralık 2026): örnek başına küresel 8 aktif kayıt; kimlik modunda
# (QIT_IDENTITY_MODE=proxy) bir kullanıcı en çok 2 aktif kayıt tutabilir.
MAX_ACTIVE_RECORDS = 8
MAX_ACTIVE_PER_USER = 2
# Yan tablolar (generation, editör epoch, mezar taşı) sorumlu (kullanıcı) başına 64 kayıtla sınırlıdır;
# bir kullanıcının taşması yalnız kendi en eski kayıtlarını siler. Kimlik modu kapalıyken tüm oturumlar
# tek ortak sorumludur (önceki 64'lük davranış). Mutlak tavan yalnız bellek korumasıdır.
PER_PRINCIPAL_TABLE_LIMIT = 64
TABLE_HARD_LIMIT = 4096


def session_key(session: str, user: str | None) -> str:
    """Depo anahtarı: kimlik modunda ``user + "\\0" + session``, aksi halde çerez belirtecinin kendisi.

    Sahip ``sha256(anahtar)`` olduğundan başka kullanıcının çereziyle gelen istek farklı sahip üretir.
    Kullanıcı adı ``^[a-z0-9._-]{1,64}$`` ile, çerez belirteci HMAC ile doğrulanır; ikisi de NUL içermez.
    """
    return session if user is None else f"{user}\0{session}"


def principal(session: str) -> str | None:
    """Anahtardaki kullanıcının özeti; kimlik modu kapalı anahtarlarda ``None`` (ortak sorumlu)."""
    user, sep, _ = session.partition("\0")
    return hashlib.sha256(user.encode()).hexdigest() if sep else None


class SnapshotStore:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.lock = threading.RLock()
        self.active: dict[str, dict] = {}
        self.tombstones: OrderedDict[str, dict] = OrderedDict()
        self.generations: OrderedDict[str, int] = OrderedDict()
        self.editor_epochs: OrderedDict[str, int] = OrderedDict()
        self.editor_operations: dict[str, dict[str, tuple[str, int]]] = {}
        # sahip -> sorumlu özeti; generation/epoch tablolarında veya aktif kayıtta yaşayan sahipler için.
        self.principals: dict[str, str | None] = {}

    def _register(self, session: str) -> str:
        owner = self.owner(session)
        self.principals[owner] = principal(session)
        return owner

    def _forget(self, owner: str) -> None:
        if owner not in self.active and owner not in self.generations and owner not in self.editor_epochs:
            self.principals.pop(owner, None)

    def _trim(self, table: OrderedDict, keep: str) -> None:
        """Taşmada yalnız ``keep`` ile aynı sorumlunun en eski, aktif olmayan kaydını siler."""
        mine = self.principals.get(keep)
        same = [key for key in table if self.principals.get(key) == mine]
        excess = len(same) - PER_PRINCIPAL_TABLE_LIMIT
        victims = [key for key in same if key != keep and key not in self.active]
        while excess > 0 and victims:
            self._drop(table, victims.pop(0))
            excess -= 1
        if len(table) > TABLE_HARD_LIMIT:
            victims = [key for key in table if key != keep and key not in self.active]
            while len(table) > TABLE_HARD_LIMIT and victims:
                self._drop(table, victims.pop(0))

    def _drop(self, table: OrderedDict, key: str) -> None:
        del table[key]
        if table is self.editor_epochs:
            self.editor_operations.pop(key, None)
        self._forget(key)

    def _set_editor_epoch(self, owner: str, epoch: int) -> None:
        self.editor_epochs[owner] = epoch
        self.editor_epochs.move_to_end(owner)
        self._trim(self.editor_epochs, owner)

    def _check_capacity(self, who: str | None) -> None:
        if who is not None and sum(1 for r in self.active.values()
                                   if r["principal"] == who) >= MAX_ACTIVE_PER_USER:
            raise SnapshotError("SNAPSHOT_USER_CAPACITY", 413)
        if len(self.active) >= MAX_ACTIVE_RECORDS:
            raise SnapshotError("SNAPSHOT_CAPACITY", 413)

    @staticmethod
    def owner(session: str) -> str:
        return hashlib.sha256(session.encode()).hexdigest()

    def _tombstone(self, record: dict, status: str) -> None:
        for key, prefix in (("preview_id", "PREVIEW"), ("approval_id", "APPROVAL"), ("edit_id", "EDIT")):
            if record.get(key):
                state = "USED" if prefix == "PREVIEW" and status == "APPROVED" else status
                self.tombstones[record[key]] = {"owner": record["owner"], "principal": record["principal"],
                                                "state": state, "prefix": prefix, "at": self.clock()}
        same = [key for key, item in self.tombstones.items() if item["principal"] == record["principal"]]
        for key in same[:max(0, len(same) - PER_PRINCIPAL_TABLE_LIMIT)]:
            del self.tombstones[key]
        while len(self.tombstones) > TABLE_HARD_LIMIT:
            self.tombstones.popitem(last=False)

    def _clean(self) -> None:
        now = self.clock()
        for owner, record in list(self.active.items()):
            if now >= record["expires"]:
                self._tombstone(record, "EXPIRED")
                del self.active[owner]
                self._forget(owner)
        for key, item in list(self.tombstones.items()):
            if now - item["at"] >= SESSION_TTL_SECONDS:
                del self.tombstones[key]

    def invalidate(self, session: str) -> int:
        with self.lock:
            self._clean()
            owner = self._register(session)
            generation = self.generations.get(owner, 0) + 1
            self.generations[owner] = generation
            self.generations.move_to_end(owner)
            self._trim(self.generations, owner)
            if owner in self.active:
                self._tombstone(self.active.pop(owner), "STALE")
            self._set_editor_epoch(owner, self.editor_epochs.get(owner, 0) + 1)
            return generation

    def _purge_owner(self, owner: str) -> bool:
        """Sahibin aktif kaydını (mezar taşıyla) ve yan tablo satırlarını siler; bir şey silindiyse ``True``."""
        found = False
        if owner in self.active:
            self._tombstone(self.active.pop(owner), "STALE")
            found = True
        for table in (self.generations, self.editor_epochs):
            if table.pop(owner, None) is not None:
                found = True
        self.editor_operations.pop(owner, None)
        self.principals.pop(owner, None)
        return found

    def purge_session(self, session: str) -> bool:
        """Çıkış (K2, #366): bu oturumun kaydını ve yan tablo satırlarını siler; başka oturumlara dokunmaz."""
        with self.lock:
            self._clean()
            return self._purge_owner(self.owner(session))

    def purge_user(self, user: str) -> int:
        """Askı (K2, #366): kullanıcının tüm oturumlarındaki kayıtları siler; silinen sahip sayısını döndürür.

        Yalnız kimlik modundaki anahtarlar (``kullanıcı\\0oturum``) kullanıcıya bağlıdır; ortak sorumlu (``None``)
        kayıtlarına ve başka kullanıcılara dokunulmaz.
        """
        who = hashlib.sha256(user.encode()).hexdigest()
        with self.lock:
            self._clean()
            owners = {owner for owner, record in self.active.items() if record["principal"] == who}
            owners |= {owner for owner, item in self.principals.items() if item == who}
            return sum(1 for owner in owners if self._purge_owner(owner))

    def legacy_invalidate(self, session: str) -> int:
        """Keep a legacy invalidate from racing an editor start in the same slot."""
        with self.lock:
            self._clean()
            record = self.active.get(self.owner(session))
            if record and record.get("editor"):
                raise SnapshotError("EDITOR_TAB_MISMATCH")
            return self.invalidate(session)

    def editor_state(self, session: str | None, tab_id: str) -> dict:
        if not session:
            return {"session_epoch": 0, "status": "YOK", "tab_id_matches": False, "expires_in_seconds": 0}
        owner = self.owner(session)
        with self.lock:
            self._clean()
            record = self.active.get(owner)
            return {"session_epoch": self.editor_epochs.get(owner, 0),
                    "status": record["status"] if record else "YOK",
                    "tab_id_matches": bool(record and record.get("tab_id") == tab_id),
                    "expires_in_seconds": max(0, int(record["expires"] - self.clock())) if record else 0}

    def editor_invalidate(self, session: str, tab_id: str, epoch: int) -> int:
        owner = self.owner(session)
        with self.lock:
            self._clean()
            if self.editor_epochs.get(owner, 0) != epoch:
                raise SnapshotError("EDITOR_EPOCH_STALE")
            record = self.active.get(owner)
            if record and record.get("editor"):
                self._editor_check(record, tab_id, epoch)
            self.invalidate(session)
            return self.editor_epochs[owner]

    def _editor_check(self, record: dict, tab_id: str | None, epoch: int | None) -> None:
        if not record.get("editor"):
            if epoch is not None:
                raise SnapshotError("EDITOR_EPOCH_STALE")
            return
        if record.get("tab_id") != tab_id:
            raise SnapshotError("EDITOR_TAB_MISMATCH")
        if self.editor_epochs.get(record["owner"], 0) != epoch:
            raise SnapshotError("EDITOR_EPOCH_STALE")

    def editor_start(self, session: str, tab_id: str, epoch: int, *, source_kind: str | None,
                     source_id: str | None, source_digest: str | None, manual: dict | None) -> dict:
        owner = self.owner(session)
        with self.lock:
            self._clean()
            if self.editor_epochs.get(owner, 0) != epoch:
                raise SnapshotError("EDITOR_EPOCH_STALE")
            old = self.active.get(owner)
            if manual is None:
                if old is None:
                    self._find(session, source_id or "", "PREVIEW")
                expected = "preview_id" if source_kind == "import_preview" else "approval_id"
                if old is None or old["status"] not in ("PREVIEWED", "APPROVED") or (
                    source_id != old.get(expected)):
                    raise SnapshotError("PREVIEW_STALE")
                if old["digest"] != source_digest:
                    raise SnapshotError("PREVIEW_DIGEST_MISMATCH")
                source = json.loads(old["data"])
            else:
                source = manual
            data = canonical_bytes(source)
            if len(data) > 2 * 1024 * 1024:
                raise SnapshotError("SNAPSHOT_CAPACITY", 413)
            if old:
                if old.get("scenario_operation_ids"):
                    bound = self.editor_operations.setdefault(owner, {})
                    if len(bound) + len(old["scenario_operation_ids"] - bound.keys()) > 4096:
                        raise SnapshotError("SCENARIO_CAPACITY", 413)
                    for op in old["scenario_operation_ids"]:
                        bound.setdefault(op, (old.get("approval_id") or "", epoch))
                self._tombstone(self.active.pop(owner), "STALE")
            else:
                self._check_capacity(principal(session))
            self._register(session)
            next_epoch = epoch + 1
            self._set_editor_epoch(owner, next_epoch)
            record = {"owner": owner, "principal": principal(session), "editor": True, "tab_id": tab_id,
                      "edit_id": secrets.token_urlsafe(32),
                      "preview_id": None, "approval_id": None, "digest": hashlib.sha256(data).hexdigest(),
                      "data": data, "status": "EDITING", "expires": self.clock() + SESSION_TTL_SECONDS,
                      "last_seen_revision": -1, "in_flight": False,
                      "baseline": None, "scenario": None, "scenario_operation_id": None,
                      "scenario_operation_ids": set()}
            self.active[owner] = record
            return {"edit_id": record["edit_id"], "source_sha256": record["digest"],
                    "source_canonical": source, "session_epoch": next_epoch, "expires_in_seconds": SESSION_TTL_SECONDS}

    def editor_reserve(self, session: str | None, edit_id: str, tab_id: str, epoch: int, revision: int) -> dict:
        with self.lock:
            record = self._find(session, edit_id, "EDIT")
            self._editor_check(record, tab_id, epoch)
            if record["status"] != "EDITING":
                raise SnapshotError("EDIT_STALE")
            if record["in_flight"]:
                raise SnapshotError("EDIT_PREVIEW_IN_FLIGHT")
            if revision < record["last_seen_revision"]:
                raise SnapshotError("EDIT_REVISION_STALE")
            record["last_seen_revision"] = revision
            record["in_flight"] = True
            return json.loads(record["data"])

    def editor_release(self, session: str | None, edit_id: str) -> None:
        if not session:
            return
        owner = self.owner(session)
        with self.lock:
            record = self.active.get(owner)
            if record and record.get("edit_id") == edit_id:
                record["in_flight"] = False

    def editor_finish(self, session: str | None, edit_id: str, tab_id: str, epoch: int, problem: dict) -> dict:
        data = canonical_bytes(problem)
        if len(data) > 2 * 1024 * 1024:
            raise SnapshotError("SNAPSHOT_CAPACITY", 413)
        with self.lock:
            record = self._find(session, edit_id, "EDIT")
            self._editor_check(record, tab_id, epoch)
            if record["status"] != "EDITING" or not record["in_flight"]:
                raise SnapshotError("EDIT_STALE")
            self._tombstone(record, "STALE")
            record.update(edit_id=None, preview_id=secrets.token_urlsafe(32), data=data,
                          digest=hashlib.sha256(data).hexdigest(), status="PREVIEWED",
                          expires=self.clock() + 300, in_flight=False)
            next_epoch = epoch + 1
            self._set_editor_epoch(record["owner"], next_epoch)
            return {"preview_id": record["preview_id"], "canonical_sha256": record["digest"],
                    "canonical_problem": problem, "session_epoch": next_epoch, "expires_in_seconds": 300}

    def create(self, session: str, problem: dict, *, generation: int | None = None) -> dict:
        data = canonical_bytes(problem)
        if len(data) > 2 * 1024 * 1024:
            raise SnapshotError("SNAPSHOT_CAPACITY", 413)
        owner = self.owner(session)
        with self.lock:
            self._clean()
            if generation is not None and self.generations.get(owner) != generation:
                raise SnapshotError("PREVIEW_STALE")
            if owner in self.active:
                self._tombstone(self.active.pop(owner), "STALE")
            self._check_capacity(principal(session))
            self._register(session)
            digest = hashlib.sha256(data).hexdigest()
            record = {"owner": owner, "principal": principal(session), "preview_id": secrets.token_urlsafe(32),
                      "approval_id": None, "digest": digest, "data": data,
                      "status": "PREVIEWED", "expires": self.clock() + 300,
                      "baseline": None, "scenario": None, "scenario_operation_id": None,
                      "scenario_operation_ids": set()}
            self.active[owner] = record
            return {"preview_id": record["preview_id"], "canonical_sha256": digest,
                    "expires_in_seconds": 300}

    def _find(self, session: str | None, identity: str, prefix: str) -> dict:
        self._clean()
        # Oturumsuz (çerezsiz/geçersiz imzalı) çağıran hiçbir kaydın sahibi değildir: kayıt başkasındaysa
        # OWNER_MISMATCH, hiçbir yerde yoksa (ör. sunucu yeniden başladı) NOT_FOUND döner.
        owner = self.owner(session) if session else None
        record = self.active.get(owner) if owner else None
        if record and record.get(prefix.lower() + "_id") == identity:
            return record
        tomb = self.tombstones.get(identity)
        if tomb:
            if tomb["owner"] != owner:
                raise SnapshotError(prefix + "_OWNER_MISMATCH")
            raise SnapshotError(prefix + "_" + tomb["state"])
        for other in self.active.values():
            if other.get(prefix.lower() + "_id") == identity:
                raise SnapshotError(prefix + "_OWNER_MISMATCH")
        raise SnapshotError(prefix + "_NOT_FOUND")

    def approve(self, session: str | None, preview_id: str, digest: str, *,
                tab_id: str | None = None, epoch: int | None = None) -> dict:
        with self.lock:
            record = self._find(session, preview_id, "PREVIEW")
            self._editor_check(record, tab_id, epoch)
            if record["status"] != "PREVIEWED":
                raise SnapshotError("PREVIEW_USED")
            if record["digest"] != digest:
                raise SnapshotError("PREVIEW_DIGEST_MISMATCH")
            self._tombstone(record, "APPROVED")
            record["approval_id"] = secrets.token_urlsafe(32)
            record["status"] = "APPROVED"
            record["expires"] = self.clock() + SESSION_TTL_SECONDS
            result = {"approval_id": record["approval_id"], "canonical_sha256": record["digest"],
                      "expires_in_seconds": SESSION_TTL_SECONDS}
            if record.get("editor"):
                self._set_editor_epoch(record["owner"], epoch + 1)
                result["session_epoch"] = epoch + 1
            return result

    def approved(self, session: str | None, approval_id: str, *,
                 tab_id: str | None = None, epoch: int | None = None,
                 digest: str | None = None) -> tuple[dict, str]:
        with self.lock:
            record = self._find(session, approval_id, "APPROVAL")
            self._editor_check(record, tab_id, epoch)
            if record["status"] != "APPROVED":
                raise SnapshotError("APPROVAL_STALE")
            if digest is not None and digest != record["digest"]:
                raise SnapshotError("APPROVAL_DIGEST_MISMATCH")
            return json.loads(record["data"]), record["digest"]

    def decision_finish(self, session: str | None, approval_id: str, *, tab_id: str | None = None,
                        epoch: int | None = None, digest: str | None = None,
                        packet: dict | None = None, scenario: bool = False,
                        operation_id: str | None = None) -> None:
        with self.lock:
            record = self._find(session, approval_id, "APPROVAL")
            self._editor_check(record, tab_id, epoch)
            if record["status"] != "APPROVED" or digest != record["digest"]:
                raise SnapshotError("APPROVAL_STALE")
            if packet is not None:
                if scenario:
                    if record["scenario_operation_id"] != operation_id:
                        raise SnapshotError("SCENARIO_OPERATION_STALE")
                    record["scenario"] = packet
                else:
                    record["baseline"] = packet
                    record["scenario"] = None
                    record["scenario_operation_id"] = None

    def begin_scenario(self, session: str | None, approval_id: str, operation_id: str, *,
                       tab_id: str | None = None, epoch: int | None = None) -> None:
        with self.lock:
            record = self._find(session, approval_id, "APPROVAL")
            self._editor_check(record, tab_id, epoch)
            if record["status"] != "APPROVED":
                raise SnapshotError("APPROVAL_STALE")
            if operation_id in record["scenario_operation_ids"]:
                raise SnapshotError("SCENARIO_OPERATION_USED")
            if len(record["scenario_operation_ids"]) >= 64:
                raise SnapshotError("SCENARIO_CAPACITY", 413)
            if record.get("editor"):
                bound = self.editor_operations.setdefault(record["owner"], {})
                if operation_id in bound:
                    raise SnapshotError("SCENARIO_OPERATION_STALE")
                if len(bound) >= 4096:
                    raise SnapshotError("SCENARIO_CAPACITY", 413)
                bound[operation_id] = (approval_id, epoch)
            record["scenario_operation_ids"].add(operation_id)
            record["scenario_operation_id"] = operation_id
            record["scenario"] = None

    def save_packet(self, session: str | None, approval_id: str, packet: dict, *, scenario: bool = False,
                    operation_id: str | None = None) -> None:
        with self.lock:
            record = self._find(session, approval_id, "APPROVAL")
            if record["status"] != "APPROVED":
                raise SnapshotError("APPROVAL_STALE")
            if scenario:
                if record["scenario_operation_id"] != operation_id:
                    raise SnapshotError("SCENARIO_OPERATION_STALE")
                record["scenario"] = packet
            else:
                record["baseline"] = packet
                record["scenario"] = None
                record["scenario_operation_id"] = None

    def export(self, session: str | None, approval_id: str, *, scenario: bool = False,
               operation_id: str | None = None, tab_id: str | None = None,
               epoch: int | None = None, digest: str | None = None) -> dict:
        with self.lock:
            record = self._find(session, approval_id, "APPROVAL")
            self._editor_check(record, tab_id, epoch)
            if digest is not None and digest != record["digest"]:
                raise SnapshotError("APPROVAL_DIGEST_MISMATCH")
            if scenario and (not operation_id or record["scenario_operation_id"] != operation_id):
                raise SnapshotError("SCENARIO_OPERATION_STALE")
            packet = record["scenario" if scenario else "baseline"]
            if packet is None:
                raise SnapshotError("APPROVAL_STALE")
            return json.loads(json.dumps(packet, allow_nan=False))


store = SnapshotStore()
