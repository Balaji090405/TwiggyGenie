"""Authenticated Group Ordering API routes (Bonus 3)."""

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas.order import OrderResponse
from app.security.dependencies import get_current_user
from app.services.group_order_service import (
    add_group_order_item,
    confirm_group_order,
    create_group_order,
    get_group_order_for_user,
    join_group_order,
    list_user_groups,
    preview_group_order,
    remove_group_order_item,
)

router = APIRouter(prefix="/api/groups", tags=["groups"])


class GroupCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(default="Group Order", min_length=1, max_length=160)
    restaurant_id: int | str | None = None


class GroupItemAddRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dish_id: int | str
    quantity: int = Field(default=1, ge=1, le=50)


class GroupConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirmation_id: str = Field(min_length=1, max_length=256)


@router.post("", status_code=status.HTTP_201_CREATED, summary="Create a group order")
def create_group(
    payload: GroupCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return create_group_order(
        db,
        current_user,
        title=payload.title,
        restaurant_id=payload.restaurant_id,
    )


@router.get("", summary="List group orders owned or joined by the current user")
def read_groups(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    return list_user_groups(db, current_user)


@router.get("/{share_token}", summary="View a group order (participants and owner only)")
def read_group(
    share_token: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return get_group_order_for_user(db, current_user, share_token)


@router.post("/{share_token}/join", summary="Join a group order using its share token")
def join_group(
    share_token: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return join_group_order(db, current_user, share_token)


@router.post("/{share_token}/items", summary="Add a dish to a group order under your profile policy")
def add_item(
    share_token: str,
    payload: GroupItemAddRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return add_group_order_item(
        db,
        current_user,
        share_token=share_token,
        dish_id=payload.dish_id,
        quantity=payload.quantity,
    )


@router.delete("/{share_token}/items/{item_id}", summary="Remove an item from a group order")
def delete_item(
    share_token: str,
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return remove_group_order_item(
        db,
        current_user,
        share_token=share_token,
        item_id=item_id,
    )


@router.post("/{share_token}/preview", summary="Owner-only group order preview and confirmation token")
def preview_group(
    share_token: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return preview_group_order(db, current_user, share_token)


@router.post(
    "/{share_token}/confirm",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Owner-only atomic group order confirmation",
)
def confirm_group(
    share_token: str,
    payload: GroupConfirmRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderResponse:
    return confirm_group_order(
        db,
        current_user,
        share_token=share_token,
        confirmation_id=payload.confirmation_id,
    )
