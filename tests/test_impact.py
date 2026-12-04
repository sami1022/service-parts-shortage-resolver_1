def test_impact_empty_and_approval(api_client):
    client,_ = api_client
    url='/api/analytics/impact?baseline_cost=100&baseline_eta=48'
    empty=client.get(url).json()
    assert empty['rows']==[] and empty['approval_rate'] == 100
    ex=client.post('/api/agent/resolve/RO-1042',json={}).json()
    assert client.get(url).json()['rows']==[]
    r=client.post('/api/approvals/RO-1042',json={'action':'Approve','selected_option_id':ex['recommended_option_id'],'reason':'test'})
    assert r.status_code==200, r.text
    d=client.get(url).json()
    assert d['approved_orders']==1 and d['approval_rate']==100
    assert d['cost_delta']==10 and d['eta_delta']==44
    assert client.get('/api/analytics/impact?baseline_cost=-1').status_code==422
