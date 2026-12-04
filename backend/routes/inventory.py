"""Inventory, Parts Catalog, and Simulation Update API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import text
from backend.models import InventoryMovement

from backend.agents.orchestrator import re_evaluate_order
from backend.database import get_db
from backend.models import BranchInventory, FitmentRule, Part, SupplierInventory, ServiceOrder
from backend.schemas import (
    BranchInventoryUpdateRequest,
    NewSupplierOptionRequest,
    SupplierInventoryUpdateRequest,
)
from backend.services.decision_logger import log_decision_event
from utils.helpers import utc_now

router = APIRouter(prefix="/api", tags=["inventory"])


def _validate_replan_target(db, order_id, part_id):
    if not order_id:
        return
    order = db.query(ServiceOrder).filter(ServiceOrder.repair_order_id == order_id).first()
    if not order or order.required_part_id != part_id:
        raise HTTPException(400, "Replanning target must be an existing order for this part.")
    if order.order_status in {"Approved - In Transit", "Resolved", "Completed"}:
        raise HTTPException(409, "Cannot replan an already approved or completed order.")


@router.get("/parts")
def list_parts_and_fitment(db: Session = Depends(get_db)):
    """Return master parts catalog and simulated fitment rules."""
    parts = db.query(Part).order_by(Part.part_id.asc()).all()
    rules = db.query(FitmentRule).order_by(FitmentRule.rule_id.asc()).all()
    return {
        "parts": [
            {
                "part_id": p.part_id,
                "part_name": p.part_name,
                "category": p.category,
                "manufacturer": p.manufacturer,
                "part_number": p.part_number,
                "compatible_vehicle_make": p.compatible_vehicle_make,
                "compatible_vehicle_model": p.compatible_vehicle_model,
                "compatible_vehicle_year": p.compatible_vehicle_year,
                "compatible_vehicle_variant": p.compatible_vehicle_variant,
                "is_safety_critical": p.is_safety_critical,
                "part_type": p.part_type,
            }
            for p in parts
        ],
        "fitment_rules": [
            {
                "rule_id": r.rule_id,
                "requested_part_id": r.requested_part_id,
                "candidate_part_id": r.candidate_part_id,
                "vehicle_make": r.vehicle_make,
                "vehicle_model": r.vehicle_model,
                "vehicle_year": r.vehicle_year,
                "vehicle_variant": r.vehicle_variant,
                "compatibility_status": r.compatibility_status,
                "fitment_score": r.fitment_score,
                "approval_reference": r.approval_reference,
            }
            for r in rules
        ],
    }


@router.get("/inventory/branches")
def list_branch_inventory(db: Session = Depends(get_db)):
    """List all branch inventory records joined with part names."""
    parts_map = {p.part_id: p for p in db.query(Part).all()}
    rows = db.query(BranchInventory).order_by(BranchInventory.branch_id.asc()).all()
    return {
        "branch_inventory": [
            {
                "inventory_id": r.inventory_id,
                "branch_id": r.branch_id,
                "branch_name": r.branch_name,
                "part_id": r.part_id,
                "part_name": parts_map[r.part_id].part_name if r.part_id in parts_map else r.part_id,
                "part_number": parts_map[r.part_id].part_number if r.part_id in parts_map else "",
                "quantity_available": r.quantity_available,
                "distance_km": r.distance_km,
                "unit_cost": r.unit_cost,
                "transfer_cost": r.transfer_cost,
                "estimated_delivery_hours": r.estimated_delivery_hours,
                "reliability_rate": r.reliability_rate,
                "is_home_branch": r.is_home_branch,
                "last_updated": r.last_updated,
            }
            for r in rows
        ]
    }


@router.get("/inventory/suppliers")
def list_supplier_inventory(db: Session = Depends(get_db)):
    """List all supplier inventory records joined with part names."""
    parts_map = {p.part_id: p for p in db.query(Part).all()}
    rows = db.query(SupplierInventory).order_by(SupplierInventory.supplier_name.asc()).all()
    return {
        "supplier_inventory": [
            {
                "id": r.id,
                "supplier_id": r.supplier_id,
                "supplier_name": r.supplier_name,
                "part_id": r.part_id,
                "requested_part_name": parts_map[r.part_id].part_name if r.part_id in parts_map else r.part_id,
                "alternate_part_id": r.alternate_part_id,
                "supplied_part_name": (
                    parts_map[r.alternate_part_id].part_name
                    if r.alternate_part_id and r.alternate_part_id in parts_map
                    else (parts_map[r.part_id].part_name if r.part_id in parts_map else r.part_id)
                ),
                "quantity_available": r.quantity_available,
                "unit_cost": r.unit_cost,
                "freight_cost": r.freight_cost,
                "estimated_delivery_hours": r.estimated_delivery_hours,
                "reliability_rate": r.reliability_rate,
                "approved_supplier": r.approved_supplier,
                "last_updated": r.last_updated,
            }
            for r in rows
        ]
    }


@router.patch("/inventory/branches/{inventory_id}")
def update_branch_inventory(
    inventory_id: str,
    payload: BranchInventoryUpdateRequest,
    db: Session = Depends(get_db),
):
    """Update simulated branch stock, ETA, cost, or reliability and optionally re-evaluate."""
    if db.get_bind().dialect.name == "sqlite":
        db.execute(text("BEGIN IMMEDIATE"))
    rec = (
        db.query(BranchInventory)
        .filter(BranchInventory.inventory_id == inventory_id)
        .first()
    )
    if not rec:
        raise HTTPException(status_code=404, detail=f"Branch inventory '{inventory_id}' not found.")

    _validate_replan_target(db, payload.trigger_reevaluation_for_order, rec.part_id)
    before = rec.quantity_available
    changes: list[str] = []
    if payload.quantity_available is not None and payload.quantity_available != rec.quantity_available:
        changes.append(f"qty {rec.quantity_available} -> {payload.quantity_available}")
        rec.quantity_available = payload.quantity_available
    if (
        payload.estimated_delivery_hours is not None
        and payload.estimated_delivery_hours != rec.estimated_delivery_hours
    ):
        changes.append(f"ETA {rec.estimated_delivery_hours}h -> {payload.estimated_delivery_hours}h")
        rec.estimated_delivery_hours = payload.estimated_delivery_hours
    if payload.transfer_cost is not None and payload.transfer_cost != rec.transfer_cost:
        changes.append(f"transfer_cost ${rec.transfer_cost} -> ${payload.transfer_cost}")
        rec.transfer_cost = payload.transfer_cost
    if payload.unit_cost is not None and payload.unit_cost != rec.unit_cost:
        changes.append(f"unit_cost ${rec.unit_cost} -> ${payload.unit_cost}")
        rec.unit_cost = payload.unit_cost
    if payload.reliability_rate is not None and payload.reliability_rate != rec.reliability_rate:
        changes.append(f"reliability {rec.reliability_rate} -> {payload.reliability_rate}")
        rec.reliability_rate = payload.reliability_rate

    if before != rec.quantity_available:
        db.add(InventoryMovement(source="Branch", record_id=str(rec.inventory_id), part_id=rec.part_id, before=before, after=rec.quantity_available, reason="Simulated adjustment"))
    rec.last_updated = utc_now()
    db.commit()

    reeval_result = None
    if payload.trigger_reevaluation_for_order:
        change_desc = ", ".join(changes) if changes else "simulated branch update"
        log_decision_event(
            db=db,
            repair_order_id=payload.trigger_reevaluation_for_order,
            selected_option=f"{rec.branch_name} ({rec.part_id})",
            recommendation_score=None,
            recommendation_reason=f"Simulated branch inventory change: {change_desc}",
            manager_decision="System Event",
            agent_execution_id="SIM-UPDATE",
            event_type="Inventory Change",
        )
        db.commit()
        reeval_result = re_evaluate_order(
            db,
            repair_order_id=payload.trigger_reevaluation_for_order,
            trigger_reason=f"Branch {rec.branch_name} updated ({change_desc})",
        )

    return {
        "updated": {
            "inventory_id": rec.inventory_id,
            "branch_name": rec.branch_name,
            "part_id": rec.part_id,
            "quantity_available": rec.quantity_available,
            "estimated_delivery_hours": rec.estimated_delivery_hours,
            "transfer_cost": rec.transfer_cost,
            "unit_cost": rec.unit_cost,
            "reliability_rate": rec.reliability_rate,
        },
        "changes": changes,
        "reevaluation": reeval_result,
    }


@router.patch("/inventory/suppliers/{record_id}")
def update_supplier_inventory(
    record_id: int,
    payload: SupplierInventoryUpdateRequest,
    db: Session = Depends(get_db),
):
    """Update simulated supplier stock, ETA, cost, or reliability and optionally re-evaluate."""
    rec = db.query(SupplierInventory).filter(SupplierInventory.id == record_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail=f"Supplier inventory id '{record_id}' not found.")

    _validate_replan_target(db, payload.trigger_reevaluation_for_order, rec.part_id)
    before = rec.quantity_available
    changes: list[str] = []
    if payload.quantity_available is not None and payload.quantity_available != rec.quantity_available:
        changes.append(f"qty {rec.quantity_available} -> {payload.quantity_available}")
        rec.quantity_available = payload.quantity_available
    if (
        payload.estimated_delivery_hours is not None
        and payload.estimated_delivery_hours != rec.estimated_delivery_hours
    ):
        changes.append(f"ETA {rec.estimated_delivery_hours}h -> {payload.estimated_delivery_hours}h")
        rec.estimated_delivery_hours = payload.estimated_delivery_hours
    if payload.unit_cost is not None and payload.unit_cost != rec.unit_cost:
        changes.append(f"unit_cost ${rec.unit_cost} -> ${payload.unit_cost}")
        rec.unit_cost = payload.unit_cost
    if payload.freight_cost is not None and payload.freight_cost != rec.freight_cost:
        changes.append(f"freight ${rec.freight_cost} -> ${payload.freight_cost}")
        rec.freight_cost = payload.freight_cost
    if payload.reliability_rate is not None and payload.reliability_rate != rec.reliability_rate:
        changes.append(f"reliability {rec.reliability_rate} -> {payload.reliability_rate}")
        rec.reliability_rate = payload.reliability_rate
    if payload.approved_supplier is not None and payload.approved_supplier != rec.approved_supplier:
        changes.append(f"approved {rec.approved_supplier} -> {payload.approved_supplier}")
        rec.approved_supplier = payload.approved_supplier

    if before != rec.quantity_available:
        db.add(InventoryMovement(source="Supplier", record_id=str(rec.id), part_id=rec.alternate_part_id or rec.part_id, before=before, after=rec.quantity_available, reason="Simulated adjustment"))
    rec.last_updated = utc_now()
    db.commit()

    reeval_result = None
    if payload.trigger_reevaluation_for_order:
        change_desc = ", ".join(changes) if changes else "simulated supplier update"
        log_decision_event(
            db=db,
            repair_order_id=payload.trigger_reevaluation_for_order,
            selected_option=f"{rec.supplier_name} ({rec.alternate_part_id or rec.part_id})",
            recommendation_score=None,
            recommendation_reason=f"Simulated supplier inventory change: {change_desc}",
            manager_decision="System Event",
            agent_execution_id="SIM-UPDATE",
            event_type="Inventory Change",
        )
        db.commit()
        reeval_result = re_evaluate_order(
            db,
            repair_order_id=payload.trigger_reevaluation_for_order,
            trigger_reason=f"Supplier {rec.supplier_name} updated ({change_desc})",
        )

    return {
        "updated": {
            "id": rec.id,
            "supplier_id": rec.supplier_id,
            "supplier_name": rec.supplier_name,
            "part_id": rec.part_id,
            "alternate_part_id": rec.alternate_part_id,
            "quantity_available": rec.quantity_available,
            "estimated_delivery_hours": rec.estimated_delivery_hours,
            "unit_cost": rec.unit_cost,
            "freight_cost": rec.freight_cost,
            "reliability_rate": rec.reliability_rate,
            "approved_supplier": rec.approved_supplier,
        },
        "changes": changes,
        "reevaluation": reeval_result,
    }


@router.post("/inventory/suppliers")
def add_simulated_supplier_option(
    payload: NewSupplierOptionRequest,
    db: Session = Depends(get_db),
):
    """Simulate adding a new supplier inventory option and optionally re-evaluating."""
    part = db.query(Part).filter(Part.part_id == payload.part_id).first()
    if not part:
        raise HTTPException(status_code=404, detail=f"Part '{payload.part_id}' not found.")

    if payload.alternate_part_id:
        alt_part = db.query(Part).filter(Part.part_id == payload.alternate_part_id).first()
        if not alt_part:
            raise HTTPException(
                status_code=404,
                detail=f"Alternate part '{payload.alternate_part_id}' not found in catalog.",
            )

    _validate_replan_target(db, payload.trigger_reevaluation_for_order, payload.part_id)
    new_rec = SupplierInventory(
        supplier_id=payload.supplier_id,
        supplier_name=payload.supplier_name,
        part_id=payload.part_id,
        alternate_part_id=payload.alternate_part_id,
        quantity_available=payload.quantity_available,
        unit_cost=payload.unit_cost,
        freight_cost=payload.freight_cost,
        estimated_delivery_hours=payload.estimated_delivery_hours,
        reliability_rate=payload.reliability_rate,
        approved_supplier=payload.approved_supplier,
        last_updated=utc_now(),
    )
    db.add(new_rec)
    db.flush()
    db.add(InventoryMovement(source="Supplier", record_id=str(new_rec.id), part_id=new_rec.alternate_part_id or new_rec.part_id, before=0, after=new_rec.quantity_available, reason="New supplier option"))
    db.commit()
    db.refresh(new_rec)

    reeval_result = None
    if payload.trigger_reevaluation_for_order:
        log_decision_event(
            db=db,
            repair_order_id=payload.trigger_reevaluation_for_order,
            selected_option=f"{new_rec.supplier_name} ({new_rec.alternate_part_id or new_rec.part_id})",
            recommendation_score=None,
            recommendation_reason=(
                f"Simulated new supplier added: {new_rec.supplier_name}, qty={new_rec.quantity_available}, "
                f"ETA={new_rec.estimated_delivery_hours}h, unit=${new_rec.unit_cost}"
            ),
            manager_decision="System Event",
            agent_execution_id="SIM-NEW-SUP",
            event_type="New Supplier Added",
        )
        db.commit()
        reeval_result = re_evaluate_order(
            db,
            repair_order_id=payload.trigger_reevaluation_for_order,
            trigger_reason=f"New supplier option simulated: {new_rec.supplier_name}",
        )

    return {"created_id": new_rec.id, "reevaluation": reeval_result}


@router.get("/inventory/movements")
def list_movements(db: Session = Depends(get_db)):
    rows = db.query(InventoryMovement).order_by(InventoryMovement.id.desc()).limit(500).all()
    return {"movements": [{"source": r.source, "record_id": r.record_id, "part_id": r.part_id, "before": r.before, "after": r.after, "change": r.after-r.before, "reason": r.reason, "timestamp": r.timestamp} for r in rows]}
