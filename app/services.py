from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.exc import DBAPIError
from app.db import SessionLocal
from app.models import Cart, CartItem, Order, OrderItem, Payment, Product, Wallet
from app.observability import audit, emit


def cart_data(db, cart):
    rows = db.execute(select(CartItem, Product).join(Product, Product.id == CartItem.product_id)
                      .where(CartItem.cart_id == cart.id).order_by(Product.id)).all()
    items = [{'product_id': p.id, 'name': p.name, 'image': p.image, 'quantity': ci.quantity,
              'stock': p.stock, 'unit_price_cents': p.price_cents, 'line_total_cents': ci.quantity * p.price_cents}
             for ci, p in rows]
    return {'version': cart.version, 'items': items, 'total_cents': sum(i['line_total_cents'] for i in items),
            'count': sum(i['quantity'] for i in items)}


def get_cart(user_id):
    with SessionLocal.begin() as db:
        cart = db.scalar(select(Cart).where(Cart.user_id == user_id).with_for_update())
        return cart_data(db, cart)


def change_cart(user_id, change):
    with SessionLocal.begin() as db:
        cart = db.scalar(select(Cart).where(Cart.user_id == user_id).with_for_update())
        if cart.version != change.expected_version:
            raise HTTPException(409, 'Le panier a changé. Actualisez-le et réessayez.')
        product = db.get(Product, change.product_id)
        if product is None:
            raise HTTPException(404, 'Produit introuvable.')
        if change.quantity > product.stock:
            raise HTTPException(409, 'Quantité supérieure au stock disponible.')
        item = db.scalar(select(CartItem).where(CartItem.cart_id == cart.id, CartItem.product_id == product.id))
        if change.quantity == 0:
            if item:
                db.delete(item)
        elif item:
            item.quantity = change.quantity
        else:
            db.add(CartItem(cart_id=cart.id, product_id=product.id, quantity=change.quantity))
        cart.version += 1
        db.flush()
        audit(db, user_id, 'cart.updated', cart_id=cart.id, version=cart.version, transaction='pending')
        result = cart_data(db, cart)
    emit('cart.committed', user_id=user_id, version=result['version'])
    return result


def order_data(db, order):
    items = db.scalars(select(OrderItem).where(OrderItem.order_id == order.id).order_by(OrderItem.id)).all()
    payment = db.scalar(select(Payment).where(Payment.order_id == order.id))
    return {'id': order.id, 'status': order.status, 'total_cents': order.total_cents,
            'cart_version': order.cart_version, 'created_at': order.created_at.isoformat(),
            'payment_id': payment.id, 'payment_status': payment.status,
            'items': [{'product_id': i.product_id, 'name': i.product_name, 'quantity': i.quantity,
                       'unit_price_cents': i.unit_price_cents, 'line_total_cents': i.unit_price_cents * i.quantity} for i in items]}


def checkout(user_id, payload):
    # No network calls or process-local mutex inside the critical section.
    with SessionLocal.begin() as db:
        emit('transaction.begin', user_id=user_id)
        wallet = db.scalar(select(Wallet).where(Wallet.user_id == user_id).with_for_update())
        audit(db, user_id, 'lock.acquired', resource='wallet', version=wallet.version, transaction='pending')
        existing = db.scalar(select(Payment).where(Payment.user_id == user_id, Payment.idempotency_key == payload.idempotency_key))
        if existing:
            if existing.cart_version != payload.cart_version:
                raise HTTPException(409, 'Cette clé de paiement est déjà liée à un autre panier.')
            audit(db, user_id, 'payment.replayed', order_id=existing.order_id)
            return {'order': order_data(db, db.get(Order, existing.order_id)), 'replayed': True}
        cart = db.scalar(select(Cart).where(Cart.user_id == user_id).with_for_update())
        audit(db, user_id, 'lock.acquired', resource='cart', version=cart.version, transaction='pending')
        if cart.version != payload.cart_version:
            raise HTTPException(409, 'Le panier a changé. Vérifiez son contenu avant de payer.')
        items = db.scalars(select(CartItem).where(CartItem.cart_id == cart.id).order_by(CartItem.product_id)).all()
        if not items:
            raise HTTPException(422, 'Votre panier est vide.')
        products = {p.id: p for p in db.scalars(select(Product).where(Product.id.in_([i.product_id for i in items]))
                                               .order_by(Product.id).with_for_update()).all()}
        audit(db, user_id, 'lock.acquired', resource='products', versions={str(p.id): p.version for p in products.values()}, transaction='pending')
        total = 0
        for item in items:
            product = products[item.product_id]
            if product.stock < item.quantity:
                raise HTTPException(409, f'Stock insuffisant pour {product.name}.')
            total += product.price_cents * item.quantity
        if wallet.balance_cents < total:
            raise HTTPException(409, 'Solde insuffisant dans votre portefeuille fictif.')
        audit(db, user_id, 'validation.passed', total_cents=total, cart_version=cart.version, transaction='pending')
        order = Order(user_id=user_id, total_cents=total, cart_version=cart.version)
        db.add(order)
        db.flush()
        for item in items:
            product = products[item.product_id]
            db.add(OrderItem(order_id=order.id, product_id=product.id, product_name=product.name,
                             quantity=item.quantity, unit_price_cents=product.price_cents))
            product.stock -= item.quantity
        wallet.balance_cents -= total
        payment = Payment(order_id=order.id, user_id=user_id, amount_cents=total,
                          idempotency_key=payload.idempotency_key, cart_version=cart.version)
        db.add(payment)
        db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
        cart.version += 1
        db.flush()
        audit(db, user_id, 'checkout.validated', order_id=order.id, total_cents=total,
              wallet_version=wallet.version, cart_version=cart.version,
              transaction='pending', note='Persisted only if commit succeeds')
        result = {'order': order_data(db, order), 'replayed': False}
    # This event is emitted only after successful COMMIT (including deferred constraints).
    emit('transaction.committed', user_id=user_id, order_id=result['order']['id'], locks='released')
    try:
        with SessionLocal.begin() as db:
            audit(db, user_id, 'transaction.committed', order_id=result['order']['id'], locks='released', transaction='committed')
    except DBAPIError:
        emit('audit.unavailable', order_id=result['order']['id'])
    return result

