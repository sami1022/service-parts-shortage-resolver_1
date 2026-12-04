"""Agent Orchestration and Execution API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.agents.orchestrator import (
    re_evaluate_order,
    run_resolution_cycle,
    serialize_execution,
)
from backend.database import get_db
from backend.models import AgentExecution
from backend.schemas import ReEvaluateRequest, ResolveOrderRequest

router = APIRouter(prefix="/api/agent", tags=["agent"])


@router.post("/resolve/{repair_order_id}")
def resolve_order(
    repair_order_id: str,
    payload: ResolveOrderRequest | None = None,
    db: Session = Depends(get_db),
):
    """Trigger the shortage resolver agent cycle for a repair order."""
    req = payload or ResolveOrderRequest()
    try:
        result = run_resolution_cycle(
            db=db,
            repair_order_id=repair_order_id,
            weights=req.weights,
            max_retries=req.max_retries,
            trigger_reason=req.trigger_reason,
        )
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/reevaluate/{repair_order_id}")
def reevaluate_order_endpoint(
    repair_order_id: str,
    payload: ReEvaluateRequest | None = None,
    db: Session = Depends(get_db),
):
    """Trigger a re-plan / re-evaluation cycle for an existing repair order."""
    req = payload or ReEvaluateRequest()
    try:
        result = re_evaluate_order(
            db=db,
            repair_order_id=repair_order_id,
            trigger_reason=req.trigger_reason,
            weights=req.weights,
        )
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/executions")
def list_executions(db: Session = Depends(get_db)):
    """Return all agent executions ordered by most recently updated."""
    rows = db.query(AgentExecution).order_by(AgentExecution.updated_at.desc()).all()
    return {"executions": [serialize_execution(r) for r in rows]}


@router.get("/executions/{repair_order_id}")
def get_execution_for_order(repair_order_id: str, db: Session = Depends(get_db)):
    """Return the latest agent execution for a repair order."""
    row = (
        db.query(AgentExecution)
        .filter(AgentExecution.repair_order_id == repair_order_id)
        .order_by(AgentExecution.updated_at.desc())
        .first()
    )
    if not row:
        raise HTTPException(
            status_code=404,
            detail=f"No agent execution found for repair order '{repair_order_id}'.",
        )
    return serialize_execution(row)
