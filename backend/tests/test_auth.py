"""Database-independent tests for authentication and authorization behavior."""

from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
import unittest
from types import SimpleNamespace
from uuid import UUID, uuid4
from unittest.mock import MagicMock, patch

import jwt
from argon2 import extract_parameters
from argon2.low_level import Type as Argon2Type
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import SecretStr, ValidationError

from app.api.auth import get_my_profile, login, patch_my_profile, register
from app.core.rate_limit import LoginRateLimiter
from app.api.dependencies import (
    get_current_role_codes,
    get_current_user,
    require_approved_seller,
    require_roles,
)
from app.core.security import (
    JWTConfigurationError,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.models.identity import (
    Role,
    SellerProfile,
    SellerStatusHistory,
    User,
    UserRole,
)
from app.schemas.auth import (
    LoginRequest,
    ProfileUpdateRequest,
    RegistrationRequest,
    SellerApplicationRequest,
)
from app.services.auth import (
    DuplicateEmailError,
    DuplicateSellerApplicationError,
    InvalidCredentialsError,
    authenticate_user,
    create_seller_application,
    register_customer,
    update_user_profile,
)
from app.main import app


def make_user(
    *,
    user_id: UUID | None = None,
    email: str = "buyer@example.com",
    password_hash: str = "unused-hash",
    status: str = "active",
) -> User:
    return User(
        id=user_id or uuid4(),
        email=email,
        password_hash=password_hash,
        display_name="PinkAnt Buyer",
        phone=None,
        account_status=status,
    )


def test_settings() -> MagicMock:
    settings = MagicMock()
    settings.jwt_secret_key = SecretStr("t" * 48)
    settings.access_token_expire_minutes = 15
    return settings


def request_stub(client_ip: str) -> SimpleNamespace:
    return SimpleNamespace(
        client=SimpleNamespace(host=client_ip),
        headers={"x-forwarded-for": "198.51.100.200"},
    )


class PasswordAndTokenTests(unittest.TestCase):
    def test_password_uses_argon2id_and_verifies(self) -> None:
        password = "correct horse battery staple"
        password_hash = hash_password(password)

        self.assertTrue(password_hash.startswith("$argon2id$"))
        self.assertEqual(extract_parameters(password_hash).type, Argon2Type.ID)
        self.assertNotEqual(password_hash, password)
        self.assertTrue(verify_password(password_hash, password))
        self.assertFalse(verify_password(password_hash, "wrong password value"))
        self.assertFalse(verify_password("not-an-argon2-hash", password))

    def test_password_length_is_enforced_before_hashing(self) -> None:
        with self.assertRaises(ValueError):
            hash_password("short")

    def test_access_token_contains_a_verifiable_uuid_subject(self) -> None:
        user_id = uuid4()
        token = create_access_token(user_id, settings=test_settings())

        self.assertEqual(decode_access_token(token, settings=test_settings()), user_id)
        claims = jwt.decode(
            token,
            "t" * 48,
            algorithms=["HS256"],
            issuer="pinkant-api",
        )
        self.assertNotIn("roles", claims)

    def test_invalid_and_expired_access_tokens_are_rejected(self) -> None:
        settings = test_settings()
        with self.assertRaises(jwt.InvalidTokenError):
            decode_access_token("not-a-jwt", settings=settings)

        different_key_settings = test_settings()
        different_key_settings.jwt_secret_key = SecretStr("x" * 48)
        incorrectly_signed = create_access_token(
            uuid4(), settings=different_key_settings
        )
        with self.assertRaises(jwt.InvalidTokenError):
            decode_access_token(incorrectly_signed, settings=settings)

        expired = create_access_token(
            uuid4(),
            settings=settings,
            expires_delta=timedelta(seconds=-1),
        )
        with self.assertRaises(jwt.ExpiredSignatureError):
            decode_access_token(expired, settings=settings)

    def test_missing_or_weak_jwt_secret_fails_closed(self) -> None:
        missing = MagicMock()
        missing.jwt_secret_key = None
        missing.access_token_expire_minutes = 15
        with self.assertRaises(JWTConfigurationError):
            create_access_token(uuid4(), settings=missing)

        weak = MagicMock()
        weak.jwt_secret_key = SecretStr("too-short")
        weak.access_token_expire_minutes = 15
        with self.assertRaises(JWTConfigurationError):
            create_access_token(uuid4(), settings=weak)


class AuthenticationServiceTests(unittest.TestCase):
    def test_customer_registration_hashes_password_and_assigns_only_customer(self) -> None:
        session = MagicMock()
        session.scalar.return_value = None
        session.get.return_value = Role(
            role_code="customer", description="Marketplace customer"
        )
        request = RegistrationRequest(
            email="  BUYER@Example.com ",
            password="a long secure password",
            display_name=" Buyer Name ",
        )

        user = register_customer(session, request)

        self.assertEqual(user.email, "buyer@example.com")
        self.assertEqual(user.account_status, "active")
        self.assertNotEqual(user.password_hash, request.password)
        added_objects = [call.args[0] for call in session.add.call_args_list]
        self.assertTrue(any(isinstance(item, User) for item in added_objects))
        assignments = [item for item in added_objects if isinstance(item, UserRole)]
        self.assertEqual(len(assignments), 1)
        self.assertEqual(assignments[0].role_code, "customer")
        self.assertEqual(assignments[0].user_id, user.id)

    def test_duplicate_customer_email_is_rejected_before_insert(self) -> None:
        session = MagicMock()
        session.scalar.return_value = uuid4()
        request = RegistrationRequest(
            email="buyer@example.com",
            password="a long secure password",
            display_name="Buyer Name",
        )

        with self.assertRaises(DuplicateEmailError):
            register_customer(session, request)

        session.add.assert_not_called()

    def test_customer_cannot_choose_an_elevated_role(self) -> None:
        with self.assertRaises(ValidationError):
            RegistrationRequest.model_validate(
                {
                    "email": "buyer@example.com",
                    "password": "a long secure password",
                    "display_name": "Buyer Name",
                    "role_code": "admin",
                }
            )

    def test_login_rejects_incorrect_password_with_generic_error(self) -> None:
        session = MagicMock()
        session.scalar.return_value = make_user(password_hash=hash_password("correct password"))

        with self.assertRaisesRegex(InvalidCredentialsError, "Email or password"):
            authenticate_user(session, "buyer@example.com", "incorrect password")

    def test_login_authenticates_the_registered_password(self) -> None:
        user = make_user(password_hash=hash_password("correct password"))
        session = MagicMock()
        session.scalar.return_value = user

        self.assertIs(
            authenticate_user(session, user.email, "correct password"),
            user,
        )

    def test_login_rejects_unknown_and_disabled_accounts_generically(self) -> None:
        session = MagicMock()
        session.scalar.return_value = None
        with self.assertRaisesRegex(InvalidCredentialsError, "Email or password"):
            authenticate_user(session, "missing@example.com", "some password")

        session.scalar.return_value = make_user(
            password_hash=hash_password("correct password"), status="disabled"
        )
        with self.assertRaisesRegex(InvalidCredentialsError, "Email or password"):
            authenticate_user(session, "buyer@example.com", "correct password")

    def test_seller_application_starts_pending_and_has_initial_history(self) -> None:
        user = make_user()
        session = MagicMock()
        session.scalar.return_value = None
        request = SellerApplicationRequest(
            business_name="Pink Ant Textiles",
            public_name="Pink Ant Textiles",
            application_note="Local apparel seller",
        )

        profile = create_seller_application(session, user, request)

        self.assertEqual(profile.application_status, "pending")
        self.assertIsNone(profile.reviewed_by_user_id)
        self.assertIsNone(profile.reviewed_at)
        added_objects = [call.args[0] for call in session.add.call_args_list]
        history = next(item for item in added_objects if isinstance(item, SellerStatusHistory))
        self.assertIsNone(history.from_status)
        self.assertEqual(history.to_status, "pending")
        self.assertEqual(history.changed_by_user_id, user.id)
        self.assertFalse(any(
            isinstance(item, UserRole) and item.role_code == "seller"
            for item in added_objects
        ))

    def test_duplicate_seller_application_is_rejected(self) -> None:
        user = make_user()
        session = MagicMock()
        session.scalar.return_value = uuid4()

        with self.assertRaises(DuplicateSellerApplicationError):
            create_seller_application(
                session,
                user,
                SellerApplicationRequest(
                    business_name="Business",
                    public_name="Public Store",
                ),
            )
        session.add.assert_not_called()

    def test_profile_service_updates_only_safe_fields(self) -> None:
        user = make_user()
        session = MagicMock()
        patch_request = ProfileUpdateRequest(phone=None)

        update_user_profile(
            session,
            user,
            patch_request.model_dump(exclude_unset=True),
        )

        self.assertIsNone(user.phone)
        self.assertEqual(user.account_status, "active")
        self.assertEqual(user.email, "buyer@example.com")
        session.flush.assert_called_once_with()

    def test_profile_schema_rejects_mass_assignment(self) -> None:
        with self.assertRaises(ValidationError):
            ProfileUpdateRequest.model_validate(
                {"display_name": "Changed", "account_status": "disabled"}
            )
        with self.assertRaises(ValidationError):
            ProfileUpdateRequest.model_validate({"role_code": "admin"})


class AuthenticationDependencyTests(unittest.TestCase):
    def test_current_user_requires_valid_bearer_and_active_database_user(self) -> None:
        user = make_user()
        session = MagicMock()
        session.get.return_value = user
        credentials = HTTPAuthorizationCredentials(
            scheme="Bearer", credentials="signed-token"
        )
        with patch("app.api.dependencies.decode_access_token", return_value=user.id):
            self.assertIs(get_current_user(credentials, session), user)

        with self.assertRaises(HTTPException) as missing:
            get_current_user(None, session)
        self.assertEqual(missing.exception.status_code, 401)
        self.assertEqual(missing.exception.headers["WWW-Authenticate"], "Bearer")

        with patch(
            "app.api.dependencies.decode_access_token",
            side_effect=jwt.InvalidTokenError("invalid"),
        ):
            with self.assertRaises(HTTPException) as invalid:
                get_current_user(credentials, session)
        self.assertEqual(invalid.exception.status_code, 401)

        session.get.return_value = None
        with patch("app.api.dependencies.decode_access_token", return_value=user.id):
            with self.assertRaises(HTTPException) as deleted:
                get_current_user(credentials, session)
        self.assertEqual(deleted.exception.status_code, 401)

    def test_role_authorization_returns_403_for_missing_roles(self) -> None:
        user = make_user()
        admin_dependency = require_roles("admin")

        self.assertIs(admin_dependency(user, ["admin"]), user)
        with self.assertRaises(HTTPException) as denied:
            admin_dependency(user, ["customer"])
        self.assertEqual(denied.exception.status_code, 403)

    def test_pending_seller_is_denied_and_approved_seller_is_allowed(self) -> None:
        user = make_user()
        session = MagicMock()
        session.scalar.return_value = SellerProfile(
            id=uuid4(),
            user_id=user.id,
            business_name="Business",
            public_name="Store",
            application_status="pending",
        )
        with self.assertRaises(HTTPException) as pending:
            require_approved_seller(user, ["seller"], session)
        self.assertEqual(pending.exception.status_code, 403)
        session.scalar.assert_called_once()

        with self.assertRaises(HTTPException) as no_role:
            require_approved_seller(user, ["customer"], session)
        self.assertEqual(no_role.exception.status_code, 403)
        self.assertEqual(session.scalar.call_count, 1)

    def test_current_roles_are_loaded_from_database(self) -> None:
        user = make_user()
        session = MagicMock()
        session.scalars.return_value.all.return_value = ["customer"]

        self.assertEqual(get_current_role_codes(user, session), ["customer"])
        session.scalars.assert_called_once()

        approved = SellerProfile(
            id=uuid4(),
            user_id=user.id,
            business_name="Business",
            public_name="Store",
            application_status="approved",
        )
        session.scalar.return_value = approved
        self.assertIs(require_approved_seller(user, ["seller"], session), approved)


class AuthenticationRouteTests(unittest.TestCase):
    def test_profile_routes_return_and_update_only_the_authenticated_user(self) -> None:
        user = make_user()
        profile = get_my_profile(user, ["customer"])
        self.assertEqual(profile.id, user.id)
        self.assertEqual(profile.roles, ["customer"])
        self.assertNotIn("password_hash", profile.model_dump())

        session = MagicMock()
        response = patch_my_profile(
            ProfileUpdateRequest(display_name="New Name"),
            user,
            ["customer"],
            session,
        )
        self.assertEqual(response.id, user.id)
        self.assertEqual(response.display_name, "New Name")
        self.assertEqual(user.email, "buyer@example.com")
        self.assertEqual(user.account_status, "active")

    def test_authentication_routes_are_registered_under_api_v1(self) -> None:
        paths = app.openapi()["paths"]
        self.assertIn("post", paths["/api/v1/auth/register"])
        self.assertIn("post", paths["/api/v1/auth/login"])
        self.assertIn("429", paths["/api/v1/auth/login"]["post"]["responses"])
        self.assertIn("get", paths["/api/v1/auth/me"])
        self.assertIn("patch", paths["/api/v1/auth/me"])
        self.assertIn("post", paths["/api/v1/auth/register-seller"])

    def test_cors_allows_auth_requests_with_explicit_origins(self) -> None:
        cors = next(
            middleware
            for middleware in app.user_middleware
            if middleware.cls.__name__ == "CORSMiddleware"
        )
        options = cors.kwargs
        self.assertNotIn("*", options["allow_origins"])
        self.assertFalse(options["allow_credentials"])
        self.assertIn("POST", options["allow_methods"])
        self.assertIn("PATCH", options["allow_methods"])
        self.assertIn("DELETE", options["allow_methods"])
        self.assertIn("Authorization", options["allow_headers"])

    def test_registration_response_excludes_password_hash(self) -> None:
        user = make_user(password_hash=hash_password("correct password value"))
        request = RegistrationRequest(
            email=user.email,
            password="correct password value",
            display_name=user.display_name,
        )
        session = MagicMock()
        with (
            patch("app.api.auth.register_customer", return_value=user),
            patch("app.api.auth.get_user_role_codes", return_value=["customer"]),
        ):
            response = register(request, session)

        self.assertEqual(response.roles, ["customer"])
        self.assertNotIn("password_hash", response.model_dump())
        self.assertNotIn("password", response.model_dump())

    def test_login_route_returns_short_lived_bearer_token(self) -> None:
        user = make_user()
        session = MagicMock()
        settings = test_settings()
        http_request = request_stub("192.0.2.10")
        with (
            patch("app.api.auth.authenticate_user", return_value=user),
            patch("app.api.auth.get_settings", return_value=settings),
            patch("app.api.auth.create_access_token", return_value="signed-access-token"),
            patch("app.api.auth.get_user_role_codes", return_value=["customer"]),
            patch(
                "app.api.auth._login_rate_limiter.check_and_record",
                return_value=True,
            ) as check_limit,
        ):
            response = login(
                LoginRequest(email=user.email, password="correct password value"),
                http_request,
                session,
            )

        self.assertEqual(response.access_token, "signed-access-token")
        self.assertEqual(response.token_type, "bearer")
        self.assertEqual(response.expires_in, 900)
        self.assertEqual(response.user.roles, ["customer"])
        check_limit.assert_called_once_with("192.0.2.10")

    def test_login_rate_limit_returns_generic_429_before_password_verification(self) -> None:
        request = LoginRequest(email="buyer@example.com", password="wrong password")
        http_request = request_stub("192.0.2.11")
        with (
            patch("app.api.auth._login_rate_limiter.check_and_record", return_value=False),
            patch("app.api.auth.authenticate_user") as authenticate,
        ):
            with self.assertRaises(HTTPException) as raised:
                login(request, http_request, MagicMock())
        self.assertEqual(raised.exception.status_code, 429)
        self.assertEqual(raised.exception.detail, "Too many login attempts. Try again later.")
        self.assertNotIn(request.email, raised.exception.detail)
        authenticate.assert_not_called()

    def test_login_fails_closed_when_signing_secret_is_missing(self) -> None:
        user = make_user()
        session = MagicMock()
        settings = test_settings()
        settings.jwt_secret_key = None
        with (
            patch("app.api.auth.authenticate_user", return_value=user),
            patch("app.api.auth.get_settings", return_value=settings),
            patch("app.api.auth.get_user_role_codes", return_value=["customer"]),
        ):
            with self.assertRaises(HTTPException) as raised:
                login(
                    LoginRequest(email=user.email, password="correct password value"),
                    request_stub("192.0.2.12"),
                    session,
                )

        self.assertEqual(raised.exception.status_code, 503)
        self.assertEqual(
            raised.exception.detail,
            "Authentication service is not configured.",
        )


class LoginRateLimiterTests(unittest.TestCase):
    def test_default_policy_is_twenty_attempts_per_ip_per_minute(self) -> None:
        limiter = LoginRateLimiter()
        for _ in range(20):
            self.assertTrue(limiter.check_and_record("192.0.2.1"))
        self.assertFalse(limiter.check_and_record("192.0.2.1"))

    def test_per_ip_attempt_limit_is_enforced(self) -> None:
        limiter = LoginRateLimiter(ip_limit=2, ip_window_seconds=60)
        self.assertTrue(limiter.check_and_record("192.0.2.1"))
        self.assertTrue(limiter.check_and_record("192.0.2.1"))
        self.assertFalse(limiter.check_and_record("192.0.2.1"))

    def test_expired_attempts_allow_login_again(self) -> None:
        now = [100.0]
        limiter = LoginRateLimiter(
            ip_limit=1,
            ip_window_seconds=60,
            clock=lambda: now[0],
        )
        self.assertTrue(limiter.check_and_record("192.0.2.1"))
        self.assertFalse(limiter.check_and_record("192.0.2.1"))
        now[0] += 61
        self.assertTrue(limiter.check_and_record("192.0.2.1"))

    def test_expired_buckets_are_cleaned_when_capacity_is_reached(self) -> None:
        now = [100.0]
        limiter = LoginRateLimiter(
            ip_limit=2,
            ip_window_seconds=60,
            max_tracked_keys=2,
            clock=lambda: now[0],
        )
        self.assertTrue(limiter.check_and_record("192.0.2.1"))
        self.assertTrue(limiter.check_and_record("192.0.2.2"))
        now[0] += 61

        self.assertTrue(limiter.check_and_record("192.0.2.3"))
        self.assertEqual(len(limiter._by_ip), 1)
        self.assertIn(limiter._key("192.0.2.3"), limiter._by_ip)

    def test_full_bucket_map_evicts_lru_bucket_for_new_ip(self) -> None:
        limiter = LoginRateLimiter(ip_limit=2, max_tracked_keys=2)
        self.assertTrue(limiter.check_and_record("192.0.2.1"))
        self.assertTrue(limiter.check_and_record("192.0.2.2"))

        self.assertTrue(limiter.check_and_record("192.0.2.3"))
        self.assertEqual(len(limiter._by_ip), 2)
        self.assertNotIn(limiter._key("192.0.2.1"), limiter._by_ip)
        self.assertTrue(limiter.check_and_record("192.0.2.1"))

    def test_concurrent_attempts_never_exceed_ip_limit(self) -> None:
        limiter = LoginRateLimiter(ip_limit=20, max_tracked_keys=10)
        with ThreadPoolExecutor(max_workers=16) as executor:
            results = list(
                executor.map(
                    limiter.check_and_record,
                    ["192.0.2.1"] * 100,
                )
            )

        self.assertEqual(sum(results), 20)

    def test_one_ip_limit_does_not_block_same_account_from_another_ip(self) -> None:
        limiter = LoginRateLimiter(ip_limit=2)
        self.assertTrue(limiter.check_and_record("192.0.2.1"))
        self.assertTrue(limiter.check_and_record("192.0.2.1"))
        self.assertFalse(limiter.check_and_record("192.0.2.1"))
        self.assertTrue(limiter.check_and_record("192.0.2.2"))


class LoginRateLimitRouteTests(unittest.TestCase):
    def test_repeated_failures_from_one_ip_return_429_but_other_ip_can_login(self) -> None:
        user = make_user()
        limiter = LoginRateLimiter(ip_limit=2)
        login_request = LoginRequest(email=user.email, password="some password")
        session = MagicMock()
        settings = test_settings()
        with (
            patch("app.api.auth._login_rate_limiter", limiter),
            patch(
                "app.api.auth.authenticate_user",
                side_effect=[
                    InvalidCredentialsError("invalid"),
                    InvalidCredentialsError("invalid"),
                    user,
                ],
            ) as authenticate,
            patch("app.api.auth.get_settings", return_value=settings),
            patch("app.api.auth.create_access_token", return_value="signed-access-token"),
            patch("app.api.auth.get_user_role_codes", return_value=["customer"]),
        ):
            for _ in range(2):
                with self.assertRaises(HTTPException) as failed:
                    login(login_request, request_stub("192.0.2.10"), session)
                self.assertEqual(failed.exception.status_code, 401)

            with self.assertRaises(HTTPException) as limited:
                login(login_request, request_stub("192.0.2.10"), session)
            self.assertEqual(limited.exception.status_code, 429)

            response = login(login_request, request_stub("192.0.2.11"), session)

        self.assertEqual(response.access_token, "signed-access-token")
        self.assertEqual(authenticate.call_count, 3)


if __name__ == "__main__":
    unittest.main()
