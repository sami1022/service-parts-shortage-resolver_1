"""Graphite and orange theme for the Service Parts Resolver."""
from __future__ import annotations
from html import escape
import streamlit as st

CUSTOM_CSS = """
<style>
:root {
 --page:#17191C; --surface:#2C3036; --surface-alt:#343940;
 --ink:#F5F5F5; --muted:#B8BBC2; --line:#41464E;
 --sage:#FB923C; --sage-deep:#FDBA74; --oat:#FBBF24;
}
.stApp,[data-testid="stAppViewContainer"],[data-testid="stMain"] {
 background:#17191C!important;color:var(--ink)!important;
 font-family:Inter,"Segoe UI",sans-serif;
}
html,body,[class*="st-"],p,label,li,span,small,.stMarkdown,
.stMarkdown p,[data-testid="stMarkdownContainer"],[data-testid="stWidgetLabel"] {
 color:var(--ink);
}
h1,h2,h3,h4,h5,h6,.stMarkdown h1,.stMarkdown h2,.stMarkdown h3 {
 color:#F5F5F5!important;letter-spacing:-.02em;
}
[data-testid="stCaption"],.stCaption {color:var(--muted)!important}
section[data-testid="stSidebar"] {
 background:#22252A!important;border-right:1px solid #41464E;
}
section[data-testid="stSidebar"] {color:var(--ink)!important}
section[data-testid="stSidebar"] [role="radiogroup"] label p {
 color:#E5E7EB!important;font-weight:550;
}
.ops-header {
 background:#22252A;border:1px solid var(--line);
 border-left:5px solid var(--sage);border-radius:13px;
 padding:1.15rem 1.35rem;margin-bottom:1.25rem;
}
.ops-header h1 {color:#F5F5F5!important;font-size:1.55rem;font-weight:700;margin:0 0 .35rem}
.ops-header p {color:var(--muted)!important;font-size:.94rem;margin:0}
div[data-testid="stMetric"] {
 background:#2C3036!important;border:1px solid var(--line);
 border-top:3px solid #FB923C;border-radius:12px;padding:.9rem 1rem;
}
div[data-testid="stMetric"] label,div[data-testid="stMetricLabel"],
div[data-testid="stMetricLabel"] p {color:var(--muted)!important;font-weight:600!important}
div[data-testid="stMetricValue"],div[data-testid="stMetricValue"]>div {
 color:#F5F5F5!important;font-weight:700!important;
}
input,textarea,[data-baseweb="input"] input,[data-baseweb="textarea"] textarea {
 color:var(--ink)!important;background:#22252A!important;caret-color:var(--ink)!important;
}
[data-baseweb="select"]>div {color:var(--ink)!important;background:#22252A!important;border-color:#41464E!important}
[data-baseweb="popover"],[data-baseweb="menu"],[role="option"],[role="listbox"] * {
 background:#2C3036!important;color:var(--ink)!important;
}
[data-testid="stDataFrame"],[data-testid="stTable"] {background:#2C3036!important;color:var(--ink)!important}
.recommendation-box {
 background:#20372C;border:1px solid #365B45;border-left:4px solid #FB923C;
 border-radius:10px;padding:1rem 1.2rem;color:#BBF7D0!important;margin:.75rem 0;
}
.recommendation-box * {color:#BBF7D0!important}
.escalation-box {
 background:#40292C;border:1px solid #704047;border-left:4px solid #F87171;
 border-radius:10px;padding:1rem 1.2rem;color:#FECACA!important;margin:.75rem 0;
}
.escalation-box * {color:#FECACA!important}
.sim-banner {
 background:#3B3024;border:1px solid #6B4D2E;border-radius:8px;
 padding:.65rem .85rem;font-size:.85rem;color:#FED7AA!important;margin-bottom:.75rem;
}
.badge {display:inline-block;padding:.22rem .62rem;border-radius:999px;font-size:.78rem;font-weight:650;border:1px solid transparent}
.badge-blocked,.badge-escalated {background:#40292C;color:#FECACA!important;border-color:#704047}
.badge-pending {background:#3B3024;color:#FED7AA!important;border-color:#6B4D2E}
.badge-approved {background:#20372C;color:#BBF7D0!important;border-color:#365B45}
.badge-info {background:#343940;color:#E5E7EB!important;border-color:#41464E}
.stButton>button {
 background:#343940!important;color:#F5F5F5!important;border:1px solid #41464E!important;
 font-weight:600!important;border-radius:9px;
}
.stButton>button:hover {background:#493326!important;border-color:#FB923C!important;color:#FED7AA!important}
.stButton>button[kind="primary"] {background:#FB923C!important;border-color:#FB923C!important;color:#17191C!important}
.stButton>button[kind="primary"]:hover {background:#FDBA74!important;border-color:#FDBA74!important;color:#17191C!important}
[data-testid="stAlert"] {border-radius:9px}
hr {border-color:#41464E!important}
[data-testid="stHeader"] {background:#17191C!important}
[data-testid="stSidebar"] label:has(input:checked) {background:#493326;border-radius:8px;padding:.35rem .5rem;}
[data-testid="stSidebar"] label:has(input:checked) p {color:#FB923C!important;}
[data-testid="stExpander"] details {background:#22252A;border:1px solid #41464E;border-radius:10px;}
[data-testid="stTabs"] [aria-selected="true"] {color:#FB923C!important;}
.stButton>button:disabled {opacity:.5;cursor:not-allowed;}
.stButton>button:focus-visible {outline:2px solid #FDBA74;outline-offset:3px;}
[data-testid="stMetricValue"] {font-size:1.8rem;}

[data-testid="stMainBlockContainer"], .main .block-container {padding-top:2.5rem; padding-bottom:2rem;}
.brand {display:flex;align-items:center;gap:.7rem;margin-bottom:.7rem;}
.brand-mark {display:grid;place-items:center;background:#FB923C;color:#17191C!important;width:40px;height:40px;border-radius:10px;font-size:24px;flex-shrink:0;}
.brand strong {font-size:1.12rem;display:block;}
.brand small,.brand-team {display:block;color:#B8BBC2!important;font-size:.65rem;letter-spacing:.07em;}
.brand-team {margin-bottom:1rem;}
[data-testid="stSidebar"] .stButton button {justify-content:flex-start;text-align:left;min-height:2.45rem;}
[data-testid="stSidebar"] .stButton button[kind="secondary"] {background:transparent!important;border-color:transparent!important;}
[data-testid="stSidebar"] .stButton button[kind="primary"] {background:#493326!important;border-color:#FB923C!important;}
[data-testid="stSidebar"] .stButton button[kind="primary"] p {color:#FDBA74!important;}
[data-testid="stSidebar"] .stButton button:hover {background:#493326!important;}
.overview-heading {position:relative;padding:.25rem 0 1rem;}
.overview-heading h1 {font-size:2.1rem;margin:.2rem 0;}
.overview-heading p {color:#B8BBC2!important;margin:0;}
.eyebrow {color:#FB923C!important;font-size:.75rem;font-weight:700;letter-spacing:.13em;}
.demo-tag {display:inline-block;margin-top:.65rem;color:#FDBA74!important;font-size:.72rem;letter-spacing:.05em;}
.overview-grid {display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin-bottom:12px;}
.overview-kpi {background:#2C3036;border:1px solid #41464E;border-radius:14px;padding:14px 18px;display:flex;flex-direction:column;gap:5px;min-width:0;}
.overview-kpi:hover {border-color:var(--accent);}
.kpi-icon {display:grid;place-items:center;width:30px;height:30px;background:#383C42;border-radius:8px;color:var(--accent)!important;font-size:18px;}
.overview-kpi strong {font-size:2rem;line-height:1.2;color:var(--accent);font-variant-numeric:tabular-nums;}
.overview-kpi small {font-size:.85rem;color:#D1D5DB!important;}
.overview-alert {background:#332820;border:1px solid #6B4D2E;border-radius:12px;padding:12px 16px;}
.overview-alert strong {color:#FDBA74!important;}
.overview-alert p {margin:3px 0 0;color:#E5E7EB!important;font-size:.85rem;}
[data-testid="stPlotlyChart"] {background:#2C3036;border:1px solid #41464E;border-radius:14px;overflow:hidden;padding:8px;}
@media(max-width:700px){.overview-grid{grid-template-columns:repeat(2,minmax(0,1fr));}.overview-heading h1{font-size:1.6rem;}}
/* Final shared polish: consistent panels and readable primary actions. */
.stButton>button[kind="primary"] p {color:#17191C!important;}
[data-testid="stSidebar"] .stButton button[kind="primary"] p {color:#FDBA74!important;}
[data-testid="stVerticalBlockBorderWrapper"] {border-radius:12px;}
[data-testid="stDownloadButton"] button {border:1px solid #FB923C;border-radius:9px;}
[data-testid="stTabs"] button {font-weight:600;}
[data-testid="stDataFrame"] {border-radius:9px;overflow:hidden;}
[data-testid="stMetricValue"] {font-variant-numeric:tabular-nums;}
@media(max-width:480px){.overview-grid{grid-template-columns:1fr;}.ops-header{padding:.85rem;}.ops-header h1{font-size:1.3rem;}}
</style>
"""

def inject_custom_css() -> None:
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

def render_page_header(title: str, subtitle: str) -> None:
    st.markdown(f"""<div class="ops-header"><h1>{escape(title)}</h1><p>{escape(subtitle)}</p></div>""", unsafe_allow_html=True)

def status_badge(status: str) -> str:
    s = (status or "").lower()
    if "blocked" in s or "incompatible" in s: cls = "badge-blocked"
    elif "escalated" in s or "reject" in s: cls = "badge-escalated"
    elif "pending" in s: cls = "badge-pending"
    elif any(x in s for x in ("approved","resolved","exact","completed")): cls = "badge-approved"
    else: cls = "badge-info"
    return f'<span class="badge {cls}">{escape(str(status or ""))}</span>'
