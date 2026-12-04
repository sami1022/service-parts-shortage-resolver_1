"""Page 7: Decision History — filterable audit log, execution traces, and CSV export."""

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

    try:
        all_orders = client.get_orders().get("orders", [])
        order_ids = ["All"] + sorted({o["repair_order_id"] for o in all_orders})
    except ApiError as exc:
        st.error(f"Failed to load orders: {exc}")
        return

    f1, f2, f3 = st.columns(3)
    ro_filter = f1.selectbox("Filter by Repair Order", order_ids)
    dec_filter = f2.selectbox(
        "Filter by Manager Decision",
        ["All", "Pending", "Approved", "Edited", "Rejected", "Escalated", "Auto-Resolved", "System Event"],
    )
    evt_filter = f3.selectbox(
        "Filter by Event Type",
        ["All", "Recommendation", "Re-Evaluation", "Approval", "Rejection", "Escalation", "Inventory Change", "New Supplier Added", "Resolution"],
    )

    try:
        hist_res = client.get_history(
            repair_order_id=ro_filter,
            manager_decision=dec_filter,
            event_type=evt_filter,
        )
        exec_res = client.get_executions()
    except ApiError as exc:
        st.error(f"Failed to load decision history: {exc}")
        return

    history = hist_res.get("history", [])
    executions = exec_res.get("executions", [])

    st.subheader(f"Audit Trail ({len(history)} events)")
    if history:
        df = pd.DataFrame(history)
        st.dataframe(
            df[
                [
                    "decision_timestamp",
                    "decision_id",
                    "repair_order_id",
                    "event_type",
                    "selected_option",
                    "recommendation_score",
                    "manager_decision",
                    "agent_execution_id",
                    "recommendation_reason",
                ]
            ],
            use_container_width=True,
            hide_index=True,
        )

        csv_bytes = df.to_csv(index=False).encode("utf-8")
        st.download_button(
            label="Export Filtered Audit Log (CSV)",
            data=csv_bytes,
            file_name="service_parts_decision_history.csv",
            mime="text/csv",
            type="primary",
        )
    else:
        st.info("No audit records match the selected filters.")

    st.markdown("---")
    st.subheader(f"Agent Execution Snapshots ({len(executions)})")
    if executions:
        exec_rows = [
            {
                "Execution ID": e["agent_execution_id"],
                "Repair Order": e["repair_order_id"],
                "Status": e["status"],
                "Retries": f"{e['retry_count']}/{e['max_retries']}",
                "Recommended Option": e["recommended_option_id"] or "None",
                "Score": f"{e['recommended_score']:.2f}" if e["recommended_score"] is not None else "—",
                "Updated At": e["updated_at"],
            }
            for e in executions
        ]
        st.dataframe(pd.DataFrame(exec_rows), use_container_width=True, hide_index=True)
    else:
        st.caption("No agent executions recorded yet.")
