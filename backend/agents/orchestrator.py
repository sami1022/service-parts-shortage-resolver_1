"""Agent Orchestrator implementing OBSERVE -> PLAN -> ACT -> EVALUATE -> RE-PLAN."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from backend.agents.inventory_search import build_search_plan, execute_inventory_search
from backend.agents.recommendation_agent import build_recommendation_explanation
from backend.agents.shortage_detection import inspect_repair_order
from backend.models import AgentExecution, Part, ServiceOrder
from backend.schemas import WeightConfig
from backend.services.compatibility import validate_candidate_fitment
from backend.services.decision_logger import log_decision_event
from backend.services.ranking import rank_sourcing_options
from backend.services.scheduling import suggest_schedule_adjustment
from utils.helpers import generate_id, safe_json_dumps, safe_json_loads, utc_now


def serialize_execution(execution: AgentExecution) -> dict[str, Any]:
    """Convert an AgentExecution ORM row into an API-ready dictionary."""
    return {
        "agent_execution_id": execution.agent_execution_id,
        "repair_order_id": execution.repair_order_id,
        "status": execution.status,
        "retry_count": execution.retry_count,
        "max_retries": execution.max_retries,
        "recommended_option_id": execution.recommended_option_id,
        "recommended_score": execution.recommended_score,
        "explanation": execution.explanation,
        "weights": safe_json_loads(execution.weights_json, {}),
        "search_plan": safe_json_loads(execution.search_plan_json, []),
        "sources_searched": safe_json_loads(execution.sources_searched_json, []),
        "compatibility_results": safe_json_loads(execution.compatibility_results_json, []),
        "ranked_options": safe_json_loads(execution.ranked_options_json, []),
        "rejected_options": safe_json_loads(execution.rejected_options_json, []),
        "excluded_option_ids": safe_json_loads(execution.excluded_option_ids_json, []),
        "schedule_suggestion": safe_json_loads(execution.schedule_suggestion_json, {}),
        "activity_log": safe_json_loads(execution.activity_log_json, []),
        "created_at": execution.created_at,
        "updated_at": execution.updated_at,
    }


def run_resolution_cycle(
    db: Session,
    repair_order_id: str,
    weights: WeightConfig | None = None,
    max_retries: int = 3,
    trigger_reason: str = "Initial shortage resolution",
    excluded_option_ids: list[str] | None = None,
    previous_execution: AgentExecution | None = None,
) -> dict[str, Any]:
    """Execute the full OBSERVE -> PLAN -> ACT -> EVALUATE -> RE-PLAN cycle."""
    cfg = weights or WeightConfig()
    order = (
        db.query(ServiceOrder)
        .filter(ServiceOrder.repair_order_id == repair_order_id)
        .first()
    )
    if not order:
        raise ValueError(f"Repair order '{repair_order_id}' not found.")

    if order.order_status in {"Approved - In Transit", "Resolved", "Completed"}:
        raise ValueError(
            f"Repair order '{repair_order_id}' is already in terminal/active state '{order.order_status}'."
        )

    now_iso = utc_now().isoformat()
    exec_id = (
        previous_execution.agent_execution_id
        if previous_execution
        else generate_id("EXEC")
    )
    retry_count = (previous_execution.retry_count + 1) if previous_execution else 0
    prior_logs = (
        safe_json_loads(previous_execution.activity_log_json, [])
        if previous_execution
        else []
    )
    prior_scores = (
        {
            opt["option_id"]: opt["final_score"]
            for opt in safe_json_loads(previous_execution.ranked_options_json, [])
        }
        if previous_execution
        else {}
    )
    excluded_set = set(excluded_option_ids or [])
    if previous_execution and excluded_option_ids is None:
        excluded_set = set(safe_json_loads(previous_execution.excluded_option_ids_json, []))

    activity_log: list[dict[str, Any]] = list(prior_logs)

    def _log(phase: str, tool: str, detail: str) -> None:
        activity_log.append(
            {
                "timestamp": utc_now().isoformat(),
                "cycle": retry_count + 1,
                "phase": phase,
                "tool": tool,
                "detail": detail,
            }
        )

    # Check retry guard on re-plan
    if previous_execution and retry_count > max_retries:
        order.order_status = "Escalated"
        escalation_msg = (
            f"Maximum retry limit ({max_retries}) reached for {repair_order_id}. "
            f"Escalating to Inventory Manager and notifying Service Advisor."
        )
        _log("RE-PLAN", "retry_guard", escalation_msg)
        previous_execution.status = "Escalated"
        previous_execution.retry_count = retry_count
        previous_execution.recommended_option_id = None
        previous_execution.recommended_score = None
        previous_execution.ranked_options_json = "[]"
        previous_execution.explanation = escalation_msg
        previous_execution.activity_log_json = safe_json_dumps(activity_log)
        previous_execution.updated_at = utc_now()
        log_decision_event(
            db=db,
            repair_order_id=repair_order_id,
            selected_option="Escalation - Max Retries Reached",
            recommendation_score=None,
            recommendation_reason=escalation_msg,
            manager_decision="Escalated",
            agent_execution_id=exec_id,
            event_type="Escalation",
        )
        db.commit()
        return serialize_execution(previous_execution)

    # PHASE 1: OBSERVE
    observed = inspect_repair_order(db, repair_order_id)
    assert observed is not None
    requested_part = db.query(Part).filter(Part.part_id == order.required_part_id).first()

    _log(
        "OBSERVE",
        "shortage_detection.inspect_repair_order",
        (
            f"Trigger: {trigger_reason}. Order {repair_order_id} requires {order.required_quantity}x "
            f"{observed['required_part_name']} ({order.required_part_id}). Home stock={observed['home_stock']}, "
            f"shortage={observed['shortage_quantity']}, urgency={order.service_urgency}, bay={order.workshop_bay}."
        ),
    )

    if observed["shortage_quantity"] == 0:
        msg = (
            f"Home dealership now has sufficient stock ({observed['home_stock']} >= "
            f"{order.required_quantity}) for {repair_order_id}. No external sourcing required."
        )
        _log("EVALUATE", "shortage_detection.check", msg)
        order.order_status = "In Progress"
        execution = _upsert_execution(
            db=db,
            existing=previous_execution,
            exec_id=exec_id,
            repair_order_id=repair_order_id,
            status="Resolved - Home Stock",
            retry_count=retry_count,
            max_retries=max_retries,
            recommended_option_id="HOME-STOCK",
            recommended_score=1.0,
            explanation=msg,
            cfg=cfg,
            search_plan=[],
            sources_searched=[],
            compatibility_results=[],
            ranked_options=[],
            rejected_options=[],
            excluded_set=excluded_set,
            schedule_suggestion=suggest_schedule_adjustment(db, order, None),
            activity_log=activity_log,
        )
        log_decision_event(
            db=db,
            repair_order_id=repair_order_id,
            selected_option=f"Home Dealership Stock ({order.required_part_id})",
            recommendation_score=1.0,
            recommendation_reason=msg,
            manager_decision="Auto-Resolved",
            agent_execution_id=exec_id,
            event_type="Resolution",
        )
        db.commit()
        return serialize_execution(execution)

    # PHASE 2: PLAN
    search_plan = build_search_plan(db, order, observed["shortage_quantity"])
    _log(
        "PLAN",
        "inventory_search.build_search_plan",
        f"Planned {len(search_plan)} prioritized source queries based on urgency '{order.service_urgency}', "
        f"distance, ETA, and reliability.",
    )

    # PHASE 3: ACT
    candidates, sources_searched = execute_inventory_search(db, order, search_plan)
    _log(
        "ACT",
        "inventory_search.execute_inventory_search",
        f"Queried {len(sources_searched)} inventory sources and retrieved {len(candidates)} candidate options.",
    )

    # Deterministic Compatibility Validation
    candidates_with_validation: list[tuple[dict[str, Any], dict[str, Any]]] = []
    compatibility_results: list[dict[str, Any]] = []
    for cand in candidates:
        val = validate_candidate_fitment(db, order, requested_part, cand)
        candidates_with_validation.append((cand, val))
        compatibility_results.append(
            {
                "option_id": cand["option_id"],
                "source_name": cand["source_name"],
                "candidate_part_id": cand["candidate_part_id"],
                "quantity_available": cand["quantity_available"],
                **val,
            }
        )

    valid_count = sum(1 for _, v in candidates_with_validation if v["is_valid_option"])
    _log(
        "ACT",
        "compatibility.validate_candidate_fitment",
        f"Validated {len(compatibility_results)} options deterministically: {valid_count} passed gating, "
        f"{len(compatibility_results) - valid_count} failed fitment/stock/approval gates.",
    )

    # Weighted Ranking
    ranked_options, rejected_options = rank_sourcing_options(
        candidates_with_validation,
        weights=cfg,
        excluded_option_ids=excluded_set,
    )

    # Score delta tracking during re-evaluation
    if prior_scores and ranked_options:
        deltas = []
        for opt in ranked_options:
            old_s = prior_scores.get(opt["option_id"])
            if old_s is not None and abs(old_s - opt["final_score"]) > 0.0001:
                deltas.append(f"{opt['source_name']}: {old_s:.2f} -> {opt['final_score']:.2f}")
        if deltas:
            _log("RE-PLAN", "ranking.score_delta", "Score changes detected: " + "; ".join(deltas))

    explanation = build_recommendation_explanation(order, ranked_options, rejected_options)
    best_option = ranked_options[0] if ranked_options else None
    runner_up = ranked_options[1] if len(ranked_options) > 1 else None
    schedule_suggestion = suggest_schedule_adjustment(db, order, best_option, runner_up)

    _log(
        "ACT",
        "scheduling.suggest_schedule_adjustment",
        schedule_suggestion["recommendation_note"],
    )

    # PHASE 4: EVALUATE
    if best_option:
        status = "Pending Approval"
        order.order_status = "Pending Approval"
        rec_id = best_option["option_id"]
        rec_score = best_option["final_score"]
        _log(
            "EVALUATE",
            "orchestrator.evaluate_options",
            f"Valid leading option selected: {best_option['source_name']} (score {rec_score:.2f}). "
            f"Awaiting human manager approval before procurement.",
        )
        log_decision_event(
            db=db,
            repair_order_id=repair_order_id,
            selected_option=f"{best_option['source_name']} - {best_option['candidate_part_id']}",
            recommendation_score=rec_score,
            recommendation_reason=explanation,
            manager_decision="Pending",
            agent_execution_id=exec_id,
            event_type="Re-Evaluation" if previous_execution else "Recommendation",
        )
    else:
        status = "Escalated"
        order.order_status = "Escalated"
        rec_id = None
        rec_score = None
        _log(
            "EVALUATE",
            "orchestrator.escalate",
            "No valid sourcing options remain after gating. Escalated to Inventory Manager & Service Advisor.",
        )
        log_decision_event(
            db=db,
            repair_order_id=repair_order_id,
            selected_option="No Valid Option - Escalated",
            recommendation_score=None,
            recommendation_reason=explanation,
            manager_decision="Escalated",
            agent_execution_id=exec_id,
            event_type="Escalation",
        )

    execution = _upsert_execution(
        db=db,
        existing=previous_execution,
        exec_id=exec_id,
        repair_order_id=repair_order_id,
        status=status,
        retry_count=retry_count,
        max_retries=max_retries,
        recommended_option_id=rec_id,
        recommended_score=rec_score,
        explanation=explanation,
        cfg=cfg,
        search_plan=search_plan,
        sources_searched=sources_searched,
        compatibility_results=compatibility_results,
        ranked_options=ranked_options,
        rejected_options=rejected_options,
        excluded_set=excluded_set,
        schedule_suggestion=schedule_suggestion,
        activity_log=activity_log,
    )
    db.commit()
    return serialize_execution(execution)


def re_evaluate_order(
    db: Session,
    repair_order_id: str,
    trigger_reason: str = "Simulated inventory/ETA change",
    weights: WeightConfig | None = None,
    reject_option_id: str | None = None,
) -> dict[str, Any]:
    """Re-run agent evaluation for an order after changes or manager rejection."""
    latest = (
        db.query(AgentExecution)
        .filter(AgentExecution.repair_order_id == repair_order_id)
        .order_by(AgentExecution.updated_at.desc())
        .first()
    )
    if not latest:
        return run_resolution_cycle(
            db=db,
            repair_order_id=repair_order_id,
            weights=weights,
            trigger_reason=trigger_reason,
        )

    excluded = list(safe_json_loads(latest.excluded_option_ids_json, []))
    if reject_option_id and reject_option_id not in excluded:
        excluded.append(reject_option_id)

    cfg = weights
    if cfg is None:
        saved_w = safe_json_loads(latest.weights_json, {})
        if saved_w:
            cfg = WeightConfig(**saved_w)
        else:
            cfg = WeightConfig()

    return run_resolution_cycle(
        db=db,
        repair_order_id=repair_order_id,
        weights=cfg,
        max_retries=latest.max_retries,
        trigger_reason=trigger_reason,
        excluded_option_ids=excluded,
        previous_execution=latest,
    )


def _upsert_execution(
    db: Session,
    existing: AgentExecution | None,
    exec_id: str,
    repair_order_id: str,
    status: str,
    retry_count: int,
    max_retries: int,
    recommended_option_id: str | None,
    recommended_score: float | None,
    explanation: str,
    cfg: WeightConfig,
    search_plan: list[dict[str, Any]],
    sources_searched: list[dict[str, Any]],
    compatibility_results: list[dict[str, Any]],
    ranked_options: list[dict[str, Any]],
    rejected_options: list[dict[str, Any]],
    excluded_set: set[str],
    schedule_suggestion: dict[str, Any],
    activity_log: list[dict[str, Any]],
) -> AgentExecution:
    now = utc_now()
    weights_dict = cfg.model_dump()
    if existing:
        existing.status = status
        existing.retry_count = retry_count
        existing.max_retries = max_retries
        existing.recommended_option_id = recommended_option_id
        existing.recommended_score = recommended_score
        existing.explanation = explanation
        existing.weights_json = safe_json_dumps(weights_dict)
        existing.search_plan_json = safe_json_dumps(search_plan)
        existing.sources_searched_json = safe_json_dumps(sources_searched)
        existing.compatibility_results_json = safe_json_dumps(compatibility_results)
        existing.ranked_options_json = safe_json_dumps(ranked_options)
        existing.rejected_options_json = safe_json_dumps(rejected_options)
        existing.excluded_option_ids_json = safe_json_dumps(sorted(excluded_set))
        existing.schedule_suggestion_json = safe_json_dumps(schedule_suggestion)
        existing.activity_log_json = safe_json_dumps(activity_log)
        existing.updated_at = now
        db.flush()
        return existing

    created = AgentExecution(
        agent_execution_id=exec_id,
        repair_order_id=repair_order_id,
        status=status,
        retry_count=retry_count,
        max_retries=max_retries,
        recommended_option_id=recommended_option_id,
        recommended_score=recommended_score,
        explanation=explanation,
        weights_json=safe_json_dumps(weights_dict),
        search_plan_json=safe_json_dumps(search_plan),
        sources_searched_json=safe_json_dumps(sources_searched),
        compatibility_results_json=safe_json_dumps(compatibility_results),
        ranked_options_json=safe_json_dumps(ranked_options),
        rejected_options_json=safe_json_dumps(rejected_options),
        excluded_option_ids_json=safe_json_dumps(sorted(excluded_set)),
        schedule_suggestion_json=safe_json_dumps(schedule_suggestion),
        activity_log_json=safe_json_dumps(activity_log),
        created_at=now,
        updated_at=now,
    )
    db.add(created)
    db.flush()
    return created
