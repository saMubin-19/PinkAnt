"""Database-independent checkout, inventory, and order lifecycle tests."""

from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch
from uuid import uuid4

from pydantic import ValidationError
from sqlalchemy.dialects.postgresql import dialect

from app.models.cart import Cart, CartItem, SellerShippingMethod
from app.models.catalog import Category, Inventory, Product
from app.models.identity import CustomerAddress, SellerProfile, User
from app.models.orders import (
    CustomerOrder,
    InventoryReservation,
    OrderItem,
    OrderShippingAddress,
    OrderStatusEvent,
    SellerOrder,
)
from app.models.payments import PaymentAttempt
from app.schemas.orders import (
    CheckoutPreviewRequest,
    FulfillmentUpdateRequest,
    ShippingSelection,
)
from app.services.checkout import (
    CheckoutConflictError,
    OrderResourceNotFoundError,
    OrderTransitionError,
    _load_checkout_context,
    _shipping_fee,
    aggregate_fulfillment_status,
    cancel_customer_order,
    get_customer_order,
    get_seller_order,
    list_checkout_shipping_options,
    preview_checkout,
    submit_checkout,
    update_seller_fulfillment,
)

NOW = datetime.now(timezone.utc)


def result(values):
    return SimpleNamespace(all=lambda: list(values))


def checkout_fixtures(*, currency="BDT", quantities=(2, 1), stock=(10, 10)):
    user_id = uuid4()
    cart = Cart(
        id=uuid4(), user_id=user_id, currency=currency, status="active",
        created_at=NOW, updated_at=NOW,
    )
    category = Category(
        id=uuid4(), name="Home", slug="home", is_active=True, sort_order=1,
        created_at=NOW, updated_at=NOW,
    )
    sellers = [
        SellerProfile(
            id=uuid4(), user_id=uuid4(), business_name=f"Seller {n}",
            public_name=f"Seller {n}", application_status="approved",
            reviewed_by_user_id=uuid4(), reviewed_at=NOW, applied_at=NOW,
            created_at=NOW, updated_at=NOW,
        )
        for n in range(2)
    ]
    products = [
        Product(
            id=uuid4(), seller_id=sellers[n].id, category_id=category.id,
            sku=f"sku-{n}", slug=f"item-{n}", name=f"Item {n}",
            description="", attributes={"color": "rose"},
            unit_price=Decimal("19.99") if n == 0 else Decimal("8.50"),
            currency=currency, status="active", rating_average=Decimal("0"),
            rating_count=0,
        )
        for n in range(2)
    ]
    items = [
        CartItem(
            id=uuid4(), cart_id=cart.id, currency=currency,
            product_id=products[n].id, quantity=quantities[n],
            created_at=NOW, updated_at=NOW,
        )
        for n in range(2)
    ]
    inventories = [
        Inventory(product_id=products[n].id, stock_on_hand=stock[n], reserved_quantity=0)
        for n in range(2)
    ]
    methods = [
        SellerShippingMethod(
            id=uuid4(), seller_id=sellers[n].id, currency=currency,
            method_name=f"Delivery {n}", base_fee=Decimal("3.00") if n == 0 else Decimal("0.00"),
            per_item_fee=Decimal("1.00") if n == 0 else Decimal("2.00"),
            estimated_min_days=2, estimated_max_days=5, is_active=True,
            created_at=NOW, updated_at=NOW,
        )
        for n in range(2)
    ]
    address = CustomerAddress(
        id=uuid4(), user_id=user_id, recipient_name="Buyer",
        recipient_phone="+8801000000000", country_code="BD", region="Dhaka",
        city="Dhaka", postal_code="1200", address_line1="1 Main Road",
        address_line2=None, is_default=True, created_at=NOW, updated_at=NOW,
    )
    request = CheckoutPreviewRequest(
        cart_id=cart.id,
        shipping_address_id=address.id,
        shipping_methods=[
            ShippingSelection(seller_id=sellers[n].id, shipping_method_id=methods[n].id)
            for n in range(2)
        ],
    )
    session = MagicMock()
    session.scalar.side_effect = [cart, address]
    session.execute.return_value = result(
        [(products[n], category, sellers[n]) for n in range(2)]
    )
    session.scalars.side_effect = [result(items), result(inventories), result(methods)]
    return SimpleNamespace(
        user_id=user_id, cart=cart, category=category, sellers=sellers,
        products=products, items=items, inventories=inventories, methods=methods,
        address=address, request=request, session=session,
    )


class CheckoutRequestAndPricingTests(unittest.TestCase):
    def test_checkout_request_rejects_client_prices_and_totals(self) -> None:
        fixture = checkout_fixtures()
        payload = fixture.request.model_dump()
        payload["total_amount"] = "0.01"
        with self.assertRaises(ValidationError):
            CheckoutPreviewRequest.model_validate(payload)

    def test_multi_seller_preview_uses_current_prices_and_separate_shipping(self) -> None:
        fixture = checkout_fixtures()

        quote = preview_checkout(fixture.session, fixture.user_id, fixture.request)

        self.assertEqual(quote.currency, "BDT")
        self.assertEqual(quote.item_subtotal, Decimal("48.48"))
        self.assertEqual(quote.shipping_total, Decimal("7.00"))
        self.assertEqual(quote.total_amount, Decimal("55.48"))
        self.assertEqual(len(quote.seller_orders), 2)
        prices_by_product = {line.product_id: line.unit_price for line in quote.items}
        self.assertEqual(
            prices_by_product,
            {fixture.products[0].id: Decimal("19.99"), fixture.products[1].id: Decimal("8.50")},
        )
        shipping_by_method = {
            row.shipping_method_id: row.shipping_amount for row in quote.seller_orders
        }
        self.assertEqual(
            shipping_by_method,
            {fixture.methods[0].id: Decimal("5.00"), fixture.methods[1].id: Decimal("2.00")},
        )

    def test_shipping_fee_uses_existing_seller_method_configuration(self) -> None:
        fixture = checkout_fixtures()
        self.assertEqual(_shipping_fee(fixture.methods[0], 3), Decimal("6.00"))

    def test_shipping_options_are_scoped_to_cart_sellers_and_currency(self) -> None:
        fixture = checkout_fixtures()
        fixture.session.scalar.side_effect = [fixture.cart]
        fixture.session.execute.return_value = result([
            (
                fixture.items[n], fixture.products[n], fixture.category,
                fixture.sellers[n],
            )
            for n in range(2)
        ])
        fixture.session.scalars.side_effect = None
        fixture.session.scalars.return_value.all.return_value = fixture.methods

        options = list_checkout_shipping_options(
            fixture.session, fixture.user_id, fixture.cart.id
        )

        self.assertEqual(options.currency, "BDT")
        self.assertEqual({row.seller_id for row in options.sellers}, {s.id for s in fixture.sellers})
        self.assertTrue(all(len(row.methods) == 1 for row in options.sellers))
        sql = str(fixture.session.scalars.call_args.args[0].compile(dialect=dialect()))
        self.assertIn("seller_shipping_methods.currency", sql)
        self.assertIn("seller_shipping_methods.is_active", sql)

    def test_shipping_options_do_not_disclose_or_accept_another_customers_cart(self) -> None:
        fixture = checkout_fixtures()
        fixture.session.scalar.side_effect = None
        fixture.session.scalar.return_value = None
        with self.assertRaises(OrderResourceNotFoundError):
            list_checkout_shipping_options(
                fixture.session, uuid4(), fixture.cart.id
            )
        sql = str(fixture.session.scalar.call_args.args[0].compile(dialect=dialect()))
        self.assertIn("carts.user_id", sql)
        fixture.session.execute.assert_not_called()

    def test_currency_mismatch_is_rejected_without_conversion(self) -> None:
        fixture = checkout_fixtures()
        fixture.products[1].currency = "USD"
        with self.assertRaisesRegex(CheckoutConflictError, "(?i)currenc"):
            _load_checkout_context(
                fixture.session, fixture.user_id, fixture.request, lock_rows=False
            )

    def test_insufficient_or_missing_inventory_blocks_checkout(self) -> None:
        fixture = checkout_fixtures(stock=(1, 10))
        with self.assertRaisesRegex(CheckoutConflictError, "insufficient"):
            _load_checkout_context(
                fixture.session, fixture.user_id, fixture.request, lock_rows=True
            )

        fixture = checkout_fixtures()
        fixture.session.scalars.side_effect = [
            result(fixture.items), result([fixture.inventories[0]]),
        ]
        with self.assertRaisesRegex(CheckoutConflictError, "inventory"):
            _load_checkout_context(
                fixture.session, fixture.user_id, fixture.request, lock_rows=True
            )

    def test_inactive_product_category_or_unapproved_seller_blocks_checkout(self) -> None:
        for mutation in (
            lambda fixture: setattr(fixture.products[0], "status", "archived"),
            lambda fixture: setattr(fixture.category, "is_active", False),
            lambda fixture: setattr(fixture.sellers[0], "application_status", "pending"),
        ):
            fixture = checkout_fixtures()
            mutation(fixture)
            with self.subTest(mutation=mutation):
                with self.assertRaisesRegex(CheckoutConflictError, "available"):
                    _load_checkout_context(
                        fixture.session, fixture.user_id, fixture.request, lock_rows=False
                    )

    def test_shipping_method_must_match_each_seller_and_cart_currency(self) -> None:
        fixture = checkout_fixtures()
        fixture.methods[0].seller_id = fixture.sellers[1].id
        with self.assertRaisesRegex(CheckoutConflictError, "shipping method"):
            _load_checkout_context(
                fixture.session, fixture.user_id, fixture.request, lock_rows=False
            )

    def test_inventory_lock_query_is_ordered_and_for_update(self) -> None:
        fixture = checkout_fixtures()
        _load_checkout_context(fixture.session, fixture.user_id, fixture.request, lock_rows=True)
        inventory_query = fixture.session.scalars.call_args_list[1].args[0]
        sql = str(inventory_query.compile(dialect=dialect()))
        self.assertIn("ORDER BY inventory.product_id ASC", sql)
        self.assertIn("FOR UPDATE", sql)

    def test_checkout_locks_customer_row_to_serialize_idempotency(self) -> None:
        fixture = checkout_fixtures()
        active_user = User(
            id=fixture.user_id, email="buyer@example.com", password_hash="unused",
            display_name="Buyer", phone=None, account_status="active",
        )
        fixture.session.scalar.side_effect = [active_user, SimpleNamespace(id=uuid4())]
        with patch("app.services.checkout.get_customer_order", return_value="same-order"):
            submit_checkout(
                fixture.session,
                fixture.user_id,
                fixture.request,
                idempotency_key=uuid4(),
                reservation_ttl_minutes=20,
            )
        user_lock = fixture.session.scalar.call_args_list[0].args[0]
        self.assertIn("FOR UPDATE", str(user_lock.compile(dialect=dialect())))

    def test_invalid_or_duplicate_seller_shipping_selection_is_rejected(self) -> None:
        fixture = checkout_fixtures()
        selection = fixture.request.shipping_methods[0]
        fixture.request.shipping_methods.append(selection)
        with self.assertRaisesRegex(CheckoutConflictError, "exactly one"):
            _load_checkout_context(
                fixture.session, fixture.user_id, fixture.request, lock_rows=False
            )


class CheckoutSubmissionTests(unittest.TestCase):
    def test_submission_snapshots_prices_reserves_inventory_and_is_idempotent(self) -> None:
        fixture = checkout_fixtures()
        active_user = User(
            id=fixture.user_id, email="buyer@example.com", password_hash="unused",
            display_name="Buyer", phone=None, account_status="active",
        )
        key = uuid4()
        fixture.session.scalar.side_effect = [active_user, None, fixture.cart, fixture.address]
        fixture.session.execute.side_effect = [
            result([(fixture.products[n], fixture.category, fixture.sellers[n]) for n in range(2)]),
            MagicMock(),
        ]
        fixture.session.scalars.side_effect = [
            result(fixture.items), result(fixture.inventories), result(fixture.methods)
        ]
        with patch("app.services.checkout.get_customer_order", return_value="created-order"):
            order = submit_checkout(
                fixture.session,
                fixture.user_id,
                fixture.request,
                idempotency_key=key,
                reservation_ttl_minutes=20,
            )

        self.assertEqual(order, "created-order")
        self.assertEqual(fixture.cart.status, "converted")
        self.assertEqual([row.reserved_quantity for row in fixture.inventories], [2, 1])
        added = [call.args[0] for call in fixture.session.add.call_args_list]
        parent = next(row for row in added if isinstance(row, CustomerOrder))
        snapshots = [row for row in added if isinstance(row, OrderItem)]
        payment = next(row for row in added if isinstance(row, PaymentAttempt))
        self.assertEqual(parent.item_subtotal, Decimal("48.48"))
        self.assertEqual(parent.total_amount, Decimal("55.48"))
        prices_by_name = {row.product_name_snapshot: row.unit_price_snapshot for row in snapshots}
        self.assertEqual(prices_by_name, {"Item 0": Decimal("19.99"), "Item 1": Decimal("8.50")})
        self.assertEqual(payment.status, "initiated")
        self.assertEqual(payment.amount, parent.total_amount)
        self.assertNotEqual(payment.idempotency_key, key)
        reservations = fixture.session.add_all.call_args.args[0]
        self.assertEqual(len(reservations), 2)
        self.assertEqual({row.status for row in reservations}, {"reserved"})
        self.assertEqual({row.quantity for row in reservations}, {1, 2})
        self.assertTrue(all(row.expires_at > NOW for row in reservations))
        self.assertEqual(len([row for row in added if isinstance(row, SellerOrder)]), 2)
        self.assertEqual(len([row for row in added if isinstance(row, OrderStatusEvent)]), 4)

    def test_retry_returns_existing_order_without_re_reserving(self) -> None:
        fixture = checkout_fixtures()
        active_user = User(
            id=fixture.user_id, email="buyer@example.com", password_hash="unused",
            display_name="Buyer", phone=None, account_status="active",
        )
        existing = CustomerOrder(
            id=uuid4(), customer_user_id=fixture.user_id, currency="BDT",
            checkout_idempotency_key=uuid4(), payment_status="pending",
            fulfillment_status="not_started", item_subtotal=Decimal("1.00"),
            shipping_total=Decimal("0.00"), total_amount=Decimal("1.00"),
        )
        fixture.session.scalar.side_effect = [active_user, existing]
        with patch("app.services.checkout.get_customer_order", return_value="existing-order") as read:
            result_value = submit_checkout(
                fixture.session,
                fixture.user_id,
                fixture.request,
                idempotency_key=existing.checkout_idempotency_key,
                reservation_ttl_minutes=20,
            )
        self.assertEqual(result_value, "existing-order")
        read.assert_called_once_with(fixture.session, fixture.user_id, existing.id)
        fixture.session.add.assert_not_called()
        fixture.session.add_all.assert_not_called()

    def test_insufficient_stock_creates_no_partial_order(self) -> None:
        fixture = checkout_fixtures(stock=(1, 10))
        active_user = User(
            id=fixture.user_id, email="buyer@example.com", password_hash="unused",
            display_name="Buyer", phone=None, account_status="active",
        )
        fixture.session.scalar.side_effect = [active_user, None, fixture.cart]
        fixture.session.execute.side_effect = [
            result([(fixture.products[n], fixture.category, fixture.sellers[n]) for n in range(2)])
        ]
        fixture.session.scalars.side_effect = [result(fixture.items), result(fixture.inventories)]
        with self.assertRaisesRegex(CheckoutConflictError, "insufficient"):
            submit_checkout(
                fixture.session,
                fixture.user_id,
                fixture.request,
                idempotency_key=uuid4(),
                reservation_ttl_minutes=20,
            )
        fixture.session.add.assert_not_called()
        fixture.session.add_all.assert_not_called()
        self.assertEqual([row.reserved_quantity for row in fixture.inventories], [0, 0])


class OrderOwnershipAndLifecycleTests(unittest.TestCase):
    def test_customer_order_lookup_scopes_by_customer_and_hides_other_orders(self) -> None:
        session = MagicMock()
        session.scalar.return_value = None
        with self.assertRaises(OrderResourceNotFoundError):
            get_customer_order(session, uuid4(), uuid4())
        sql = str(session.scalar.call_args.args[0].compile(dialect=dialect()))
        self.assertIn("customer_orders.customer_user_id", sql)

    def test_customer_order_detail_returns_snapshots_and_safe_payment_state(self) -> None:
        user_id, order_id, seller_order_id, item_id, product_id = [uuid4() for _ in range(5)]
        order = CustomerOrder(
            id=order_id, customer_user_id=user_id, currency="USD",
            checkout_idempotency_key=uuid4(), payment_status="pending",
            fulfillment_status="not_started", item_subtotal=Decimal("12.50"),
            shipping_total=Decimal("2.00"), total_amount=Decimal("14.50"),
            created_at=NOW,
        )
        seller_order = SellerOrder(
            id=seller_order_id, order_id=order_id, seller_id=uuid4(), currency="USD",
            shipping_method_id=uuid4(), shipping_method_name_snapshot="Express",
            fulfillment_status="unfulfilled", item_subtotal=Decimal("12.50"),
            shipping_amount=Decimal("2.00"), total_amount=Decimal("14.50"),
        )
        item = OrderItem(
            id=item_id, seller_order_id=seller_order_id, seller_id=seller_order.seller_id,
            currency="USD", product_id=product_id, product_name_snapshot="Snapshot name",
            sku_snapshot="snapshot-sku", product_attributes_snapshot={"size": "M"},
            quantity=1, unit_price_snapshot=Decimal("12.50"),
            line_total=Decimal("12.50"), created_at=NOW,
        )
        snapshot = OrderShippingAddress(
            order_id=order_id, recipient_name="Buyer", recipient_phone="+8801",
            country_code="BD", region="Dhaka", city="Dhaka", postal_code="1200",
            address_line1="1 Main Road", address_line2=None,
        )
        attempt = PaymentAttempt(
            id=uuid4(), customer_order_id=order_id, currency="USD", provider="sslcommerz",
            merchant_transaction_id="PA-safe", idempotency_key=uuid4(),
            amount=Decimal("14.50"), status="initiated",
        )
        session = MagicMock()
        session.scalar.side_effect = [order, attempt]
        session.get.return_value = snapshot
        session.scalars.side_effect = [result([seller_order]), result([item])]

        response = get_customer_order(session, user_id, order_id)

        self.assertEqual(response.currency, "USD")
        self.assertEqual(response.shipping_address.recipient_name, "Buyer")
        self.assertEqual(response.seller_orders[0].items[0].product_name, "Snapshot name")
        self.assertEqual(response.seller_orders[0].items[0].attributes, {"size": "M"})
        self.assertEqual(response.payment_attempt_status, "initiated")
        self.assertNotIn("merchant_transaction_id", response.model_dump())

    def test_seller_order_lookup_scopes_by_approved_seller_id(self) -> None:
        session = MagicMock()
        session.scalar.return_value = None
        with self.assertRaises(OrderResourceNotFoundError):
            get_seller_order(session, uuid4(), uuid4())
        sql = str(session.scalar.call_args.args[0].compile(dialect=dialect()))
        self.assertIn("seller_orders.seller_id", sql)

    def test_parent_fulfillment_aggregation_examples(self) -> None:
        cases = {
            ("unfulfilled", "unfulfilled"): "not_started",
            ("processing", "shipped"): "in_progress",
            ("delivered", "processing"): "partially_completed",
            ("cancelled", "shipped"): "partially_completed",
            ("delivered", "cancelled"): "mixed_terminal",
            ("returned", "delivered"): "mixed_terminal",
            ("delivered", "delivered"): "completed",
            ("cancelled", "cancelled"): "cancelled",
            ("returned", "returned"): "returned",
        }
        for states, expected in cases.items():
            with self.subTest(states=states):
                self.assertEqual(aggregate_fulfillment_status(list(states)), expected)

    def test_customer_cancel_releases_exact_reserved_quantities(self) -> None:
        user_id, order_id, seller_order_id, item_id, product_id = [uuid4() for _ in range(5)]
        user = User(id=user_id, email="buyer@example.com", password_hash="unused", display_name="Buyer", account_status="active")
        order = CustomerOrder(
            id=order_id, customer_user_id=user_id, currency="BDT",
            checkout_idempotency_key=uuid4(), payment_status="pending",
            fulfillment_status="not_started", item_subtotal=Decimal("10.00"),
            shipping_total=Decimal("0.00"), total_amount=Decimal("10.00"), created_at=NOW,
        )
        seller_order = SellerOrder(
            id=seller_order_id, order_id=order_id, seller_id=uuid4(), currency="BDT",
            shipping_method_id=uuid4(), shipping_method_name_snapshot="Standard",
            fulfillment_status="unfulfilled", item_subtotal=Decimal("10.00"),
            shipping_amount=Decimal("0.00"), total_amount=Decimal("10.00"),
        )
        item = OrderItem(
            id=item_id, seller_order_id=seller_order_id, seller_id=seller_order.seller_id,
            currency="BDT", product_id=product_id, product_name_snapshot="Item",
            sku_snapshot="item", product_attributes_snapshot={}, quantity=2,
            unit_price_snapshot=Decimal("5.00"), line_total=Decimal("10.00"),
        )
        reservation = InventoryReservation(
            id=uuid4(), order_item_id=item_id, product_id=product_id,
            quantity=2, status="reserved", expires_at=NOW,
        )
        inventory = Inventory(product_id=product_id, stock_on_hand=4, reserved_quantity=2)
        attempt = PaymentAttempt(
            id=uuid4(), customer_order_id=order_id, currency="BDT", provider="sslcommerz",
            merchant_transaction_id="PA-test", idempotency_key=uuid4(),
            amount=Decimal("10.00"), status="initiated",
        )
        session = MagicMock()
        session.scalar.side_effect = [user, order]
        session.scalars.side_effect = [
            result([seller_order]), result([item]), result([reservation]),
            result([inventory]), result([attempt]),
        ]
        with patch("app.services.checkout._customer_order_read", return_value="cancelled-order"):
            result_value = cancel_customer_order(session, user_id, order_id)
        self.assertEqual(result_value, "cancelled-order")
        self.assertEqual(order.payment_status, "cancelled")
        self.assertEqual(order.fulfillment_status, "cancelled")
        self.assertEqual(seller_order.fulfillment_status, "cancelled")
        self.assertEqual(inventory.reserved_quantity, 0)
        self.assertEqual(reservation.status, "released")
        self.assertEqual(attempt.status, "cancelled")

    def test_seller_fulfillment_requires_verified_payment(self) -> None:
        seller_order = SellerOrder(id=uuid4(), order_id=uuid4(), seller_id=uuid4(), fulfillment_status="processing")
        order = CustomerOrder(id=seller_order.order_id, payment_status="pending")
        session = MagicMock()
        session.scalar.side_effect = [seller_order, order, seller_order]
        with self.assertRaisesRegex(OrderTransitionError, "payment is verified"):
            update_seller_fulfillment(
                session, seller_order.seller_id, seller_order.id, uuid4(),
                new_status="shipped", carrier="Courier", tracking_number="PK-1",
            )

    def test_unpaid_unfulfilled_seller_order_cannot_start_processing(self) -> None:
        seller_order = SellerOrder(
            id=uuid4(), order_id=uuid4(), seller_id=uuid4(),
            fulfillment_status="unfulfilled",
        )
        order = CustomerOrder(id=seller_order.order_id, payment_status="pending")
        session = MagicMock()
        session.scalar.side_effect = [seller_order, order, seller_order]
        with self.assertRaisesRegex(OrderTransitionError, "payment is verified"):
            update_seller_fulfillment(
                session, seller_order.seller_id, seller_order.id, uuid4(),
                new_status="processing",
            )
        self.assertEqual(seller_order.fulfillment_status, "unfulfilled")
        session.add.assert_not_called()

    def test_fulfillment_request_accepts_processing_as_the_start_transition(self) -> None:
        self.assertEqual(FulfillmentUpdateRequest(status="processing").status, "processing")
        self.assertEqual(FulfillmentUpdateRequest(status="shipped").status, "shipped")

    def test_paid_unfulfilled_seller_order_can_start_processing_and_records_events(self) -> None:
        seller_id, order_id, seller_order_id, actor_id = [uuid4() for _ in range(4)]
        seller_order = SellerOrder(
            id=seller_order_id, order_id=order_id, seller_id=seller_id,
            currency="BDT", fulfillment_status="unfulfilled",
        )
        parent = CustomerOrder(
            id=order_id, payment_status="paid", fulfillment_status="not_started",
        )
        session = MagicMock()
        session.scalar.side_effect = [seller_order, parent, seller_order]
        session.scalars.return_value = result([seller_order])
        session.get.return_value = None
        with patch("app.services.checkout._seller_order_read", return_value="processing"):
            response = update_seller_fulfillment(
                session, seller_id, seller_order_id, actor_id, new_status="processing"
            )
        self.assertEqual(response, "processing")
        self.assertEqual(seller_order.fulfillment_status, "processing")
        self.assertEqual(parent.fulfillment_status, "in_progress")
        events = [call.args[0] for call in session.add.call_args_list]
        self.assertTrue(any(
            isinstance(event, OrderStatusEvent)
            and event.seller_order_id == seller_order_id
            and event.previous_status == "unfulfilled"
            and event.new_status == "processing"
            and event.changed_by_user_id == actor_id
            for event in events
        ))
        self.assertTrue(any(
            isinstance(event, OrderStatusEvent)
            and event.customer_order_id == order_id
            and event.previous_status == "not_started"
            and event.new_status == "in_progress"
            for event in events
        ))

    def test_unfulfilled_seller_order_cannot_skip_processing(self) -> None:
        seller_order = SellerOrder(
            id=uuid4(), order_id=uuid4(), seller_id=uuid4(),
            fulfillment_status="unfulfilled",
        )
        order = CustomerOrder(id=seller_order.order_id, payment_status="paid")
        session = MagicMock()
        session.scalar.side_effect = [seller_order, order, seller_order]
        with self.assertRaisesRegex(OrderTransitionError, "transition is not allowed"):
            update_seller_fulfillment(
                session, seller_order.seller_id, seller_order.id, uuid4(),
                new_status="shipped", carrier="Courier", tracking_number="PK-1",
            )
        self.assertEqual(seller_order.fulfillment_status, "unfulfilled")
        session.add.assert_not_called()

    def test_seller_fulfillment_requires_carrier_and_tracking(self) -> None:
        seller_order = SellerOrder(id=uuid4(), order_id=uuid4(), seller_id=uuid4(), fulfillment_status="processing")
        order = CustomerOrder(id=seller_order.order_id, payment_status="paid")
        session = MagicMock()
        session.scalar.side_effect = [seller_order, order, seller_order]
        with self.assertRaisesRegex(OrderTransitionError, "Carrier and tracking"):
            update_seller_fulfillment(
                session, seller_order.seller_id, seller_order.id, uuid4(),
                new_status="shipped",
            )

    def test_paid_seller_order_can_ship_and_deliver_with_status_events(self) -> None:
        seller_id, order_id, seller_order_id, actor_id = [uuid4() for _ in range(4)]
        seller_order = SellerOrder(
            id=seller_order_id, order_id=order_id, seller_id=seller_id,
            currency="BDT", fulfillment_status="processing",
        )
        parent = CustomerOrder(
            id=order_id, payment_status="paid", fulfillment_status="in_progress",
        )
        session = MagicMock()
        session.scalar.side_effect = [seller_order, parent, seller_order]
        session.scalars.return_value = result([seller_order])
        session.get.return_value = OrderShippingAddress(
            order_id=order_id, recipient_name="Buyer", recipient_phone="+8801",
            country_code="BD", region="Dhaka", city="Dhaka", postal_code=None,
            address_line1="1 Main Road", address_line2=None,
        )
        with patch("app.services.checkout._seller_order_read", return_value="shipped"):
            response = update_seller_fulfillment(
                session, seller_id, seller_order_id, actor_id,
                new_status="shipped", carrier="Courier", tracking_number="PK-123",
            )
        self.assertEqual(response, "shipped")
        self.assertEqual(seller_order.fulfillment_status, "shipped")
        self.assertEqual(seller_order.carrier, "Courier")
        self.assertEqual(seller_order.tracking_number, "PK-123")
        self.assertIsNotNone(seller_order.shipped_at)
        events = [call.args[0] for call in session.add.call_args_list]
        self.assertTrue(any(
            isinstance(event, OrderStatusEvent)
            and event.seller_order_id == seller_order_id
            and event.previous_status == "processing"
            and event.new_status == "shipped"
            for event in events
        ))

        delivered_session = MagicMock()
        delivered_session.scalar.side_effect = [seller_order, parent, seller_order]
        delivered_session.scalars.return_value = result([seller_order])
        delivered_session.get.return_value = session.get.return_value
        with patch("app.services.checkout._seller_order_read", return_value="delivered"):
            delivered = update_seller_fulfillment(
                delivered_session, seller_id, seller_order_id, actor_id,
                new_status="delivered",
            )
        self.assertEqual(delivered, "delivered")
        self.assertEqual(seller_order.fulfillment_status, "delivered")
        self.assertEqual(parent.fulfillment_status, "completed")
        self.assertIsNotNone(seller_order.delivered_at)

    def test_customer_cannot_cancel_a_paid_order(self) -> None:
        user_id, order_id = uuid4(), uuid4()
        user = User(
            id=user_id, email="buyer@example.com", password_hash="unused",
            display_name="Buyer", account_status="active",
        )
        order = CustomerOrder(
            id=order_id, customer_user_id=user_id, payment_status="paid",
        )
        session = MagicMock()
        session.scalar.side_effect = [user, order]
        with self.assertRaisesRegex(OrderTransitionError, "unpaid"):
            cancel_customer_order(session, user_id, order_id)
        session.scalars.assert_not_called()


if __name__ == "__main__":
    unittest.main()
