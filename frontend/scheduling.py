"""Workshop scheduling: bay assignments and proposed adjustments."""
from __future__ import annotations

from html import escape
import pandas as pd
import plotly.express as px
import streamlit as st
from frontend.api_client import ApiError, ResolverApiClient
from frontend.styles import render_page_header

COLORS = {'Occupied - Waiting Parts':'#FBBF24','Blocked':'#F87171','Scheduled':'#4ADE80','Completed':'#A1A1AA','Available':'#4ADE80'}


def render_scheduling_page(client: ResolverApiClient) -> None:
    render_page_header('Workshop Bays & Scheduling', 'Monitor bay assignments, technician workload and proposed schedule adjustments awaiting manager approval.')
    try:
        schedules = client.get_schedule().get('schedules', [])
        pending = client.get_pending_approvals().get('pending_approvals', [])
        orders = client.get_orders().get('orders', [])
    except ApiError as exc:
        st.error(f'Failed to load workshop schedule: {exc}')
        return
    bays = [f'Bay {i}' for i in range(1, 7)]
    active = {b: [s for s in schedules if s['bay_id'] == b and s['schedule_status'] != 'Completed'] for b in bays}
    proposals = [p for p in pending if (p.get('schedule_suggestion') or {}).get('has_proposal')]
    metrics = [('Workshop Bays',len(bays)),('Unassigned Bays',sum(not v for v in active.values())),('Bays Waiting / Blocked',sum(any(s['schedule_status'] in ('Blocked','Occupied - Waiting Parts') for s in v) for v in active.values())),('Pending Proposals',len(proposals))]
    for col, (label, value) in zip(st.columns(4), metrics):
        col.metric(label, value)
    st.caption('Bay indicators reflect recorded non-completed assignments, not real-time physical occupancy.')
    st.subheader('Workshop Bay Overview')
    for col, bay in zip(st.columns(6), bays):
        jobs = active[bay]
        top = next((s for s in jobs if s['schedule_status']=='Blocked'), next((s for s in jobs if s['schedule_status']=='Occupied - Waiting Parts'), jobs[0] if jobs else {}))
        status = top.get('schedule_status','Available')
        color = COLORS.get(status,'#FB923C')
        col.markdown(f'<div style="background:#2C3036;border:1px solid #454950;border-top:3px solid {color};border-radius:10px;padding:12px;min-height:132px;color:#F5F5F5"><div style="color:#A1A1AA;font-size:13px">{escape(bay)}</div><div style="font-size:17px;font-weight:600;margin:8px 0">{escape(str(top.get("repair_order_id","Unassigned")))}</div><div style="color:{color};font-size:12px">{escape(status)}</div><div style="color:#A1A1AA;font-size:12px">{len(jobs)} active assignment(s)</div></div>', unsafe_allow_html=True)
    st.divider()
    st.subheader('Current Workshop Schedule')
    if schedules:
        df = pd.DataFrame(schedules)
        df['start_dt'] = pd.to_datetime(df['scheduled_start'], errors='coerce', utc=True)
        df['end_dt'] = pd.to_datetime(df['scheduled_end'], errors='coerce', utc=True)
        valid = df.dropna(subset=['start_dt','end_dt'])
        valid = valid[valid['end_dt'] > valid['start_dt']]
        if not valid.empty:
            days = sorted(set(valid['start_dt'].dt.date) | set(valid['end_dt'].dt.date))
            day = st.selectbox('Timeline date (UTC)', ['All dates'] + days, index=1, format_func=str)
            view = valid
            if day != 'All dates':
                start = pd.Timestamp(day, tz='UTC')
                end = start + pd.Timedelta(days=1)
                view = valid[(valid['start_dt'] < end) & (valid['end_dt'] > start)]
            if not view.empty:
                fig = px.timeline(view, x_start='start_dt', x_end='end_dt', y='bay_id', color='schedule_status', hover_data=['repair_order_id','technician_id','estimated_repair_hours'], color_discrete_map=COLORS, labels={'bay_id':'Workshop Bay','schedule_status':'Status','repair_order_id':'Repair Order','technician_id':'Technician','estimated_repair_hours':'Repair hours'})
                fig.update_yaxes(categoryorder='array',categoryarray=list(reversed(bays)))
                fig.update_layout(height=380,plot_bgcolor='#2C3036',paper_bgcolor='#2C3036',font_color='#F5F5F5',margin=dict(l=10,r=10,t=15,b=15),xaxis_title='Scheduled Window (UTC)',yaxis_title='',legend=dict(orientation='h',y=-0.25),barmode='overlay')
                fig.update_xaxes(gridcolor='#454950')
                if day != 'All dates':
                    fig.update_xaxes(range=[start.isoformat(),end.isoformat()],tickformat='%H:%M')
                st.plotly_chart(fig,use_container_width=True)
                st.caption('Hover over a schedule bar for order and technician details. The table below includes all dates.')
            else:
                st.info('No assignments overlap the selected date.')
        else:
            st.info('No valid schedule windows to display.')
        cols = {'schedule_id':'Schedule ID','repair_order_id':'Repair Order','bay_id':'Bay','technician_id':'Technician','scheduled_start':'Start (UTC)','scheduled_end':'End (UTC)','estimated_repair_hours':'Repair Hours','schedule_status':'Status'}
        st.dataframe(df[list(cols)].rename(columns=cols),use_container_width=True,hide_index=True)
    else:
        st.info('No workshop assignments recorded.')
    st.divider()
    st.subheader('Proposed Scheduling Adjustments')
    st.caption('Proposals are simulated suggestions based on part ETA and bay availability. The schedule changes only after manager approval in the Approval Center.')
    if not proposals:
        st.info('No pending schedule proposals. Run shortage resolution on a blocked order in **Agent Workspace**.')
    else:
        rows = []
        for p in proposals:
            sug = p['schedule_suggestion']
            cur = sug.get('current_schedule') or {}
            prop = sug.get('proposed_schedule') or {}
            rows.append({'Repair Order':p['repair_order_id'],'Bay':prop.get('bay_id'),'Technician':prop.get('technician_id'),'Current Status':cur.get('schedule_status','Unscheduled'),'Proposed Start':prop.get('scheduled_start'),'Proposed End':prop.get('scheduled_end'),'Est. Repair (h)':prop.get('estimated_repair_hours'),'Recommendation Note':sug.get('recommendation_note')})
        st.dataframe(pd.DataFrame(rows),use_container_width=True,hide_index=True)
    st.divider()
    st.subheader('Technician Workload Summary')
    tech_map = {}
    for o in orders:
        t = o['technician_id']
        entry = tech_map.setdefault(t, {'Technician':t,'Assigned Orders':0,'Blocked by Parts':0})
        entry['Assigned Orders'] += 1
        if o['is_blocked']:
            entry['Blocked by Parts'] += 1
    if tech_map:
        st.dataframe(pd.DataFrame(list(tech_map.values())),use_container_width=True,hide_index=True)
    else:
        st.info('No technician assignments recorded.')
