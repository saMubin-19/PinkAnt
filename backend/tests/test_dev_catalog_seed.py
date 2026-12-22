"""Database-independent safety, preservation, and idempotency tests for the seed."""

from contextlib import redirect_stdout
from io import StringIO
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from pydantic import SecretStr

from app.core.config import Settings
from app.models.catalog import Category, Inventory
from app.models.identity import SellerProfile
from scripts.seed_dev_catalog import (
    EXPECTED_TOTAL_PRODUCTS,
    REQUIRED_EXISTING_PRODUCTS,
    SeedConflictError,
    SeedSafetyError,
    build_product_seeds,
    main,
    seed_active_products,
    validate_development_target,
)


def sample_categories() -> list[Category]:
    labels = (
        ("Fashion", "fashion"),
        ("Electronics", "electronics"),
        ("Home & Living", "home-living"),
        ("Beauty & Personal Care", "beauty-personal-care"),
        ("Sports & Outdoors", "sports-outdoors"),
    )
    return [
        Category(id=uuid4(), name=name, slug=slug, is_active=True, sort_order=index)
        for index, (name, slug) in enumerate(labels)
    ]


def approved_seller() -> SellerProfile:
    return SellerProfile(
        id=uuid4(),
        user_id=uuid4(),
        business_name="PinkAnt Development Seller",
        public_name="PinkAnt Development Seller",
        application_status="approved",
    )


def current_six_products(categories: list[Category], seller: SellerProfile) -> list[SimpleNamespace]:
    seeds = build_product_seeds(categories)
    existing: list[SimpleNamespace] = []
    for index, seed in enumerate(item for item in seeds if item.required_existing):
        name = seed.request.name
        if name == "Classic Cotton Oversized T-Shirt":
            stored_name = name
        elif index < 5:
            stored_name = f"{name} — {seed.category.name}"
        else:
            stored_name = name
        existing.append(
            SimpleNamespace(
                id=uuid4(),
                sku=f"legacy-{index}",
                name=stored_name,
                seller_id=seller.id,
                category_id=seed.category.id,
                status="active",
            )
        )
    return existing


class DevelopmentTargetTests(unittest.TestCase):
    def make_settings(self, environment: str, url: str) -> Settings:
        return Settings(_env_file=None, environment=environment, database_url=SecretStr(url))

    def test_accepts_development_target_only_on_loopback_and_exact_database(self) -> None:
        settings = self.make_settings(
            "development",
            "postgresql+psycopg://seed-user:seed-password@localhost:5432/eCommerce_UIU",
        )
        validate_development_target(settings)

    def test_rejects_production_environment(self) -> None:
        settings = self.make_settings(
            "production",
            "postgresql+psycopg://seed-user:seed-password@localhost:5432/eCommerce_UIU",
        )
        with self.assertRaisesRegex(SeedSafetyError, "PINKANT_ENVIRONMENT=development"):
            validate_development_target(settings)

    def test_rejects_remote_database_host(self) -> None:
        settings = self.make_settings(
            "development",
            "postgresql+psycopg://seed-user:seed-password@db.example.test:5432/eCommerce_UIU",
        )
        with self.assertRaisesRegex(SeedSafetyError, "non-loopback"):
            validate_development_target(settings)

    def test_rejects_unexpected_database_name_without_exposing_credentials(self) -> None:
        settings = self.make_settings(
            "development",
            "postgresql+psycopg://seed-user:secret-value@localhost:5432/customer_data",
        )
        with self.assertRaises(SeedSafetyError) as caught:
            validate_development_target(settings)
        self.assertIn("customer_data", str(caught.exception))
        self.assertNotIn("secret-value", str(caught.exception))

    def test_requires_explicit_apply_before_loading_settings_or_database(self) -> None:
        output = StringIO()
        with patch("scripts.seed_dev_catalog.run_seed") as run_seed, redirect_stdout(output):
            result = main([])
        self.assertEqual(result, 2)
        self.assertIn("No changes made", output.getvalue())
        run_seed.assert_not_called()


class SeedCatalogTests(unittest.TestCase):
    def test_builds_40_exact_names_with_eight_products_per_category(self) -> None:
        seeds = build_product_seeds(sample_categories())
        self.assertEqual(len(seeds), EXPECTED_TOTAL_PRODUCTS)
        self.assertEqual(len({seed.request.name for seed in seeds}), 40)
        self.assertEqual(
            {seed.category.name: sum(item.category.id == seed.category.id for item in seeds) for seed in seeds},
            {
                "Fashion": 8,
                "Electronics": 8,
                "Home & Living": 8,
                "Beauty & Personal Care": 8,
                "Sports & Outdoors": 8,
            },
        )
        self.assertEqual({seed.request.currency for seed in seeds}, {"BDT", "USD"})
        self.assertEqual(len({seed.request.sku for seed in seeds}), 40)
        self.assertTrue(all(seed.request.unit_price > 0 for seed in seeds))
        self.assertTrue(all(seed.request.stock_on_hand > 0 for seed in seeds))
        self.assertTrue(all(seed.request.attributes for seed in seeds))
        self.assertEqual({seed.request.name for seed in seeds if seed.required_existing}, set(REQUIRED_EXISTING_PRODUCTS))

    def test_rejects_category_count_or_category_mapping_mismatch(self) -> None:
        with self.assertRaisesRegex(SeedSafetyError, "exactly 5 active categories"):
            build_product_seeds(sample_categories()[:4])
        categories = sample_categories()
        categories[-1].name = "Toys"
        categories[-1].slug = "toys"
        with self.assertRaisesRegex(SeedSafetyError, "does not map"):
            build_product_seeds(categories)

    def test_adds_only_34_missing_items_publishes_them_and_preserves_existing_ids(self) -> None:
        categories = sample_categories()
        seller = approved_seller()
        rows = current_six_products(categories, seller)
        original_ids = {row.name: row.id for row in rows}
        session = Mock()
        session.scalars.return_value.all.side_effect = lambda: list(rows)
        session.get.return_value = object()
        created_rows: dict[object, SimpleNamespace] = {}

        def create(_session: object, owner: SellerProfile, request: object) -> SimpleNamespace:
            product_id = uuid4()
            row = SimpleNamespace(
                id=product_id,
                sku=request.sku,
                name=request.name,
                seller_id=owner.id,
                category_id=request.category_id,
                status="draft",
            )
            rows.append(row)
            created_rows[product_id] = row
            return SimpleNamespace(id=product_id)

        def publish(_session: object, _seller_id: object, product_id: object, status: str) -> None:
            created_rows[product_id].status = status

        with (
            patch("scripts.seed_dev_catalog.create_seller_product", side_effect=create) as create_mock,
            patch("scripts.seed_dev_catalog.update_seller_product_status", side_effect=publish) as publish_mock,
        ):
            summary = seed_active_products(session, seller, categories)

        self.assertEqual(len(summary.created), 34)
        self.assertEqual(len(summary.already_present), 6)
        self.assertEqual(summary.active_per_category, tuple((category.name, 8) for category in categories))
        self.assertEqual(create_mock.call_count, 34)
        self.assertEqual(publish_mock.call_count, 34)
        self.assertTrue(all(call.args[3] == "active" for call in publish_mock.call_args_list))
        self.assertTrue(all(call.args[2].stock_on_hand > 0 for call in create_mock.call_args_list))
        self.assertTrue(all(row.status == "active" for row in rows))
        self.assertEqual({row.name: row.id for row in rows if row.name in original_ids}, original_ids)
        self.assertEqual(len(rows), 40)

    def test_successful_rerun_is_idempotent(self) -> None:
        categories = sample_categories()
        seller = approved_seller()
        rows = current_six_products(categories, seller)
        session = Mock()
        session.scalars.return_value.all.side_effect = lambda: list(rows)
        session.get.return_value = object()
        created_rows: dict[object, SimpleNamespace] = {}

        def create(_session: object, owner: SellerProfile, request: object) -> SimpleNamespace:
            product_id = uuid4()
            row = SimpleNamespace(
                id=product_id,
                sku=request.sku,
                name=request.name,
                seller_id=owner.id,
                category_id=request.category_id,
                status="draft",
            )
            rows.append(row)
            created_rows[product_id] = row
            return SimpleNamespace(id=product_id)

        def publish(_session: object, _seller_id: object, product_id: object, status: str) -> None:
            created_rows[product_id].status = status

        with patch("scripts.seed_dev_catalog.create_seller_product", side_effect=create) as create_mock, patch(
            "scripts.seed_dev_catalog.update_seller_product_status", side_effect=publish
        ) as publish_mock:
            first = seed_active_products(session, seller, categories)
            first_create_count = create_mock.call_count
            second = seed_active_products(session, seller, categories)

        self.assertEqual(first_create_count, 34)
        self.assertEqual(second.created, ())
        self.assertEqual(len(second.already_present), 40)
        self.assertEqual(second.active_per_category, tuple((category.name, 8) for category in categories))
        self.assertEqual(create_mock.call_count, 34)
        self.assertEqual(publish_mock.call_count, 34)
        self.assertEqual(len(rows), 40)

    def test_missing_required_existing_product_aborts_before_any_create(self) -> None:
        categories = sample_categories()
        seller = approved_seller()
        rows = current_six_products(categories, seller)
        rows.pop()
        session = Mock()
        session.scalars.return_value.all.return_value = rows
        with patch("scripts.seed_dev_catalog.create_seller_product") as create:
            with self.assertRaisesRegex(SeedConflictError, "Expected existing published"):
                seed_active_products(session, seller, categories)
        create.assert_not_called()

    def test_active_products_outside_requested_catalog_abort_without_archiving_or_creating(self) -> None:
        categories = sample_categories()
        seller = approved_seller()
        rows = current_six_products(categories, seller)
        rows.append(
            SimpleNamespace(
                id=uuid4(), sku="unrelated", name="Unrelated active item", seller_id=seller.id,
                category_id=categories[0].id, status="active",
            )
        )
        session = Mock()
        session.scalars.return_value.all.return_value = rows
        with patch("scripts.seed_dev_catalog.create_seller_product") as create, patch(
            "scripts.seed_dev_catalog.update_seller_product_status"
        ) as publish:
            with self.assertRaisesRegex(SeedConflictError, "outside the requested"):
                seed_active_products(session, seller, categories)
        create.assert_not_called()
        publish.assert_not_called()

    def test_existing_nonactive_target_is_not_replaced_or_modified(self) -> None:
        categories = sample_categories()
        seller = approved_seller()
        rows = current_six_products(categories, seller)
        target = build_product_seeds(categories)[6]
        rows.append(
            SimpleNamespace(
                id=uuid4(), sku="legacy-draft", name=target.request.name, seller_id=seller.id,
                category_id=target.category.id, status="draft",
            )
        )
        session = Mock()
        session.scalars.return_value.all.return_value = rows
        with patch("scripts.seed_dev_catalog.create_seller_product") as create:
            with self.assertRaisesRegex(SeedConflictError, "exists but is not active"):
                seed_active_products(session, seller, categories)
        create.assert_not_called()

    def test_conflicting_seed_sku_aborts_without_creating_products(self) -> None:
        categories = sample_categories()
        seller = approved_seller()
        seeds = build_product_seeds(categories)
        rows = current_six_products(categories, seller)
        conflict = seeds[6]
        rows.append(
            SimpleNamespace(
                id=uuid4(), sku=conflict.request.sku, name="Different item", seller_id=seller.id,
                category_id=conflict.category.id, status="active",
            )
        )
        session = Mock()
        session.scalars.return_value.all.return_value = rows
        with patch("scripts.seed_dev_catalog.create_seller_product") as create:
            with self.assertRaisesRegex(SeedConflictError, "different product"):
                seed_active_products(session, seller, categories)
        create.assert_not_called()

    def test_existing_products_are_checked_for_inventory_but_not_updated(self) -> None:
        categories = sample_categories()
        seller = approved_seller()
        rows = current_six_products(categories, seller)
        session = Mock()
        session.scalars.return_value.all.return_value = rows
        session.get.return_value = object()
        with patch("scripts.seed_dev_catalog.create_seller_product") as create, patch(
            "scripts.seed_dev_catalog.update_seller_product_status"
        ) as publish:
            summary = seed_active_products(session, seller, categories)
        self.assertEqual(len(summary.already_present), 6)
        self.assertEqual(len(summary.created), 34)
        self.assertEqual(session.get.call_count, 6)
        self.assertTrue(all(call.args[0] is Inventory for call in session.get.call_args_list))
        self.assertEqual(create.call_count, 34)
        self.assertEqual(publish.call_count, 34)


if __name__ == "__main__":
    unittest.main()
