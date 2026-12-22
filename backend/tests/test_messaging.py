"""Database-independent authorization, pagination, and REST messaging tests."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.dialects.postgresql import dialect

from app.api.messaging import require_messaging_actor
from app.main import app
from app.models.identity import SellerProfile, User
from app.models.messaging import Conversation, ConversationParticipant, Message
from app.schemas.messaging import ConversationStartRequest, MessageCreateRequest
from app.services.messaging import (
    ConversationNotFoundError,
    MessagingAuthorizationError,
    MessagingConflictError,
    MessagingValidationError,
    get_conversation,
    list_conversations,
    list_messages,
    mark_conversation_read,
    send_message,
    start_customer_conversation,
)

NOW = datetime.now(timezone.utc)


def result(values):
    return SimpleNamespace(all=lambda: list(values))


def user(*, user_id=None, status="active"):
    return User(
        id=user_id or uuid4(),
        email="private@example.com",
        password_hash="unused",
        display_name="Private Name",
        account_status=status,
    )


def conversation(*, conv_id=None, status="open"):
    return Conversation(
        id=conv_id or uuid4(),
        created_by_user_id=uuid4(),
        subject="Product question",
        status=status,
        created_at=NOW,
        updated_at=NOW,
    )


class ConversationStartTests(unittest.TestCase):
    def setUp(self) -> None:
        self.customer = user()
        self.seller_user = user()
        self.seller = SellerProfile(
            id=uuid4(), user_id=self.seller_user.id,
            business_name="Private Business Ltd", public_name="Public Shop",
            application_status="approved", reviewed_by_user_id=uuid4(),
            reviewed_at=NOW, applied_at=NOW,
        )

    def test_customer_starts_conversation_with_approved_seller(self) -> None:
        session = MagicMock()
        session.scalar.side_effect = [
            self.customer,
            self.customer.id,
            self.seller,
            self.seller_user,
            self.seller_user.id,
            None,
        ]

        created, was_created = start_customer_conversation(
            session, self.customer.id, self.seller.id, "  Product question  "
        )

        self.assertTrue(was_created)
        self.assertEqual(created.subject, "Product question")
        self.assertEqual(created.created_by_user_id, self.customer.id)
        participants = session.add_all.call_args.args[0]
        self.assertEqual(len(participants), 2)
        self.assertEqual(
            {(p.user_id, p.participant_type) for p in participants},
            {(self.customer.id, "customer"), (self.seller_user.id, "seller")},
        )
        self.assertNotIn("email", created.__dict__)
        lock_query = session.scalar.call_args_list[0].args[0]
        self.assertIn("FOR UPDATE", str(lock_query.compile(dialect=dialect())))

    def test_pending_seller_cannot_start_customer_conversation(self) -> None:
        session = MagicMock()
        session.scalar.side_effect = [self.customer, self.customer.id, None]
        with self.assertRaises(ConversationNotFoundError):
            start_customer_conversation(session, self.customer.id, self.seller.id, "Question")
        session.add.assert_not_called()
        session.add_all.assert_not_called()

    def test_duplicate_open_customer_seller_relationship_is_reused(self) -> None:
        existing = conversation()
        session = MagicMock()
        session.scalar.side_effect = [
            self.customer, self.customer.id, self.seller, self.seller_user,
            self.seller_user.id, existing,
        ]
        found, created = start_customer_conversation(
            session, self.customer.id, self.seller.id, "Different subject"
        )
        self.assertIs(found, existing)
        self.assertFalse(created)
        session.add.assert_not_called()
        session.add_all.assert_not_called()

    def test_start_request_rejects_blank_subject_and_spoofed_participants(self) -> None:
        with self.assertRaises(ValidationError):
            ConversationStartRequest(seller_profile_id=self.seller.id, subject="   ")
        with self.assertRaises(ValidationError):
            ConversationStartRequest(
                seller_profile_id=self.seller.id,
                subject="Question",
                participants=[str(self.customer.id)],
            )


class MessagingAuthorizationTests(unittest.TestCase):
    def test_unapproved_seller_role_does_not_get_messaging_seller_access(self) -> None:
        seller = user()
        session = MagicMock()
        session.scalar.return_value = None
        with self.assertRaises(HTTPException) as raised:
            require_messaging_actor(seller, ["seller"], session)
        self.assertEqual(raised.exception.status_code, 403)

    def test_approved_seller_can_use_seller_participant_scope(self) -> None:
        seller = user()
        session = MagicMock()
        session.scalar.return_value = uuid4()
        actor = require_messaging_actor(seller, ["seller"], session)
        self.assertEqual(actor.user_id, seller.id)
        self.assertEqual(actor.participant_types, frozenset({"seller"}))

    def test_admin_without_support_or_participant_role_is_denied(self) -> None:
        with self.assertRaises(HTTPException) as raised:
            require_messaging_actor(user(), ["admin"], MagicMock())
        self.assertEqual(raised.exception.status_code, 403)

    def test_nonparticipant_gets_not_found_and_query_is_user_scoped(self) -> None:
        session = MagicMock()
        session.scalar.return_value = None
        with self.assertRaises(ConversationNotFoundError):
            get_conversation(
                session, uuid4(), uuid4(), allowed_types={"seller"}
            )
        sql = str(session.scalar.call_args.args[0].compile(dialect=dialect()))
        self.assertIn("conversation_participants.user_id", sql)
        self.assertIn("conversation_participants.participant_type", sql)


class MessageOperationTests(unittest.TestCase):
    def test_message_schema_rejects_empty_oversized_and_sender_spoofing(self) -> None:
        for body in ("   ", "m" * 4001):
            with self.subTest(length=len(body)):
                with self.assertRaises(ValidationError):
                    MessageCreateRequest(body=body)
        with self.assertRaises(ValidationError):
            MessageCreateRequest(body="Hi", sender_user_id=str(uuid4()))

    def test_message_sending_uses_authenticated_sender_and_preserves_timestamp(self) -> None:
        sender_id = uuid4()
        conv = conversation()
        participant = ConversationParticipant(
            id=uuid4(), conversation_id=conv.id, user_id=sender_id,
            participant_type="customer",
        )
        session = MagicMock()
        session.scalar.side_effect = [conv, participant]
        session.flush.side_effect = lambda: setattr(
            session.add.call_args.args[0], "created_at", NOW
        )

        message = send_message(
            session, conv.id, sender_id, "  Hello seller  ",
            allowed_types={"customer"},
        )

        stored = session.add.call_args.args[0]
        self.assertIsInstance(stored, Message)
        self.assertEqual(stored.sender_user_id, sender_id)
        self.assertEqual(message.sender_user_id, sender_id)
        self.assertEqual(message.body, "Hello seller")
        self.assertEqual(message.created_at, NOW)
        self.assertIsNotNone(participant.last_read_at)
        self.assertIsNotNone(conv.updated_at)

    def test_nonparticipant_cannot_send_and_closed_conversation_rejects_messages(self) -> None:
        conv = conversation()
        session = MagicMock()
        session.scalar.side_effect = [conv, None]
        with self.assertRaises(ConversationNotFoundError):
            send_message(session, conv.id, uuid4(), "Hello", allowed_types={"customer"})
        session.add.assert_not_called()

        closed = conversation(status="closed")
        participant = ConversationParticipant(
            id=uuid4(), conversation_id=closed.id, user_id=uuid4(),
            participant_type="customer",
        )
        session = MagicMock()
        session.scalar.side_effect = [closed, participant]
        with self.assertRaises(MessagingConflictError):
            send_message(
                session, closed.id, participant.user_id, "Hello",
                allowed_types={"customer"},
            )
        session.add.assert_not_called()

    def test_messages_are_paginated_and_return_in_chronological_page_order(self) -> None:
        user_id, conv_id = uuid4(), uuid4()
        participant = ConversationParticipant(
            id=uuid4(), conversation_id=conv_id, user_id=user_id,
            participant_type="seller",
        )
        old = Message(
            id=uuid4(), conversation_id=conv_id, sender_user_id=uuid4(),
            body="Earlier", created_at=NOW,
        )
        new = Message(
            id=uuid4(), conversation_id=conv_id, sender_user_id=user_id,
            body="Later", created_at=NOW + timedelta(microseconds=1),
        )
        session = MagicMock()
        session.scalar.side_effect = [participant, 8]
        session.scalars.return_value = result([new, old])

        page = list_messages(
            session, user_id, conv_id, allowed_types={"seller"}, limit=2, offset=4
        )

        self.assertEqual(page.total, 8)
        self.assertEqual(page.limit, 2)
        self.assertEqual(page.offset, 4)
        self.assertEqual([row.body for row in page.items], ["Earlier", "Later"])
        query = session.scalars.call_args.args[0]
        sql = str(query.compile(dialect=dialect()))
        self.assertIn("messages.conversation_id", sql)
        self.assertIn("messages.created_at DESC", sql)
        self.assertIn("LIMIT", sql)
        self.assertIn("OFFSET", sql)

    def test_conversation_list_is_paginated_and_counts_unread_messages(self) -> None:
        user_id = uuid4()
        conv = conversation()
        participant = ConversationParticipant(
            id=uuid4(), conversation_id=conv.id, user_id=user_id,
            participant_type="customer", last_read_at=NOW,
        )
        session = MagicMock()
        session.scalar.return_value = 7
        session.execute.return_value = result([(conv, participant, 2)])

        page = list_conversations(
            session, user_id, allowed_types={"customer"}, limit=3, offset=2
        )

        self.assertEqual(page.total, 7)
        self.assertEqual(page.items[0].unread_count, 2)
        self.assertEqual(page.items[0].last_read_at, NOW)
        self.assertEqual(page.limit, 3)
        self.assertEqual(page.offset, 2)
        sql = str(session.execute.call_args.args[0].compile(dialect=dialect()))
        self.assertIn("conversation_participants.user_id", sql)
        self.assertIn("messages.sender_user_id", sql)
        self.assertIn("LIMIT", sql)
        self.assertIn("OFFSET", sql)

    def test_seller_inbox_lists_only_conversations_where_seller_is_participant(self) -> None:
        seller_id = uuid4()
        conv = conversation()
        participant = ConversationParticipant(
            id=uuid4(), conversation_id=conv.id, user_id=seller_id,
            participant_type="seller",
        )
        session = MagicMock()
        session.scalar.return_value = 1
        session.execute.return_value = result([(conv, participant, 0)])

        page = list_conversations(
            session, seller_id, allowed_types={"seller"}, limit=10, offset=0
        )

        self.assertEqual(page.total, 1)
        self.assertEqual(page.items[0].id, conv.id)
        sql = str(session.execute.call_args.args[0].compile(dialect=dialect()))
        self.assertIn("conversation_participants.user_id", sql)
        self.assertIn("conversation_participants.participant_type", sql)

    def test_mark_read_updates_only_the_authenticated_participant(self) -> None:
        user_id, conv_id = uuid4(), uuid4()
        conv = conversation(conv_id=conv_id)
        participant = ConversationParticipant(
            id=uuid4(), conversation_id=conv_id, user_id=user_id,
            participant_type="seller",
        )
        session = MagicMock()
        session.scalar.side_effect = [conv, participant]
        timestamp = mark_conversation_read(
            session, user_id, conv_id, allowed_types={"seller"}
        )
        self.assertEqual(participant.last_read_at, timestamp)
        self.assertEqual(timestamp.tzinfo, timezone.utc)

    def test_redacted_messages_do_not_expose_original_text(self) -> None:
        user_id, conv_id = uuid4(), uuid4()
        participant = ConversationParticipant(
            id=uuid4(), conversation_id=conv_id, user_id=user_id,
            participant_type="customer",
        )
        redacted = Message(
            id=uuid4(), conversation_id=conv_id, sender_user_id=uuid4(),
            body="Sensitive original message", created_at=NOW, redacted_at=NOW,
        )
        session = MagicMock()
        session.scalar.side_effect = [participant, 1]
        session.scalars.return_value = result([redacted])
        page = list_messages(
            session, user_id, conv_id, allowed_types={"customer"}
        )
        self.assertEqual(page.items[0].body, "[message removed]")


class MessagingRouteTests(unittest.TestCase):
    def test_routes_are_registered_and_authenticated(self) -> None:
        paths = app.openapi()["paths"]
        expected = {
            "/api/v1/conversations": ("get", "post"),
            "/api/v1/conversations/{conversation_id}": ("get",),
            "/api/v1/conversations/{conversation_id}/messages": ("get", "post"),
            "/api/v1/conversations/{conversation_id}/read": ("post",),
        }
        for path, methods in expected.items():
            for method in methods:
                with self.subTest(path=path, method=method):
                    self.assertIn(method, paths[path])
                    self.assertIn("security", paths[path][method])


if __name__ == "__main__":
    unittest.main()
