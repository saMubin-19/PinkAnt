"""Public rule-based recommendation and product comparison endpoints."""

from typing import NoReturn

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db_session
from app.schemas.assistant import (
    AlternativeRequest,
    AlternativesRead,
    ProductComparisonRead,
    ProductComparisonRequest,
    RecommendationRequest,
    RecommendationsRead,
)
from app.services.assistant import (
    AssistantValidationError,
    compare_products,
    recommend_alternatives,
    recommend_products,
)
from app.services.catalog import CatalogNotFoundError, CatalogValidationError

router = APIRouter(prefix="/assistant", tags=["smart shopping assistant"])


def _raise_assistant_error(exc: Exception) -> NoReturn:
    if isinstance(exc, CatalogNotFoundError):
        code = status.HTTP_404_NOT_FOUND
    elif isinstance(exc, (AssistantValidationError, CatalogValidationError)):
        code = status.HTTP_422_UNPROCESSABLE_CONTENT
    else:
        code = status.HTTP_500_INTERNAL_SERVER_ERROR
    raise HTTPException(status_code=code, detail=str(exc)) from None


@router.post("/recommendations", response_model=RecommendationsRead)
def post_recommendations(
    request: RecommendationRequest,
    session: Session = Depends(get_db_session),
) -> RecommendationsRead:
    try:
        return recommend_products(session, request)
    except (AssistantValidationError, CatalogValidationError) as exc:
        _raise_assistant_error(exc)


@router.post("/compare", response_model=ProductComparisonRead)
def post_product_comparison(
    request: ProductComparisonRequest,
    session: Session = Depends(get_db_session),
) -> ProductComparisonRead:
    try:
        return compare_products(session, request)
    except (AssistantValidationError, CatalogNotFoundError) as exc:
        _raise_assistant_error(exc)


@router.post("/alternatives", response_model=AlternativesRead)
def post_alternatives(
    request: AlternativeRequest,
    session: Session = Depends(get_db_session),
) -> AlternativesRead:
    try:
        return recommend_alternatives(session, request)
    except (AssistantValidationError, CatalogNotFoundError, CatalogValidationError) as exc:
        _raise_assistant_error(exc)
