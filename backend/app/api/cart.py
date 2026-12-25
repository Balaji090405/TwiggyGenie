"""Authenticated shopping cart API routes."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas.cart import CartItemAddRequest, CartItemUpdateRequest, CartResponse
from app.security.dependencies import get_current_user
from app.services.cart_service import (
    add_cart_item,
    clear_cart,
    delete_cart_item,
    get_cart,
    update_cart_item_quantity,
)

router = APIRouter(prefix="/api/cart", tags=["cart"])


@router.get(
    "",
    response_model=CartResponse,
    summary="Get the authenticated user's cart",
)
def read_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    return get_cart(db, current_user)


@router.post(
    "/items",
    response_model=CartResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add an item to the authenticated user's cart",
)
def create_cart_item(
    payload: CartItemAddRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    return add_cart_item(
        db,
        current_user,
        dish_id=payload.dish_id,
        quantity=payload.quantity,
    )


@router.put(
    "/items/{item_id}",
    response_model=CartResponse,
    summary="Update quantity for an item in the authenticated user's cart",
)
def modify_cart_item(
    item_id: int,
    payload: CartItemUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    return update_cart_item_quantity(
        db,
        current_user,
        item_id=item_id,
        quantity=payload.quantity,
    )


@router.delete(
    "/items/{item_id}",
    response_model=CartResponse,
    summary="Remove an item from the authenticated user's cart",
)
def remove_cart_item(
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    return delete_cart_item(db, current_user, item_id=item_id)


@router.delete(
    "",
    response_model=CartResponse,
    summary="Clear all items from the authenticated user's cart",
)
def empty_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    return clear_cart(db, current_user)
