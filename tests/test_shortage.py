"""Tests for Shortage Detection Agent, Inventory Search Agent, and SQLite Persistence."""

from __future__ import annotations

from backend.agents.inventory_search import build_search_plan, execute_inventory_search
from backend.agents.shortage_detection import detect_all_shortages, inspect_repair_order
from backend.models import BranchInventory, ServiceOrder
from data.seed_data import seed_database


def test_shortage_detection_identifies_blocked_orders(test_db_session):
    db, _, _ = test_db_session
    ro_1042 = inspect_repair_order(db, "RO-1042")
    assert ro_1042 is not None
    assert ro_1042["home_stock"] == 0
    assert ro_1042["shortage_quantity"] == 1
    assert ro_1042["is_blocked"] is True
    assert ro_1042["service_urgency"] == "Customer Waiting"

    # RO-1056 has sufficient home stock (14 >= 1) -> not blocked
    ro_1056 = inspect_repair_order(db, "RO-1056")
    assert ro_1056 is not None
    assert ro_1056["home_stock"] >= 1
    assert ro_1056["shortage_quantity"] == 0
    assert ro_1056["is_blocked"] is False

    # Partial stock shortage: RO-1043 needs 2, home has 1 -> shortage 1
    ro_1043 = inspect_repair_order(db, "RO-1043")
    assert ro_1043 is not None
    assert ro_1043["home_stock"] == 1
    assert ro_1043["shortage_quantity"] == 1
    assert ro_1043["is_blocked"] is True

    all_blocked = detect_all_shortages(db, only_blocked=True)
    assert len(all_blocked) >= 10
    assert all(item["is_blocked"] for item in all_blocked)


def test_inventory_search_plans_urgent_branches_first(test_db_session):
    db, _, _ = test_db_session
    order = db.query(ServiceOrder).filter(ServiceOrder.repair_order_id == "RO-1042").first()
    assert order is not None

    plan = build_search_plan(db, order, shortage_qty=1)
    assert len(plan) >= 3
    # Customer Waiting must prioritize nearest branch (North branch) before suppliers
    assert plan[0]["source_type"] == "Branch Transfer"
    assert plan[0]["source_name"] == "North branch"

    candidates, searched = execute_inventory_search(db, order, plan)
    assert len(candidates) == len(plan)
    assert len(searched) == len(plan)
    source_names = {c["source_name"] for c in candidates}
    assert "North branch" in source_names
    assert "Supplier X" in source_names


def test_database_persistence_does_not_overwrite_existing_data(test_db_session):
    db, SessionMaker, _ = test_db_session

    # Mutate branch stock
    north = db.query(BranchInventory).filter(BranchInventory.inventory_id == "BI-NORTH-01").first()
    assert north is not None
    north.quantity_available = 99
    db.commit()

    # Calling seed_database with force=False must NOT overwrite existing records
    did_seed = seed_database(db, force=False)
    assert did_seed is False

    # Verify change persists in a brand new session
    new_session = SessionMaker()
    try:
        refetched = (
            new_session.query(BranchInventory)
            .filter(BranchInventory.inventory_id == "BI-NORTH-01")
            .first()
        )
        assert refetched is not None
        assert refetched.quantity_available == 99
    finally:
        new_session.close()
