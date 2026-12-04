"""Tests for Deterministic Compatibility Validation Engine."""

from __future__ import annotations

from backend.models import Part, ServiceOrder
from backend.services.compatibility import validate_candidate_fitment


def test_exact_oem_compatibility(test_db_session):
    db, _, _ = test_db_session
    order = db.query(ServiceOrder).filter(ServiceOrder.repair_order_id == "RO-1042").first()
    req_part = db.query(Part).filter(Part.part_id == "PART-BRK-101").first()

    candidate = {
        "option_id": "BRANCH-BR-NORTH-PART-BRK-101",
        "source_type": "Branch Transfer",
        "source_name": "North branch",
        "candidate_part_id": "PART-BRK-101",
        "quantity_available": 4,
        "approved_supplier": True,
    }
    res = validate_candidate_fitment(db, order, req_part, candidate)
    assert res["compatibility_status"] == "Exact OEM match"
    assert res["fitment_score"] == 1.0
    assert res["is_compatible"] is True
    assert res["is_valid_option"] is True


def test_approved_alternate_compatibility_fr27(test_db_session):
    db, _, _ = test_db_session
    order = db.query(ServiceOrder).filter(ServiceOrder.repair_order_id == "RO-1042").first()
    req_part = db.query(Part).filter(Part.part_id == "PART-BRK-101").first()

    candidate = {
        "option_id": "SUP-SUP-X-PART-BRK-101-ALT",
        "source_type": "Supplier Order",
        "source_name": "Supplier X",
        "candidate_part_id": "PART-BRK-101-ALT",
        "quantity_available": 12,
        "approved_supplier": True,
    }
    res = validate_candidate_fitment(db, order, req_part, candidate)
    assert res["compatibility_status"] == "Approved alternate"
    assert res["fitment_score"] == 0.8
    assert "FR-27" in res["approval_reference"]
    assert res["is_compatible"] is True
    assert res["is_valid_option"] is True


def test_reject_incompatible_part(test_db_session):
    db, _, _ = test_db_session
    order = db.query(ServiceOrder).filter(ServiceOrder.repair_order_id == "RO-1042").first()
    req_part = db.query(Part).filter(Part.part_id == "PART-BRK-101").first()

    candidate = {
        "option_id": "SUP-SUP-BUDGET-PART-BRK-999",
        "source_type": "Supplier Order",
        "source_name": "BudgetParts Direct",
        "candidate_part_id": "PART-BRK-999",
        "quantity_available": 25,
        "approved_supplier": True,
    }
    res = validate_candidate_fitment(db, order, req_part, candidate)
    assert res["compatibility_status"] == "Incompatible"
    assert res["fitment_score"] == 0.0
    assert res["is_compatible"] is False
    assert res["is_valid_option"] is False


def test_reject_insufficient_stock_and_unapproved_supplier(test_db_session):
    db, _, _ = test_db_session
    # RO-1051 requires quantity=2 of PART-SUS-402; South branch has only 1
    order_1051 = db.query(ServiceOrder).filter(ServiceOrder.repair_order_id == "RO-1051").first()
    part_402 = db.query(Part).filter(Part.part_id == "PART-SUS-402").first()
    low_stock_cand = {
        "option_id": "BRANCH-BR-SOUTH-PART-SUS-402",
        "source_type": "Branch Transfer",
        "source_name": "South branch",
        "candidate_part_id": "PART-SUS-402",
        "quantity_available": 1,
        "approved_supplier": True,
    }
    res_low = validate_candidate_fitment(db, order_1051, part_402, low_stock_cand)
    assert res_low["is_valid_option"] is False
    assert "Insufficient stock" in res_low["rejection_reason"]

    # Unapproved supplier rejection on RO-1055
    order_1055 = db.query(ServiceOrder).filter(ServiceOrder.repair_order_id == "RO-1055").first()
    part_203 = db.query(Part).filter(Part.part_id == "PART-ENG-203").first()
    unapproved_cand = {
        "option_id": "SUP-SUP-UNV-PART-ENG-203-UNV",
        "source_type": "Supplier Order",
        "source_name": "GreyMarket Imports",
        "candidate_part_id": "PART-ENG-203-UNV",
        "quantity_available": 3,
        "approved_supplier": False,
    }
    res_unv = validate_candidate_fitment(db, order_1055, part_203, unapproved_cand)
    assert res_unv["is_valid_option"] is False
    assert res_unv["compatibility_status"] == "Unapproved supplier"
