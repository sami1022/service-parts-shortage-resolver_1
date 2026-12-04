from backend.agents.orchestrator import run_resolution_cycle, re_evaluate_order
from backend.models import BranchInventory, ServiceOrder
import pytest

def test_stock_disruption(test_db_session):
    db, _, _ = test_db_session
    run_resolution_cycle(db, 'RO-1042')
    north=db.query(BranchInventory).filter_by(inventory_id='BI-NORTH-01').one()
    north.quantity_available=0; db.commit()
    result=re_evaluate_order(db,'RO-1042')
    assert result['status']=='Pending Approval'
    assert result['ranked_options'][0]['source_name']=='Supplier X'

def test_approved_guard(test_db_session):
    db, _, _ = test_db_session
    run_resolution_cycle(db,'RO-1042')
    order=db.query(ServiceOrder).filter_by(repair_order_id='RO-1042').one()
    order.order_status='Approved - In Transit'; db.commit()
    with pytest.raises(ValueError): re_evaluate_order(db,'RO-1042')

def test_retry_clears_recommendation(test_db_session):
    db, _, _ = test_db_session
    run_resolution_cycle(db,'RO-1042',max_retries=1)
    re_evaluate_order(db,'RO-1042')
    result=re_evaluate_order(db,'RO-1042')
    assert result['status']=='Escalated' and result['recommended_option_id'] is None and not result['ranked_options']
