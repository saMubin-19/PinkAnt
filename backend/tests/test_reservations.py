"""Database-independent reservation expiry and counter consistency tests."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock
from uuid import uuid4

from sqlalchemy.dialects.postgresql import dialect

from app.models.catalog import Inventory
from app.models.orders import (
    CustomerOrder,
    InventoryReservation,
    OrderItem,
    OrderStatusEvent,
    SellerOrder,
)
from app.models.payments import PaymentAttempt
from app.services.reservations import ReservationIntegrityError, expire_due_reservations

NOW = datetime.now(timezone.utc)


def result(values):
    return SimpleNamespace(all=lambda: list(values))


def expired_order(*, reserved_quantity=2):
    order_id, seller_order_id, item_id, product_id, user_id = [uuid4() for _ in range(5)]
    parent = CustomerOrder(
        id=order_id, customer_user_id=user_id, currency="BDT",
        checkout_idempotency_key=uuid4(), payment_status="pending",
        fulfillment_status="not_started", item_subtotal=Decimal("20.00"),
        shipping_total=Decimal("0.00"), total_amount=Decimal("20.00"),
    )
    seller_order = SellerOrder(
        id=seller_order_id, order_id=order_id, seller_id=uuid4(), currency="BDT",
        shipping_method_id=uuid4(), shipping_method_name_snapshot="Standard",
        fulfillment_status="unfulfilled", item_subtotal=Decimal("20.00"),
        shipping_amount=Decimal("0.00"), total_amount=Decimal("20.00"),
    )
    item = OrderItem(
        id=item_id, seller_order_id=seller_order_id, seller_id=seller_order.seller_id,
        currency="BDT", product_id=product_id, product_name_snapshot="Item",
        sku_snapshot="item", product_attributes_snapshot={}, quantity=2,
        unit_price_snapshot=Decimal("10.00"), line_total=Decimal("20.00"),
    )
    reservation = InventoryReservation(
        id=uuid4(), order_item_id=item_id, product_id=product_id,
        quantity=2, status="reserved", expires_at=NOW - timedelta(seconds=1),
    )
    inventory = Inventory(
        product_id=product_id, stock_on_hand=5,
        reserved_quantity=reserved_quantity,
    )
    attempt = PaymentAttempt(
        id=uuid4(), customer_order_id=order_id, currency="BDT",
        provider="sslcommerz", merchant_transaction_id="PA-expired",
        idempotency_key=uuid4(), amount=Decimal("20.00"), status="initiated",
    )
    return parent, seller_order, item, reservation, inventory, attempt


class ReservationExpiryTests(unittest.TestCase):
    def test_expiry_releases_stock_and_terminalizes_unpaid_order(self) -> None:
        parent, seller, item, reservation, inventory, attempt = expired_order()
        session = MagicMock()
        session.execute.return_value = result([(reservation, item, seller, parent)])
        session.scalars.side_effect = [result([seller]), result([item]), result([inventory]), result([attempt])]

        expired = expire_due_reservations(session, now=NOW)

        self.assertEqual(expired, 1)
        self.assertEqual(reservation.status, "expired")
        self.assertEqual(inventory.reserved_quantity, 0)
        self.assertEqual(parent.payment_status, "failed")
        self.assertEqual(parent.fulfillment_status, "cancelled")
        self.assertEqual(seller.fulfillment_status, "cancelled")
        self.assertEqual(attempt.status, "failed")
        events = [call.args[0] for call in session.add.call_args_list]
        self.assertEqual(len(events), 3)
        self.assertTrue(all(isinstance(event, OrderStatusEvent) for event in events))
        sql = str(session.execute.call_args.args[0].compile(dialect=dialect()))
        self.assertIn("SKIP LOCKED", sql)
        self.assertIn("customer_orders.payment_status", sql)
        self.assertIn("inventory_reservations.expires_at", sql)

    def test_no_due_rows_are_a_noop(self) -> None:
        session = MagicMock()
        session.execute.return_value = result([])
        self.assertEqual(expire_due_reservations(session, now=NOW), 0)
        session.scalars.assert_not_called()
        session.add.assert_not_called()

    def test_inventory_counter_mismatch_fails_before_mutating_expired_order(self) -> None:
        parent, seller, item, reservation, inventory, attempt = expired_order(reserved_quantity=1)
        session = MagicMock()
        session.execute.return_value = result([(reservation, item, seller, parent)])
        session.scalars.side_effect = [result([seller]), result([item]), result([inventory])]

        with self.assertRaisesRegex(ReservationIntegrityError, "quantities do not match"):
            expire_due_reservations(session, now=NOW)

        self.assertEqual(reservation.status, "reserved")
        self.assertEqual(inventory.reserved_quantity, 1)
        self.assertEqual(parent.payment_status, "pending")
        session.add.assert_not_called()


if __name__ == "__main__":
    unittest.main()
