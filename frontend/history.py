"""Decision History — filterable audit trail and execution snapshots."""
from __future__ import annotations

import pandas as pd
import streamlit as st
from frontend.api_client import ApiError, ResolverApiClient
from frontend.styles import render_page_header


def render_history_page(client: ResolverApiClient) -> None:
    render_page_header(
        "Decision History & Audit Log",
        "Complete persisted trace of agent executions, recommendations, score calculations, manager decisions, and simulated inventory events.",
    )
    st.markdown('''<style>
    div[data-testid="stMetric"] {background:#2C3036;border:1px solid #41464E;border-top:3px solid #FB923C;border-radius:12px;padding:16px;}
    </style>''', unsafe_allow_html=True)
    try:
        all_orders = client.get_orders().get("orders", [])
        order_ids = ["All"] + sorted({o["repair_order_id"] for o in all_orders})
    except ApiError as exc:
        st.error(f"Failed to load orders: {exc}")
        return

    with st.container(border=True):
        st.markdown("#### Audit filters")
        f1, f2, f3 = st.columns(3)
        ro_filter = f1.selectbox("Filter by Repair Order", order_ids)
        dec_filter = f2.selectbox("Filter by Manager Decision", ["All", "Pending", "Approved", "Edited", "Rejected", "Escalated", "Auto-Resolved", "System Event"])
        evt_filter = f3.selectbox("Filter by Event Type", ["All", "Recommendation", "Re-Evaluation", "Approval", "Rejection", "Escalation", "Inventory Change", "New Supplier Added", "Resolution"])
    try:
        hist_res = client.get_history(repair_order_id=ro_filter, manager_decision=dec_filter, event_type=evt_filter)
        exec_res = client.get_executions()
    except ApiError as exc:
        st.error(f"Failed to load decision history: {exc}")
        return

    history = hist_res.get("history", [])
    executions = exec_res.get("executions", [])
    a, b, c, d = st.columns(4)
    a.metric("Filtered events", len(history))
    b.metric("Approval events", sum(h.get("event_type") == "Approval" for h in history))
    c.metric("Escalation events", sum(h.get("event_type") == "Escalation" for h in history))
    d.metric("All executions", len(executions))
    st.caption("Audit counts reflect selected filters; execution snapshots show all recorded executions.")

    def status_style(value):
        colors = {"Approved": "#4ADE80", "Auto-Resolved": "#4ADE80", "Resolved": "#4ADE80", "Completed": "#4ADE80", "Rejected": "#F87171", "Escalated": "#F87171", "Failed": "#F87171", "Pending": "#FB923C", "Edited": "#FB923C"}
        return f"color: {colors.get(str(value), '#A1A1AA')}; font-weight: 600"

    def styled(frame, column):
        styler = frame.style
        if hasattr(styler, "map"):
            return styler.map(status_style, subset=[column])
        return styler.applymap(status_style, subset=[column])

    st.subheader(f"Audit Trail ({len(history)} events)")
    if history:
        df = pd.DataFrame(history)
        headings = {"decision_timestamp": "Timestamp", "decision_id": "Decision ID", "repair_order_id": "Repair Order", "event_type": "Event", "selected_option": "Selected Option", "recommendation_score": "Score", "manager_decision": "Manager Decision", "agent_execution_id": "Execution ID", "recommendation_reason": "Reasoning"}
        view = df[list(headings)].rename(columns=headings)
        st.dataframe(styled(view, "Manager Decision"), use_container_width=True, hide_index=True)
        with st.container(border=True):
            st.markdown("#### Inspect decision reasoning")
            idx = st.selectbox("Select audit event", range(len(history)), format_func=lambda i: f"{history[i].get('decision_id')} | {history[i].get('repair_order_id')} | {history[i].get('event_type')}")
            event = history[idx]
            a, b, c = st.columns(3)
            a.caption("Manager decision")
            a.write(event.get("manager_decision") or "—")
            b.caption("Selected option")
            b.write(event.get("selected_option") or "—")
            c.caption("Recommendation score")
            score = event.get("recommendation_score")
            c.write(f"{score:.2f}" if isinstance(score, (int, float)) else str(score) if score is not None else "—")
            st.caption("Recorded reasoning")
            st.text(str(event.get("recommendation_reason") or "No reasoning recorded."))
            st.caption(f"Recorded timestamp: {event.get('decision_timestamp', '—')}")
        st.download_button("Export Filtered Audit Log (CSV)", df.to_csv(index=False).encode("utf-8"), "service_parts_decision_history.csv", "text/csv", type="primary")
    else:
        st.info("No audit records match the selected filters.")

    st.markdown("---")
    st.subheader(f"Agent Execution Snapshots ({len(executions)})")
    st.caption("All recorded executions, independent of the audit filters above.")
    if executions:
        exec_rows = [{"Execution ID": e["agent_execution_id"], "Repair Order": e["repair_order_id"], "Status": e["status"], "Retries": f"{e['retry_count']}/{e['max_retries']}", "Recommended Option": e["recommended_option_id"] or "None", "Score": f"{e['recommended_score']:.2f}" if e["recommended_score"] is not None else "—", "Updated At": e["updated_at"]} for e in executions]
        st.dataframe(styled(pd.DataFrame(exec_rows), "Status"), use_container_width=True, hide_index=True)
    else:
        st.caption("No agent executions recorded yet.")
