"""Workshop Scheduling Module: generates simulated schedule suggestions without auto-mutating."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from backend.models import ServiceOrder, WorkshopSchedule
from utils.helpers import utc_now


def suggest_schedule_adjustment(
    db: Session,
    order: ServiceOrder,
    best_option: dict[str, Any] | None,
    runner_up_option: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Inspect current bay/technician schedule and propose a post-arrival repair slot.

    NOTE: This generates a simulated proposal only. The stored WorkshopSchedule is
    never modified until explicit human manager approval.
    """
    now = utc_now().replace(minute=0, second=0, microsecond=0)
    current_entry = (
        db.query(WorkshopSchedule)
        .filter(WorkshopSchedule.repair_order_id == order.repair_order_id)
        .first()
    )

    bay_schedules = (
        db.query(WorkshopSchedule)
        .filter(WorkshopSchedule.bay_id == order.workshop_bay)
        .order_by(WorkshopSchedule.scheduled_start.asc())
        .all()
    )
    tech_schedules = (
        db.query(WorkshopSchedule)
        .filter(WorkshopSchedule.technician_id == order.technician_id)
        .order_by(WorkshopSchedule.scheduled_start.asc())
        .all()
    )

    est_hours = current_entry.estimated_repair_hours if current_entry else 2.0

    current_schedule = (
        {
            "schedule_id": current_entry.schedule_id,
            "repair_order_id": current_entry.repair_order_id,
            "bay_id": current_entry.bay_id,
            "technician_id": current_entry.technician_id,
            "scheduled_start": current_entry.scheduled_start.isoformat(),
            "scheduled_end": current_entry.scheduled_end.isoformat(),
            "estimated_repair_hours": current_entry.estimated_repair_hours,
            "schedule_status": current_entry.schedule_status,
        }
        if current_entry
        else None
    )

    if best_option is None:
        return {
            "has_proposal": False,
            "requires_approval": True,
            "bay_id": order.workshop_bay,
            "technician_id": order.technician_id,
            "current_schedule": current_schedule,
            "proposed_schedule": None,
            "recommendation_note": (
                f"No valid part ETA available. Hold {order.workshop_bay} or temporarily reassign "
                f"vehicle to holding lot pending Inventory Manager escalation."
            ),
            "bay_conflicts": len([b for b in bay_schedules if b.repair_order_id != order.repair_order_id]),
        }

    eta_hours = float(best_option["eta_hours"])
    part_arrival = now + timedelta(hours=eta_hours)
    # 15-minute parts receiving & staging buffer
    proposed_start = part_arrival + timedelta(minutes=15)

    # Check if technician or bay has another scheduled job overlapping proposed_start
    other_jobs = [
        s
        for s in (bay_schedules + tech_schedules)
        if s.repair_order_id != order.repair_order_id and s.schedule_status in {"Scheduled", "In Progress"}
    ]
    conflict_adjusted = False
    for job in sorted(other_jobs, key=lambda j: j.scheduled_start):
        proposed_end_check = proposed_start + timedelta(hours=est_hours)
        if job.scheduled_start < proposed_end_check and job.scheduled_end > proposed_start:
            proposed_start = job.scheduled_end + timedelta(minutes=15)
            conflict_adjusted = True

    proposed_end = proposed_start + timedelta(hours=est_hours)

    # Identify an alternative free bay if current bay is blocked for long ETA
    all_schedules = db.query(WorkshopSchedule).all()
    busy_bays = {
        s.bay_id
        for s in all_schedules
        if s.schedule_status in {"Scheduled", "Occupied - Waiting Parts", "In Progress"}
        and s.repair_order_id != order.repair_order_id
    }
    all_bays = ["Bay 1", "Bay 2", "Bay 3", "Bay 4", "Bay 5", "Bay 6"]
    alternate_free_bays = [b for b in all_bays if b not in busy_bays and b != order.workshop_bay]

    note_parts = [
        f"Part ETA is {eta_hours:.1f}h (est. arrival {part_arrival.strftime('%Y-%m-%d %H:%M')} UTC). "
        f"Proposed repair window in {order.workshop_bay} with {order.technician_id}: "
        f"{proposed_start.strftime('%Y-%m-%d %H:%M')} to {proposed_end.strftime('%H:%M')} ({est_hours:.1f}h)."
    ]
    if runner_up_option and float(runner_up_option["eta_hours"]) > eta_hours:
        saved_hours = float(runner_up_option["eta_hours"]) - eta_hours
        note_parts.append(
            f"Selecting {best_option['source_name']} clears {order.workshop_bay} "
            f"{saved_hours:.1f} hours earlier than {runner_up_option['source_name']}."
        )
    if conflict_adjusted:
        note_parts.append("Slot shifted after existing bay/technician appointment to prevent overlap.")
    if eta_hours >= 12.0 and alternate_free_bays:
        note_parts.append(
            f"Since ETA >= 12h, consider moving vehicle out of {order.workshop_bay} to holding area "
            f"temporarily; available bays: {', '.join(alternate_free_bays)}."
        )

    return {
        "has_proposal": True,
        "requires_approval": True,
        "bay_id": order.workshop_bay,
        "technician_id": order.technician_id,
        "part_arrival_utc": part_arrival.isoformat(),
        "current_schedule": current_schedule,
        "proposed_schedule": {
            "bay_id": order.workshop_bay,
            "technician_id": order.technician_id,
            "scheduled_start": proposed_start.isoformat(),
            "scheduled_end": proposed_end.isoformat(),
            "estimated_repair_hours": est_hours,
            "schedule_status": "Proposed (Awaiting Approval)",
        },
        "alternate_free_bays": alternate_free_bays,
        "recommendation_note": " ".join(note_parts),
    }


def apply_approved_schedule(
    db: Session,
    order: ServiceOrder,
    schedule_suggestion: dict[str, Any],
) -> WorkshopSchedule | None:
    """Apply an approved proposed schedule to the simulated WorkshopSchedule table."""
    proposed = schedule_suggestion.get("proposed_schedule")
    if not proposed:
        return None

    start_dt = datetime.fromisoformat(proposed["scheduled_start"])
    end_dt = datetime.fromisoformat(proposed["scheduled_end"])

    existing = (
        db.query(WorkshopSchedule)
        .filter(WorkshopSchedule.repair_order_id == order.repair_order_id)
        .first()
    )
    if existing:
        existing.bay_id = proposed["bay_id"]
        existing.technician_id = proposed["technician_id"]
        existing.scheduled_start = start_dt
        existing.scheduled_end = end_dt
        existing.estimated_repair_hours = float(proposed["estimated_repair_hours"])
        existing.schedule_status = "Scheduled"
        db.flush()
        return existing

    new_sch = WorkshopSchedule(
        schedule_id=f"SCH-{order.repair_order_id}",
        repair_order_id=order.repair_order_id,
        bay_id=proposed["bay_id"],
        technician_id=proposed["technician_id"],
        scheduled_start=start_dt,
        scheduled_end=end_dt,
        estimated_repair_hours=float(proposed["estimated_repair_hours"]),
        schedule_status="Scheduled",
    )
    db.add(new_sch)
    db.flush()
    return new_sch
