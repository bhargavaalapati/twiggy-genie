import asyncio
import logging
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Order, OrderEvent
from app.db.session import AsyncSessionLocal
from app.domain.commerce import _ensure_utc

logger = logging.getLogger("twiggy.simulator")

NEXT_STATUS: dict[str, tuple[str, str]] = {
    "PLACED": ("ACCEPTED", "Restaurant accepted your order."),
    "ACCEPTED": ("PREPARING", "Chef has started preparing your meal."),
    "PREPARING": ("OUT_FOR_DELIVERY", "Delivery partner picked up your order."),
    "OUT_FOR_DELIVERY": ("DELIVERED", "Order delivered. Enjoy your meal!"),
}

STEP_SECONDS = 20  # 20s per stage (~80s total lifecycle; 40s cancel window)
POLL_INTERVAL_SECONDS = 5


async def advance_active_orders(db: AsyncSession, step_seconds: int = STEP_SECONDS) -> int:
    """Advance eligible orders by one lifecycle stage. Returns count advanced."""
    now = datetime.now(timezone.utc)
    res = await db.execute(select(Order).where(Order.status.in_(list(NEXT_STATUS.keys()))))
    orders = res.scalars().all()
    advanced = 0

    for order in orders:
        elapsed = (now - _ensure_utc(order.updated_at)).total_seconds()
        if elapsed < step_seconds:
            continue
        next_status, message = NEXT_STATUS[order.status]
        order.status = next_status
        order.updated_at = now
        db.add(OrderEvent(order_id=order.id, status=next_status, message=message))
        advanced += 1

    if advanced:
        await db.commit()
    return advanced


async def run_order_simulator(stop_event: asyncio.Event) -> None:
    while not stop_event.is_set():
        try:
            async with AsyncSessionLocal() as db:
                await advance_active_orders(db)
        except Exception as err:
            logger.warning("Order simulator tick failed: %s", err)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=POLL_INTERVAL_SECONDS)
        except asyncio.TimeoutError:
            pass