import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import pytest
from fastapi import HTTPException
from sqlalchemy import select, func, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError
from app.db import SessionLocal
from app.models import Cart, Wallet, Product, Order, OrderItem, Payment
from app.schemas import Checkout, CartChange
from app.services import checkout, change_cart, get_cart

pytestmark=pytest.mark.postgres

def prepare(buyer,item,quantity=1):
    client,user=buyer
    c=client.get('/api/cart').json()
    r=client.put('/api/cart/items',json={'product_id':item,'quantity':quantity,'expected_version':c['version']})
    assert r.status_code==200
    return client,user,r.json()

def payload(c,key=None): return {'cart_version':c['version'],'idempotency_key':key or uuid.uuid4().hex}

def test_authentication(client):
    assert client.get('/api/me').status_code==401
    assert client.post('/api/auth/login',json={'email':'absent@local.test','password':'bad'}).status_code==401

def test_registration_session_logout(buyer):
    client,user=buyer
    assert client.get('/api/me').json()['id']==user['id']
    assert 'HttpOnly' in client.post('/api/auth/login',json={'email':user['email'],'password':'TestPassword123!'}).headers['set-cookie']
    assert client.post('/api/auth/logout').status_code==200
    assert client.get('/api/me').status_code==401

def test_duplicate_registration(buyer):
    c,u=buyer
    assert c.post('/api/auth/register',json={'name':'Duplicate','email':u['email'],'password':'TestPassword123!'}).status_code==409

def test_catalog(client):
    products=client.get('/api/products').json()
    assert len(products)>=12 and len(client.get('/api/categories').json())==7
    assert client.get('/api/products?q=NovaBook').json()
    assert all(p['category_slug']=='audio' for p in client.get('/api/products?category=audio').json())
    assert client.get('/api/products/9999999').status_code==404

def test_cart_quantities_and_prices(buyer,item):
    c,u,cart=prepare(buyer,item,2)
    assert cart['total_cents']==24690
    assert c.put('/api/cart/items',json={'product_id':item,'quantity':0,'expected_version':cart['version']}).json()['total_cents']==0

def test_cart_optimistic_version(buyer,item):
    c,u,cart=prepare(buyer,item)
    assert c.put('/api/cart/items',json={'product_id':item,'quantity':2,'expected_version':cart['version']-1}).status_code==409

def test_price_injection_rejected(buyer,item):
    c,u,cart=prepare(buyer,item)
    assert c.post('/api/checkout',json={**payload(cart),'total_cents':1}).status_code==422

def test_checkout_integrity(buyer,item):
    c,u,cart=prepare(buyer,item,2);before=c.get('/api/wallet').json()['balance_cents']
    r=c.post('/api/checkout',json=payload(cart));assert r.status_code==200
    order=r.json()['order'];assert order['total_cents']==sum(x['line_total_cents'] for x in order['items'])==24690
    assert c.get('/api/wallet').json()['balance_cents']==before-24690
    assert c.get('/api/products/'+str(item)).json()['stock']==3
    assert c.get('/api/cart').json()['items']==[]
    assert c.get('/api/orders/'+str(order['id'])).json()['payment_status']=='succeeded'

def test_insufficient_balance_rolls_back(buyer,item):
    c,u,cart=prepare(buyer,item)
    with SessionLocal.begin() as db: db.scalar(select(Wallet).where(Wallet.user_id==u['id'])).balance_cents=0
    assert c.post('/api/checkout',json=payload(cart)).status_code==409
    assert c.get('/api/products/'+str(item)).json()['stock']==5
    assert c.get('/api/cart').json()['items']
    assert c.get('/api/orders').json()==[]

def test_stock_revalidated(buyer,item):
    c,u,cart=prepare(buyer,item)
    with SessionLocal.begin() as db: db.get(Product,item).stock=0
    assert c.post('/api/checkout',json=payload(cart)).status_code==409
    assert c.get('/api/orders').json()==[]

def test_empty_checkout(buyer):
    c,u=buyer;cart=c.get('/api/cart').json()
    assert c.post('/api/checkout',json=payload(cart)).status_code==422

def test_idempotency_and_key_binding(buyer,item):
    c,u,cart=prepare(buyer,item);p=payload(cart)
    first=c.post('/api/checkout',json=p).json();again=c.post('/api/checkout',json=p).json()
    assert again['replayed'] and first['order']['id']==again['order']['id']
    assert c.post('/api/checkout',json={**p,'cart_version':p['cart_version']+1}).status_code==409
    assert len(c.get('/api/orders').json())==1

def test_concurrent_duplicate_payment(buyer,item):
    c,u,cart=prepare(buyer,item);p=Checkout(**payload(cart));barrier=Barrier(2)
    def work(): barrier.wait();return checkout(u['id'],p)
    with ThreadPoolExecutor(2) as pool: results=list(pool.map(lambda _:work(),range(2)))
    assert len({r['order']['id'] for r in results})==1
    assert sorted(r['replayed'] for r in results)==[False,True]
    assert c.get('/api/products/'+str(item)).json()['stock']==4

def test_concurrent_checkout_and_cart_preserve_snapshot(buyer,item):
    c,u,cart=prepare(buyer,item);barrier=Barrier(2)
    def pay():
        barrier.wait()
        try:return checkout(u['id'],Checkout(**payload(cart)))
        except HTTPException as e:return e.status_code
    def mutate():
        barrier.wait()
        try:return change_cart(u['id'],CartChange(product_id=item,quantity=2,expected_version=cart['version']))
        except HTTPException as e:return e.status_code
    with ThreadPoolExecutor(2) as pool:
        a=pool.submit(pay);b=pool.submit(mutate);result=a.result();changed=b.result()
    assert result==409 or changed==409
    for o in c.get('/api/orders').json(): assert o['total_cents']==sum(i['line_total_cents'] for i in o['items'])

def test_concurrent_last_unit_two_users(buyer,item,client):
    c,u,cart=prepare(buyer,item)
    other=client.post('/api/auth/register',json={'name':'Other','email':uuid.uuid4().hex+'@test.local','password':'TestPassword123!'}).json()
    cart2=change_cart(other['id'],CartChange(product_id=item,quantity=1,expected_version=1))
    with SessionLocal.begin() as db: db.get(Product,item).stock=1
    barrier=Barrier(2)
    def pay(args):
        uid,ct=args;barrier.wait()
        try:return checkout(uid,Checkout(**payload(ct)))
        except HTTPException as e:return e.status_code
    with ThreadPoolExecutor(2) as pool: results=list(pool.map(pay,[(u['id'],cart),(other['id'],cart2)]))
    assert sum(isinstance(r,dict) for r in results)==1 and 409 in results
    with SessionLocal() as db: assert db.get(Product,item).stock==0

def test_optimistic_orm_conflict(item):
    with SessionLocal() as a,SessionLocal() as b:
        pa=a.get(Product,item);pb=b.get(Product,item)
        pa.stock=4;a.commit();pb.stock=3
        with pytest.raises(StaleDataError): b.commit()

def test_snapshot_immutable_and_rollback(buyer,item):
    c,u,cart=prepare(buyer,item);order=c.post('/api/checkout',json=payload(cart)).json()['order']
    with pytest.raises(IntegrityError):
        with SessionLocal.begin() as db:
            db.get(Product,item).stock=0;db.flush()
            db.execute(text('UPDATE order_items SET unit_price_cents=1 WHERE order_id=:id'),{'id':order['id']})
    with SessionLocal() as db: assert db.get(Product,item).stock==4

def test_deferred_invariant_rejects_incomplete_order(buyer):
    c,u=buyer
    with pytest.raises(IntegrityError):
        with SessionLocal.begin() as db: db.add(Order(user_id=u['id'],total_cents=1,cart_version=1))
    assert c.get('/api/orders').json()==[]

def test_order_ownership(buyer,item,client):
    c,u,cart=prepare(buyer,item);oid=c.post('/api/checkout',json=payload(cart)).json()['order']['id']
    client.post('/api/auth/register',json={'name':'Other','email':uuid.uuid4().hex+'@test.local','password':'TestPassword123!'})
    assert client.get('/api/orders/'+str(oid)).status_code==404

def test_origin(buyer):
    c,u=buyer
    assert c.post('/api/auth/logout',headers={'Origin':'https://outside.example'}).status_code==403

def test_payment_recovery_is_read_only_and_owner_scoped(buyer,item,client):
    c,u,cart=prepare(buyer,item);p=payload(cart)
    assert c.get('/api/payments/'+p['idempotency_key']).status_code==404
    first=c.post('/api/checkout',json=p).json()
    recovered=c.get('/api/payments/'+p['idempotency_key']).json()
    assert recovered['order']['id']==first['order']['id'] and recovered['replayed']
    assert len(c.get('/api/orders').json())==1
    client.post('/api/auth/register',json={'name':'Other','email':uuid.uuid4().hex+'@test.local','password':'TestPassword123!'})
    assert client.get('/api/payments/'+p['idempotency_key']).status_code==404

def test_rejected_origin_keeps_request_id_and_headers(client):
    r=client.post('/api/auth/logout',headers={'Origin':'https://outside.example'})
    assert r.status_code==403
    assert r.json()['request_id']==r.headers['x-request-id']
    assert r.headers['x-content-type-options']=='nosniff'

def test_pre_transaction_rejection_is_not_a_rollback(buyer):
    from app.models import AuditLog
    c,u=buyer
    r=c.post('/api/checkout',json={'cart_version':0})
    assert r.status_code==422
    with SessionLocal() as db:
        log=db.scalar(select(AuditLog).where(AuditLog.request_id==r.headers['x-request-id']))
        assert log.event=='checkout.rejected' and log.details['transaction']=='not_started'

@pytest.mark.parametrize('url',['/','/catalog','/login','/register','/profile','/cart','/checkout','/orders','/wallet','/docs','/openapi.json'])
def test_pages_and_offline_assets(client,url):
    r=client.get(url);assert r.status_code==200
    if url!='/openapi.json': assert 'https://cdn' not in r.text

@pytest.mark.parametrize('url',['/racelab','/racelab/monitor','/api/monitor','/static/simulator.js','/static/lab.js','/static/lab.css','/static/monitor.js'])
def test_removed_educational_routes(client,url):
    assert client.get(url).status_code==404
