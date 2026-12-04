"""Deterministic Compatibility Validation Engine.

Safety-critical rule:
- Never guess compatibility via an LLM.
- Missing fitment data or unapproved suppliers/alternates MUST be rejected.
- All compatibility mappings in this prototype are simulated synthetic rules.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from backend.models import FitmentRule, Part, ServiceOrder


def validate_candidate_fitment(
    db: Session,
    order: ServiceOrder,
    requested_part: Part | None,
    candidate: dict[str, Any],
) -> dict[str, Any]:
    """Validate a candidate sourcing option against vehicle specs and structured fitment rules."""
    candidate_part_id = candidate.get("candidate_part_id")
    candidate_part = db.query(Part).filter(Part.part_id == candidate_part_id).first()

    # Check missing part metadata
    if not requested_part or not candidate_part:
        return {
            "option_id": candidate["option_id"],
            "candidate_part_id": candidate_part_id,
            "compatibility_status": "Insufficient compatibility data",
            "fitment_score": 0.0,
            "approval_reference": "None (Missing part master record)",
            "is_compatible": False,
            "is_valid_option": False,
            "rejection_reason": "Missing required part catalog or fitment metadata.",
        }

    # Check supplier approval status
    if candidate.get("source_type") == "Supplier Order" and not candidate.get("approved_supplier", False):
        return {
            "option_id": candidate["option_id"],
            "candidate_part_id": candidate_part_id,
            "compatibility_status": "Unapproved supplier",
            "fitment_score": 0.0,
            "approval_reference": "Rejected - Unapproved Supplier",
            "is_compatible": False,
            "is_valid_option": False,
            "rejection_reason": f"Supplier '{candidate.get('source_name')}' is not an approved supplier.",
        }

    # Check stock sufficiency gate
    qty_avail = int(candidate.get("quantity_available", 0))
    req_qty = int(order.required_quantity)
    if qty_avail < req_qty:
        # Still determine fitment status for transparency, but mark option invalid
        fitment_info = _evaluate_fitment_rules(db, order, requested_part, candidate_part)
        return {
            "option_id": candidate["option_id"],
            "candidate_part_id": candidate_part_id,
            "compatibility_status": fitment_info["compatibility_status"],
            "fitment_score": fitment_info["fitment_score"],
            "approval_reference": fitment_info["approval_reference"],
            "is_compatible": fitment_info["is_compatible"],
            "is_valid_option": False,
            "rejection_reason": (
                f"Insufficient stock: available {qty_avail} < required {req_qty}."
            ),
        }

    fitment_info = _evaluate_fitment_rules(db, order, requested_part, candidate_part)
    is_valid = fitment_info["is_compatible"]
    rejection_reason = None if is_valid else fitment_info["reason"]

    return {
        "option_id": candidate["option_id"],
        "candidate_part_id": candidate_part_id,
        "compatibility_status": fitment_info["compatibility_status"],
        "fitment_score": fitment_info["fitment_score"],
        "approval_reference": fitment_info["approval_reference"],
        "is_compatible": fitment_info["is_compatible"],
        "is_valid_option": is_valid,
        "rejection_reason": rejection_reason,
    }


def _evaluate_fitment_rules(
    db: Session,
    order: ServiceOrder,
    requested_part: Part,
    candidate_part: Part,
) -> dict[str, Any]:
    """Apply deterministic vehicle & fitment-rule matching."""
    vehicle_matches_requested = (
        requested_part.compatible_vehicle_make.lower() == order.vehicle_make.lower()
        and requested_part.compatible_vehicle_model.lower() == order.vehicle_model.lower()
        and requested_part.compatible_vehicle_year == order.vehicle_year
        and requested_part.compatible_vehicle_variant.lower() == order.vehicle_variant.lower()
    )

    # Check explicit structured FitmentRule first
    rule = (
        db.query(FitmentRule)
        .filter(
            FitmentRule.requested_part_id == requested_part.part_id,
            FitmentRule.candidate_part_id == candidate_part.part_id,
            FitmentRule.vehicle_make == order.vehicle_make,
            FitmentRule.vehicle_model == order.vehicle_model,
            FitmentRule.vehicle_year == order.vehicle_year,
            FitmentRule.vehicle_variant == order.vehicle_variant,
        )
        .first()
    )

    if rule:
        status = rule.compatibility_status
        if status == "Exact OEM match":
            return {
                "compatibility_status": "Exact OEM match",
                "fitment_score": 1.0,
                "approval_reference": f"{rule.rule_id} ({rule.approval_reference})",
                "is_compatible": True,
                "reason": None,
            }
        if status == "Approved alternate":
            return {
                "compatibility_status": "Approved alternate",
                "fitment_score": round(float(rule.fitment_score or 0.8), 2),
                "approval_reference": f"{rule.rule_id} ({rule.approval_reference})",
                "is_compatible": True,
                "reason": None,
            }
        return {
            "compatibility_status": status,
            "fitment_score": 0.0,
            "approval_reference": f"{rule.rule_id} ({rule.approval_reference})",
            "is_compatible": False,
            "reason": f"Rejected by fitment rule {rule.rule_id}: {status} ({rule.approval_reference}).",
        }

    # Exact same OEM part number & vehicle specs match
    if candidate_part.part_id == requested_part.part_id and vehicle_matches_requested:
        return {
            "compatibility_status": "Exact OEM match",
            "fitment_score": 1.0,
            "approval_reference": "OEM Direct Vehicle Spec Match (Simulated)",
            "is_compatible": True,
            "reason": None,
        }

    # If candidate specifies a different vehicle make/model/year/variant -> Incompatible
    candidate_vehicle_mismatch = (
        candidate_part.compatible_vehicle_make.lower() != order.vehicle_make.lower()
        or candidate_part.compatible_vehicle_model.lower() != order.vehicle_model.lower()
        or candidate_part.compatible_vehicle_year != order.vehicle_year
        or candidate_part.compatible_vehicle_variant.lower() != order.vehicle_variant.lower()
    )
    if candidate_vehicle_mismatch:
        return {
            "compatibility_status": "Incompatible",
            "fitment_score": 0.0,
            "approval_reference": "Vehicle Make/Model/Year/Variant Mismatch",
            "is_compatible": False,
            "reason": (
                f"Incompatible vehicle spec: part fits {candidate_part.compatible_vehicle_year} "
                f"{candidate_part.compatible_vehicle_make} {candidate_part.compatible_vehicle_model} "
                f"{candidate_part.compatible_vehicle_variant}, order requires {order.vehicle_year} "
                f"{order.vehicle_make} {order.vehicle_model} {order.vehicle_variant}."
            ),
        }

    # Same vehicle text fields, but unverified alternate without structured FitmentRule
    return {
        "compatibility_status": "Insufficient compatibility data",
        "fitment_score": 0.0,
        "approval_reference": "No approved fitment mapping",
        "is_compatible": False,
        "reason": (
            f"Unverified alternate '{candidate_part.part_id}': no approved FitmentRule mapping "
            f"(safety_critical={requested_part.is_safety_critical})."
        ),
    }
