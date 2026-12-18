"""Public category browsing and product catalog APIs."""

from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db_session

from app.schemas.catalog import (
    CatalogProductPage,
    CatalogProductRead,
    CategoryRead,
    Currency,
    ProductSort,
)
from app.services.catalog import (
    CatalogNotFoundError,
    CatalogValidationError,
    get_active_category,
    get_public_product,
    list_active_categories,
    list_public_products,
)

router = APIRouter(tags=["catalog"])


@router.get("/categories", response_model=list[CategoryRead])
def get_categories(session: Session = Depends(get_db_session)) -> list[CategoryRead]:
    return list_active_categories(session)


@router.get("/categories/{category_id}", response_model=CategoryRead)
def get_category(
    category_id: UUID,
    session: Session = Depends(get_db_session),
) -> CategoryRead:
    try:
        return get_active_category(session, category_id)
    except CatalogNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from None


@router.get("/products", response_model=CatalogProductPage)
def get_products(
    q: Annotated[str | None, Query(min_length=1, max_length=200)] = None,
    category_id: UUID | None = None,
    currency: Currency | None = None,
    min_price: Annotated[
        Decimal | None,
        Query(ge=0, max_digits=12, decimal_places=2),
    ] = None,
    max_price: Annotated[
        Decimal | None,
        Query(ge=0, max_digits=12, decimal_places=2),
    ] = None,
    min_rating: Annotated[
        Decimal | None,
        Query(ge=0, le=5, max_digits=3, decimal_places=2),
    ] = None,
    sort: ProductSort = "newest",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 24,
    session: Session = Depends(get_db_session),
) -> CatalogProductPage:
    try:
        return list_public_products(
            session,
            query=q,
            category_id=category_id,
            currency=currency,
            min_price=min_price,
            max_price=max_price,
            min_rating=min_rating,
            sort=sort,
            page=page,
            page_size=page_size,
            asset_base_url=get_settings().product_asset_base_url,
        )
    except CatalogValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None


@router.get("/products/{product_id}", response_model=CatalogProductRead)
def get_product(
    product_id: UUID,
    session: Session = Depends(get_db_session),
) -> CatalogProductRead:
    try:
        return get_public_product(
            session,
            product_id,
            asset_base_url=get_settings().product_asset_base_url,
        )
    except CatalogNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from None
