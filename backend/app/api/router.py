"""Top-level API routes for the foundation checkpoint."""

from fastapi import APIRouter

api_router = APIRouter()


@api_router.get("/health", tags=["operations"])
def health_check() -> dict[str, str]:
    """Report that the API process is responding; no database check is performed."""
    return {"status": "ok", "service": "pinkant-api"}
