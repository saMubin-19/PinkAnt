"""Seller-owned product, image-metadata, and inventory operations."""

from collections import defaultdict
from typing import Iterable
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.catalog import Category, Inventory, Product, ProductImage
from app.models.identity import SellerProfile
from app.schemas.catalog import (
    CategorySummary,
    InventoryRead,
    ProductCreateRequest,
    ProductImageCreateRequest,
    ProductImageUpdateRequest,
    ProductStatus,
    ProductUpdateRequest,
    SellerProductImageRead,
    SellerProductPage,
    SellerProductRead,
)
from app.services.catalog import product_image_url


class ProductNotFoundError(LookupError):
    """Raised when a product is not available to this seller."""


class ProductConflictError(RuntimeError):
    """Raised for uniqueness conflicts or invalid catalog state transitions."""


class ProductValidationError(ValueError):
    """Raised when a referenced category or inventory value is invalid."""


class CatalogIntegrityError(RuntimeError):
    """Raised when persisted catalog records violate an expected invariant."""


def _active_category(session: Session, category_id: UUID) -> Category:
    category = session.get(Category, category_id)
    if category is None or not category.is_active:
        raise ProductValidationError("Select an active category.")
    return category


def _owned_product(
    session: Session,
    seller_id: UUID,
    product_id: UUID,
    *,
    for_update: bool = False,
) -> Product:
    statement = select(Product).where(
        Product.id == product_id,
        Product.seller_id == seller_id,
    )
    if for_update:
        statement = statement.with_for_update(of=Product)
    product = session.scalar(statement)
    if product is None:
        # Do not reveal another seller's product to this caller.
        raise ProductNotFoundError("Product was not found.")
    return product


def _ensure_editable(product: Product) -> None:
    if product.status == "archived":
        raise ProductConflictError("Archived products cannot be modified.")


def _seller_image(image: ProductImage, asset_base_url: str | None) -> SellerProductImageRead:
    return SellerProductImageRead(
        id=image.id,
        storage_key=image.storage_key,
        image_url=product_image_url(image.storage_key, asset_base_url),
        alt_text=image.alt_text,
        sort_order=image.sort_order,
        is_primary=image.is_primary,
    )


def _images_by_product(
    session: Session,
    product_ids: Iterable[UUID],
    *,
    asset_base_url: str | None,
) -> dict[UUID, list[SellerProductImageRead]]:
    ids = list(product_ids)
    grouped: dict[UUID, list[SellerProductImageRead]] = defaultdict(list)
    if not ids:
        return grouped
    images = session.scalars(
        select(ProductImage)
        .where(ProductImage.product_id.in_(ids))
        .order_by(ProductImage.product_id, ProductImage.sort_order, ProductImage.id)
    ).all()
    for image in images:
        grouped[image.product_id].append(_seller_image(image, asset_base_url))
    return grouped


def _seller_product_read(
    product: Product,
    category: Category,
    inventory: Inventory,
    images: list[SellerProductImageRead],
) -> SellerProductRead:
    return SellerProductRead(
        id=product.id,
        category=CategorySummary(id=category.id, name=category.name, slug=category.slug),
        sku=product.sku,
        slug=product.slug,
        name=product.name,
        description=product.description,
        attributes=product.attributes,
        unit_price=product.unit_price,
        currency=product.currency,
        status=product.status,
        rating_average=product.rating_average,
        rating_count=product.rating_count,
        stock_on_hand=inventory.stock_on_hand,
        reserved_quantity=inventory.reserved_quantity,
        available_quantity=inventory.stock_on_hand - inventory.reserved_quantity,
        created_at=product.created_at,
        updated_at=product.updated_at,
        images=images,
    )


def list_seller_products(
    session: Session,
    seller_id: UUID,
    *,
    status: ProductStatus | None = None,
    page: int = 1,
    page_size: int = 24,
    asset_base_url: str | None = None,
) -> SellerProductPage:
    if page < 1 or not 1 <= page_size <= 100:
        raise ProductValidationError("Page must be positive and page_size must be between 1 and 100.")
    conditions = [Product.seller_id == seller_id]
    if status is not None:
        conditions.append(Product.status == status)
    total = session.scalar(
        select(func.count(Product.id)).where(*conditions)
    ) or 0
    rows = session.execute(
        select(Product, Category, Inventory)
        .join(Category, Category.id == Product.category_id)
        .outerjoin(Inventory, Inventory.product_id == Product.id)
        .where(*conditions)
        .order_by(Product.created_at.desc(), Product.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    if any(inventory is None for _, _, inventory in rows):
        raise CatalogIntegrityError("A product is missing its inventory record.")
    images_by_product = _images_by_product(
        session,
        (product.id for product, _, _ in rows),
        asset_base_url=asset_base_url,
    )
    items = [
        _seller_product_read(
            product,
            category,
            inventory,
            images_by_product.get(product.id, []),
        )
        for product, category, inventory in rows
    ]
    return SellerProductPage(items=items, total=total, page=page, page_size=page_size)


def get_seller_product(
    session: Session,
    seller_id: UUID,
    product_id: UUID,
    *,
    asset_base_url: str | None = None,
) -> SellerProductRead:
    product = _owned_product(session, seller_id, product_id)
    category = session.get(Category, product.category_id)
    inventory = session.get(Inventory, product.id)
    if category is None or inventory is None:
        raise CatalogIntegrityError("The product's category or inventory record is unavailable.")
    images = _images_by_product(
        session,
        [product.id],
        asset_base_url=asset_base_url,
    ).get(product.id, [])
    return _seller_product_read(product, category, inventory, images)


def create_seller_product(
    session: Session,
    seller: SellerProfile,
    request: ProductCreateRequest,
    *,
    asset_base_url: str | None = None,
) -> SellerProductRead:
    category = _active_category(session, request.category_id)
    product = Product(
        id=uuid4(),
        seller_id=seller.id,
        category_id=category.id,
        sku=request.sku,
        slug=request.slug,
        name=request.name,
        description=request.description,
        attributes=request.attributes,
        unit_price=request.unit_price,
        currency=request.currency,
        status="draft",
    )
    inventory = Inventory(
        product_id=product.id,
        stock_on_hand=request.stock_on_hand,
        reserved_quantity=0,
    )
    try:
        session.add(product)
        session.flush()
        session.add(inventory)
        session.flush()
    except IntegrityError:
        session.rollback()
        raise ProductConflictError(
            "Product conflicts with an existing catalog constraint."
        ) from None
    return _seller_product_read(product, category, inventory, [])


def update_seller_product(
    session: Session,
    seller_id: UUID,
    product_id: UUID,
    changes: dict[str, object],
    *,
    asset_base_url: str | None = None,
) -> SellerProductRead:
    product = _owned_product(session, seller_id, product_id, for_update=True)
    _ensure_editable(product)
    category = session.get(Category, product.category_id)
    inventory = session.get(Inventory, product.id)
    if category is None or inventory is None:
        raise CatalogIntegrityError("The product's category or inventory record is unavailable.")

    if "category_id" in changes:
        category = _active_category(session, changes.pop("category_id"))  # type: ignore[arg-type]
        product.category_id = category.id
    allowed_fields = {"sku", "slug", "name", "description", "attributes", "unit_price"}
    if not set(changes).issubset(allowed_fields):
        raise ProductValidationError("The update contains a protected product field.")
    for field_name, value in changes.items():
        setattr(product, field_name, value)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        raise ProductConflictError(
            "Product conflicts with an existing catalog constraint."
        ) from None
    images = _images_by_product(
        session,
        [product.id],
        asset_base_url=asset_base_url,
    ).get(product.id, [])
    return _seller_product_read(product, category, inventory, images)


def update_seller_product_status(
    session: Session,
    seller_id: UUID,
    product_id: UUID,
    new_status: ProductStatus,
    *,
    asset_base_url: str | None = None,
) -> SellerProductRead:
    product = _owned_product(session, seller_id, product_id, for_update=True)
    if product.status == "archived" and new_status != "archived":
        raise ProductConflictError("Archived products cannot be republished.")
    category = session.get(Category, product.category_id)
    inventory = session.get(Inventory, product.id)
    if category is None or inventory is None:
        raise CatalogIntegrityError("The product's category or inventory record is unavailable.")
    if new_status == "active" and not category.is_active:
        raise ProductValidationError("Products can only be published in an active category.")
    product.status = new_status
    session.flush()
    images = _images_by_product(
        session,
        [product.id],
        asset_base_url=asset_base_url,
    ).get(product.id, [])
    return _seller_product_read(product, category, inventory, images)


def update_seller_inventory(
    session: Session,
    seller_id: UUID,
    product_id: UUID,
    new_stock_on_hand: int,
) -> InventoryRead:
    product = _owned_product(session, seller_id, product_id, for_update=True)
    _ensure_editable(product)
    inventory = session.get(Inventory, product.id, with_for_update=True)
    if inventory is None:
        raise CatalogIntegrityError("The product is missing its inventory record.")
    if new_stock_on_hand < inventory.reserved_quantity:
        raise ProductConflictError("Stock cannot be lower than the currently reserved quantity.")
    inventory.stock_on_hand = new_stock_on_hand
    session.flush()
    return InventoryRead(
        product_id=product.id,
        stock_on_hand=inventory.stock_on_hand,
        reserved_quantity=inventory.reserved_quantity,
        available_quantity=inventory.stock_on_hand - inventory.reserved_quantity,
    )


def list_seller_product_images(
    session: Session,
    seller_id: UUID,
    product_id: UUID,
    *,
    asset_base_url: str | None = None,
) -> list[SellerProductImageRead]:
    _owned_product(session, seller_id, product_id)
    images = session.scalars(
        select(ProductImage)
        .where(ProductImage.product_id == product_id)
        .order_by(ProductImage.sort_order, ProductImage.id)
    ).all()
    return [_seller_image(image, asset_base_url) for image in images]


def create_seller_product_image(
    session: Session,
    seller_id: UUID,
    product_id: UUID,
    request: ProductImageCreateRequest,
    *,
    asset_base_url: str | None = None,
) -> SellerProductImageRead:
    product = _owned_product(session, seller_id, product_id, for_update=True)
    _ensure_editable(product)
    sort_order = request.sort_order
    if sort_order is None:
        current_max = session.scalar(
            select(func.max(ProductImage.sort_order)).where(
                ProductImage.product_id == product_id
            )
        )
        sort_order = 0 if current_max is None else int(current_max) + 1
    if sort_order > 32_767:
        raise ProductConflictError("No available image ordering slot remains.")

    image = ProductImage(
        id=uuid4(),
        product_id=product.id,
        storage_key=request.storage_key,
        alt_text=request.alt_text,
        sort_order=sort_order,
        is_primary=request.is_primary,
    )
    try:
        if request.is_primary:
            session.execute(
                update(ProductImage)
                .where(
                    ProductImage.product_id == product.id,
                    ProductImage.is_primary.is_(True),
                )
                .values(is_primary=False)
            )
            session.flush()
        session.add(image)
        session.flush()
    except IntegrityError:
        session.rollback()
        raise ProductConflictError(
            "Image conflicts with an existing storage key or image ordering slot."
        ) from None
    return _seller_image(image, asset_base_url)


def update_seller_product_image(
    session: Session,
    seller_id: UUID,
    product_id: UUID,
    image_id: UUID,
    changes: dict[str, object],
    *,
    asset_base_url: str | None = None,
) -> SellerProductImageRead:
    product = _owned_product(session, seller_id, product_id, for_update=True)
    _ensure_editable(product)
    image = session.scalar(
        select(ProductImage).where(
            ProductImage.id == image_id,
            ProductImage.product_id == product.id,
        )
    )
    if image is None:
        raise ProductNotFoundError("Product image was not found.")
    primary_value = changes.pop("is_primary", None)
    if primary_value is True:
        session.execute(
            update(ProductImage)
            .where(
                ProductImage.product_id == product.id,
                ProductImage.id != image.id,
                ProductImage.is_primary.is_(True),
            )
            .values(is_primary=False)
        )
        session.flush()
    for field_name, value in changes.items():
        if field_name not in {"alt_text", "sort_order"}:
            raise ProductValidationError("The image update contains a protected field.")
        setattr(image, field_name, value)
    if primary_value is not None:
        image.is_primary = primary_value  # type: ignore[assignment]
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        raise ProductConflictError(
            "Image conflicts with an existing storage key or image ordering slot."
        ) from None
    return _seller_image(image, asset_base_url)


def delete_seller_product_image(
    session: Session,
    seller_id: UUID,
    product_id: UUID,
    image_id: UUID,
) -> None:
    product = _owned_product(session, seller_id, product_id, for_update=True)
    _ensure_editable(product)
    image = session.scalar(
        select(ProductImage).where(
            ProductImage.id == image_id,
            ProductImage.product_id == product.id,
        )
    )
    if image is None:
        raise ProductNotFoundError("Product image was not found.")
    session.delete(image)
    session.flush()
