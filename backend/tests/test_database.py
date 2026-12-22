"""Database-independent unit tests for engine, sessions, and health reporting."""

import json
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from pydantic import SecretStr
from sqlalchemy.exc import SQLAlchemyError

from app.api.router import health_check
from app.db.session import (
    DatabaseConfigurationError,
    _validated_database_url,
    check_database_connection,
    dispose_engine,
    get_db_session,
    get_engine,
)


class DatabaseInfrastructureTests(unittest.TestCase):
    def setUp(self) -> None:
        get_engine.cache_clear()

    def tearDown(self) -> None:
        get_engine.cache_clear()

    def test_missing_database_url_fails_clearly(self) -> None:
        with patch("app.db.session.get_settings", return_value=SimpleNamespace(database_url=None)):
            with self.assertRaisesRegex(DatabaseConfigurationError, "PINKANT_DATABASE_URL is required"):
                _validated_database_url()

    def test_application_url_rejects_wrong_target_without_credentials(self) -> None:
        fake_url = "postgresql+psycopg://test-user:do-not-leak@localhost/eCommerce_UIU_restore_check"
        settings = SimpleNamespace(database_url=SecretStr(fake_url))
        with patch("app.db.session.get_settings", return_value=settings):
            with self.assertRaises(DatabaseConfigurationError) as raised:
                _validated_database_url()

        self.assertIn("eCommerce_UIU_restore_check", str(raised.exception))
        self.assertNotIn("do-not-leak", str(raised.exception))
        self.assertNotIn("test-user", str(raised.exception))

    def test_engine_is_reused_with_bounded_pool_and_public_search_path(self) -> None:
        fake_engine = object()
        url = "postgresql+psycopg://test-user@localhost:5432/eCommerce_UIU"
        with (
            patch("app.db.session._validated_database_url", return_value=url),
            patch("app.db.session.create_engine", return_value=fake_engine) as create_engine,
        ):
            self.assertIs(get_engine(), fake_engine)
            self.assertIs(get_engine(), fake_engine)

        create_engine.assert_called_once_with(
            url,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10,
            pool_timeout=30,
            pool_recycle=1800,
            connect_args={
                "connect_timeout": 5,
                "options": "-c search_path=public",
            },
        )

    def test_engine_creation_failure_is_sanitized(self) -> None:
        with (
            patch("app.db.session._validated_database_url", return_value="invalid-url"),
            patch("app.db.session.create_engine", side_effect=RuntimeError("password=hidden")),
        ):
            with self.assertRaises(DatabaseConfigurationError) as raised:
                get_engine()

        self.assertNotIn("hidden", str(raised.exception))
        self.assertNotIn("invalid-url", str(raised.exception))

    def test_session_dependency_commits_closes_and_creates_a_fresh_session(self) -> None:
        engine = object()
        sessions = [MagicMock(), MagicMock()]
        with (
            patch("app.db.session.get_engine", return_value=engine),
            patch("app.db.session.SessionLocal", side_effect=sessions) as session_factory,
        ):
            for expected_session in sessions:
                dependency = get_db_session()
                self.assertIs(next(dependency), expected_session)
                with self.assertRaises(StopIteration):
                    next(dependency)

        self.assertEqual(session_factory.call_count, 2)
        for session in sessions:
            session.commit.assert_called_once_with()
            session.rollback.assert_not_called()
            session.close.assert_called_once_with()

    def test_engine_is_disposed_at_lifecycle_shutdown(self) -> None:
        engine = MagicMock()
        with (
            patch("app.db.session._validated_database_url", return_value="postgresql+psycopg://localhost/eCommerce_UIU"),
            patch("app.db.session.create_engine", return_value=engine),
        ):
            self.assertIs(get_engine(), engine)
            dispose_engine()

        engine.dispose.assert_called_once_with()
        self.assertEqual(get_engine.cache_info().currsize, 0)

    def test_session_dependency_rolls_back_and_closes_after_failure(self) -> None:
        session = MagicMock()
        with (
            patch("app.db.session.get_engine", return_value=object()),
            patch("app.db.session.SessionLocal", return_value=session),
        ):
            dependency = get_db_session()
            next(dependency)
            with self.assertRaisesRegex(RuntimeError, "request failed"):
                dependency.throw(RuntimeError("request failed"))

        session.commit.assert_not_called()
        session.rollback.assert_called_once_with()
        session.close.assert_called_once_with()

    def test_database_connection_check_executes_select_one(self) -> None:
        connection = MagicMock()
        connection.execute.return_value.scalar_one.return_value = 1
        connection_context = MagicMock()
        connection_context.__enter__.return_value = connection
        engine = MagicMock()
        engine.connect.return_value = connection_context

        with patch("app.db.session.get_engine", return_value=engine):
            check_database_connection()

        statement = connection.execute.call_args.args[0]
        self.assertEqual(str(statement), "SELECT 1")
        connection_context.__exit__.assert_called_once()

    def test_health_endpoint_reports_success(self) -> None:
        with patch("app.api.router.check_database_connection") as check:
            response = health_check()

        check.assert_called_once_with()
        self.assertEqual(response, {
            "status": "ok",
            "service": "pinkant-api",
            "database": "ok",
        })

    def test_health_failure_is_unhealthy_and_does_not_leak_error_details(self) -> None:
        secret_detail = "connection failed password=do-not-leak"
        with (
            patch("app.api.router.check_database_connection", side_effect=SQLAlchemyError(secret_detail)),
            self.assertLogs("app.api.router", level="WARNING") as captured,
        ):
            response = health_check()

        self.assertEqual(response.status_code, 503)
        body = json.loads(response.body)
        self.assertEqual(body, {
            "status": "unhealthy",
            "service": "pinkant-api",
            "database": "unavailable",
        })
        self.assertNotIn("do-not-leak", response.body.decode())
        self.assertNotIn("do-not-leak", "\n".join(captured.output))


if __name__ == "__main__":
    unittest.main()
