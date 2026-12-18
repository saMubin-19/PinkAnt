"""Database-independent tests for customer-owned checkout addresses."""

from datetime import datetime, timezone
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock
from uuid import uuid4

from pydantic import ValidationError
from sqlalchemy.dialects.postgresql import dialect

from app.models.identity import CustomerAddress, User
from app.schemas.addresses import CustomerAddressCreateRequest
from app.services.addresses import create_customer_address, list_customer_addresses

NOW = datetime.now(timezone.utc)


def request(*, is_default: bool = False) -> CustomerAddressCreateRequest:
    return CustomerAddressCreateRequest(
        label="  Home  ",
        recipient_name="  Buyer Name  ",
        recipient_phone=" +8801000000000 ",
        country_code=" bd ",
        region=" Dhaka ",
        city=" Dhaka ",
        postal_code=" 1200 ",
        address_line1=" 1 Main Road ",
        is_default=is_default,
    )


class CustomerAddressTests(unittest.TestCase):
    def test_request_normalizes_address_and_country_fields(self) -> None:
        value = request()
        self.assertEqual(value.label, "Home")
        self.assertEqual(value.recipient_name, "Buyer Name")
        self.assertEqual(value.country_code, "BD")
        self.assertEqual(value.address_line1, "1 Main Road")

    def test_request_rejects_blank_required_fields_and_extra_owner_ids(self) -> None:
        payload = request().model_dump()
        payload["recipient_name"] = "   "
        with self.assertRaises(ValidationError):
            CustomerAddressCreateRequest.model_validate(payload)
        payload = request().model_dump()
        payload["user_id"] = str(uuid4())
        with self.assertRaises(ValidationError):
            CustomerAddressCreateRequest.model_validate(payload)

    def test_default_address_creation_is_owned_and_serialized_by_user(self) -> None:
        user_id = uuid4()
        user = User(
            id=user_id, email="buyer@example.com", password_hash="unused",
            display_name="Buyer", account_status="active",
        )
        session = MagicMock()
        session.scalar.return_value = user
        session.flush.side_effect = lambda: setattr(session.add.call_args.args[0], "created_at", NOW)

        address = create_customer_address(session, user_id, request(is_default=True))

        self.assertEqual(address.country_code, "BD")
        self.assertTrue(address.is_default)
        added = session.add.call_args.args[0]
        self.assertIsInstance(added, CustomerAddress)
        self.assertEqual(added.user_id, user_id)
        self.assertEqual(added.recipient_name, "Buyer Name")
        statement = session.execute.call_args.args[0]
        sql = str(statement.compile(dialect=dialect()))
        self.assertIn("customer_addresses.user_id", sql)
        self.assertIn("customer_addresses.is_default", sql)
        lock_statement = session.scalar.call_args.args[0]
        self.assertIn("FOR UPDATE", str(lock_statement.compile(dialect=dialect())))

    def test_address_listing_is_scoped_to_authenticated_user(self) -> None:
        session = MagicMock()
        session.scalars.return_value.all.return_value = []
        self.assertEqual(list_customer_addresses(session, uuid4()), [])
        statement = session.scalars.call_args.args[0]
        sql = str(statement.compile(dialect=dialect()))
        self.assertIn("customer_addresses.user_id", sql)


if __name__ == "__main__":
    unittest.main()
