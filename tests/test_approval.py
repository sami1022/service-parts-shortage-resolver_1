"""Tests for Human Approval Workflow (Approve, Edit, Reject) and FastAPI integration."""

from __future__ import annotations

import pytest

from backend.agents.orchestrator import run_resolution_cycle
from backend.models import BranchInventory, DecisionAuditLog, ServiceOrder, WorkshopSchedule
from backend.services.approval import process_approval_action


def test_manager_approval_updates_inventory_order_schedule_and_logs(test_db_session):
    db, _, _ = test_db_session
    exec_res = run_resolution_cycle(db, "RO-1042")
    rec_opt_id = exec_res["recommended_option_id"]

    north_before = db.query(BranchInventory).filter(BranchInventory.inventory_id == "BI-NORTH-01").first().quantity_available

    approved = process_approval_action(
        db,
        repair_order_id="RO-1042",
        action="Approve",
        selected_option_id=rec_opt_id,
        reason="Approved fastest OEM transfer for waiting customer.",
        apply_schedule=True,
    )

    assert approved["status"] == "Approved"

    north_after = db.query(BranchInventory).filter(BranchInventory.inventory_id == "BI-NORTH-01").first().quantity_available
    assert north_after == north_before - 1

    order = db.query(ServiceOrder).filter(ServiceOrder.repair_order_id == "RO-1042").first()
    assert order.order_status == "Approved - In Transit"

    schedule = db.query(WorkshopSchedule).filter(WorkshopSchedule.repair_order_id == "RO-1042").first()
    assert schedule.schedule_status == "Scheduled"

    logs = db.query(DecisionAuditLog).filter(DecisionAuditLog.repair_order_id == "RO-1042").all()
    assert any(l.manager_decision == "Approved" for l in logs)

    # Duplicate approval must be rejected
    with pytest.raises(ValueError, match="Duplicate action prevented"):
        process_approval_action(db, "RO-1042", action="Approve")


def test_manager_rejection_triggers_reevaluation_and_exhaustion_escalates(test_db_session):
    db, _, _ = test_db_session
    first = run_resolution_cycle(db, "RO-1042")
    assert first["ranked_options"][0]["source_name"] == "North branch"

    # Reject Option A -> agent must re-plan and recommend Option B (Supplier X)
    after_first_reject = process_approval_action(
        db,
        repair_order_id="RO-1042",
        action="Reject",
        selected_option_id=first["recommended_option_id"],
        reason="North branch driver unavailable",
    )
    assert after_first_reject["status"] == "Pending Approval"
    assert after_first_reject["ranked_options"][0]["source_name"] == "Supplier X"

    # Reject Option B -> no valid options left -> must escalate
    after_second_reject = process_approval_action(
        db,
        repair_order_id="RO-1042",
        action="Reject",
        selected_option_id=after_first_reject["recommended_option_id"],
        reason="24h ETA too long for waiting customer",
    )
    assert after_second_reject["status"] == "Escalated"
    order = db.query(ServiceOrder).filter(ServiceOrder.repair_order_id == "RO-1042").first()
    assert order.order_status == "Escalated"


def test_fastapi_end_to_end_endpoints(api_client):
    client, _ = api_client

    # Health check & overview analytics
    assert client.get("/health").status_code == 200
    overview = client.get("/api/analytics/overview").json()
    assert overview["kpis"]["total_orders"] >= 15

    # Resolve RO-1042 via REST API
    res = client.post("/api/agent/resolve/RO-1042", json={})
    assert res.status_code == 200
    data = res.json()
    assert data["ranked_options"][0]["source_name"] == "North branch"
    assert data["ranked_options"][0]["final_score_2dp"] == 0.90

    # Simulate ETA change to 30h via PATCH /api/inventory/branches/{id}
    patch_res = client.patch(
        "/api/inventory/branches/BI-NORTH-01",
        json={"estimated_delivery_hours": 30.0, "trigger_reevaluation_for_order": "RO-1042"},
    )
    assert patch_res.status_code == 200
    reeval = patch_res.json()["reevaluation"]
    assert reeval["ranked_options"][0]["source_name"] == "Supplier X"
    assert reeval["ranked_options"][0]["final_score_2dp"] == 0.74

    # Edit & approve via REST API
    opt_id = reeval["ranked_options"][0]["option_id"]
    app_res = client.post(
        "/api/approvals/RO-1042",
        json={"action": "Approve", "selected_option_id": opt_id, "reason": "API test approval"},
    )
    assert app_res.status_code == 200
    assert app_res.json()["status"] == "Approved"


def test_stale_approval_and_stock_guard(api_client):
    client, sessions = api_client
    first = client.post('/api/agent/resolve/RO-1042', json={}).json()
    stale = client.post('/api/approvals/RO-1042', json={'action':'Approve','expected_updated_at':'stale'})
    assert stale.status_code == 400
    db = sessions()
    rec = db.query(BranchInventory).filter_by(inventory_id='BI-NORTH-01').one()
    rec.quantity_available = 0
    db.commit()
    db.close()
    failed = client.post('/api/approvals/RO-1042', json={'action':'Approve','expected_updated_at':first['updated_at']})
    assert failed.status_code == 400
    assert 'no longer sufficient' in failed.json()['detail']
    assert client.get('/api/approvals/pending').json()['pending_approvals']


def test_current_revision_approval(api_client):
    client, _ = api_client
    first = client.post('/api/agent/resolve/RO-1042', json={}).json()
    payload = {'action':'Approve','expected_updated_at':first['updated_at'],'selected_option_id':first['recommended_option_id']}
    assert client.post('/api/approvals/RO-1042', json=payload).status_code == 200
    assert client.post('/api/approvals/RO-1042', json=payload).status_code == 400
