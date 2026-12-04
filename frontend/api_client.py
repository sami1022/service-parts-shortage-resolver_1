"""Unified API client connecting Streamlit to FastAPI (HTTP with embedded fallback)."""

from __future__ import annotations

import os
from threading import Lock
from typing import Any

import requests
from fastapi.testclient import TestClient

from backend.database import SessionLocal, init_db
from backend.main import app as fastapi_app
from data.seed_data import seed_database

DEFAULT_API_URL = os.getenv("RESOLVER_API_URL", "http://127.0.0.1:8000")

_embedded_lock = Lock()
_embedded_initialized = False
_embedded_client: TestClient | None = None


def _get_embedded_client() -> TestClient:
    global _embedded_initialized, _embedded_client
    with _embedded_lock:
        if not _embedded_initialized:
            init_db()
            db = SessionLocal()
            try:
                seed_database(db, force=False)
            finally:
                db.close()
            _embedded_client = TestClient(fastapi_app)
            _embedded_initialized = True
        assert _embedded_client is not None
        return _embedded_client


class ApiError(RuntimeError):
    """Raised when the backend returns an HTTP error."""


class ResolverApiClient:
    """Thin client supporting both live FastAPI HTTP and embedded TestClient mode."""

    def __init__(self, base_url: str = DEFAULT_API_URL):
        self.base_url = base_url.rstrip("/")
        self.mode = "Backend not selected"
        self._transport: str | None = None
        self._session = requests.Session()

    def _select_transport(self) -> None:
        if self._transport is not None:
            return
        # Probe with a read-only request, never a procurement or approval action.
        try:
            self._session.get(f"{self.base_url}/openapi.json", timeout=(1, 2))
        except (requests.ConnectionError, requests.ConnectTimeout):
            if self.base_url != "http://127.0.0.1:8000":
                raise ApiError("Configured FastAPI server is unavailable.")
            self._transport = "embedded"
            self.mode = "Embedded FastAPI (Local SQLite)"
        except requests.RequestException as exc:
            raise ApiError(f"Backend connection check failed: {exc}") from exc
        else:
            self._transport = "http"
            self.mode = "Live FastAPI HTTP"

    def _request(self, method: str, path: str, **kwargs) -> Any:
        self._select_transport()
        if self._transport == "embedded":
            resp = _get_embedded_client().request(method, path, **kwargs)
        else:
            try:
                resp = self._session.request(method, f"{self.base_url}{path}", timeout=5, **kwargs)
            except requests.RequestException as exc:
                # Never replay a potentially committed write against another backend.
                raise ApiError(f"Backend request failed; refresh state before retrying: {exc}") from exc

        if resp.status_code >= 400:
            try:
                detail = resp.json().get("detail", resp.text)
            except Exception:
                detail = resp.text
            raise ApiError(str(detail))
        return resp.json()

    def get_overview(self) -> dict[str, Any]:
        return self._request("GET", "/api/analytics/overview")

    def get_orders(
        self,
        status: str | None = None,
        urgency: str | None = None,
        search: str | None = None,
        only_blocked: bool = False,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"only_blocked": only_blocked}
        if status and status != "All":
            params["status"] = status
        if urgency and urgency != "All":
            params["urgency"] = urgency
        if search:
            params["search"] = search
        return self._request("GET", "/api/orders", params=params)

    def get_order_detail(self, repair_order_id: str) -> dict[str, Any]:
        return self._request("GET", f"/api/orders/{repair_order_id}")

    def get_schedule(self) -> dict[str, Any]:
        return self._request("GET", "/api/schedule")

    def get_parts(self) -> dict[str, Any]:
        return self._request("GET", "/api/parts")

    def get_branch_inventory(self) -> dict[str, Any]:
        return self._request("GET", "/api/inventory/branches")

    def get_supplier_inventory(self) -> dict[str, Any]:
        return self._request("GET", "/api/inventory/suppliers")

    def update_branch_inventory(self, inventory_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("PATCH", f"/api/inventory/branches/{inventory_id}", json=payload)

    def update_supplier_inventory(self, record_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("PATCH", f"/api/inventory/suppliers/{record_id}", json=payload)

    def add_supplier_option(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/api/inventory/suppliers", json=payload)

    def resolve_order(self, repair_order_id: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._request("POST", f"/api/agent/resolve/{repair_order_id}", json=payload or {})

    def reevaluate_order(self, repair_order_id: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._request("POST", f"/api/agent/reevaluate/{repair_order_id}", json=payload or {})

    def get_executions(self) -> dict[str, Any]:
        return self._request("GET", "/api/agent/executions")

    def get_execution(self, repair_order_id: str) -> dict[str, Any]:
        return self._request("GET", f"/api/agent/executions/{repair_order_id}")

    def get_pending_approvals(self) -> dict[str, Any]:
        return self._request("GET", "/api/approvals/pending")

    def submit_approval(self, repair_order_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", f"/api/approvals/{repair_order_id}", json=payload)

    def get_history(
        self,
        repair_order_id: str | None = None,
        manager_decision: str | None = None,
        event_type: str | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {}
        if repair_order_id and repair_order_id != "All":
            params["repair_order_id"] = repair_order_id
        if manager_decision and manager_decision != "All":
            params["manager_decision"] = manager_decision
        if event_type and event_type != "All":
            params["event_type"] = event_type
        return self._request("GET", "/api/analytics/history", params=params)

    def reset_demo_data(self) -> dict[str, Any]:
        return self._request("POST", "/api/system/reset-demo", json={"confirm": True})

    def get_inventory_movements(self):
        return self._request("GET", "/api/inventory/movements")

    def get_business_impact(self, baseline_cost: float, baseline_eta: float):
        return self._request('GET', '/api/analytics/impact', params={'baseline_cost': baseline_cost, 'baseline_eta': baseline_eta})
