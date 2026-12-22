"""Top-level API routes for PinkAnt."""

import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.api.addresses import router as addresses_router
from app.api.admin import router as admin_router
from app.api.assistant import router as assistant_router
from app.api.auth import router as auth_router
from app.api.cart import router as cart_router
from app.api.catalog import router as catalog_router
from app.api.checkout import router as checkout_router
from app.api.orders import router as orders_router
from app.api.messaging import router as messaging_router
from app.api.seller_products import router as seller_products_router
from app.db.session import DatabaseConfigurationError, check_database_connection

api_router = APIRouter()
logger = logging.getLogger(__name__)
api_router.include_router(admin_router)
api_router.include_router(assistant_router)
api_router.include_router(addresses_router)
api_router.include_router(auth_router)
api_router.include_router(cart_router)
api_router.include_router(checkout_router)
api_router.include_router(orders_router)
api_router.include_router(messaging_router)
api_router.include_router(catalog_router)
api_router.include_router(seller_products_router)


@api_router.get("/health", tags=["operations"], response_model=None)
def health_check() -> dict[str, str] | JSONResponse:
    """Report API and database readiness without exposing connection details."""
    try:
        check_database_connection()
    except DatabaseConfigurationError as exc:
        logger.error("Database configuration error: %s", exc)
        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "service": "pinkant-api",
                "database": "unavailable",
            },
        )
    except Exception as exc:
        logger.warning("Database health check failed (%s)", type(exc).__name__)
        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "service": "pinkant-api",
                "database": "unavailable",
            },
        )

    return {"status": "ok", "service": "pinkant-api", "database": "ok"}
