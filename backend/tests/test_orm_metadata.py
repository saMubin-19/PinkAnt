"""Metadata-only ORM foundation tests; these tests never create an engine or connect."""

import ast
from collections import defaultdict
from configparser import ConfigParser
import unittest
from pathlib import Path

from mako.template import Template
from sqlalchemy import CheckConstraint, Numeric, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR

from app.models import Base


EXPECTED_COLUMNS = {
    "users": {
        "id", "email", "password_hash", "display_name", "phone", "account_status",
        "email_verified_at", "created_at", "updated_at",
    },
    "roles": {"role_code", "description", "created_at"},
    "user_roles": {"user_id", "role_code", "granted_by_user_id", "granted_at"},
    "seller_profiles": {
        "id", "user_id", "business_name", "public_name", "application_status",
        "application_note", "applied_at", "reviewed_by_user_id", "reviewed_at",
        "decision_note", "created_at", "updated_at",
    },
    "seller_status_history": {
        "id", "seller_profile_id", "from_status", "to_status", "changed_by_user_id",
        "reason", "created_at",
    },
    "customer_addresses": {
        "id", "user_id", "label", "recipient_name", "recipient_phone", "country_code",
        "region", "city", "postal_code", "address_line1", "address_line2", "is_default",
        "created_at", "updated_at",
    },
    "categories": {
        "id", "parent_id", "name", "slug", "description", "is_active", "sort_order",
        "created_at", "updated_at",
    },
    "products": {
        "id", "seller_id", "category_id", "sku", "slug", "name", "description",
        "attributes", "unit_price", "currency", "status", "rating_average",
        "rating_count", "search_document", "created_at", "updated_at",
    },
    "product_images": {
        "id", "product_id", "storage_key", "alt_text", "sort_order", "is_primary",
        "created_at",
    },
    "inventory": {"product_id", "stock_on_hand", "reserved_quantity", "updated_at"},
    "product_reviews": {
        "id", "order_item_id", "product_id", "reviewer_user_id", "rating", "title",
        "body", "visibility", "created_at", "updated_at",
    },
    "carts": {"id", "user_id", "currency", "status", "created_at", "updated_at"},
    "cart_items": {
        "id", "cart_id", "currency", "product_id", "quantity", "created_at", "updated_at",
    },
    "seller_shipping_methods": {
        "id", "seller_id", "currency", "method_name", "base_fee", "per_item_fee",
        "estimated_min_days", "estimated_max_days", "is_active", "created_at", "updated_at",
    },
    "customer_orders": {
        "id", "customer_user_id", "currency", "checkout_idempotency_key",
        "payment_status", "fulfillment_status", "item_subtotal", "shipping_total",
        "total_amount", "created_at", "updated_at",
    },
    "order_shipping_addresses": {
        "order_id", "source_address_id", "recipient_name", "recipient_phone",
        "country_code", "region", "city", "postal_code", "address_line1",
        "address_line2", "snapshot_created_at",
    },
    "seller_orders": {
        "id", "order_id", "seller_id", "currency", "shipping_method_id",
        "shipping_method_name_snapshot", "fulfillment_status", "item_subtotal",
        "shipping_amount", "total_amount", "carrier", "tracking_number", "shipped_at",
        "delivered_at", "created_at", "updated_at",
    },
    "order_items": {
        "id", "seller_order_id", "seller_id", "currency", "product_id",
        "product_name_snapshot", "sku_snapshot", "product_attributes_snapshot",
        "quantity", "unit_price_snapshot", "line_total", "created_at",
    },
    "inventory_reservations": {
        "id", "order_item_id", "product_id", "quantity", "status", "expires_at",
        "created_at", "updated_at",
    },
    "order_status_events": {
        "id", "status_dimension", "customer_order_id", "seller_order_id",
        "changed_by_user_id", "previous_status", "new_status", "note", "created_at",
    },
    "payment_attempts": {
        "id", "customer_order_id", "currency", "provider", "merchant_transaction_id",
        "provider_transaction_id", "idempotency_key", "amount", "status", "initiated_at",
        "verified_at", "updated_at",
    },
    "payment_notifications": {
        "id", "payment_attempt_id", "source", "payload_fingerprint",
        "provider_transaction_id", "verification_result", "received_at", "processed_at",
        "safe_error_code",
    },
    "conversations": {
        "id", "created_by_user_id", "product_id", "customer_order_id", "subject",
        "status", "created_at", "updated_at",
    },
    "conversation_participants": {
        "id", "conversation_id", "user_id", "participant_type", "joined_at", "last_read_at",
    },
    "messages": {
        "id", "conversation_id", "sender_user_id", "body", "created_at", "edited_at",
        "redacted_at",
    },
    "auth_sessions": {
        "id", "user_id", "token_hash", "family_id", "created_at", "expires_at",
        "revoked_at", "replaced_by_session_id",
    },
    "audit_events": {
        "id", "actor_user_id", "action", "entity_type", "entity_id", "request_id",
        "metadata", "created_at",
    },
}

EXPECTED_FOREIGN_KEYS = {
    "users": set(),
    "roles": set(),
    "user_roles": {
        (("user_id",), ("users.id",), "CASCADE"),
        (("role_code",), ("roles.role_code",), "RESTRICT"),
        (("granted_by_user_id",), ("users.id",), "SET NULL"),
    },
    "seller_profiles": {
        (("user_id",), ("users.id",), "RESTRICT"),
        (("reviewed_by_user_id",), ("users.id",), "RESTRICT"),
    },
    "seller_status_history": {
        (("seller_profile_id",), ("seller_profiles.id",), "RESTRICT"),
        (("changed_by_user_id",), ("users.id",), "SET NULL"),
    },
    "customer_addresses": {(("user_id",), ("users.id",), "CASCADE")},
    "categories": {(("parent_id",), ("categories.id",), "RESTRICT")},
    "products": {
        (("seller_id",), ("seller_profiles.id",), "RESTRICT"),
        (("category_id",), ("categories.id",), "RESTRICT"),
    },
    "product_images": {(("product_id",), ("products.id",), "CASCADE")},
    "inventory": {(("product_id",), ("products.id",), "CASCADE")},
    "product_reviews": {
        (("order_item_id", "product_id"), ("order_items.id", "order_items.product_id"), "RESTRICT"),
        (("reviewer_user_id",), ("users.id",), "RESTRICT"),
    },
    "carts": {(("user_id",), ("users.id",), "CASCADE")},
    "cart_items": {
        (("cart_id", "currency"), ("carts.id", "carts.currency"), "CASCADE"),
        (("product_id", "currency"), ("products.id", "products.currency"), "RESTRICT"),
    },
    "seller_shipping_methods": {
        (("seller_id",), ("seller_profiles.id",), "RESTRICT"),
    },
    "customer_orders": {
        (("customer_user_id",), ("users.id",), "RESTRICT"),
    },
    "order_shipping_addresses": {
        (("order_id",), ("customer_orders.id",), "RESTRICT"),
        (("source_address_id",), ("customer_addresses.id",), "SET NULL"),
    },
    "seller_orders": {
        (("seller_id",), ("seller_profiles.id",), "RESTRICT"),
        (("order_id", "currency"), ("customer_orders.id", "customer_orders.currency"), "RESTRICT"),
        (
            ("shipping_method_id", "seller_id", "currency"),
            (
                "seller_shipping_methods.id",
                "seller_shipping_methods.seller_id",
                "seller_shipping_methods.currency",
            ),
            "RESTRICT",
        ),
    },
    "order_items": {
        (
            ("seller_order_id", "seller_id", "currency"),
            ("seller_orders.id", "seller_orders.seller_id", "seller_orders.currency"),
            "RESTRICT",
        ),
        (
            ("product_id", "seller_id", "currency"),
            ("products.id", "products.seller_id", "products.currency"),
            "RESTRICT",
        ),
    },
    "inventory_reservations": {
        (
            ("order_item_id", "product_id"),
            ("order_items.id", "order_items.product_id"),
            "RESTRICT",
        ),
        (("product_id",), ("inventory.product_id",), "RESTRICT"),
    },
    "order_status_events": {
        (("customer_order_id",), ("customer_orders.id",), "RESTRICT"),
        (("seller_order_id",), ("seller_orders.id",), "RESTRICT"),
        (("changed_by_user_id",), ("users.id",), "SET NULL"),
    },
    "payment_attempts": {
        (
            ("customer_order_id", "currency"),
            ("customer_orders.id", "customer_orders.currency"),
            "RESTRICT",
        ),
    },
    "payment_notifications": {
        (("payment_attempt_id",), ("payment_attempts.id",), "RESTRICT"),
    },
    "conversations": {
        (("created_by_user_id",), ("users.id",), "RESTRICT"),
        (("product_id",), ("products.id",), "SET NULL"),
        (("customer_order_id",), ("customer_orders.id",), "SET NULL"),
    },
    "conversation_participants": {
        (("conversation_id",), ("conversations.id",), "RESTRICT"),
        (("user_id",), ("users.id",), "RESTRICT"),
    },
    "messages": {
        (
            ("conversation_id", "sender_user_id"),
            ("conversation_participants.conversation_id", "conversation_participants.user_id"),
            "RESTRICT",
        ),
        (("sender_user_id",), ("users.id",), "RESTRICT"),
    },
    "auth_sessions": {
        (("user_id",), ("users.id",), "CASCADE"),
        (("replaced_by_session_id",), ("auth_sessions.id",), "SET NULL"),
    },
    "audit_events": {(("actor_user_id",), ("users.id",), "SET NULL")},
}


def constraint_columns(constraint) -> tuple[str, ...]:
    return tuple(column.name for column in constraint.columns)


class ORMMetadataTests(unittest.TestCase):
    def test_all_27_tables_and_columns_match_the_approved_design(self) -> None:
        self.assertEqual(len(Base.metadata.tables), 27)
        self.assertEqual(set(Base.metadata.tables), set(EXPECTED_COLUMNS))
        for table_name, expected_columns in EXPECTED_COLUMNS.items():
            with self.subTest(table=table_name):
                self.assertEqual(
                    set(Base.metadata.tables[table_name].columns.keys()),
                    expected_columns,
                )

    def test_every_table_has_a_primary_key_and_foreign_keys_resolve(self) -> None:
        self.assertTrue(all(table.primary_key.columns for table in Base.metadata.tables.values()))
        # Sorting resolves every string-based FK and checks for schema dependency cycles.
        sorted_tables = Base.metadata.sorted_tables
        self.assertEqual(len(sorted_tables), 27)
        self.assertTrue(all(table.name in Base.metadata.tables for table in sorted_tables))

    def test_all_foreign_keys_and_delete_actions_match_the_design(self) -> None:
        self.assertEqual(set(EXPECTED_FOREIGN_KEYS), set(Base.metadata.tables))
        for table_name, expected in EXPECTED_FOREIGN_KEYS.items():
            actual = {
                (
                    tuple(constraint.column_keys),
                    tuple(element.target_fullname for element in constraint.elements),
                    (constraint.ondelete or "").upper(),
                )
                for constraint in Base.metadata.tables[table_name].foreign_key_constraints
            }
            with self.subTest(table=table_name):
                self.assertEqual(actual, expected)

    def test_composite_foreign_keys_match_the_design(self) -> None:
        expected = {
            "cart_items": {
                (("cart_id", "currency"), ("carts.id", "carts.currency")),
                (("product_id", "currency"), ("products.id", "products.currency")),
            },
            "seller_orders": {
                (("order_id", "currency"), ("customer_orders.id", "customer_orders.currency")),
                (
                    ("shipping_method_id", "seller_id", "currency"),
                    (
                        "seller_shipping_methods.id",
                        "seller_shipping_methods.seller_id",
                        "seller_shipping_methods.currency",
                    ),
                ),
            },
            "order_items": {
                (
                    ("seller_order_id", "seller_id", "currency"),
                    ("seller_orders.id", "seller_orders.seller_id", "seller_orders.currency"),
                ),
                (
                    ("product_id", "seller_id", "currency"),
                    ("products.id", "products.seller_id", "products.currency"),
                ),
            },
            "inventory_reservations": {
                (
                    ("order_item_id", "product_id"),
                    ("order_items.id", "order_items.product_id"),
                ),
            },
            "product_reviews": {
                (
                    ("order_item_id", "product_id"),
                    ("order_items.id", "order_items.product_id"),
                ),
            },
            "messages": {
                (
                    ("conversation_id", "sender_user_id"),
                    ("conversation_participants.conversation_id", "conversation_participants.user_id"),
                ),
            },
        }

        for table_name, expected_constraints in expected.items():
            actual = set()
            for constraint in Base.metadata.tables[table_name].foreign_key_constraints:
                if len(constraint.column_keys) < 2:
                    continue
                actual.add(
                    (
                        tuple(constraint.column_keys),
                        tuple(element.target_fullname for element in constraint.elements),
                    )
                )
            with self.subTest(table=table_name):
                self.assertTrue(expected_constraints.issubset(actual))

    def test_unique_constraints_and_partial_indexes_are_present(self) -> None:
        user_roles_pk = tuple(column.name for column in Base.metadata.tables["user_roles"].primary_key.columns)
        self.assertEqual(user_roles_pk, ("user_id", "role_code"))

        expected_uniques = {
            "products": {("seller_id", "sku"), ("seller_id", "slug"), ("id", "seller_id", "currency"), ("id", "currency")},
            "customer_orders": {("customer_user_id", "checkout_idempotency_key"), ("id", "currency")},
            "seller_orders": {("order_id", "seller_id"), ("id", "seller_id", "currency")},
            "order_items": {("id", "product_id")},
            "product_reviews": {("order_item_id",)},
            "inventory_reservations": {("order_item_id",)},
        }
        for table_name, expected in expected_uniques.items():
            actual = {
                constraint_columns(constraint)
                for constraint in Base.metadata.tables[table_name].constraints
                if isinstance(constraint, UniqueConstraint)
            }
            with self.subTest(table=table_name):
                self.assertTrue(expected.issubset(actual))

        for table_name, index_name in (
            ("customer_addresses", "uq_customer_addresses_one_default"),
            ("carts", "uq_carts_active_user_currency"),
            ("product_images", "uq_product_images_one_primary"),
            ("payment_attempts", "uq_payment_attempts_one_success_per_order"),
            ("inventory_reservations", "ix_inventory_reservations_reserved_expiry"),
        ):
            index = next(index for index in Base.metadata.tables[table_name].indexes if index.name == index_name)
            self.assertIsNotNone(index.dialect_options["postgresql"].get("where"))

    def test_named_constraints_and_indexes_are_unique_across_metadata(self) -> None:
        names = defaultdict(list)
        for table in Base.metadata.tables.values():
            # PostgreSQL indexes and tables share the schema relation namespace.
            names[table.name[:63]].append(f"{table.name}.Table")
            for constraint in table.constraints:
                if constraint.name:
                    names[str(constraint.name)[:63]].append(
                        f"{table.name}.{type(constraint).__name__}"
                    )
            for index in table.indexes:
                if index.name:
                    names[str(index.name)[:63]].append(f"{table.name}.Index")

        duplicates = {
            name: owners for name, owners in names.items() if len(owners) > 1
        }
        self.assertEqual({}, duplicates, f"Duplicate metadata object names: {duplicates}")

    def test_unique_constraint_names_and_columns_match_initial_migration(self) -> None:
        backend = Path(__file__).resolve().parents[1]
        migration_files = sorted((backend / "migrations" / "versions").glob("*.py"))
        self.assertEqual(len(migration_files), 1)
        migration_tree = ast.parse(
            migration_files[0].read_text(encoding="utf-8"),
            filename=str(migration_files[0]),
        )
        upgrade = next(
            node for node in migration_tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "upgrade"
        )

        orm_constraints = {
            (table.name, tuple(column.name for column in constraint.columns), str(constraint.name))
            for table in Base.metadata.tables.values()
            for constraint in table.constraints
            if isinstance(constraint, UniqueConstraint)
        }
        migration_constraints = set()
        for call in ast.walk(upgrade):
            if not (
                isinstance(call, ast.Call)
                and isinstance(call.func, ast.Attribute)
                and call.func.attr == "create_table"
            ):
                continue

            table_name = ast.literal_eval(call.args[0])
            for item in call.args[1:]:
                if not (
                    isinstance(item, ast.Call)
                    and isinstance(item.func, ast.Attribute)
                    and item.func.attr == "UniqueConstraint"
                ):
                    continue
                name_argument = next(keyword.value for keyword in item.keywords if keyword.arg == "name")
                if isinstance(name_argument, ast.Call):
                    name_argument = name_argument.args[0]
                constraint_name = ast.literal_eval(name_argument)
                columns = tuple(ast.literal_eval(argument) for argument in item.args)
                migration_constraints.add((table_name, columns, constraint_name))

        self.assertEqual(orm_constraints, migration_constraints)

        orm_composite_foreign_keys = {
            (
                table.name,
                tuple(constraint.column_keys),
                tuple(element.target_fullname for element in constraint.elements),
                (constraint.ondelete or "").upper(),
            )
            for table in Base.metadata.tables.values()
            for constraint in table.foreign_key_constraints
            if len(constraint.column_keys) > 1
        }
        migration_composite_foreign_keys = set()
        for call in ast.walk(upgrade):
            if not (
                isinstance(call, ast.Call)
                and isinstance(call.func, ast.Attribute)
                and call.func.attr == "create_table"
            ):
                continue
            table_name = ast.literal_eval(call.args[0])
            for item in call.args[1:]:
                if not (
                    isinstance(item, ast.Call)
                    and isinstance(item.func, ast.Attribute)
                    and item.func.attr == "ForeignKeyConstraint"
                ):
                    continue
                columns = tuple(ast.literal_eval(argument) for argument in item.args[0].elts)
                if len(columns) < 2:
                    continue
                target_columns = tuple(
                    ast.literal_eval(argument) for argument in item.args[1].elts
                )
                ondelete_keyword = next(
                    (keyword for keyword in item.keywords if keyword.arg == "ondelete"),
                    None,
                )
                ondelete = (
                    ast.literal_eval(ondelete_keyword.value).upper()
                    if ondelete_keyword
                    else ""
                )
                migration_composite_foreign_keys.add(
                    (table_name, columns, target_columns, ondelete)
                )

        self.assertEqual(orm_composite_foreign_keys, migration_composite_foreign_keys)
        for _, _, target_columns, _ in migration_composite_foreign_keys:
            target_table_name = target_columns[0].split(".")[0]
            referenced_columns = tuple(value.split(".")[-1] for value in target_columns)
            target_table = Base.metadata.tables[target_table_name]
            unique_column_sets = {
                tuple(column.name for column in target_table.primary_key.columns)
            }
            unique_column_sets.update(
                tuple(column.name for column in constraint.columns)
                for constraint in target_table.constraints
                if isinstance(constraint, UniqueConstraint)
            )
            self.assertIn(referenced_columns, unique_column_sets)

    def test_money_uses_numeric_12_2_and_timestamps_are_timezone_aware(self) -> None:
        money_columns = {
            "products": {"unit_price"},
            "seller_shipping_methods": {"base_fee", "per_item_fee"},
            "customer_orders": {"item_subtotal", "shipping_total", "total_amount"},
            "seller_orders": {"item_subtotal", "shipping_amount", "total_amount"},
            "order_items": {"unit_price_snapshot", "line_total"},
            "payment_attempts": {"amount"},
        }
        for table_name, names in money_columns.items():
            for column_name in names:
                column_type = Base.metadata.tables[table_name].c[column_name].type
                with self.subTest(table=table_name, column=column_name):
                    self.assertIsInstance(column_type, Numeric)
                    self.assertEqual((column_type.precision, column_type.scale), (12, 2))

        for table in Base.metadata.tables.values():
            for column in table.columns:
                if column.type.__class__.__name__ == "DateTime":
                    with self.subTest(table=table.name, column=column.name):
                        self.assertTrue(column.type.timezone)

    def test_postgresql_types_checks_and_search_indexes_are_present(self) -> None:
        products = Base.metadata.tables["products"]
        self.assertIsInstance(products.c.attributes.type, JSONB)
        self.assertIsInstance(products.c.search_document.type, TSVECTOR)
        self.assertIsNotNone(products.c.search_document.computed)

        audit_events = Base.metadata.tables["audit_events"]
        self.assertIsInstance(audit_events.c.metadata.type, JSONB)

        check_text = {
            table.name: " ".join(
                str(constraint.sqltext).lower()
                for constraint in table.constraints
                if isinstance(constraint, CheckConstraint)
            )
            for table in Base.metadata.tables.values()
        }
        self.assertIn("rating between 1 and 5", check_text["product_reviews"])
        self.assertIn("jsonb_typeof(attributes)", check_text["products"])
        self.assertIn("status_dimension", check_text["order_status_events"])
        self.assertIn("line_total = unit_price_snapshot * quantity", check_text["order_items"])
        self.assertTrue(
            any(
                index.name == "ix_products_search_document_gin"
                and index.dialect_options["postgresql"].get("using") == "gin"
                for index in products.indexes
            )
        )

    def test_seller_status_history_initial_status_must_be_pending(self) -> None:
        seller_status_history = Base.metadata.tables["seller_status_history"]
        constraint = next(
            (
                item
                for item in seller_status_history.constraints
                if isinstance(item, CheckConstraint)
                and item.name == "ck_seller_status_history_initial_status_pending"
            ),
            None,
        )

        self.assertIsNotNone(constraint)
        self.assertEqual(
            "from_status is not null or to_status = 'pending'",
            " ".join(str(constraint.sqltext).lower().split()),
        )

    def test_no_variant_schema_was_added_and_review_is_purchase_linked(self) -> None:
        self.assertNotIn("product_variants", Base.metadata.tables)
        self.assertNotIn("variants", Base.metadata.tables)
        self.assertNotIn("variant_id", Base.metadata.tables["products"].columns)
        reviews = Base.metadata.tables["product_reviews"]
        self.assertIn("order_item_id", reviews.columns)
        self.assertTrue(any(
            isinstance(constraint, UniqueConstraint)
            and constraint_columns(constraint) == ("order_item_id",)
            for constraint in reviews.constraints
        ))

    def test_alembic_targets_the_central_metadata_without_running_it(self) -> None:
        env_path = Path(__file__).resolve().parents[1] / "migrations" / "env.py"
        source = env_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(env_path))

        imports_base = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "app.models"
            and any(alias.name == "Base" for alias in node.names)
            for node in ast.walk(tree)
        )
        target_is_metadata = any(
            isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "target_metadata" for target in node.targets)
            and isinstance(node.value, ast.Attribute)
            and node.value.attr == "metadata"
            and isinstance(node.value.value, ast.Name)
            and node.value.value.id == "Base"
            for node in ast.walk(tree)
        )
        online_function = next(
            node for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == "run_migrations_online"
        )
        engine_factory_inside_online = any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "engine_from_config"
            for node in ast.walk(online_function)
        )

        self.assertTrue(imports_base)
        self.assertTrue(target_is_metadata)
        self.assertTrue(engine_factory_inside_online)
        self.assertIn("get_settings().database_url", source)
        ini_parser = ConfigParser(interpolation=None)
        ini_path = Path(__file__).resolve().parents[1] / "alembic.ini"
        ini_parser.read(ini_path, encoding="utf-8")
        self.assertIsNone(ini_parser.get("alembic", "sqlalchemy.url", fallback=None))
        template_path = Path(__file__).resolve().parents[1] / "migrations" / "script.py.mako"
        self.assertIsNotNone(Template(filename=str(template_path)))


if __name__ == "__main__":
    unittest.main()
