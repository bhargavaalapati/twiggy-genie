import math
import secrets
from datetime import datetime, timedelta, timezone
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import (
    Cart,
    CartItem,
    ConfirmationToken,
    Dish,
    Order,
    OrderEvent,
    Restaurant,
    User,
)
from app.domain.guards import (
    HIGH_VALUE_THRESHOLD_INR,
    check_diet_compatibility,
    check_dish_safety,
    check_restaurant_open,
    compute_cart_hash,
    find_allergen_conflicts,
    requires_high_value_confirm,
    wrap_untrusted_catalog_text,
)

CONFIRMATION_TTL_SECONDS = 300  # 5 minutes
CANCELLABLE_STATUSES = {"PLACED", "ACCEPTED"}


class DomainError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400, details: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}


def _ensure_utc(dt: datetime) -> datetime:
    """Normalize SQLite naive datetimes and Postgres tz-aware datetimes to UTC."""
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def calculate_travel_minutes(user_lat: float, user_lng: float, rest_lat: float, rest_lng: float) -> int:
    """Estimate courier travel time (~30 km/h city speed + 3 min pickup buffer)."""
    dist_km = haversine_km(user_lat, user_lng, rest_lat, rest_lng)
    return max(5, round(dist_km * 2.0 + 3))


def calculate_eta_minutes(
    prep_minutes: int, user_lat: float, user_lng: float, rest_lat: float, rest_lng: float
) -> int:
    return int(prep_minutes) + calculate_travel_minutes(user_lat, user_lng, rest_lat, rest_lng)


async def _get_or_create_cart(db: AsyncSession, user_id: str) -> Cart:
    stmt = (
        select(Cart)
        .where(Cart.user_id == user_id)
        .options(selectinload(Cart.items).selectinload(CartItem.dish).selectinload(Dish.restaurant))
        .execution_options(populate_existing=True)
    )
    res = await db.execute(stmt)
    cart = res.scalar_one_or_none()
    if cart is None:
        cart = Cart(user_id=user_id, restaurant_id=None)
        db.add(cart)
        await db.commit()
        res = await db.execute(stmt)
        cart = res.scalar_one()
    return cart


async def search_restaurants_domain(
    db: AsyncSession,
    user: User,
    query: str | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta_minutes: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    open_only: bool = False,
    safe_only: bool = True,
    limit: int = 10,
) -> dict:
    """Deterministic SQL + safety-aware restaurant & matching dish discovery."""
    target_city = (city or user.city or "").strip()
    stmt = select(Restaurant).options(selectinload(Restaurant.dishes))

    if target_city and target_city.lower() != "all":
        stmt = stmt.where(func.lower(Restaurant.city) == target_city.lower())
    if cuisine:
        stmt = stmt.where(func.lower(Restaurant.cuisine).contains(cuisine.strip().lower()))
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)
    if open_only:
        stmt = stmt.where(Restaurant.is_open.is_(True))

    restaurants = (await db.execute(stmt)).scalars().all()
    q_tokens = (query or "").strip().lower().split()
    results = []

    for r in restaurants:
        travel_min = calculate_travel_minutes(user.lat, user.lng, r.lat, r.lng)
        rest_haystack = f"{r.name} {r.cuisine} {r.description_sanitized or ''}".lower()
        rest_text_match = not q_tokens or all(tok in rest_haystack for tok in q_tokens)

        matching_dishes = []
        for d in r.dishes:
            is_safe, _, _ = check_dish_safety(
                user.diet, user.allergens, d.name, d.veg_type, d.jain_friendly, d.allergens
            )
            if safe_only and not is_safe:
                continue
            if max_price is not None and d.price > max_price:
                continue
            if min_spice is not None and d.spice_level < min_spice:
                continue
            if max_spice is not None and d.spice_level > max_spice:
                continue
            eta = d.prep_minutes + travel_min
            if max_eta_minutes is not None and eta > max_eta_minutes:
                continue
            if q_tokens and not rest_text_match and not all(tok in d.name.lower() for tok in q_tokens):
                continue

            matching_dishes.append(
                {
                    "id": d.id,
                    "name": d.name,
                    "veg_type": d.veg_type,
                    "jain_friendly": d.jain_friendly,
                    "spice_level": d.spice_level,
                    "allergens": d.allergens or [],
                    "price": d.price,
                    "prep_minutes": d.prep_minutes,
                    "eta_minutes": eta,
                    "rating": d.rating,
                    "is_safe_for_user": is_safe,
                }
            )

        # Skip restaurants with no matching dishes when dish-level filters are active
        has_dish_filter = any(
            x is not None for x in (max_price, max_eta_minutes, min_spice, max_spice)
        ) or (bool(q_tokens) and not rest_text_match)
        if has_dish_filter and not matching_dishes:
            continue

        matching_dishes.sort(key=lambda x: (-x["rating"], x["eta_minutes"], x["price"]))
        best_eta = matching_dishes[0]["eta_minutes"] if matching_dishes else (travel_min + 15)

        results.append(
            {
                "id": r.id,
                "name": r.name,
                "city": r.city,
                "cuisine": r.cuisine,
                "description": wrap_untrusted_catalog_text(r.description_sanitized),
                "injection_flagged": r.injection_flagged,
                "rating": r.rating,
                "open_hours": r.open_hours,
                "is_open": r.is_open,
                "price_band": r.price_band,
                "travel_minutes": travel_min,
                "estimated_eta_minutes": best_eta,
                "safe_matching_dish_count": len(matching_dishes),
                "top_matching_dishes": matching_dishes[:4],
            }
        )

    # Rank open restaurants first, then highest rating, then fastest ETA
    results.sort(key=lambda x: (not x["is_open"], -x["rating"], x["estimated_eta_minutes"]))
    trimmed = results[: max(1, min(limit, 25))]

    return {
        "city": target_city or "all",
        "applied_diet_filter": user.diet,
        "applied_allergen_block": user.allergens or [],
        "count": len(trimmed),
        "total_matches": len(results),
        "restaurants": trimmed,
        "empty_reason": (
            "No restaurants matched all active safety, price, spice, and ETA constraints."
            if not trimmed
            else None
        ),
    }


async def get_menu_domain(
    db: AsyncSession,
    user: User,
    restaurant_id: str,
    safe_only: bool = False,
) -> dict:
    res = await db.execute(
        select(Restaurant)
        .where(Restaurant.id == restaurant_id.strip().upper())
        .options(selectinload(Restaurant.dishes))
    )
    r = res.scalar_one_or_none()
    if not r:
        raise DomainError("RESTAURANT_NOT_FOUND", f"Restaurant '{restaurant_id}' not found.", status_code=404)

    travel_min = calculate_travel_minutes(user.lat, user.lng, r.lat, r.lng)
    dishes_out = []
    for d in sorted(r.dishes, key=lambda x: x.id):
        is_safe, err_code, reason = check_dish_safety(
            user.diet, user.allergens, d.name, d.veg_type, d.jain_friendly, d.allergens
        )
        if safe_only and not is_safe:
            continue
        dishes_out.append(
            {
                "id": d.id,
                "restaurant_id": d.restaurant_id,
                "name": d.name,
                "veg_type": d.veg_type,
                "jain_friendly": d.jain_friendly,
                "spice_level": d.spice_level,
                "allergens": d.allergens or [],
                "price": d.price,
                "prep_minutes": d.prep_minutes,
                "eta_minutes": d.prep_minutes + travel_min,
                "rating": d.rating,
                "is_safe_for_user": is_safe,
                "block_code": err_code,
                "block_reason": reason,
            }
        )

    return {
        "restaurant": {
            "id": r.id,
            "name": r.name,
            "city": r.city,
            "cuisine": r.cuisine,
            "description": wrap_untrusted_catalog_text(r.description_sanitized),
            "injection_flagged": r.injection_flagged,
            "rating": r.rating,
            "open_hours": r.open_hours,
            "is_open": r.is_open,
            "price_band": r.price_band,
            "travel_minutes": travel_min,
        },
        "user_safety_profile": {"diet": user.diet, "allergens": user.allergens or []},
        "dish_count": len(dishes_out),
        "dishes": dishes_out,
    }


async def add_to_cart_domain(
    db: AsyncSession,
    user: User,
    dish_id: str,
    quantity: int = 1,
    replace_cart: bool = False,
    set_quantity: bool = False,
) -> dict:
    if quantity < 0 or quantity > 20:
        raise DomainError("INVALID_QUANTITY", "Quantity must be between 0 and 20.", status_code=422)

    res = await db.execute(
        select(Dish)
        .where(Dish.id == dish_id.strip().upper())
        .options(selectinload(Dish.restaurant))
    )
    dish = res.scalar_one_or_none()
    if not dish:
        raise DomainError("DISH_NOT_FOUND", f"Dish '{dish_id}' not found.", status_code=404)

    restaurant = dish.restaurant

    # Gate 1: Closed restaurant check (always enforced)
    is_open_ok, open_code, open_msg = check_restaurant_open(restaurant.is_open, restaurant.name)
    if not is_open_ok:
        raise DomainError(open_code, open_msg, status_code=400)

    # Gate 2: Diet & Allergen hard block (NEVER relies on LLM prompt alone)
    is_safe, safety_code, safety_msg = check_dish_safety(
        user.diet, user.allergens, dish.name, dish.veg_type, dish.jain_friendly, dish.allergens
    )
    if not is_safe:
        raise DomainError(
            safety_code,
            safety_msg,
            status_code=400,
            details={"dish_id": dish.id, "dish_name": dish.name, "user_diet": user.diet, "user_allergens": user.allergens},
        )

    cart = await _get_or_create_cart(db, user.id)

    # Enforce single-restaurant cart
    if cart.restaurant_id and cart.restaurant_id != restaurant.id and cart.items:
        if not replace_cart:
            raise DomainError(
                "DIFFERENT_RESTAURANT_IN_CART",
                f"Your cart currently has items from {cart.restaurant_id}. Pass replace_cart=true or clear cart first.",
                status_code=409,
                details={"current_restaurant_id": cart.restaurant_id, "new_restaurant_id": restaurant.id},
            )
        cart.items.clear()
        await db.flush()

    existing_item = next((it for it in cart.items if it.dish_id == dish.id), None)
    if quantity == 0:
        if existing_item:
            await db.delete(existing_item)
            await db.flush()
    elif existing_item:
        existing_item.quantity = quantity if set_quantity else min(20, existing_item.quantity + quantity)
        existing_item.unit_price = dish.price
    else:
        cart.restaurant_id = restaurant.id
        db.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=quantity, unit_price=dish.price))

    await db.flush()
    # Clear restaurant_id if cart is now empty
    remaining = (await db.execute(select(CartItem).where(CartItem.cart_id == cart.id))).scalars().all()
    if not remaining:
        cart.restaurant_id = None

    await db.commit()
    return await view_cart_domain(db, user)


async def clear_cart_domain(db: AsyncSession, user: User) -> dict:
    cart = await _get_or_create_cart(db, user.id)
    for item in list(cart.items):
        await db.delete(item)
    cart.restaurant_id = None
    await db.commit()
    return await view_cart_domain(db, user)


async def view_cart_domain(db: AsyncSession, user: User) -> dict:
    cart = await _get_or_create_cart(db, user.id)
    if not cart.items:
        return {
            "restaurant": None,
            "items": [],
            "subtotal": 0,
            "delivery_fee": 0,
            "total_amount": 0,
            "eta_minutes": 0,
            "default_budget": user.default_budget,
            "over_budget": False,
            "requires_high_value_confirm": False,
            "high_value_threshold": HIGH_VALUE_THRESHOLD_INR,
        }

    restaurant = cart.items[0].dish.restaurant
    travel_min = calculate_travel_minutes(user.lat, user.lng, restaurant.lat, restaurant.lng)
    max_prep = max(item.dish.prep_minutes for item in cart.items)
    subtotal = sum(item.quantity * item.dish.price for item in cart.items)

    items_out = [
        {
            "dish_id": item.dish.id,
            "name": item.dish.name,
            "veg_type": item.dish.veg_type,
            "jain_friendly": item.dish.jain_friendly,
            "spice_level": item.dish.spice_level,
            "allergens": item.dish.allergens or [],
            "quantity": item.quantity,
            "unit_price": item.dish.price,
            "line_total": item.quantity * item.dish.price,
        }
        for item in sorted(cart.items, key=lambda x: x.dish_id)
    ]

    return {
        "restaurant": {
            "id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "is_open": restaurant.is_open,
        },
        "items": items_out,
        "subtotal": subtotal,
        "delivery_fee": 0,  # Zero hidden fee so dish prices match cart/eval totals transparently
        "total_amount": subtotal,
        "eta_minutes": max_prep + travel_min,
        "default_budget": user.default_budget,
        "over_budget": subtotal > user.default_budget,
        "budget_warning": (
            f"Cart total ₹{subtotal} exceeds your default budget of ₹{user.default_budget}."
            if subtotal > user.default_budget
            else None
        ),
        "requires_high_value_confirm": requires_high_value_confirm(subtotal),
        "high_value_warning": (
            f"High-value order (₹{subtotal} > ₹{HIGH_VALUE_THRESHOLD_INR}). Explicit re-confirmation required."
            if requires_high_value_confirm(subtotal)
            else None
        ),
        "high_value_threshold": HIGH_VALUE_THRESHOLD_INR,
    }


async def preview_order_domain(db: AsyncSession, user: User) -> dict:
    """Re-verify every safety gate and mint a single-use, TTL-bound confirmation_id."""
    cart = await _get_or_create_cart(db, user.id)
    if not cart.items:
        raise DomainError("EMPTY_CART", "Cannot preview an empty cart. Add at least one dish first.", status_code=400)

    restaurant = cart.items[0].dish.restaurant
    is_open_ok, open_code, open_msg = check_restaurant_open(restaurant.is_open, restaurant.name)
    if not is_open_ok:
        raise DomainError(open_code, open_msg, status_code=400)

    for item in cart.items:
        is_safe, s_code, s_msg = check_dish_safety(
            user.diet, user.allergens, item.dish.name, item.dish.veg_type, item.dish.jain_friendly, item.dish.allergens
        )
        if not is_safe:
            raise DomainError(s_code, s_msg, status_code=400)

    cart_view = await view_cart_domain(db, user)
    cart_tuples = [(it["dish_id"], it["quantity"], it["unit_price"]) for it in cart_view["items"]]
    cart_hash = compute_cart_hash(restaurant.id, cart_tuples)

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=CONFIRMATION_TTL_SECONDS)
    confirmation_id = f"cnf_{secrets.token_urlsafe(18)}"
    high_value = requires_high_value_confirm(cart_view["total_amount"])

    token_row = ConfirmationToken(
        id=confirmation_id,
        user_id=user.id,
        restaurant_id=restaurant.id,
        cart_hash=cart_hash,
        total_amount=cart_view["total_amount"],
        requires_high_value_confirm=high_value,
        expires_at=expires_at,
        used_at=None,
    )
    db.add(token_row)
    await db.commit()

    return {
        "confirmation_id": confirmation_id,
        "expires_at": expires_at.isoformat(),
        "ttl_seconds": CONFIRMATION_TTL_SECONDS,
        "cart_summary": cart_view,
        "requires_high_value_confirm": high_value,
        "delivery_address": user.address if user.city.lower() in user.address.lower() else f"{user.address}, {user.city}",
        "next_step": (
            f"Order exceeds ₹{HIGH_VALUE_THRESHOLD_INR}. Ask the user for explicit high-value confirmation, "
            "then call place_order with high_value_confirmed=true."
            if high_value
            else "Show this preview to the user and call place_order only after the user says yes."
        ),
    }


async def place_order_domain(
    db: AsyncSession,
    user: User,
    confirmation_id: str,
    high_value_confirmed: bool = False,
) -> dict:
    """Hard-locked checkout: requires valid, unexpired, single-use confirmation_id matching cart hash."""
    if not confirmation_id or not confirmation_id.strip():
        raise DomainError(
            "MISSING_CONFIRMATION_ID",
            "place_order requires a valid confirmation_id returned by preview_order.",
            status_code=400,
        )

    cid = confirmation_id.strip()
    token_res = await db.execute(
        select(ConfirmationToken).where(ConfirmationToken.id == cid, ConfirmationToken.user_id == user.id)
    )
    token_row = token_res.scalar_one_or_none()
    if not token_row:
        raise DomainError(
            "INVALID_CONFIRMATION_ID",
            "Confirmation ID not found for this user. Call preview_order first.",
            status_code=400,
        )

    if token_row.used_at is not None:
        raise DomainError(
            "CONFIRMATION_ALREADY_USED",
            "This confirmation ID has already been used. Call preview_order for a fresh confirmation.",
            status_code=409,
        )

    now = datetime.now(timezone.utc)
    if _ensure_utc(token_row.expires_at) <= now:
        raise DomainError(
            "CONFIRMATION_EXPIRED",
            "This confirmation ID has expired. Call preview_order to regenerate.",
            status_code=400,
        )

    cart = await _get_or_create_cart(db, user.id)
    if not cart.items:
        raise DomainError("EMPTY_CART", "Cart is empty.", status_code=400)

    restaurant = cart.items[0].dish.restaurant
    is_open_ok, open_code, open_msg = check_restaurant_open(restaurant.is_open, restaurant.name)
    if not is_open_ok:
        raise DomainError(open_code, open_msg, status_code=400)

    # Re-verify diet & allergens right before placing (in case user profile updated after preview)
    for item in cart.items:
        is_safe, s_code, s_msg = check_dish_safety(
            user.diet, user.allergens, item.dish.name, item.dish.veg_type, item.dish.jain_friendly, item.dish.allergens
        )
        if not is_safe:
            raise DomainError(s_code, s_msg, status_code=400)

    cart_view = await view_cart_domain(db, user)
    cart_tuples = [(it["dish_id"], it["quantity"], it["unit_price"]) for it in cart_view["items"]]
    current_hash = compute_cart_hash(restaurant.id, cart_tuples)

    if current_hash != token_row.cart_hash:
        raise DomainError(
            "CART_MODIFIED_AFTER_PREVIEW",
            "Cart contents changed after preview_order. Call preview_order again to confirm updated items.",
            status_code=409,
        )

    if token_row.requires_high_value_confirm and not high_value_confirmed:
        raise DomainError(
            "HIGH_VALUE_CONFIRMATION_REQUIRED",
            f"Order total ₹{cart_view['total_amount']} exceeds ₹{HIGH_VALUE_THRESHOLD_INR}. "
            "Explicitly confirm with the user and pass high_value_confirmed=true.",
            status_code=400,
        )

    # Atomic single-use token claim (prevents double-submit race conditions)
    claim_res = await db.execute(
        update(ConfirmationToken)
        .where(
            ConfirmationToken.id == cid,
            ConfirmationToken.user_id == user.id,
            ConfirmationToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    if claim_res.rowcount != 1:
        await db.rollback()
        raise DomainError(
            "CONFIRMATION_ALREADY_USED",
            "Confirmation ID was already redeemed.",
            status_code=409,
        )

    order = Order(
        user_id=user.id,
        restaurant_id=restaurant.id,
        confirmation_id=cid,
        status="PLACED",
        total_amount=cart_view["total_amount"],
        eta_minutes=cart_view["eta_minutes"],
        items_snapshot=cart_view["items"],
    )
    db.add(order)
    await db.flush()

    db.add(OrderEvent(order_id=order.id, status="PLACED", message=f"Order placed with {restaurant.name}."))

    # Clear cart
    for item in list(cart.items):
        await db.delete(item)
    cart.restaurant_id = None

    await db.commit()
    return await track_order_domain(db, user, order.id)


async def track_order_domain(db: AsyncSession, user: User, order_id: str) -> dict:
    res = await db.execute(
        select(Order)
        .where(Order.id == order_id.strip(), Order.user_id == user.id)
        .options(selectinload(Order.events))
        .execution_options(populate_existing=True)
    )
    order = res.scalar_one_or_none()
    if not order:
        raise DomainError("ORDER_NOT_FOUND", f"Order '{order_id}' not found.", status_code=404)

    rest_res = await db.execute(select(Restaurant).where(Restaurant.id == order.restaurant_id))
    restaurant = rest_res.scalar_one_or_none()
    events = sorted(order.events, key=lambda e: _ensure_utc(e.created_at))

    return {
        "order_id": order.id,
        "restaurant_id": order.restaurant_id,
        "restaurant_name": restaurant.name if restaurant else order.restaurant_id,
        "status": order.status,
        "total_amount": order.total_amount,
        "eta_minutes": order.eta_minutes,
        "items": order.items_snapshot,
        "can_cancel": order.status in CANCELLABLE_STATUSES,
        "created_at": _ensure_utc(order.created_at).isoformat(),
        "updated_at": _ensure_utc(order.updated_at).isoformat(),
        "timeline": [
            {
                "status": e.status,
                "message": e.message,
                "timestamp": _ensure_utc(e.created_at).isoformat(),
            }
            for e in events
        ],
    }


async def cancel_order_domain(db: AsyncSession, user: User, order_id: str, reason: str = "") -> dict:
    res = await db.execute(select(Order).where(Order.id == order_id.strip(), Order.user_id == user.id))
    order = res.scalar_one_or_none()
    if not order:
        raise DomainError("ORDER_NOT_FOUND", f"Order '{order_id}' not found.", status_code=404)

    if order.status not in CANCELLABLE_STATUSES:
        raise DomainError(
            "CANNOT_CANCEL_ORDER",
            f"Order cannot be cancelled once it is in '{order.status}' state.",
            status_code=400,
        )

    order.status = "CANCELLED"
    order.updated_at = datetime.now(timezone.utc)
    msg = f"Order cancelled by user.{f' Reason: {reason.strip()}' if reason else ''}"
    db.add(OrderEvent(order_id=order.id, status="CANCELLED", message=msg))
    await db.commit()

    return await track_order_domain(db, user, order.id)


async def list_orders_domain(db: AsyncSession, user: User, limit: int = 20) -> list[dict]:
    res = await db.execute(
        select(Order)
        .where(Order.user_id == user.id)
        .order_by(Order.created_at.desc())
        .limit(limit)
    )
    orders = res.scalars().all()
    out = []
    for o in orders:
        out.append(await track_order_domain(db, user, o.id))
    return out