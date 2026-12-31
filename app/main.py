import time
import uuid
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, Request, Response, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import select, text, delete
from sqlalchemy.exc import IntegrityError, DBAPIError
from sqlalchemy.orm.exc import StaleDataError
from starlette.middleware.trustedhost import TrustedHostMiddleware
from swagger_ui_bundle import swagger_ui_path
from app import config, services
if config.LAB_MODE:
    from app import lab_checkout
from app.db import SessionLocal
from app.models import User, Product, Category, Cart, Wallet, Order, Payment, AuthSession
from app.schemas import Register, Login, CartChange, Checkout
from app.security import current_user, new_session, hash_password, verify_password, DUMMY_HASH, session_digest
from app.observability import request_id, emit, audit

ROOT=Path(__file__).resolve().parent
app=FastAPI(title='NOVA TECH — copie locale de démonstration' if config.LAB_MODE else 'NOVA TECH',version='1.0.0',docs_url=None,redoc_url=None)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=['localhost','127.0.0.1','testserver'])
app.mount('/static',StaticFiles(directory=ROOT/'static'),name='static')
app.mount('/swagger-assets',StaticFiles(directory=swagger_ui_path),name='swagger-assets')
templates=Jinja2Templates(directory=ROOT/'templates')
templates.env.globals['lab_mode']=config.LAB_MODE

@app.middleware('http')
async def context(request,call_next):
    rid=str(uuid.uuid4()); token=request_id.set(rid); start=time.monotonic()
    try:
        if request.method not in ('GET','HEAD','OPTIONS'):
            origin=request.headers.get('origin')
            if (origin and origin not in config.ALLOWED_ORIGINS) or request.headers.get('sec-fetch-site')=='cross-site':
                response=JSONResponse({'detail':'Origine de requête refusée.','request_id':rid},status_code=403)
            else:
                response=await call_next(request)
        else:
            response=await call_next(request)
        response.headers.update({'X-Request-ID':rid,'X-Content-Type-Options':'nosniff','Referrer-Policy':'same-origin','X-Frame-Options':'DENY',
          'Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'self'"})
        if request.url.path.startswith('/api'): response.headers['Cache-Control']='no-store'
        emit('http.completed',method=request.method,path=request.url.path,status=response.status_code,duration_ms=round((time.monotonic()-start)*1000,2))
        return response
    finally: request_id.reset(token)

def rejected(request,status,detail):
    emit('request.rejected',path=request.url.path,status=status)
    if request.url.path=='/api/checkout':
        try:
            with SessionLocal.begin() as db:
                started=getattr(request.state,'checkout_started',False)
                audit(db,None,'checkout.rolled_back' if started else 'checkout.rejected',status=status,
                      transaction='rolled_back' if started else 'not_started',reason=detail,
                      user_id_context=getattr(request.state,'checkout_user_id',None),conflict=status==409)
        except DBAPIError: emit('audit.unavailable')
    return JSONResponse({'detail':detail,'request_id':request_id.get()},status_code=status)

@app.exception_handler(HTTPException)
def http_error(request,exc): return rejected(request,exc.status_code,exc.detail)
@app.exception_handler(RequestValidationError)
def validation_error(request,exc): return rejected(request,422,'Vérifiez les champs saisis (format ou valeur incorrecte).')
@app.exception_handler(StaleDataError)
def stale_error(request,exc): return rejected(request,409,'Une ressource a changé. Actualisez et réessayez.')
@app.exception_handler(DBAPIError)
def database_error(request,exc):
    sqlstate=getattr(exc.orig,'sqlstate',None)
    emit('database.error',sqlstate=sqlstate)
    if sqlstate in {'23505','23514','40001','40P01','55P03','57014'}:
        return rejected(request,409,'Opération annulée : conflit ou contrainte de cohérence. Réessayez.')
    return rejected(request,503,'Base de données temporairement indisponible. Veuillez réessayer.')

@app.get('/health',tags=['Infrastructure'])
def health():
    with SessionLocal() as db: db.execute(text('SELECT 1'))
    return {'status':'ok','database':'postgresql'}

@app.post('/api/auth/register',status_code=201,tags=['Compte'])
def register(data:Register,response:Response):
    try:
        with SessionLocal.begin() as db:
            user=User(email=data.email,name=data.name,password_hash=hash_password(data.password));db.add(user);db.flush()
            db.add_all([Cart(user_id=user.id),Wallet(user_id=user.id,balance_cents=2500000)])
            token=new_session(db,user.id); result={'id':user.id,'name':user.name,'email':user.email,'is_admin':False}
    except IntegrityError: raise HTTPException(409,'Cette adresse e-mail est déjà utilisée.')
    response.set_cookie(config.SESSION_COOKIE,token,httponly=True,samesite='strict',secure=config.COOKIE_SECURE,max_age=28800)
    return result

@app.post('/api/auth/login',tags=['Compte'])
def login(data:Login,response:Response):
    with SessionLocal.begin() as db:
        user=db.scalar(select(User).where(User.email==data.email.strip().lower()))
        valid=verify_password(data.password,user.password_hash if user else DUMMY_HASH)
        if not user or not valid: raise HTTPException(401,'Adresse e-mail ou mot de passe incorrect.')
        token=new_session(db,user.id)
        result={'id':user.id,'name':user.name,'email':user.email,'is_admin':user.is_admin}
    response.set_cookie(config.SESSION_COOKIE,token,httponly=True,samesite='strict',secure=config.COOKIE_SECURE,max_age=28800)
    return result

@app.post('/api/auth/logout',tags=['Compte'])
def logout(request:Request,response:Response):
    with SessionLocal.begin() as db: db.execute(delete(AuthSession).where(AuthSession.token_hash==session_digest(request.cookies.get(config.SESSION_COOKIE,''))))
    response.delete_cookie(config.SESSION_COOKIE);return {'message':'Déconnexion effectuée.'}
@app.get('/api/me',tags=['Compte'])
def me(user=Depends(current_user)): return user

def product_data(p,category):
    return {'id':p.id,'sku':p.sku,'name':p.name,'description':p.description,'specs':p.specs,'price_cents':p.price_cents,'stock':p.stock,'image':p.image,'badge':p.badge,'category':category.name,'category_slug':category.slug,'version':p.version}
@app.get('/api/categories',tags=['Catalogue'])
def categories():
    with SessionLocal() as db: return [{'id':c.id,'name':c.name,'slug':c.slug} for c in db.scalars(select(Category).order_by(Category.id))]
@app.get('/api/products',tags=['Catalogue'])
def products(q:str=Query('',max_length=120),category:str='',sort:str='featured'):
    with SessionLocal() as db:
        stmt=select(Product,Category).join(Category)
        if q: stmt=stmt.where(Product.name.ilike('%'+q.replace('%','\\%').replace('_','\\_')+'%'))
        if category: stmt=stmt.where(Category.slug==category)
        stmt=stmt.order_by(Product.price_cents.asc() if sort=='price_asc' else Product.price_cents.desc() if sort=='price_desc' else Product.id)
        return [product_data(p,c) for p,c in db.execute(stmt.limit(100))]
@app.get('/api/products/{product_id}',tags=['Catalogue'])
def product(product_id:int):
    with SessionLocal() as db:
        row=db.execute(select(Product,Category).join(Category).where(Product.id==product_id)).first()
        if not row: raise HTTPException(404,'Produit introuvable.')
        return product_data(*row)
@app.get('/api/cart',tags=['Panier'])
def cart(user=Depends(current_user)): return services.get_cart(user['id'])
@app.put('/api/cart/items',tags=['Panier'])
def change(data:CartChange,user=Depends(current_user)): return services.change_cart(user['id'],data)
@app.get('/api/wallet',tags=['Portefeuille'])
def wallet(user=Depends(current_user)):
    with SessionLocal() as db:
        w=db.scalar(select(Wallet).where(Wallet.user_id==user['id']))
        return {'balance_cents':w.balance_cents,'version':w.version,'currency':'MAD','virtual':True}
@app.post('/api/checkout',tags=['Commandes'])
def checkout(data:Checkout,request:Request,user=Depends(current_user)):
    request.state.checkout_started=True
    request.state.checkout_user_id=user['id']
    return (lab_checkout if config.LAB_MODE else services).checkout(user['id'],data)
@app.get('/api/payments/{idempotency_key}',tags=['Commandes'])
def payment_result(idempotency_key:str,user=Depends(current_user)):
    """Read-only recovery after a lost response; never creates a payment."""
    with SessionLocal() as db:
        payment=db.scalar(select(Payment).where(Payment.user_id==user['id'],Payment.idempotency_key==idempotency_key))
        if not payment: raise HTTPException(404,'Aucun paiement confirmé pour cette référence.')
        return {'order':services.order_data(db,db.get(Order,payment.order_id)), 'replayed':True}
@app.get('/api/orders',tags=['Commandes'])
def orders(user=Depends(current_user)):
    with SessionLocal() as db: return [services.order_data(db,o) for o in db.scalars(select(Order).where(Order.user_id==user['id']).order_by(Order.id.desc()))]
@app.get('/api/orders/{order_id}',tags=['Commandes'])
def order(order_id:int,user=Depends(current_user)):
    with SessionLocal() as db:
        o=db.scalar(select(Order).where(Order.id==order_id,Order.user_id==user['id']))
        if not o: raise HTTPException(404,'Commande introuvable.')
        return services.order_data(db,o)
@app.get('/docs',response_class=HTMLResponse,include_in_schema=False)
def docs(request:Request): return templates.TemplateResponse(request=request,name='docs.html',context={})
@app.get('/products/{product_id}',response_class=HTMLResponse,include_in_schema=False)
def detail_page(request:Request,product_id:int):
    return templates.TemplateResponse(request=request,name='store.html',context={'page':'product','product_id':product_id})
@app.get('/',response_class=HTMLResponse,include_in_schema=False)
@app.get('/{page}',response_class=HTMLResponse,include_in_schema=False)
def page(request:Request,page:str='home'):
    if page not in ['home','catalog','login','register','profile','cart','checkout','confirmation','orders','wallet']: raise HTTPException(404,'Page introuvable.')
    return templates.TemplateResponse(request=request,name='store.html',context={'page':page,'product_id':''})
