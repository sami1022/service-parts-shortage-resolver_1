"""Page 4: Inventory Management — view and simulate branch & supplier inventory."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from frontend.api_client import ApiError, ResolverApiClient
from frontend.styles import render_page_header


def render_inventory_page(client: ResolverApiClient) -> None:
    st.markdown("""
    <div style="background:linear-gradient(110deg,#292D33,#1D1F23);
    border:1px solid #41464E;border-left:4px solid #FB923C;
    border-radius:14px;padding:24px;margin-bottom:20px">
    <div style="color:#FB923C;font-size:12px;letter-spacing:2px;font-weight:700">
    SERVICEPARTS AI / INVENTORY INTELLIGENCE</div>
    <div style="color:#F5F5F5;font-size:30px;font-weight:700">Inventory Management</div>
    <div style="color:#A1A1AA;font-size:14px">Monitor branch stock, supplier availability and simulated sourcing changes.</div>
    </div>
    """, unsafe_allow_html=True)

    try:
        branches = client.get_branch_inventory().get("branch_inventory", [])
        suppliers = client.get_supplier_inventory().get("supplier_inventory", [])
        parts_data = client.get_parts()
        orders = client.get_orders(only_blocked=True).get("orders", [])
    except ApiError as exc:
        st.error(f"Failed to load inventory data: {exc}")
        return

    threshold = st.number_input("Low-stock threshold (units per record)", min_value=1, value=2)
    all_rows = branches + suppliers
    quantities = [r["quantity_available"] for r in all_rows]
    cols = st.columns(4)
    for col, label, value, color, detail in zip(
        cols,
        ["Stock records", "Available", "Low stock", "Out of stock"],
        [len(all_rows), sum(q > threshold for q in quantities),
         sum(0 < q <= threshold for q in quantities), sum(q == 0 for q in quantities)],
        ["#FB923C", "#4ADE80", "#FBBF24", "#F87171"],
        ["Branch + supplier records", "Above threshold", "Replenishment watch", "No units available"],
    ):
        col.markdown(
            f'<div style="background:#2C3036;border:1px solid #41464E;'
            f'border-top:3px solid {color};border-radius:12px;padding:16px;">'
            f'<div style="color:#D1D5DB;font-size:13px">{label}</div>'
            f'<div style="color:{color};font-size:32px;font-weight:700">{value}</div>'
            f'<div style="color:#A1A1AA;font-size:12px">{detail}</div></div>',
            unsafe_allow_html=True,
        )
    if any(q == 0 for q in quantities):
        st.warning("Stock attention required: review out-of-stock records using the filters below.")
    st.caption("Record-level alerts; stock counts do not certify fitment or supplier approval.")
    blocked_ids = ["None"] + [o["repair_order_id"] for o in orders]

    tab_branch, tab_sup, tab_add, tab_parts, tab_history = st.tabs(
        [
            "🏢 Branch Inventory",
            "🚚 Supplier Inventory",
            "➕ New Supplier Option",
            "🛡️ Parts & Fitment",
            "📜 Stock History",
        ]
    )

    with tab_branch:
        if branches:
            b_df = pd.DataFrame(branches)[
                [
                    "inventory_id",
                    "branch_name",
                    "part_id",
                    "part_name",
                    "quantity_available",
                    "distance_km",
                    "unit_cost",
                    "transfer_cost",
                    "estimated_delivery_hours",
                    "reliability_rate",
                    "is_home_branch",
                ]
            ]
            _stock_table(b_df, threshold, "branch")

            st.subheader("Update Simulated Branch Record")
            b_sel = st.selectbox(
                "Branch Inventory Record",
                [f"{b['inventory_id']} — {b['branch_name']} ({b['part_id']})" for b in branches],
            )
            rec = next(b for b in branches if f"{b['inventory_id']} — {b['branch_name']} ({b['part_id']})" == b_sel)
            c1, c2, c3, c4 = st.columns(4)
            qty = c1.number_input("Quantity", min_value=0, value=int(rec["quantity_available"]), key=f"inv_b_qty_{rec['inventory_id']}")
            eta = c2.number_input("ETA (hours)", min_value=0.0, value=float(rec["estimated_delivery_hours"]), step=0.5, key=f"inv_b_eta_{rec['inventory_id']}")
            tcost = c3.number_input("Transfer Cost ($)", min_value=0.0, value=float(rec["transfer_cost"]), step=1.0, key=f"inv_b_tc_{rec['inventory_id']}")
            reeval_order = c4.selectbox("Re-evaluate Order (Optional)", blocked_ids, key=f"inv_b_re_{rec['inventory_id']}")

            if st.button("Save Branch Update", type="primary"):
                try:
                    client.update_branch_inventory(
                        rec["inventory_id"],
                        {
                            "quantity_available": int(qty),
                            "estimated_delivery_hours": float(eta),
                            "transfer_cost": float(tcost),
                            "trigger_reevaluation_for_order": None if reeval_order == "None" else reeval_order,
                        },
                    )
                    st.success(f"Updated {rec['inventory_id']} in SQLite.")
                    st.rerun()
                except ApiError as exc:
                    st.error(f"Update failed: {exc}")

    with tab_sup:
        if suppliers:
            s_df = pd.DataFrame(suppliers)[
                [
                    "id",
                    "supplier_name",
                    "part_id",
                    "alternate_part_id",
                    "supplied_part_name",
                    "quantity_available",
                    "unit_cost",
                    "freight_cost",
                    "estimated_delivery_hours",
                    "reliability_rate",
                    "approved_supplier",
                ]
            ]
            _stock_table(s_df, threshold, "supplier")

            st.subheader("Update Simulated Supplier Record")
            s_sel = st.selectbox(
                "Supplier Inventory Record",
                [f"#{s['id']} — {s['supplier_name']} ({s['alternate_part_id'] or s['part_id']})" for s in suppliers],
            )
            srec = next(
                s for s in suppliers if f"#{s['id']} — {s['supplier_name']} ({s['alternate_part_id'] or s['part_id']})" == s_sel
            )
            c1, c2, c3, c4, c5 = st.columns(5)
            sqty = c1.number_input("Quantity", min_value=0, value=int(srec["quantity_available"]), key=f"inv_s_qty_{srec['id']}")
            seta = c2.number_input("ETA (hours)", min_value=0.0, value=float(srec["estimated_delivery_hours"]), step=1.0, key=f"inv_s_eta_{srec['id']}")
            srel = c3.slider("Reliability", 0.0, 1.0, float(srec["reliability_rate"]), 0.01, key=f"inv_s_rel_{srec['id']}")
            sapp = c4.checkbox("Approved Supplier", value=bool(srec["approved_supplier"]), key=f"inv_s_app_{srec['id']}")
            sre = c5.selectbox("Re-evaluate Order", blocked_ids, key=f"inv_s_re_{srec['id']}")

            if st.button("Save Supplier Update", type="primary"):
                try:
                    client.update_supplier_inventory(
                        int(srec["id"]),
                        {
                            "quantity_available": int(sqty),
                            "estimated_delivery_hours": float(seta),
                            "reliability_rate": float(srel),
                            "approved_supplier": bool(sapp),
                            "trigger_reevaluation_for_order": None if sre == "None" else sre,
                        },
                    )
                    st.success(f"Updated supplier record #{srec['id']}.")
                    st.rerun()
                except ApiError as exc:
                    st.error(f"Update failed: {exc}")

    with tab_add:
        st.subheader("Simulate New Supplier Inventory Option")
        all_parts = parts_data.get("parts", [])
        part_ids = [p["part_id"] for p in all_parts]
        a1, a2, a3 = st.columns(3)
        sup_id = a1.text_input("Supplier ID", value="SUP-SIM-01")
        sup_name = a2.text_input("Supplier Name", value="Express Auto Parts (Simulated)")
        req_part = a3.selectbox("Requested OEM Part ID", part_ids)

        a4, a5, a6 = st.columns(3)
        alt_part = a4.selectbox("Supplied Alternate Part (or None for OEM)", ["None"] + part_ids)
        qty_new = a5.number_input("Quantity Available", min_value=0, value=5)
        eta_new = a6.number_input("ETA (hours)", min_value=1.0, value=8.0, step=1.0)

        a7, a8, a9, a10 = st.columns(4)
        ucost = a7.number_input("Unit Cost ($)", min_value=1.0, value=75.0)
        fcost = a8.number_input("Freight Cost ($)", min_value=0.0, value=8.0)
        rel_new = a9.slider("Reliability Rate", 0.0, 1.0, 0.92, 0.01)
        app_new = a10.checkbox("Approved Supplier", value=True)
        trig = st.selectbox("Trigger Re-evaluation for Order", blocked_ids, key="new_sup_re")

        if st.button("Add Simulated Supplier Option", type="primary"):
            try:
                client.add_supplier_option(
                    {
                        "supplier_id": sup_id,
                        "supplier_name": sup_name,
                        "part_id": req_part,
                        "alternate_part_id": None if alt_part == "None" else alt_part,
                        "quantity_available": int(qty_new),
                        "unit_cost": float(ucost),
                        "freight_cost": float(fcost),
                        "estimated_delivery_hours": float(eta_new),
                        "reliability_rate": float(rel_new),
                        "approved_supplier": bool(app_new),
                        "trigger_reevaluation_for_order": None if trig == "None" else trig,
                    }
                )
                st.success(f"Added simulated supplier option from {sup_name}.")
                st.rerun()
            except ApiError as exc:
                st.error(f"Could not add supplier option: {exc}")

    with tab_parts:
        st.caption(
            "Disclaimer: All parts and compatibility mappings below are synthetic prototype data "
            "and do not represent real-world OEM fitment certification."
        )
        st.markdown("**Parts Master Catalog**")
        st.dataframe(pd.DataFrame(parts_data.get("parts", [])), use_container_width=True, hide_index=True)
        st.markdown("**Deterministic Fitment Rules**")
        st.dataframe(pd.DataFrame(parts_data.get("fitment_rules", [])), use_container_width=True, hide_index=True)

    with tab_history:
        st.caption("Latest 500 stock movements recorded after this update; historical movements are not reconstructed.")
        try:
            rows = client.get_inventory_movements().get("movements", [])
            if rows:
                st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
            else:
                st.info("No stock movements recorded yet.")
        except ApiError as exc:
            st.error(str(exc))


def _stock_table(df, threshold, key):
    df = df.copy()
    df["stock_status"] = df.quantity_available.map(lambda q: "Out of stock" if q == 0 else "Low stock" if q <= threshold else "Available")
    search_col, status_col = st.columns([2, 1])
    search = search_col.text_input("Search part or source", key=f"search_{key}", placeholder="Part ID, name or source").strip()
    status = status_col.selectbox("Stock status", ["All", "Available", "Low stock", "Out of stock"], key=f"status_{key}")
    if search:
        df = df[df.astype(str).apply(lambda col: col.str.contains(search, case=False, regex=False)).any(axis=1)]
    if status != "All":
        df = df[df.stock_status == status]
    st.caption(f"{len(df)} matching inventory records")
    colors = {"Available": "#4ADE80", "Low stock": "#FBBF24", "Out of stock": "#F87171"}
    styled = df.style.map(
        lambda value: f"color: {colors.get(value, '#D1D5DB')}; font-weight: bold",
        subset=["stock_status"],
    )
    st.dataframe(
        styled, use_container_width=True, hide_index=True,
        column_order=["stock_status"] + [c for c in df.columns if c != "stock_status"],
        column_config={
            "stock_status": "Stock status",
            "quantity_available": "Available units",
            "estimated_delivery_hours": "ETA (hours)",
            "unit_cost": "Unit cost ($)",
            "reliability_rate": st.column_config.NumberColumn("Reliability", format="%.2f"),
        },
    )
