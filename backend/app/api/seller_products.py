"""Approved-seller product, image metadata, and inventory APIs."""

from typing import Annotated, NoReturn
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import require_approved_seller
from app.core.config import get_settings
from app.db.session import get_db_session
from app.models.identity import SellerProfile
from app.schemas.catalog import (
    InventoryRead,
    InventoryUpdateRequest,
    ProductCreateRequest,
    ProductImageCreateRequest,
    ProductImageUpdateRequest,
    ProductStatus,
    ProductStatusUpdateRequest,
    ProductUpdateRequest,
    SellerProductImageRead,
    SellerProductPage,
    SellerProductRead,
)
from app.services.products import (
    CatalogIntegrityError,
    ProductConflictError,
    ProductNotFoundError,
    ProductValidationError,
    create_seller_product,
    create_seller_product_image,
    delete_seller_product_image,
    get_seller_product,
    list_seller_product_images,
    list_seller_products,
    update_seller_inventory,
    update_seller_product,
    update_seller_product_image,
    update_seller_product_status,
)

router = APIRouter(prefix="/seller/products", tags=["seller products"])


def _raise_service_error(exc: Exception) -> NoReturn:
    if isinstance(exc, ProductNotFoundError):
        code = status.HTTP_404_NOT_FOUND
    elif isinstance(exc, ProductValidationError):
        code = status.HTTP_422_UNPROCESSABLE_CONTENT
    elif isinstance(exc, (ProductConflictError, CatalogIntegrityError)):
        code = status.HTTP_409_CONFLICT
    else:
        code = status.HTTP_500_INTERNAL_SERVER_ERROR
    raise HTTPException(status_code=code, detail=str(exc)) from None


def _asset_base_url() -> str | None:
    return get_settings().product_asset_base_url


@router.post("", response_model=SellerProductRead, status_code=status.HTTP_201_CREATED)
def create_product(
    request: ProductCreateRequest,
    seller: SellerProfile = Depends(require_approved_seller),
    session: Session = Depends(get_db_session),
) -> SellerProductRead:
    try:
        return create_seller_product(
            session,
            seller,
            request,
            asset_base_url=_asset_base_url(),
        )
    except (ProductConflictError, ProductValidationError, CatalogIntegrityError) as exc:
        _raise_service_error(exc)


@router.get("", response_model=SellerProductPage)
def get_my_products(
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 24,
    product_status: ProductStatus | None = Query(default=None, alias="status"),
    seller: SellerProfile = Depends(require_approved_seller),
    session: Session = Depends(get_db_session),
) -> SellerProductPage:
    try:
        return list_seller_products(
            session,
            seller.id,
            status=product_status,
            page=page,
            page_size=page_size,
            asset_base_url=_asset_base_url(),
        )
    except (ProductValidationError, CatalogIntegrityError) as exc:
        _raise_service_error(exc)


@router.get("/{product_id}", response_model=SellerProductRead)
def get_my_product(
    product_id: UUID,
    seller: SellerProfile = Depends(require_approved_seller),
    session: Session = Depends(get_db_session),
) -> SellerProductRead:
    try:
        return get_seller_product(
            session,
            seller.id,
            product_id,
            asset_base_url=_asset_base_url(),
        )
    except (ProductNotFoundError, CatalogIntegrityError) as exc:
        _raise_service_error(exc)


@router.patch("/{product_id}", response_model=SellerProductRead)
def patch_my_product(
    product_id: UUID,
    request: ProductUpdateRequest,
    seller: SellerProfile = Depends(require_approved_seller),
    session: Session = Depends(get_db_session),
) -> SellerProductRead:
    try:
        return update_seller_product(
            session,
            seller.id,
            product_id,
            request.model_dump(exclude_unset=True),
            asset_base_url=_asset_base_url(),
        )
    except (
        ProductNotFoundError,
        ProductConflictError,
        ProductValidationError,
        CatalogIntegrityError,
    ) as exc:
        _raise_service_error(exc)


@router.patch("/{product_id}/status", response_model=SellerProductRead)
def patch_my_product_status(
    product_id: UUID,
    request: ProductStatusUpdateRequest,
    seller: SellerProfile = Depends(require_approved_seller),
    session: Session = Depends(get_db_session),
) -> SellerProductRead:
    try:
        return update_seller_product_status(
            session,
            seller.id,
            product_id,
            request.status,
            asset_base_url=_asset_base_url(),
        )
    except (
        ProductNotFoundError,
        ProductConflictError,
        ProductValidationError,
        CatalogIntegrityError,
    ) as exc:
        _raise_service_error(exc)


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_product(
    product_id: UUID,
    seller: SellerProfile = Depends(require_approved_seller),
    session: Session = Depends(get_db_session),
) -> Response:
    """Remove a product from sale by archiving it, preserving order references."""
    try:
        update_seller_product_status(
            session,
            seller.id,
            product_id,
            "archived",
            asset_base_url=_asset_base_url(),
        )
    except (
        ProductNotFoundError,
        ProductConflictError,
        ProductValidationError,
        CatalogIntegrityError,
    ) as exc:
        _raise_service_error(exc)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/{product_id}/inventory", response_model=InventoryRead)
def patch_my_inventory(
    product_id: UUID,
    request: InventoryUpdateRequest,
    seller: SellerProfile = Depends(require_approved_seller),
    session: Session = Depends(get_db_session),
) -> InventoryRead:
    try:
        return update_seller_inventory(
            session,
            seller.id,
            product_id,
            request.stock_on_hand,
        )
    except (
        ProductNotFoundError,
        ProductConflictError,
        ProductValidationError,
        CatalogIntegrityError,
    ) as exc:
        _raise_service_error(exc)


@router.get("/{product_id}/images", response_model=list[SellerProductImageRead])
def get_my_product_images(
    product_id: UUID,
    seller: SellerProfile = Depends(require_approved_seller),
    session: Session = Depends(get_db_session),
) -> list[SellerProductImageRead]:
    try:
        return list_seller_product_images(
            session,
            seller.id,
            product_id,
            asset_base_url=_asset_base_url(),
        )
    except ProductNotFoundError as exc:
        _raise_service_error(exc)


@router.post(
    "/{product_id}/images",
    response_model=SellerProductImageRead,
    status_code=status.HTTP_201_CREATED,
)
def create_my_product_image(
    product_id: UUID,
    request: ProductImageCreateRequest,
    seller: SellerProfile = Depends(require_approved_seller),
    session: Session = Depends(get_db_session),
) -> SellerProductImageRead:
    try:
        return create_seller_product_image(
            session,
            seller.id,
            product_id,
            request,
            asset_base_url=_asset_base_url(),
        )
    except (
        ProductNotFoundError,
        ProductConflictError,
        CatalogIntegrityError,
    ) as exc:
        _raise_service_error(exc)


@router.patch("/{product_id}/images/{image_id}", response_model=SellerProductImageRead)
def patch_my_product_image(
    product_id: UUID,
    image_id: UUID,
    request: ProductImageUpdateRequest,
    seller: SellerProfile = Depends(require_approved_seller),
    session: Session = Depends(get_db_session),
) -> SellerProductImageRead:
    try:
        return update_seller_product_image(
            session,
            seller.id,
            product_id,
            image_id,
            request.model_dump(exclude_unset=True),
            asset_base_url=_asset_base_url(),
        )
    except (
        ProductNotFoundError,
        ProductConflictError,
        CatalogIntegrityError,
        ProductValidationError,
    ) as exc:
        _raise_service_error(exc)


@router.delete("/{product_id}/images/{image_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_product_image(
    product_id: UUID,
    image_id: UUID,
    seller: SellerProfile = Depends(require_approved_seller),
    session: Session = Depends(get_db_session),
) -> Response:
    try:
        delete_seller_product_image(session, seller.id, product_id, image_id)
    except (ProductNotFoundError, ProductConflictError) as exc:
        _raise_service_error(exc)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
