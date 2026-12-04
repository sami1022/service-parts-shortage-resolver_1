"""Service Orders and Workshop Schedule API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.agents.orchestrator import serialize_execution
from backend.agents.shortage_detection import detect_all_shortages, inspect_repair_order
from backend.database import get_db
from backend.models import AgentExecution, Part, WorkshopSchedule

router = APIRouter(prefix="/api", tags=["orders"])


@router.get("/orders")
def list_orders(
    status: str | None = Query(None),
    urgency: str | None = Query(None),
    search: str | None = Query(None),
    only_blocked: bool = Query(False),
    db: Session = Depends(get_db),
):
    """List all repair orders with live home-stock shortage detection."""
    orders = detect_all_shortages(db, only_blocked=only_blocked)
    db.commit()

    if status and status != "All":
        orders = [o for o in orders if o["order_status"] == status]
    if urgency and urgency != "All":
        orders = [o for o in orders if o["service_urgency"] == urgency]
    if search:
        term = search.strip().lower()
        orders = [
            o
            for o in orders
            if term in o["repair_order_id"].lower()
            or term in o["required_part_name"].lower()
            or term in o["vehicle_make"].lower()
            or term in o["vehicle_model"].lower()
        ]
    return {"orders": orders, "count": len(orders)}


@router.get("/orders/{repair_order_id}")
def get_order_detail(repair_order_id: str, db: Session = Depends(get_db)):
    """Get detailed information for a specific repair order."""
    inspected = inspect_repair_order(db, repair_order_id)
    if not inspected:
        raise HTTPException(status_code=404, detail=f"Repair order '{repair_order_id}' not found.")
    db.commit()

    part = db.query(Part).filter(Part.part_id == inspected["required_part_id"]).first()
    schedule = (
        db.query(WorkshopSchedule)
        .filter(WorkshopSchedule.repair_order_id == repair_order_id)
        .first()
    )
    latest_exec = (
        db.query(AgentExecution)
        .filter(AgentExecution.repair_order_id == repair_order_id)
        .order_by(AgentExecution.updated_at.desc())
        .first()
    )

    return {
        "order": inspected,
        "part": {
            "part_id": part.part_id,
            "part_name": part.part_name,
            "category": part.category,
            "manufacturer": part.manufacturer,
            "part_number": part.part_number,
            "is_safety_critical": part.is_safety_critical,
        }
        if part
        else None,
        "schedule": {
            "schedule_id": schedule.schedule_id,
            "bay_id": schedule.bay_id,
            "technician_id": schedule.technician_id,
            "scheduled_start": schedule.scheduled_start,
            "scheduled_end": schedule.scheduled_end,
            "estimated_repair_hours": schedule.estimated_repair_hours,
            "schedule_status": schedule.schedule_status,
        }
        if schedule
        else None,
        "latest_execution": serialize_execution(latest_exec) if latest_exec else None,
    }


@router.get("/schedule")
def list_workshop_schedule(db: Session = Depends(get_db)):
    """Return all workshop bay & technician schedule records."""
    rows = (
        db.query(WorkshopSchedule)
        .order_by(WorkshopSchedule.bay_id.asc(), WorkshopSchedule.scheduled_start.asc())
        .all()
    )
    schedules = [
        {
            "schedule_id": s.schedule_id,
            "repair_order_id": s.repair_order_id,
            "bay_id": s.bay_id,
            "technician_id": s.technician_id,
            "scheduled_start": s.scheduled_start,
            "scheduled_end": s.scheduled_end,
            "estimated_repair_hours": s.estimated_repair_hours,
            "schedule_status": s.schedule_status,
        }
        for s in rows
    ]
    return {"schedules": schedules}
