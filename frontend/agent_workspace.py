"""Page 3: Agent Workspace — OBSERVE->PLAN->ACT->EVALUATE->RE-PLAN & simulation controls."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from frontend.api_client import ApiError, ResolverApiClient
from frontend.styles import render_page_header, status_badge


from html import escape


def apply_workspace_styles():
    st.markdown("""<style>
    .aw-header {background:linear-gradient(110deg,#292D33,#1D1F23);border:1px solid #41464E;border-left:4px solid #FB923C;border-radius:14px;padding:24px;margin-bottom:20px}
    .aw-kicker {color:#FB923C;font-size:12px;font-weight:700;letter-spacing:1.5px}
    .aw-grid {display:grid;grid-template-columns:repeat(auto-fit,minmax(110px,1fr));gap:10px;margin:12px 0 22px}
    .aw-card {background:#25282D;border:1px solid #41464E;border-radius:12px;padding:16px;overflow-wrap:anywhere;color:#F5F5F5}
    .aw-card:hover {border-color:#FB923C}
    .aw-muted {color:#A1A1AA;font-size:12px}
    .aw-value {font-size:23px;font-weight:700;margin:8px 0}
    .aw-track {height:8px;background:#41464E;border-radius:8px;overflow:hidden;margin:10px 0}
    div[data-testid="stTabs"] button[aria-selected="true"] {color:#FB923C!important}
    </style>""", unsafe_allow_html=True)


def render_workspace_header():
    st.markdown("""<div class="aw-header"><div class="aw-kicker">SERVICEPARTS AI / AGENT INTELLIGENCE</div><h2>Agent Resolution Workspace</h2><div class="aw-muted">Investigate shortages, evaluate compatible sources and generate actionable recommendations.</div></div>""", unsafe_allow_html=True)
    steps = [("🔍", "OBSERVE", "Detect shortage"), ("🧠", "PLAN", "Identify sources"), ("⚙️", "ACT", "Evaluate options"), ("📊", "EVALUATE", "Rank decisions"), ("🔄", "RE-PLAN", "Adapt to changes")]
    st.markdown("#### Agent Resolution Workflow")
    cards = ''.join(f'<div class="aw-card" style="text-align:center"><div class="aw-kicker">STEP {i:02}</div><div class="aw-value">{icon}</div><strong>{name}</strong><div class="aw-muted">{desc}</div></div>' for i,(icon,name,desc) in enumerate(steps,1))
    st.markdown(f'<div class="aw-grid">{cards}</div>', unsafe_allow_html=True)
    st.caption("Workflow stages — not a live execution indicator.")


def workspace_metric(label, value, detail, icon, color="#FB923C"):
    st.markdown(f'<div class="aw-card" style="min-height:142px"><div>{icon}</div><div class="aw-muted">{escape(str(label))}</div><div class="aw-value" style="color:{color}">{escape(str(value))}</div><div class="aw-muted">{escape(str(detail))}</div></div>', unsafe_allow_html=True)


def render_source_card(option, recommended=False):
    accent = "#4ADE80" if recommended else "#FB923C"
    label = "TOP-RANKED OPTION" if recommended else "ALTERNATIVE SOURCE"
    score = float(option.get("final_score") or 0)
    pct = max(0, min(100, score * 100))
    cost = float(option.get("total_cost") or 0)
    eta = float(option.get("eta_hours") or 0)
    def safe(key):
        return escape(str(option.get(key, "Unavailable")))
    metrics = ''.join(f'<div style="background:#17191C;padding:10px;border-radius:8px;text-align:center"><div class="aw-value">{value}</div><div class="aw-muted">{name}</div></div>' for name,value in [("Total cost",f"${cost:,.2f}"),("ETA",f"{eta:g}h"),("Weighted score",f"{score:.2f}")])
    st.markdown(f'<div class="aw-card" style="border-top:3px solid {accent}"><div class="aw-kicker" style="color:{accent}">{label}</div><div class="aw-value">{safe("source_name")}</div><div class="aw-muted">{safe("source_type")} · {safe("candidate_part_id")}</div><div class="aw-grid">{metrics}</div><div class="aw-muted">Weighted decision score · {pct:.0f}/100</div><div class="aw-track"><div style="height:100%;width:{pct}%;background:{accent}"></div></div><strong>Fitment:</strong> {safe("compatibility_status")}<br><strong>Available stock:</strong> {safe("quantity_available")}</div>', unsafe_allow_html=True)


def render_agent_workspace_page(client: ResolverApiClient) -> None:
    apply_workspace_styles()
    render_workspace_header()

    try:
        orders_resp = client.get_orders()
    except ApiError as exc:
        st.error(f"Failed to load orders: {exc}")
        return

    orders = orders_resp.get("orders", [])
    if not orders:
        st.info("No repair orders found.")
        return

    order_ids = [o["repair_order_id"] for o in orders]
    preferred = st.session_state.get("selected_order_id", "RO-1042")
    default_idx = order_ids.index(preferred) if preferred in order_ids else 0

    top_c1, top_c2 = st.columns([2, 1])
    selected_order_id = top_c1.selectbox(
        "Target Repair Order",
        order_ids,
        index=default_idx,
        key="workspace_order_selector",
    )
    st.session_state["selected_order_id"] = selected_order_id

    try:
        detail = client.get_order_detail(selected_order_id)
    except ApiError as exc:
        st.error(f"Could not inspect {selected_order_id}: {exc}")
        return

    order = detail["order"]
    execution = detail.get("latest_execution")

    # Configurable ranking weights
    with st.expander("Configure Ranking Formula Weights (must sum to 100%)", expanded=False):
        w1, w2, w3, w4 = st.columns(4)
        w_speed = w1.number_input("Speed Weight (%)", min_value=0, max_value=100, value=40, step=5)
        w_cost = w2.number_input("Cost Weight (%)", min_value=0, max_value=100, value=25, step=5)
        w_fit = w3.number_input("Fit Weight (%)", min_value=0, max_value=100, value=20, step=5)
        w_rel = w4.number_input("Reliability Weight (%)", min_value=0, max_value=100, value=15, step=5)
        total_pct = w_speed + w_cost + w_fit + w_rel
        if total_pct != 100:
            st.error(f"Weights currently sum to {total_pct}%. They must equal 100%.")

    weights_payload = {
        "speed": w_speed / 100.0,
        "cost": w_cost / 100.0,
        "fit": w_fit / 100.0,
        "reliability": w_rel / 100.0,
    }

    st.markdown("#### Repair Order Intelligence")
    s1, s2, s3, s4 = st.columns(4)
    with s1:
        workspace_metric("Repair Order", order["repair_order_id"], order["service_urgency"], "📋")
    with s2:
        workspace_metric("Required Part", order["required_part_id"], order["required_part_name"], "⚙️", "#F5F5F5")
    with s3:
        workspace_metric("Home Stock / Need", f"{order['home_stock']} / {order['required_quantity']}", f"Shortage: {order['shortage_quantity']}", "📦", "#F87171" if order["shortage_quantity"] > 0 else "#4ADE80")
    with s4:
        workspace_metric("Workshop Bay", order["workshop_bay"], f"Technician: {order['technician_id']}", "🔧", "#93C5FD")

    st.markdown(
        f"**Vehicle:** {order['vehicle_year']} {order['vehicle_make']} "
        f"{order['vehicle_model']} {order['vehicle_variant']} &nbsp;|&nbsp; "
        f"**Status:** {status_badge(order['order_status'])}",
        unsafe_allow_html=True,
    )

    # Prominent Resolve Shortage action buttons
    act_col1, act_col2, act_col3 = st.columns([1.4, 1.4, 2])
    resolve_disabled = (w_speed + w_cost + w_fit + w_rel) != 100
    if act_col1.button(
        "Resolve Shortage",
        type="primary",
        disabled=resolve_disabled,
        use_container_width=True,
    ):
        try:
            execution = client.resolve_order(
                selected_order_id,
                {"weights": weights_payload, "max_retries": 3, "trigger_reason": "Agent Workspace Resolve"},
            )
            st.success(f"Agent completed cycle for {selected_order_id} (Status: {execution['status']}).")
            st.rerun()
        except ApiError as exc:
            st.error(f"Resolution error: {exc}")

    if execution and act_col2.button(
        "Re-Evaluate Options",
        disabled=resolve_disabled,
        use_container_width=True,
    ):
        try:
            execution = client.reevaluate_order(
                selected_order_id,
                {"weights": weights_payload, "trigger_reason": "Manual workspace re-evaluation"},
            )
            st.success(f"Re-evaluation complete (Cycle #{execution['retry_count'] + 1}).")
            st.rerun()
        except ApiError as exc:
            st.error(f"Re-evaluation error: {exc}")

    if execution:
        act_col3.markdown(
            f"**Execution ID:** `{execution['agent_execution_id']}` &nbsp;|&nbsp; "
            f"**Agent State:** {status_badge(execution['status'])} &nbsp;|&nbsp; "
            f"**Retries:** `{execution['retry_count']}/{execution['max_retries']}`",
            unsafe_allow_html=True,
        )

    if not execution:
        st.info("Click **Resolve Shortage** above to run the `OBSERVE -> PLAN -> ACT -> EVALUATE` agent workflow.")
        return

    # Recommendation summary: concise decision factors plus the agent's full explanation.
    if execution["status"] == "Escalated":
        st.markdown(
            f'<div class="escalation-box"><strong>ESCALATION TRIGGERED</strong><br>{execution["explanation"]}</div>',
            unsafe_allow_html=True,
        )
    else:
        ranked_for_reasoning = execution.get("ranked_options", [])
        rejected_for_reasoning = execution.get("rejected_options", [])

        st.subheader("Why the Agent Made This Decision")
        if ranked_for_reasoning:
            recommended = ranked_for_reasoning[0]
            alternative = ranked_for_reasoning[1] if len(ranked_for_reasoning) > 1 else None

            comparison_rows = [{
                "Decision factor": "Total cost",
                "Recommended option": f"${float(recommended.get('total_cost') or 0):,.2f}",
                "Alternative": (
                    f"${float(alternative.get('total_cost') or 0):,.2f}"
                    if alternative else "Not available"
                ),
            }, {
                "Decision factor": "Estimated delivery",
                "Recommended option": f"{float(recommended.get('eta_hours') or 0):g} hours",
                "Alternative": (
                    f"{float(alternative.get('eta_hours') or 0):g} hours"
                    if alternative else "Not available"
                ),
            }, {
                "Decision factor": "Fitment",
                "Recommended option": str(recommended.get("compatibility_status", "Not specified")),
                "Alternative": (
                    str(alternative.get("compatibility_status", "Not specified"))
                    if alternative else "Not available"
                ),
            }, {
                "Decision factor": "Weighted score",
                "Recommended option": f"{float(recommended.get('final_score') or 0):.2f}",
                "Alternative": (
                    f"{float(alternative.get('final_score') or 0):.2f}"
                    if alternative else "Not available"
                ),
            }]
            st.dataframe(
                pd.DataFrame(comparison_rows),
                use_container_width=True,
                hide_index=True,
            )

            reasons = []
            if alternative:
                eta_gap = float(alternative.get("eta_hours") or 0) - float(recommended.get("eta_hours") or 0)
                cost_gap = float(recommended.get("total_cost") or 0) - float(alternative.get("total_cost") or 0)
                if str(recommended.get("compatibility_status", "")).lower() != str(alternative.get("compatibility_status", "")).lower():
                    reasons.append(
                        f"{recommended.get('source_name', 'Recommended source')} has "
                        f"{recommended.get('compatibility_status', 'the selected fitment')} fitment, "
                        f"compared with {alternative.get('compatibility_status', 'the alternative fitment')}."
                    )
                if eta_gap > 0:
                    reasons.append(
                        f"It is approximately {eta_gap:g} hours faster than the alternative."
                    )
                if cost_gap > 0:
                    reasons.append(
                        f"It costs ${cost_gap:,.2f} more, so the recommendation prioritizes the stronger overall operational fit rather than lowest price alone."
                    )
                elif cost_gap < 0:
                    reasons.append(
                        f"It is ${abs(cost_gap):,.2f} cheaper than the alternative."
                    )
            reasons.append(
                f"It achieved the highest weighted score ({float(recommended.get('final_score') or 0):.2f}) among the valid options."
            )

            st.markdown("**Agent's reasoning**")
            for reason in reasons:
                st.markdown(f"- {reason}")

        if rejected_for_reasoning:
            st.info(
                f"Safety and compatibility checks rejected {len(rejected_for_reasoning)} "
                f"candidate(s) before ranking."
            )

        with st.expander("View full agent explanation"):
            st.write(execution.get("explanation", "No additional explanation was recorded."))

    # Modern sourcing decision cards
    ranked_summary = execution.get("ranked_options", [])
    if ranked_summary:
        st.subheader("Intelligent Sourcing Decision")
        if execution["status"] == "Escalated":
            st.warning("Ranked candidates only — execution requires escalation.")
        best_col, alt_col = st.columns(2)
        with best_col:
            render_source_card(ranked_summary[0], recommended=True)
        with alt_col:
            if len(ranked_summary) > 1:
                render_source_card(ranked_summary[1])
            else:
                st.info("No second valid sourcing option is available.")
        st.caption("Compatibility checks precede ranking. Ranking does not constitute procurement approval.")
        st.divider()

    # Tabs for detailed agent reasoning & simulation
    tab_rank, tab_compat, tab_plan, tab_sched, tab_sim, tab_logs = st.tabs(
        [
            "📊 Rankings",
            "🛡️ Compatibility",
            "🔍 Search Plan",
            "📅 Scheduling",
            "🔄 Replanning",
            "📜 Activity Log",
        ]
    )

    with tab_rank:
        ranked = execution.get("ranked_options", [])
        if ranked:
            rank_df = pd.DataFrame(ranked)[
                [
                    "rank",
                    "source_name",
                    "source_type",
                    "candidate_part_id",
                    "compatibility_status",
                    "quantity_available",
                    "eta_hours",
                    "part_cost",
                    "logistics_cost",
                    "total_cost",
                    "speed_score_2dp",
                    "cost_score_2dp",
                    "fit_score_2dp",
                    "reliability_score_2dp",
                    "final_score",
                ]
            ].rename(
                columns={
                    "rank": "Rank",
                    "source_name": "Source",
                    "source_type": "Type",
                    "candidate_part_id": "Part ID",
                    "compatibility_status": "Fitment",
                    "quantity_available": "Stock",
                    "eta_hours": "ETA (h)",
                    "part_cost": "Part ($)",
                    "logistics_cost": "Transfer/Freight ($)",
                    "total_cost": "Total ($)",
                    "speed_score_2dp": "Speed",
                    "cost_score_2dp": "Cost",
                    "fit_score_2dp": "Fit",
                    "reliability_score_2dp": "Reliability",
                    "final_score": "Weighted Score",
                }
            )
            st.dataframe(rank_df, use_container_width=True, hide_index=True)

            # Visual score comparison
            fig = go.Figure()
            labels = [f"#{r['rank']} {r['source_name']}" for r in ranked]
            for metric, name, color in [
                ("speed_score", "Speed", "#60A5FA"),
                ("cost_score", "Cost", "#94A3B8"),
                ("fit_score", "Fitment", "#4ADE80"),
                ("reliability_score", "Reliability", "#A78BFA"),
                ("final_score", "Weighted Score", "#FB923C"),
            ]:
                fig.add_trace(
                    go.Bar(
                        name=name,
                        x=labels,
                        y=[r[metric] for r in ranked],
                        text=[f"{r[metric]:.2f}" for r in ranked],
                        textposition="inside",
                        textfont=dict(color="#17191C", size=10),
                        marker_color=color,
                    )
                )
            fig.update_layout(
                barmode="group",
                yaxis=dict(
                    range=[0, 1.1],
                    title=dict(text="Normalized Score (0–1)", font=dict(color="#D1D5DB", size=12)),
                    tickfont=dict(color="#D1D5DB", size=11),
                    gridcolor="rgba(255, 255, 255, 0.12)",
                    zerolinecolor="rgba(255, 255, 255, 0.20)",
                ),
                xaxis=dict(
                    title=None,
                    tickfont=dict(color="#E5E7EB", size=11),
                    showgrid=False,
                    zeroline=False,
                ),
                legend=dict(
                    orientation="h", yanchor="bottom", y=1.02,
                    xanchor="right", x=1,
                    font=dict(color="#E5E7EB", size=11),
                    bgcolor="rgba(0,0,0,0)",
                ),
                font=dict(family="Arial, sans-serif", color="#E5E7EB", size=12),
                plot_bgcolor="rgba(0,0,0,0)",
                paper_bgcolor="rgba(0,0,0,0)",
                margin=dict(l=55, r=20, t=55, b=45),
                bargap=0.22,
                bargroupgap=0.08,
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.warning("No valid options passed deterministic gating.")

    with tab_compat:
        compat = execution.get("compatibility_results", [])
        if compat:
            c_df = pd.DataFrame(compat)[
                [
                    "source_name",
                    "candidate_part_id",
                    "quantity_available",
                    "compatibility_status",
                    "fitment_score",
                    "approval_reference",
                    "is_valid_option",
                    "rejection_reason",
                ]
            ]
            st.dataframe(c_df, use_container_width=True, hide_index=True)
        rejected = execution.get("rejected_options", [])
        if rejected:
            st.markdown("**Rejected Candidates (Gated Before Scoring)**")
            for r in rejected:
                st.error(
                    f"**{r['source_name']}** (`{r['candidate_part_id']}`) — "
                    f"{r['compatibility_status']}: {r['rejection_reason']}"
                )

    with tab_plan:
        col_p1, col_p2 = st.columns(2)
        with col_p1:
            st.markdown("**Prioritized Search Plan**")
            plan_df = pd.DataFrame(execution.get("search_plan", []))
            if not plan_df.empty:
                st.dataframe(plan_df, use_container_width=True, hide_index=True)
        with col_p2:
            st.markdown("**Sources Actually Queried**")
            src_df = pd.DataFrame(execution.get("sources_searched", []))
            if not src_df.empty:
                st.dataframe(
                    src_df[
                        ["step", "source_name", "source_type", "query_status", "quantity_found", "eta_hours", "total_cost"]
                    ],
                    use_container_width=True,
                    hide_index=True,
                )

    with tab_sched:
        sched = execution.get("schedule_suggestion", {})
        st.info(sched.get("recommendation_note", "No scheduling note available."))
        sc1, sc2 = st.columns(2)
        with sc1:
            st.markdown("**Current Workshop Schedule**")
            if sched.get("current_schedule"):
                st.json(sched["current_schedule"])
            else:
                st.write("No existing schedule slot.")
        with sc2:
            st.markdown("**Proposed Schedule Adjustment (Requires Approval)**")
            if sched.get("proposed_schedule"):
                st.json(sched["proposed_schedule"])
            else:
                st.write("No proposed slot available.")

    with tab_sim:
        from frontend.replanning_demo import render_replanning_demo
        render_replanning_demo(client, order, execution)
        st.markdown(
            '<div class="sim-banner">Modify simulated branch/supplier ETA, stock, or reliability below to watch the agent re-plan and recalculate scores live.</div>',
            unsafe_allow_html=True,
        )
        # Quick RO-1042 demo toggle if viewing RO-1042
        if selected_order_id == "RO-1042":
            q1, q2 = st.columns(2)
            if q1.button("Simulate RO-1042 North Branch ETA = 30h", use_container_width=True):
                client.update_branch_inventory(
                    "BI-NORTH-01",
                    {"estimated_delivery_hours": 30.0, "trigger_reevaluation_for_order": "RO-1042"},
                )
                st.rerun()
            if q2.button("Restore RO-1042 North Branch ETA = 4h", use_container_width=True):
                client.update_branch_inventory(
                    "BI-NORTH-01",
                    {"estimated_delivery_hours": 4.0, "trigger_reevaluation_for_order": "RO-1042"},
                )
                st.rerun()

        branches = [
            b
            for b in client.get_branch_inventory().get("branch_inventory", [])
            if b["part_id"] == order["required_part_id"] and not b["is_home_branch"]
        ]
        suppliers = [
            s
            for s in client.get_supplier_inventory().get("supplier_inventory", [])
            if s["part_id"] == order["required_part_id"]
        ]

        sim_c1, sim_c2 = st.columns(2)
        with sim_c1:
            st.markdown("**Simulate Branch Inventory / ETA Change**")
            if branches:
                b_map = {f"{b['branch_name']} ({b['inventory_id']})": b for b in branches}
                b_choice = st.selectbox("Select Branch Record", list(b_map.keys()))
                b_rec = b_map[b_choice]
                new_b_qty = st.number_input("Branch Quantity", min_value=0, value=int(b_rec["quantity_available"]), key="sim_b_qty")
                new_b_eta = st.number_input("Branch ETA (hours)", min_value=0.0, value=float(b_rec["estimated_delivery_hours"]), step=1.0, key="sim_b_eta")
                if st.button("Apply Branch Change & Re-Evaluate", key="btn_sim_branch"):
                    client.update_branch_inventory(
                        b_rec["inventory_id"],
                        {
                            "quantity_available": int(new_b_qty),
                            "estimated_delivery_hours": float(new_b_eta),
                            "trigger_reevaluation_for_order": selected_order_id,
                        },
                    )
                    st.rerun()
            else:
                st.caption("No non-home branch inventory records carry this part.")

        with sim_c2:
            st.markdown("**Simulate Supplier Inventory / ETA / Reliability Change**")
            if suppliers:
                s_map = {
                    f"{s['supplier_name']} ({s['alternate_part_id'] or s['part_id']})": s
                    for s in suppliers
                }
                s_choice = st.selectbox("Select Supplier Record", list(s_map.keys()))
                s_rec = s_map[s_choice]
                new_s_qty = st.number_input("Supplier Quantity", min_value=0, value=int(s_rec["quantity_available"]), key="sim_s_qty")
                new_s_eta = st.number_input("Supplier ETA (hours)", min_value=0.0, value=float(s_rec["estimated_delivery_hours"]), step=1.0, key="sim_s_eta")
                new_s_rel = st.slider("Supplier Reliability", 0.0, 1.0, float(s_rec["reliability_rate"]), 0.01, key="sim_s_rel")
                if st.button("Apply Supplier Change & Re-Evaluate", key="btn_sim_supplier"):
                    client.update_supplier_inventory(
                        s_rec["id"],
                        {
                            "quantity_available": int(new_s_qty),
                            "estimated_delivery_hours": float(new_s_eta),
                            "reliability_rate": float(new_s_rel),
                            "trigger_reevaluation_for_order": selected_order_id,
                        },
                    )
                    st.rerun()
            else:
                st.caption("No supplier records carry this part.")

    with tab_logs:
        logs = execution.get("activity_log", [])
        if logs:
            log_df = pd.DataFrame(logs)
            st.dataframe(log_df, use_container_width=True, hide_index=True)
        else:
            st.info("No activity log entries recorded.")

    # Quick approval link when pending
    if execution["status"] == "Pending Approval":
        st.markdown("---")
        if st.button("Proceed to Approval Center for Sign-Off", type="primary"):
            st.session_state["nav_page"] = "Approval Center"
            st.rerun()
