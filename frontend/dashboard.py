"""Page 1: Overview Dashboard — live operational KPIs and Plotly analytics."""

from __future__ import annotations

from html import escape

import pandas as pd
import plotly.express as px
import streamlit as st

from frontend.api_client import ApiError, ResolverApiClient
from frontend.styles import render_page_header

GRAPHITE_PALETTE = ["#9A3412", "#FB923C", "#FDBA74", "#94A3B8", "#A1A1AA", "#F87171"]


def render_overview_page(client: ResolverApiClient) -> None:
    st.markdown('<div class="overview-heading"><div class="eyebrow">OPERATIONS COMMAND CENTER</div><h1>Operations Overview</h1><p>Monitor shortages, inventory and agent decisions.</p><span class="demo-tag">● SIMULATED ENVIRONMENT</span></div>', unsafe_allow_html=True)

    try:
        data = client.get_overview()
    except ApiError as exc:
        st.error(f"Failed to load overview analytics: {exc}")
        return

    kpis = data["kpis"]
    metrics = [
        ("▤", "Total repair orders", kpis["total_orders"], "#FB923C"),
        ("▣", "Open shortages", kpis["open_shortages"], "#FB923C"),
        ("!", "Critical / waiting", kpis["critical_shortages"], "#F87171"),
        ("✓", "Resolved / in transit", kpis["resolved_shortages"], "#4ADE80"),
        ("◷", "Pending approvals", kpis["pending_approvals"], "#FACC15"),
        ("↗", "Average simulated ETA", f"{kpis['avg_resolution_hours']:.1f}h", "#93C5FD"),
    ]
    cards = ''.join(f'<div class="overview-kpi" style="--accent:{color}"><span class="kpi-icon">{icon}</span><strong>{escape(str(value))}</strong><small>{label}</small></div>' for icon, label, value, color in metrics)
    st.markdown(f'<div class="overview-grid">{cards}</div>', unsafe_allow_html=True)

    if kpis.get("escalated_count", 0) > 0:
        alert, action = st.columns([4, 1])
        with alert:
            st.markdown(f'<div class="overview-alert"><strong>⚠ Attention required</strong><p>{int(kpis["escalated_count"])} repair order(s) require Inventory Manager escalation.</p></div>', unsafe_allow_html=True)
        with action:
            if st.button("View repair orders", use_container_width=True):
                st.session_state["nav_page"] = "Repair Orders"
                st.rerun()

    col_left, col_right = st.columns(2)

    with col_left:
        st.subheader("Repair Order Status Breakdown")
        status_df = pd.DataFrame(data.get("status_distribution", []))
        if not status_df.empty:
            fig_status = px.bar(
                status_df,
                x="count",
                y="status",
                orientation="h",
                color="status",
                color_discrete_map={"Blocked - Shortage":"#FB923C", "Pending Approval":"#FACC15", "Escalated":"#F87171", "Resolved":"#4ADE80", "Approved - In Transit":"#4ADE80", "In Progress":"#94A3B8"},
                text="count",
            )
            fig_status.update_layout(
                showlegend=False,
                plot_bgcolor="#2C3036",
                paper_bgcolor="#2C3036",
                font_color="#F5F5F5",
                margin=dict(l=20, r=20, t=20, b=30),
                height=310,
                font=dict(size=13),
                xaxis_title="Orders",
                yaxis_title="",
                yaxis=dict(autorange="reversed"),
            )
            fig_status.update_traces(textposition="auto", textfont=dict(color="#17191C", size=14))
            st.plotly_chart(fig_status, use_container_width=True, config={"displayModeBar": False})
        else:
            st.info("No repair order status data available.")

    with col_right:
        st.subheader("Shortages by Urgency")
        urg_df = pd.DataFrame(data.get("shortage_by_urgency", []))
        cat_df = pd.DataFrame(data.get("shortage_by_category", []))
        if not urg_df.empty:
            fig_urg = px.pie(
                urg_df,
                names="urgency",
                values="count",
                hole=0.72,
                color="urgency",
                color_discrete_map={"High":"#FB923C", "Customer Waiting":"#FACC15", "Critical":"#F87171", "Standard":"#94A3B8"},
            )
            fig_urg.update_layout(
                paper_bgcolor="#2C3036",
                font_color="#F5F5F5",
                margin=dict(l=20, r=20, t=20, b=30),
                height=310,
                font=dict(size=13),
            )
            fig_urg.add_annotation(text=f"<b>{int(urg_df['count'].sum())}</b><br>Shortages", x=0.5, y=0.5, showarrow=False, font=dict(size=20, color="#F5F5F5"))
            fig_urg.update_traces(textinfo="percent", textposition="inside", insidetextfont=dict(color="#17191C", size=13))
            st.plotly_chart(fig_urg, use_container_width=True, config={"displayModeBar": False})
        elif not cat_df.empty:
            fig_cat = px.bar(cat_df, x="category", y="count", color_discrete_sequence=["#FB923C"])
            st.plotly_chart(fig_cat, use_container_width=True)
        else:
            st.success("All shortages currently resolved!")

    col_b1, col_b2 = st.columns([1.2, 1.0])

    with col_b1:
        st.subheader("Dealership Branch Inventory Overview")
        branch_df = pd.DataFrame(data.get("branch_overview", []))
        if not branch_df.empty:
            fig_branch = px.bar(
                branch_df,
                x="branch_name",
                y="total_units",
                color="avg_eta_hours",
                color_continuous_scale=["#FB923C", "#9A3412"],
                text="total_units",
                labels={"total_units": "Total Units", "branch_name": "Branch", "avg_eta_hours": "Avg ETA (h)"},
            )
            fig_branch.update_layout(
                plot_bgcolor="#2C3036",
                paper_bgcolor="#2C3036",
                font_color="#F5F5F5",
                margin=dict(l=20, r=20, t=20, b=30),
                height=310,
                font=dict(size=13),
            )
            st.plotly_chart(fig_branch, use_container_width=True)

    with col_b2:
        st.subheader("Shortages by Part Category")
        cat_df = pd.DataFrame(data.get("shortage_by_category", []))
        if not cat_df.empty:
            fig_cat = px.bar(
                cat_df,
                x="count",
                y="category",
                orientation="h",
                text="count",
                color_discrete_sequence=["#FDBA74"],
            )
            fig_cat.update_layout(
                plot_bgcolor="#2C3036",
                paper_bgcolor="#2C3036",
                font_color="#F5F5F5",
                margin=dict(l=20, r=20, t=20, b=30),
                height=310,
                font=dict(size=13),
                xaxis_title="Blocked Orders",
                yaxis_title="",
            )
            st.plotly_chart(fig_cat, use_container_width=True)
        else:
            st.info("No blocked orders by category.")

    st.subheader("Recent Agent & Manager Activity")
    recent_df = pd.DataFrame(data.get("recent_activity", []))
    if not recent_df.empty:
        recent_df["recommendation_score"] = recent_df["recommendation_score"].apply(
            lambda x: f"{x:.2f}" if pd.notnull(x) else "—"
        )
        st.dataframe(
            recent_df[
                [
                    "decision_timestamp",
                    "repair_order_id",
                    "event_type",
                    "selected_option",
                    "recommendation_score",
                    "manager_decision",
                ]
            ],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No recent agent activity recorded yet.")
