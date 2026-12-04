"""Decision Logging Module: persists recommendations, approvals, rejections, and inventory events."""

from __future__ import annotations

from sqlalchemy.orm import Session

from backend.models import DecisionAuditLog
from utils.helpers import generate_id, utc_now


def log_decision_event(
    db: Session,
    repair_order_id: str,
    selected_option: str,
    recommendation_score: float | None,
    recommendation_reason: str,
    manager_decision: str,
    agent_execution_id: str,
    event_type: str = "Recommendation",
) -> DecisionAuditLog:
    """Create and persist a structured audit log entry."""
    entry = DecisionAuditLog(
        decision_id=generate_id("DEC"),
        repair_order_id=repair_order_id,
        selected_option=selected_option,
        recommendation_score=recommendation_score,
        recommendation_reason=recommendation_reason,
        manager_decision=manager_decision,
        decision_timestamp=utc_now(),
        agent_execution_id=agent_execution_id,
        event_type=event_type,
    )
    db.add(entry)
    db.flush()
    return entry
