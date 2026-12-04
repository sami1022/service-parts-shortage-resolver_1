"""Page 5: Approval Center — Human-in-the-loop Approve, Edit, and Reject actions."""

from __future__ import annotations

from html import escape

import pandas as pd
import streamlit as st

from frontend.api_client import ApiError, ResolverApiClient
from frontend.styles import render_page_header, status_badge


def _summary_card(label, value, detail, accent):
    st.markdown(f'<div class="ap-card" style="--accent:{accent}"><div class="ap-muted">{escape(str(label))}</div><div class="ap-value">{escape(str(value))}</div><div class="ap-muted">{escape(str(detail))}</div></div>', unsafe_allow_html=True)


def _source_card(option, recommended=False):
    accent = "#4ADE80" if recommended else "#FB923C"
    label = "TOP-RANKED SOURCE" if recommended else "NEXT-BEST SOURCE"
    score = float(option["final_score"])
    pct = max(0, min(100, score * 100))
    name = escape(str(option["source_name"]))
    part = escape(str(option["candidate_part_id"]))
    fit = escape(str(option["compatibility_status"]))
    stock = escape(str(option.get("quantity_available", "—")))
    st.markdown(f'<div class="ap-card" style="--accent:{accent}"><div class="ap-eyebrow" style="color:{accent}">{label}</div><div class="ap-value" style="font-size:21px">{name}</div><div class="ap-muted">{part}</div><div style="color:#F5F5F5;margin:14px 0;font-size:19px;font-weight:700">${option["total_cost"]:,.2f} &nbsp;·&nbsp; {option["eta_hours"]:g} h</div><div class="ap-muted">Weighted decision score: {score:.2f}</div><div class="ap-track"><div style="height:100%;width:{pct}%;background:{accent}"></div></div><div class="ap-muted">Fitment: {fit} · Stock at evaluation: {stock}</div></div>', unsafe_allow_html=True)


def render_approvals_page(client: ResolverApiClient) -> None:
    st.markdown("""<style>
    .ap-header {background:linear-gradient(110deg,#292D33,#1D1F23);border:1px solid #41464E;border-left:4px solid #FB923C;border-radius:14px;padding:24px;margin-bottom:20px;}
    .ap-eyebrow {color:#FB923C;font-size:12px;font-weight:700;letter-spacing:1.5px;}
    .ap-title {color:#F5F5F5;font-size:30px;font-weight:750;margin:8px 0;}
    .ap-muted {color:#A1A1AA;font-size:13px;}
    .ap-card {background:#25282D;border:1px solid #41464E;border-top:3px solid var(--accent);border-radius:12px;padding:16px;overflow-wrap:anywhere;}
    .ap-value {color:var(--accent);font-size:26px;font-weight:750;margin:6px 0;}
    .ap-track {background:#41464E;height:8px;border-radius:8px;overflow:hidden;margin:10px 0;}
    </style><div class="ap-header"><div class="ap-eyebrow">SERVICEPARTS AI / HUMAN OVERSIGHT</div><div class="ap-title">Manager Approval Center</div><div class="ap-muted">Review sourcing decisions, verify fitment and authorize simulated procurement.</div></div>""", unsafe_allow_html=True)

    try:
        pending_res = client.get_pending_approvals()
        executions_res = client.get_executions()
        history_res = client.get_history()
    except ApiError as exc:
        st.error(f"Failed to load approvals: {exc}")
        return

    notice = st.session_state.pop("approval_notice", None)
    if notice:
        getattr(st, notice[0])(notice[1])
    pending = pending_res.get("pending_approvals", [])
    all_execs = executions_res.get("executions", [])
    latest = {}
    for ex in sorted(all_execs, key=lambda ex: ex["updated_at"], reverse=True):
        latest.setdefault(ex["repair_order_id"], ex)
    pending = [item for item in pending if latest.get(item["repair_order_id"], {}).get("agent_execution_id") == item["agent_execution_id"] and latest[item["repair_order_id"]]["status"] == "Pending Approval"]
    escalated = [ex for ex in latest.values() if ex["status"] == "Escalated"]

    history = [h for h in history_res.get("history", []) if h["manager_decision"] in {"Approved", "Edited", "Rejected", "Escalated", "Auto-Resolved"}]
    k1, k2, k3 = st.columns(3)
    with k1:
        _summary_card("AWAITING APPROVAL", len(pending), "Manager review required", "#FACC15")
    with k2:
        _summary_card("ESCALATED", len(escalated), "Escalated execution records", "#F87171")
    with k3:
        _summary_card("DECISION HISTORY", len(history), "Recorded outcomes", "#4ADE80")
    st.divider()

    if escalated:
        st.subheader(f"Escalated Repair Orders ({len(escalated)})")
        for esc in escalated:
            st.markdown(
                f'<div class="escalation-box"><strong>{escape(str(esc["repair_order_id"]))}</strong> — {escape(str(esc["explanation"]))}</div>',
                unsafe_allow_html=True,
            )

    st.subheader(f"Recommendations Awaiting Manager Approval ({len(pending)})")
    if not pending:
        st.info(
            "No recommendations are currently pending approval. "
            "Open a blocked order in **Agent Workspace** and click **Resolve Shortage**."
        )
    else:
        for item in pending:
            ro_id = item["repair_order_id"]
            widget_id = f"{ro_id}_{item['agent_execution_id']}_{item['updated_at']}"
            order_summary = item.get("order_summary", {})
            ranked = item.get("ranked_options", [])
            best = ranked[0] if ranked else None
            sched = item.get("schedule_suggestion", {})

            with st.container(border=True):
                h1, h2 = st.columns([3, 1])
                h1.markdown(
                    f"### {ro_id} — {order_summary.get('vehicle', '')} "
                    f"({order_summary.get('service_urgency', '')})"
                )
                h2.markdown(
                    f"Bay: `{order_summary.get('workshop_bay', '')}` | "
                    f"Retry: `{item['retry_count']}/{item['max_retries']}`"
                )

                st.markdown(
                    f'<div class="recommendation-box">{escape(str(item["explanation"]))}</div>',
                    unsafe_allow_html=True,
                )

                if best:
                    st.markdown("#### Sourcing comparison")
                    left, right = st.columns(2)
                    with left:
                        _source_card(best, recommended=True)
                    with right:
                        if len(ranked) > 1:
                            _source_card(ranked[1])
                        else:
                            st.info("No second valid sourcing option available.")
                    st.caption(f"Required quantity: {order_summary.get('required_quantity', '—')} · Ranking is not procurement approval.")
                if ranked:
                    st.markdown("**Valid Sourcing Alternatives & Ranking Scores**")
                    r_df = pd.DataFrame(ranked)[
                        [
                            "rank",
                            "option_id",
                            "source_name",
                            "source_type",
                            "candidate_part_id",
                            "compatibility_status",
                            "eta_hours",
                            "total_cost",
                            "speed_score_2dp",
                            "cost_score_2dp",
                            "fit_score_2dp",
                            "reliability_score_2dp",
                            "final_score",
                        ]
                    ]
                    st.dataframe(r_df, use_container_width=True, hide_index=True)

                if sched.get("recommendation_note"):
                    st.caption(f"Scheduling Suggestion: {sched['recommendation_note']}")

                st.divider()
                st.markdown("#### Manager decision")
                apply_sched = st.checkbox(
                    "Apply proposed workshop schedule upon approval",
                    value=True,
                    key=f"sched_chk_{widget_id}",
                )

                st.caption("Demo only: approval deducts simulated inventory; no real purchase is placed.")
                confirmed = st.checkbox("I reviewed the sourcing options and authorize simulated procurement", key=f"confirm_{widget_id}")
                c_app, c_edit, c_rej = st.columns(3)

                # Action 1: Approve
                with c_app:
                    st.markdown("**1. ✓ Approve recommended**")
                    app_note = st.text_input(
                        "Approval Note (Optional)",
                        key=f"app_note_{widget_id}",
                        placeholder="Approved for simulated transfer/order",
                    )
                    if st.button(
                        f"Approve ({best['source_name'] if best else ''})",
                        key=f"btn_app_{widget_id}",
                        type="primary",
                        disabled=not confirmed or not best,
                        use_container_width=True,
                    ):
                        try:
                            client.submit_approval(
                                ro_id,
                                {
                                    "action": "Approve",
                                    "expected_updated_at": item.get("updated_at"),
                                    "selected_option_id": item["recommended_option_id"],
                                    "reason": app_note,
                                    "apply_schedule": apply_sched,
                                },
                            )
                            st.session_state["approval_notice"] = ("success", f"Approved {ro_id}. Simulated procurement recorded.")
                            st.rerun()
                        except ApiError as exc:
                            st.error(f"Approval failed: {exc}")

                # Action 2: Edit
                with c_edit:
                    st.markdown("**2. ↔ Select alternative**")
                    opt_labels = {
                        f"#{r['rank']} {r['source_name']} (${r['total_cost']:.2f}, {r['eta_hours']}h, {r['final_score']:.2f})": r["option_id"]
                        for r in ranked
                    }
                    chosen_label = st.selectbox(
                        "Select Valid Option",
                        list(opt_labels.keys()),
                        key=f"edit_sel_{widget_id}",
                    )
                    edit_reason = st.text_input(
                        "Edit Reason",
                        key=f"edit_reason_{widget_id}",
                        placeholder="e.g. Prefer lower cost alternate",
                    )
                    if st.button("Approve Selected Alternative", key=f"btn_edit_{widget_id}", use_container_width=True, disabled=not confirmed or not chosen_label or not edit_reason.strip()):
                        try:
                            client.submit_approval(
                                ro_id,
                                {
                                    "action": "Edit",
                                    "expected_updated_at": item.get("updated_at"),
                                    "selected_option_id": opt_labels[chosen_label],
                                    "reason": edit_reason,
                                    "apply_schedule": apply_sched,
                                },
                            )
                            st.session_state["approval_notice"] = ("success", f"Edited & approved {ro_id}.")
                            st.rerun()
                        except ApiError as exc:
                            st.error(f"Edit failed: {exc}")

                # Action 3: Reject
                with c_rej:
                    st.markdown("**3. ↻ Reject & re-plan**")
                    rej_reason = st.text_input(
                        "Rejection Reason",
                        key=f"rej_reason_{widget_id}",
                        placeholder="e.g. Branch transfer delayed / cost limit",
                    )
                    if st.button("Reject & Re-Evaluate", key=f"btn_rej_{widget_id}", use_container_width=True, disabled=not rej_reason.strip()):
                        try:
                            res = client.submit_approval(
                                ro_id,
                                {
                                    "action": "Reject",
                                    "expected_updated_at": item.get("updated_at"),
                                    "selected_option_id": item["recommended_option_id"],
                                    "reason": rej_reason,
                                    "apply_schedule": False,
                                },
                            )
                            if res["status"] == "Escalated":
                                st.session_state["approval_notice"] = ("warning", f"{ro_id} escalated: {res.get('explanation', 'No valid alternatives remain.')}")
                            else:
                                st.session_state["approval_notice"] = ("info", f"Rejected previous option. Agent re-planned: {res.get('recommended_option_id')}.")
                            st.rerun()
                        except ApiError as exc:
                            st.error(f"Rejection failed: {exc}")

    st.markdown("---")
    st.subheader("Previous Manager Decisions")
    history = [
        h
        for h in history_res.get("history", [])
        if h["manager_decision"] in {"Approved", "Edited", "Rejected", "Escalated", "Auto-Resolved"}
    ]
    if history:
        h_df = pd.DataFrame(history)[
            [
                "decision_timestamp",
                "repair_order_id",
                "selected_option",
                "recommendation_score",
                "manager_decision",
                "recommendation_reason",
            ]
        ]
        st.dataframe(h_df, use_container_width=True, hide_index=True)
    else:
        st.caption("No completed manager decisions recorded yet.")
