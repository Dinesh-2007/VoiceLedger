import os
import tempfile
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///" + tempfile.mktemp(prefix="voiceledger-test-", suffix=".db")
from app.main import app

client = TestClient(app)

def test_health_and_seeded_products_without_ai_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert client.get('/api/health').json()['status'] == 'ok'
    assert len(client.get('/api/products').json()) >= 4
    result = client.post('/api/voice/intent', json={'text':'Sell 2 kg sugar to Ramesh on credit'}).json()
    assert result['status'] == 'draft'
    assert result['intent']['payment'] == 'credit'

def test_sale_requires_preview_confirmation_and_updates_stock():
    sugar = next(p for p in client.get('/api/products').json() if p['name']=='Sugar')
    before = sugar['stock']
    body = {'kind':'sale','items':[{'product_id':sugar['id'],'quantity':2}], 'person_name':'Ramesh','payment':'credit'}
    preview = client.post('/api/transactions/preview',json=body)
    assert preview.status_code == 200 and preview.json()['total'] == 88
    saved = client.post(f"/api/transactions/{preview.json()['draft_id']}/confirm?idempotency_key=test-{preview.json()['draft_id']}",json=body)
    assert saved.status_code == 200 and saved.json()['stock_updated'] is True
    updated = next(p for p in client.get('/api/products').json() if p['id']==sugar['id'])
    assert updated['stock'] == before-2

def test_insufficient_stock_is_rejected():
    sugar = next(p for p in client.get('/api/products').json() if p['name']=='Sugar')
    response=client.post('/api/transactions/preview',json={'kind':'sale','items':[{'product_id':sugar['id'],'quantity':1000}], 'payment':'cash'})
    assert response.status_code == 409

def test_reproducible_multiline_credit_sale_is_98_rupees():
    draft=client.post('/api/voice/intent',json={'text':'Sold 2 kg sugar and 1 tea to Ramesh on credit'}).json()
    assert draft['status']=='draft'
    assert len(draft['intent']['items'])==2
    body={'kind':'sale','items':[{'product_id':i['product_id'],'quantity':i['quantity']} for i in draft['intent']['items']],'person_name':draft['intent']['person_name'],'payment':'credit'}
    result=client.post('/api/transactions/preview',json=body)
    assert result.status_code==200 and result.json()['total']==98
    transaction=client.post(f"/api/transactions/{result.json()['draft_id']}/confirm?idempotency_key=demo-98-{result.json()['draft_id']}",json=body)
    assert transaction.status_code==200
    assert transaction.json()['transaction']['total']==98
    assert transaction.json()['account_balance']==5616

def test_duplicate_confirmation_is_rejected():
    tea=next(p for p in client.get('/api/products').json() if p['name']=='Tea')
    body={'kind':'sale','items':[{'product_id':tea['id'],'quantity':1}],'payment':'cash'}
    draft=client.post('/api/transactions/preview',json=body).json()
    url=f"/api/transactions/{draft['draft_id']}/confirm?idempotency_key=repeat-key"
    assert client.post(url,json=body).status_code==200
    assert client.post(url,json=body).status_code==409

def test_customer_collection_requires_confirmation_and_updates_khata():
    before=next(p for p in client.get('/api/people?kind=customer').json() if p['name']=='Ramesh')['balance']
    body={'kind':'customer_collection','person_name':'Ramesh','amount':500,'payment':'upi'}
    preview=client.post('/api/accounts/payment/preview',json=body)
    assert preview.status_code==200 and preview.json()['balance_after']==before-500
    draft=preview.json()['draft_id']
    result=client.post(f"/api/accounts/payment/{draft}/confirm?idempotency_key=collection-{draft}",json=body)
    assert result.status_code==200 and result.json()['account_balance']==before-500
    assert client.post(f"/api/accounts/payment/{draft}/confirm?idempotency_key=collection-{draft}",json=body).status_code==409

def test_purchase_updates_stock_and_supplier_balance():
    rice=next(p for p in client.get('/api/products').json() if p['name']=='Rice')
    before_stock=rice['stock']
    before_due=next(p for p in client.get('/api/people?kind=supplier').json() if p['name']=='Kumar Traders')['balance']
    body={'kind':'purchase','items':[{'product_id':rice['id'],'quantity':2}],'person_name':'Kumar Traders','payment':'unpaid'}
    draft=client.post('/api/transactions/preview',json=body).json()
    assert draft['total']==86
    result=client.post(f"/api/transactions/{draft['draft_id']}/confirm?idempotency_key=purchase-{draft['draft_id']}",json=body)
    assert result.status_code==200
    rice_after=next(p for p in client.get('/api/products').json() if p['id']==rice['id'])
    supplier_after=next(p for p in client.get('/api/people?kind=supplier').json() if p['name']=='Kumar Traders')
    assert rice_after['stock']==before_stock+2 and supplier_after['balance']==before_due+86

def test_transcription_without_key_has_actionable_message(monkeypatch):
    monkeypatch.delenv('GROQ_API_KEY',raising=False)
    result=client.post('/api/voice/transcribe',files={'audio':('sample.webm',b'not-real-audio','audio/webm')})
    assert result.status_code==503
    assert 'GROQ_API_KEY is not configured' in result.json()['detail']

def test_shop_setup_and_product_edit_are_persistent():
    profile={'name':'Selvi Stores','owner_name':'Selvi','shop_type':'Provision Store','language':'Tamil'}
    updated=client.put('/api/shop',json=profile)
    assert updated.status_code==200 and updated.json()['language']=='Tamil'
    assert client.get('/api/dashboard').json()['shop_name']=='Selvi Stores'
    rice=next(p for p in client.get('/api/products').json() if p['name']=='Rice')
    change={**rice,'name':'Premium Rice','price':61}
    edited=client.put(f"/api/products/{rice['id']}",json=change)
    assert edited.status_code==200 and edited.json()['price']==61
