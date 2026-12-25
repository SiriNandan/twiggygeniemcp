import asyncio
import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.config import get_settings
from backend.app.db import Base, get_engine, get_session_factory
from backend.app.models import Dish, Restaurant


async def seed_database(session: AsyncSession, dataset_dir: Path) -> dict[str, int]:
    """Idempotently seed all 120 restaurants and 3,000 dishes preserving exact dataset IDs."""
    restaurants_data = json.loads((dataset_dir / "restaurants.json").read_text(encoding="utf-8"))
    dishes_data = json.loads((dataset_dir / "dishes.json").read_text(encoding="utf-8"))

    existing_rests = {
        r.id: r for r in (await session.scalars(select(Restaurant))).all()
    }
    new_rests: list[Restaurant] = []
    for row in restaurants_data:
        rid = row["id"]
        if rid in existing_rests:
            r = existing_rests[rid]
            r.name = row["name"]
            r.city = row["city"]
            r.cuisine = row["cuisine"]
            r.description = row["description"]
            r.lat = float(row["lat"])
            r.lng = float(row["lng"])
            r.rating = float(row["rating"])
            r.open_hours = row["open_hours"]
            r.is_open = bool(row["is_open"])
            r.price_band = int(row["price_band"])
        else:
            new_rests.append(
                Restaurant(
                    id=rid,
                    name=row["name"],
                    city=row["city"],
                    cuisine=row["cuisine"],
                    description=row["description"],
                    lat=float(row["lat"]),
                    lng=float(row["lng"]),
                    rating=float(row["rating"]),
                    open_hours=row["open_hours"],
                    is_open=bool(row["is_open"]),
                    price_band=int(row["price_band"]),
                )
            )
    if new_rests:
        session.add_all(new_rests)
    await session.flush()

    existing_dishes = {
        d.id: d for d in (await session.scalars(select(Dish))).all()
    }
    new_dishes: list[Dish] = []
    for row in dishes_data:
        did = row["id"]
        if did in existing_dishes:
            d = existing_dishes[did]
            d.restaurant_id = row["restaurant_id"]
            d.name = row["name"]
            d.veg_type = row["veg_type"]
            d.jain_friendly = bool(row["jain_friendly"])
            d.spice_level = int(row["spice_level"])
            d.allergens = list(row["allergens"])
            d.price = int(row["price"])
            d.prep_minutes = int(row["prep_minutes"])
            d.rating = float(row["rating"])
        else:
            new_dishes.append(
                Dish(
                    id=did,
                    restaurant_id=row["restaurant_id"],
                    name=row["name"],
                    veg_type=row["veg_type"],
                    jain_friendly=bool(row["jain_friendly"]),
                    spice_level=int(row["spice_level"]),
                    allergens=list(row["allergens"]),
                    price=int(row["price"]),
                    prep_minutes=int(row["prep_minutes"]),
                    rating=float(row["rating"]),
                )
            )
    if new_dishes:
        session.add_all(new_dishes)

    await session.commit()
    return {"restaurants": len(restaurants_data), "dishes": len(dishes_data)}


async def _main() -> None:
    settings = get_settings()
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with get_session_factory()() as session:
        counts = await seed_database(session, settings.dataset_path)
        print(f"Seeded Twiggy Genie database: {counts}")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(_main())
