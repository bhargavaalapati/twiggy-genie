import asyncio
import json
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.models import User
from app.db.session import AsyncSessionLocal, get_db
from app.domain.commerce import (
    DomainError,
    add_to_cart_domain,
    cancel_order_domain,
    clear_cart_domain,
    get_menu_domain,
    list_orders_domain,
    place_order_domain,
    preview_order_domain,
    search_restaurants_domain,
    track_order_domain,
    view_cart_domain,
)

router = APIRouter(prefix="/api", tags=["commerce"])


def _to_http(err: DomainError) -> HTTPException:
    return HTTPException(
        status_code=err.status_code,
        detail={"code": err.code, "message": err.message, "details": err.details},
    )


class CartAddRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=0, le=20)
    replace_cart: bool = False
    set_quantity: bool = False


class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    high_value_confirmed: bool = False


class CancelOrderRequest(BaseModel):
    reason: str = ""


@router.get("/restaurants")
async def search_restaurants(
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
    limit: int = Query(default=10, ge=1, le=25),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await search_restaurants_domain(
        db=db,
        user=user,
        query=query,
        city=city,
        cuisine=cuisine,
        max_price=max_price,
        min_rating=min_rating,
        max_eta_minutes=max_eta_minutes,
        min_spice=min_spice,
        max_spice=max_spice,
        open_only=open_only,
        safe_only=safe_only,
        limit=limit,
    )


@router.get("/restaurants/{restaurant_id}/menu")
async def get_menu(
    restaurant_id: str,
    safe_only: bool = False,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await get_menu_domain(db, user, restaurant_id, safe_only=safe_only)
    except DomainError as err:
        raise _to_http(err)


@router.get("/cart")
async def get_cart(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await view_cart_domain(db, user)


@router.post("/cart/items")
async def add_cart_item(
    payload: CartAddRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await add_to_cart_domain(
            db,
            user,
            dish_id=payload.dish_id,
            quantity=payload.quantity,
            replace_cart=payload.replace_cart,
            set_quantity=payload.set_quantity,
        )
    except DomainError as err:
        raise _to_http(err)


@router.delete("/cart")
async def clear_cart(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await clear_cart_domain(db, user)


@router.post("/orders/preview")
async def preview_order(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    try:
        return await preview_order_domain(db, user)
    except DomainError as err:
        raise _to_http(err)


@router.post("/orders/place")
async def place_order(
    payload: PlaceOrderRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await place_order_domain(
            db,
            user,
            confirmation_id=payload.confirmation_id,
            high_value_confirmed=payload.high_value_confirmed,
        )
    except DomainError as err:
        raise _to_http(err)


@router.get("/orders")
async def list_orders(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return {"orders": await list_orders_domain(db, user)}


@router.get("/orders/{order_id}")
async def track_order(
    order_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await track_order_domain(db, user, order_id)
    except DomainError as err:
        raise _to_http(err)


@router.post("/orders/{order_id}/cancel")
async def cancel_order(
    order_id: str,
    payload: CancelOrderRequest = CancelOrderRequest(),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await cancel_order_domain(db, user, order_id, reason=payload.reason)
    except DomainError as err:
        raise _to_http(err)


@router.get("/orders/{order_id}/stream")
async def stream_order_status(order_id: str, user: User = Depends(get_current_user)):
    """SSE stream pushing live status transitions (consumed via fetch() with Bearer header)."""

    async def event_generator():
        last_status = None
        last_event_count = -1
        for _ in range(60):  # ~3 minutes max per SSE connection
            async with AsyncSessionLocal() as db:
                try:
                    data = await track_order_domain(db, user, order_id)
                except DomainError as err:
                    yield f"event: error\ndata: {json.dumps({'code': err.code, 'message': err.message})}\n\n"
                    return

            if data["status"] != last_status or len(data["timeline"]) != last_event_count:
                last_status = data["status"]
                last_event_count = len(data["timeline"])
                yield f"data: {json.dumps(data)}\n\n"

            if data["status"] in ("DELIVERED", "CANCELLED"):
                return
            await asyncio.sleep(3)

    return StreamingResponse(event_generator(), media_type="text/event-stream")