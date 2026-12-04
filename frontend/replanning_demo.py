"""Interactive disruption demo using actual inventory and agent API responses."""
import streamlit as st
from frontend.api_client import ApiError


def render_replanning_demo(client, order, execution):
    oid = order['repair_order_id']
    st.subheader('Live disruption lab')
    st.caption('Synthetic inventory changes are saved to the demo database. No real procurement occurs.')
    if order['order_status'] in {'Approved - In Transit', 'Resolved', 'Completed'}:
        st.info('This order is already approved or completed. Load a fresh demo order.')
        return
    if oid != 'RO-1042':
        st.caption('Select RO-1042 for the guided disruption demo.')
        return
    try:
        north = next((b for b in client.get_branch_inventory()['branch_inventory'] if b['inventory_id']=='BI-NORTH-01'), None)
    except ApiError as exc:
        st.error(str(exc)); return
    if not north:
        st.warning('Demo inventory record is missing.'); return
    st.write(f"North branch: {north['quantity_available']} units · {north['estimated_delivery_hours']}h ETA · ${north['unit_cost']:.2f} unit cost")
    scenario = st.selectbox('Disruption scenario', ['Stock unavailable', 'Delivery delayed to 30h', 'Unit price increases by $100', 'Restore seeded North branch values'], key='guided_disruption')
    confirm = st.checkbox('Apply this change to the synthetic inventory', key='guided_confirm')
    if st.button('Apply disruption and replan', disabled=not confirm, key='guided_apply'):
        payload = {'Stock unavailable': {'quantity_available':0}, 'Delivery delayed to 30h': {'estimated_delivery_hours':30}, 'Unit price increases by $100': {'unit_cost':north['unit_cost']+100}, 'Restore seeded North branch values': {'quantity_available':4,'estimated_delivery_hours':4,'unit_cost':84}}[scenario]
        try:
            before = client.get_execution(oid)
            response = client.update_branch_inventory('BI-NORTH-01', {**payload, 'trigger_reevaluation_for_order':oid})
            after = response['reevaluation']
            st.session_state['guided_replan_result'] = (oid, before, after, response['changes'])
            st.rerun()
        except ApiError as exc:
            st.error(str(exc))
    result = st.session_state.get('guided_replan_result')
    if result and result[0] == oid and str(result[2].get('updated_at')) == str(execution.get('updated_at')):
        _, before, after, changes = result
        st.write('Inventory event: ' + (', '.join(changes) or 'No value changed'))
        cols = st.columns(2)
        for col, label, snapshot in zip(cols, ['Before disruption','After replanning'], [before,after]):
            with col:
                st.markdown('**'+label+'**')
                st.write(snapshot['status'])
                opts = snapshot.get('ranked_options', [])
                if opts and snapshot['status']=='Pending Approval':
                    best = opts[0]
                    st.write(best['source_name'])
                    st.metric('Cost', f"${best['total_cost']:.2f}")
                    st.metric('ETA', f"{best['eta_hours']:g}h")
                    st.metric('Score', f"{best['final_score']:.2f}")
                else:
                    st.write('No pending sourcing recommendation')
        st.write(after['explanation'])
        if after['status']=='Pending Approval':
            st.info('Fresh manager approval is required before procurement.')
        elif after['status']=='Escalated':
            st.warning('Escalated to manager; no automatic procurement.')
