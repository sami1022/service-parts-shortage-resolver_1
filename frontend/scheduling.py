"""Page 6: Workshop Scheduling — current bay/tech schedule vs proposed adjustments."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from frontend.api_client import ApiError, ResolverApiClient
from frontend.styles import render_page_header


def render_scheduling_page(client: ResolverApiClient) -> None:
    render_page_header(
        "Workshop Bays & Scheduling",
        "Inspect current bay/technician assignments and review proposed schedule adjustments awaiting manager approval.",
    )

    try:
        sched_res = client.get_schedule()
        pending_res = client.get_pending_approvals()
        orders_res = client.get_orders()
    except ApiError as exc:
        st.error(f"Failed to load workshop schedule: {exc}")
        return

    schedules = sched_res.get("schedules", [])
    pending = pending_res.get("pending_approvals", [])
    orders = orders_res.get("orders", [])

    # Bay & technician quick cards
    all_bays = ["Bay 1", "Bay 2", "Bay 3", "Bay 4", "Bay 5", "Bay 6"]
    bay_cols = st.columns(6)
    for idx, bay in enumerate(all_bays):
        bay_jobs = [s for s in schedules if s["bay_id"] == bay and s["schedule_status"] != "Completed"]
        if bay_jobs:
            top = bay_jobs[0]
            bay_cols[idx].metric(bay, top["repair_order_id"], top["schedule_status"])
        else:
            bay_cols[idx].metric(bay, "Available", "Free Slot")

    st.markdown("---")
    st.subheader("Current Workshop Schedule (Simulated Dealership State)")
    if schedules:
        df = pd.DataFrame(schedules)
        df["scheduled_start_dt"] = pd.to_datetime(df["scheduled_start"])
        df["scheduled_end_dt"] = pd.to_datetime(df["scheduled_end"])

        fig = px.timeline(
            df,
            x_start="scheduled_start_dt",
            x_end="scheduled_end_dt",
            y="bay_id",
            color="schedule_status",
            text="repair_order_id",
            hover_data=["technician_id", "estimated_repair_hours"],
            color_discrete_map={
                "Occupied - Waiting Parts": "#F87171",
                "Blocked": "#FB7185",
                "Scheduled": "#4ADE80",
                "Completed": "#A1A1AA",
            },
        )
        fig.update_yaxes(categoryorder="array", categoryarray=list(reversed(all_bays)))
        fig.update_layout(
            plot_bgcolor="#2C3036",
            paper_bgcolor="#2C3036",
                font_color="#F5F5F5",
            margin=dict(l=10, r=10, t=20, b=20),
            xaxis_title="Scheduled Window (UTC)",
            yaxis_title="Workshop Bay",
        )
        st.plotly_chart(fig, use_container_width=True)

        st.dataframe(
            df[
                [
                    "schedule_id",
                    "repair_order_id",
                    "bay_id",
                    "technician_id",
                    "scheduled_start",
                    "scheduled_end",
                    "estimated_repair_hours",
                    "schedule_status",
                ]
            ],
            use_container_width=True,
            hide_index=True,
        )

    st.markdown("---")
    st.subheader("Proposed Scheduling Adjustments (Requires Manager Approval)")
    st.caption(
        "Note: Proposed adjustments are simulated suggestions based on part ETA and bay availability. "
        "The workshop schedule is only updated after approval in the Approval Center."
    )

    proposals = [
        p for p in pending if p.get("schedule_suggestion", {}).get("has_proposal")
    ]
    if not proposals:
        st.info("No pending schedule proposals. Run shortage resolution on a blocked order in **Agent Workspace**.")
    else:
        rows = []
        for p in proposals:
            sug = p["schedule_suggestion"]
            cur = sug.get("current_schedule") or {}
            prop = sug.get("proposed_schedule") or {}
            rows.append(
                {
                    "Repair Order": p["repair_order_id"],
                    "Bay": prop.get("bay_id"),
                    "Technician": prop.get("technician_id"),
                    "Current Status": cur.get("schedule_status", "Unscheduled"),
                    "Proposed Start": prop.get("scheduled_start"),
                    "Proposed End": prop.get("scheduled_end"),
                    "Est. Repair (h)": prop.get("estimated_repair_hours"),
                    "Recommendation Note": sug.get("recommendation_note"),
                }
            )
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    # Technician availability overview
    st.subheader("Technician Workload Summary")
    tech_map: dict[str, dict] = {}
    for o in orders:
        t = o["technician_id"]
        entry = tech_map.setdefault(t, {"Technician": t, "Assigned Orders": 0, "Blocked by Parts": 0})
        entry["Assigned Orders"] += 1
        if o["is_blocked"]:
            entry["Blocked by Parts"] += 1
    st.dataframe(pd.DataFrame(list(tech_map.values())), use_container_width=True, hide_index=True)
