"""Customer cart operations with currency isolation and transactional row locking."""

from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.orm import Session

from app.models.cart import Cart, CartItem
from app.models.catalog import Category, Inventory, Product, ProductImage
from app.models.identity import SellerProfile
from app.schemas.cart import CartCollectionRead, CartItemRead, CartRead, Currency
from app.schemas.catalog import ProductImageRead
from app.services.catalog import product_image_url


class CartResourceNotFoundError(LookupError):
    """Raised when a cart item or product is not available to this customer."""


class CartProductUnavailableError(ValueError):
    """Raised when a product cannot currently be added to or kept in a cart."""


class CartQuantityConflictError(ValueError):
    """Raised when requested quantity exceeds currently available stock."""


def get_customer_carts(
    session: Session,
    user_id: UUID,
    *,
    currency: Currency | None = None,
    asset_base_url: str | None = None,
) -> CartCollectionRead:
    statement = select(Cart).where(
        Cart.user_id == user_id,
        Cart.status == "active",
    )
    if currency is not None:
        statement = statement.where(Cart.currency == currency)
    carts = list(
        session.scalars(statement.order_by(Cart.currency.asc(), Cart.updated_at.desc())).all()
    )
    if not carts:
        return CartCollectionRead(carts=[])

    cart_ids = [cart.id for cart in carts]
    rows = session.execute(
        select(CartItem, Product, Category, SellerProfile, Inventory)
        .join(Product, Product.id == CartItem.product_id)
        .join(Category, Category.id == Product.category_id)
        .join(SellerProfile, SellerProfile.id == Product.seller_id)
        .outerjoin(Inventory, Inventory.product_id == Product.id)
        .where(CartItem.cart_id.in_(cart_ids))
        .order_by(CartItem.created_at.asc(), CartItem.id.asc())
    ).all()

    images_by_product: dict[UUID, list[ProductImageRead]] = {}
    if rows:
        product_ids = list(dict.fromkeys(product.id for _, product, _, _, _ in rows))
        images = session.scalars(
            select(ProductImage)
            .where(ProductImage.product_id.in_(product_ids))
            .order_by(ProductImage.product_id, ProductImage.sort_order, ProductImage.id)
        ).all()
        for image in images:
            images_by_product.setdefault(image.product_id, []).append(
                ProductImageRead(
                    id=image.id,
                    image_url=product_image_url(image.storage_key, asset_base_url),
                    alt_text=image.alt_text,
                    sort_order=image.sort_order,
                    is_primary=image.is_primary,
                )
            )

    items_by_cart: dict[UUID, list[CartItemRead]] = {cart_id: [] for cart_id in cart_ids}
    subtotals: dict[UUID, Decimal] = {cart_id: Decimal("0.00") for cart_id in cart_ids}
    for item, product, category, seller, inventory in rows:
        available_quantity = (
            max(0, inventory.stock_on_hand - inventory.reserved_quantity)
            if inventory is not None
            else 0
        )
        is_available = (
            product.status == "active"
            and category.is_active
            and seller.application_status == "approved"
            and inventory is not None
            and available_quantity >= item.quantity
        )
        line_total = product.unit_price * item.quantity
        items_by_cart[item.cart_id].append(
            CartItemRead(
                id=item.id,
                product_id=product.id,
                product_name=product.name,
                sku=product.sku,
                seller_public_name=seller.public_name,
                images=images_by_product.get(product.id, []),
                currency=product.currency,
                quantity=item.quantity,
                unit_price=product.unit_price,
                line_total=line_total,
                available_quantity=available_quantity,
                is_available=is_available,
            )
        )
        subtotals[item.cart_id] += line_total

    return CartCollectionRead(
        carts=[
            CartRead(
                id=cart.id,
                currency=cart.currency,
                items=items_by_cart[cart.id],
                subtotal=subtotals[cart.id],
                # Shipping is seller-specific and is calculated at checkout.
                total=subtotals[cart.id],
                updated_at=cart.updated_at,
            )
            for cart in carts
        ]
    )


def _product_currency(session: Session, product_id: UUID) -> Currency:
    currency = session.scalar(
        select(Product.currency).where(Product.id == product_id)
    )
    if currency is None:
        raise CartResourceNotFoundError("Product was not found.")
    if currency not in {"BDT", "USD"}:
        raise CartProductUnavailableError("Product has an unsupported currency.")
    return currency


def _get_or_create_active_cart(
    session: Session,
    user_id: UUID,
    currency: Currency,
) -> Cart:
    # Infer the existing partial unique index to serialize first-cart creation safely.
    session.execute(
        postgresql_insert(Cart)
        .values(
            id=uuid4(),
            user_id=user_id,
            currency=currency,
            status="active",
        )
        .on_conflict_do_nothing(
            index_elements=[Cart.user_id, Cart.currency],
            index_where=text("status = 'active'"),
        )
    )
    cart = session.scalar(
        select(Cart)
        .where(
            Cart.user_id == user_id,
            Cart.currency == currency,
            Cart.status == "active",
        )
        .with_for_update()
    )
    if cart is None:
        raise CartProductUnavailableError("An active cart could not be prepared.")
    return cart


def _locked_sellable_product(
    session: Session,
    product_id: UUID,
) -> tuple[Product, Category, SellerProfile, Inventory]:
    statement = (
        select(Product, Category, SellerProfile)
        .join(Category, Category.id == Product.category_id)
        .join(SellerProfile, SellerProfile.id == Product.seller_id)
        .where(Product.id == product_id)
        .with_for_update(of=(Product, Category, SellerProfile))
    )
    row = session.execute(statement).one_or_none()
    if row is None:
        raise CartResourceNotFoundError("Product was not found.")
    product, category, seller = row
    if product.status != "active" or not category.is_active:
        raise CartProductUnavailableError("Product is not currently available for sale.")
    if seller.application_status != "approved":
        raise CartProductUnavailableError("Product is not currently available for sale.")
    inventory = session.get(Inventory, product.id, with_for_update=True)
    if inventory is None:
        raise CartProductUnavailableError("Product inventory is unavailable.")
    return product, category, seller, inventory


def _check_quantity(quantity: int, inventory: Inventory) -> None:
    if quantity < 1:
        raise CartQuantityConflictError("Quantity must be at least one.")
    available = inventory.stock_on_hand - inventory.reserved_quantity
    if quantity > available:
        raise CartQuantityConflictError("Requested quantity exceeds currently available stock.")


def add_cart_item(
    session: Session,
    user_id: UUID,
    *,
    product_id: UUID,
    quantity: int,
) -> Cart:
    currency = _product_currency(session, product_id)
    cart = _get_or_create_active_cart(session, user_id, currency)
    product, _, _, inventory = _locked_sellable_product(session, product_id)
    if product.currency != currency:
        raise CartProductUnavailableError("Product currency changed during the request.")

    item = session.scalar(
        select(CartItem)
        .where(CartItem.cart_id == cart.id, CartItem.product_id == product.id)
        .with_for_update()
    )
    new_quantity = quantity + (item.quantity if item is not None else 0)
    _check_quantity(new_quantity, inventory)
    if item is None:
        item = CartItem(
            id=uuid4(),
            cart_id=cart.id,
            currency=product.currency,
            product_id=product.id,
            quantity=new_quantity,
        )
        session.add(item)
    else:
        item.quantity = new_quantity
    cart.updated_at = datetime.now(timezone.utc)
    session.flush()
    return cart


def _lock_owned_cart_item(
    session: Session,
    user_id: UUID,
    item_id: UUID,
) -> tuple[Cart, CartItem]:
    cart = session.scalar(
        select(Cart)
        .join(CartItem, CartItem.cart_id == Cart.id)
        .where(
            CartItem.id == item_id,
            Cart.user_id == user_id,
            Cart.status == "active",
        )
        .with_for_update(of=Cart)
    )
    if cart is None:
        raise CartResourceNotFoundError("Cart item was not found.")
    item = session.scalar(
        select(CartItem)
        .where(CartItem.id == item_id, CartItem.cart_id == cart.id)
        .with_for_update()
    )
    if item is None:
        raise CartResourceNotFoundError("Cart item was not found.")
    return cart, item


def update_cart_item_quantity(
    session: Session,
    user_id: UUID,
    item_id: UUID,
    *,
    quantity: int,
) -> Cart:
    cart, item = _lock_owned_cart_item(session, user_id, item_id)
    product, _, _, inventory = _locked_sellable_product(session, item.product_id)
    if product.currency != cart.currency or item.currency != cart.currency:
        raise CartProductUnavailableError("Cart and product currencies do not match.")
    _check_quantity(quantity, inventory)
    item.quantity = quantity
    cart.updated_at = datetime.now(timezone.utc)
    session.flush()
    return cart


def remove_cart_item(session: Session, user_id: UUID, item_id: UUID) -> Cart:
    cart, item = _lock_owned_cart_item(session, user_id, item_id)
    session.delete(item)
    cart.updated_at = datetime.now(timezone.utc)
    session.flush()
    return cart


def clear_customer_carts(
    session: Session,
    user_id: UUID,
    *,
    currency: Currency | None = None,
) -> list[Cart]:
    statement = select(Cart).where(
        Cart.user_id == user_id,
        Cart.status == "active",
    )
    if currency is not None:
        statement = statement.where(Cart.currency == currency)
    carts = list(session.scalars(statement.order_by(Cart.currency.asc()).with_for_update()).all())
    if not carts:
        return []
    cart_ids = [cart.id for cart in carts]
    session.execute(
        delete(CartItem)
        .where(CartItem.cart_id.in_(cart_ids))
        .execution_options(synchronize_session=False)
    )
    now = datetime.now(timezone.utc)
    for cart in carts:
        cart.updated_at = now
    session.flush()
    return carts
