"""Analytics, Decision History, and Demo Reset API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.agents.shortage_detection import detect_all_shortages
from backend.database import get_db
from backend.models import (
    AgentExecution,
    BranchInventory,
    DecisionAuditLog,
    Part,
    ServiceOrder,
)
from backend.schemas import ResetDemoRequest
from data.seed_data import seed_database
from utils.helpers import safe_json_loads

router = APIRouter(prefix="/api", tags=["analytics"])


@router.get("/analytics/overview")
def get_overview_analytics(db: Session = Depends(get_db)):
    """Compute live operational KPIs and chart datasets directly from SQLite."""
    inspected_orders = detect_all_shortages(db)
    db.commit()

    total_orders = len(inspected_orders)
    open_shortages = sum(1 for o in inspected_orders if o["is_blocked"])
    critical_shortages = sum(
        1
        for o in inspected_orders
        if o["is_blocked"] and o["service_urgency"] in {"Customer Waiting", "Critical"}
    )
    resolved_shortages = sum(
        1
        for o in inspected_orders
        if o["order_status"] in {"Resolved", "Approved - In Transit", "Completed"}
    )
    escalated_count = sum(1 for o in inspected_orders if o["order_status"] == "Escalated")

    pending_approvals = (
        db.query(AgentExecution)
        .filter(AgentExecution.status == "Pending Approval")
        .count()
    )

    # Compute average simulated delivery/resolution time from approved or ranked executions
    executions = db.query(AgentExecution).all()
    eta_values: list[float] = []
    for ex in executions:
        ranked = safe_json_loads(ex.ranked_options_json, [])
        if ranked:
            chosen = next(
                (r for r in ranked if r["option_id"] == ex.recommended_option_id),
                ranked[0],
            )
            eta_values.append(float(chosen.get("eta_hours", 0.0)))
    avg_resolution_hours = round(sum(eta_values) / len(eta_values), 1) if eta_values else 0.0

    # Order status distribution
    status_counts: dict[str, int] = {}
    for o in inspected_orders:
        st = o["order_status"]
        status_counts[st] = status_counts.get(st, 0) + 1

    # Shortage distribution by urgency & category
    parts_map = {p.part_id: p for p in db.query(Part).all()}
    urgency_shortages: dict[str, int] = {}
    category_shortages: dict[str, int] = {}
    for o in inspected_orders:
        if o["is_blocked"]:
            urg = o["service_urgency"]
            urgency_shortages[urg] = urgency_shortages.get(urg, 0) + 1
            part = parts_map.get(o["required_part_id"])
            cat = part.category if part else "Other"
            category_shortages[cat] = category_shortages.get(cat, 0) + 1

    # Branch inventory summary
    branch_rows = db.query(BranchInventory).all()
    branch_summary: dict[str, dict] = {}
    for b in branch_rows:
        entry = branch_summary.setdefault(
            b.branch_name,
            {"branch_name": b.branch_name, "total_units": 0, "sku_count": 0, "avg_eta": 0.0, "_etas": []},
        )
        entry["total_units"] += b.quantity_available
        entry["sku_count"] += 1
        entry["_etas"].append(b.estimated_delivery_hours)
    branch_overview = [
        {
            "branch_name": v["branch_name"],
            "total_units": v["total_units"],
            "sku_count": v["sku_count"],
            "avg_eta_hours": round(sum(v["_etas"]) / len(v["_etas"]), 1) if v["_etas"] else 0.0,
        }
        for v in branch_summary.values()
    ]

    # Recent audit activity
    recent_logs = (
        db.query(DecisionAuditLog)
        .order_by(DecisionAuditLog.decision_timestamp.desc())
        .limit(10)
        .all()
    )

    return {
        "kpis": {
            "total_orders": total_orders,
            "open_shortages": open_shortages,
            "critical_shortages": critical_shortages,
            "resolved_shortages": resolved_shortages,
            "pending_approvals": pending_approvals,
            "escalated_count": escalated_count,
            "avg_resolution_hours": avg_resolution_hours,
        },
        "status_distribution": [
            {"status": k, "count": v} for k, v in status_counts.items()
        ],
        "shortage_by_urgency": [
            {"urgency": k, "count": v} for k, v in urgency_shortages.items()
        ],
        "shortage_by_category": [
            {"category": k, "count": v} for k, v in category_shortages.items()
        ],
        "branch_overview": branch_overview,
        "recent_activity": [
            {
                "decision_id": log.decision_id,
                "repair_order_id": log.repair_order_id,
                "selected_option": log.selected_option,
                "recommendation_score": log.recommendation_score,
                "manager_decision": log.manager_decision,
                "event_type": log.event_type,
                "decision_timestamp": log.decision_timestamp,
                "recommendation_reason": log.recommendation_reason,
            }
            for log in recent_logs
        ],
    }


@router.get("/analytics/history")
def get_decision_history(
    repair_order_id: str | None = Query(None),
    manager_decision: str | None = Query(None),
    event_type: str | None = Query(None),
    db: Session = Depends(get_db),
):
    """Return persisted decision and audit logs with optional filtering."""
    query = db.query(DecisionAuditLog)
    if repair_order_id and repair_order_id != "All":
        query = query.filter(DecisionAuditLog.repair_order_id == repair_order_id)
    if manager_decision and manager_decision != "All":
        query = query.filter(DecisionAuditLog.manager_decision == manager_decision)
    if event_type and event_type != "All":
        query = query.filter(DecisionAuditLog.event_type == event_type)

    rows = query.order_by(DecisionAuditLog.decision_timestamp.desc()).all()
    return {
        "history": [
            {
                "decision_id": r.decision_id,
                "repair_order_id": r.repair_order_id,
                "selected_option": r.selected_option,
                "recommendation_score": r.recommendation_score,
                "recommendation_reason": r.recommendation_reason,
                "manager_decision": r.manager_decision,
                "decision_timestamp": r.decision_timestamp,
                "agent_execution_id": r.agent_execution_id,
                "event_type": r.event_type,
            }
            for r in rows
        ]
    }


@router.post("/system/reset-demo")
def reset_demo_data(payload: ResetDemoRequest, db: Session = Depends(get_db)):
    """Explicitly reset SQLite database to the initial synthetic demo dataset."""
    if not payload.confirm:
        raise HTTPException(
            status_code=400,
            detail="Explicit confirmation (confirm=true) is required to reset demo data.",
        )
    seed_database(db, force=True)
    total = db.query(ServiceOrder).count()
    return {"status": "reset_complete", "seeded_orders": total}


@router.get('/analytics/impact')
def get_business_impact(baseline_cost: float = Query(100, ge=0, le=1000000),
                        baseline_eta: float = Query(48, ge=0, le=8760),
                        db: Session = Depends(get_db)):
    from backend.services.impact import calculate_impact
    return calculate_impact(db, baseline_cost, baseline_eta)
