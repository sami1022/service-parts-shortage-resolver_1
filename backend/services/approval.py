"""Human Approval Module: enforces human-in-the-loop signoff before simulated procurement."""

from __future__ import annotations

from typing import Any

from sqlalchemy import text, update
from sqlalchemy.orm import Session

from backend.agents.orchestrator import re_evaluate_order, serialize_execution
from backend.models import InventoryMovement, AgentExecution, BranchInventory, ServiceOrder, SupplierInventory
from backend.services.decision_logger import log_decision_event
from backend.services.scheduling import apply_approved_schedule, suggest_schedule_adjustment
from utils.helpers import safe_json_dumps, safe_json_loads, utc_now


def process_approval_action(
    db: Session,
    repair_order_id: str,
    action: str,
    selected_option_id: str | None = None,
    reason: str = "",
    apply_schedule: bool = True,
    expected_updated_at: str | None = None,
) -> dict[str, Any]:
    """Process Approve, Edit, or Reject for the latest pending recommendation."""
    if action not in {"Approve", "Edit", "Reject"}:
        raise ValueError("Unknown approval action.")
    # Serialize approval writers in the prototype SQLite database.
    if db.get_bind().dialect.name == "sqlite":
        db.execute(text("BEGIN IMMEDIATE"))
    order = (
        db.query(ServiceOrder)
        .filter(ServiceOrder.repair_order_id == repair_order_id)
        .first()
    )
    if not order:
        raise ValueError(f"Repair order '{repair_order_id}' not found.")

    execution = (
        db.query(AgentExecution)
        .filter(AgentExecution.repair_order_id == repair_order_id)
        .order_by(AgentExecution.updated_at.desc())
        .first()
    )
    if not execution:
        raise ValueError(f"No agent execution found for repair order '{repair_order_id}'.")

    if execution.status in {"Approved", "Edited & Approved"}:
        raise ValueError(
            f"Duplicate action prevented: recommendation for '{repair_order_id}' was already approved."
        )
    if execution.status != "Pending Approval":
        raise ValueError(
            f"Approval action '{action}' invalid when execution status is '{execution.status}'."
        )

    if expected_updated_at is not None and execution.updated_at.isoformat() != expected_updated_at:
        raise ValueError("Recommendation changed. Refresh and review the latest options before approving.")
    if action in {"Approve", "Reject"} and selected_option_id and selected_option_id != execution.recommended_option_id:
        raise ValueError("Recommendation changed. Refresh and review again.")
    if action == "Edit" and not selected_option_id:
        raise ValueError("Select a valid alternative first.")

    ranked_options: list[dict[str, Any]] = safe_json_loads(execution.ranked_options_json, [])
    if not ranked_options:
        raise ValueError(f"No valid ranked options available for '{repair_order_id}'.")

    activity_log: list[dict[str, Any]] = safe_json_loads(execution.activity_log_json, [])

    if action == "Reject":
        rejected_opt_id = selected_option_id or execution.recommended_option_id
        reject_reason = reason.strip() or "Manager rejected recommended sourcing option."
        activity_log.append(
            {
                "timestamp": utc_now().isoformat(),
                "cycle": execution.retry_count + 1,
                "phase": "RE-PLAN",
                "tool": "approval.reject",
                "detail": f"Manager rejected option '{rejected_opt_id}'. Reason: {reject_reason}",
            }
        )
        execution.activity_log_json = safe_json_dumps(activity_log)
        log_decision_event(
            db=db,
            repair_order_id=repair_order_id,
            selected_option=str(rejected_opt_id),
            recommendation_score=execution.recommended_score,
            recommendation_reason=reject_reason,
            manager_decision="Rejected",
            agent_execution_id=execution.agent_execution_id,
            event_type="Rejection",
        )
        db.flush()
        # Trigger RE-PLAN cycle excluding the rejected option
        return re_evaluate_order(
            db=db,
            repair_order_id=repair_order_id,
            trigger_reason=f"Manager rejected option {rejected_opt_id}: {reject_reason}",
            reject_option_id=rejected_opt_id,
        )

    # Approve or Edit
    target_id = (
        selected_option_id
        if action == "Edit" and selected_option_id
        else execution.recommended_option_id
    )
    chosen = next((opt for opt in ranked_options if opt["option_id"] == target_id), None)
    if not chosen:
        raise ValueError(
            f"Selected option '{target_id}' is not among valid ranked options for '{repair_order_id}'."
        )

    # Simulate procurement/transfer inventory deduction safely
    _deduct_simulated_inventory(db, chosen, order.required_quantity)

    # Update schedule if approved
    schedule_suggestion = safe_json_loads(execution.schedule_suggestion_json, {})
    if action == "Edit":
        runner_up = next((opt for opt in ranked_options if opt["option_id"] != target_id), None)
        schedule_suggestion = suggest_schedule_adjustment(db, order, chosen, runner_up)
        execution.schedule_suggestion_json = safe_json_dumps(schedule_suggestion)

    if apply_schedule and schedule_suggestion.get("has_proposal"):
        apply_approved_schedule(db, order, schedule_suggestion)

    decision_label = "Approved" if action == "Approve" else "Edited"
    exec_status = "Approved" if action == "Approve" else "Edited & Approved"
    order.order_status = "Approved - In Transit"

    mgr_reason = reason.strip() or (
        f"Approved simulated {chosen['source_type'].lower()} from {chosen['source_name']}."
        if action == "Approve"
        else f"Manager edited selection to {chosen['source_name']} ({chosen['candidate_part_id']})."
    )

    activity_log.append(
        {
            "timestamp": utc_now().isoformat(),
            "cycle": execution.retry_count + 1,
            "phase": "APPROVAL",
            "tool": f"approval.{action.lower()}",
            "detail": (
                f"Manager {decision_label.lower()} option '{chosen['option_id']}' "
                f"({chosen['source_name']}, score {chosen['final_score']:.2f}). "
                f"Simulated procurement recorded; schedule updated={apply_schedule}."
            ),
        }
    )

    execution.status = exec_status
    execution.recommended_option_id = chosen["option_id"]
    execution.recommended_score = chosen["final_score"]
    execution.activity_log_json = safe_json_dumps(activity_log)
    execution.updated_at = utc_now()

    log_decision_event(
        db=db,
        repair_order_id=repair_order_id,
        selected_option=f"{chosen['source_name']} - {chosen['candidate_part_id']} (Simulated)",
        recommendation_score=chosen["final_score"],
        recommendation_reason=mgr_reason,
        manager_decision=decision_label,
        agent_execution_id=execution.agent_execution_id,
        event_type="Approval",
    )
    db.commit()
    return serialize_execution(execution)


def _deduct_simulated_inventory(db: Session, option: dict[str, Any], qty: int) -> None:
    """Safely deduct simulated stock upon human approval (never places real orders)."""
    if qty <= 0:
        raise ValueError("Required quantity must be positive.")
    if option["source_type"] == "Branch Transfer":
        model, key = BranchInventory, BranchInventory.inventory_id == option["inventory_record_id"]
    elif option["source_type"] == "Supplier Order":
        model, key = SupplierInventory, SupplierInventory.id == int(option["inventory_record_id"])
    else:
        raise ValueError("Unsupported simulated procurement source.")
    rec = db.query(model).filter(key).first()
    before = rec.quantity_available if rec else 0
    result = db.execute(update(model).where(key, model.quantity_available >= qty).values(
        quantity_available=model.quantity_available - qty, last_updated=utc_now()
    ))
    if result.rowcount != 1:
        raise ValueError(f"Simulated stock at {option['source_name']} is no longer sufficient. Re-evaluate the order.")
    db.flush()
    db.add(InventoryMovement(source="Branch" if model is BranchInventory else "Supplier", record_id=str(option["inventory_record_id"]), part_id=option["candidate_part_id"], before=before, after=before-qty, reason="Approved procurement"))
    db.flush()
