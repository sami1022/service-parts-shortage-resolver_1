"""Repair orders: search, inspect shortages and launch resolution."""
from __future__ import annotations

import pandas as pd
import streamlit as st
from frontend.api_client import ApiError, ResolverApiClient
from frontend.styles import render_page_header, status_badge


def render_orders_page(client: ResolverApiClient) -> None:
    render_page_header("Service Repair Orders & Shortage Detection", "Inspect workshop repair orders, verify home dealership stock levels, and launch agent resolution.")
    f1, f2, f3, f4 = st.columns([2, 1.2, 1.2, 1])
    search = f1.text_input("Search Order ID, Vehicle, or Part", placeholder="e.g. RO-1042, Camry, Brake")
    status_filter = f2.selectbox("Order Status", ["All", "Blocked - Shortage", "Pending Approval", "Approved - In Transit", "Escalated", "In Progress", "Resolved", "Open"])
    urgency_filter = f3.selectbox("Urgency", ["All", "Customer Waiting", "Critical", "High", "Standard"])
    only_blocked = f4.checkbox("Only Blocked", value=False)
    try:
        res = client.get_orders(status=status_filter, urgency=urgency_filter, search=search, only_blocked=only_blocked)
    except ApiError as exc:
        st.error(f"Error loading repair orders: {exc}")
        return
    orders = res.get("orders", [])
    st.caption("Summary of repair orders matching the current filters")
    metrics = st.columns(4)
    for col, label, value in zip(metrics, ["Repair orders", "Blocked orders", "Critical / waiting", "Shortage units"], [len(orders), sum(bool(o['is_blocked']) for o in orders), sum(o['service_urgency'] in ('Critical', 'Customer Waiting') for o in orders), sum(o['shortage_quantity'] for o in orders)]):
        with col:
            with st.container(border=True):
                st.metric(label, value)
    if not orders:
        st.info("No repair orders match the selected filters.")
        return
    df = pd.DataFrame(orders)
    df['vehicle'] = df['vehicle_year'].astype(str) + ' ' + df['vehicle_make'] + ' ' + df['vehicle_model'] + ' ' + df['vehicle_variant']
    headings = {'repair_order_id':'Order ID', 'vehicle':'Vehicle', 'required_part_name':'Required Part', 'required_quantity':'Required Qty', 'home_stock':'Home Stock', 'shortage_quantity':'Shortage Qty', 'service_urgency':'Urgency', 'workshop_bay':'Workshop Bay', 'order_status':'Status', 'priority_score':'Priority Score'}
    st.subheader("Repair order queue")
    st.caption(f"Showing {len(orders)} repair order(s) sorted by operational priority.")
    st.dataframe(df[list(headings)].rename(columns=headings), use_container_width=True, hide_index=True)
    st.divider()
    st.subheader("Inspect Repair Order & Launch Shortage Resolver")
    order_ids = [o['repair_order_id'] for o in orders]
    default_idx = order_ids.index('RO-1042') if 'RO-1042' in order_ids else 0
    selected_id = st.selectbox('Select Repair Order', order_ids, index=default_idx)
    selected = next(o for o in orders if o['repair_order_id'] == selected_id)
    with st.container(border=True):
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            st.caption('REPAIR ORDER')
            st.markdown(f"**{selected_id}**")
            st.markdown(status_badge(selected['order_status']), unsafe_allow_html=True)
        with c2:
            st.caption('VEHICLE & CUSTOMER')
            st.write(f"{selected['vehicle_year']} {selected['vehicle_make']} {selected['vehicle_model']} {selected['vehicle_variant']}")
            st.caption(f"Customer: {selected['customer_id']}")
        with c3:
            st.caption('REQUIRED PART')
            st.write(selected['required_part_name'])
            st.caption(str(selected['required_part_id']))
        with c4:
            st.caption('URGENCY & ASSIGNMENT')
            urgency = selected['service_urgency']
            if urgency in ('Critical', 'Customer Waiting'):
                st.markdown(f':red[**{urgency}**]')
            elif urgency == 'High':
                st.markdown(':orange[**High**]')
            else:
                st.write(urgency)
            st.caption(f"Bay: {selected['workshop_bay']} | Tech: {selected['technician_id']}")
        st.divider()
        a, b, c = st.columns(3)
        a.metric('Required quantity', selected['required_quantity'])
        b.metric('Home stock', selected['home_stock'])
        c.metric('Shortage quantity', selected['shortage_quantity'])
        if selected['is_blocked']:
            st.warning(f"Blocked by shortage of {selected['shortage_quantity']} unit(s) of {selected['required_part_name']}.")
        else:
            st.success('No active home-stock shortage blocking this repair order.')
        if st.button('Open in Agent Workspace', type='primary', use_container_width=True):
            st.session_state['selected_order_id'] = selected_id
            st.session_state['nav_page'] = 'Agent Workspace'
            st.rerun()
