"""Initial versioned schema; the frozen metadata below is independent of application models."""
from alembic import op
import sqlalchemy as s
revision = '0001'
down_revision = None
branch_labels = depends_on = None

def upgrade():
    op.create_table('users', s.Column('id',s.Integer,primary_key=True),s.Column('email',s.String(254),nullable=False,unique=True),s.Column('name',s.String(80),nullable=False),s.Column('password_hash',s.Text,nullable=False),s.Column('is_admin',s.Boolean,nullable=False),s.Column('created_at',s.DateTime(timezone=True),server_default=s.func.now(),nullable=False))
    op.create_table('auth_sessions',s.Column('token_hash',s.String(64),primary_key=True),s.Column('user_id',s.Integer,s.ForeignKey('users.id',ondelete='CASCADE'),nullable=False),s.Column('expires_at',s.DateTime(timezone=True),nullable=False))
    op.create_table('categories',s.Column('id',s.Integer,primary_key=True),s.Column('name',s.String(80),nullable=False,unique=True),s.Column('slug',s.String(80),nullable=False,unique=True))
    op.create_table('products',s.Column('id',s.Integer,primary_key=True),s.Column('sku',s.String(40),unique=True,nullable=False),s.Column('name',s.String(120),nullable=False),s.Column('description',s.Text,nullable=False),s.Column('specs',s.JSON,nullable=False),s.Column('price_cents',s.BigInteger,nullable=False),s.Column('stock',s.Integer,nullable=False),s.Column('category_id',s.Integer,s.ForeignKey('categories.id'),nullable=False),s.Column('image',s.String(200),nullable=False),s.Column('badge',s.String(40),nullable=False),s.Column('version',s.Integer,nullable=False),s.CheckConstraint('price_cents>0'),s.CheckConstraint('stock>=0'),s.CheckConstraint('version>0'))
    for name in ['carts','wallets']:
        cols=[s.Column('id',s.Integer,primary_key=True),s.Column('user_id',s.Integer,s.ForeignKey('users.id'),unique=True,nullable=False),s.Column('version',s.Integer,nullable=False),s.CheckConstraint('version>0')]
        if name=='wallets': cols.extend([s.Column('balance_cents',s.BigInteger,nullable=False),s.CheckConstraint('balance_cents>=0')])
        op.create_table(name,*cols)
    op.create_table('cart_items',s.Column('id',s.Integer,primary_key=True),s.Column('cart_id',s.Integer,s.ForeignKey('carts.id',ondelete='CASCADE'),nullable=False),s.Column('product_id',s.Integer,s.ForeignKey('products.id'),nullable=False),s.Column('quantity',s.Integer,nullable=False),s.UniqueConstraint('cart_id','product_id'),s.CheckConstraint('quantity BETWEEN 1 AND 99'))
    op.create_table('orders',s.Column('id',s.Integer,primary_key=True),s.Column('user_id',s.Integer,s.ForeignKey('users.id'),nullable=False),s.Column('total_cents',s.BigInteger,nullable=False),s.Column('status',s.String(20),nullable=False),s.Column('cart_version',s.Integer,nullable=False),s.Column('created_at',s.DateTime(timezone=True),server_default=s.func.now(),nullable=False),s.CheckConstraint('total_cents>0'),s.CheckConstraint("status='paid'"))
    op.create_table('order_items',s.Column('id',s.Integer,primary_key=True),s.Column('order_id',s.Integer,s.ForeignKey('orders.id'),nullable=False),s.Column('product_id',s.Integer,s.ForeignKey('products.id'),nullable=False),s.Column('product_name',s.String(120),nullable=False),s.Column('quantity',s.Integer,nullable=False),s.Column('unit_price_cents',s.BigInteger,nullable=False),s.UniqueConstraint('order_id','product_id'),s.CheckConstraint('quantity BETWEEN 1 AND 99'),s.CheckConstraint('unit_price_cents>0'))
    op.create_table('payments',s.Column('id',s.Integer,primary_key=True),s.Column('order_id',s.Integer,s.ForeignKey('orders.id'),unique=True,nullable=False),s.Column('user_id',s.Integer,s.ForeignKey('users.id'),nullable=False),s.Column('idempotency_key',s.String(80),nullable=False),s.Column('cart_version',s.Integer,nullable=False),s.Column('amount_cents',s.BigInteger,nullable=False),s.Column('status',s.String(20),nullable=False),s.Column('created_at',s.DateTime(timezone=True),server_default=s.func.now(),nullable=False),s.UniqueConstraint('user_id','idempotency_key'),s.CheckConstraint('amount_cents>0'),s.CheckConstraint("status='succeeded'"))
    op.create_table('audit_logs',s.Column('id',s.Integer,primary_key=True),s.Column('request_id',s.String(36),nullable=False),s.Column('user_id',s.Integer,s.ForeignKey('users.id')),s.Column('event',s.String(80),nullable=False),s.Column('source',s.String(20),nullable=False),s.Column('details',s.JSON,nullable=False),s.Column('created_at',s.DateTime(timezone=True),server_default=s.func.now(),nullable=False))
    for table,col in [('auth_sessions','user_id'),('cart_items','cart_id'),('orders','user_id'),('order_items','order_id'),('audit_logs','request_id'),('audit_logs','event')]:
        op.create_index(f'ix_{table}_{col}',table,[col])

def downgrade():
    for table in ['audit_logs','payments','order_items','orders','cart_items','wallets','carts','products','categories','auth_sessions','users']: op.drop_table(table)
