"""Central SQLAlchemy model registry.

Importing this package loads every mapped class into Base.metadata so Alembic
can discover the full schema without opening a database connection.
"""

from app.models.base import Base
from app.models.identity import (
    CustomerAddress,
    Role,
    SellerProfile,
    SellerStatusHistory,
    User,
    UserRole,
)
from app.models.catalog import Category, Inventory, Product, ProductImage, ProductReview
from app.models.cart import Cart, CartItem, SellerShippingMethod
from app.models.orders import (
    CustomerOrder,
    InventoryReservation,
    OrderItem,
    OrderShippingAddress,
    OrderStatusEvent,
    SellerOrder,
)
from app.models.payments import PaymentAttempt, PaymentNotification
from app.models.messaging import Conversation, ConversationParticipant, Message
from app.models.audit import AuditEvent, AuthSession


__all__ = [
    "AuditEvent",
    "AuthSession",
    "Base",
    "Cart",
    "CartItem",
    "Category",
    "Conversation",
    "ConversationParticipant",
    "CustomerAddress",
    "CustomerOrder",
    "Inventory",
    "InventoryReservation",
    "Message",
    "OrderItem",
    "OrderShippingAddress",
    "OrderStatusEvent",
    "PaymentAttempt",
    "PaymentNotification",
    "Product",
    "ProductImage",
    "ProductReview",
    "Role",
    "SellerOrder",
    "SellerProfile",
    "SellerShippingMethod",
    "SellerStatusHistory",
    "User",
    "UserRole",
]
