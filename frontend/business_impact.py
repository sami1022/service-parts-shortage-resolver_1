"""Business impact analytics with explicit scenario assumptions."""
import pandas as pd
import plotly.express as px
import streamlit as st
from frontend.api_client import ApiError
from frontend.styles import render_page_header


def render_business_impact_page(client):
    render_page_header('Business Impact Analytics', 'Executive overview of approved simulated sourcing outcomes and scenario comparisons.')
    st.markdown('''<style>
    div[data-testid="stMetric"] {background:#2C3036;border:1px solid #41464E;border-radius:12px;padding:16px;border-top:3px solid #FB923C;}
    div[data-testid="stMetricValue"] {color:#F5F5F5;}
    </style>''', unsafe_allow_html=True)
    with st.container(border=True):
        st.markdown('#### Scenario assumptions')
        st.caption('Prototype data only. Editable baselines per repair order, not measured historical performance.')
        a,b = st.columns(2)
        cost = a.number_input('Baseline total sourcing cost per order ($)', 0.0, 1000000.0, 100.0)
        eta = b.number_input('Baseline delivery ETA per order (hours)', 0.0, 8760.0, 48.0)
    try:
        d = client.get_business_impact(cost, eta)
    except ApiError as exc:
        st.error(str(exc)); return
    def pct(v):
        return 'N/A' if v is None else f'{v:.1f}%'
    st.markdown('#### Operational performance')
    a,b,c = st.columns(3)
    a.metric('Approved simulated orders', d['approved_orders'])
    b.metric('Agent resolution rate', pct(d['resolution_rate']))
    c.metric('Manager approval rate', pct(d['approval_rate']))
    st.markdown('#### Projected business value')
    a,b,c = st.columns(3)
    def savings_card(col, label, value, formatted):
        color = '#4ADE80' if value > 0 else '#F87171' if value < 0 else '#A1A1AA'
        if not d['rows']:
            color, formatted = '#A1A1AA', 'N/A'
        col.markdown(f'<div style="background:#2C3036;border:1px solid #41464E;border-top:3px solid {color};border-radius:12px;padding:16px;min-height:100px"><div style="color:#A1A1AA;font-size:14px">{label}</div><div style="color:{color};font-size:28px;font-weight:600">{formatted}</div></div>', unsafe_allow_html=True)
    savings_card(a, 'Projected net cost savings', d['cost_delta'] if d['rows'] else 0, f"${d['cost_delta']:,.2f}" if d['rows'] else 'N/A')
    savings_card(b, 'Projected net delivery hours saved', d['eta_delta'] if d['rows'] else 0, f"{d['eta_delta']:,.1f} h" if d['rows'] else 'N/A')
    c.metric('Replanned orders resolved', pct(d['replan_rate']))
    with st.expander('How these metrics are calculated'):
        st.caption(f"Resolution denominator: {d['tracked_orders']} agent-tracked orders. Approval denominator: {d['manager_decisions']} approval/rejection events. Replanning denominator: {d['replanned_orders']} retried orders. Pending and escalated orders are not counted as resolved.")
    if not d['rows']:
        st.warning('Approve a sourcing recommendation to populate the comparison.'); return
    df = pd.DataFrame(d['rows'])
    st.markdown('#### Baseline vs. approved sourcing')
    for field, baseline, title in [('cost',cost,'Sourcing cost ($)'),('eta',eta,'Delivery ETA (hours)')]:
        with st.container(border=True):
            st.markdown(f'**{title}**')
            chart = df[['order',field]].rename(columns={field:'Approved option'}).assign(Baseline=baseline)
            fig = px.bar(chart, x='order', y=['Baseline','Approved option'], barmode='group', color_discrete_sequence=['#94a3b8','#FB923C'], labels={'value':title,'variable':'Scenario','order':'Repair order'})
            fig.update_layout(paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',font_color='#e2e8f0',height=340,margin=dict(l=10,r=10,t=20,b=10),legend=dict(orientation='h',y=1.12,x=0),bargap=0.25)
            fig.update_yaxes(gridcolor='#41464E',rangemode='tozero')
            fig.update_xaxes(showgrid=False,type='category')
            st.plotly_chart(fig,use_container_width=True)
    st.markdown('#### Order-level impact report')
    st.dataframe(df,use_container_width=True,hide_index=True)
    st.download_button('Download impact comparison CSV',df.to_csv(index=False),'business_impact.csv','text/csv')
    st.caption('Negative savings indicate a cost or time premium. Delivery ETA is not measured repair completion, customer waiting time or service bay utilization; those require actual operational timestamps.')
