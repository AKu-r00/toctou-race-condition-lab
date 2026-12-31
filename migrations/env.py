from alembic import context
from app.db import engine
from app.models import Base
from app.config import DB_SCHEMA

if context.is_offline_mode():
    context.configure(url=str(engine.url), target_metadata=Base.metadata, literal_binds=True,
                      version_table_schema=DB_SCHEMA)
    with context.begin_transaction():
        context.run_migrations()
else:
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata, version_table_schema=DB_SCHEMA)
        with context.begin_transaction():
            context.run_migrations()

