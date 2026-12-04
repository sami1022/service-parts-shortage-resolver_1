"""Read-only simulated impact metrics; no historical baseline is assumed."""
from backend.models import AgentExecution, DecisionAuditLog
from utils.helpers import safe_json_loads


def calculate_impact(db, baseline_cost, baseline_eta):
    executions = db.query(AgentExecution).order_by(AgentExecution.updated_at.desc(), AgentExecution.agent_execution_id).all()
    latest = {}
    for ex in executions:
        latest.setdefault(ex.repair_order_id, ex)
    rows = []
    approved = {'Approved', 'Edited & Approved'}
    for ex in latest.values():
        if ex.status not in approved:
            continue
        chosen = next((r for r in safe_json_loads(ex.ranked_options_json, []) if r.get('option_id') == ex.recommended_option_id), None)
        if not chosen or chosen.get('total_cost') is None or chosen.get('eta_hours') is None:
            continue
        cost, eta = float(chosen['total_cost']), float(chosen['eta_hours'])
        rows.append(dict(order=ex.repair_order_id, source=chosen['source_name'], cost=cost, eta=eta,
                         cost_delta=round(baseline_cost-cost, 2), eta_delta=round(baseline_eta-eta, 2)))
    logs = db.query(DecisionAuditLog).filter(DecisionAuditLog.event_type.in_(['Approval','Rejection'])).all()
    approvals = sum(l.event_type == 'Approval' for l in logs)
    replanned = [e for e in latest.values() if e.retry_count > 0]
    resolved = approved | {'Resolved - Home Stock'}
    def rate(n,d):
        return round(100*n/d,1) if d else None
    return dict(rows=rows, tracked_orders=len(latest), approved_orders=sum(e.status in approved for e in latest.values()),
                resolution_rate=rate(sum(e.status in resolved for e in latest.values()),len(latest)),
                approval_rate=rate(approvals,len(logs)), manager_decisions=len(logs), replanned_orders=len(replanned),
                replan_rate=rate(sum(e.status in resolved for e in replanned),len(replanned)),
                cost_delta=round(sum(r['cost_delta'] for r in rows),2), eta_delta=round(sum(r['eta_delta'] for r in rows),2))
