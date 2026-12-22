"""Deterministic shopping recommendations built from public catalog data."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.schemas.assistant import (
    AlternativeRequest,
    AlternativesRead,
    ProductComparisonItemRead,
    ProductComparisonRead,
    ProductComparisonRequest,
    RecommendedAlternativeRead,
    RecommendedProductRead,
    RecommendationRequest,
    RecommendationsRead,
)
from app.schemas.catalog import CatalogProductPage, CatalogProductRead, ProductSort
from app.services.catalog import (
    CatalogNotFoundError,
    CatalogValidationError,
    get_public_product,
    list_public_products,
)

MAX_CANDIDATES = 100
MAX_ALTERNATIVES = 5


class AssistantValidationError(ValueError):
    """Raised when assistant request values cannot be evaluated consistently."""


def _catalog_page(
    session: Session,
    *,
    currency: str,
    category_ids: list[UUID] | None = None,
    min_price: Decimal | None = None,
    max_price: Decimal | None = None,
    min_rating: Decimal | None = None,
    sort: ProductSort = "rating",
) -> CatalogProductPage:
    return list_public_products(
        session,
        category_ids=category_ids,
        currency=currency,
        min_price=min_price,
        max_price=max_price,
        min_rating=min_rating,
        sort=sort,
        page=1,
        page_size=MAX_CANDIDATES,
        in_stock_only=True,
    )


def _recommendation_sort_key(
    product: CatalogProductRead,
    *,
    sort_by: str,
) -> tuple[object, ...]:
    if sort_by == "price":
        return (product.unit_price, -product.rating_average, product.id)
    if sort_by == "rating":
        return (-product.rating_average, -product.rating_count, product.unit_price, product.id)
    # The balanced rule ranks known ratings first, then price within the budget.
    return (-product.rating_average, product.unit_price, -product.rating_count, product.id)


def _recommendation_reasons(
    product: CatalogProductRead,
    *,
    budget: Decimal,
    category_ids: set[UUID],
    min_rating: Decimal | None,
) -> list[str]:
    reasons = [
        f"Price {product.currency} {product.unit_price:.2f} is within your "
        f"{product.currency} {budget:.2f} budget.",
    ]
    if category_ids and product.category.id in category_ids:
        reasons.append(f"Matches selected category: {product.category.name}.")
    if product.rating_count > 0:
        rating_text = (
            f"Rated {product.rating_average}/5 from {product.rating_count} reviews."
        )
        if min_rating is not None:
            rating_text = (
                f"Rating {product.rating_average}/5 from {product.rating_count} reviews "
                f"meets your {min_rating}/5 minimum."
            )
        reasons.append(rating_text)
    reasons.append(f"Available now: {product.available_quantity} units.")
    return reasons


def recommend_products(
    session: Session,
    request: RecommendationRequest,
) -> RecommendationsRead:
    """Find in-budget available products and explain factual rule matches."""
    if request.budget < 0:
        raise AssistantValidationError("Budget cannot be negative.")
    try:
        primary_page = _catalog_page(
            session,
            currency=request.currency,
            category_ids=request.category_ids or None,
            max_price=request.budget,
            min_rating=request.min_rating,
            sort="price_asc" if request.sort_by == "price" else "rating",
        )
        selected_categories = set(request.category_ids)
        products = [
            product
            for product in primary_page.items
            if product.in_stock
            and product.currency == request.currency
            and product.unit_price <= request.budget
            and (not selected_categories or product.category.id in selected_categories)
            and (request.min_rating is None or product.rating_average >= request.min_rating)
        ]
        products.sort(
            key=lambda product: _recommendation_sort_key(
                product, sort_by=request.sort_by
            )
        )
    except CatalogValidationError as exc:
        raise AssistantValidationError(str(exc)) from None

    items = [
        RecommendedProductRead(
            product=product,
            reasons=_recommendation_reasons(
                product,
                budget=request.budget,
                category_ids=set(request.category_ids),
                min_rating=request.min_rating,
            ),
        )
        for product in products[: request.limit]
    ]
    alternatives: list[RecommendedAlternativeRead] = []

    if not items:
        try:
            relaxed_page = _catalog_page(
                session,
                currency=request.currency,
                max_price=request.budget,
                sort="price_asc",
            )
            relaxed = [
                product
                for product in relaxed_page.items
                if product.in_stock
                and product.currency == request.currency
                and product.unit_price <= request.budget
            ]
        except CatalogValidationError as exc:
            raise AssistantValidationError(str(exc)) from None

        if relaxed:
            selected_categories = set(request.category_ids)
            for product in relaxed[: request.limit]:
                reasons = [
                    f"In stock and within your {request.currency} {request.budget:.2f} budget."
                ]
                if selected_categories and product.category.id not in selected_categories:
                    reasons.append("Outside your selected categories.")
                if (
                    request.min_rating is not None
                    and product.rating_average < request.min_rating
                ):
                    reasons.append(
                        f"Rating {product.rating_average}/5 is below your "
                        f"{request.min_rating}/5 minimum."
                    )
                alternatives.append(
                    RecommendedAlternativeRead(
                        product=product,
                        within_budget=True,
                        reasons=reasons,
                    )
                )
        else:
            try:
                above_budget_page = _catalog_page(
                    session,
                    currency=request.currency,
                    min_price=request.budget,
                    sort="price_asc",
                )
                above_budget = [
                    product
                    for product in above_budget_page.items
                    if product.in_stock
                    and product.currency == request.currency
                    and product.unit_price > request.budget
                ][: min(request.limit, MAX_ALTERNATIVES)]
            except CatalogValidationError as exc:
                raise AssistantValidationError(str(exc)) from None
            alternatives = [
                RecommendedAlternativeRead(
                    product=product,
                    within_budget=False,
                    reasons=[
                        f"No in-stock product matched your budget and preferences. This "
                        f"option costs {request.currency} {product.unit_price - request.budget:.2f} "
                        "over budget."
                    ],
                )
                for product in above_budget
            ]

    return RecommendationsRead(
        currency=request.currency,
        budget=request.budget,
        items=items,
        alternatives=alternatives,
    )


def compare_products(
    session: Session,
    request: ProductComparisonRequest,
) -> ProductComparisonRead:
    """Compare public products using their current server-side catalog values."""
    if len(request.product_ids) < 2 or len(set(request.product_ids)) != len(request.product_ids):
        raise AssistantValidationError("Choose between two and five distinct products.")
    products: list[CatalogProductRead] = []
    for product_id in request.product_ids:
        try:
            products.append(get_public_product(session, product_id))
        except CatalogNotFoundError:
            raise
    currencies = {product.currency for product in products}
    if len(currencies) != 1:
        raise AssistantValidationError("Products in different currencies cannot be compared.")
    currency = products[0].currency
    return ProductComparisonRead(
        currency=currency,
        items=[
            ProductComparisonItemRead(
                id=product.id,
                name=product.name,
                unit_price=product.unit_price,
                currency=product.currency,
                rating_average=product.rating_average,
                rating_count=product.rating_count,
                available_quantity=product.available_quantity,
                in_stock=product.in_stock,
                category=product.category,
                seller_public_name=product.seller_public_name,
                attributes=product.attributes,
            )
            for product in products
        ],
    )


def recommend_alternatives(
    session: Session,
    request: AlternativeRequest,
) -> AlternativesRead:
    """Find available same-category products near a source product's price and rating."""
    try:
        source = get_public_product(session, request.product_id)
    except CatalogNotFoundError:
        raise
    tolerance = Decimal(request.price_tolerance_percent) / Decimal("100")
    delta = source.unit_price * tolerance
    min_price = max(Decimal("0.00"), source.unit_price - delta)
    max_price = source.unit_price + delta
    try:
        page = _catalog_page(
            session,
            currency=source.currency,
            category_ids=[source.category.id],
            min_price=min_price,
            max_price=max_price,
            min_rating=request.min_rating,
            sort="price_asc",
        )
    except CatalogValidationError as exc:
        raise AssistantValidationError(str(exc)) from None

    candidates = [
        product
        for product in page.items
        if product.id != source.id
        and product.in_stock
        and product.currency == source.currency
        and product.category.id == source.category.id
        and min_price <= product.unit_price <= max_price
        and (request.min_rating is None or product.rating_average >= request.min_rating)
    ]
    candidates.sort(
        key=lambda product: (
            abs(product.unit_price - source.unit_price),
            abs(product.rating_average - source.rating_average)
            if source.rating_count > 0 and product.rating_count > 0
            else -product.rating_average,
            -product.rating_count,
            product.id,
        )
    )
    return AlternativesRead(
        source=source,
        price_tolerance_percent=request.price_tolerance_percent,
        items=[
            RecommendedProductRead(
                product=product,
                reasons=[
                    f"Same category: {product.category.name}.",
                    f"Price is within {request.price_tolerance_percent}% of the source price "
                    f"({source.currency} {source.unit_price:.2f}).",
                    f"Available now: {product.available_quantity} units.",
                    (
                        f"Rated {product.rating_average}/5 from {product.rating_count} reviews."
                        if product.rating_count > 0
                        else "No rating data is available."
                    ),
                ],
            )
            for product in candidates[: request.limit]
        ],
    )
