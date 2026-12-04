"""Tests for Agent Orchestration, ETA-change Re-evaluation, and No-Valid-Option Escalation."""

from __future__ import annotations

import pytest

from backend.agents.orchestrator import re_evaluate_order, run_resolution_cycle
from backend.models import BranchInventory, ServiceOrder


def test_ro_1042_eta_change_to_30h_triggers_reevaluation_and_flips_winner(test_db_session):
    db, _, _ = test_db_session
    initial = run_resolution_cycle(db, "RO-1042")
    assert initial["ranked_options"][0]["source_name"] == "North branch"
    assert initial["ranked_options"][0]["final_score_2dp"] == pytest.approx(0.90, abs=0.01)

    # Simulate North branch ETA changing from 4h to 30h
    north = db.query(BranchInventory).filter(BranchInventory.inventory_id == "BI-NORTH-01").first()
    assert north is not None
    north.estimated_delivery_hours = 30.0
    db.commit()

    updated = re_evaluate_order(
        db,
        repair_order_id="RO-1042",
        trigger_reason="North branch ETA delayed to 30h",
    )

    assert updated["retry_count"] == 1
    assert updated["status"] == "Pending Approval"
    ranked = updated["ranked_options"]
    assert len(ranked) == 2

    # Option B (Supplier X) must now lead at ~0.74, while Option A (North branch) drops to ~0.68
    leader = ranked[0]
    second = ranked[1]
    assert leader["source_name"] == "Supplier X"
    assert leader["final_score_2dp"] == pytest.approx(0.74, abs=0.01)
    assert second["source_name"] == "North branch"
    assert second["final_score_2dp"] == pytest.approx(0.68, abs=0.01)

    # Activity log must record the RE-PLAN score delta
    phases = [entry["phase"] for entry in updated["activity_log"]]
    assert "RE-PLAN" in phases


def test_no_valid_option_triggers_escalation(test_db_session):
    db, _, _ = test_db_session
    # RO-1055 has only unapproved GreyMarket Imports and 0-stock Precision Motors
    result = run_resolution_cycle(db, "RO-1055")

    assert result["status"] == "Escalated"
    assert result["recommended_option_id"] is None
    assert len(result["ranked_options"]) == 0
    assert len(result["rejected_options"]) >= 2
    assert "ESCALATION REQUIRED" in result["explanation"]

    order = db.query(ServiceOrder).filter(ServiceOrder.repair_order_id == "RO-1055").first()
    assert order is not None
    assert order.order_status == "Escalated"
