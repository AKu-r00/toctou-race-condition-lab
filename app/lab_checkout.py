"""Deliberately unsafe checkout, enabled only for the isolated localhost lab.

Time of check and time of use are separate transactions. After the delay the
cart is re-read to build the order, but the wallet debit is still based on the
amount validated before the delay (capped by the fresh order total). Items added
or quantities increased during the delay are therefore ordered at the old
checked price, while removed items reduce the order and the debit.

If the cart was emptied by another checkout of the same cart version, the
checked snapshot is reused so two payment references can still commit two
orders. If the user simply emptied the cart, the checkout is cancelled without
any debit. Never import this service from the production checkout path.
"""
import time
from fastapi import HTTPException
from sqlalchemy import delete, select, update
from app.config import LAB_CHECKOUT_DELAY
from app.db import SessionLocal
from app.models import Cart, CartItem, Order, OrderItem, Payment, Product, Wallet
from app.observability import audit, emit
from app.services import order_data


def checkout(user_id, payload):
    # Time of check: no row locks and no transaction spanning the subsequent use.
    with SessionLocal() as db:
        previous = db.scalar(select(Payment).where(
            Payment.user_id == user_id, Payment.idempotency_key == payload.idempotency_key))
        if previous:
            if previous.cart_version != payload.cart_version:
                raise HTTPException(409, 'Référence liée à une autre version du panier.')
            return {'order': order_data(db, db.get(Order, previous.order_id)), 'replayed': True}
        cart = db.scalar(select(Cart).where(Cart.user_id == user_id))
        wallet = db.scalar(select(Wallet).where(Wallet.user_id == user_id))
        if cart.version != payload.cart_version:
            raise HTTPException(409, 'Le panier a changé.')
        items = db.scalars(select(CartItem).where(CartItem.cart_id == cart.id).order_by(CartItem.product_id)).all()
        if not items:
            raise HTTPException(422, 'Votre panier est vide.')
        snapshot = []
        checked_total = 0
        for item in items:
            product = db.get(Product, item.product_id)
            if product.stock < item.quantity:
                raise HTTPException(409, 'Stock insuffisant.')
            snapshot.append((product.id, product.name, product.price_cents, item.quantity))
            checked_total += product.price_cents * item.quantity
        if wallet.balance_cents < checked_total:
            raise HTTPException(409, 'Solde insuffisant.')
        cart_id = cart.id
    emit('lab.check.passed', user_id=user_id, cart_version=payload.cart_version, total_cents=checked_total)

    # A deliberate, configurable gap (LAB_CHECKOUT_DELAY) makes the second
    # endpoint action observable before the order is written.
    time.sleep(LAB_CHECKOUT_DELAY)

    # Time of use: re-read the cart to build the order at fresh prices, but keep
    # the amount validated before the delay for the wallet debit. If the cart was
    # emptied by a concurrent checkout of the same version, reuse the snapshot.
    with SessionLocal.begin() as db:
        fresh_rows = db.execute(
            select(CartItem, Product).join(Product, Product.id == CartItem.product_id)
            .where(CartItem.cart_id == cart_id).order_by(Product.id)).all()
        if fresh_rows:
            order_items = [(product.id, product.name, product.price_cents, item.quantity)
                           for item, product in fresh_rows]
            pricing_source = 'fresh_cart'
        else:
            duplicate_checkout = db.scalar(select(Payment.id).where(
                Payment.user_id == user_id, Payment.cart_version == payload.cart_version).limit(1))
            if not duplicate_checkout:
                raise HTTPException(409, 'Panier vidé pendant la validation : commande annulée.')
            order_items = snapshot
            pricing_source = 'stale_snapshot_duplicate'
        order_total = sum(price * quantity for _, _, price, quantity in order_items)
        debited_total = min(checked_total, order_total)
        order = Order(user_id=user_id, total_cents=order_total, cart_version=payload.cart_version)
        db.add(order)
        db.flush()
        for product_id, name, price, quantity in order_items:
            db.add(OrderItem(order_id=order.id, product_id=product_id,
                             product_name=name, unit_price_cents=price, quantity=quantity))
            changed = db.execute(update(Product).where(Product.id == product_id,
                        Product.stock >= quantity).values(stock=Product.stock - quantity,
                        version=Product.version + 1))
            if changed.rowcount != 1:
                raise HTTPException(409, 'Stock épuisé pendant la validation.')
        debited = db.execute(update(Wallet).where(Wallet.user_id == user_id,
                     Wallet.balance_cents >= debited_total).values(balance_cents=Wallet.balance_cents - debited_total,
                     version=Wallet.version + 1))
        if debited.rowcount != 1:
            raise HTTPException(409, 'Solde épuisé pendant la validation.')
        db.add(Payment(order_id=order.id, user_id=user_id, amount_cents=order_total,
                       idempotency_key=payload.idempotency_key, cart_version=payload.cart_version))
        db.execute(delete(CartItem).where(CartItem.cart_id == cart_id))
        db.execute(update(Cart).where(Cart.id == cart_id).values(version=Cart.version + 1))
        db.flush()
        audit(db, user_id, 'lab.checkout.used_stale_snapshot', order_id=order.id,
              checked_cart_version=payload.cart_version, total_cents=order_total,
              checked_total_cents=checked_total, debited_cents=debited_total,
              pricing_source=pricing_source)
        result = {'order': order_data(db, order), 'replayed': False}
    emit('lab.checkout.committed', user_id=user_id, order_id=result['order']['id'],
         order_total_cents=order_total, debited_cents=debited_total, pricing_source=pricing_source)
    return result
