"""Create the initial PinkAnt schema.

Revision ID: c2d2a1f9e73b
Revises:
Create Date: 2026-12-17
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "c2d2a1f9e73b"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create all PinkAnt tables and indexes from the approved ORM metadata."""
    op.create_table('categories',
    sa.Column('parent_id', sa.UUID(), nullable=True),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('slug', sa.String(length=140), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('sort_order', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('lower(btrim(slug)) = slug', name=op.f('ck_categories_slug_lowercase')),
    sa.CheckConstraint('parent_id IS NULL OR parent_id <> id', name=op.f('ck_categories_not_own_parent')),
    sa.CheckConstraint('sort_order >= 0', name=op.f('ck_categories_sort_order_nonnegative')),
    sa.ForeignKeyConstraint(['parent_id'], ['categories.id'], name=op.f('fk_categories_parent'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_categories')),
    sa.UniqueConstraint('slug', name='slug')
    )
    op.create_table('roles',
    sa.Column('role_code', sa.String(length=20), nullable=False),
    sa.Column('description', sa.String(length=160), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('role_code', name=op.f('pk_roles'))
    )
    op.create_table('users',
    sa.Column('email', sa.String(length=320), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('display_name', sa.String(length=120), nullable=False),
    sa.Column('phone', sa.String(length=32), nullable=True),
    sa.Column('account_status', sa.String(length=24), server_default=sa.text("'active'"), nullable=False),
    sa.Column('email_verified_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("account_status IN ('pending_verification', 'active', 'disabled')", name=op.f('ck_users_account_status')),
    sa.CheckConstraint('email = lower(btrim(email))', name=op.f('ck_users_email_lowercase')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
    sa.UniqueConstraint('email', name='email')
    )
    op.create_table('audit_events',
    sa.Column('actor_user_id', sa.UUID(), nullable=True),
    sa.Column('action', sa.String(length=100), nullable=False),
    sa.Column('entity_type', sa.String(length=80), nullable=False),
    sa.Column('entity_id', sa.UUID(), nullable=True),
    sa.Column('request_id', sa.UUID(), nullable=True),
    sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.CheckConstraint("jsonb_typeof(metadata) = 'object'", name=op.f('ck_audit_events_metadata_object')),
    sa.ForeignKeyConstraint(['actor_user_id'], ['users.id'], name=op.f('fk_audit_events_actor'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_audit_events'))
    )
    op.create_table('auth_sessions',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('token_hash', sa.CHAR(length=64), nullable=False),
    sa.Column('family_id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('replaced_by_session_id', sa.UUID(), nullable=True),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.CheckConstraint('expires_at > created_at', name=op.f('ck_auth_sessions_expiry_after_creation')),
    sa.ForeignKeyConstraint(['replaced_by_session_id'], ['auth_sessions.id'], name=op.f('fk_auth_sessions_replaced_by'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_auth_sessions_user'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_auth_sessions')),
    sa.UniqueConstraint('token_hash', name=op.f('uq_auth_sessions_token_hash'))
    )
    op.create_table('carts',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('currency', sa.CHAR(length=3), nullable=False),
    sa.Column('status', sa.String(length=16), server_default=sa.text("'active'"), nullable=False),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("currency IN ('BDT', 'USD')", name=op.f('ck_carts_currency')),
    sa.CheckConstraint("status IN ('active', 'converted', 'abandoned')", name=op.f('ck_carts_status')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_carts_user'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_carts')),
    sa.UniqueConstraint('id', 'currency', name='uq_carts_id_currency')
    )
    op.create_table('customer_addresses',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('label', sa.String(length=40), nullable=True),
    sa.Column('recipient_name', sa.String(length=120), nullable=False),
    sa.Column('recipient_phone', sa.String(length=32), nullable=False),
    sa.Column('country_code', sa.CHAR(length=2), nullable=False),
    sa.Column('region', sa.String(length=100), nullable=True),
    sa.Column('city', sa.String(length=100), nullable=False),
    sa.Column('postal_code', sa.String(length=24), nullable=True),
    sa.Column('address_line1', sa.String(length=240), nullable=False),
    sa.Column('address_line2', sa.String(length=240), nullable=True),
    sa.Column('is_default', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_customer_addresses_user'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_customer_addresses'))
    )
    op.create_table('customer_orders',
    sa.Column('customer_user_id', sa.UUID(), nullable=False),
    sa.Column('currency', sa.CHAR(length=3), nullable=False),
    sa.Column('checkout_idempotency_key', sa.UUID(), nullable=False),
    sa.Column('payment_status', sa.String(length=16), server_default=sa.text("'pending'"), nullable=False),
    sa.Column('fulfillment_status', sa.String(length=24), server_default=sa.text("'not_started'"), nullable=False),
    sa.Column('item_subtotal', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('shipping_total', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('total_amount', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("currency IN ('BDT', 'USD')", name=op.f('ck_customer_orders_currency')),
    sa.CheckConstraint("fulfillment_status IN ('not_started', 'in_progress', 'partially_completed', 'completed', 'cancelled', 'returned', 'mixed_terminal')", name=op.f('ck_customer_orders_fulfillment_status')),
    sa.CheckConstraint("payment_status IN ('pending', 'paid', 'failed', 'cancelled')", name=op.f('ck_customer_orders_payment_status')),
    sa.CheckConstraint('item_subtotal > 0', name=op.f('ck_customer_orders_subtotal_positive')),
    sa.CheckConstraint('shipping_total >= 0', name=op.f('ck_customer_orders_shipping_nonnegative')),
    sa.CheckConstraint('total_amount = item_subtotal + shipping_total AND total_amount > 0', name=op.f('ck_customer_orders_total_matches_components')),
    sa.ForeignKeyConstraint(['customer_user_id'], ['users.id'], name=op.f('fk_customer_orders_customer'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_customer_orders')),
    sa.UniqueConstraint('customer_user_id', 'checkout_idempotency_key', name='customer_checkout_key'),
    sa.UniqueConstraint('id', 'currency', name='uq_customer_orders_id_currency')
    )
    op.create_table('seller_profiles',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('business_name', sa.String(length=160), nullable=False),
    sa.Column('public_name', sa.String(length=120), nullable=False),
    sa.Column('application_status', sa.String(length=20), server_default=sa.text("'pending'"), nullable=False),
    sa.Column('application_note', sa.Text(), nullable=True),
    sa.Column('applied_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('reviewed_by_user_id', sa.UUID(), nullable=True),
    sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('decision_note', sa.Text(), nullable=True),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("(application_status = 'pending' AND reviewed_by_user_id IS NULL AND reviewed_at IS NULL) OR (application_status IN ('approved', 'rejected', 'suspended') AND reviewed_by_user_id IS NOT NULL AND reviewed_at IS NOT NULL)", name=op.f('ck_seller_profiles_review_state')),
    sa.CheckConstraint("application_status IN ('pending', 'approved', 'rejected', 'suspended')", name=op.f('ck_seller_profiles_application_status')),
    sa.ForeignKeyConstraint(['reviewed_by_user_id'], ['users.id'], name=op.f('fk_seller_profiles_reviewed_by'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_seller_profiles_user'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_seller_profiles')),
    sa.UniqueConstraint('user_id', name='user')
    )
    op.create_table('user_roles',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('role_code', sa.String(length=20), nullable=False),
    sa.Column('granted_by_user_id', sa.UUID(), nullable=True),
    sa.Column('granted_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['granted_by_user_id'], ['users.id'], name=op.f('fk_user_roles_granted_by'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['role_code'], ['roles.role_code'], name=op.f('fk_user_roles_role'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_user_roles_user'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', 'role_code', name='user_role')
    )
    op.create_table('order_shipping_addresses',
    sa.Column('order_id', sa.UUID(), nullable=False),
    sa.Column('source_address_id', sa.UUID(), nullable=True),
    sa.Column('recipient_name', sa.String(length=120), nullable=False),
    sa.Column('recipient_phone', sa.String(length=32), nullable=False),
    sa.Column('country_code', sa.CHAR(length=2), nullable=False),
    sa.Column('region', sa.String(length=100), nullable=True),
    sa.Column('city', sa.String(length=100), nullable=False),
    sa.Column('postal_code', sa.String(length=24), nullable=True),
    sa.Column('address_line1', sa.String(length=240), nullable=False),
    sa.Column('address_line2', sa.String(length=240), nullable=True),
    sa.Column('snapshot_created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['order_id'], ['customer_orders.id'], name=op.f('fk_order_shipping_addresses_order'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['source_address_id'], ['customer_addresses.id'], name=op.f('fk_order_shipping_addresses_source_address'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('order_id', name=op.f('pk_order_shipping_addresses'))
    )
    op.create_table('payment_attempts',
    sa.Column('customer_order_id', sa.UUID(), nullable=False),
    sa.Column('currency', sa.CHAR(length=3), nullable=False),
    sa.Column('provider', sa.String(length=24), server_default=sa.text("'sslcommerz'"), nullable=False),
    sa.Column('merchant_transaction_id', sa.String(length=80), nullable=False),
    sa.Column('provider_transaction_id', sa.String(length=120), nullable=True),
    sa.Column('idempotency_key', sa.UUID(), nullable=False),
    sa.Column('amount', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('status', sa.String(length=24), server_default=sa.text("'initiated'"), nullable=False),
    sa.Column('initiated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('verified_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.CheckConstraint("provider = 'sslcommerz'", name=op.f('ck_payment_attempts_provider')),
    sa.CheckConstraint("status <> 'succeeded' OR (verified_at IS NOT NULL AND provider_transaction_id IS NOT NULL)", name=op.f('ck_payment_attempts_succeeded_verified')),
    sa.CheckConstraint("status IN ('initiated', 'pending', 'succeeded', 'failed', 'cancelled', 'verification_failed')", name=op.f('ck_payment_attempts_status')),
    sa.CheckConstraint('amount > 0', name=op.f('ck_payment_attempts_amount_positive')),
    sa.ForeignKeyConstraint(['customer_order_id', 'currency'], ['customer_orders.id', 'customer_orders.currency'], name=op.f('fk_payment_attempts_customer_order_currency'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_payment_attempts')),
    sa.UniqueConstraint('idempotency_key', name='idempotency_key'),
    sa.UniqueConstraint('merchant_transaction_id', name='merchant_transaction'),
    sa.UniqueConstraint('provider_transaction_id', name='provider_transaction')
    )
    op.create_table('products',
    sa.Column('seller_id', sa.UUID(), nullable=False),
    sa.Column('category_id', sa.UUID(), nullable=False),
    sa.Column('sku', sa.String(length=80), nullable=False),
    sa.Column('slug', sa.String(length=160), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('description', sa.Text(), server_default=sa.text("''"), nullable=False),
    sa.Column('attributes', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.Column('unit_price', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('currency', sa.CHAR(length=3), nullable=False),
    sa.Column('status', sa.String(length=16), server_default=sa.text("'draft'"), nullable=False),
    sa.Column('rating_average', sa.Numeric(precision=3, scale=2), server_default=sa.text('0'), nullable=False),
    sa.Column('rating_count', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('search_document', postgresql.TSVECTOR(), sa.Computed("to_tsvector('simple'::regconfig, coalesce(name, '') || ' ' || coalesce(description, ''))", persisted=True), nullable=False),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("currency IN ('BDT', 'USD')", name=op.f('ck_products_currency')),
    sa.CheckConstraint("jsonb_typeof(attributes) = 'object'", name=op.f('ck_products_attributes_object')),
    sa.CheckConstraint("status IN ('draft', 'active', 'archived')", name=op.f('ck_products_status')),
    sa.CheckConstraint('lower(btrim(sku)) = sku', name=op.f('ck_products_sku_lowercase')),
    sa.CheckConstraint('lower(btrim(slug)) = slug', name=op.f('ck_products_slug_lowercase')),
    sa.CheckConstraint('rating_average >= 0 AND rating_average <= 5', name=op.f('ck_products_rating_range')),
    sa.CheckConstraint('rating_count >= 0 AND (rating_count <> 0 OR rating_average = 0)', name=op.f('ck_products_rating_count_average')),
    sa.CheckConstraint('unit_price > 0', name=op.f('ck_products_price_positive')),
    sa.ForeignKeyConstraint(['category_id'], ['categories.id'], name=op.f('fk_products_category'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['seller_id'], ['seller_profiles.id'], name=op.f('fk_products_seller'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_products')),
    sa.UniqueConstraint('id', 'currency', name='uq_products_id_currency'),
    sa.UniqueConstraint('id', 'seller_id', 'currency', name='uq_products_id_seller_currency'),
    sa.UniqueConstraint('seller_id', 'sku', name='seller_sku'),
    sa.UniqueConstraint('seller_id', 'slug', name='seller_slug')
    )
    op.create_table('seller_shipping_methods',
    sa.Column('seller_id', sa.UUID(), nullable=False),
    sa.Column('currency', sa.CHAR(length=3), nullable=False),
    sa.Column('method_name', sa.String(length=100), nullable=False),
    sa.Column('base_fee', sa.Numeric(precision=12, scale=2), server_default=sa.text('0'), nullable=False),
    sa.Column('per_item_fee', sa.Numeric(precision=12, scale=2), server_default=sa.text('0'), nullable=False),
    sa.Column('estimated_min_days', sa.SmallInteger(), nullable=False),
    sa.Column('estimated_max_days', sa.SmallInteger(), nullable=False),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("currency IN ('BDT', 'USD')", name=op.f('ck_seller_shipping_methods_currency')),
    sa.CheckConstraint('base_fee >= 0', name=op.f('ck_seller_shipping_methods_base_fee_nonnegative')),
    sa.CheckConstraint('estimated_max_days >= estimated_min_days', name=op.f('ck_seller_shipping_methods_days_ordered')),
    sa.CheckConstraint('estimated_min_days >= 0', name=op.f('ck_seller_shipping_methods_min_days_nonnegative')),
    sa.CheckConstraint('per_item_fee >= 0', name=op.f('ck_seller_shipping_methods_per_item_fee_nonnegative')),
    sa.ForeignKeyConstraint(['seller_id'], ['seller_profiles.id'], name=op.f('fk_seller_shipping_methods_seller'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_seller_shipping_methods')),
    sa.UniqueConstraint('id', 'seller_id', 'currency', name='uq_seller_shipping_methods_id_seller_currency'),
    sa.UniqueConstraint('seller_id', 'method_name', 'currency', name='seller_method_currency')
    )
    op.create_table('seller_status_history',
    sa.Column('seller_profile_id', sa.UUID(), nullable=False),
    sa.Column('from_status', sa.String(length=20), nullable=True),
    sa.Column('to_status', sa.String(length=20), nullable=False),
    sa.Column('changed_by_user_id', sa.UUID(), nullable=True),
    sa.Column('reason', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.CheckConstraint("from_status IS NOT NULL OR to_status = 'pending'", name=op.f('ck_seller_status_history_initial_status_pending')),
    sa.CheckConstraint("from_status IS NULL OR from_status IN ('pending', 'approved', 'rejected', 'suspended')", name=op.f('ck_seller_status_history_from_status')),
    sa.CheckConstraint("to_status IN ('pending', 'approved', 'rejected', 'suspended')", name=op.f('ck_seller_status_history_to_status')),
    sa.CheckConstraint('from_status IS NULL OR from_status <> to_status', name=op.f('ck_seller_status_history_different_status')),
    sa.ForeignKeyConstraint(['changed_by_user_id'], ['users.id'], name=op.f('fk_seller_status_history_changed_by'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['seller_profile_id'], ['seller_profiles.id'], name=op.f('fk_seller_status_history_seller_profile'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_seller_status_history'))
    )
    op.create_table('cart_items',
    sa.Column('cart_id', sa.UUID(), nullable=False),
    sa.Column('currency', sa.CHAR(length=3), nullable=False),
    sa.Column('product_id', sa.UUID(), nullable=False),
    sa.Column('quantity', sa.Integer(), nullable=False),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('quantity > 0', name=op.f('ck_cart_items_quantity_positive')),
    sa.ForeignKeyConstraint(['cart_id', 'currency'], ['carts.id', 'carts.currency'], name=op.f('fk_cart_items_cart_currency'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['product_id', 'currency'], ['products.id', 'products.currency'], name=op.f('fk_cart_items_product_currency'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_cart_items')),
    sa.UniqueConstraint('cart_id', 'product_id', name='cart_product')
    )
    op.create_table('conversations',
    sa.Column('created_by_user_id', sa.UUID(), nullable=False),
    sa.Column('product_id', sa.UUID(), nullable=True),
    sa.Column('customer_order_id', sa.UUID(), nullable=True),
    sa.Column('subject', sa.String(length=200), nullable=False),
    sa.Column('status', sa.String(length=16), server_default=sa.text("'open'"), nullable=False),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('open', 'closed')", name=op.f('ck_conversations_status')),
    sa.ForeignKeyConstraint(['created_by_user_id'], ['users.id'], name=op.f('fk_conversations_created_by'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['customer_order_id'], ['customer_orders.id'], name=op.f('fk_conversations_customer_order'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['product_id'], ['products.id'], name=op.f('fk_conversations_product'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_conversations'))
    )
    op.create_table('inventory',
    sa.Column('product_id', sa.UUID(), nullable=False),
    sa.Column('stock_on_hand', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('reserved_quantity', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('reserved_quantity >= 0 AND reserved_quantity <= stock_on_hand', name=op.f('ck_inventory_reserved_quantity_bounds')),
    sa.CheckConstraint('stock_on_hand >= 0', name=op.f('ck_inventory_stock_nonnegative')),
    sa.ForeignKeyConstraint(['product_id'], ['products.id'], name=op.f('fk_inventory_product'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('product_id', name=op.f('pk_inventory'))
    )
    op.create_table('payment_notifications',
    sa.Column('payment_attempt_id', sa.UUID(), nullable=False),
    sa.Column('source', sa.String(length=16), nullable=False),
    sa.Column('payload_fingerprint', sa.CHAR(length=64), nullable=False),
    sa.Column('provider_transaction_id', sa.String(length=120), nullable=True),
    sa.Column('verification_result', sa.String(length=20), nullable=False),
    sa.Column('received_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('processed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('safe_error_code', sa.String(length=80), nullable=True),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.CheckConstraint("(verification_result = 'received' AND processed_at IS NULL) OR (verification_result IN ('verified', 'rejected', 'error') AND processed_at IS NOT NULL)", name=op.f('ck_payment_notifications_processed_state')),
    sa.CheckConstraint("source IN ('ipn', 'return', 'server_query')", name=op.f('ck_payment_notifications_source')),
    sa.CheckConstraint("verification_result IN ('received', 'verified', 'rejected', 'error')", name=op.f('ck_payment_notifications_verification_result')),
    sa.ForeignKeyConstraint(['payment_attempt_id'], ['payment_attempts.id'], name=op.f('fk_payment_notifications_payment_attempt'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_payment_notifications')),
    sa.UniqueConstraint('payment_attempt_id', 'payload_fingerprint', name='attempt_fingerprint')
    )
    op.create_table('product_images',
    sa.Column('product_id', sa.UUID(), nullable=False),
    sa.Column('storage_key', sa.String(length=500), nullable=False),
    sa.Column('alt_text', sa.String(length=240), nullable=False),
    sa.Column('sort_order', sa.SmallInteger(), server_default=sa.text('0'), nullable=False),
    sa.Column('is_primary', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('sort_order >= 0', name=op.f('ck_product_images_sort_order_nonnegative')),
    sa.ForeignKeyConstraint(['product_id'], ['products.id'], name=op.f('fk_product_images_product'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_product_images')),
    sa.UniqueConstraint('product_id', 'sort_order', name='product_sort_order'),
    sa.UniqueConstraint('storage_key', name=op.f('uq_product_images_storage_key'))
    )
    op.create_table('seller_orders',
    sa.Column('order_id', sa.UUID(), nullable=False),
    sa.Column('seller_id', sa.UUID(), nullable=False),
    sa.Column('currency', sa.CHAR(length=3), nullable=False),
    sa.Column('shipping_method_id', sa.UUID(), nullable=False),
    sa.Column('shipping_method_name_snapshot', sa.String(length=100), nullable=False),
    sa.Column('fulfillment_status', sa.String(length=20), server_default=sa.text("'unfulfilled'"), nullable=False),
    sa.Column('item_subtotal', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('shipping_amount', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('total_amount', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('carrier', sa.String(length=100), nullable=True),
    sa.Column('tracking_number', sa.String(length=160), nullable=True),
    sa.Column('shipped_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('delivered_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("fulfillment_status IN ('unfulfilled', 'processing', 'shipped', 'delivered', 'cancelled', 'returned')", name=op.f('ck_seller_orders_fulfillment_status')),
    sa.CheckConstraint('item_subtotal > 0', name=op.f('ck_seller_orders_subtotal_positive')),
    sa.CheckConstraint('shipping_amount >= 0', name=op.f('ck_seller_orders_shipping_nonnegative')),
    sa.CheckConstraint('total_amount = item_subtotal + shipping_amount', name=op.f('ck_seller_orders_total_matches_components')),
    sa.ForeignKeyConstraint(['order_id', 'currency'], ['customer_orders.id', 'customer_orders.currency'], name=op.f('fk_seller_orders_order_currency'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['seller_id'], ['seller_profiles.id'], name=op.f('fk_seller_orders_seller'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['shipping_method_id', 'seller_id', 'currency'], ['seller_shipping_methods.id', 'seller_shipping_methods.seller_id', 'seller_shipping_methods.currency'], name=op.f('fk_seller_orders_shipping_method_seller_currency'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_seller_orders')),
    sa.UniqueConstraint('id', 'seller_id', 'currency', name='uq_seller_orders_id_seller_currency'),
    sa.UniqueConstraint('order_id', 'seller_id', name='order_seller')
    )
    op.create_table('conversation_participants',
    sa.Column('conversation_id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('participant_type', sa.String(length=16), nullable=False),
    sa.Column('joined_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('last_read_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.CheckConstraint("participant_type IN ('customer', 'seller', 'support')", name=op.f('ck_conversation_participants_participant_type')),
    sa.ForeignKeyConstraint(['conversation_id'], ['conversations.id'], name=op.f('fk_conversation_participants_conversation'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_conversation_participants_user'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_conversation_participants')),
    sa.UniqueConstraint('conversation_id', 'user_id', name='conversation_user')
    )
    op.create_table('order_items',
    sa.Column('seller_order_id', sa.UUID(), nullable=False),
    sa.Column('seller_id', sa.UUID(), nullable=False),
    sa.Column('currency', sa.CHAR(length=3), nullable=False),
    sa.Column('product_id', sa.UUID(), nullable=False),
    sa.Column('product_name_snapshot', sa.String(length=200), nullable=False),
    sa.Column('sku_snapshot', sa.String(length=80), nullable=False),
    sa.Column('product_attributes_snapshot', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.Column('quantity', sa.Integer(), nullable=False),
    sa.Column('unit_price_snapshot', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('line_total', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.CheckConstraint("jsonb_typeof(product_attributes_snapshot) = 'object'", name=op.f('ck_order_items_attributes_snapshot_object')),
    sa.CheckConstraint('line_total = unit_price_snapshot * quantity', name=op.f('ck_order_items_line_total_matches')),
    sa.CheckConstraint('quantity > 0', name=op.f('ck_order_items_quantity_positive')),
    sa.CheckConstraint('unit_price_snapshot > 0', name=op.f('ck_order_items_unit_price_positive')),
    sa.ForeignKeyConstraint(['product_id', 'seller_id', 'currency'], ['products.id', 'products.seller_id', 'products.currency'], name=op.f('fk_order_items_product_seller_currency'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['seller_order_id', 'seller_id', 'currency'], ['seller_orders.id', 'seller_orders.seller_id', 'seller_orders.currency'], name=op.f('fk_order_items_seller_order_seller_currency'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_order_items')),
    sa.UniqueConstraint('id', 'product_id', name='id_product')
    )
    op.create_table('order_status_events',
    sa.Column('status_dimension', sa.String(length=16), nullable=False),
    sa.Column('customer_order_id', sa.UUID(), nullable=True),
    sa.Column('seller_order_id', sa.UUID(), nullable=True),
    sa.Column('changed_by_user_id', sa.UUID(), nullable=True),
    sa.Column('previous_status', sa.String(length=24), nullable=True),
    sa.Column('new_status', sa.String(length=24), nullable=False),
    sa.Column('note', sa.Text(), nullable=True),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("(status_dimension = 'payment' AND customer_order_id IS NOT NULL AND seller_order_id IS NULL AND new_status IN ('pending', 'paid', 'failed', 'cancelled') AND (previous_status IS NULL OR previous_status IN ('pending', 'paid', 'failed', 'cancelled'))) OR (status_dimension = 'fulfillment' AND customer_order_id IS NOT NULL AND seller_order_id IS NULL AND new_status IN ('not_started', 'in_progress', 'partially_completed', 'completed', 'cancelled', 'returned', 'mixed_terminal') AND (previous_status IS NULL OR previous_status IN ('not_started', 'in_progress', 'partially_completed', 'completed', 'cancelled', 'returned', 'mixed_terminal'))) OR (status_dimension = 'fulfillment' AND seller_order_id IS NOT NULL AND customer_order_id IS NULL AND new_status IN ('unfulfilled', 'processing', 'shipped', 'delivered', 'cancelled', 'returned') AND (previous_status IS NULL OR previous_status IN ('unfulfilled', 'processing', 'shipped', 'delivered', 'cancelled', 'returned')))", name=op.f('ck_order_status_events_status_domain_by_dimension')),
    sa.CheckConstraint("status_dimension IN ('payment', 'fulfillment')", name=op.f('ck_order_status_events_status_dimension')),
    sa.CheckConstraint('(customer_order_id IS NOT NULL AND seller_order_id IS NULL) OR (customer_order_id IS NULL AND seller_order_id IS NOT NULL)', name=op.f('ck_order_status_events_exactly_one_order')),
    sa.CheckConstraint('previous_status IS NULL OR previous_status <> new_status', name=op.f('ck_order_status_events_different_status')),
    sa.ForeignKeyConstraint(['changed_by_user_id'], ['users.id'], name=op.f('fk_order_status_events_changed_by'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['customer_order_id'], ['customer_orders.id'], name=op.f('fk_order_status_events_customer_order'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['seller_order_id'], ['seller_orders.id'], name=op.f('fk_order_status_events_seller_order'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_order_status_events'))
    )
    op.create_table('inventory_reservations',
    sa.Column('order_item_id', sa.UUID(), nullable=False),
    sa.Column('product_id', sa.UUID(), nullable=False),
    sa.Column('quantity', sa.Integer(), nullable=False),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status <> 'reserved' OR expires_at IS NOT NULL", name=op.f('ck_inventory_reservations_reserved_has_expiry')),
    sa.CheckConstraint("status IN ('reserved', 'consumed', 'released', 'expired')", name=op.f('ck_inventory_reservations_status')),
    sa.CheckConstraint('expires_at IS NULL OR expires_at > created_at', name=op.f('ck_inventory_reservations_expiry_after_creation')),
    sa.CheckConstraint('quantity > 0', name=op.f('ck_inventory_reservations_quantity_positive')),
    sa.ForeignKeyConstraint(['order_item_id', 'product_id'], ['order_items.id', 'order_items.product_id'], name=op.f('fk_inventory_reservations_order_item_product'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['product_id'], ['inventory.product_id'], name=op.f('fk_inventory_reservations_inventory_product'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_inventory_reservations')),
    sa.UniqueConstraint('order_item_id', name='uq_inventory_reservations_order_item_id')
    )
    op.create_table('messages',
    sa.Column('conversation_id', sa.UUID(), nullable=False),
    sa.Column('sender_user_id', sa.UUID(), nullable=False),
    sa.Column('body', sa.Text(), nullable=False),
    sa.Column('edited_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('redacted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('edited_at IS NULL OR edited_at >= created_at', name=op.f('ck_messages_edited_after_created')),
    sa.CheckConstraint('length(btrim(body)) > 0', name=op.f('ck_messages_body_nonempty')),
    sa.CheckConstraint('redacted_at IS NULL OR redacted_at >= created_at', name=op.f('ck_messages_redacted_after_created')),
    sa.ForeignKeyConstraint(['conversation_id', 'sender_user_id'], ['conversation_participants.conversation_id', 'conversation_participants.user_id'], name=op.f('fk_messages_sender_participant'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['sender_user_id'], ['users.id'], name=op.f('fk_messages_sender'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_messages'))
    )
    op.create_table('product_reviews',
    sa.Column('order_item_id', sa.UUID(), nullable=False),
    sa.Column('product_id', sa.UUID(), nullable=False),
    sa.Column('reviewer_user_id', sa.UUID(), nullable=False),
    sa.Column('rating', sa.SmallInteger(), nullable=False),
    sa.Column('title', sa.String(length=160), nullable=True),
    sa.Column('body', sa.Text(), nullable=True),
    sa.Column('visibility', sa.String(length=16), server_default=sa.text("'pending'"), nullable=False),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("visibility IN ('pending', 'published', 'hidden')", name=op.f('ck_product_reviews_visibility')),
    sa.CheckConstraint('rating BETWEEN 1 AND 5', name=op.f('ck_product_reviews_rating_range')),
    sa.ForeignKeyConstraint(['order_item_id', 'product_id'], ['order_items.id', 'order_items.product_id'], name=op.f('fk_product_reviews_order_item_product'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['reviewer_user_id'], ['users.id'], name=op.f('fk_product_reviews_reviewer'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_product_reviews')),
    sa.UniqueConstraint('order_item_id', name='uq_product_reviews_order_item_id')
    )
    op.create_index('ix_categories_parent', 'categories', ['parent_id'], unique=False)
    op.create_index('ix_audit_events_actor_created', 'audit_events', ['actor_user_id', sa.literal_column('created_at DESC')], unique=False)
    op.create_index('ix_audit_events_created', 'audit_events', ['created_at'], unique=False)
    op.create_index('ix_audit_events_entity_created', 'audit_events', ['entity_type', 'entity_id', sa.literal_column('created_at DESC')], unique=False)
    op.create_index('ix_auth_sessions_active_family', 'auth_sessions', ['family_id'], unique=False, postgresql_where=sa.text('revoked_at IS NULL'))
    op.create_index('ix_auth_sessions_user_expires', 'auth_sessions', ['user_id', sa.literal_column('expires_at DESC')], unique=False)
    op.create_index('ix_carts_user_status_updated', 'carts', ['user_id', 'status', sa.literal_column('updated_at DESC')], unique=False)
    op.create_index('uq_carts_active_user_currency', 'carts', ['user_id', 'currency'], unique=True, postgresql_where=sa.text("status = 'active'"))
    op.create_index('ix_customer_addresses_user_created', 'customer_addresses', ['user_id', sa.literal_column('created_at DESC')], unique=False)
    op.create_index('uq_customer_addresses_one_default', 'customer_addresses', ['user_id'], unique=True, postgresql_where=sa.text('is_default IS TRUE'))
    op.create_index('ix_customer_orders_customer_created', 'customer_orders', ['customer_user_id', sa.literal_column('created_at DESC')], unique=False)
    op.create_index('ix_customer_orders_fulfillment_created', 'customer_orders', ['fulfillment_status', 'created_at'], unique=False)
    op.create_index('ix_customer_orders_payment_created', 'customer_orders', ['payment_status', 'created_at'], unique=False)
    op.create_index('ix_user_roles_role_user', 'user_roles', ['role_code', 'user_id'], unique=False)
    op.create_index('ix_payment_attempts_order_initiated', 'payment_attempts', ['customer_order_id', sa.literal_column('initiated_at DESC')], unique=False)
    op.create_index('uq_payment_attempts_one_success_per_order', 'payment_attempts', ['customer_order_id'], unique=True, postgresql_where=sa.text("status = 'succeeded'"))
    op.create_index('ix_products_active_attributes_gin', 'products', ['attributes'], unique=False, postgresql_using='gin', postgresql_ops={'attributes': 'jsonb_path_ops'}, postgresql_where=sa.text("status = 'active'"))
    op.create_index('ix_products_active_category_currency_price', 'products', ['category_id', 'currency', 'unit_price'], unique=False, postgresql_where=sa.text("status = 'active'"))
    op.create_index('ix_products_active_currency_rating', 'products', ['currency', sa.literal_column('rating_average DESC')], unique=False, postgresql_where=sa.text("status = 'active'"))
    op.create_index('ix_products_search_document_gin', 'products', ['search_document'], unique=False, postgresql_using='gin')
    op.create_index('ix_products_seller_status', 'products', ['seller_id', 'status'], unique=False)
    op.create_index('ix_shipping_methods_seller_currency_active', 'seller_shipping_methods', ['seller_id', 'currency', 'is_active'], unique=False)
    op.create_index('ix_seller_status_history_profile_created', 'seller_status_history', ['seller_profile_id', 'created_at'], unique=False)
    op.create_index('ix_conversations_status_updated', 'conversations', ['status', 'updated_at'], unique=False)
    op.create_index('ix_payment_notifications_attempt_received', 'payment_notifications', ['payment_attempt_id', sa.literal_column('received_at DESC')], unique=False)
    op.create_index('uq_product_images_one_primary', 'product_images', ['product_id'], unique=True, postgresql_where=sa.text('is_primary IS TRUE'))
    op.create_index('ix_seller_orders_order', 'seller_orders', ['order_id'], unique=False)
    op.create_index('ix_seller_orders_seller_fulfillment_created', 'seller_orders', ['seller_id', 'fulfillment_status', sa.literal_column('created_at DESC')], unique=False)
    op.create_index('ix_conversation_participants_user_last_read', 'conversation_participants', ['user_id', 'last_read_at'], unique=False)
    op.create_index('ix_order_items_product_created', 'order_items', ['product_id', sa.literal_column('created_at DESC')], unique=False)
    op.create_index('ix_order_items_seller_order', 'order_items', ['seller_order_id'], unique=False)
    op.create_index('ix_order_status_events_customer_created', 'order_status_events', ['customer_order_id', 'created_at'], unique=False)
    op.create_index('ix_order_status_events_seller_created', 'order_status_events', ['seller_order_id', 'created_at'], unique=False)
    op.create_index('ix_inventory_reservations_reserved_expiry', 'inventory_reservations', ['status', 'expires_at'], unique=False, postgresql_where=sa.text("status = 'reserved'"))
    op.create_index('ix_messages_conversation_created', 'messages', ['conversation_id', sa.literal_column('created_at DESC'), 'id'], unique=False)
    op.create_index('ix_messages_sender_created', 'messages', ['sender_user_id', sa.literal_column('created_at DESC')], unique=False)
    op.create_index('ix_product_reviews_product_visibility_created', 'product_reviews', ['product_id', 'visibility', sa.literal_column('created_at DESC')], unique=False)

def downgrade() -> None:
    """Remove PinkAnt indexes and tables in reverse dependency order."""
    op.drop_index('ix_product_reviews_product_visibility_created', table_name='product_reviews')
    op.drop_index('ix_messages_sender_created', table_name='messages')
    op.drop_index('ix_messages_conversation_created', table_name='messages')
    op.drop_index('ix_inventory_reservations_reserved_expiry', table_name='inventory_reservations')
    op.drop_index('ix_order_status_events_seller_created', table_name='order_status_events')
    op.drop_index('ix_order_status_events_customer_created', table_name='order_status_events')
    op.drop_index('ix_order_items_seller_order', table_name='order_items')
    op.drop_index('ix_order_items_product_created', table_name='order_items')
    op.drop_index('ix_conversation_participants_user_last_read', table_name='conversation_participants')
    op.drop_index('ix_seller_orders_seller_fulfillment_created', table_name='seller_orders')
    op.drop_index('ix_seller_orders_order', table_name='seller_orders')
    op.drop_index('uq_product_images_one_primary', table_name='product_images')
    op.drop_index('ix_payment_notifications_attempt_received', table_name='payment_notifications')
    op.drop_index('ix_conversations_status_updated', table_name='conversations')
    op.drop_index('ix_seller_status_history_profile_created', table_name='seller_status_history')
    op.drop_index('ix_shipping_methods_seller_currency_active', table_name='seller_shipping_methods')
    op.drop_index('ix_products_seller_status', table_name='products')
    op.drop_index('ix_products_search_document_gin', table_name='products')
    op.drop_index('ix_products_active_currency_rating', table_name='products')
    op.drop_index('ix_products_active_category_currency_price', table_name='products')
    op.drop_index('ix_products_active_attributes_gin', table_name='products')
    op.drop_index('uq_payment_attempts_one_success_per_order', table_name='payment_attempts')
    op.drop_index('ix_payment_attempts_order_initiated', table_name='payment_attempts')
    op.drop_index('ix_user_roles_role_user', table_name='user_roles')
    op.drop_index('ix_customer_orders_payment_created', table_name='customer_orders')
    op.drop_index('ix_customer_orders_fulfillment_created', table_name='customer_orders')
    op.drop_index('ix_customer_orders_customer_created', table_name='customer_orders')
    op.drop_index('uq_customer_addresses_one_default', table_name='customer_addresses')
    op.drop_index('ix_customer_addresses_user_created', table_name='customer_addresses')
    op.drop_index('uq_carts_active_user_currency', table_name='carts')
    op.drop_index('ix_carts_user_status_updated', table_name='carts')
    op.drop_index('ix_auth_sessions_user_expires', table_name='auth_sessions')
    op.drop_index('ix_auth_sessions_active_family', table_name='auth_sessions')
    op.drop_index('ix_audit_events_entity_created', table_name='audit_events')
    op.drop_index('ix_audit_events_created', table_name='audit_events')
    op.drop_index('ix_audit_events_actor_created', table_name='audit_events')
    op.drop_index('ix_categories_parent', table_name='categories')
    op.drop_table('product_reviews')
    op.drop_table('messages')
    op.drop_table('inventory_reservations')
    op.drop_table('order_status_events')
    op.drop_table('order_items')
    op.drop_table('conversation_participants')
    op.drop_table('seller_orders')
    op.drop_table('product_images')
    op.drop_table('payment_notifications')
    op.drop_table('inventory')
    op.drop_table('conversations')
    op.drop_table('cart_items')
    op.drop_table('seller_status_history')
    op.drop_table('seller_shipping_methods')
    op.drop_table('products')
    op.drop_table('payment_attempts')
    op.drop_table('order_shipping_addresses')
    op.drop_table('user_roles')
    op.drop_table('seller_profiles')
    op.drop_table('customer_orders')
    op.drop_table('customer_addresses')
    op.drop_table('carts')
    op.drop_table('auth_sessions')
    op.drop_table('audit_events')
    op.drop_table('users')
    op.drop_table('roles')
    op.drop_table('categories')
