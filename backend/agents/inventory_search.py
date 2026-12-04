"""Inventory Search Agent: plans and executes prioritized multi-source searches."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from backend.models import BranchInventory, FitmentRule, Part, ServiceOrder, SupplierInventory


def build_search_plan(db: Session, order: ServiceOrder, shortage_qty: int) -> list[dict[str, Any]]:
    """Plan which branches and suppliers to query and in what priority order.

    Prioritization factors:
    - Order urgency (Customer Waiting / Critical prioritize shortest ETA branches first)
    - Part availability (records carrying requested part or mapped alternates)
    - Delivery time & distance (nearby branches before distant hubs)
    - Supplier reliability (higher historical on-time rate prioritized)
    """
    is_urgent = order.service_urgency in {"Customer Waiting", "Critical"}
    plan: list[dict[str, Any]] = []

    # Candidate alternate part IDs from fitment rules (so search can discover alternates)
    mapped_rules = (
        db.query(FitmentRule)
        .filter(FitmentRule.requested_part_id == order.required_part_id)
        .all()
    )
    candidate_part_ids = {order.required_part_id}
    for rule in mapped_rules:
        candidate_part_ids.add(rule.candidate_part_id)

    # Plan branch sources
    branches = (
        db.query(BranchInventory)
        .filter(
            BranchInventory.is_home_branch.is_(False),
            BranchInventory.part_id.in_(candidate_part_ids),
        )
        .all()
    )
    branch_sorted = sorted(
        branches,
        key=lambda b: (
            0 if b.quantity_available >= order.required_quantity else 1,
            b.estimated_delivery_hours if is_urgent else b.transfer_cost,
            b.distance_km,
            -b.reliability_rate,
        ),
    )

    # Plan supplier sources
    suppliers = (
        db.query(SupplierInventory)
        .filter(SupplierInventory.part_id == order.required_part_id)
        .all()
    )
    supplier_sorted = sorted(
        suppliers,
        key=lambda s: (
            0 if s.approved_supplier else 1,
            0 if s.quantity_available >= order.required_quantity else 1,
            s.estimated_delivery_hours if is_urgent else (s.unit_cost + s.freight_cost),
            -s.reliability_rate,
        ),
    )

    step_idx = 1
    if is_urgent:
        # Query fastest nearby branches first for urgent / customer waiting orders
        for b in branch_sorted:
            plan.append(
                {
                    "step": step_idx,
                    "source_type": "Branch Transfer",
                    "source_id": b.branch_id,
                    "source_name": b.branch_name,
                    "inventory_ref": b.inventory_id,
                    "target_part_id": b.part_id,
                    "priority_reason": (
                        f"Urgency '{order.service_urgency}': nearest OEM branch "
                        f"({b.distance_km:.0f} km, ETA {b.estimated_delivery_hours:.1f}h, "
                        f"rel {b.reliability_rate:.2f})"
                    ),
                }
            )
            step_idx += 1

        for s in supplier_sorted:
            plan.append(
                {
                    "step": step_idx,
                    "source_type": "Supplier Order",
                    "source_id": s.supplier_id,
                    "source_name": s.supplier_name,
                    "inventory_ref": str(s.id),
                    "target_part_id": s.alternate_part_id or s.part_id,
                    "priority_reason": (
                        f"Supplier check (approved={s.approved_supplier}, "
                        f"ETA {s.estimated_delivery_hours:.1f}h, rel {s.reliability_rate:.2f})"
                    ),
                }
            )
            step_idx += 1
    else:
        # Balanced search across branches and cost-effective approved suppliers
        combined: list[tuple[float, dict[str, Any]]] = []
        for b in branch_sorted:
            sort_key = b.estimated_delivery_hours * 0.5 + (b.unit_cost + b.transfer_cost) * 0.05
            combined.append(
                (
                    sort_key,
                    {
                        "source_type": "Branch Transfer",
                        "source_id": b.branch_id,
                        "source_name": b.branch_name,
                        "inventory_ref": b.inventory_id,
                        "target_part_id": b.part_id,
                        "priority_reason": (
                            f"Branch transfer check ({b.distance_km:.0f} km, "
                            f"ETA {b.estimated_delivery_hours:.1f}h, stock={b.quantity_available})"
                        ),
                    },
                )
            )
        for s in supplier_sorted:
            sort_key = (
                s.estimated_delivery_hours * 0.5
                + (s.unit_cost + s.freight_cost) * 0.05
                + (0 if s.approved_supplier else 1000)
            )
            combined.append(
                (
                    sort_key,
                    {
                        "source_type": "Supplier Order",
                        "source_id": s.supplier_id,
                        "source_name": s.supplier_name,
                        "inventory_ref": str(s.id),
                        "target_part_id": s.alternate_part_id or s.part_id,
                        "priority_reason": (
                            f"Supplier check (approved={s.approved_supplier}, "
                            f"total est ${(s.unit_cost * order.required_quantity + s.freight_cost):.2f}, "
                            f"rel {s.reliability_rate:.2f})"
                        ),
                    },
                )
            )
        combined.sort(key=lambda pair: pair[0])
        for _, entry in combined:
            entry["step"] = step_idx
            plan.append(entry)
            step_idx += 1

    return plan


def execute_inventory_search(
    db: Session,
    order: ServiceOrder,
    search_plan: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Execute planned queries against branch & supplier inventory records.

    Returns (candidate_options, sources_searched_log).
    """
    candidates: list[dict[str, Any]] = []
    sources_searched: list[dict[str, Any]] = []

    parts_by_id = {p.part_id: p for p in db.query(Part).all()}

    for step in search_plan:
        source_type = step["source_type"]
        if source_type == "Branch Transfer":
            record = (
                db.query(BranchInventory)
                .filter(BranchInventory.inventory_id == step["inventory_ref"])
                .first()
            )
            if not record:
                sources_searched.append(
                    {**step, "query_status": "Not Found", "quantity_found": 0}
                )
                continue

            part = parts_by_id.get(record.part_id)
            part_cost = round(record.unit_cost * order.required_quantity, 2)
            logistics_cost = round(record.transfer_cost, 2)
            total_cost = round(part_cost + logistics_cost, 2)
            option_id = f"BRANCH-{record.branch_id}-{record.part_id}"

            sources_searched.append(
                {
                    **step,
                    "query_status": "Queried",
                    "quantity_found": record.quantity_available,
                    "eta_hours": record.estimated_delivery_hours,
                    "total_cost": total_cost,
                }
            )
            candidates.append(
                {
                    "option_id": option_id,
                    "label": f"{record.branch_name} ({part.part_type if part else 'OEM'} Transfer)",
                    "source_type": "Branch Transfer",
                    "source_id": record.branch_id,
                    "source_name": record.branch_name,
                    "inventory_record_id": record.inventory_id,
                    "candidate_part_id": record.part_id,
                    "candidate_part_name": part.part_name if part else record.part_id,
                    "part_number": part.part_number if part else "",
                    "part_type": part.part_type if part else "OEM",
                    "quantity_available": record.quantity_available,
                    "required_quantity": order.required_quantity,
                    "unit_cost": round(record.unit_cost, 2),
                    "part_cost": part_cost,
                    "logistics_cost": logistics_cost,
                    "logistics_label": "Transfer cost",
                    "total_cost": total_cost,
                    "eta_hours": round(record.estimated_delivery_hours, 2),
                    "distance_km": round(record.distance_km, 1),
                    "reliability_rate": round(record.reliability_rate, 4),
                    "approved_supplier": True,
                    "search_step": step["step"],
                }
            )

        elif source_type == "Supplier Order":
            sup_id = int(step["inventory_ref"])
            record = (
                db.query(SupplierInventory)
                .filter(SupplierInventory.id == sup_id)
                .first()
            )
            if not record:
                sources_searched.append(
                    {**step, "query_status": "Not Found", "quantity_found": 0}
                )
                continue

            candidate_part_id = record.alternate_part_id or record.part_id
            part = parts_by_id.get(candidate_part_id)
            part_cost = round(record.unit_cost * order.required_quantity, 2)
            logistics_cost = round(record.freight_cost, 2)
            total_cost = round(part_cost + logistics_cost, 2)
            option_id = f"SUP-{record.supplier_id}-{candidate_part_id}"

            sources_searched.append(
                {
                    **step,
                    "query_status": "Queried",
                    "quantity_found": record.quantity_available,
                    "eta_hours": record.estimated_delivery_hours,
                    "total_cost": total_cost,
                }
            )
            candidates.append(
                {
                    "option_id": option_id,
                    "label": (
                        f"{record.supplier_name} "
                        f"({'Alternate' if record.alternate_part_id else 'OEM'} Order)"
                    ),
                    "source_type": "Supplier Order",
                    "source_id": record.supplier_id,
                    "source_name": record.supplier_name,
                    "inventory_record_id": str(record.id),
                    "candidate_part_id": candidate_part_id,
                    "candidate_part_name": part.part_name if part else candidate_part_id,
                    "part_number": part.part_number if part else "",
                    "part_type": "Alternate" if record.alternate_part_id else (part.part_type if part else "OEM"),
                    "quantity_available": record.quantity_available,
                    "required_quantity": order.required_quantity,
                    "unit_cost": round(record.unit_cost, 2),
                    "part_cost": part_cost,
                    "logistics_cost": logistics_cost,
                    "logistics_label": "Freight cost",
                    "total_cost": total_cost,
                    "eta_hours": round(record.estimated_delivery_hours, 2),
                    "distance_km": None,
                    "reliability_rate": round(record.reliability_rate, 4),
                    "approved_supplier": bool(record.approved_supplier),
                    "search_step": step["step"],
                }
            )

    return candidates, sources_searched
