"""SQLAlchemy ORM models for the Service Parts Shortage Resolver Agent."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base
from utils.helpers import utc_now


class Part(Base):
    """Master catalog of automotive parts (OEM and aftermarket/alternates)."""

    __tablename__ = "parts"

    part_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    part_name: Mapped[str] = mapped_column(String(150), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    manufacturer: Mapped[str] = mapped_column(String(100), nullable=False)
    part_number: Mapped[str] = mapped_column(String(80), nullable=False)
    compatible_vehicle_make: Mapped[str] = mapped_column(String(80), nullable=False)
    compatible_vehicle_model: Mapped[str] = mapped_column(String(80), nullable=False)
    compatible_vehicle_year: Mapped[int] = mapped_column(Integer, nullable=False)
    compatible_vehicle_variant: Mapped[str] = mapped_column(String(80), nullable=False)
    is_safety_critical: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    part_type: Mapped[str] = mapped_column(String(30), default="OEM", nullable=False)


class ServiceOrder(Base):
    """Dealership workshop repair orders requiring spare parts."""

    __tablename__ = "service_orders"

    repair_order_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    customer_id: Mapped[str] = mapped_column(String(50), nullable=False)
    vehicle_id: Mapped[str] = mapped_column(String(50), nullable=False)
    vehicle_make: Mapped[str] = mapped_column(String(80), nullable=False)
    vehicle_model: Mapped[str] = mapped_column(String(80), nullable=False)
    vehicle_year: Mapped[int] = mapped_column(Integer, nullable=False)
    vehicle_variant: Mapped[str] = mapped_column(String(80), nullable=False)
    required_part_id: Mapped[str] = mapped_column(
        String(50), ForeignKey("parts.part_id"), nullable=False
    )
    required_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    service_urgency: Mapped[str] = mapped_column(String(40), nullable=False)
    workshop_bay: Mapped[str] = mapped_column(String(30), nullable=False)
    technician_id: Mapped[str] = mapped_column(String(50), nullable=False)
    order_status: Mapped[str] = mapped_column(String(50), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)


class BranchInventory(Base):
    """Inventory levels across home dealership and partner branches."""

    __tablename__ = "branch_inventory"

    inventory_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    branch_id: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    branch_name: Mapped[str] = mapped_column(String(120), nullable=False)
    part_id: Mapped[str] = mapped_column(
        String(50), ForeignKey("parts.part_id"), index=True, nullable=False
    )
    quantity_available: Mapped[int] = mapped_column(Integer, nullable=False)
    distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    unit_cost: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    transfer_cost: Mapped[float] = mapped_column(Float, nullable=False)
    estimated_delivery_hours: Mapped[float] = mapped_column(Float, nullable=False)
    reliability_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.95)
    is_home_branch: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_updated: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)


class SupplierInventory(Base):
    """External supplier catalog and simulated live availability."""

    __tablename__ = "supplier_inventory"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    supplier_id: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    supplier_name: Mapped[str] = mapped_column(String(120), nullable=False)
    part_id: Mapped[str] = mapped_column(
        String(50), ForeignKey("parts.part_id"), index=True, nullable=False
    )
    alternate_part_id: Mapped[str | None] = mapped_column(String(50), nullable=True)
    quantity_available: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_cost: Mapped[float] = mapped_column(Float, nullable=False)
    freight_cost: Mapped[float] = mapped_column(Float, nullable=False)
    estimated_delivery_hours: Mapped[float] = mapped_column(Float, nullable=False)
    reliability_rate: Mapped[float] = mapped_column(Float, nullable=False)
    approved_supplier: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_updated: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)


class FitmentRule(Base):
    """Deterministic compatibility and simulated fitment approval rules."""

    __tablename__ = "fitment_rules"

    rule_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    requested_part_id: Mapped[str] = mapped_column(
        String(50), ForeignKey("parts.part_id"), index=True, nullable=False
    )
    candidate_part_id: Mapped[str] = mapped_column(
        String(50), ForeignKey("parts.part_id"), index=True, nullable=False
    )
    vehicle_make: Mapped[str] = mapped_column(String(80), nullable=False)
    vehicle_model: Mapped[str] = mapped_column(String(80), nullable=False)
    vehicle_year: Mapped[int] = mapped_column(Integer, nullable=False)
    vehicle_variant: Mapped[str] = mapped_column(String(80), nullable=False)
    compatibility_status: Mapped[str] = mapped_column(String(60), nullable=False)
    fitment_score: Mapped[float] = mapped_column(Float, nullable=False)
    approval_reference: Mapped[str] = mapped_column(String(120), nullable=False)


class WorkshopSchedule(Base):
    """Simulated workshop bay and technician schedule records."""

    __tablename__ = "workshop_schedule"

    schedule_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    repair_order_id: Mapped[str] = mapped_column(
        String(50), ForeignKey("service_orders.repair_order_id"), index=True, nullable=False
    )
    bay_id: Mapped[str] = mapped_column(String(30), nullable=False)
    technician_id: Mapped[str] = mapped_column(String(50), nullable=False)
    scheduled_start: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    scheduled_end: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    estimated_repair_hours: Mapped[float] = mapped_column(Float, nullable=False)
    schedule_status: Mapped[str] = mapped_column(String(50), nullable=False)


class DecisionAuditLog(Base):
    """Audit trail of agent recommendations, manager decisions, and simulation events."""

    __tablename__ = "decisions_audit_logs"

    decision_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    repair_order_id: Mapped[str] = mapped_column(
        String(50), ForeignKey("service_orders.repair_order_id"), index=True, nullable=False
    )
    selected_option: Mapped[str] = mapped_column(String(180), nullable=False)
    recommendation_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    recommendation_reason: Mapped[str] = mapped_column(Text, nullable=False)
    manager_decision: Mapped[str] = mapped_column(String(50), nullable=False)
    decision_timestamp: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)
    agent_execution_id: Mapped[str] = mapped_column(String(60), index=True, nullable=False)
    event_type: Mapped[str] = mapped_column(String(60), default="Recommendation", nullable=False)


class AgentExecution(Base):
    """Persisted state of an agent resolution cycle (OBSERVE->PLAN->ACT->EVALUATE->RE-PLAN)."""

    __tablename__ = "agent_executions"

    agent_execution_id: Mapped[str] = mapped_column(String(60), primary_key=True)
    repair_order_id: Mapped[str] = mapped_column(
        String(50), ForeignKey("service_orders.repair_order_id"), index=True, nullable=False
    )
    status: Mapped[str] = mapped_column(String(50), nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_retries: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    recommended_option_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    recommended_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    weights_json: Mapped[str] = mapped_column(Text, nullable=False)
    search_plan_json: Mapped[str] = mapped_column(Text, nullable=False)
    sources_searched_json: Mapped[str] = mapped_column(Text, nullable=False)
    compatibility_results_json: Mapped[str] = mapped_column(Text, nullable=False)
    ranked_options_json: Mapped[str] = mapped_column(Text, nullable=False)
    rejected_options_json: Mapped[str] = mapped_column(Text, nullable=False)
    excluded_option_ids_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    schedule_suggestion_json: Mapped[str] = mapped_column(Text, nullable=False)
    activity_log_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)


class InventoryMovement(Base):
    __tablename__ = "inventory_movements"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(30))
    record_id: Mapped[str] = mapped_column(String(80))
    part_id: Mapped[str] = mapped_column(String(50))
    before: Mapped[int] = mapped_column(Integer)
    after: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(100))
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
