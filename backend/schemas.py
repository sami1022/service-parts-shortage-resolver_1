"""Pydantic v2 schemas for API requests, responses, and internal domain transfers."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, model_validator


class WeightConfig(BaseModel):
    """Configurable weighted scoring parameters (must sum to 1.0)."""

    speed: float = Field(0.40, ge=0.0, le=1.0)
    cost: float = Field(0.25, ge=0.0, le=1.0)
    fit: float = Field(0.20, ge=0.0, le=1.0)
    reliability: float = Field(0.15, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def validate_sum_to_one(self) -> "WeightConfig":
        total = round(self.speed + self.cost + self.fit + self.reliability, 4)
        if abs(total - 1.0) > 0.005:
            raise ValueError(f"Scoring weights must sum to 1.0 (100%), got {total:.4f}")
        return self


class ResolveOrderRequest(BaseModel):
    """Request payload to run or re-run the shortage resolver agent."""

    weights: WeightConfig = Field(default_factory=WeightConfig)
    max_retries: int = Field(3, ge=1, le=10)
    trigger_reason: str = "Initial shortage resolution"


class ReEvaluateRequest(BaseModel):
    """Request payload to re-evaluate an active or rejected resolution."""

    weights: WeightConfig = Field(default_factory=WeightConfig)
    trigger_reason: str = "Manual re-evaluation"


class ApprovalActionRequest(BaseModel):
    """Manager approval, edit, or rejection payload."""

    action: str = Field(..., pattern="^(Approve|Edit|Reject)$")
    selected_option_id: str | None = None
    reason: str = Field("", max_length=500)
    apply_schedule: bool = True
    expected_updated_at: str | None = None


class BranchInventoryUpdateRequest(BaseModel):
    """Simulated update for branch inventory records."""

    quantity_available: int | None = Field(None, ge=0)
    estimated_delivery_hours: float | None = Field(None, ge=0.0)
    transfer_cost: float | None = Field(None, ge=0.0)
    unit_cost: float | None = Field(None, ge=0.0)
    reliability_rate: float | None = Field(None, ge=0.0, le=1.0)
    trigger_reevaluation_for_order: str | None = None


class SupplierInventoryUpdateRequest(BaseModel):
    """Simulated update for supplier inventory records."""

    quantity_available: int | None = Field(None, ge=0)
    estimated_delivery_hours: float | None = Field(None, ge=0.0)
    unit_cost: float | None = Field(None, ge=0.0)
    freight_cost: float | None = Field(None, ge=0.0)
    reliability_rate: float | None = Field(None, ge=0.0, le=1.0)
    approved_supplier: bool | None = None
    trigger_reevaluation_for_order: str | None = None


class NewSupplierOptionRequest(BaseModel):
    """Simulate adding a new supplier inventory option dynamically."""

    supplier_id: str = Field(..., min_length=2, max_length=50)
    supplier_name: str = Field(..., min_length=2, max_length=120)
    part_id: str
    alternate_part_id: str | None = None
    quantity_available: int = Field(..., ge=0)
    unit_cost: float = Field(..., ge=0.0)
    freight_cost: float = Field(..., ge=0.0)
    estimated_delivery_hours: float = Field(..., ge=0.0)
    reliability_rate: float = Field(..., ge=0.0, le=1.0)
    approved_supplier: bool = True
    trigger_reevaluation_for_order: str | None = None


class ResetDemoRequest(BaseModel):
    """Explicit confirmation required to reset synthetic demo data."""

    confirm: bool = False


class ServiceOrderOut(BaseModel):
    repair_order_id: str
    customer_id: str
    vehicle_id: str
    vehicle_make: str
    vehicle_model: str
    vehicle_year: int
    vehicle_variant: str
    required_part_id: str
    required_part_name: str | None = None
    required_quantity: int
    home_stock: int = 0
    shortage_quantity: int = 0
    is_blocked: bool = False
    priority_score: int = 0
    service_urgency: str
    workshop_bay: str
    technician_id: str
    order_status: str
    created_at: datetime


class AgentExecutionOut(BaseModel):
    agent_execution_id: str
    repair_order_id: str
    status: str
    retry_count: int
    max_retries: int
    recommended_option_id: str | None
    recommended_score: float | None
    explanation: str
    weights: dict[str, float]
    search_plan: list[dict[str, Any]]
    sources_searched: list[dict[str, Any]]
    compatibility_results: list[dict[str, Any]]
    ranked_options: list[dict[str, Any]]
    rejected_options: list[dict[str, Any]]
    schedule_suggestion: dict[str, Any]
    activity_log: list[dict[str, Any]]
    created_at: datetime
    updated_at: datetime
