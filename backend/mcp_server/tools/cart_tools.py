"""MCP tools for managing the authenticated user's cart."""

from fastapi import HTTPException
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from app.schemas.cart import CartResponse
from app.services.cart_service import (
    add_cart_item,
    get_cart,
)
from mcp_server.context import load_authenticated_user, mcp_db_session
from mcp_server.schemas import CartItemOutput, CartOutput


def _to_cart_output(cart: CartResponse) -> CartOutput:
    return CartOutput(
        restaurant_id=cart.restaurant_id,
        restaurant_name=cart.restaurant_name,
        items=[
            CartItemOutput(
                item_id=item.id,
                dish_id=item.dish_id,
                dish_name=item.dish_name,
                quantity=item.quantity,
                unit_price=item.unit_price,
                line_total=item.line_total,
                is_veg=item.is_veg,
                is_jain_friendly=item.is_jain_friendly,
                allergens=item.allergens,
                prep_time=item.prep_time,
                availability=item.availability,
            )
            for item in cart.items
        ],
        subtotal=cart.subtotal,
        delivery_fee=cart.delivery_fee,
        total=cart.total,
        estimated_eta_minutes=cart.estimated_eta_minutes,
        distance_km=cart.distance_km,
    )


def register_cart_tools(mcp: MCPServer) -> None:
    """Register cart management tools on the given MCPServer."""

    @mcp.tool(
        name="add_to_cart",
        description=(
            "Add a dish to the authenticated user's cart. Strictly enforces diet, "
            "allergen, availability, restaurant open status, and server-side pricing."
        ),
        structured_output=True,
    )
    def add_to_cart(dish_id: int | str, quantity: int) -> CartOutput:
        if isinstance(dish_id, int) and dish_id <= 0:
            raise ToolError("dish_id must be a positive integer or external ID like 'D0001'.")
        if isinstance(dish_id, str) and not dish_id.strip():
            raise ToolError("dish_id must not be empty.")
        if quantity < 1 or quantity > 50:
            raise ToolError("quantity must be between 1 and 50.")

        try:
            with mcp_db_session() as db:
                user = load_authenticated_user(db)
                cart = add_cart_item(
                    db,
                    user,
                    dish_id=dish_id,
                    quantity=quantity,
                )
                return _to_cart_output(cart)
        except HTTPException as exc:
            raise ToolError(str(exc.detail)) from exc

    @mcp.tool(
        name="view_cart",
        description=(
            "View the authenticated user's current shopping cart with server-calculated "
            "subtotal, delivery fee, and grand total."
        ),
        structured_output=True,
    )
    def view_cart() -> CartOutput:
        try:
            with mcp_db_session() as db:
                user = load_authenticated_user(db)
                cart = get_cart(db, user)
                return _to_cart_output(cart)
        except HTTPException as exc:
            raise ToolError(str(exc.detail)) from exc
