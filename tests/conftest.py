"""Paylaşılan test fikstürleri.

`fake_clock`: `qit_solver.decomposition` modülünün gördüğü `time.perf_counter`
saatini deterministik bir sahte saatle değiştirir. Adım süreleri gerçek
`time.sleep` yerine sahte saati ilerleten gecikme enjeksiyonuyla verilir; böylece
süre bütçesi, muhafazakâr guard ve aşım (overshoot) kararları makine hızından ve
CPU yükünden bağımsız olur (Issue #302, seçenek 2).

Sahte saat yalnız harness'ın döngü ve telemetri ölçümlerini etkiler. Çözücüler
(CP-SAT, QAOA simülasyonu) gerçek zamanda çalışmaya devam eder; bu süre sahte
saate yansımaz.
"""
from __future__ import annotations

import time as _real_time
from typing import Callable, Sequence, Union

import pytest

import qit_solver.decomposition as _decomp

DelaySpec = Union[float, Sequence[float], Callable[[int], float]]


class _TimeModuleProxy:
    """`time` modülünü taklit eder; yalnız `perf_counter` sahte saatten okunur."""

    def __init__(self, clock: "FakePerfClock"):
        self._clock = clock

    def perf_counter(self) -> float:
        return self._clock.now

    def __getattr__(self, name):
        return getattr(_real_time, name)


class FakePerfClock:
    """Yalnız açıkça ilerletildiğinde değişen deterministik saat."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, start: float = 1000.0):
        self.now = float(start)
        self.extract_calls = 0
        self._monkeypatch = monkeypatch

    def advance(self, seconds: float) -> None:
        if seconds < 0:
            raise ValueError("Sahte saat geri alınamaz")
        self.now += seconds

    def inject_step_delay(self, delays: DelaySpec) -> None:
        """Her `extract_neighborhood` çağrısında sahte saati ilerletir.

        `delays` sabit bir süre, adım sırasına göre süre listesi (liste bitince son
        değer tekrarlanır) ya da 1'den başlayan çağrı numarasını alan bir fonksiyondur.
        Harness her adımda `extract_neighborhood` fonksiyonunu tam bir kez çağırır,
        bu yüzden enjekte edilen süre adımın sahte süresidir.
        """
        if callable(delays):
            delay_for = delays
        elif isinstance(delays, (int, float)):
            delay_for = lambda _n: float(delays)  # noqa: E731
        else:
            seq = list(delays)
            if not seq:
                raise ValueError("Gecikme listesi boş olamaz")
            delay_for = lambda n: seq[min(n, len(seq)) - 1]  # noqa: E731

        orig_extract = _decomp.extract_neighborhood

        def _delayed_extract(*args, **kwargs):
            self.extract_calls += 1
            result = orig_extract(*args, **kwargs)
            self.advance(delay_for(self.extract_calls))
            return result

        self._monkeypatch.setattr(_decomp, "extract_neighborhood", _delayed_extract)


@pytest.fixture
def fake_clock(monkeypatch: pytest.MonkeyPatch) -> FakePerfClock:
    clock = FakePerfClock(monkeypatch)
    monkeypatch.setattr(_decomp, "time", _TimeModuleProxy(clock))
    return clock
