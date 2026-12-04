"""Shortage Detection Agent: inspects service orders against home dealership stock."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from backend.models import BranchInventory, Part, ServiceOrder
from utils.helpers import urgency_rank


def get_home_stock(db: Session, part_id: str) -> int:
    """Return available stock of a part at the home dealership branch."""
    records = (
        db.query(BranchInventory)
        .filter(BranchInventory.part_id == part_id, BranchInventory.is_home_branch.is_(True))
        .all()
    )
    return sum(max(0, r.quantity_available) for r in records)


def calculate_priority_score(urgency: str, shortage_qty: int, order_status: str) -> int:
    """Compute numeric operational priority (higher = more urgent)."""
    base_map = {
        "Customer Waiting": 100,
        "Critical": 85,
        "High": 65,
        "Standard": 40,
        "Low": 20,
    }
    score = base_map.get(urgency, 40) + min(shortage_qty * 5, 25)
    if order_status == "Escalated":
        score += 10
    return score


def inspect_repair_order(db: Session, repair_order_id: str) -> dict[str, Any] | None:
    """Observe a single repair order, check home stock, and flag shortage status."""
    order = (
        db.query(ServiceOrder)
        .filter(ServiceOrder.repair_order_id == repair_order_id)
        .first()
    )
    if not order:
        return None

    part = db.query(Part).filter(Part.part_id == order.required_part_id).first()
    home_stock = get_home_stock(db, order.required_part_id)
    shortage_qty = max(0, order.required_quantity - home_stock)
    is_terminal = order.order_status in {"Resolved", "Approved - In Transit", "Completed"}
    is_blocked = shortage_qty > 0 and not is_terminal

    if is_blocked and order.order_status == "Open":
        order.order_status = "Blocked - Shortage"
        db.flush()

    return {
        "repair_order_id": order.repair_order_id,
        "customer_id": order.customer_id,
        "vehicle_id": order.vehicle_id,
        "vehicle_make": order.vehicle_make,
        "vehicle_model": order.vehicle_model,
        "vehicle_year": order.vehicle_year,
        "vehicle_variant": order.vehicle_variant,
        "required_part_id": order.required_part_id,
        "required_part_name": part.part_name if part else order.required_part_id,
        "part_number": part.part_number if part else "",
        "is_safety_critical": bool(part.is_safety_critical) if part else False,
        "required_quantity": order.required_quantity,
        "home_stock": home_stock,
        "shortage_quantity": shortage_qty,
        "is_blocked": is_blocked,
        "priority_score": calculate_priority_score(
            order.service_urgency, shortage_qty, order.order_status
        ),
        "service_urgency": order.service_urgency,
        "workshop_bay": order.workshop_bay,
        "technician_id": order.technician_id,
        "order_status": order.order_status,
        "created_at": order.created_at,
    }


def detect_all_shortages(db: Session, only_blocked: bool = False) -> list[dict[str, Any]]:
    """Scan all service orders, compute home stock & shortages, and sort by priority."""
    orders = db.query(ServiceOrder).all()
    results: list[dict[str, Any]] = []
    for order in orders:
        inspected = inspect_repair_order(db, order.repair_order_id)
        if inspected is None:
            continue
        if only_blocked and not inspected["is_blocked"]:
            continue
        results.append(inspected)

    results.sort(
        key=lambda item: (
            0 if item["is_blocked"] else 1,
            urgency_rank(item["service_urgency"]),
            -item["priority_score"],
            item["repair_order_id"],
        )
    )
    return results
