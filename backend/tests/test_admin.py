"""Database-independent tests for administrator seller and category workflows."""

from datetime import datetime, timezone
import unittest
from unittest.mock import MagicMock, patch
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.dialects.postgresql import dialect
from sqlalchemy.exc import IntegrityError

from app.api.admin import get_seller_applications
from app.main import app
from app.models.audit import AuditEvent
from app.models.catalog import Category
from app.models.identity import Role, SellerProfile, SellerStatusHistory, User, UserRole
from app.schemas.admin import (
    CategoryAdminCreateRequest,
    CategoryAdminUpdateRequest,
    SellerApplicationDecisionRequest,
)
from app.services.admin import (
    AdminConflictError,
    AdminValidationError,
    create_category,
    decide_seller_application,
    update_category,
)

NOW = datetime.now(timezone.utc)


def admin_fixture() -> User:
    return User(
        id=uuid4(),
        email="admin@example.com",
        password_hash="not-used-in-these-tests",
        display_name="Administrator",
        account_status="active",
    )


def seller_application_fixture(user_id=None) -> SellerProfile:
    return SellerProfile(
        id=uuid4(),
        user_id=user_id or uuid4(),
        business_name="Textile House Ltd",
        public_name="Textile House",
        application_status="pending",
        application_note="Local apparel seller",
        reviewed_by_user_id=None,
        reviewed_at=None,
        applied_at=NOW,
        decision_note=None,
    )


class AdminSchemaTests(unittest.TestCase):
    def test_seller_decision_rejects_extra_fields_and_normalizes_reason(self) -> None:
        request = SellerApplicationDecisionRequest(decision="approve", reason="  verified  ")
        self.assertEqual(request.reason, "verified")
        with self.assertRaises(ValidationError):
            SellerApplicationDecisionRequest.model_validate(
                {"decision": "approve", "application_status": "approved"}
            )

    def test_category_create_and_update_validate_fields(self) -> None:
        request = CategoryAdminCreateRequest(name="  Apparel ", slug=" APPAREL ")
        self.assertEqual(request.name, "Apparel")
        self.assertEqual(request.slug, "apparel")
        with self.assertRaises(ValidationError):
            CategoryAdminCreateRequest(name="Fashion", slug="bad slug")
        with self.assertRaises(ValidationError):
            CategoryAdminUpdateRequest.model_validate({})
        with self.assertRaises(ValidationError):
            CategoryAdminUpdateRequest.model_validate({"is_active": None})
        self.assertIsNone(CategoryAdminUpdateRequest(parent_id=None).parent_id)


class SellerAdministrationTests(unittest.TestCase):
    def test_approval_updates_profile_history_role_and_audit_atomically(self) -> None:
        administrator = admin_fixture()
        profile = seller_application_fixture()
        session = MagicMock()
        session.scalar.return_value = profile
        seller_role = Role(role_code="seller", description="Approved marketplace seller")

        with patch("app.services.admin.ensure_role", return_value=seller_role) as ensure_role:
            result = decide_seller_application(
                session,
                administrator,
                profile.id,
                decision="approve",
                reason="Documents reviewed",
            )

        self.assertIs(result, profile)
        self.assertEqual(profile.application_status, "approved")
        self.assertEqual(profile.reviewed_by_user_id, administrator.id)
        self.assertIsNotNone(profile.reviewed_at)
        ensure_role.assert_called_once_with(session, "seller")
        session.execute.assert_called_once()
        role_upsert = str(session.execute.call_args.args[0].compile(dialect=dialect()))
        self.assertIn("ON CONFLICT", role_upsert)
        self.assertIn("DO UPDATE SET granted_by_user_id", role_upsert)
        added = [call.args[0] for call in session.add.call_args_list]
        history = next(item for item in added if isinstance(item, SellerStatusHistory))
        audit = next(item for item in added if isinstance(item, AuditEvent))
        self.assertEqual((history.from_status, history.to_status), ("pending", "approved"))
        self.assertEqual(history.changed_by_user_id, administrator.id)
        self.assertEqual(history.reason, "Documents reviewed")
        self.assertEqual(audit.action, "seller.application.approved")
        self.assertEqual(audit.actor_user_id, administrator.id)
        self.assertEqual(audit.entity_id, profile.id)
        session.flush.assert_called_once_with()

    def test_rejection_does_not_grant_seller_role_and_records_audit(self) -> None:
        administrator = admin_fixture()
        profile = seller_application_fixture()
        session = MagicMock()
        session.scalar.return_value = profile

        with patch("app.services.admin.ensure_role") as ensure_role:
            decide_seller_application(
                session,
                administrator,
                profile.id,
                decision="reject",
                reason="Insufficient documentation",
            )

        self.assertEqual(profile.application_status, "rejected")
        ensure_role.assert_not_called()
        added = [call.args[0] for call in session.add.call_args_list]
        self.assertFalse(any(isinstance(item, UserRole) for item in added))
        history = next(item for item in added if isinstance(item, SellerStatusHistory))
        audit = next(item for item in added if isinstance(item, AuditEvent))
        self.assertEqual(history.to_status, "rejected")
        self.assertEqual(audit.action, "seller.application.rejected")
        # Rejection deletes any stale seller grant rather than creating one.
        self.assertEqual(session.execute.call_count, 1)

    def test_admin_cannot_decide_own_application_or_redecide_a_closed_one(self) -> None:
        administrator = admin_fixture()
        own_profile = seller_application_fixture(user_id=administrator.id)
        session = MagicMock()
        session.scalar.return_value = own_profile
        with self.assertRaises(AdminValidationError):
            decide_seller_application(
                session, administrator, own_profile.id, decision="approve"
            )
        session.add.assert_not_called()

        own_profile.user_id = uuid4()
        own_profile.application_status = "approved"
        with self.assertRaises(AdminConflictError):
            decide_seller_application(
                session, administrator, own_profile.id, decision="reject"
            )


class CategoryAdministrationTests(unittest.TestCase):
    def test_admin_creates_and_updates_categories_with_audit_events(self) -> None:
        administrator = admin_fixture()
        session = MagicMock()
        request = CategoryAdminCreateRequest(name="Clothing", slug="clothing")
        created = create_category(session, administrator, request)
        self.assertEqual(created.name, "Clothing")
        self.assertTrue(created.is_active)
        self.assertEqual(created.sort_order, 0)
        added = [call.args[0] for call in session.add.call_args_list]
        self.assertTrue(any(isinstance(item, AuditEvent) for item in added))
        session.flush.assert_called_once_with()

        existing = Category(
            id=uuid4(),
            name="Clothing",
            slug="clothing",
            is_active=True,
            sort_order=0,
        )
        session.scalar.return_value = existing
        updated = update_category(
            session,
            administrator,
            existing.id,
            CategoryAdminUpdateRequest(is_active=False).model_dump(exclude_unset=True),
        )
        self.assertIs(updated, existing)
        self.assertFalse(updated.is_active)

    def test_category_parent_must_exist_and_cannot_create_a_cycle(self) -> None:
        administrator = admin_fixture()
        session = MagicMock()
        child_id = uuid4()
        parent_id = uuid4()
        category = Category(
            id=child_id,
            name="Child",
            slug="child",
            parent_id=parent_id,
            is_active=True,
            sort_order=0,
        )
        session.scalar.side_effect = [category, Category(
            id=parent_id,
            name="Parent",
            slug="parent",
            parent_id=child_id,
            is_active=True,
            sort_order=0,
        )]
        with self.assertRaises(AdminValidationError):
            update_category(
                session,
                administrator,
                child_id,
                {"name": "Renamed"},
            )

    def test_category_integrity_conflict_is_sanitized(self) -> None:
        session = MagicMock()
        session.flush.side_effect = IntegrityError("insert", {}, RuntimeError("duplicate"))
        with self.assertRaisesRegex(AdminConflictError, "existing category constraint"):
            create_category(
                session,
                admin_fixture(),
                CategoryAdminCreateRequest(name="Clothing", slug="clothing"),
            )


class AdminRouteTests(unittest.TestCase):
    def test_admin_routes_are_registered_and_require_bearer_auth(self) -> None:
        paths = app.openapi()["paths"]
        expected = {
            "/api/v1/admin/seller-applications": ("get",),
            "/api/v1/admin/seller-applications/{application_id}/decision": ("post",),
            "/api/v1/admin/categories": ("get", "post"),
            "/api/v1/admin/categories/{category_id}": ("patch",),
        }
        for path, methods in expected.items():
            for method in methods:
                with self.subTest(path=path, method=method):
                    self.assertIn(method, paths[path])
                    self.assertIn("security", paths[path][method])

    def test_admin_routes_reject_non_admin_roles(self) -> None:
        from app.api.dependencies import require_roles

        with self.assertRaises(HTTPException) as raised:
            require_roles("admin")(admin_fixture(), ["customer"])
        self.assertEqual(raised.exception.status_code, 403)

    def test_application_listing_uses_selected_status_filter(self) -> None:
        session = MagicMock()
        session.execute.return_value.all.return_value = []
        result = get_seller_applications(
            "pending", 1, 50, admin_fixture(), session
        )
        self.assertEqual(result, [])
        statement = session.execute.call_args.args[0]
        self.assertIn("seller_profiles.application_status", str(statement))


if __name__ == "__main__":
    unittest.main()
