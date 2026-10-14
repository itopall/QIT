"""Tests for persistent transfer evaluation budget."""

import tempfile
from pathlib import Path

import pytest
from experiments.task29h.budget import TransferBudget, TransferBudgetExceeded


def test_budget_commit_before_compute_and_exhaustion():
    with tempfile.TemporaryDirectory() as tmpdir:
        ledger = Path(tmpdir) / "test_budget.sqlite3"
        budget = TransferBudget(ledger, {"heldout_alpha": 1, "heldout_beta": 1})

        # 1. Successful first evaluation
        val = budget.evaluate("heldout_alpha", lambda: 42)
        assert val == 42
        state = budget.state()
        assert state["heldout_alpha"]["used"] == 1
        assert state["heldout_alpha"]["limit"] == 1

        # 2. Second evaluation raises TransferBudgetExceeded
        with pytest.raises(TransferBudgetExceeded):
            budget.evaluate("heldout_alpha", lambda: 99)

        # 3. Failed compute still consumes reservation
        with pytest.raises(ZeroDivisionError):
            budget.evaluate("heldout_beta", lambda: 1 / 0)

        state_after_fail = budget.state()
        assert state_after_fail["heldout_beta"]["used"] == 1

        # Now heldout_beta also raises TransferBudgetExceeded
        with pytest.raises(TransferBudgetExceeded):
            budget.evaluate("heldout_beta", lambda: 100)


def test_budget_unknown_fixture():
    with tempfile.TemporaryDirectory() as tmpdir:
        ledger = Path(tmpdir) / "test_budget.sqlite3"
        budget = TransferBudget(ledger, {"heldout_alpha": 1})
        with pytest.raises(ValueError):
            budget.evaluate("unknown_fixture", lambda: 1)
