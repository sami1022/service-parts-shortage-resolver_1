"""Business impact analytics with explicit scenario assumptions."""
import pandas as pd
import plotly.express as px
import streamlit as st
from frontend.api_client import ApiError
from frontend.styles import render_page_header


def render_business_impact_page(client):
    render_page_header('Business Impact Analytics', 'Executive overview of approved simulated sourcing outcomes and scenario comparisons.')
    st.markdown('''<style>
    div[data-testid="stMetric"] {background:#2C3036;border:1px solid #41464E;border-radius:12px;padding:16px;border-top:3px solid #FB923C;min-height:116px;}
    div[data-testid="stMetricValue"] {color:#F5F5F5;}
    </style>''', unsafe_allow_html=True)
    st.info('Scenario analysis · Prototype estimates, not measured dealership performance.')
    with st.container(border=True):
        st.markdown('#### Scenario assumptions')
        st.caption('Editable comparison baselines per repair order.')
        a,b = st.columns(2)
        cost = a.number_input('Baseline total sourcing cost per order ($)', 0.0, 1000000.0, 100.0)
        eta = b.number_input('Baseline delivery ETA per order (hours)', 0.0, 8760.0, 48.0)
    try:
        d = client.get_business_impact(cost, eta)
    except ApiError as exc:
        st.error(str(exc))
        return

    def pct(v):
        return 'N/A' if v is None else f'{v:.1f}%'

    def savings_card(col, label, value, formatted):
        color = '#4ADE80' if value > 0 else '#F87171' if value < 0 else '#A1A1AA'
        if not d['rows']:
            color, formatted = '#A1A1AA', 'N/A'
        col.markdown(f'<div style="background:#2C3036;border:1px solid #41464E;border-top:3px solid {color};border-radius:12px;padding:16px;min-height:116px"><div style="color:#A1A1AA;font-size:14px">{label}</div><div style="color:{color};font-size:28px;font-weight:600">{formatted}</div></div>', unsafe_allow_html=True)

    st.markdown('#### Projected business value')
    a,b,c = st.columns(3)
    savings_card(a, 'Projected net cost savings', d['cost_delta'] if d['rows'] else 0, f"${d['cost_delta']:,.2f}" if d['rows'] else 'N/A')
    savings_card(b, 'Projected net delivery hours saved', d['eta_delta'] if d['rows'] else 0, f"{d['eta_delta']:,.1f} h" if d['rows'] else 'N/A')
    c.metric('Approved simulated orders', d['approved_orders'])
    st.caption('Positive savings indicate improvement against the selected baseline; negative savings indicate a premium.')
    st.markdown('#### Operational performance')
    a,b,c = st.columns(3)
    a.metric('Agent resolution rate', pct(d['resolution_rate']))
    b.metric('Manager approval rate', pct(d['approval_rate']))
    c.metric('Replanned orders resolved', pct(d['replan_rate']))
    with st.expander('How these metrics are calculated'):
        st.write(f"Resolution denominator: {d['tracked_orders']} agent-tracked orders.")
        st.write(f"Approval denominator: {d['manager_decisions']} approval/rejection events.")
        st.write(f"Replanning denominator: {d['replanned_orders']} retried orders.")
        st.caption('Pending and escalated orders are not counted as resolved.')
    if not d['rows']:
        st.warning('Approve a sourcing recommendation to populate the comparison.')
        return
    df = pd.DataFrame(d['rows'])
    st.markdown('#### Baseline vs. approved sourcing')
    st.caption('Compare each approved repair order with the editable scenario assumptions above.')
    for field, baseline, title in [('cost',cost,'Sourcing cost ($)'),('eta',eta,'Delivery ETA (hours)')]:
        with st.container(border=True):
            st.markdown(f'**{title}**')
            chart = df[['order',field]].rename(columns={field:'Approved option'}).assign(Baseline=baseline)
            fig = px.bar(chart, x='order', y=['Baseline','Approved option'], barmode='group', color_discrete_sequence=['#94A3B8','#FB923C'], labels={'value':title,'variable':'Scenario','order':'Repair order'})
            fig.update_layout(paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',font_color='#F5F5F5',height=360,margin=dict(l=15,r=15,t=45,b=20),legend=dict(orientation='h',y=1.04,x=0,title_text=''),bargap=0.3,hovermode='x unified')
            fig.update_yaxes(gridcolor='#41464E',rangemode='tozero')
            fig.update_xaxes(showgrid=False,type='category',automargin=True)
            st.plotly_chart(fig,use_container_width=True)
    st.markdown('#### Order-level impact report')
    labels = {'order':'Repair Order','cost':'Approved Cost ($)','eta':'Approved ETA (h)','cost_delta':'Net Cost Savings ($)','eta_delta':'Net Delivery Hours Saved','source':'Sourcing Option'}
    display = df.rename(columns={k: labels.get(k,k.replace('_',' ').title()) for k in df.columns})
    st.dataframe(display,use_container_width=True,hide_index=True)
    with st.container(border=True):
        st.markdown('**Export scenario comparison**')
        st.caption(f'{len(df)} approved outcome record(s). CSV retains original field names for analysis.')
        st.download_button('Download impact comparison CSV',df.to_csv(index=False),'business_impact.csv','text/csv')
    st.caption('Delivery ETA is not measured repair completion, customer waiting time or service bay utilization; those require actual operational timestamps.')
