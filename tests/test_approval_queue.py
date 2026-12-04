def test_only_latest_execution_is_actionable(api_client):
    client, _ = api_client
    url = '/api/agent/resolve/RO-1042'
    first = client.post(url, json={}).json()
    second = client.post(url, json={}).json()
    assert first['agent_execution_id'] != second['agent_execution_id']
    pending = client.get('/api/approvals/pending').json()['pending_approvals']
    rows = [x for x in pending if x['repair_order_id'] == 'RO-1042']
    assert len(rows) == 1
    assert rows[0]['agent_execution_id'] == second['agent_execution_id']
    stale = client.post('/api/approvals/RO-1042', json={'action':'Approve','selected_option_id':first['recommended_option_id'],'expected_updated_at':first['updated_at']})
    assert stale.status_code == 400
    approved = client.post('/api/approvals/RO-1042', json={'action':'Approve','selected_option_id':second['recommended_option_id'],'expected_updated_at':second['updated_at']})
    assert approved.status_code == 200
    assert not any(x['repair_order_id']=='RO-1042' for x in client.get('/api/approvals/pending').json()['pending_approvals'])
