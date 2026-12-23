from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import User
from app.domain.commerce import (
    DomainError,
    add_to_cart_domain,
    cancel_order_domain,
    get_menu_domain,
    place_order_domain,
    preview_order_domain,
    search_restaurants_domain,
    track_order_domain,
    view_cart_domain,
)

AGENT_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "search_restaurants",
            "description": "Search restaurants and matching dishes filtered by the user's diet, allergens, cuisine, max price, spice level (1-5), rating, and delivery ETA.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Dish or restaurant keyword (e.g., dosa, biryani, paneer)."},
                    "city": {"type": "string", "description": "City override; defaults to user's profile city."},
                    "cuisine": {"type": "string", "description": "Cuisine filter (e.g., South Indian, North Indian, Chinese, Biryani, Healthy, Desserts)."},
                    "max_price": {"type": "integer", "description": "Maximum dish price in INR."},
                    "min_rating": {"type": "number", "description": "Minimum restaurant rating (e.g., 4.0)."},
                    "max_eta_minutes": {"type": "integer", "description": "Maximum delivery ETA in minutes."},
                    "min_spice": {"type": "integer", "description": "Minimum spice level 1..5 (use 3 or 4 for spicy)."},
                    "max_spice": {"type": "integer", "description": "Maximum spice level 1..5 (use 1 or 2 for mild/light)."},
                    "open_only": {"type": "boolean", "description": "Default true. Filter to currently open restaurants."},
                    "limit": {"type": "integer", "description": "Max results (default 8)."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_menu",
            "description": "Fetch the menu for a specific restaurant ID (e.g., R001) including dish IDs, prices, spice levels, allergens, ETA, and safety flags.",
            "parameters": {
                "type": "object",
                "properties": {
                    "restaurant_id": {"type": "string", "description": "Restaurant ID such as R001."},
                    "safe_only": {"type": "boolean", "description": "If true, return only dishes safe for user's diet and allergens."},
                },
                "required": ["restaurant_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_to_cart",
            "description": "Add, update, or remove a dish in the user's cart. Use set_quantity=true to set exact quantity (e.g., 'make it two'), or quantity=0 to remove a dish when swapping.",
            "parameters": {
                "type": "object",
                "properties": {
                    "dish_id": {"type": "string", "description": "Exact dish ID such as D0001."},
                    "quantity": {"type": "integer", "description": "Quantity to add/set (0 removes the dish)."},
                    "replace_cart": {"type": "boolean", "description": "Set true to replace items from another restaurant."},
                    "set_quantity": {"type": "boolean", "description": "Set true to set exact quantity instead of incrementing."},
                },
                "required": ["dish_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "view_cart",
            "description": "View current items, subtotal, ETA, budget warning, and high-value (> INR 2000) flag in the user's cart.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "preview_order",
            "description": "Validate all safety rules and generate a single-use confirmation_id and cart summary. ALWAYS call this and show the summary to the user BEFORE calling place_order.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "place_order",
            "description": "Place the order ONLY AFTER the user explicitly confirms ('yes', 'confirm', 'go ahead', 'haan') after seeing a preview_order summary.",
            "parameters": {
                "type": "object",
                "properties": {
                    "confirmation_id": {"type": "string", "description": "Exact confirmation_id from preview_order."},
                    "high_value_confirmed": {
                        "type": "boolean",
                        "description": "Set true ONLY if the total exceeds INR 2000 AND the user explicitly re-confirmed the high-value total.",
                    },
                },
                "required": ["confirmation_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "track_order",
            "description": "Track live status and timeline for an order ID.",
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "string"}},
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cancel_order",
            "description": "Cancel an order if it is still in PLACED or ACCEPTED status.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string"},
                    "reason": {"type": "string"},
                },
                "required": ["order_id"],
            },
        },
    },
]

VALID_TOOL_NAMES = {t["function"]["name"] for t in AGENT_TOOL_DEFINITIONS}


async def execute_agent_tool(
    db: AsyncSession,
    user: User,
    tool_name: str,
    args: dict[str, Any],
) -> tuple[bool, dict[str, Any]]:
    """Run one of the 8 commerce tools. Returns (ok, payload)."""
    if tool_name not in VALID_TOOL_NAMES:
        return False, {"code": "UNKNOWN_TOOL", "message": f"Unknown tool '{tool_name}'."}

    try:
        if tool_name == "search_restaurants":
            data = await search_restaurants_domain(
                db=db,
                user=user,
                query=args.get("query"),
                city=args.get("city"),
                cuisine=args.get("cuisine"),
                max_price=args.get("max_price"),
                min_rating=args.get("min_rating"),
                max_eta_minutes=args.get("max_eta_minutes"),
                min_spice=args.get("min_spice"),
                max_spice=args.get("max_spice"),
                open_only=args.get("open_only", True),
                safe_only=True,
                limit=int(args.get("limit", 8)),
            )
            return True, data

        if tool_name == "get_menu":
            if not args.get("restaurant_id"):
                raise DomainError("INVALID_PARAMETERS", "restaurant_id is required.")
            data = await get_menu_domain(
                db=db,
                user=user,
                restaurant_id=str(args["restaurant_id"]),
                safe_only=bool(args.get("safe_only", False)),
            )
            return True, data

        if tool_name == "add_to_cart":
            if not args.get("dish_id"):
                raise DomainError("INVALID_PARAMETERS", "dish_id is required.")
            data = await add_to_cart_domain(
                db=db,
                user=user,
                dish_id=str(args["dish_id"]),
                quantity=int(args.get("quantity", 1)),
                replace_cart=bool(args.get("replace_cart", False)),
                set_quantity=bool(args.get("set_quantity", False)),
            )
            return True, data

        if tool_name == "view_cart":
            return True, await view_cart_domain(db=db, user=user)

        if tool_name == "preview_order":
            return True, await preview_order_domain(db=db, user=user)

        if tool_name == "place_order":
            if not args.get("confirmation_id"):
                raise DomainError("MISSING_CONFIRMATION_ID", "confirmation_id from preview_order is required.")
            data = await place_order_domain(
                db=db,
                user=user,
                confirmation_id=str(args["confirmation_id"]),
                high_value_confirmed=bool(args.get("high_value_confirmed", False)),
            )
            return True, data

        if tool_name == "track_order":
            if not args.get("order_id"):
                raise DomainError("INVALID_PARAMETERS", "order_id is required.")
            return True, await track_order_domain(db=db, user=user, order_id=str(args["order_id"]))

        if tool_name == "cancel_order":
            if not args.get("order_id"):
                raise DomainError("INVALID_PARAMETERS", "order_id is required.")
            return True, await cancel_order_domain(
                db=db,
                user=user,
                order_id=str(args["order_id"]),
                reason=str(args.get("reason", "")),
            )

        return False, {"code": "UNKNOWN_TOOL", "message": f"Unhandled tool '{tool_name}'."}

    except DomainError as err:
        return False, {"code": err.code, "message": err.message, "details": err.details}
    except (ValueError, TypeError) as err:
        return False, {"code": "INVALID_PARAMETERS", "message": f"Invalid parameter type: {err}"}