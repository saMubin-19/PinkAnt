"""Database-independent tests for currency-specific customer carts."""

from datetime import datetime, timezone
from decimal import Decimal
import unittest
from unittest.mock import MagicMock
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.dialects.postgresql import dialect

from app.api.cart import get_my_carts
from app.main import app
from app.models.cart import Cart, CartItem
from app.models.catalog import Category, Inventory, Product, ProductImage
from app.models.identity import SellerProfile, User
from app.schemas.cart import CartItemAddRequest, CartItemQuantityRequest
from app.services.carts import (
    CartProductUnavailableError,
    CartQuantityConflictError,
    CartResourceNotFoundError,
    add_cart_item,
    clear_customer_carts,
    get_customer_carts,
    remove_cart_item,
    update_cart_item_quantity,
)

NOW = datetime.now(timezone.utc)


def cart_fixtures(currency: str = "BDT", *, stock: int = 10, reserved: int = 2):
    user_id = uuid4()
    category = Category(
        id=uuid4(),
        name="Clothing",
        slug="clothing",
        is_active=True,
        sort_order=1,
        created_at=NOW,
        updated_at=NOW,
    )
    seller = SellerProfile(
        id=uuid4(),
        user_id=uuid4(),
        business_name="Textile House Ltd",
        public_name="Textile House",
        application_status="approved",
        reviewed_by_user_id=uuid4(),
        reviewed_at=NOW,
        applied_at=NOW,
        created_at=NOW,
        updated_at=NOW,
    )
    product = Product(
        id=uuid4(),
        seller_id=seller.id,
        category_id=category.id,
        sku="linen-shirt-01",
        slug="linen-shirt",
        name="Linen Shirt",
        description="Woven linen shirt",
        attributes={"material": "linen"},
        unit_price=Decimal("2400.00"),
        currency=currency,
        status="active",
        rating_average=Decimal("0.00"),
        rating_count=0,
        created_at=NOW,
        updated_at=NOW,
    )
    inventory = Inventory(
        product_id=product.id,
        stock_on_hand=stock,
        reserved_quantity=reserved,
        updated_at=NOW,
    )
    cart = Cart(
        id=uuid4(),
        user_id=user_id,
        currency=currency,
        status="active",
        created_at=NOW,
        updated_at=NOW,
    )
    item = CartItem(
        id=uuid4(),
        cart_id=cart.id,
        currency=currency,
        product_id=product.id,
        quantity=2,
        created_at=NOW,
        updated_at=NOW,
    )
    return user_id, cart, item, product, category, seller, inventory


def add_session(cart, product, category, seller, inventory, existing_item=None):
    session = MagicMock()
    session.scalar.side_effect = [product.currency, cart, existing_item]
    insert_result = MagicMock()
    product_result = MagicMock()
    product_result.one_or_none.return_value = (product, category, seller)
    session.execute.side_effect = [insert_result, product_result]
    session.get.return_value = inventory
    return session


class CartRequestTests(unittest.TestCase):
    def test_cart_requests_reject_invalid_quantity_and_client_price_or_currency(self) -> None:
        product_id = uuid4()
        self.assertEqual(CartItemAddRequest(product_id=product_id, quantity=1).quantity, 1)
        for quantity in (0, -1):
            with self.subTest(quantity=quantity), self.assertRaises(ValidationError):
                CartItemQuantityRequest(quantity=quantity)
        with self.assertRaises(ValidationError):
            CartItemAddRequest.model_validate(
                {
                    "product_id": str(product_id),
                    "quantity": 1,
                    "unit_price": "0.01",
                    "currency": "USD",
                }
            )


class CartReadTests(unittest.TestCase):
    def test_totals_use_current_server_prices_and_remain_separate_by_currency(self) -> None:
        user_id, bdt_cart, bdt_item, bdt_product, category, seller, inventory = cart_fixtures()
        _, usd_cart, usd_item, usd_product, _, _, usd_inventory = cart_fixtures(
            "USD", stock=5, reserved=0
        )
        usd_cart.user_id = user_id
        usd_item.cart_id = usd_cart.id
        usd_product.category_id = category.id
        usd_product.seller_id = seller.id
        usd_product.unit_price = Decimal("12.50")
        session = MagicMock()
        cart_result = MagicMock()
        cart_result.all.return_value = [bdt_cart, usd_cart]
        image_result = MagicMock()
        image_result.all.return_value = []
        session.scalars.side_effect = [cart_result, image_result]
        session.execute.return_value.all.return_value = [
            (bdt_item, bdt_product, category, seller, inventory),
            (usd_item, usd_product, category, seller, usd_inventory),
        ]

        result = get_customer_carts(session, user_id)

        self.assertEqual([cart.currency for cart in result.carts], ["BDT", "USD"])
        self.assertEqual([cart.subtotal for cart in result.carts], [Decimal("4800.00"), Decimal("25.00")])
        self.assertEqual([cart.total for cart in result.carts], [Decimal("4800.00"), Decimal("25.00")])
        self.assertEqual(result.carts[0].items[0].unit_price, Decimal("2400.00"))
        self.assertEqual(result.carts[0].items[0].line_total, Decimal("4800.00"))
        self.assertTrue(all(cart.items[0].is_available for cart in result.carts))
        carts_query = session.scalars.call_args_list[0].args[0]
        self.assertIn("carts.user_id", str(carts_query))
        self.assertNotIn("sum", str(carts_query).lower())

    def test_empty_cart_read_does_not_create_a_cart(self) -> None:
        session = MagicMock()
        cart_result = MagicMock()
        cart_result.all.return_value = []
        session.scalars.return_value = cart_result

        self.assertEqual(get_customer_carts(session, uuid4()).carts, [])
        session.execute.assert_not_called()
        session.add.assert_not_called()

    def test_unavailable_existing_item_is_returned_with_zero_sellable_stock(self) -> None:
        user_id, cart, item, product, category, seller, inventory = cart_fixtures(stock=2, reserved=2)
        product.status = "archived"
        session = MagicMock()
        cart_result = MagicMock()
        cart_result.all.return_value = [cart]
        image_result = MagicMock()
        image_result.all.return_value = []
        session.scalars.side_effect = [cart_result, image_result]
        session.execute.return_value.all.return_value = [
            (item, product, category, seller, inventory)
        ]

        result = get_customer_carts(session, user_id)
        result_item = result.carts[0].items[0]
        self.assertFalse(result_item.is_available)
        self.assertEqual(result_item.available_quantity, 0)
        self.assertEqual(result_item.line_total, Decimal("4800.00"))

    def test_cart_read_includes_public_seller_and_configured_product_image_urls(self) -> None:
        user_id, cart, item, product, category, seller, inventory = cart_fixtures()
        image = ProductImage(
            id=uuid4(),
            product_id=product.id,
            storage_key="fashion/linen-shirt.webp",
            alt_text="Linen shirt front",
            sort_order=0,
            is_primary=True,
            created_at=NOW,
        )
        session = MagicMock()
        cart_result = MagicMock()
        cart_result.all.return_value = [cart]
        image_result = MagicMock()
        image_result.all.return_value = [image]
        session.scalars.side_effect = [cart_result, image_result]
        session.execute.return_value.all.return_value = [
            (item, product, category, seller, inventory)
        ]

        result = get_customer_carts(
            session,
            user_id,
            asset_base_url="https://assets.pinkant.example/products",
        )

        read_item = result.carts[0].items[0]
        self.assertEqual(read_item.seller_public_name, "Textile House")
        self.assertEqual(read_item.images[0].image_url, "https://assets.pinkant.example/products/fashion/linen-shirt.webp")
        self.assertEqual(read_item.images[0].alt_text, "Linen shirt front")


class CartMutationTests(unittest.TestCase):
    def test_add_uses_database_currency_price_and_inventory_without_reserving(self) -> None:
        user_id, cart, _, product, category, seller, inventory = cart_fixtures()
        session = add_session(cart, product, category, seller, inventory)

        result = add_cart_item(
            session, user_id, product_id=product.id, quantity=3
        )

        self.assertIs(result, cart)
        created = next(
            call.args[0]
            for call in session.add.call_args_list
            if isinstance(call.args[0], CartItem)
        )
        self.assertEqual(created.currency, "BDT")
        self.assertEqual(created.quantity, 3)
        self.assertEqual(created.cart_id, cart.id)
        self.assertEqual(created.product_id, product.id)
        self.assertEqual(inventory.stock_on_hand, 10)
        self.assertEqual(inventory.reserved_quantity, 2)
        insert_sql = str(
            session.execute.call_args_list[0].args[0].compile(dialect=dialect())
        )
        self.assertIn("ON CONFLICT (user_id, currency) WHERE status = 'active' DO NOTHING", insert_sql)
        product_sql = str(session.execute.call_args_list[1].args[0].compile(dialect=dialect()))
        self.assertIn("FOR UPDATE OF products, categories, seller_profiles", product_sql)
        session.get.assert_called_once_with(Inventory, product.id, with_for_update=True)

    def test_adding_duplicate_product_increments_existing_quantity(self) -> None:
        user_id, cart, existing_item, product, category, seller, inventory = cart_fixtures()
        session = add_session(cart, product, category, seller, inventory, existing_item)

        add_cart_item(session, user_id, product_id=product.id, quantity=3)

        self.assertEqual(existing_item.quantity, 5)
        self.assertFalse(any(isinstance(call.args[0], CartItem) for call in session.add.call_args_list))

    def test_add_rejects_unavailable_product_and_excess_quantity(self) -> None:
        user_id, cart, _, product, category, seller, inventory = cart_fixtures(stock=4, reserved=2)
        session = add_session(cart, product, category, seller, inventory)
        with self.assertRaises(CartQuantityConflictError):
            add_cart_item(session, user_id, product_id=product.id, quantity=3)
        self.assertFalse(any(isinstance(call.args[0], CartItem) for call in session.add.call_args_list))

        product.status = "archived"
        unavailable_session = add_session(cart, product, category, seller, inventory)
        with self.assertRaises(CartProductUnavailableError):
            add_cart_item(unavailable_session, user_id, product_id=product.id, quantity=1)

    def test_missing_inventory_blocks_add(self) -> None:
        user_id, cart, _, product, category, seller, _ = cart_fixtures()
        session = add_session(cart, product, category, seller, inventory=None)
        session.get.return_value = None
        with self.assertRaises(CartProductUnavailableError):
            add_cart_item(session, user_id, product_id=product.id, quantity=1)

    def test_update_is_scoped_to_owner_and_rechecks_inventory(self) -> None:
        user_id, cart, item, product, category, seller, inventory = cart_fixtures(stock=10, reserved=2)
        session = MagicMock()
        session.scalar.side_effect = [cart, item]
        result = MagicMock()
        result.one_or_none.return_value = (product, category, seller)
        session.execute.return_value = result
        session.get.return_value = inventory

        update_cart_item_quantity(session, user_id, item.id, quantity=7)

        self.assertEqual(item.quantity, 7)
        self.assertEqual(inventory.reserved_quantity, 2)
        owned_query = session.scalar.call_args_list[0].args[0]
        self.assertIn("carts.user_id", str(owned_query))
        self.assertIn("cart_items.id", str(owned_query))
        overstocked = MagicMock()
        overstocked.scalar.side_effect = [cart, item]
        overstocked.execute.return_value = result
        overstocked.get.return_value = inventory
        with self.assertRaises(CartQuantityConflictError):
            update_cart_item_quantity(overstocked, user_id, item.id, quantity=9)

    def test_other_user_cannot_update_or_remove_cart_item(self) -> None:
        session = MagicMock()
        session.scalar.return_value = None
        with self.assertRaises(CartResourceNotFoundError):
            update_cart_item_quantity(session, uuid4(), uuid4(), quantity=1)
        with self.assertRaises(CartResourceNotFoundError):
            remove_cart_item(session, uuid4(), uuid4())
        self.assertTrue(all("carts.user_id" in str(call.args[0]) for call in session.scalar.call_args_list))

    def test_remove_deletes_only_the_owned_item_and_clear_is_user_scoped(self) -> None:
        user_id, cart, item, _, _, _, inventory = cart_fixtures()
        session = MagicMock()
        session.scalar.side_effect = [cart, item]
        self.assertIs(remove_cart_item(session, user_id, item.id), cart)
        session.delete.assert_called_once_with(item)
        self.assertEqual(inventory.reserved_quantity, 2)

        session.reset_mock()
        session.scalars.return_value.all.return_value = [cart]
        clear_customer_carts(session, user_id, currency="BDT")
        clear_query = session.scalars.call_args.args[0]
        self.assertIn("carts.user_id", str(clear_query))
        self.assertIn("carts.currency", str(clear_query))
        session.execute.assert_called_once()


class CartRouteTests(unittest.TestCase):
    def test_cart_routes_are_registered_and_require_authentication(self) -> None:
        paths = app.openapi()["paths"]
        expected = {
            "/api/v1/cart": ("get", "delete"),
            "/api/v1/cart/items": ("post",),
            "/api/v1/cart/items/{item_id}": ("patch", "delete"),
        }
        for path, methods in expected.items():
            for method in methods:
                with self.subTest(path=path, method=method):
                    self.assertIn(method, paths[path])
                    self.assertIn("security", paths[path][method])

    def test_customer_role_is_required(self) -> None:
        from app.api.dependencies import require_roles

        user = User(
            id=uuid4(), email="customer@example.com", password_hash="unused",
            display_name="Customer", account_status="active",
        )
        with self.assertRaises(HTTPException) as raised:
            require_roles("customer")(user, ["admin"])
        self.assertEqual(raised.exception.status_code, 403)

    def test_get_cart_delegates_only_authenticated_user_and_currency(self) -> None:
        from unittest.mock import patch

        user = User(
            id=uuid4(), email="customer@example.com", password_hash="unused",
            display_name="Customer", account_status="active",
        )
        session = MagicMock()
        expected = get_customer_carts(session, user.id, currency="USD")
        with patch("app.api.cart.get_customer_carts", return_value=expected) as read:
            response = get_my_carts("USD", user, session)
        self.assertIs(response, expected)
        from app.core.config import get_settings
        read.assert_called_once_with(
            session,
            user.id,
            currency="USD",
            asset_base_url=get_settings().product_asset_base_url,
        )


if __name__ == "__main__":
    unittest.main()
