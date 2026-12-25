from datetime import datetime, timezone
from typing import Any
import uuid

from sqlalchemy import JSON, Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.db import Base

JSONType = JSON().with_variant(JSONB(), "postgresql")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True, index=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    name: Mapped[str] = mapped_column(String(120), default="Twiggy User")

    diet: Mapped[str] = mapped_column(String(20), default="nonveg", nullable=False)
    allergens: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    city: Mapped[str] = mapped_column(String(60), default="Bengaluru", nullable=False)
    lat: Mapped[float] = mapped_column(Float, default=12.9716, nullable=False)
    lng: Mapped[float] = mapped_column(Float, default=77.5946, nullable=False)
    delivery_address: Mapped[str] = mapped_column(
        Text, default="Central Bengaluru, India", nullable=False
    )
    budget: Mapped[int | None] = mapped_column(Integer, nullable=True)
    preferences: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)

    is_eval_user: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
