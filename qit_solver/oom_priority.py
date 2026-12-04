"""HTTP servisinin alt süreçleri için ortak OOM öncelik yardımcısı (K3 #364)."""
from __future__ import annotations

OOM_SCORE_ADJ_CHILD = 1000


def prefer_oom_victim() -> None:
    """Alt süreç OOM'da önce öldürülsün (ana süreç ve v2 oturumları korunur).

    ``preexec_fn`` içinden çağrılır. Pozitif değer yazmak yetki gerektirmez. Yazılamazsa
    (Linux dışı, /proc yok, salt okunur) bilerek sessiz geçilir: bu bir iyileştirmedir,
    güvenlik kapısı değildir; RLIMIT_AS fail-closed kalır ve burada hata yutulması onu etkilemez.
    """
    try:
        with open("/proc/self/oom_score_adj", "w", encoding="ascii") as handle:
            handle.write(str(OOM_SCORE_ADJ_CHILD))
    except OSError:
        pass
