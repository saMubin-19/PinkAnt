"""Public category, product search, and catalog-read operations."""

from collections import defaultdict
from decimal import Decimal
from typing import Any, Iterable
from urllib.parse import quote
from uuid import UUID

from sqlalchemy import func, literal_column, select
from sqlalchemy.orm import Session

from app.models.catalog import Category, Inventory, Product, ProductImage
from app.models.identity import SellerProfile
from app.schemas.catalog import (
    CatalogProductPage,
    CatalogProductRead,
    CategoryRead,
    CategorySummary,
    ProductImageRead,
    ProductSort,
)


class CatalogNotFoundError(LookupError):
    """Raised when a public or seller-owned catalog object is unavailable."""


class CatalogValidationError(ValueError):
    """Raised when catalog filters conflict or violate a business rule."""


def product_image_url(storage_key: str, base_url: str | None) -> str | None:
    """Build a public image URL from a trusted base and validated relative key."""
    if base_url is None:
        return None
    encoded_key = quote(storage_key, safe="/-._~")
    return f"{base_url.rstrip('/')}/{encoded_key}"


def list_active_categories(session: Session) -> list[CategoryRead]:
    categories = session.scalars(
        select(Category)
        .where(Category.is_active.is_(True))
        .order_by(Category.sort_order, Category.name, Category.id)
    ).all()
    return [CategoryRead.model_validate(category, from_attributes=True) for category in categories]


def get_active_category(session: Session, category_id: UUID) -> CategoryRead:
    category = session.scalar(
        select(Category).where(
            Category.id == category_id,
            Category.is_active.is_(True),
        )
    )
    if category is None:
        raise CatalogNotFoundError("Category was not found.")
    return CategoryRead.model_validate(category, from_attributes=True)


def _public_product_conditions(
    *,
    query: str | None,
    category_id: UUID | None,
    category_ids: tuple[UUID, ...] | None,
    currency: str | None,
    min_price: Decimal | None,
    max_price: Decimal | None,
    min_rating: Decimal | None,
    in_stock_only: bool,
) -> tuple[list[Any], Any | None, str | None]:
    conditions: list[Any] = [
        Product.status == "active",
        Category.is_active.is_(True),
        SellerProfile.application_status == "approved",
    ]
    normalized_query = query.strip() if query is not None else None
    if query is not None and not normalized_query:
        raise CatalogValidationError("Search query cannot be blank.")
    tsquery = None
    if normalized_query:
        tsquery = func.plainto_tsquery(
            literal_column("'simple'::regconfig"),
            normalized_query,
        )
        conditions.append(Product.search_document.op("@@")(tsquery))
    if category_id is not None:
        conditions.append(Product.category_id == category_id)
    elif category_ids:
        conditions.append(Product.category_id.in_(category_ids))
    if currency is not None:
        conditions.append(Product.currency == currency)
    if min_price is not None:
        conditions.append(Product.unit_price >= min_price)
    if max_price is not None:
        conditions.append(Product.unit_price <= max_price)
    if min_rating is not None:
        conditions.append(Product.rating_average >= min_rating)
    if in_stock_only:
        conditions.append(Inventory.stock_on_hand > Inventory.reserved_quantity)
    return conditions, tsquery, normalized_query


def _public_product_statement():
    return (
        select(Product, Category, SellerProfile, Inventory)
        .join(Category, Category.id == Product.category_id)
        .join(SellerProfile, SellerProfile.id == Product.seller_id)
        .join(Inventory, Inventory.product_id == Product.id)
    )


def _load_images(
    session: Session,
    product_ids: Iterable[UUID],
    *,
    asset_base_url: str | None,
) -> dict[UUID, list[ProductImageRead]]:
    ids = list(product_ids)
    grouped: dict[UUID, list[ProductImageRead]] = defaultdict(list)
    if not ids:
        return grouped
    images = session.scalars(
        select(ProductImage)
        .where(ProductImage.product_id.in_(ids))
        .order_by(ProductImage.product_id, ProductImage.sort_order, ProductImage.id)
    ).all()
    for image in images:
        grouped[image.product_id].append(
            ProductImageRead(
                id=image.id,
                image_url=product_image_url(image.storage_key, asset_base_url),
                alt_text=image.alt_text,
                sort_order=image.sort_order,
                is_primary=image.is_primary,
            )
        )
    return grouped


def _to_catalog_product(
    product: Product,
    category: Category,
    seller: SellerProfile,
    inventory: Inventory,
    images: list[ProductImageRead],
) -> CatalogProductRead:
    available = inventory.stock_on_hand - inventory.reserved_quantity
    return CatalogProductRead(
        id=product.id,
        name=product.name,
        description=product.description,
        attributes=product.attributes,
        unit_price=product.unit_price,
        currency=product.currency,
        rating_average=product.rating_average,
        rating_count=product.rating_count,
        available_quantity=available,
        in_stock=available > 0,
        category=CategorySummary(id=category.id, name=category.name, slug=category.slug),
        seller_public_name=seller.public_name,
        created_at=product.created_at,
        images=images,
    )


def list_public_products(
    session: Session,
    *,
    query: str | None = None,
    category_id: UUID | None = None,
    category_ids: Iterable[UUID] | None = None,
    currency: str | None = None,
    min_price: Decimal | None = None,
    max_price: Decimal | None = None,
    min_rating: Decimal | None = None,
    in_stock_only: bool = False,
    sort: ProductSort = "newest",
    page: int = 1,
    page_size: int = 24,
    asset_base_url: str | None = None,
) -> CatalogProductPage:
    """Search public active products in one currency-aware paginated query."""
    if page < 1 or not 1 <= page_size <= 100:
        raise CatalogValidationError("Page must be positive and page_size must be between 1 and 100.")
    if currency not in {None, "BDT", "USD"}:
        raise CatalogValidationError("Currency must be BDT or USD.")
    normalized_category_ids = (
        tuple(dict.fromkeys(category_ids)) if category_ids is not None else None
    )
    if category_id is not None and normalized_category_ids:
        raise CatalogValidationError("Use either category_id or category_ids, not both.")
    if normalized_category_ids is not None and len(normalized_category_ids) > 50:
        raise CatalogValidationError("At most 50 category filters may be selected.")
    if sort not in {"relevance", "price_asc", "price_desc", "rating", "newest"}:
        raise CatalogValidationError("Unsupported product sort order.")
    if sort == "relevance" and not query:
        raise CatalogValidationError("A search query is required for relevance sorting.")
    if (
        (min_price is not None and min_price < 0)
        or (max_price is not None and max_price < 0)
    ):
        raise CatalogValidationError("Price filters cannot be negative.")
    if min_price is not None and max_price is not None and min_price > max_price:
        raise CatalogValidationError("min_price cannot exceed max_price.")
    if min_rating is not None and not Decimal("0") <= min_rating <= Decimal("5"):
        raise CatalogValidationError("min_rating must be between 0 and 5.")
    if (
        (min_price is not None or max_price is not None or sort in {"price_asc", "price_desc"})
        and currency is None
    ):
        raise CatalogValidationError("Select BDT or USD when filtering or sorting by price.")

    conditions, tsquery, normalized_query = _public_product_conditions(
        query=query,
        category_id=category_id,
        category_ids=normalized_category_ids,
        currency=currency,
        min_price=min_price,
        max_price=max_price,
        min_rating=min_rating,
        in_stock_only=in_stock_only,
    )
    count_statement = (
        select(func.count(Product.id))
        .select_from(Product)
        .join(Category, Category.id == Product.category_id)
        .join(SellerProfile, SellerProfile.id == Product.seller_id)
        .join(Inventory, Inventory.product_id == Product.id)
        .where(*conditions)
    )
    total = session.scalar(count_statement) or 0

    statement = _public_product_statement().where(*conditions)
    if sort == "price_asc":
        ordering = (Product.unit_price.asc(), Product.id.asc())
    elif sort == "price_desc":
        ordering = (Product.unit_price.desc(), Product.id.asc())
    elif sort == "rating":
        ordering = (Product.rating_average.desc(), Product.rating_count.desc(), Product.id.asc())
    elif sort == "relevance" and normalized_query and tsquery is not None:
        ordering = (func.ts_rank_cd(Product.search_document, tsquery).desc(), Product.id.asc())
    else:
        ordering = (Product.created_at.desc(), Product.id.asc())
    rows = session.execute(
        statement.order_by(*ordering).offset((page - 1) * page_size).limit(page_size)
    ).all()
    images_by_product = _load_images(
        session,
        (row[0].id for row in rows),
        asset_base_url=asset_base_url,
    )
    items = [
        _to_catalog_product(
            product,
            category,
            seller,
            inventory,
            images_by_product.get(product.id, []),
        )
        for product, category, seller, inventory in rows
    ]
    return CatalogProductPage(items=items, total=total, page=page, page_size=page_size)


def get_public_product(
    session: Session,
    product_id: UUID,
    *,
    asset_base_url: str | None = None,
) -> CatalogProductRead:
    """Return only active products in active categories from approved sellers."""
    row = session.execute(
        _public_product_statement().where(
            Product.id == product_id,
            Product.status == "active",
            Category.is_active.is_(True),
            SellerProfile.application_status == "approved",
        )
    ).one_or_none()
    if row is None:
        raise CatalogNotFoundError("Product was not found.")
    product, category, seller, inventory = row
    images = _load_images(
        session,
        [product.id],
        asset_base_url=asset_base_url,
    ).get(product.id, [])
    return _to_catalog_product(product, category, seller, inventory, images)
