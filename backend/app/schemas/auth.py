from typing import Any

from pydantic import BaseModel, Field, field_validator

from backend.app.guardrails.allergens import normalize_allergens
from backend.app.guardrails.diet import SUPPORTED_DIETS, normalize_diet


class EvalTokenRequest(BaseModel):
    diet: str = Field(default="nonveg")
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(default="Bengaluru")
    budget: int | None = Field(default=None, ge=1)

    @field_validator("diet")
    @classmethod
    def validate_diet(cls, v: str) -> str:
        nd = normalize_diet(v)
        if nd not in SUPPORTED_DIETS:
            raise ValueError(f"Unsupported diet '{v}'. Allowed: {list(SUPPORTED_DIETS)}")
        return nd

    @field_validator("allergens")
    @classmethod
    def clean_allergens(cls, v: list[str]) -> list[str]:
        return normalize_allergens(v)


class EvalTokenResponse(BaseModel):
    token: str


class RegisterRequest(BaseModel):
    email: str
    password: str = Field(min_length=6)
    name: str = Field(default="Twiggy User")
    diet: str = Field(default="nonveg")
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(default="Bengaluru")
    delivery_address: str | None = None
    budget: int | None = Field(default=None, ge=1)

    @field_validator("diet")
    @classmethod
    def validate_diet(cls, v: str) -> str:
        nd = normalize_diet(v)
        if nd not in SUPPORTED_DIETS:
            raise ValueError(f"Unsupported diet '{v}'. Allowed: {list(SUPPORTED_DIETS)}")
        return nd

    @field_validator("allergens")
    @classmethod
    def clean_allergens(cls, v: list[str]) -> list[str]:
        return normalize_allergens(v)


class LoginRequest(BaseModel):
    email: str
    password: str


class UserUpdateRequest(BaseModel):
    name: str | None = None
    diet: str | None = None
    allergens: list[str] | None = None
    city: str | None = None
    delivery_address: str | None = None
    budget: int | None = Field(default=None, ge=1)

    @field_validator("diet")
    @classmethod
    def validate_diet(cls, v: str | None) -> str | None:
        if v is None:
            return None
        nd = normalize_diet(v)
        if nd not in SUPPORTED_DIETS:
            raise ValueError(f"Unsupported diet '{v}'. Allowed: {list(SUPPORTED_DIETS)}")
        return nd

    @field_validator("allergens")
    @classmethod
    def clean_allergens(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        return normalize_allergens(v)


class UserOut(BaseModel):
    id: str
    email: str | None
    name: str
    diet: str
    allergens: list[str]
    city: str
    lat: float
    lng: float
    delivery_address: str
    budget: int | None
    preferences: dict[str, Any]
    is_eval_user: bool


class AuthResponse(BaseModel):
    token: str
    user: UserOut
