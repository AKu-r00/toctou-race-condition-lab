import re
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.config import DATABASE_URL, DB_SCHEMA

if not re.fullmatch(r'[a-zA-Z_][a-zA-Z_0-9]*', DB_SCHEMA):
    raise ValueError('Invalid database schema')
engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_size=10, max_overflow=10,
                       connect_args={'options': f'-csearch_path={DB_SCHEMA} -clock_timeout=8000 -cstatement_timeout=20000'})
SessionLocal = sessionmaker(engine, expire_on_commit=False)

