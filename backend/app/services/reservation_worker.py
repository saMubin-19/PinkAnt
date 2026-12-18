"""Periodic reservation expiry worker for persistent FastAPI processes."""

import asyncio
import logging

from app.db.session import SessionLocal, get_engine
from app.services.reservations import expire_due_reservations

logger = logging.getLogger(__name__)


def _run_expiry_pass() -> None:
    session = None
    try:
        session = SessionLocal(bind=get_engine())
        expired_orders = expire_due_reservations(session)
        session.commit()
        if expired_orders:
            logger.info("Expired %d unpaid order reservations.", expired_orders)
    except Exception as exc:
        if session is not None:
            session.rollback()
        logger.warning("Reservation expiry pass failed (%s).", type(exc).__name__)
    finally:
        if session is not None:
            session.close()


async def run_reservation_expiry_worker(interval_seconds: int = 60) -> None:
    """Release expired unpaid reservations in short independent transactions."""
    while True:
        await asyncio.sleep(interval_seconds)
        pass_task = asyncio.create_task(asyncio.to_thread(_run_expiry_pass))
        try:
            await asyncio.shield(pass_task)
        except asyncio.CancelledError:
            await pass_task
            raise
