"""Tests for Weighted Ranking Formula and exact RO-1042 scoring."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from backend.agents.orchestrator import run_resolution_cycle
from backend.schemas import WeightConfig


def test_ro_1042_exact_demo_scores_and_ranking(test_db_session):
    db, _, _ = test_db_session
    execution = run_resolution_cycle(db, "RO-1042")

    assert execution["status"] == "Pending Approval"
    ranked = execution["ranked_options"]
    rejected = execution["rejected_options"]

    # BudgetParts Direct (PART-BRK-999) must be rejected by safety gating despite low cost & 3h ETA
    assert len(rejected) == 1
    assert rejected[0]["source_name"] == "BudgetParts Direct"
    assert rejected[0]["compatibility_status"] == "Incompatible"

    # Two valid options: Option A (North branch) and Option B (Supplier X)
    assert len(ranked) == 2
    opt_a = ranked[0]
    opt_b = ranked[1]

    assert opt_a["source_name"] == "North branch"
    assert opt_a["total_cost"] == pytest.approx(90.0, abs=0.01)
    assert opt_a["eta_hours"] == pytest.approx(4.0, abs=0.01)
    assert opt_a["speed_score_2dp"] == pytest.approx(0.92, abs=0.01)
    assert opt_a["cost_score_2dp"] == pytest.approx(0.74, abs=0.01)
    assert opt_a["fit_score_2dp"] == pytest.approx(1.00, abs=0.01)
    assert opt_a["reliability_score_2dp"] == pytest.approx(0.95, abs=0.01)
    assert opt_a["final_score_2dp"] == pytest.approx(0.90, abs=0.01)

    assert opt_b["source_name"] == "Supplier X"
    assert opt_b["total_cost"] == pytest.approx(67.0, abs=0.01)
    assert opt_b["eta_hours"] == pytest.approx(24.0, abs=0.01)
    assert opt_b["speed_score_2dp"] == pytest.approx(0.50, abs=0.01)
    assert opt_b["cost_score_2dp"] == pytest.approx(1.00, abs=0.01)
    assert opt_b["fit_score_2dp"] == pytest.approx(0.80, abs=0.01)
    assert opt_b["reliability_score_2dp"] == pytest.approx(0.88, abs=0.01)
    assert opt_b["final_score_2dp"] == pytest.approx(0.74, abs=0.01)

    assert execution["recommended_option_id"] == opt_a["option_id"]
    assert "$23.00 cheaper" in execution["explanation"]


def test_weight_validation_must_sum_to_100_percent():
    with pytest.raises(ValidationError):
        WeightConfig(speed=0.50, cost=0.50, fit=0.20, reliability=0.10)

    valid = WeightConfig(speed=0.10, cost=0.60, fit=0.20, reliability=0.10)
    assert valid.cost == 0.60
