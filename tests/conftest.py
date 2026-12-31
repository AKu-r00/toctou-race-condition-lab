"""Real PostgreSQL only. Every test run uses its own random schema."""
import os
import uuid
import pytest

os.environ['DB_SCHEMA']='test_'+uuid.uuid4().hex
os.environ['DATABASE_URL']=os.environ.get('TEST_DATABASE_URL',os.environ.get('DATABASE_URL','postgresql+psycopg://racelab:local_demo_change_me@localhost:5432/racelab'))
from sqlalchemy import create_engine, text
from alembic.config import Config
from alembic import command
from fastapi.testclient import TestClient
from app.config import DB_SCHEMA, DATABASE_URL
from app.db import engine, SessionLocal
from app.main import app
from app.seed import seed
from app.models import Product, Category

@pytest.fixture(scope='session',autouse=True)
def database():
    admin=create_engine(DATABASE_URL)
    try:
        with admin.begin() as db: db.execute(text(f'CREATE SCHEMA "{DB_SCHEMA}"'))
    except Exception as exc:
        pytest.fail(f'PostgreSQL requis et indisponible : {type(exc).__name__}. Ne pas remplacer par SQLite.')
    try:
        command.upgrade(Config('alembic.ini'),'head');seed()
        yield
    finally:
        engine.dispose()
        assert DB_SCHEMA.startswith('test_') and len(DB_SCHEMA)==37
        with admin.begin() as db: db.execute(text(f'DROP SCHEMA "{DB_SCHEMA}" CASCADE'))
        admin.dispose()

@pytest.fixture
def client():
    with TestClient(app) as c: yield c

@pytest.fixture
def buyer(client):
    r=client.post('/api/auth/register',json={'name':'Test Buyer','email':uuid.uuid4().hex+'@test.local','password':'TestPassword123!'})
    assert r.status_code==201
    return client,r.json()

@pytest.fixture
def item():
    with SessionLocal.begin() as db:
        cat=db.query(Category).first()
        p=Product(sku=uuid.uuid4().hex,name='Fixture product',description='Isolated test fixture',specs={},price_cents=12345,stock=5,category_id=cat.id,image='/static/images/mouse.png',badge='')
        db.add(p);db.flush();return p.id
