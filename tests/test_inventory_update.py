from backend.models import InventoryMovement, BranchInventory
from backend.routes.inventory import update_branch_inventory, list_movements
from backend.schemas import BranchInventoryUpdateRequest

def test_stock_history(test_db_session):
    db, _, _ = test_db_session
    rec = db.query(BranchInventory).first()
    before = rec.quantity_available
    update_branch_inventory(rec.inventory_id, BranchInventoryUpdateRequest(quantity_available=before+1), db)
    row = list_movements(db)['movements'][0]
    assert row['before'] == before and row['change'] == 1
    update_branch_inventory(rec.inventory_id, BranchInventoryUpdateRequest(quantity_available=before+1), db)
    assert db.query(InventoryMovement).count() == 1
