"""Page 2: Repair Orders — search, filter, inspect home stock, and launch resolution."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from frontend.api_client import ApiError, ResolverApiClient
from frontend.styles import render_page_header, status_badge


def render_orders_page(client: ResolverApiClient) -> None:
    render_page_header(
        "Service Repair Orders & Shortage Detection",
        "Inspect workshop repair orders, verify home dealership stock levels, and launch agent resolution.",
    )

    f1, f2, f3, f4 = st.columns([2, 1.2, 1.2, 1])
    search = f1.text_input("Search Order ID, Vehicle, or Part", placeholder="e.g. RO-1042, Camry, Brake")
    status_filter = f2.selectbox(
        "Order Status",
        ["All", "Blocked - Shortage", "Pending Approval", "Approved - In Transit", "Escalated", "In Progress", "Resolved", "Open"],
    )
    urgency_filter = f3.selectbox(
        "Urgency",
        ["All", "Customer Waiting", "Critical", "High", "Standard"],
    )
    only_blocked = f4.checkbox("Only Blocked", value=False)

    try:
        res = client.get_orders(
            status=status_filter,
            urgency=urgency_filter,
            search=search,
            only_blocked=only_blocked,
        )
    except ApiError as exc:
        st.error(f"Error loading repair orders: {exc}")
        return

    orders = res.get("orders", [])
    st.caption(f"Showing **{len(orders)}** repair order(s) sorted by operational priority.")

    if not orders:
        st.info("No repair orders match the selected filters.")
        return

    df = pd.DataFrame(orders)
    df["vehicle"] = (
        df["vehicle_year"].astype(str)
        + " "
        + df["vehicle_make"]
        + " "
        + df["vehicle_model"]
        + " "
        + df["vehicle_variant"]
    )
    display_cols = [
        "repair_order_id",
        "vehicle",
        "required_part_name",
        "required_quantity",
        "home_stock",
        "shortage_quantity",
        "service_urgency",
        "workshop_bay",
        "order_status",
        "priority_score",
    ]
    st.dataframe(df[display_cols], use_container_width=True, hide_index=True)

    st.markdown("---")
    st.subheader("Inspect Repair Order & Launch Shortage Resolver")

    order_ids = [o["repair_order_id"] for o in orders]
    default_idx = order_ids.index("RO-1042") if "RO-1042" in order_ids else 0
    selected_id = st.selectbox("Select Repair Order", order_ids, index=default_idx)
    selected = next(o for o in orders if o["repair_order_id"] == selected_id)

    c1, c2, c3, c4 = st.columns(4)
    c1.markdown(
        f"**Order:** `{selected['repair_order_id']}`<br>{status_badge(selected['order_status'])}",
        unsafe_allow_html=True,
    )
    c2.markdown(
        f"**Vehicle:** {selected['vehicle_year']} {selected['vehicle_make']} "
        f"{selected['vehicle_model']} {selected['vehicle_variant']}<br>"
        f"**Customer:** `{selected['customer_id']}`"
    )
    c3.markdown(
        f"**Required Part:** {selected['required_part_name']} (`{selected['required_part_id']}`)<br>"
        f"**Need / Home Stock / Shortage:** `{selected['required_quantity']}` / "
        f"`{selected['home_stock']}` / **{selected['shortage_quantity']}**"
    )
    c4.markdown(
        f"**Urgency:** `{selected['service_urgency']}`<br>"
        f"**Bay / Tech:** `{selected['workshop_bay']}` / `{selected['technician_id']}`"
    )

    col_btn1, col_btn2 = st.columns([1, 3])
    if col_btn1.button("Open in Agent Workspace", type="primary", use_container_width=True):
        st.session_state["selected_order_id"] = selected_id
        st.session_state["nav_page"] = "Agent Workspace"
        st.rerun()
    if selected["is_blocked"]:
        col_btn2.warning(
            f"Blocked by shortage of {selected['shortage_quantity']} unit(s) of "
            f"{selected['required_part_name']}."
        )
    else:
        col_btn2.success("No active home-stock shortage blocking this repair order.")
