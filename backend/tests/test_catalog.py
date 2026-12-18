"""Database-independent tests for public catalog and seller product services."""

from datetime import datetime, timezone
from decimal import Decimal
import unittest
from uuid import uuid4
from unittest.mock import MagicMock, patch

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.dialects.postgresql import dialect
from sqlalchemy.exc import IntegrityError

from app.api.catalog import get_product, get_products
from app.api.seller_products import delete_my_product, get_my_product
from app.core.config import Settings
from app.main import app
from app.models.catalog import Category, Inventory, Product, ProductImage
from app.models.identity import SellerProfile
from app.schemas.catalog import (
    ProductCreateRequest,
    ProductImageCreateRequest,
    ProductImageUpdateRequest,
    ProductStatusUpdateRequest,
    ProductUpdateRequest,
)
from app.services.catalog import (
    CatalogNotFoundError,
    CatalogValidationError,
    get_active_category,
    get_public_product,
    list_active_categories,
    list_public_products,
    product_image_url,
)
from app.services.products import (
    CatalogIntegrityError,
    ProductConflictError,
    ProductNotFoundError,
    ProductValidationError,
    create_seller_product,
    create_seller_product_image,
    delete_seller_product_image,
    get_seller_product,
    list_seller_products,
    update_seller_inventory,
    update_seller_product,
    update_seller_product_image,
    update_seller_product_status,
)

NOW = datetime.now(timezone.utc)


def catalog_fixtures():
    category = Category(
        id=uuid4(),
        name="Clothing",
        slug="clothing",
        description="Clothing and apparel",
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
        description="A lightweight woven shirt.",
        attributes={"material": "linen"},
        unit_price=Decimal("2400.00"),
        currency="BDT",
        status="active",
        rating_average=Decimal("4.80"),
        rating_count=12,
        created_at=NOW,
        updated_at=NOW,
    )
    inventory = Inventory(
        product_id=product.id,
        stock_on_hand=10,
        reserved_quantity=3,
        updated_at=NOW,
    )
    image = ProductImage(
        id=uuid4(),
        product_id=product.id,
        storage_key="seller-assets/linen-shirt.webp",
        alt_text="Blue linen shirt on a hanger",
        sort_order=0,
        is_primary=True,
        created_at=NOW,
    )
    return category, seller, product, inventory, image


def product_create_payload(category_id):
    return ProductCreateRequest(
        category_id=category_id,
        sku="Linen-Shirt-01",
        slug="Linen-Shirt",
        name=" Linen Shirt ",
        description="A lightweight woven shirt.",
        attributes={"material": "linen"},
        unit_price=Decimal("2400.00"),
        currency="BDT",
        stock_on_hand=12,
    )


class PublicCatalogTests(unittest.TestCase):
    def test_category_listing_and_retrieval_return_active_category_fields(self) -> None:
        category, _, _, _, _ = catalog_fixtures()
        session = MagicMock()
        session.scalars.return_value.all.return_value = [category]
        listed = list_active_categories(session)
        self.assertEqual(len(listed), 1)
        self.assertEqual(listed[0].slug, "clothing")
        self.assertFalse(hasattr(listed[0], "is_active"))

        session.scalar.return_value = category
        retrieved = get_active_category(session, category.id)
        self.assertEqual(retrieved.id, category.id)
        sql = str(session.scalar.call_args.args[0].compile(dialect=dialect()))
        self.assertIn("categories.is_active IS true", sql)

    def test_inactive_or_missing_category_is_404(self) -> None:
        session = MagicMock()
        session.scalar.return_value = None
        with self.assertRaises(CatalogNotFoundError):
            get_active_category(session, uuid4())

    def test_public_product_detail_returns_availability_and_safe_images(self) -> None:
        category, seller, product, inventory, image = catalog_fixtures()
        session = MagicMock()
        session.execute.return_value.one_or_none.return_value = (
            product,
            category,
            seller,
            inventory,
        )
        session.scalars.return_value.all.return_value = [image]

        response = get_public_product(
            session,
            product.id,
            asset_base_url="https://cdn.example.test/catalog",
        )

        self.assertEqual(response.available_quantity, 7)
        self.assertTrue(response.in_stock)
        self.assertEqual(response.seller_public_name, "Textile House")
        self.assertEqual(
            response.images[0].image_url,
            "https://cdn.example.test/catalog/seller-assets/linen-shirt.webp",
        )
        fields = set(response.model_dump())
        self.assertNotIn("seller_id", fields)
        self.assertNotIn("seller_email", fields)
        self.assertNotIn("storage_key", response.images[0].model_dump())

    def test_public_product_detail_hides_nonpublished_products(self) -> None:
        session = MagicMock()
        session.execute.return_value.one_or_none.return_value = None
        with self.assertRaises(CatalogNotFoundError):
            get_public_product(session, uuid4())
        sql = str(session.execute.call_args.args[0].compile(dialect=dialect()))
        self.assertIn("products.status", sql)
        self.assertIn("categories.is_active", sql)
        self.assertIn("seller_profiles.application_status", sql)
        self.assertIn("JOIN inventory", sql)

    def test_search_filters_sorting_and_pagination_use_one_batched_page_query(self) -> None:
        category, seller, product, inventory, image = catalog_fixtures()
        session = MagicMock()
        session.scalar.return_value = 31
        session.execute.return_value.all.return_value = [
            (product, category, seller, inventory)
        ]
        session.scalars.return_value.all.return_value = [image]

        page = list_public_products(
            session,
            query="linen shirt",
            category_id=category.id,
            currency="BDT",
            min_price=Decimal("100.00"),
            max_price=Decimal("5000.00"),
            min_rating=Decimal("4.00"),
            sort="relevance",
            page=2,
            page_size=10,
            asset_base_url=None,
        )

        self.assertEqual((page.total, page.page, page.page_size), (31, 2, 10))
        self.assertEqual(page.items[0].images[0].image_url, None)
        self.assertEqual(session.scalar.call_count, 1)
        self.assertEqual(session.execute.call_count, 1)
        self.assertEqual(session.scalars.call_count, 1)
        statement = session.execute.call_args.args[0]
        compiled = statement.compile(dialect=dialect())
        sql = str(compiled)
        self.assertIn("plainto_tsquery('simple'::regconfig", sql)
        self.assertIn("products.search_document @@", sql)
        self.assertIn("products.unit_price >=", sql)
        self.assertIn("products.unit_price <=", sql)
        self.assertIn("products.rating_average >=", sql)
        self.assertIn("LIMIT", sql)
        self.assertIn("OFFSET", sql)
        self.assertIn("linen shirt", list(compiled.params.values()))

    def test_price_filter_or_sort_requires_currency_without_conversion(self) -> None:
        session = MagicMock()
        with self.assertRaisesRegex(CatalogValidationError, "Select BDT or USD"):
            list_public_products(
                session,
                min_price=Decimal("100.00"),
            )
        with self.assertRaisesRegex(CatalogValidationError, "Select BDT or USD"):
            list_public_products(session, sort="price_asc")
        with self.assertRaisesRegex(CatalogValidationError, "search query"):
            list_public_products(session, sort="relevance")
        session.scalar.assert_not_called()

    def test_invalid_filter_bounds_and_pagination_are_rejected(self) -> None:
        session = MagicMock()
        invalid_cases = [
            {"min_price": Decimal("500"), "max_price": Decimal("100"), "currency": "BDT"},
            {"min_rating": Decimal("5.01")},
            {"currency": "EUR"},
            {"page": 0},
            {"page_size": 101},
        ]
        for filters in invalid_cases:
            with self.subTest(filters=filters), self.assertRaises(CatalogValidationError):
                list_public_products(session, **filters)

    def test_public_product_route_maps_missing_products_to_404(self) -> None:
        with patch(
            "app.api.catalog.get_public_product",
            side_effect=CatalogNotFoundError("Product was not found."),
        ):
            with self.assertRaises(HTTPException) as raised:
                get_product(uuid4(), MagicMock())
        self.assertEqual(raised.exception.status_code, 404)

    def test_catalog_filter_route_maps_currency_rule_to_422(self) -> None:
        with patch("app.api.catalog.get_settings") as settings:
            settings.return_value.product_asset_base_url = None
            with self.assertRaises(HTTPException) as raised:
                get_products(
                    None,
                    None,
                    None,
                    Decimal("100.00"),
                    None,
                    None,
                    "newest",
                    1,
                    24,
                    MagicMock(),
                )
        self.assertEqual(raised.exception.status_code, 422)


class SellerProductTests(unittest.TestCase):
    def test_product_request_validates_currency_price_stock_and_protected_fields(self) -> None:
        category, seller, _, _, _ = catalog_fixtures()
        request = product_create_payload(category.id)
        self.assertEqual(request.sku, "linen-shirt-01")
        self.assertEqual(request.slug, "linen-shirt")
        self.assertEqual(request.currency, "BDT")
        self.assertNotIn("seller_id", request.model_dump())
        with self.assertRaises(ValidationError):
            ProductCreateRequest.model_validate(
                {**request.model_dump(), "currency": "EUR"}
            )
        with self.assertRaises(ValidationError):
            ProductCreateRequest.model_validate(
                {**request.model_dump(), "unit_price": "0.00"}
            )
        with self.assertRaises(ValidationError):
            ProductCreateRequest.model_validate(
                {**request.model_dump(), "stock_on_hand": -1}
            )
        with self.assertRaises(ValidationError):
            ProductCreateRequest.model_validate(
                {**request.model_dump(), "seller_id": str(seller.id)}
            )

    def test_product_update_cannot_change_currency_seller_or_status(self) -> None:
        for protected in (
            {"seller_id": str(uuid4())},
            {"currency": "USD"},
            {"status": "active"},
            {},
        ):
            with self.subTest(protected=protected), self.assertRaises(ValidationError):
                ProductUpdateRequest.model_validate(protected)
        self.assertEqual(
            ProductStatusUpdateRequest(status="active").status,
            "active",
        )

    def test_attributes_are_limited_to_finite_json(self) -> None:
        category, _, _, _, _ = catalog_fixtures()
        valid = product_create_payload(category.id)
        self.assertEqual(valid.attributes, {"material": "linen"})
        with self.assertRaises(ValidationError):
            ProductCreateRequest.model_validate(
                {
                    **valid.model_dump(),
                    "attributes": {"bad": float("nan")},
                }
            )

    def test_product_create_adds_product_and_inventory_in_one_transaction(self) -> None:
        category, seller, _, _, _ = catalog_fixtures()
        session = MagicMock()
        session.get.return_value = category
        with patch("app.services.products._seller_product_read", return_value="created"):
            result = create_seller_product(session, seller, product_create_payload(category.id))

        self.assertEqual(result, "created")
        objects = [call.args[0] for call in session.add.call_args_list]
        product = next(item for item in objects if isinstance(item, Product))
        inventory = next(item for item in objects if isinstance(item, Inventory))
        self.assertEqual(product.seller_id, seller.id)
        self.assertEqual(product.status, "draft")
        self.assertEqual(product.currency, "BDT")
        self.assertEqual(inventory.product_id, product.id)
        self.assertEqual(inventory.stock_on_hand, 12)
        self.assertEqual(inventory.reserved_quantity, 0)
        self.assertEqual(session.flush.call_count, 2)

    def test_product_create_rolls_back_when_inventory_insert_fails(self) -> None:
        category, seller, _, _, _ = catalog_fixtures()
        session = MagicMock()
        session.get.return_value = category
        session.flush.side_effect = [None, IntegrityError("insert", {}, RuntimeError("failed"))]

        with self.assertRaises(ProductConflictError):
            create_seller_product(session, seller, product_create_payload(category.id))
        self.assertEqual(session.add.call_count, 2)
        session.rollback.assert_called_once_with()

    def test_product_create_rejects_inactive_category(self) -> None:
        category, seller, _, _, _ = catalog_fixtures()
        category.is_active = False
        session = MagicMock()
        session.get.return_value = category
        with self.assertRaises(ProductValidationError):
            create_seller_product(session, seller, product_create_payload(category.id))
        session.add.assert_not_called()

    def test_product_ownership_query_is_scoped_and_other_seller_gets_404(self) -> None:
        _, _, product, _, _ = catalog_fixtures()
        session = MagicMock()
        session.scalar.return_value = None
        with self.assertRaises(ProductNotFoundError):
            get_seller_product(session, uuid4(), product.id)
        sql = str(session.scalar.call_args.args[0].compile(dialect=dialect()))
        self.assertIn("products.seller_id", sql)
        session.get.assert_not_called()

    def test_seller_product_update_changes_allowed_fields_only(self) -> None:
        category, seller, product, inventory, _ = catalog_fixtures()
        session = MagicMock()
        session.scalar.return_value = product
        session.get.side_effect = [category, inventory]
        session.scalars.return_value.all.return_value = []

        updated = update_seller_product(
            session,
            seller.id,
            product.id,
            {"name": "Updated linen shirt", "unit_price": Decimal("2500.00")},
        )

        self.assertEqual(updated.name, "Updated linen shirt")
        self.assertEqual(updated.unit_price, Decimal("2500.00"))
        self.assertEqual(updated.currency, "BDT")
        self.assertEqual(updated.id, product.id)
        session.flush.assert_called_once_with()

    def test_seller_product_service_rejects_protected_update_fields(self) -> None:
        category, seller, product, inventory, _ = catalog_fixtures()
        session = MagicMock()
        session.scalar.return_value = product
        session.get.side_effect = [category, inventory]
        with self.assertRaises(ProductValidationError):
            update_seller_product(
                session,
                seller.id,
                product.id,
                {"seller_id": uuid4()},
            )
        session.flush.assert_not_called()

    def test_seller_product_list_returns_inventory_and_checks_inventory_presence(self) -> None:
        category, seller, product, inventory, image = catalog_fixtures()
        session = MagicMock()
        session.scalar.return_value = 1
        session.execute.return_value.all.return_value = [(product, category, inventory)]
        session.scalars.return_value.all.return_value = [image]

        page = list_seller_products(session, seller.id, page=1, page_size=10)
        self.assertEqual(page.items[0].available_quantity, 7)
        self.assertEqual(page.items[0].images[0].storage_key, image.storage_key)
        statement = session.execute.call_args.args[0]
        sql = str(statement.compile(dialect=dialect()))
        self.assertIn("products.seller_id", sql)
        self.assertIn("inventory.product_id", sql)

        session.execute.return_value.all.return_value = [(product, category, None)]
        with self.assertRaises(CatalogIntegrityError):
            list_seller_products(session, seller.id)

    def test_stock_cannot_be_lowered_below_reserved_quantity(self) -> None:
        _, seller, product, inventory, _ = catalog_fixtures()
        session = MagicMock()
        session.scalar.return_value = product
        session.get.return_value = inventory
        with self.assertRaisesRegex(ProductConflictError, "reserved quantity"):
            update_seller_inventory(session, seller.id, product.id, 2)
        session.flush.assert_not_called()

    def test_stock_update_returns_available_quantity(self) -> None:
        _, seller, product, inventory, _ = catalog_fixtures()
        session = MagicMock()
        session.scalar.return_value = product
        session.get.return_value = inventory
        result = update_seller_inventory(session, seller.id, product.id, 8)
        self.assertEqual(result.available_quantity, 5)
        self.assertEqual(inventory.stock_on_hand, 8)
        session.get.assert_called_once_with(Inventory, product.id, with_for_update=True)

    def test_archived_products_cannot_be_republished(self) -> None:
        _, seller, product, _, _ = catalog_fixtures()
        product.status = "archived"
        session = MagicMock()
        session.scalar.return_value = product
        with self.assertRaisesRegex(ProductConflictError, "cannot be republished"):
            update_seller_product_status(session, seller.id, product.id, "active")
        session.get.assert_not_called()

    def test_product_can_be_published_only_in_an_active_category(self) -> None:
        category, seller, product, inventory, _ = catalog_fixtures()
        category.is_active = False
        session = MagicMock()
        session.scalar.return_value = product
        session.get.side_effect = [category, inventory]
        with self.assertRaisesRegex(ProductValidationError, "active category"):
            update_seller_product_status(session, seller.id, product.id, "active")
        session.flush.assert_not_called()

    def test_seller_image_request_rejects_external_urls_and_path_traversal(self) -> None:
        for storage_key in (
            "https://attacker.example/file.png",
            "../private/file.png",
            "/absolute/path.png",
        ):
            with self.subTest(storage_key=storage_key), self.assertRaises(ValidationError):
                ProductImageCreateRequest(
                    storage_key=storage_key,
                    alt_text="Product image",
                )
        valid = ProductImageCreateRequest(
            storage_key="seller-a/products/item-1.webp",
            alt_text=" Product on a table ",
            is_primary=True,
        )
        self.assertEqual(valid.alt_text, "Product on a table")
        self.assertTrue(valid.is_primary)
        with self.assertRaises(ValidationError):
            ProductImageUpdateRequest.model_validate({})

    def test_primary_image_creation_clears_old_primary_and_uses_next_order(self) -> None:
        _, seller, product, _, _ = catalog_fixtures()
        session = MagicMock()
        session.scalar.side_effect = [product, 2]
        payload = ProductImageCreateRequest(
            storage_key="seller-assets/new-image.webp",
            alt_text="New primary product image",
            is_primary=True,
        )

        created = create_seller_product_image(session, seller.id, product.id, payload)

        self.assertEqual(created.sort_order, 3)
        self.assertTrue(created.is_primary)
        new_image = session.add.call_args.args[0]
        self.assertIsInstance(new_image, ProductImage)
        self.assertTrue(new_image.is_primary)
        session.execute.assert_called_once()

    def test_primary_image_update_and_deletion_are_scoped_to_owned_product(self) -> None:
        _, seller, product, _, image = catalog_fixtures()
        session = MagicMock()
        session.scalar.side_effect = [product, image]

        updated = update_seller_product_image(
            session,
            seller.id,
            product.id,
            image.id,
            {"is_primary": True},
        )
        self.assertTrue(updated.is_primary)
        session.execute.assert_called_once()
        image_query = session.scalar.call_args_list[1].args[0]
        image_sql = str(image_query.compile(dialect=dialect()))
        self.assertIn("product_images.product_id", image_sql)
        self.assertIn("product_images.id", image_sql)

        session.reset_mock()
        session.scalar.side_effect = [product, image]
        delete_seller_product_image(session, seller.id, product.id, image.id)
        session.delete.assert_called_once_with(image)
        session.flush.assert_called_once_with()

    def test_image_url_uses_trusted_base_and_encodes_object_key(self) -> None:
        self.assertEqual(
            product_image_url("seller/image one.webp", "https://cdn.example.test/assets/"),
            "https://cdn.example.test/assets/seller/image%20one.webp",
        )
        self.assertIsNone(product_image_url("seller/image.webp", None))

    def test_asset_base_url_rejects_credentials_and_insecure_production_http(self) -> None:
        with self.assertRaises(ValidationError):
            Settings(
                _env_file=None,
                product_asset_base_url="https://user:pass@cdn.example.test/assets",
            )
        with self.assertRaises(ValidationError):
            Settings(
                _env_file=None,
                environment="production",
                product_asset_base_url="http://cdn.example.test/assets",
            )

    def test_catalog_and_seller_routes_are_registered_and_protected(self) -> None:
        paths = app.openapi()["paths"]
        self.assertIn("get", paths["/api/v1/categories"])
        self.assertIn("get", paths["/api/v1/categories/{category_id}"])
        self.assertIn("get", paths["/api/v1/products"])
        self.assertIn("get", paths["/api/v1/products/{product_id}"])
        self.assertIn("post", paths["/api/v1/seller/products"])
        self.assertIn("delete", paths["/api/v1/seller/products/{product_id}"])
        self.assertIn("patch", paths["/api/v1/seller/products/{product_id}/inventory"])
        protected = paths["/api/v1/seller/products"]["post"]
        self.assertIn("security", protected)

    def test_seller_route_maps_other_sellers_product_to_404(self) -> None:
        seller = catalog_fixtures()[1]
        with patch(
            "app.api.seller_products.get_seller_product",
            side_effect=ProductNotFoundError("Product was not found."),
        ):
            with self.assertRaises(HTTPException) as raised:
                get_my_product(uuid4(), seller, MagicMock())
        self.assertEqual(raised.exception.status_code, 404)

    def test_product_delete_archives_instead_of_removing_history(self) -> None:
        seller = catalog_fixtures()[1]
        product_id = uuid4()
        with patch("app.api.seller_products.update_seller_product_status") as update_status:
            response = delete_my_product(product_id, seller, MagicMock())
        self.assertEqual(response.status_code, 204)
        self.assertEqual(update_status.call_args.args[1:4], (seller.id, product_id, "archived"))


if __name__ == "__main__":
    unittest.main()
