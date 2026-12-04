"""Human Approval Workflow API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.agents.orchestrator import serialize_execution
from backend.database import get_db
from backend.models import AgentExecution, ServiceOrder
from backend.schemas import ApprovalActionRequest
from backend.services.approval import process_approval_action

router = APIRouter(prefix="/api/approvals", tags=["approvals"])


@router.get("/pending")
def list_pending_approvals(db: Session = Depends(get_db)):
    """List all agent recommendations currently awaiting manager approval."""
    executions = (
        db.query(AgentExecution)
        .order_by(AgentExecution.updated_at.desc())
        .all()
    )
    orders_map = {o.repair_order_id: o for o in db.query(ServiceOrder).all()}
    items = []
    seen = set()
    for ex in executions:
        if ex.repair_order_id in seen:
            continue
        seen.add(ex.repair_order_id)
        if ex.status != "Pending Approval":
            continue
        order = orders_map.get(ex.repair_order_id)
        data = serialize_execution(ex)
        if order:
            data["order_summary"] = {
                "vehicle": f"{order.vehicle_year} {order.vehicle_make} {order.vehicle_model} {order.vehicle_variant}",
                "service_urgency": order.service_urgency,
                "workshop_bay": order.workshop_bay,
                "required_part_id": order.required_part_id,
                "required_quantity": order.required_quantity,
            }
        items.append(data)
    return {"pending_approvals": items}


@router.post("/{repair_order_id}")
def submit_approval_action(
    repair_order_id: str,
    payload: ApprovalActionRequest,
    db: Session = Depends(get_db),
):
    """Approve, Edit, or Reject a pending agent recommendation."""
    try:
        result = process_approval_action(
            db=db,
            repair_order_id=repair_order_id,
            action=payload.action,
            selected_option_id=payload.selected_option_id,
            reason=payload.reason,
            apply_schedule=payload.apply_schedule,
            expected_updated_at=payload.expected_updated_at,
        )
        return result
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
