"""Focused budget tests; compute callbacks stand in for QAOA evaluations."""

import pytest

from experiments.task29f.budget import GridBudget, GridBudgetExceeded


def test_under_limit_then_full_budget_rejects_without_compute(tmp_path):
    ledger = tmp_path / "budget.sqlite3"
    calls = []

    def fake_compute():
        calls.append(1)
        return "point"

    budget = GridBudget(ledger, limit=2, historical_evaluations=0)
    assert budget.evaluate(fake_compute) == "point"
    assert budget.evaluate(fake_compute) == "point"
    with pytest.raises(GridBudgetExceeded):
        budget.evaluate(fake_compute)
    assert len(calls) == 2


def test_failed_attempt_remains_spent_after_restart(tmp_path):
    ledger = tmp_path / "budget.sqlite3"
    calls = []

    def failing_compute():
        calls.append("failed")
        raise RuntimeError("simulated evaluation failure")

    with pytest.raises(RuntimeError, match="simulated evaluation failure"):
        GridBudget(ledger, limit=1, historical_evaluations=0).evaluate(failing_compute)

    restarted = GridBudget(ledger, limit=1, historical_evaluations=0)
    with pytest.raises(GridBudgetExceeded):
        restarted.evaluate(lambda: calls.append("new evaluation"))
    assert calls == ["failed"]


def test_historical_deviation_blocks_before_compute(tmp_path):
    calls = []
    budget = GridBudget(tmp_path / "historical.sqlite3", limit=256,
                        historical_evaluations=258)
    with pytest.raises(GridBudgetExceeded, match="258/256"):
        budget.evaluate(lambda: calls.append("new evaluation"))
    assert calls == []
