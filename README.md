# Service Parts Shortage Resolver Agent

**Competition:** Tek-Qubit: Women of Impact 2026  
**Team:** CodeCatalysts  
**Theme:** AI & Automation – Intelligent Solutions for Operations  

---

## 1. Project Introduction

The **Service Parts Shortage Resolver Agent** is a full-stack, offline-capable prototype of an automotive dealership spare-parts shortage resolution system. Rather than merely reporting stockouts, the application detects repair orders blocked by missing parts, investigates multi-branch and external supplier inventory, validates part fitment using deterministic compatibility rules, ranks sourcing alternatives with a transparent weighted scoring engine, proposes workshop bay schedule adjustments, and enforces human-in-the-loop manager approval before simulating procurement.

---

## 2. Problem Statement

Automobile dealerships frequently encounter spare-parts shortages during vehicle servicing. When a required part is unavailable at the home dealership:

- Repair orders stall in blocked states.
- Vehicles occupy productive workshop bays.
- Technicians and service advisors lose billable hours.
- Customers face extended wait times and uncertain delivery promises.
- Staff manually call sister branches, check supplier catalogs, verify part cross-references, compare freight/transfer costs, and re-coordinate bay schedules.

---

## 3. Proposed Solution

This system automates the end-to-end investigation and decision-support workflow through a modular Python agent pipeline:

1. **Detects** repair orders blocked by insufficient home-dealership stock.
2. **Plans & Searches** across dealership branches and approved suppliers using urgency-aware prioritization.
3. **Validates** exact OEM and alternate part compatibility deterministically (never guessed by an LLM).
4. **Scores & Ranks** valid sourcing options on Speed, Cost, Fit, and Reliability.
5. **Recommends** the optimal valid sourcing option with a quantitative, human-readable explanation.
6. **Proposes** workshop bay and technician schedule adjustments.
7. **Requests Human Approval** (`Approve`, `Edit`, `Reject`) prior to simulated procurement.
8. **Logs** every agent trace, recommendation, inventory change, and manager decision in SQLite.
9. **Re-Evaluates** automatically when inventory quantities, ETAs, reliability, or manager decisions change.

---

## 4. Key Features

- **Real-Time Shortage Detection:** Scans all repair orders against home dealership inventory and prioritizes by customer waiting status and urgency.
- **Planned Multi-Source Inventory Search:** Prioritizes nearby branches for urgent/waiting customers and balances cost vs. speed for standard orders.
- **Deterministic Compatibility Safety Gate:** Rejects incompatible parts, unapproved suppliers, insufficient stock, and unverified alternates *before* cost normalization or ranking.
- **Weighted Sourcing Engine:** Implements the exact competition scoring formula with configurable weights (must sum to 100%).
- **Workshop Schedule Suggestions:** Separates current schedule state from proposed post-arrival repair slots, updating only upon manager approval.
- **Human Approval Center:** Supports `Approve`, `Edit` (choose another valid option), and `Reject` (triggers automatic re-planning or escalation).
- **Live Re-Evaluation & Simulation:** Modify branch/supplier stock, ETA, freight, or reliability—or add a new simulated supplier—and observe score deltas in real time.
- **Persistent SQLite Audit Trail & CSV Export:** Survives application restarts; includes a confirmation-protected **Reset Demo Data** utility.

---

## 5. Agent Workflow (`OBSERVE → PLAN → ACT → EVALUATE → RE-PLAN`)

```text
OBSERVE  ──▶ Read service orders, check home stock, compute shortage & urgency
   │
   ▼
PLAN     ──▶ Prioritize branches & suppliers by urgency, distance, ETA, reliability
   │
   ▼
ACT      ──▶ Query inventory sources -> Deterministic Fitment Gate -> Weighted Ranking -> Schedule Proposal
   │
   ▼
EVALUATE ──▶ Valid option exists? ──(No)──▶ Escalate to Inventory Manager & Service Advisor
   │
  (Yes)
   ▼
PENDING APPROVAL ──▶ Manager Approves / Edits ──▶ Simulated Procurement + Schedule Update + Audit Log
   │
 (Reject / Stock or ETA Change)
   ▼
RE-PLAN  ──▶ Exclude rejected option or refresh inventory, track score deltas, enforce max retry limit
```

---

## 6. Technical Architecture

- **Frontend (`app.py`, `frontend/`):** 7-page Streamlit operations dashboard with Plotly visualizations and custom light-theme CSS.
- **Backend (`backend/main.py`, `backend/routes/`):** FastAPI REST API with Pydantic v2 validation.
- **Agents (`backend/agents/`):** `shortage_detection.py`, `inventory_search.py`, `recommendation_agent.py`, `orchestrator.py`.
- **Domain Services (`backend/services/`):** `compatibility.py`, `ranking.py`, `scheduling.py`, `approval.py`, `decision_logger.py`.
- **Persistence (`backend/database.py`, `backend/models.py`, `data/seed_data.py`):** SQLite + SQLAlchemy ORM (auto-initializes and seeds only when empty).

---

## 7. Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | Streamlit, Plotly, Custom CSS |
| **Backend** | Python 3.14, FastAPI, Uvicorn, Pydantic |
| **Database** | SQLite, SQLAlchemy ORM |
| **Data Processing** | Pandas, NumPy |
| **Testing** | Pytest, FastAPI TestClient |

*No paid APIs, external LLM keys, or internet connectivity are required to run the application after dependencies are installed.*

---

## 8. Database Design

The local SQLite database (`service_parts_resolver.db`) contains 8 normalized tables:

1. `service_orders` — Repair orders, vehicle make/model/year/variant, required part, urgency, bay, technician, status.
2. `parts` — Master catalog of 24 OEM and alternate parts with safety-critical flags.
3. `branch_inventory` — Home dealership (`BR-HOME`) and 5 regional branches (`North`, `East`, `South`, `West`, `Metro Regional Hub`).
4. `supplier_inventory` — 6 simulated external suppliers with unit costs, freight, ETAs, reliability, and approval flags.
5. `fitment_rules` — Deterministic simulated fitment rules (including `FR-27` and incompatible mappings like `FR-99`).
6. `workshop_schedule` — Simulated bay (`Bay 1`–`Bay 6`) and technician assignments.
7. `decisions_audit_logs` — Persisted audit log of recommendations, approvals, rejections, escalations, and inventory updates.
8. `agent_executions` — Persisted agent orchestration traces, plans, compatibility checks, rankings, and retry counters.

---

## 9. Ranking Formula

Only candidates passing all deterministic safety gates (approved supplier, sufficient stock, and verified `Exact OEM match` or `Approved alternate`) are scored:

$$\text{Score} = 0.40 \times \text{Speed} + 0.25 \times \text{Cost} + 0.20 \times \text{Fit} + 0.15 \times \text{Reliability}$$

Where:
- **Speed:** $\max(0, 1 - \text{ETA} / 48)$
- **Cost:** $\text{Lowest Valid Total Cost} / \text{Option Total Cost}$
- **Fit:** `1.00` for Exact OEM match, `0.80` for Approved alternate
- **Reliability:** Historical on-time delivery rate (`0.0` to `1.0`)

---

## 10. Worked Demo Scenario (`RO-1042`)

- **Order:** `RO-1042` (`2023 Toyota Camry XSE`, **Front Brake Pad Set** `PART-BRK-101`, **Customer Waiting**, **Bay 3**, Home Stock = `0`)
- **Rejected Option:** `BudgetParts Direct` (`PART-BRK-999`, `$44.00`, `3h` ETA) — gated out as **Incompatible** (`FR-99`).
- **Option A (Branch Transfer — North branch):** OEM (`PART-BRK-101`), Qty `4`, ETA `4.0h`, Part `$84` + Transfer `$6` = `$90.00`.
  - Speed `0.92`, Cost `0.74`, Fit `1.00`, Reliability `0.95` → **Final Score: `0.90`** *(Recommended)*
- **Option B (Supplier Order — Supplier X):** Approved alternate (`PART-BRK-101-ALT`, Rule `FR-27`), Qty `12`, ETA `24.0h`, Part `$62` + Freight `$5` = `$67.00`.
  - Speed `0.50`, Cost `1.00`, Fit `0.80`, Reliability `0.88` → **Final Score: `0.74`**
- **Dynamic Re-Evaluation (`North branch` ETA → `30h`):**
  - Option A Speed drops to `0.38`, Final Score drops to **`0.68`**.
  - Option B rises to **#1** at **`0.74`** and becomes the new recommendation.

---

## 11. Installation Instructions (Windows PowerShell)

```powershell
# 1. Navigate to project directory
cd C:\Users\samiksha\.gemini\antigravity\scratch\service-parts-shortage-resolver

# 2. (Optional) Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Install dependencies
python -m pip install -r requirements.txt
```

---

## 12. How to Run the Application (Windows PowerShell)

### Option A: Run FastAPI Backend + Streamlit Frontend (Recommended)

Open **Terminal 1** for the FastAPI REST server:
```powershell
cd C:\Users\samiksha\.gemini\antigravity\scratch\service-parts-shortage-resolver
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open **Terminal 2** for the Streamlit dashboard:
```powershell
cd C:\Users\samiksha\.gemini\antigravity\scratch\service-parts-shortage-resolver
python -m streamlit run app.py
```

Then open your browser to `http://localhost:8501` (FastAPI interactive docs at `http://127.0.0.1:8000/docs`).

### Option B: Single-Command Embedded Mode

If FastAPI is not running separately on port `8000`, `app.py` automatically routes requests through FastAPI's embedded ASGI client backed by the same local SQLite database:

```powershell
cd C:\Users\samiksha\.gemini\antigravity\scratch\service-parts-shortage-resolver
python -m streamlit run app.py
```

---

## 13. How to Run Tests

```powershell
cd C:\Users\samiksha\.gemini\antigravity\scratch\service-parts-shortage-resolver
python -m pytest -v
```

---

## 14. Screenshots

- **Page 1 — Overview Dashboard:** Live KPI cards, repair-order status chart, shortage distribution chart, branch inventory overview, and recent activity feed.
- **Page 2 — Repair Orders:** Search/filter table of blocked and open orders with one-click launch into Agent Workspace.
- **Page 3 — Agent Workspace:** Search plan, deterministic compatibility table, weighted score breakdown chart, quantitative explanation, and live ETA/stock simulation controls.
- **Page 4 — Inventory Management:** Branch/supplier stock tables, simulated updates, and parts/fitment rule reference.
- **Page 5 — Approval Center:** Pending recommendations with Approve, Edit, and Reject workflows plus Escalated orders.
- **Page 6 — Workshop Scheduling:** Bay timeline Gantt chart, technician workload, and proposed schedule adjustments.
- **Page 7 — Decision History:** Filterable audit trail and CSV export.

---

## 15. Limitations

- All dealership branches, parts catalogs, fitment rules (`FR-27`, `FR-99`), supplier inventories, and workshop schedules are **synthetic/simulated** for prototype demonstration and do not represent real-world OEM fitment certification.
- Procurement and branch transfer actions deduct simulated inventory locally and do not integrate with live dealership DMS/ERP APIs or place real purchase orders.
- Schedule suggestions use deterministic time-window conflict checks rather than full multi-day constraint optimization.

---

## 16. Future Enhancements

- Integration with live Dealer Management Systems (DMS) and OEM Electronic Parts Catalogs (EPC).
- Optional natural-language summary layer powered by local/cloud LLMs (strictly read-only, never overriding deterministic fitment gates).
- Automated multi-part bundling and carrier tracking webhooks.
- Role-based authentication for Service Advisors, Parts Managers, and Workshop Controllers.

---

## 17. Team Information

- **Project:** Service Parts Shortage Resolver Agent
- **Team:** CodeCatalysts
- **Competition:** Tek-Qubit: Women of Impact 2026
- **Track:** AI & Automation – Intelligent Solutions for Operations
