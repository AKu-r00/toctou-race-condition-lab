"""Immutable snapshots and deferred order/payment invariants."""
from alembic import op
revision='0002'
down_revision='0001'
branch_labels=depends_on=None

def upgrade():
    op.execute('''CREATE FUNCTION immutable_snapshot() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN RAISE EXCEPTION 'Paid financial snapshots are immutable' USING ERRCODE='23514'; END $$''')
    for table in ['orders','order_items','payments']:
        op.execute(f'CREATE TRIGGER immutable_{table} BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION immutable_snapshot()')
    op.execute('''CREATE FUNCTION validate_order_totals() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE oid integer; expected bigint; actual numeric; paid bigint; owner integer; payer integer; cv integer; pcv integer;
    BEGIN
      IF TG_TABLE_NAME='orders' THEN oid:=NEW.id; ELSE oid:=NEW.order_id; END IF;
      SELECT total_cents,user_id,cart_version INTO expected,owner,cv FROM orders WHERE id=oid;
      SELECT COALESCE(SUM(quantity::bigint*unit_price_cents),0) INTO actual FROM order_items WHERE order_id=oid;
      SELECT amount_cents,user_id,cart_version INTO paid,payer,pcv FROM payments WHERE order_id=oid;
      IF actual<>expected OR paid IS NULL OR paid<>expected OR payer<>owner OR pcv<>cv THEN
        RAISE EXCEPTION 'Inconsistent order snapshot/payment' USING ERRCODE='23514';
      END IF; RETURN NULL;
    END $$''')
    for table in ['orders','order_items','payments']:
        op.execute(f'CREATE CONSTRAINT TRIGGER totals_{table} AFTER INSERT ON {table} DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION validate_order_totals()')

def downgrade():
    for table in ['orders','order_items','payments']:
        op.execute(f'DROP TRIGGER totals_{table} ON {table}')
        op.execute(f'DROP TRIGGER immutable_{table} ON {table}')
    op.execute('DROP FUNCTION validate_order_totals()')
    op.execute('DROP FUNCTION immutable_snapshot()')
