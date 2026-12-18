"""Expiry processing for pending checkout inventory reservations."""

from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.catalog import Inventory
from app.models.orders import (
    CustomerOrder,
    InventoryReservation,
    OrderItem,
    OrderStatusEvent,
    SellerOrder,
)
from app.models.payments import PaymentAttempt
from app.services.checkout import aggregate_fulfillment_status


class ReservationIntegrityError(RuntimeError):
    """Raised when reservation rows and inventory counters disagree."""


def expire_due_reservations(
    session: Session,
    *,
    now: datetime | None = None,
) -> int:
    """Expire due unpaid orders, release stock, and record all status changes atomically."""
    current_time = now or datetime.now(timezone.utc)
    due_rows = list(
        session.execute(
            select(InventoryReservation, OrderItem, SellerOrder, CustomerOrder)
            .join(OrderItem, OrderItem.id == InventoryReservation.order_item_id)
            .join(SellerOrder, SellerOrder.id == OrderItem.seller_order_id)
            .join(CustomerOrder, CustomerOrder.id == SellerOrder.order_id)
            .where(
                InventoryReservation.status == "reserved",
                InventoryReservation.expires_at <= current_time,
                CustomerOrder.payment_status == "pending",
            )
            .order_by(InventoryReservation.product_id.asc(), InventoryReservation.id.asc())
            .with_for_update(
                of=(InventoryReservation, SellerOrder, CustomerOrder),
                skip_locked=True,
            )
        ).all()
    )
    if not due_rows:
        return 0

    rows_by_order: dict[UUID, list[tuple[InventoryReservation, OrderItem, SellerOrder, CustomerOrder]]] = {}
    for row in due_rows:
        rows_by_order.setdefault(row[3].id, []).append(row)

    order_ids = sorted(rows_by_order, key=str)
    seller_orders = list(
        session.scalars(
            select(SellerOrder)
            .where(SellerOrder.order_id.in_(order_ids))
            .order_by(SellerOrder.order_id.asc(), SellerOrder.id.asc())
            .with_for_update(skip_locked=True)
        ).all()
    )
    seller_orders_by_order: dict[UUID, list[SellerOrder]] = {}
    for seller_order in seller_orders:
        seller_orders_by_order.setdefault(seller_order.order_id, []).append(seller_order)

    items_by_order: dict[UUID, list[OrderItem]] = {}
    all_items = list(
        session.scalars(
            select(OrderItem)
            .join(SellerOrder, SellerOrder.id == OrderItem.seller_order_id)
            .where(SellerOrder.order_id.in_(order_ids))
            .order_by(OrderItem.product_id.asc(), OrderItem.id.asc())
        ).all()
    )
    seller_order_to_parent = {
        seller_order.id: seller_order.order_id for seller_order in seller_orders
    }
    for item in all_items:
        parent_id = seller_order_to_parent.get(item.seller_order_id)
        if parent_id is not None:
            items_by_order.setdefault(parent_id, []).append(item)

    for order_id, rows in rows_by_order.items():
        order = rows[0][3]
        orders_for_parent = seller_orders_by_order.get(order_id, [])
        items_for_parent = items_by_order.get(order_id, [])
        reservations_by_item = {row[0].order_item_id: row[0] for row in rows}
        if (
            order.payment_status != "pending"
            or not orders_for_parent
            or any(row.fulfillment_status != "unfulfilled" for row in orders_for_parent)
            or len(reservations_by_item) != len(items_for_parent)
            or {item.id for item in items_for_parent} != set(reservations_by_item)
        ):
            raise ReservationIntegrityError(
                "Expired order reservations are incomplete or no longer pending."
            )

    product_ids = sorted({row[0].product_id for row in due_rows}, key=str)
    inventories = {
        row.product_id: row
        for row in session.scalars(
            select(Inventory)
            .where(Inventory.product_id.in_(product_ids))
            .order_by(Inventory.product_id.asc())
            .with_for_update()
        ).all()
    }
    for reservation, item, _, _ in due_rows:
        inventory = inventories.get(reservation.product_id)
        if (
            inventory is None
            or item.product_id != reservation.product_id
            or item.quantity != reservation.quantity
            or inventory.reserved_quantity < reservation.quantity
        ):
            raise ReservationIntegrityError(
                "Expired reservation and inventory quantities do not match."
            )

    attempts = list(
        session.scalars(
            select(PaymentAttempt)
            .where(
                PaymentAttempt.customer_order_id.in_(order_ids),
                PaymentAttempt.status.in_(("initiated", "pending")),
            )
            .order_by(PaymentAttempt.customer_order_id.asc(), PaymentAttempt.id.asc())
            .with_for_update()
        ).all()
    )
    attempts_by_order: dict[UUID, list[PaymentAttempt]] = {}
    for attempt in attempts:
        attempts_by_order.setdefault(attempt.customer_order_id, []).append(attempt)

    for reservation, _, _, order in due_rows:
        inventories[reservation.product_id].reserved_quantity -= reservation.quantity
        reservation.status = "expired"
    for order_id, rows in rows_by_order.items():
        order = rows[0][3]
        previous_payment = order.payment_status
        order.payment_status = "failed"
        for attempt in attempts_by_order.get(order_id, []):
            attempt.status = "failed"
        session.add(
            OrderStatusEvent(
                id=uuid4(), status_dimension="payment", customer_order_id=order.id,
                seller_order_id=None, changed_by_user_id=None,
                previous_status=previous_payment, new_status="failed",
                note="Unpaid order reservation expired.",
            )
        )
        children = seller_orders_by_order[order_id]
        for seller_order in children:
            seller_order.fulfillment_status = "cancelled"
            session.add(
                OrderStatusEvent(
                    id=uuid4(), status_dimension="fulfillment", customer_order_id=None,
                    seller_order_id=seller_order.id, changed_by_user_id=None,
                    previous_status="unfulfilled", new_status="cancelled",
                    note="Unpaid order reservation expired.",
                )
            )
        previous_fulfillment = order.fulfillment_status
        order.fulfillment_status = aggregate_fulfillment_status(
            [seller_order.fulfillment_status for seller_order in children]
        )
        if order.fulfillment_status != previous_fulfillment:
            session.add(
                OrderStatusEvent(
                    id=uuid4(), status_dimension="fulfillment", customer_order_id=order.id,
                    seller_order_id=None, changed_by_user_id=None,
                    previous_status=previous_fulfillment,
                    new_status=order.fulfillment_status,
                    note="Parent fulfillment recalculated after reservation expiry.",
                )
            )
    session.flush()
    return len(order_ids)
