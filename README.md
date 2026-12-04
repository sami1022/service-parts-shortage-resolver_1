# ServiceParts AI

### Service Parts Shortage Resolver Agent

**Team CodeCatalysts · Tek-Qubit: Women of Impact 2026**  
**Track:** AI & Automation – Intelligent Solutions for Operations

![Python](https://img.shields.io/badge/Python-3.14-3776AB) ![Streamlit](https://img.shields.io/badge/Frontend-Streamlit-FB923C) ![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688) ![Tests](https://img.shields.io/badge/Regression_tests-22_passed-22C55E) ![Prototype](https://img.shields.io/badge/Environment-Simulated-64748B)

> From a blocked repair order to an explainable, manager-approved sourcing decision — with adaptive replanning when conditions change.

## Overview

ServiceParts AI is an offline-capable, full-stack prototype for automotive dealership parts-shortage resolution. It detects blocked repair orders, searches branch and supplier inventory, validates part compatibility, ranks sourcing alternatives, proposes workshop schedule adjustments and requests manager approval before simulated procurement.

Unlike a static inventory dashboard, the agent can reconsider recommendations when stock, delivery estimates or other sourcing conditions change. Its decisions are explainable and persisted for audit. The implementation uses deterministic rules and weighted scoring, not an external LLM.

## Problem statement

Missing service parts can stall repairs, occupy workshop bays, reduce productive technician time and create uncertainty for customers. Manual sourcing requires staff to contact branches and suppliers, verify fitment, compare cost and delivery time, and coordinate workshop schedules.

ServiceParts AI brings these activities into one decision-support workflow, with safety checks and human oversight.

## Key capabilities

| Capability | Implementation |
| --- | --- |
| Shortage detection | Compare required quantities against home dealership stock and prioritize urgent repair orders. |
| Multi-source search | Investigate dealership branches and simulated external suppliers. |
| Compatibility safety gate | Exclude incompatible parts, unverified alternates, insufficient stock and unapproved suppliers before ranking. |
| Explainable recommendations | Compare valid options using configurable speed, cost, fit and reliability weights. |
| Dynamic replanning | Re-evaluate after simulated disruptions or rejection, track recommendation changes and enforce retry limits. |
| Human oversight | Approve, edit or reject recommendations; require fresh approval for revised recommendations. |
| Inventory integrity | Guard against stale approvals, duplicate procurement and insufficient stock; persist stock changes. |
| Workshop scheduling | Propose bay and technician adjustments and apply them only after approval. |
| Business impact | Compare approved simulated outcomes against editable cost and ETA baselines. |
| Auditability | Persist decisions, execution snapshots and inventory events; export reports as CSV. |

## Agentic workflow

```mermaid
flowchart TD
    A[Observe: detect shortage and urgency] --> B[Plan: prioritize inventory sources]
    B --> C[Act: search and validate compatibility]
    C --> D[Evaluate: rank valid options]
    D --> E{Valid option available?}
    E -->|No| F[Escalate for human intervention]
    E -->|Yes| G[Recommend source and schedule proposal]
    G --> H{Manager decision or disruption}
    H -->|Approve or valid edit| I[Validate current stock and revision]
    I -->|Valid| J[Simulated procurement and schedule update]
    I -->|Stale or unavailable| K[Replan or require fresh review]
    H -->|Reject or sourcing change| K
    K --> L{Retry budget available?}
    L -->|Yes| B
    L -->|No| F
    J --> M[Persist outcome and audit trail]
    F --> M
```

## System architecture

```mermaid
flowchart LR
    U[Service advisor / manager] --> UI[Streamlit UI]
    UI --> API[FastAPI REST / embedded ASGI]
    API --> O[Agent orchestrator]
    O --> S[Shortage detection and inventory search]
    O --> R[Compatibility and ranking]
    O --> W[Scheduling and approval services]
    API --> BI[Business impact analytics]
    S --> DB[(SQLite / SQLAlchemy)]
    R --> DB
    W --> DB
    BI --> DB
    O --> DB
```

| Layer | Technologies |
| --- | --- |
| Frontend | Streamlit, Plotly, custom CSS — Graphite & Orange theme |
| Backend | Python, FastAPI, Uvicorn, Pydantic |
| Persistence | SQLite, SQLAlchemy ORM |
| Data processing | Pandas, NumPy |
| HTTP clients | Requests, HTTPX |
| Testing | Pytest, FastAPI TestClient |

No paid APIs or external LLM credentials are required. After dependencies are installed, the prototype can run locally without internet connectivity.

## Application workspace

| Page | Purpose |
| --- | --- |
| Overview Dashboard | Operational KPIs, order status, urgency and inventory charts |
| Repair Orders | Search, filter and inspect shortages; launch agent resolution |
| Agent Workspace | Search plan, fitment checks, rankings, explanations and disruption simulation |
| Inventory Management | Branch and supplier stock, low-stock alerts, fitment rules and stock history |
| Manager Approval Center | Human review, approval, alternative selection, rejection and escalation |
| Workshop Scheduling | Bay overview, date-filtered timeline, proposals and technician workload |
| Business Impact Analysis | Scenario baselines, projected savings, operational rates and CSV export |
| Decision History | Filterable audit trail, reasoning inspection, execution snapshots and CSV export |

## Explainable ranking

Only candidates passing deterministic safety checks enter the ranking engine. Default weights are configurable and must sum to 100%.

**Score = 0.40 × Speed + 0.25 × Cost + 0.20 × Fit + 0.15 × Reliability**

- **Speed:** `max(0, 1 - ETA / 48)`
- **Cost:** lowest valid total cost divided by candidate total cost
- **Fit:** 1.00 for exact OEM match; 0.80 for approved alternate
- **Reliability:** simulated on-time delivery rate between 0 and 1

The score is a weighted decision score, not a probability or model confidence estimate.

## Demo scenarios

### Scenario 1 — Resolve and adapt (RO-1042)

A 2023 Toyota Camry XSE requires one Front Brake Pad Set (`PART-BRK-101`). Home stock is zero, the customer is waiting and Bay 3 is assigned.

| Source | Fit | Total cost | ETA | Initial score |
| --- | --- | ---: | ---: | ---: |
| North branch | Exact OEM | $90 | 4 h | 0.90 |
| Supplier X | Approved alternate (FR-27) | $67 | 24 h | 0.74 |
| BudgetParts Direct | Incompatible (FR-99) | $44 | 3 h | Excluded |

1. Reset demo data if needed and load RO-1042 from the sidebar.
2. Resolve the shortage. North branch is initially recommended with default weights.
3. Simulate a North branch stock-out in the disruption controls. Supplier X becomes the recommended valid alternative. Alternatively, changing North branch ETA to 30 hours reduces its score to approximately 0.68, below Supplier X.
4. Review the revised recommendation and approve it in the Manager Approval Center.
5. Inspect inventory (Supplier X stock decreases from 12 to 11 for the one-unit order), the updated schedule, business impact and decision history.

### Scenario 2 — Safe escalation (RO-1055)

Load RO-1055 using the sidebar shortcut and resolve the shortage. With the original demo data, Precision Motors has no available stock and GreyMarket Imports is unapproved. The agent escalates rather than recommending an unsafe or unavailable source.

## Projected business impact

For the approved Supplier X outcome in Scenario 1, using the default illustrative baseline of $100 and 48 hours per order:

| Metric | Baseline | Approved option | Projected improvement |
| --- | ---: | ---: | ---: |
| Sourcing cost | $100 | $67 | $33 (33%) |
| Delivery ETA | 48 h | 24 h | 24 h (50%) |

These are **scenario estimates**, not measured dealership performance. The baseline is editable; it is not the initial North branch recommendation. Delivery ETA savings do not establish actual repair completion, customer waiting time or workshop utilization improvements.

The analytics page also reports agent resolution, manager approval and replanning rates with explicit denominators. Metrics without applicable data are displayed as N/A where supported.

## Repository structure

```text
service-parts-shortage-resolver/
├── app.py                    # Streamlit entry point
├── .streamlit/config.toml     # Application theme
├── backend/
│   ├── main.py                # FastAPI entry point
│   ├── database.py            # Database setup
│   ├── models.py              # ORM models
│   ├── schemas.py             # API validation
│   ├── agents/                # Detection, search, recommendation, orchestration
│   ├── routes/                # REST endpoints
│   └── services/              # Ranking, compatibility, approval, scheduling, impact
├── data/seed_data.py          # Synthetic demo dataset
├── frontend/                 # Eight workspace pages and API client
├── tests/                    # Automated regression tests
├── utils/                    # Shared helpers
├── requirements.txt
└── README.md
```

The local database is initialized and seeded when empty. Core entities include repair orders, parts, branch inventory, supplier inventory, fitment rules, workshop schedules, audit logs and agent executions. Runtime database files are excluded from Git.

## Getting started

**Prerequisites:** Python (tested on Python 3.14.0), pip and a local copy of this repository. Open a terminal in the folder containing `app.py` and `requirements.txt`.

### Install dependencies (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

### Run locally — single-command mode

```powershell
python -m streamlit run app.py
```

Open [http://localhost:8501](http://localhost:8501). When the separate backend is not running, the application uses its embedded ASGI client.

### Optional: separate backend and frontend

In terminal 1, from the repository root:

```powershell
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

In terminal 2, from the same folder and environment:

```powershell
python -m streamlit run app.py
```

API documentation: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

## Testing and validation

```powershell
python -m pytest tests -v
```

Latest reported regression run: **22 passed, 0 failed, 1 dependency deprecation warning, 4.72 seconds** (Windows, Python 3.14.0).

Coverage includes shortage detection, inventory search, fitment validation, ranking, approval/rejection, stale approval protection, stock changes, replanning, retry management, escalation, API endpoints and database persistence.

All eight redesigned pages have been visually checked. Detailed functional scenarios were exercised before the final UI changes; the final post-redesign end-to-end interactive regression run is deferred. A fresh installation from the remote repository has not yet been independently verified.

## Safety, limitations and scope

- All parts, fitment rules, inventories, suppliers and schedules are synthetic. Compatibility checks are not real-world OEM fitment certification.
- Procurement and stock transfers are local simulations; no actual purchase orders or DMS/ERP transactions are performed.
- Scheduling uses deterministic time-window checks rather than comprehensive workshop optimization.
- Business impact is illustrative, not a validated production ROI estimate.
- The prototype is intended for local demonstration, not production deployment.

## Future enhancements

- Live DMS/ERP and OEM electronic parts catalog integrations.
- Role-based authentication and production-grade authorization.
- Multi-part sourcing, carrier tracking and event-driven updates.
- Advanced workshop scheduling optimization and operational KPI validation.
- Optional read-only natural-language explanations that cannot override deterministic safety gates.

## Team

**CodeCatalysts**  
Tek-Qubit: Women of Impact 2026  
AI & Automation – Intelligent Solutions for Operations

*Built to demonstrate explainable, adaptive and human-supervised service operations automation.*
