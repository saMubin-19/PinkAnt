"""Database-independent tests for the Alembic target guard and schema setup."""

import ast
import unittest
from pathlib import Path

from app.db.migration_safety import (
    MIGRATION_DATABASE_NAME,
    MIGRATION_SCHEMA,
    validate_migration_database_url,
)


class MigrationSafetyTests(unittest.TestCase):
    def test_approved_database_name_is_allowed_without_connecting(self) -> None:
        url = "postgresql+psycopg://test-user@localhost:5432/eCommerce_UIU"
        self.assertEqual(validate_migration_database_url(url), url)

    def test_temporary_restore_database_is_rejected_without_credentials_in_error(self) -> None:
        url = "postgresql+psycopg://test-user@localhost:5432/eCommerce_UIU_restore_check"
        with self.assertRaisesRegex(ValueError, "Refusing Alembic migration") as raised:
            validate_migration_database_url(url)

        self.assertIn("eCommerce_UIU_restore_check", str(raised.exception))
        self.assertNotIn("test-user@", str(raised.exception))

    def test_unexpected_and_missing_database_names_are_rejected(self) -> None:
        for database_name in ("other_database", ""):
            url = f"postgresql+psycopg://test-user@localhost:5432/{database_name}"
            with self.subTest(database=database_name), self.assertRaises(ValueError) as raised:
                validate_migration_database_url(url)
            self.assertIn(MIGRATION_DATABASE_NAME, str(raised.exception))
            self.assertNotIn("test-user@", str(raised.exception))

    def test_invalid_url_error_does_not_include_input(self) -> None:
        invalid_url = "this-is-not-a-sqlalchemy-url"
        with self.assertRaises(ValueError) as raised:
            validate_migration_database_url(invalid_url)
        self.assertNotIn(invalid_url, str(raised.exception))

    def test_non_postgresql_url_is_rejected_even_if_its_path_matches(self) -> None:
        with self.assertRaisesRegex(ValueError, "must use the PostgreSQL dialect"):
            validate_migration_database_url("sqlite:///eCommerce_UIU")

    def test_alembic_guard_and_public_schema_target_are_in_migration_path(self) -> None:
        backend = Path(__file__).resolve().parents[1]
        env_path = backend / "migrations" / "env.py"
        tree = ast.parse(env_path.read_text(encoding="utf-8"), filename=str(env_path))
        functions = {
            node.name: node
            for node in tree.body
            if isinstance(node, ast.FunctionDef)
        }

        configured_url_calls = [
            node for node in ast.walk(functions["_configured_database_url"])
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "validate_migration_database_url"
        ]
        self.assertTrue(configured_url_calls)

        schema_configurations = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "configure"
            and any(keyword.arg == "version_table_schema" for keyword in node.keywords)
        ]
        self.assertEqual(len(schema_configurations), 2)
        self.assertEqual(MIGRATION_SCHEMA, "public")

        online_source = ast.get_source_segment(
            env_path.read_text(encoding="utf-8"), functions["run_migrations_online"]
        )
        offline_source = ast.get_source_segment(
            env_path.read_text(encoding="utf-8"), functions["run_migrations_offline"]
        )
        self.assertIn("SET LOCAL search_path TO {MIGRATION_SCHEMA}", offline_source)
        self.assertIn("SET LOCAL search_path TO {MIGRATION_SCHEMA}", online_source)

        engine_calls = [
            node.lineno for node in ast.walk(functions["run_migrations_online"])
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "engine_from_config"
        ]
        guarded_url_lines = [node.lineno for node in ast.walk(functions["run_migrations_online"])
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "_configured_database_url"
        ]
        self.assertTrue(engine_calls and guarded_url_lines)
        self.assertLess(min(guarded_url_lines), min(engine_calls))


if __name__ == "__main__":
    unittest.main()
