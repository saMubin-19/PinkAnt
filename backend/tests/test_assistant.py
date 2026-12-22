"""Database-independent tests for rule-based Smart Shopping Assistant behavior."""

from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch
from uuid import uuid4

from pydantic import ValidationError
from sqlalchemy.dialects.postgresql import dialect

from app.main import app
from app.schemas.assistant import (
    AlternativeRequest,
    ProductComparisonRequest,
    RecommendationRequest,
)
from app.schemas.catalog import CatalogProductPage, CatalogProductRead, CategorySummary
from app.services.assistant import (
    AssistantValidationError,
    compare_products,
    recommend_alternatives,
    recommend_products,
)
from app.services.catalog import list_public_products

NOW = datetime.now(timezone.utc)


def catalog_product(
    *,
    product_id=None,
    category_id=None,
    category_name="Home",
    currency="BDT",
    price="100.00",
    rating="4.50",
    rating_count=10,
    available=5,
    seller_name="Public Shop",
):
    category_id = category_id or uuid4()
    return CatalogProductRead(
        id=product_id or uuid4(),
        name="Product",
        description="Catalog description",
        attributes={"color": "rose"},
        unit_price=Decimal(price),
        currency=currency,
        rating_average=Decimal(rating),
        rating_count=rating_count,
        available_quantity=available,
        in_stock=available > 0,
        category=CategorySummary(id=category_id, name=category_name, slug="home"),
        seller_public_name=seller_name,
        created_at=NOW,
        images=[],
    )


def page(*products):
    return CatalogProductPage(items=list(products), total=len(products), page=1, page_size=100)


class AssistantRequestTests(unittest.TestCase):
    def test_recommendation_request_validates_budget_currency_categories_and_limit(self) -> None:
        category_id = uuid4()
        request = RecommendationRequest(
            budget="100.00", currency="USD", category_ids=[category_id], limit=3
        )
        self.assertEqual(request.budget, Decimal("100.00"))
        self.assertEqual(request.currency, "USD")
        with self.assertRaises(ValidationError):
            RecommendationRequest(budget="-1", currency="BDT")
        with self.assertRaises(ValidationError):
            RecommendationRequest(budget="10", currency="EUR")
        with self.assertRaises(ValidationError):
            RecommendationRequest(
                budget="10", currency="BDT", category_ids=[category_id, category_id]
            )

    def test_comparison_rejects_duplicate_or_out_of_range_product_ids(self) -> None:
        product_id = uuid4()
        with self.assertRaises(ValidationError):
            ProductComparisonRequest(product_ids=[product_id, product_id])
        with self.assertRaises(ValidationError):
            ProductComparisonRequest(product_ids=[product_id])
        with self.assertRaises(ValidationError):
            ProductComparisonRequest(product_ids=[uuid4() for _ in range(6)])

    def test_alternative_request_validates_tolerance_and_limit(self) -> None:
        request = AlternativeRequest(product_id=uuid4(), price_tolerance_percent=40, limit=7)
        self.assertEqual(request.price_tolerance_percent, 40)
        with self.assertRaises(ValidationError):
            AlternativeRequest(product_id=uuid4(), price_tolerance_percent=101)


class RecommendationTests(unittest.TestCase):
    def test_budget_currency_category_stock_and_rating_filters_are_passed_to_catalog(self) -> None:
        category_id = uuid4()
        good = catalog_product(category_id=category_id, price="80", currency="USD", available=2)
        over_budget = catalog_product(category_id=category_id, price="120", currency="USD")
        unavailable = catalog_product(category_id=category_id, price="50", currency="USD", available=0)
        wrong_currency = catalog_product(category_id=category_id, price="20", currency="BDT")
        request = RecommendationRequest(
            budget="100", currency="USD", category_ids=[category_id],
            min_rating="4.00", sort_by="price", limit=5,
        )
        with patch(
            "app.services.assistant._catalog_page",
            return_value=page(good, over_budget, unavailable, wrong_currency),
        ) as get_page:
            result = recommend_products(MagicMock(), request)

        self.assertEqual([item.product.id for item in result.items], [good.id])
        self.assertEqual(result.currency, "USD")
        self.assertEqual(result.budget, Decimal("100"))
        get_page.assert_called_once_with(
            unittest.mock.ANY,
            currency="USD",
            category_ids=[category_id],
            max_price=Decimal("100"),
            min_rating=Decimal("4.00"),
            sort="price_asc",
        )

    def test_recommendations_explain_only_factual_budget_category_rating_and_stock(self) -> None:
        category_id = uuid4()
        product = catalog_product(
            category_id=category_id, category_name="Kitchen", price="75.00",
            rating="4.80", rating_count=12, available=3,
        )
        request = RecommendationRequest(
            budget="100.00", currency="BDT", category_ids=[category_id], min_rating="4.50"
        )
        with patch("app.services.assistant._catalog_page", return_value=page(product)):
            result = recommend_products(MagicMock(), request)
        reasons = result.items[0].reasons
        self.assertTrue(any("within your BDT 100.00 budget" in reason for reason in reasons))
        self.assertTrue(any("selected category: Kitchen" in reason for reason in reasons))
        self.assertTrue(any("4.80/5 from 12 reviews" in reason for reason in reasons))
        self.assertTrue(any("Available now: 3 units" in reason for reason in reasons))

    def test_empty_in_budget_results_return_within_budget_alternatives_when_preferences_are_strict(self) -> None:
        selected_category = uuid4()
        other_category = uuid4()
        fallback = catalog_product(
            category_id=other_category, category_name="Outdoor", price="90.00", rating="3.50"
        )
        request = RecommendationRequest(
            budget="100.00", currency="BDT", category_ids=[selected_category],
            min_rating="4.50", limit=2,
        )
        with patch(
            "app.services.assistant._catalog_page",
            side_effect=[page(), page(fallback)],
        ) as get_page:
            result = recommend_products(MagicMock(), request)

        self.assertEqual(result.items, [])
        self.assertEqual(len(result.alternatives), 1)
        alternative = result.alternatives[0]
        self.assertTrue(alternative.within_budget)
        self.assertTrue(any("Outside your selected categories" in reason for reason in alternative.reasons))
        self.assertTrue(any("below your 4.50/5 minimum" in reason for reason in alternative.reasons))
        self.assertEqual(get_page.call_count, 2)

    def test_no_matches_returns_lowest_in_stock_same_currency_over_budget_options(self) -> None:
        option = catalog_product(currency="USD", price="125.00", available=2)
        wrong_currency = catalog_product(currency="BDT", price="110.00")
        request = RecommendationRequest(budget="100.00", currency="USD", limit=2)
        with patch(
            "app.services.assistant._catalog_page",
            side_effect=[page(), page(), page(wrong_currency, option)],
        ):
            result = recommend_products(MagicMock(), request)
        self.assertEqual(result.items, [])
        self.assertEqual(len(result.alternatives), 1)
        self.assertFalse(result.alternatives[0].within_budget)
        self.assertTrue(any("USD 25.00 over budget" in reason for reason in result.alternatives[0].reasons))

    def test_empty_catalog_returns_empty_items_and_alternatives(self) -> None:
        request = RecommendationRequest(budget="100", currency="BDT")
        with patch("app.services.assistant._catalog_page", return_value=page()):
            result = recommend_products(MagicMock(), request)
        self.assertEqual(result.items, [])
        self.assertEqual(result.alternatives, [])


class ComparisonAndAlternativeTests(unittest.TestCase):
    def test_product_comparison_includes_public_price_rating_stock_category_and_seller(self) -> None:
        category_id = uuid4()
        first = catalog_product(
            category_id=category_id, price="50.00", rating="4.90", available=0,
            seller_name="North Shop",
        )
        second = catalog_product(
            category_id=category_id, price="60.00", rating="4.20", available=4,
            seller_name="South Shop",
        )
        request = ProductComparisonRequest(product_ids=[first.id, second.id])
        with patch(
            "app.services.assistant.get_public_product", side_effect=[first, second]
        ) as get_product:
            result = compare_products(MagicMock(), request)
        self.assertEqual(result.currency, "BDT")
        self.assertEqual([item.id for item in result.items], [first.id, second.id])
        self.assertEqual(result.items[0].available_quantity, 0)
        self.assertFalse(result.items[0].in_stock)
        self.assertEqual(result.items[1].seller_public_name, "South Shop")
        get_product.assert_any_call(unittest.mock.ANY, first.id)

    def test_cross_currency_comparison_is_rejected_without_conversion(self) -> None:
        first = catalog_product(currency="BDT")
        second = catalog_product(currency="USD")
        request = ProductComparisonRequest(product_ids=[first.id, second.id])
        with patch("app.services.assistant.get_public_product", side_effect=[first, second]):
            with self.assertRaisesRegex(AssistantValidationError, "different currencies"):
                compare_products(MagicMock(), request)

    def test_alternatives_exclude_source_and_use_same_category_currency_price_and_stock(self) -> None:
        category_id = uuid4()
        source = catalog_product(
            category_id=category_id, price="100.00", rating="4.00", rating_count=5
        )
        closer = catalog_product(
            category_id=category_id, price="105.00", rating="4.10", rating_count=3
        )
        too_expensive = catalog_product(category_id=category_id, price="130.00")
        unavailable = catalog_product(category_id=category_id, price="102.00", available=0)
        other_category = catalog_product(category_id=uuid4(), price="100.00")
        wrong_currency = catalog_product(category_id=category_id, currency="USD", price="100.00")
        request = AlternativeRequest(product_id=source.id, price_tolerance_percent=10)
        with (
            patch("app.services.assistant.get_public_product", return_value=source),
            patch(
                "app.services.assistant._catalog_page",
                return_value=page(source, closer, too_expensive, unavailable, other_category, wrong_currency),
            ) as get_page,
        ):
            result = recommend_alternatives(MagicMock(), request)

        self.assertEqual([item.product.id for item in result.items], [closer.id])
        self.assertTrue(any("Same category" in reason for reason in result.items[0].reasons))
        self.assertTrue(any("within 10%" in reason for reason in result.items[0].reasons))
        self.assertTrue(any("Rated 4.10/5 from 3 reviews" in reason for reason in result.items[0].reasons))
        get_page.assert_called_once_with(
            unittest.mock.ANY,
            currency="BDT",
            category_ids=[category_id],
            min_price=Decimal("90.0000"),
            max_price=Decimal("110.0000"),
            min_rating=None,
            sort="price_asc",
        )


class CatalogFilterReuseTests(unittest.TestCase):
    def test_catalog_query_supports_multiple_categories_and_in_stock_filter(self) -> None:
        first_category_id, second_category_id = uuid4(), uuid4()
        session = MagicMock()
        session.scalar.return_value = 0
        session.execute.return_value.all.return_value = []
        session.scalars.return_value.all.return_value = []
        list_public_products(
            session,
            category_ids=[first_category_id, second_category_id],
            currency="BDT",
            max_price=Decimal("200"),
            in_stock_only=True,
            page_size=10,
        )
        count_sql = str(session.scalar.call_args.args[0].compile(dialect=dialect()))
        page_sql = str(session.execute.call_args.args[0].compile(dialect=dialect()))
        for sql in (count_sql, page_sql):
            self.assertIn("products.category_id IN", sql)
            self.assertIn("inventory.stock_on_hand > inventory.reserved_quantity", sql)
            self.assertIn("products.currency", sql)
            self.assertIn("products.unit_price", sql)


class AssistantRouteTests(unittest.TestCase):
    def test_routes_are_registered_as_public_catalog_reads(self) -> None:
        paths = app.openapi()["paths"]
        expected = {
            "/api/v1/assistant/recommendations": "post",
            "/api/v1/assistant/compare": "post",
            "/api/v1/assistant/alternatives": "post",
        }
        for path, method in expected.items():
            with self.subTest(path=path):
                self.assertIn(method, paths[path])
                self.assertNotIn("security", paths[path][method])


if __name__ == "__main__":
    unittest.main()
