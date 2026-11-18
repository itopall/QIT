"""P6/S5/S2-j: Smoke-Only cgroup v2 Kaynak İzolasyon Adaptörü (NO_RUN).

Bu modül, smoke testi Uvicorn sunucu ve HTTP worker süreç ağacı için
cgroup v2 tabanlı yaprak (leaf) izolasyonu, kaynak sınırları (memory.max,
memory.swap.max=0, pids.max) ve cgroup.kill ile tam torun temizliği için
inert (eylemsiz) adaptör ve bağımlılık enjeksiyonu (dependency injection)
altyapısını sağlar.

DEĞİŞTİRİLEMEZ GÜVENLİK SINIRLARI:
- NO_RUN: Gerçek /sys/fs/cgroup dosya sistemine yazma veya systemd-run çağrısı
  kesinlikle yapılmaz; varsayılan backend eylemsizdir (InertCgroupOperationsBackend).
- Varsayılan yürütme sınırı 512 MiB'dir ve korunur.
- 1152 MiB adayı CANDIDATE_PREPARED_NOT_ACTIVE durumundadır; canlı cgroup/AS/CPU
  etkinleştirilmez.
- cpu controller host unprivileged user scope'unda delege edilmemiştir (Issue #211).
  cpu.max kotası ASLA uygulanmış gibi gösterilmez; UNAVAILABLE olarak raporlanır.
- Sayısal RAM, CPU ve pids kotaları için onaysız varsayılanlar (384 MiB, 10s, 8 pids)
  otomatik kabul edilmez; zorunlu açık girdi talep edilir.
"""
from __future__ import annotations

import abc
import re
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional, Sequence, Set

CPU_CONTROLLER_UNAVAILABLE = "UNAVAILABLE"
CPU_CONTROLLER_AVAILABLE = "AVAILABLE"


class SmokeCgroupError(Exception):
    """Smoke cgroup v2 altyapı veya güvenlik hatası."""


class SmokeCgroupPathValidationError(SmokeCgroupError):
    """Cgroup yaprak veya üst dizin yolu doğrulama hatası (S2J-04)."""


class SmokeCgroupAtomicIsolationError(SmokeCgroupError):
    """Süreç başlamadan önce atomik izolasyon sağlanamadığında fırlatılır (S2J-02)."""


class SmokeCgroupDelegationError(SmokeCgroupError):
    """Cgroup denetleyici delegasyon eksikliği."""


class SmokeCgroupSetupError(SmokeCgroupError):
    """Yaprak cgroup oluşturma veya sınır yazma başarısızlığı."""


class SmokeCgroupTeardownError(SmokeCgroupError):
    """Cgroup sonlandırma veya temizlik başarısızlığı."""


class SmokeCgroupExecutionBlockedError(SmokeCgroupError):
    """NO_RUN kapsamında gerçek cgroup yazımı veya systemd-run engellemesi."""


@dataclass(frozen=True)
class SmokeCgroupConfig:
    """Smoke yaprak cgroup yapılandırma sözleşmesi.

    Onaysız sayısal varsayılanlar (384 MiB, 10s, 8 pids) yasaktır;
    memory_max_bytes ve pids_max zorunlu açık girdi olarak verilmelidir.
    """
    leaf_name: str
    parent_cgroup_path: Path
    memory_max_bytes: int
    pids_max: int
    memory_swap_max_bytes: int = 0  # Swap kesinlikle 0 olmalıdır (swap thrashing önleme)
    wall_clock_timeout_seconds: float = 15.0
    per_process_cpu_budget_seconds: Optional[int] = None

    def __post_init__(self) -> None:
        if not self.leaf_name or not isinstance(self.leaf_name, str) or not self.leaf_name.strip():
            raise SmokeCgroupPathValidationError("leaf_name boş olamaz.")

        clean_leaf = self.leaf_name.strip()
        if "/" in clean_leaf or "\\" in clean_leaf or clean_leaf in {".", ".."}:
            raise SmokeCgroupPathValidationError(
                f"leaf_name geçersiz karakterler veya path traversal içeriyor: {self.leaf_name!r}"
            )

        if not re.match(r"^[a-zA-Z0-9_-][a-zA-Z0-9_.-]*$", clean_leaf):
            raise SmokeCgroupPathValidationError(
                f"leaf_name geçersiz format: {self.leaf_name!r}; yalnızca alfasayısal, tire ve alt çizgi ile başlamalıdır."
            )

        if not isinstance(self.parent_cgroup_path, Path):
            raise SmokeCgroupPathValidationError("parent_cgroup_path bir Path nesnesi olmalıdır.")

        if not self.parent_cgroup_path.is_absolute():
            raise SmokeCgroupPathValidationError(
                f"parent_cgroup_path mutlak (absolute) bir yol olmalıdır: {self.parent_cgroup_path}"
            )

        if ".." in self.parent_cgroup_path.parts:
            raise SmokeCgroupPathValidationError(
                f"parent_cgroup_path '..' içeremez: {self.parent_cgroup_path}"
            )

        parent_resolved = self.parent_cgroup_path.resolve()
        leaf_candidate = (self.parent_cgroup_path / clean_leaf).resolve()
        try:
            if leaf_candidate.parent != parent_resolved:
                raise SmokeCgroupPathValidationError(
                    f"leaf_name ({self.leaf_name!r}) parent sınırını aşıyor; dizin kaçışı engellendi."
                )
        except SmokeCgroupPathValidationError:
            raise
        except Exception as exc:
            raise SmokeCgroupPathValidationError(
                f"cgroup dizin yolu doğrulanamadı: {exc}"
            ) from exc

        if self.memory_max_bytes is None or self.memory_max_bytes <= 0:
            raise SmokeCgroupError(
                "memory_max_bytes zorunlu açık pozitif bir tamsayı olmalıdır; "
                "onaysız varsayılan kabul edilmez."
            )

        if self.memory_swap_max_bytes != 0:
            raise SmokeCgroupError(
                f"memory.swap.max kesinlikle 0 olmalıdır; {self.memory_swap_max_bytes} reddedildi."
            )

        if self.pids_max is None or self.pids_max <= 0:
            raise SmokeCgroupError(
                "pids_max zorunlu açık pozitif bir tamsayı olmalıdır; "
                "onaysız varsayılan kabul edilmez."
            )

        if self.wall_clock_timeout_seconds <= 0:
            raise SmokeCgroupError("wall_clock_timeout_seconds pozitif olmalıdır.")


@dataclass(frozen=True)
class SmokeProcessCpuWatchdog:
    """Unprivileged ortamda CPU controller delege edilmediğinde kullanılan CPU modeli.

    cpu.max yerine per-process RLIMIT_CPU ve duvar saati watchdog sınırlarını modeller.
    """
    cpu_budget_seconds: int
    wall_clock_timeout_seconds: float
    cpu_controller_status: str = CPU_CONTROLLER_UNAVAILABLE

    def __post_init__(self) -> None:
        if self.cpu_budget_seconds <= 0:
            raise SmokeCgroupError("cpu_budget_seconds pozitif olmalıdır.")
        if self.wall_clock_timeout_seconds <= 0:
            raise SmokeCgroupError("wall_clock_timeout_seconds pozitif olmalıdır.")
        if self.cpu_controller_status != CPU_CONTROLLER_UNAVAILABLE:
            raise SmokeCgroupError(
                "Unprivileged ortamda cpu controller UNAVAILABLE olmalıdır; "
                "sahte CPU delegasyonu veya cpu.max kotası iddia edilemez."
            )


class CgroupOperationsBackend(abc.ABC):
    """Cgroup v2 işletim sistemi işlemleri için soyut arayüz (Dependency Injection)."""

    is_simulation: bool = False
    is_mock: bool = False

    @abc.abstractmethod
    def read_subtree_control(self, parent_path: Path) -> List[str]:
        """Parent cgroup.subtree_control içeriğindeki aktif denetleyicileri döner."""

    @abc.abstractmethod
    def create_cgroup_dir(self, leaf_path: Path) -> None:
        """Yaprak cgroup dizini oluşturur."""

    @abc.abstractmethod
    def remove_cgroup_dir(self, leaf_path: Path) -> None:
        """Yaprak cgroup dizinini kaldırır (rmdir)."""

    @abc.abstractmethod
    def write_control_file(self, file_path: Path, value: str) -> None:
        """Belirtilen cgroup denetim dosyasına (memory.max, pids.max vb.) değer yazar."""

    @abc.abstractmethod
    def read_control_file(self, file_path: Path) -> str:
        """Belirtilen cgroup denetim dosyasını okur."""

    @abc.abstractmethod
    def read_procs(self, leaf_path: Path) -> List[int]:
        """cgroup.procs dosyasından cgroup içindeki PID listesini okur."""

    @abc.abstractmethod
    def kill_cgroup(self, leaf_path: Path) -> None:
        """cgroup.kill dosyasına '1' yazarak cgroup içindeki tüm süreçleri atomik sonlandırır."""


class InertCgroupOperationsBackend(CgroupOperationsBackend):
    """Varsayılan eylemsiz backend — NO_RUN / NO_CONFIG_CHANGE güvencesi.

    Bu PR kapsamında hiçbir /sys/fs/cgroup yazma veya systemd-run işlemi yapılmaz.
    Herhangi bir yazma denemesi doğrudan SmokeCgroupExecutionBlockedError fırlatır.
    """

    is_simulation: bool = False
    is_mock: bool = False

    def read_subtree_control(self, parent_path: Path) -> List[str]:
        raise SmokeCgroupExecutionBlockedError(
            "NO_RUN: Gerçek cgroup dosya sistemi salt-okunur olsa dahi bu PR'da doğrudan okunmaz; "
            "bağımlılık enjeksiyonu ile mock backend kullanılmalıdır."
        )

    def create_cgroup_dir(self, leaf_path: Path) -> None:
        raise SmokeCgroupExecutionBlockedError(
            "NO_RUN: Gerçek /sys/fs/cgroup altında yaprak dizin oluşturulması engellendi "
            "(PREPARATION_ONLY_NOT_INTEGRATED)."
        )

    def remove_cgroup_dir(self, leaf_path: Path) -> None:
        raise SmokeCgroupExecutionBlockedError(
            "NO_RUN: Gerçek /sys/fs/cgroup altında dizin kaldırma engellendi."
        )

    def write_control_file(self, file_path: Path, value: str) -> None:
        raise SmokeCgroupExecutionBlockedError(
            f"NO_RUN: Gerçek /sys/fs/cgroup dosyasına ({file_path.name}) yazma engellendi."
        )

    def read_control_file(self, file_path: Path) -> str:
        raise SmokeCgroupExecutionBlockedError(
            "NO_RUN: Gerçek /sys/fs/cgroup kontrol dosyası okuması engellendi."
        )

    def read_procs(self, leaf_path: Path) -> List[int]:
        raise SmokeCgroupExecutionBlockedError(
            "NO_RUN: Gerçek /sys/fs/cgroup cgroup.procs okuması engellendi."
        )

    def kill_cgroup(self, leaf_path: Path) -> None:
        raise SmokeCgroupExecutionBlockedError(
            "NO_RUN: Gerçek /sys/fs/cgroup cgroup.kill tetiklemesi engellendi."
        )


class MockCgroupOperationsBackend(CgroupOperationsBackend):
    """Saf bellek-içi mock backend — Ağsız, alt-süreçsiz, cgroup yazımı içermeyen testler için.

    GÜVENLİK VE GÜVEN DÜZEYİ SINIRI (S2J-04):
    Bu backend sentetik bir bellek-içi simülasyondur (`is_simulation = True`, `is_mock = True`).
    Bu mock'un testlerde başarılı olması:
    1. Gerçek host üzerinde unprivileged kullanıcı yetkisi kanıtı DEĞİLDİR.
    2. Çekirdek düzeyinde memory/pids izolasyonunun çalıştığı kanıtı DEĞİLDİR.
    3. cgroup.kill mekanizması gerçek Linux çekirdeği ile test EDİLMEMİŞTİR.
    4. Host unprivileged ortamında CPU controller DELEGE EDİLMEMİŞTİR (UNAVAILABLE).
    """

    is_simulation: bool = True
    is_mock: bool = True

    def __init__(
        self,
        *,
        delegated_controllers: Optional[Sequence[str]] = None,
        fail_on_create: bool = False,
        fail_on_remove: bool = False,
        fail_on_write_file: Optional[str] = None,
        fail_on_attach: bool = False,
        fail_on_kill: bool = False,
    ) -> None:
        self.delegated_controllers: Set[str] = (
            set(delegated_controllers)
            if delegated_controllers is not None
            else {"memory", "pids"}
        )
        self.created_dirs: Set[Path] = set()
        self.removed_dirs: Set[Path] = set()
        self.written_files: Dict[Path, str] = {}
        self.procs_map: Dict[Path, List[int]] = {}
        self.killed_cgroups: List[Path] = []

        # Hata enjeksiyon bayrakları
        self.fail_on_create = fail_on_create
        self.fail_on_remove = fail_on_remove
        self.fail_on_write_file = fail_on_write_file
        self.fail_on_attach = fail_on_attach
        self.fail_on_kill = fail_on_kill

    def read_subtree_control(self, parent_path: Path) -> List[str]:
        return sorted(list(self.delegated_controllers))

    def create_cgroup_dir(self, leaf_path: Path) -> None:
        if self.fail_on_create:
            raise OSError("Mock: Yaprak cgroup dizini oluşturulamadı (Permission denied)")
        self.created_dirs.add(leaf_path)
        self.procs_map[leaf_path] = []

    def remove_cgroup_dir(self, leaf_path: Path) -> None:
        if self.fail_on_remove:
            raise OSError("Mock: Yaprak cgroup dizini kaldırılamadı (EBUSY)")
        active_pids = self.procs_map.get(leaf_path, [])
        if active_pids:
            raise OSError(
                f"Mock: Yaprak cgroup dizini kaldırılamadı (EBUSY): "
                f"cgroup içinde yaşayan süreçler var (PIDs: {active_pids})"
            )
        if leaf_path in self.created_dirs:
            self.created_dirs.remove(leaf_path)
        self.removed_dirs.add(leaf_path)
        self.procs_map.pop(leaf_path, None)

    def write_control_file(self, file_path: Path, value: str) -> None:
        if self.fail_on_write_file and file_path.name == self.fail_on_write_file:
            raise OSError(f"Mock: {file_path.name} dosyasına yazma başarısız (write error)")
        if self.fail_on_attach and file_path.name == "cgroup.procs":
            raise OSError("Mock: cgroup.procs dosyasına PID eklenemedi")
        self.written_files[file_path] = value
        if file_path.name == "cgroup.procs":
            leaf_dir = file_path.parent
            pid = int(value.strip())
            if leaf_dir not in self.procs_map:
                self.procs_map[leaf_dir] = []
            self.procs_map[leaf_dir].append(pid)

    def read_control_file(self, file_path: Path) -> str:
        return self.written_files.get(file_path, "")

    def read_procs(self, leaf_path: Path) -> List[int]:
        return list(self.procs_map.get(leaf_path, []))

    def kill_cgroup(self, leaf_path: Path) -> None:
        if self.fail_on_kill:
            raise OSError("Mock: cgroup.kill çağrısı başarısız oldu")
        self.killed_cgroups.append(leaf_path)
        # Atomik kill simülasyonu: süreç listesi boşaltılır
        self.procs_map[leaf_path] = []


class SmokeCgroupV2Adapter:
    """Smoke'a özel cgroup v2 yaprak izolasyon adaptörü.

    Yaşam döngüsü:
    1. verify_delegation(): memory ve pids kontrollerinin delege edildiğini doğrular;
       cpu controller delege edilmemişse (UNAVAILABLE) ASLA cpu.max kotası yazmaz.
    2. setup(): Yaprak cgroup oluşturur, memory.max, memory.swap.max=0 ve pids.max kotalarını yazar.
       Herhangi bir hatada fail-closed teardown() çağrılır.
    3. attach_pid(pid): Süreci cgroup.procs içine ekler (post-Popen attach).
       UYARI (S2J-02): Post-Popen attach atomik pre-exec izolasyon sağlayamaz;
       bu nedenle gerçek cgroup adaptörüyle çalışan başlatma yolu kapalıdır (fail-closed).
    4. kill(): cgroup.kill dosyasına '1' yazarak cgroup içindeki tüm süreç ağacını atomik sonlandırır.
    5. teardown(): İdempotent temizlik yapar; kill() çağırır, cgroup.procs boşalınca dizini siler.
       Temizlik hataları gizlenmez, fail-closed SmokeCgroupTeardownError fırlatılır (S2J-01).
    """

    def __init__(
        self,
        config: SmokeCgroupConfig,
        backend: Optional[CgroupOperationsBackend] = None,
    ) -> None:
        self.config = config
        self.backend = backend if backend is not None else InertCgroupOperationsBackend()
        self.leaf_path = self.config.parent_cgroup_path / self.config.leaf_name
        self.dir_created = False
        self.is_setup = False
        self.is_torn_down = False
        self.attached_pids: List[int] = []

    @property
    def supports_atomic_pre_exec_isolation(self) -> bool:
        """Post-Popen attach mimarisi atomik pre-exec izolasyon sağlayamaz (S2J-02).

        Uvicorn Popen ile başlatıldıktan sonra PID attach edilene kadar geçen sürede
        importlar ve alt süreçler kontrolsüz kalabileceğinden bu değer False'tur.
        """
        return False

    def verify_delegation(self) -> Dict[str, Any]:
        """Üst cgroup'taki delegasyon durumunu fail-closed denetler."""
        controllers = self.backend.read_subtree_control(self.config.parent_cgroup_path)

        if "memory" not in controllers:
            raise SmokeCgroupDelegationError(
                f"Fail-closed: 'memory' denetleyicisi {self.config.parent_cgroup_path} "
                "altında delege edilmemiştir; cgroup bellek izolasyonu uygulanamaz."
            )

        if "pids" not in controllers:
            raise SmokeCgroupDelegationError(
                f"Fail-closed: 'pids' denetleyicisi {self.config.parent_cgroup_path} "
                "altında delege edilmemiştir; cgroup süreç sayısı sınırı uygulanamaz."
            )

        # CPU controller delege edilmemişse asla sahte kota konulmaz
        cpu_status = (
            CPU_CONTROLLER_AVAILABLE if "cpu" in controllers else CPU_CONTROLLER_UNAVAILABLE
        )

        return {
            "memory_delegated": True,
            "pids_delegated": True,
            "cpu_delegated": "cpu" in controllers,
            "cpu_controller_status": cpu_status,
        }

    def setup(self) -> Path:
        """Yaprak cgroup'u oluşturur ve sabit sınırları yazar.

        Hata oluşursa fail-closed teardown çağrılır ve SmokeCgroupSetupError fırlatılır.
        """
        if self.is_setup:
            return self.leaf_path

        try:
            self.verify_delegation()
            self.backend.create_cgroup_dir(self.leaf_path)
            self.dir_created = True

            # 1. memory.max yazımı
            self.backend.write_control_file(
                self.leaf_path / "memory.max",
                str(self.config.memory_max_bytes),
            )

            # 2. memory.swap.max=0 yazımı (kesin swap yasağı)
            self.backend.write_control_file(
                self.leaf_path / "memory.swap.max",
                "0",
            )

            # 3. pids.max yazımı
            self.backend.write_control_file(
                self.leaf_path / "pids.max",
                str(self.config.pids_max),
            )

            # UYARI: cpu.max ASLA yazılmaz; çünkü cpu controller delege edilmemiştir
            self.is_setup = True
            self.is_torn_down = False
            return self.leaf_path

        except Exception as exc:
            # Kurulum sırasında herhangi bir hata olursa fail-closed temizlik yap
            try:
                self.teardown()
            except SmokeCgroupTeardownError as td_exc:
                raise SmokeCgroupSetupError(
                    f"Yaprak cgroup v2 kurulumu başarısız oldu: {exc} "
                    f"(fail-closed teardown da başarısız: {td_exc})"
                ) from exc
            except Exception:
                pass
            raise SmokeCgroupSetupError(
                f"Yaprak cgroup v2 kurulumu başarısız oldu: {exc}"
            ) from exc

    def attach_pid(self, pid: int) -> None:
        """Belirtilen PID'yi leaf cgroup.procs'a yazar.

        Linux cgroup v2 çekirdek kuralları gereği, bu sürecin çatallayacağı (fork/clone)
        tüm alt ve torun süreçler (ayrı PGID veya session olsa dahi) otomatik olarak
        bu yaprak cgroup içinde sınırlandırılır.
        """
        if not self.is_setup or self.is_torn_down:
            raise SmokeCgroupSetupError(
                "PID eklenemedi: Yaprak cgroup kurulu değil veya önceden temizlenmiş."
            )

        try:
            self.backend.write_control_file(
                self.leaf_path / "cgroup.procs",
                str(pid),
            )
            self.attached_pids.append(pid)
        except Exception as exc:
            try:
                self.teardown()
            except SmokeCgroupTeardownError as td_exc:
                raise SmokeCgroupSetupError(
                    f"PID {pid} yaprak cgroup'a eklenemedi: {exc} "
                    f"(fail-closed teardown da başarısız: {td_exc})"
                ) from exc
            except Exception:
                pass
            raise SmokeCgroupSetupError(
                f"PID {pid} yaprak cgroup'a eklenemedi: {exc}"
            ) from exc

    def kill(self) -> None:
        """cgroup.kill ile cgroup içindeki tüm süreçleri atomik sonlandırır."""
        if not self.is_setup and not self.dir_created:
            return

        try:
            self.backend.kill_cgroup(self.leaf_path)
        except Exception as exc:
            raise SmokeCgroupTeardownError(
                f"cgroup.kill yürütmesi başarısız: {exc}"
            ) from exc

    def teardown(self) -> None:
        """İdempotent temizlik: Tüm süreçleri sonlandırır ve yaprak dizini kaldırır.

        S2J-01 & S2J-05 fail-closed:
        1. kill() çağrılır. kill() başarısız olursa ASLA remove_cgroup_dir denenmez!
        2. kill() sonrası cgroup.procs boşluğu doğrulanır; yaşayan PID varsa remove çağrılmaz.
        3. Dizin yalnızca cgroup boşken silinir (EBUSY ve yaşayan süreç kanıt bozulması önlenir).
        4. Hata durumunda is_torn_down True YAPILMAZ; sonraki idempotent retry çağrıları korunur.
        """
        if self.is_torn_down:
            return

        if not self.is_setup and not self.dir_created:
            self.is_torn_down = True
            return

        # 1. Süreçleri sonlandır (cgroup.kill)
        try:
            self.kill()
        except Exception as exc:
            # S2J-05: kill başarısızsa ASLA remove aşamasına geçme!
            raise SmokeCgroupTeardownError(
                f"Yaprak cgroup temizliği başarısız: cgroup.kill başarısız oldu ({exc}); "
                "yaşayan süreçler nedeniyle dizin kaldırma aşamasına geçilmedi (fail-closed)."
            ) from exc

        # 2. cgroup.procs boşluğunu doğrula
        try:
            active_pids = self.backend.read_procs(self.leaf_path)
        except Exception as exc:
            raise SmokeCgroupTeardownError(
                f"Yaprak cgroup cgroup.procs okunamadı ({exc}); dizin silinmedi."
            ) from exc

        if active_pids:
            # S2J-05: Yaşayan süreç varsa remove_cgroup_dir çağrılmaz
            raise SmokeCgroupTeardownError(
                f"Yaprak cgroup temizliği başarısız: kill sonrası cgroup içinde yaşayan süreçler var "
                f"(PIDs: {active_pids}); EBUSY önlemek için dizin silinmedi (fail-closed)."
            )

        # 3. Dizin kaldırma (rmdir) — yalnızca tüm süreçler sonlandırıldıysa
        try:
            self.backend.remove_cgroup_dir(self.leaf_path)
        except Exception as exc:
            raise SmokeCgroupTeardownError(
                f"Yaprak cgroup temizliği başarısız oldu (fail-closed): remove_dir: {exc}"
            ) from exc

        self.dir_created = False
        self.is_torn_down = True
        self.is_setup = False

    @contextmanager
    def isolated_scope(self) -> Generator[Path, None, None]:
        """Yaprak cgroup ömrünü context manager olarak güvenle yönetir."""
        leaf = self.setup()
        try:
            yield leaf
        finally:
            self.teardown()


@contextmanager
def simulate_cgroup_server_lifecycle(
    adapter: SmokeCgroupV2Adapter,
    *,
    simulated_pid: int = 12345,
    simulate_bind_failure: bool = False,
    simulate_spawn_failure: bool = False,
) -> Generator[Dict[str, Any], None, None]:
    """Saf simülasyon yardımcı fonksiyonu (S2J-06).

    Bu fonksiyon gerçek hiçbir işletim sistemi alt-süreci (subprocess.Popen),
    ağ soketi veya dosya sistemi çağrısı YAPMAZ; gerçek başlatma yolunda devre dışıdır.
    Yalnızca bağımlılık enjeksiyonu ile verilen adapter üzerinde cgroup v2
    yaşam döngüsünü (setup -> pre-spawn kontroller -> attach_pid -> teardown)
    bellek içinde modeller.
    """
    cgroup_setup_done = False
    try:
        adapter.setup()
        cgroup_setup_done = True

        if simulate_bind_failure:
            raise OSError("Simulated socket bind failure: Address already in use")

        if simulate_spawn_failure:
            raise OSError("Simulated subprocess spawn failure: Exec failed")

        adapter.attach_pid(simulated_pid)

        yield {
            "simulated_pid": simulated_pid,
            "leaf_path": adapter.leaf_path,
            "is_setup": adapter.is_setup,
        }
    finally:
        if cgroup_setup_done:
            adapter.teardown()
