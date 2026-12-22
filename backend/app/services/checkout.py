"""Transactional checkout, order history, and fulfillment operations."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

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
    CheckoutShippingOptionsRead,
    CheckoutItemRead,
    CheckoutPreviewRead,
    CheckoutPreviewRequest,
    OrderItemRead,
    OrderRead,
    SellerCheckoutQuoteRead,
    SellerShippingMethodOptionRead,
    SellerShippingOptionsRead,
    SellerOrderRead,
    ShippingAddressSnapshotRead,
)

MONEY_QUANTUM = Decimal("0.01")
MAX_ORDER_QUANTITY = 2_147_483_647


class OrderResourceNotFoundError(LookupError):
    """Raised when an order resource is absent or outside the caller's scope."""


class CheckoutConflictError(ValueError):
    """Raised when a cart, product, shipping option, or inventory is not checkoutable."""


class OrderTransitionError(ValueError):
    """Raised when a cancellation or seller fulfillment transition is not allowed."""


@dataclass(frozen=True)
class _Line:
    cart_item: CartItem
    product: Product
    seller: SellerProfile
    inventory: Inventory
    quantity: int
    line_total: Decimal


@dataclass(frozen=True)
class _SellerQuote:
    seller: SellerProfile
    method: SellerShippingMethod
    lines: tuple[_Line, ...]
    item_subtotal: Decimal
    item_quantity: int
    shipping_amount: Decimal

    @property
    def total_amount(self) -> Decimal:
        return self.item_subtotal + self.shipping_amount


@dataclass(frozen=True)
class _CheckoutContext:
    cart: Cart
    address: CustomerAddress
    lines: tuple[_Line, ...]
    seller_quotes: tuple[_SellerQuote, ...]
    item_subtotal: Decimal
    shipping_total: Decimal

    @property
    def total_amount(self) -> Decimal:
        return self.item_subtotal + self.shipping_total


def _money(value: Decimal) -> Decimal:
    return value.quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def _shipping_fee(method: SellerShippingMethod, item_quantity: int) -> Decimal:
    """Apply the approved seller base-fee plus per-item-fee configuration."""
    return _money(method.base_fee + method.per_item_fee * item_quantity)


def _selected_methods(request: CheckoutPreviewRequest) -> dict[UUID, UUID]:
    selected: dict[UUID, UUID] = {}
    for selection in request.shipping_methods:
        if selection.seller_id in selected:
            raise CheckoutConflictError("Choose exactly one shipping method per seller.")
        selected[selection.seller_id] = selection.shipping_method_id
    return selected


def _load_checkout_context(
    session: Session,
    user_id: UUID,
    request: CheckoutPreviewRequest,
    *,
    lock_rows: bool,
) -> _CheckoutContext:
    cart_statement = select(Cart).where(
        Cart.id == request.cart_id,
        Cart.user_id == user_id,
        Cart.status == "active",
    )
    if lock_rows:
        cart_statement = cart_statement.with_for_update()
    cart = session.scalar(cart_statement)
    if cart is None:
        raise OrderResourceNotFoundError("Active cart was not found.")
    if cart.currency not in {"BDT", "USD"}:
        raise CheckoutConflictError("Cart has an unsupported currency.")
    if cart.currency not in {"BDT", "USD"}:
        raise CheckoutConflictError("Cart has an unsupported currency.")

    items_statement = (
        select(CartItem)
        .where(CartItem.cart_id == cart.id)
        .order_by(CartItem.product_id.asc(), CartItem.id.asc())
    )
    if lock_rows:
        items_statement = items_statement.with_for_update()
    cart_items = list(session.scalars(items_statement).all())
    if not cart_items:
        raise CheckoutConflictError("Cart is empty.")
    if len({item.product_id for item in cart_items}) != len(cart_items):
        raise CheckoutConflictError("Cart contains duplicate product entries.")

    product_ids = sorted({item.product_id for item in cart_items}, key=str)
    product_statement = (
        select(Product, Category, SellerProfile)
        .join(Category, Category.id == Product.category_id)
        .join(SellerProfile, SellerProfile.id == Product.seller_id)
        .where(Product.id.in_(product_ids))
        .order_by(Product.id.asc())
    )
    if lock_rows:
        product_statement = product_statement.with_for_update(
            of=(Product, Category, SellerProfile)
        )
    product_rows = session.execute(product_statement).all()
    products = {product.id: (product, category, seller) for product, category, seller in product_rows}
    if set(products) != set(product_ids):
        raise CheckoutConflictError("A cart product is no longer available.")

    inventory_statement = (
        select(Inventory)
        .where(Inventory.product_id.in_(product_ids))
        .order_by(Inventory.product_id.asc())
    )
    if lock_rows:
        inventory_statement = inventory_statement.with_for_update()
    inventories = {
        inventory.product_id: inventory
        for inventory in session.scalars(inventory_statement).all()
    }

    lines: list[_Line] = []
    seller_groups: dict[UUID, list[_Line]] = defaultdict(list)
    for cart_item in cart_items:
        if (
            cart_item.currency != cart.currency
            or cart_item.quantity < 1
            or cart_item.quantity > MAX_ORDER_QUANTITY
        ):
            raise CheckoutConflictError("Cart contents have invalid currency or quantity.")
        product, category, seller = products[cart_item.product_id]
        inventory = inventories.get(product.id)
        if (
            product.currency != cart.currency
            or product.currency not in {"BDT", "USD"}
        ):
            raise CheckoutConflictError("Cart and product currencies do not match.")
        if (
            product.status != "active"
            or not category.is_active
            or seller.application_status != "approved"
        ):
            raise CheckoutConflictError("A cart product is no longer available for sale.")
        if inventory is None:
            raise CheckoutConflictError("A cart product has no inventory record.")
        available = inventory.stock_on_hand - inventory.reserved_quantity
        if available < cart_item.quantity:
            raise CheckoutConflictError("A cart product has insufficient available stock.")
        line = _Line(
            cart_item=cart_item,
            product=product,
            seller=seller,
            inventory=inventory,
            quantity=cart_item.quantity,
            line_total=_money(product.unit_price * cart_item.quantity),
        )
        lines.append(line)
        seller_groups[seller.id].append(line)

    method_ids = _selected_methods(request)
    if set(method_ids) != set(seller_groups):
        raise CheckoutConflictError("Choose one active shipping method for every cart seller.")
    method_statement = (
        select(SellerShippingMethod)
        .where(SellerShippingMethod.id.in_(list(method_ids.values())))
        .order_by(SellerShippingMethod.id.asc())
    )
    if lock_rows:
        method_statement = method_statement.with_for_update()
    methods = {method.id: method for method in session.scalars(method_statement).all()}

    seller_quotes: list[_SellerQuote] = []
    for seller_id in sorted(seller_groups, key=str):
        seller_lines = tuple(seller_groups[seller_id])
        method = methods.get(method_ids[seller_id])
        if (
            method is None
            or method.seller_id != seller_id
            or method.currency != cart.currency
            or not method.is_active
        ):
            raise CheckoutConflictError("A selected shipping method is unavailable.")
        quantity = sum(line.quantity for line in seller_lines)
        item_subtotal = _money(sum((line.line_total for line in seller_lines), Decimal("0.00")))
        shipping_amount = _shipping_fee(method, quantity)
        seller_quotes.append(
            _SellerQuote(
                seller=seller_lines[0].seller,
                method=method,
                lines=seller_lines,
                item_subtotal=item_subtotal,
                item_quantity=quantity,
                shipping_amount=shipping_amount,
            )
        )

    address_statement = select(CustomerAddress).where(
        CustomerAddress.id == request.shipping_address_id,
        CustomerAddress.user_id == user_id,
    )
    if lock_rows:
        address_statement = address_statement.with_for_update()
    address = session.scalar(address_statement)
    if address is None:
        raise OrderResourceNotFoundError("Shipping address was not found.")

    subtotal = _money(sum((line.line_total for line in lines), Decimal("0.00")))
    shipping_total = _money(
        sum((quote.shipping_amount for quote in seller_quotes), Decimal("0.00"))
    )
    return _CheckoutContext(
        cart=cart,
        address=address,
        lines=tuple(lines),
        seller_quotes=tuple(seller_quotes),
        item_subtotal=subtotal,
        shipping_total=shipping_total,
    )


def preview_checkout(
    session: Session,
    user_id: UUID,
    request: CheckoutPreviewRequest,
) -> CheckoutPreviewRead:
    """Calculate a non-binding, server-priced checkout quote without writes."""
    context = _load_checkout_context(session, user_id, request, lock_rows=False)
    currency = context.cart.currency
    return CheckoutPreviewRead(
        cart_id=context.cart.id,
        currency=currency,
        items=[
            CheckoutItemRead(
                product_id=line.product.id,
                product_name=line.product.name,
                sku=line.product.sku,
                seller_id=line.seller.id,
                quantity=line.quantity,
                unit_price=line.product.unit_price,
                line_total=line.line_total,
                currency=currency,
            )
            for line in context.lines
        ],
        seller_orders=[
            SellerCheckoutQuoteRead(
                seller_id=quote.seller.id,
                shipping_method_id=quote.method.id,
                shipping_method_name=quote.method.method_name,
                item_subtotal=quote.item_subtotal,
                item_quantity=quote.item_quantity,
                shipping_amount=quote.shipping_amount,
                total_amount=quote.total_amount,
                estimated_min_days=quote.method.estimated_min_days,
                estimated_max_days=quote.method.estimated_max_days,
            )
            for quote in context.seller_quotes
        ],
        item_subtotal=context.item_subtotal,
        shipping_total=context.shipping_total,
        total_amount=context.total_amount,
    )


def list_checkout_shipping_options(
    session: Session,
    user_id: UUID,
    cart_id: UUID,
) -> CheckoutShippingOptionsRead:
    """List configured active seller methods for this customer's active cart."""
    cart = session.scalar(
        select(Cart).where(
            Cart.id == cart_id,
            Cart.user_id == user_id,
            Cart.status == "active",
        )
    )
    if cart is None:
        raise OrderResourceNotFoundError("Active cart was not found.")
    rows = session.execute(
        select(CartItem, Product, Category, SellerProfile)
        .join(Product, Product.id == CartItem.product_id)
        .join(Category, Category.id == Product.category_id)
        .join(SellerProfile, SellerProfile.id == Product.seller_id)
        .where(CartItem.cart_id == cart.id)
        .order_by(SellerProfile.id.asc(), Product.id.asc())
    ).all()
    if not rows:
        raise CheckoutConflictError("Cart is empty.")
    seller_ids: set[UUID] = set()
    for item, product, category, seller in rows:
        if (
            item.currency != cart.currency
            or product.currency != cart.currency
            or product.status != "active"
            or not category.is_active
            or seller.application_status != "approved"
        ):
            raise CheckoutConflictError("A cart product is not available for checkout.")
        seller_ids.add(seller.id)
    methods = list(
        session.scalars(
            select(SellerShippingMethod)
            .where(
                SellerShippingMethod.seller_id.in_(seller_ids),
                SellerShippingMethod.currency == cart.currency,
                SellerShippingMethod.is_active.is_(True),
            )
            .order_by(SellerShippingMethod.seller_id.asc(), SellerShippingMethod.method_name.asc())
        ).all()
    )
    methods_by_seller: dict[UUID, list[SellerShippingMethod]] = defaultdict(list)
    for method in methods:
        methods_by_seller[method.seller_id].append(method)
    return CheckoutShippingOptionsRead(
        cart_id=cart.id,
        currency=cart.currency,
        sellers=[
            SellerShippingOptionsRead(
                seller_id=seller_id,
                methods=[
                    SellerShippingMethodOptionRead(
                        id=method.id,
                        method_name=method.method_name,
                        base_fee=method.base_fee,
                        per_item_fee=method.per_item_fee,
                        estimated_min_days=method.estimated_min_days,
                        estimated_max_days=method.estimated_max_days,
                    )
                    for method in methods_by_seller[seller_id]
                ],
            )
            for seller_id in sorted(seller_ids, key=str)
        ],
    )


def submit_checkout(
    session: Session,
    user_id: UUID,
    request: CheckoutPreviewRequest,
    *,
    idempotency_key: UUID,
    reservation_ttl_minutes: int,
) -> OrderRead:
    """Create order snapshots and stock reservations atomically for one active cart."""
    if reservation_ttl_minutes < 1:
        raise CheckoutConflictError("Inventory reservation duration is not configured.")

    # Serialize all checkout attempts for this customer before checking the unique key.
    # This makes simultaneous retries observe the first committed order without a race.
    user = session.scalar(select(User).where(User.id == user_id).with_for_update())
    if user is None or user.account_status != "active":
        raise OrderResourceNotFoundError("Customer account was not found.")
    existing = session.scalar(
        select(CustomerOrder).where(
            CustomerOrder.customer_user_id == user_id,
            CustomerOrder.checkout_idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        return get_customer_order(session, user_id, existing.id)

    context = _load_checkout_context(session, user_id, request, lock_rows=True)
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=reservation_ttl_minutes)
    order = CustomerOrder(
        id=uuid4(),
        customer_user_id=user_id,
        currency=context.cart.currency,
        checkout_idempotency_key=idempotency_key,
        payment_status="pending",
        fulfillment_status="not_started",
        item_subtotal=context.item_subtotal,
        shipping_total=context.shipping_total,
        total_amount=context.total_amount,
    )
    session.add(order)
    address = context.address
    session.add(
        OrderShippingAddress(
            order_id=order.id,
            source_address_id=address.id,
            recipient_name=address.recipient_name,
            recipient_phone=address.recipient_phone,
            country_code=address.country_code,
            region=address.region,
            city=address.city,
            postal_code=address.postal_code,
            address_line1=address.address_line1,
            address_line2=address.address_line2,
        )
    )
    session.flush()

    seller_orders: list[tuple[SellerOrder, _SellerQuote]] = []
    for quote in context.seller_quotes:
        seller_order = SellerOrder(
            id=uuid4(),
            order_id=order.id,
            seller_id=quote.seller.id,
            currency=context.cart.currency,
            shipping_method_id=quote.method.id,
            shipping_method_name_snapshot=quote.method.method_name,
            fulfillment_status="unfulfilled",
            item_subtotal=quote.item_subtotal,
            shipping_amount=quote.shipping_amount,
            total_amount=quote.total_amount,
        )
        session.add(seller_order)
        seller_orders.append((seller_order, quote))
    session.flush()

    reservations: list[InventoryReservation] = []
    for seller_order, quote in seller_orders:
        for line in quote.lines:
            order_item = OrderItem(
                id=uuid4(),
                seller_order_id=seller_order.id,
                seller_id=quote.seller.id,
                currency=context.cart.currency,
                product_id=line.product.id,
                product_name_snapshot=line.product.name,
                sku_snapshot=line.product.sku,
                product_attributes_snapshot=dict(line.product.attributes or {}),
                quantity=line.quantity,
                unit_price_snapshot=line.product.unit_price,
                line_total=line.line_total,
            )
            session.add(order_item)
            line.inventory.reserved_quantity += line.quantity
            reservations.append(
                InventoryReservation(
                    id=uuid4(),
                    order_item_id=order_item.id,
                    product_id=line.product.id,
                    quantity=line.quantity,
                    status="reserved",
                    expires_at=expires_at,
                )
            )
    session.flush()
    session.add_all(reservations)

    attempt_id = uuid4()
    session.add(
        PaymentAttempt(
            id=attempt_id,
            customer_order_id=order.id,
            currency=order.currency,
            provider="sslcommerz",
            merchant_transaction_id=f"PA-{uuid4().hex}",
            idempotency_key=uuid4(),
            amount=order.total_amount,
            status="initiated",
        )
    )
    session.add(
        OrderStatusEvent(
            id=uuid4(),
            status_dimension="payment",
            customer_order_id=order.id,
            seller_order_id=None,
            changed_by_user_id=user_id,
            previous_status=None,
            new_status="pending",
            note="Checkout created; payment not yet verified.",
        )
    )
    session.add(
        OrderStatusEvent(
            id=uuid4(),
            status_dimension="fulfillment",
            customer_order_id=order.id,
            seller_order_id=None,
            changed_by_user_id=user_id,
            previous_status=None,
            new_status="not_started",
            note="Order awaiting payment verification.",
        )
    )
    for seller_order, _ in seller_orders:
        session.add(
            OrderStatusEvent(
                id=uuid4(),
                status_dimension="fulfillment",
                customer_order_id=None,
                seller_order_id=seller_order.id,
                changed_by_user_id=user_id,
                previous_status=None,
                new_status="unfulfilled",
                note="Seller order created; awaiting payment verification.",
            )
        )

    # The active cart is consumed only after every order/reservation object exists.
    context.cart.status = "converted"
    context.cart.updated_at = now
    session.execute(
        delete(CartItem)
        .where(CartItem.cart_id == context.cart.id)
        .execution_options(synchronize_session=False)
    )
    session.flush()
    return get_customer_order(session, user_id, order.id)


def _address_read(snapshot: OrderShippingAddress) -> ShippingAddressSnapshotRead:
    return ShippingAddressSnapshotRead(
        recipient_name=snapshot.recipient_name,
        recipient_phone=snapshot.recipient_phone,
        country_code=snapshot.country_code,
        region=snapshot.region,
        city=snapshot.city,
        postal_code=snapshot.postal_code,
        address_line1=snapshot.address_line1,
        address_line2=snapshot.address_line2,
    )


def _seller_order_read(
    session: Session,
    seller_order: SellerOrder,
    *,
    address: ShippingAddressSnapshotRead | None = None,
) -> SellerOrderRead:
    items = list(
        session.scalars(
            select(OrderItem)
            .where(OrderItem.seller_order_id == seller_order.id)
            .order_by(OrderItem.created_at.asc(), OrderItem.id.asc())
        ).all()
    )
    return SellerOrderRead(
        id=seller_order.id,
        seller_id=seller_order.seller_id,
        currency=seller_order.currency,
        fulfillment_status=seller_order.fulfillment_status,
        shipping_method_name=seller_order.shipping_method_name_snapshot,
        item_subtotal=seller_order.item_subtotal,
        shipping_amount=seller_order.shipping_amount,
        total_amount=seller_order.total_amount,
        carrier=seller_order.carrier,
        tracking_number=seller_order.tracking_number,
        shipped_at=seller_order.shipped_at,
        delivered_at=seller_order.delivered_at,
        items=[
            OrderItemRead(
                id=item.id,
                product_id=item.product_id,
                product_name=item.product_name_snapshot,
                sku=item.sku_snapshot,
                attributes=dict(item.product_attributes_snapshot or {}),
                quantity=item.quantity,
                unit_price=item.unit_price_snapshot,
                line_total=item.line_total,
            )
            for item in items
        ],
        shipping_address=address,
    )


def _customer_order_read(session: Session, order: CustomerOrder) -> OrderRead:
    snapshot = session.get(OrderShippingAddress, order.id)
    if snapshot is None:
        raise CheckoutConflictError("Order shipping snapshot is missing.")
    seller_orders = list(
        session.scalars(
            select(SellerOrder)
            .where(SellerOrder.order_id == order.id)
            .order_by(SellerOrder.seller_id.asc())
        ).all()
    )
    if not seller_orders:
        raise CheckoutConflictError("Order has no seller suborders.")
    payment = session.scalar(
        select(PaymentAttempt)
        .where(PaymentAttempt.customer_order_id == order.id)
        .order_by(PaymentAttempt.initiated_at.desc(), PaymentAttempt.id.desc())
        .limit(1)
    )
    address = _address_read(snapshot)
    return OrderRead(
        id=order.id,
        currency=order.currency,
        payment_status=order.payment_status,
        fulfillment_status=order.fulfillment_status,
        item_subtotal=order.item_subtotal,
        shipping_total=order.shipping_total,
        total_amount=order.total_amount,
        created_at=order.created_at,
        shipping_address=address,
        seller_orders=[_seller_order_read(session, row) for row in seller_orders],
        payment_attempt_id=payment.id if payment else None,
        payment_attempt_status=payment.status if payment else None,
    )


def get_customer_order(session: Session, user_id: UUID, order_id: UUID) -> OrderRead:
    order = session.scalar(
        select(CustomerOrder).where(
            CustomerOrder.id == order_id,
            CustomerOrder.customer_user_id == user_id,
        )
    )
    if order is None:
        raise OrderResourceNotFoundError("Order was not found.")
    return _customer_order_read(session, order)


def list_customer_orders(
    session: Session,
    user_id: UUID,
    *,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[OrderRead], int]:
    total = session.scalar(
        select(func.count(CustomerOrder.id)).where(CustomerOrder.customer_user_id == user_id)
    ) or 0
    orders = list(
        session.scalars(
            select(CustomerOrder)
            .where(CustomerOrder.customer_user_id == user_id)
            .order_by(CustomerOrder.created_at.desc(), CustomerOrder.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return [_customer_order_read(session, order) for order in orders], total


def list_seller_orders(
    session: Session,
    seller_id: UUID,
    *,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[SellerOrderRead], int]:
    scope = SellerOrder.seller_id == seller_id
    total = session.scalar(select(func.count(SellerOrder.id)).where(scope)) or 0
    rows = list(
        session.scalars(
            select(SellerOrder)
            .where(scope)
            .order_by(SellerOrder.created_at.desc(), SellerOrder.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    results = []
    for seller_order in rows:
        parent = session.get(CustomerOrder, seller_order.order_id)
        address = None
        if parent is not None and parent.payment_status == "paid":
            snapshot = session.get(OrderShippingAddress, parent.id)
            if snapshot is not None:
                address = _address_read(snapshot)
        results.append(_seller_order_read(session, seller_order, address=address))
    return results, total


def get_seller_order(
    session: Session,
    seller_id: UUID,
    seller_order_id: UUID,
) -> SellerOrderRead:
    seller_order = session.scalar(
        select(SellerOrder).where(
            SellerOrder.id == seller_order_id,
            SellerOrder.seller_id == seller_id,
        )
    )
    if seller_order is None:
        raise OrderResourceNotFoundError("Seller order was not found.")
    parent = session.get(CustomerOrder, seller_order.order_id)
    address = None
    if parent is not None and parent.payment_status == "paid":
        snapshot = session.get(OrderShippingAddress, parent.id)
        if snapshot is not None:
            address = _address_read(snapshot)
    return _seller_order_read(session, seller_order, address=address)


def aggregate_fulfillment_status(statuses: list[str]) -> str:
    """Apply the deterministic parent fulfillment aggregation in DATABASE_DESIGN.md."""
    if not statuses:
        raise ValueError("At least one seller order is required.")
    terminal = {"delivered", "cancelled", "returned"}
    if all(value == "unfulfilled" for value in statuses):
        return "not_started"
    if all(value == "delivered" for value in statuses):
        return "completed"
    if all(value == "cancelled" for value in statuses):
        return "cancelled"
    if all(value == "returned" for value in statuses):
        return "returned"
    if all(value in terminal for value in statuses):
        return "mixed_terminal"
    if any(value in terminal for value in statuses):
        return "partially_completed"
    if all(value in {"processing", "shipped", "delivered", "cancelled", "returned"} for value in statuses):
        return "in_progress"
    return "in_progress"


def _record_status_event(
    session: Session,
    *,
    dimension: str,
    customer_order_id: UUID | None,
    seller_order_id: UUID | None,
    actor_user_id: UUID,
    previous: str | None,
    new: str,
    note: str,
) -> None:
    session.add(
        OrderStatusEvent(
            id=uuid4(),
            status_dimension=dimension,
            customer_order_id=customer_order_id,
            seller_order_id=seller_order_id,
            changed_by_user_id=actor_user_id,
            previous_status=previous,
            new_status=new,
            note=note,
        )
    )


def cancel_customer_order(
    session: Session,
    user_id: UUID,
    order_id: UUID,
) -> OrderRead:
    """Cancel an unpaid, untouched order and release its reservations atomically."""
    user = session.scalar(select(User).where(User.id == user_id).with_for_update())
    if user is None:
        raise OrderResourceNotFoundError("Order was not found.")
    order = session.scalar(
        select(CustomerOrder)
        .where(CustomerOrder.id == order_id, CustomerOrder.customer_user_id == user_id)
        .with_for_update()
    )
    if order is None:
        raise OrderResourceNotFoundError("Order was not found.")
    if order.payment_status != "pending":
        raise OrderTransitionError("Only an unpaid pending order can be cancelled.")
    seller_orders = list(
        session.scalars(
            select(SellerOrder)
            .where(SellerOrder.order_id == order.id)
            .order_by(SellerOrder.id.asc())
            .with_for_update()
        ).all()
    )
    if not seller_orders or any(row.fulfillment_status != "unfulfilled" for row in seller_orders):
        raise OrderTransitionError("Order can no longer be cancelled by the customer.")
    seller_order_ids = [row.id for row in seller_orders]
    order_items = list(
        session.scalars(
            select(OrderItem)
            .where(OrderItem.seller_order_id.in_(seller_order_ids))
            .order_by(OrderItem.product_id.asc(), OrderItem.id.asc())
        ).all()
    )
    item_ids = [item.id for item in order_items]
    reservations = list(
        session.scalars(
            select(InventoryReservation)
            .where(InventoryReservation.order_item_id.in_(item_ids))
            .order_by(InventoryReservation.product_id.asc(), InventoryReservation.id.asc())
            .with_for_update()
        ).all()
    )
    reservation_by_item = {reservation.order_item_id: reservation for reservation in reservations}
    if len(reservation_by_item) != len(order_items):
        raise CheckoutConflictError("Order reservation records are incomplete.")
    products = sorted({item.product_id for item in order_items}, key=str)
    inventories = {
        row.product_id: row
        for row in session.scalars(
            select(Inventory)
            .where(Inventory.product_id.in_(products))
            .order_by(Inventory.product_id.asc())
            .with_for_update()
        ).all()
    }
    for item in order_items:
        reservation = reservation_by_item[item.id]
        inventory = inventories.get(item.product_id)
        if (
            inventory is None
            or reservation.status != "reserved"
            or reservation.product_id != item.product_id
            or reservation.quantity != item.quantity
            or inventory.reserved_quantity < reservation.quantity
        ):
            raise CheckoutConflictError("Order reservation and inventory quantities do not match.")
        inventory.reserved_quantity -= reservation.quantity
        reservation.status = "released"

    old_payment = order.payment_status
    order.payment_status = "cancelled"
    _record_status_event(
        session,
        dimension="payment",
        customer_order_id=order.id,
        seller_order_id=None,
        actor_user_id=user_id,
        previous=old_payment,
        new="cancelled",
        note="Customer cancelled before payment verification.",
    )
    for seller_order in seller_orders:
        seller_order.fulfillment_status = "cancelled"
        _record_status_event(
            session,
            dimension="fulfillment",
            customer_order_id=None,
            seller_order_id=seller_order.id,
            actor_user_id=user_id,
            previous="unfulfilled",
            new="cancelled",
            note="Unpaid parent order cancelled by customer.",
        )
    old_fulfillment = order.fulfillment_status
    new_fulfillment = aggregate_fulfillment_status(
        [seller_order.fulfillment_status for seller_order in seller_orders]
    )
    order.fulfillment_status = new_fulfillment
    if old_fulfillment != new_fulfillment:
        _record_status_event(
            session,
            dimension="fulfillment",
            customer_order_id=order.id,
            seller_order_id=None,
            actor_user_id=user_id,
            previous=old_fulfillment,
            new=new_fulfillment,
            note="Parent fulfillment recalculated after cancellation.",
        )
    attempts = list(
        session.scalars(
            select(PaymentAttempt)
            .where(PaymentAttempt.customer_order_id == order.id)
            .order_by(PaymentAttempt.id.asc())
            .with_for_update()
        ).all()
    )
    for attempt in attempts:
        if attempt.status in {"initiated", "pending"}:
            attempt.status = "cancelled"
    session.flush()
    return _customer_order_read(session, order)


def update_seller_fulfillment(
    session: Session,
    seller_id: UUID,
    seller_order_id: UUID,
    actor_user_id: UUID,
    *,
    new_status: str,
    carrier: str | None = None,
    tracking_number: str | None = None,
) -> SellerOrderRead:
    """Apply an owned seller fulfillment transition under the parent order lock."""
    visible = session.scalar(
        select(SellerOrder).where(
            SellerOrder.id == seller_order_id,
            SellerOrder.seller_id == seller_id,
        )
    )
    if visible is None:
        raise OrderResourceNotFoundError("Seller order was not found.")
    order = session.scalar(
        select(CustomerOrder)
        .where(CustomerOrder.id == visible.order_id)
        .with_for_update()
    )
    seller_order = session.scalar(
        select(SellerOrder)
        .where(
            SellerOrder.id == seller_order_id,
            SellerOrder.seller_id == seller_id,
            SellerOrder.order_id == visible.order_id,
        )
        .with_for_update()
    )
    if order is None or seller_order is None:
        raise OrderResourceNotFoundError("Seller order was not found.")
    if order.payment_status != "paid":
        raise OrderTransitionError("Seller fulfillment is unavailable until payment is verified.")
    allowed = {
        "unfulfilled": "processing",
        "processing": "shipped",
        "shipped": "delivered",
    }
    old_status = seller_order.fulfillment_status
    if allowed.get(old_status) != new_status:
        raise OrderTransitionError("Seller order fulfillment transition is not allowed.")
    if new_status == "shipped":
        if not carrier or not carrier.strip() or not tracking_number or not tracking_number.strip():
            raise OrderTransitionError("Carrier and tracking number are required when shipping.")
        seller_order.carrier = carrier.strip()
        seller_order.tracking_number = tracking_number.strip()
        seller_order.shipped_at = datetime.now(timezone.utc)
    if new_status == "delivered":
        seller_order.delivered_at = datetime.now(timezone.utc)
    seller_order.fulfillment_status = new_status
    _record_status_event(
        session,
        dimension="fulfillment",
        customer_order_id=None,
        seller_order_id=seller_order.id,
        actor_user_id=actor_user_id,
        previous=old_status,
        new=new_status,
        note=f"Seller recorded order as {new_status}.",
    )
    all_seller_orders = list(
        session.scalars(
            select(SellerOrder)
            .where(SellerOrder.order_id == order.id)
            .order_by(SellerOrder.id.asc())
            .with_for_update()
        ).all()
    )
    old_parent = order.fulfillment_status
    new_parent = aggregate_fulfillment_status(
        [row.fulfillment_status for row in all_seller_orders]
    )
    order.fulfillment_status = new_parent
    if old_parent != new_parent:
        _record_status_event(
            session,
            dimension="fulfillment",
            customer_order_id=order.id,
            seller_order_id=None,
            actor_user_id=actor_user_id,
            previous=old_parent,
            new=new_parent,
            note="Parent fulfillment recalculated from seller orders.",
        )
    session.flush()
    address = None
    if order.payment_status == "paid":
        snapshot = session.get(OrderShippingAddress, order.id)
        if snapshot is not None:
            address = _address_read(snapshot)
    return _seller_order_read(session, seller_order, address=address)
