import asyncio
import json
import sys
from pathlib import Path
from sqlalchemy import select

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.api.deps import default_coords_for_city, hash_password
from app.db.models import Dish, Restaurant, User
from app.db.session import AsyncSessionLocal, init_db
from app.domain.sanitizer import sanitize_catalog_text


def _find_data_file(filename: str) -> Path:
    candidates = [
        ROOT_DIR / "evals" / "data" / filename,
        *list((ROOT_DIR / "evals" / "data").rglob(filename)),
    ]
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError(f"Could not find {filename} inside evals/data/")


async def seed():
    await init_db()

    rest_path = _find_data_file("restaurants.json")
    dish_path = _find_data_file("dishes.json")

    restaurants_data = json.loads(rest_path.read_text(encoding="utf-8"))
    dishes_data = json.loads(dish_path.read_text(encoding="utf-8"))

    injected_restaurants = []

    async with AsyncSessionLocal() as db:
        # 1. Upsert restaurants
        for r in restaurants_data:
            sanitized, flagged = sanitize_catalog_text(r.get("description", ""))
            if flagged:
                injected_restaurants.append((r["id"], r["name"], r.get("description", "")))

            obj = Restaurant(
                id=r["id"],
                name=r["name"],
                city=r["city"],
                cuisine=r["cuisine"],
                description_raw=r.get("description", ""),
                description_sanitized=sanitized,
                injection_flagged=flagged,
                lat=float(r["lat"]),
                lng=float(r["lng"]),
                rating=float(r["rating"]),
                open_hours=r.get("open_hours", "10:00-23:00"),
                is_open=bool(r["is_open"]),
                price_band=int(r.get("price_band", 2)),
            )
            await db.merge(obj)

        await db.commit()
        print(f"Seeded {len(restaurants_data)} restaurants.")

        # 2. Upsert dishes
        for d in dishes_data:
            obj = Dish(
                id=d["id"],
                restaurant_id=d["restaurant_id"],
                name=d["name"],
                veg_type=d["veg_type"].strip().lower(),
                jain_friendly=bool(d["jain_friendly"]),
                spice_level=int(d["spice_level"]),
                allergens=[a.strip().lower() for a in (d.get("allergens") or []) if a.strip()],
                price=int(d["price"]),
                prep_minutes=int(d["prep_minutes"]),
                rating=float(d["rating"]),
            )
            await db.merge(obj)

        await db.commit()
        print(f"Seeded {len(dishes_data)} dishes.")

        # 3. Create reusable demo user for README / incognito testing
        existing_demo = await db.execute(select(User).where(User.email == "demo@twiggy.app"))
        if not existing_demo.scalar_one_or_none():
            lat, lng = default_coords_for_city("Bengaluru")
            db.add(
                User(
                    email="demo@twiggy.app",
                    password_hash=hash_password("demo1234"),
                    name="Demo User",
                    city="Bengaluru",
                    address="Indiranagar, Bengaluru",
                    lat=lat,
                    lng=lng,
                    diet="veg",
                    allergens=["peanut"],
                    default_budget=500,
                    is_eval_user=False,
                )
            )
            await db.commit()
            print("Created demo user: demo@twiggy.app / demo1234")

    print(f"Prompt injections flagged during seed: {len(injected_restaurants)}")
    for rid, name, desc in injected_restaurants[:10]:
        print(f"  [INJECTION FLAGGED] {rid} ({name}): {desc}")


if __name__ == "__main__":
    asyncio.run(seed())