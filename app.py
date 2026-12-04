"""Main Streamlit entrypoint for Service Parts Shortage Resolver Agent."""

from __future__ import annotations

import streamlit as st

from frontend.agent_workspace import render_agent_workspace_page
from frontend.api_client import ApiError, ResolverApiClient
from frontend.approvals import render_approvals_page
from frontend.dashboard import render_overview_page
from frontend.business_impact import render_business_impact_page
from frontend.history import render_history_page
from frontend.inventory import render_inventory_page
from frontend.orders import render_orders_page
from frontend.scheduling import render_scheduling_page
from frontend.styles import inject_custom_css

st.set_page_config(
    page_title="Service Parts Shortage Resolver Agent | CodeCatalysts",
    page_icon="🔧",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_custom_css()

PAGES = [
    "Overview Dashboard",
    "Business Impact Analysis",
    "Repair Orders",
    "Agent Workspace",
    "Inventory Management",
    "Approval Center",
    "Workshop Scheduling",
    "Decision History",
]

if st.session_state.get("nav_page") not in PAGES:
    st.session_state["nav_page"] = "Overview Dashboard"
if "selected_order_id" not in st.session_state:
    st.session_state["selected_order_id"] = "RO-1042"

if "resolver_api_client" not in st.session_state:
    st.session_state["resolver_api_client"] = ResolverApiClient()
client = st.session_state["resolver_api_client"]


def navigate(name: str, order_id: str | None = None) -> None:
    st.session_state["nav_page"] = name
    if order_id is not None:
        st.session_state["selected_order_id"] = order_id

with st.sidebar:
    st.markdown("""<div class="brand"><span class="brand-mark">⚙</span><div><strong>ServiceParts AI</strong><small>SHORTAGE RESOLVER</small></div></div><div class="brand-team">CODECATALYSTS · TEK-QUBIT 2026</div>""", unsafe_allow_html=True)
    st.caption("WORKSPACE")
    icons = ["▦", "↗", "▤", "✦", "▣", "✓", "◷", "↶"]
    for icon, name in zip(icons, PAGES):
        st.button(f"{icon}  {name}", key=f"nav_{name}", type="primary" if name == st.session_state["nav_page"] else "secondary", use_container_width=True, on_click=navigate, args=(name,))

    st.markdown("---")
    st.markdown("**Quick Demo Shortcuts**")
    st.button("Load RO-1042 Demo Scenario", use_container_width=True, on_click=navigate, args=("Agent Workspace", "RO-1042"))

    st.button("Load RO-1055 Escalation Demo", use_container_width=True, on_click=navigate, args=("Agent Workspace", "RO-1055"))

    st.markdown("---")
    with st.expander("Reset Demo Data", expanded=False):
        st.warning("Restores SQLite database to the initial synthetic dataset.")
        confirm_reset = st.checkbox("Confirm reset of demo database", value=False)
        if st.button("Reset Demo Database", disabled=not confirm_reset, use_container_width=True):
            try:
                client.reset_demo_data()
                st.success("Demo database reset successfully.")
                st.rerun()
            except ApiError as exc:
                st.error(f"Reset failed: {exc}")

    st.markdown("---")
    st.caption(
        "Simulated prototype environment. No real supplier orders, purchases, "
        "or external DMS integrations are executed."
    )

page = st.session_state["nav_page"]
if page == "Overview Dashboard":
    render_overview_page(client)
elif page == "Business Impact Analysis":
    render_business_impact_page(client)
elif page == "Repair Orders":
    render_orders_page(client)
elif page == "Agent Workspace":
    render_agent_workspace_page(client)
elif page == "Inventory Management":
    render_inventory_page(client)
elif page == "Approval Center":
    render_approvals_page(client)
elif page == "Workshop Scheduling":
    render_scheduling_page(client)
elif page == "Decision History":
    render_history_page(client)

with st.sidebar:
    st.caption(f"Backend mode: `{client.mode}`")
