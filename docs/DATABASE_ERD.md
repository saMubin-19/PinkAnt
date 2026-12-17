# PinkAnt Database ERD

This is the readable entity-relationship overview for the proposed PostgreSQL 19 schema. It is synchronized with the table specifications and ERD in [DATABASE_DESIGN.md](DATABASE_DESIGN.md). No database access or implementation is part of this document.

- UUID identifiers are used for domain/event rows; roles use a stable text code.
- Parent customer orders contain seller-specific suborders. Each seller suborder has its own shipping method, amount, status, and tracking data.
- An order, its seller orders, items, shipping methods, and payment attempt all use one currency.
- MVP product model is one product per SKU and inventory row. Product variants (size/color or option-level inventory) are out of scope; this ERD does not imply variant capability.
- The ERD shows the required shape of a valid application record. PostgreSQL keys enforce references and maximum cardinalities; service transactions enforce minimum child counts that child-side foreign keys cannot enforce.
- Optional relationships use the circle marker. The order status event table references exactly one customer order or seller order, enforced by CHECK constraints and a status dimension. Message sender participation is enforced with a composite foreign key.
- A product review references one purchased order item and is unique per item. PostgreSQL enforces the item/product match and uniqueness; the service permits publication only after delivery and verifies the reviewer owns the parent order.

~~~mermaid
erDiagram
    USERS ||--o{ USER_ROLES : assigned
    ROLES ||--o{ USER_ROLES : grants
    USERS ||--o| SELLER_PROFILES : applies
    SELLER_PROFILES ||--o{ SELLER_STATUS_HISTORY : records
    USERS ||--o{ SELLER_STATUS_HISTORY : acts
    USERS ||--o{ CUSTOMER_ADDRESSES : saves

    CATEGORIES o|--o{ CATEGORIES : parent_of
    SELLER_PROFILES ||--o{ PRODUCTS : owns
    CATEGORIES ||--o{ PRODUCTS : classifies
    PRODUCTS ||--o{ PRODUCT_IMAGES : displays
    PRODUCTS ||--|| INVENTORY : tracks
    PRODUCTS ||--o{ PRODUCT_REVIEWS : receives
    USERS ||--o{ PRODUCT_REVIEWS : writes
    ORDER_ITEMS ||--o| PRODUCT_REVIEWS : may_review

    USERS ||--o{ CARTS : owns
    CARTS ||--o{ CART_ITEMS : contains
    PRODUCTS ||--o{ CART_ITEMS : selected
    SELLER_PROFILES ||--o{ SELLER_SHIPPING_METHODS : configures

    USERS ||--o{ CUSTOMER_ORDERS : places
    CUSTOMER_ORDERS ||--|| ORDER_SHIPPING_ADDRESSES : snapshots
    CUSTOMER_ORDERS ||--|{ SELLER_ORDERS : splits_into
    SELLER_PROFILES ||--o{ SELLER_ORDERS : fulfills
    SELLER_SHIPPING_METHODS ||--o{ SELLER_ORDERS : selected_for
    SELLER_ORDERS ||--|{ ORDER_ITEMS : contains
    PRODUCTS ||--o{ ORDER_ITEMS : snapshots
    ORDER_ITEMS ||--|| INVENTORY_RESERVATIONS : reserves
    INVENTORY ||--o{ INVENTORY_RESERVATIONS : allocates

    CUSTOMER_ORDERS ||--o{ PAYMENT_ATTEMPTS : paid_by
    PAYMENT_ATTEMPTS ||--o{ PAYMENT_NOTIFICATIONS : receives
    CUSTOMER_ORDERS ||--o{ ORDER_STATUS_EVENTS : records
    SELLER_ORDERS ||--o{ ORDER_STATUS_EVENTS : records
    USERS o|--o{ ORDER_STATUS_EVENTS : changes

    USERS ||--o{ CONVERSATIONS : starts
    PRODUCTS o|--o{ CONVERSATIONS : concerns
    CUSTOMER_ORDERS o|--o{ CONVERSATIONS : concerns
    CONVERSATIONS ||--|{ CONVERSATION_PARTICIPANTS : includes
    USERS ||--o{ CONVERSATION_PARTICIPANTS : joins
    CONVERSATION_PARTICIPANTS ||--o{ MESSAGES : sends
    USERS ||--o{ MESSAGES : authors

    USERS ||--o{ AUTH_SESSIONS : owns
    USERS o|--o{ AUDIT_EVENTS : performs
~~~

## Cardinality enforcement

| Relationship | PostgreSQL constraint enforces | Service transaction enforces |
|---|---|---|
| Product to inventory | Inventory PK/FK ensures an inventory row belongs to one product and at most one row exists per product; it cannot require every product to have one. | Product creation commits exactly one inventory row with the product, or rolls back both. |
| Order item to inventory reservation | Reservation FK ties it to the matching order item/product; UNIQUE(order_item_id) allows at most one reservation per item. | Checkout creates exactly one reservation for every order item in the same transaction. |
| Customer order to shipping snapshot | Snapshot PK/FK allows at most one snapshot for an existing order. | Checkout creates exactly one snapshot before the order commits. |
| Customer order to seller orders | Seller-order FK requires a parent; UNIQUE(order_id,seller_id) prevents duplicate seller suborders. No minimum is enforced by the FK. | Checkout creates at least one seller order, one per seller in the cart. |
| Seller order to order items | Each item FK identifies its seller order. The FK cannot require items. | Checkout creates at least one item for each seller order before commit. |
| Order item to product review | Composite FK enforces that the review product matches the purchased line; UNIQUE(order_item_id) allows at most one review per item. | Review publication verifies the buyer owns the order and the seller order has reached delivered. |
| Conversation to participants | Participant FKs require valid users/conversations and UNIQUE(conversation_id,user_id) prevents duplicate participants; no participant count is enforced. | Conversation creation inserts the customer and at least one seller or support participant atomically, for at least two participants. |
| Parent fulfillment aggregate | CHECK restricts fulfillment_status to allowed values; SQL constraints cannot verify its aggregate against all seller-order rows. | Each seller-order transition recalculates the parent aggregate in the same transaction. |

The exact/minimum symbols in Mermaid describe a valid PinkAnt record. For these relationships, the minimum is guaranteed by the named service transaction, not by an ordinary PostgreSQL FK or UNIQUE constraint.

## Order state summary

Payment and fulfillment are separate. Parent payment_status is pending, paid, failed, or cancelled. Seller-order fulfillment_status is unfulfilled, processing, shipped, delivered, cancelled, or returned. Parent fulfillment_status is not_started, in_progress, partially_completed, completed, cancelled, returned, or mixed_terminal. These allowed values match the CHECK constraints in DATABASE_DESIGN.md. order_status_events records status_dimension as payment or fulfillment, and its CHECK constraints restrict each event to the applicable entity and value set.

The parent fulfillment value is recalculated from seller-order fulfillment states, independent of payment_status: all unfulfilled -> not_started; all delivered -> completed; all cancelled -> cancelled; all returned -> returned; a mixture of terminal delivered/cancelled/returned states -> mixed_terminal; any terminal and any nonterminal state -> partially_completed; otherwise processing/shipped states -> in_progress. Examples: [delivered, processing] -> partially_completed; [processing, shipped] -> in_progress; [cancelled, shipped] -> partially_completed; [delivered, cancelled] and [returned, delivered] -> mixed_terminal; [cancelled, cancelled] -> cancelled; [returned, returned] -> returned; [delivered, delivered] -> completed. If all seller orders are cancelled after payment capture, fulfillment_status is cancelled while payment_status remains paid; refunds are outside the MVP and require a separate verified workflow. CHECK constraints enforce the allowed parent/seller/payment value sets; transition order and cross-row aggregation are service transaction rules.

This ERD covers persistent data only. Responsive UI, production HTTPS, runtime error handling, measurable page performance, backup/restore operations, and GitHub/README/prompts-log submission artifacts are handled by the frontend, API, deployment, and repository plans rather than represented as database entities.

## Entity groups

| Domain | Tables |
|---|---|
| Identity and seller approval | users, roles, user_roles, seller_profiles, seller_status_history, customer_addresses, auth_sessions |
| Catalog and inventory | categories, products, product_images, inventory, product_reviews |
| Cart and shipping | carts, cart_items, seller_shipping_methods |
| Checkout and payment | customer_orders, order_shipping_addresses, seller_orders, order_items, inventory_reservations, payment_attempts, payment_notifications, order_status_events |
| Messaging and audit | conversations, conversation_participants, messages, audit_events |

For column types, constraints, indexes, deletion behavior, lifecycle rules, and currency invariants, see [DATABASE_DESIGN.md](DATABASE_DESIGN.md).
