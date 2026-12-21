import secrets
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    create_access_token,
    default_coords_for_city,
    get_current_user,
    hash_password,
    normalize_diet,
    verify_password,
)
from app.db.models import User
from app.db.session import get_db

router = APIRouter(prefix="/api", tags=["auth"])


class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6)
    name: str = "Twiggy User"
    city: str = "Bengaluru"
    address: str = "MG Road, City Center"
    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list)
    default_budget: int = Field(default=500, ge=50, le=50000)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class ProfileUpdateRequest(BaseModel):
    name: str | None = None
    city: str | None = None
    address: str | None = None
    diet: str | None = None
    allergens: list[str] | None = None
    default_budget: int | None = Field(default=None, ge=50, le=50000)


class EvalTokenRequest(BaseModel):
    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    budget: int = Field(default=500, ge=0, le=100000)


def _serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "city": user.city,
        "address": user.address,
        "lat": user.lat,
        "lng": user.lng,
        "diet": user.diet,
        "allergens": user.allergens or [],
        "default_budget": user.default_budget,
    }


@router.post("/auth/signup", status_code=status.HTTP_201_CREATED)
async def signup(payload: SignupRequest, db: AsyncSession = Depends(get_db)):
    existing = await db.execute(select(User).where(User.email == payload.email.lower()))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Email already registered")

    diet = normalize_diet(payload.diet)
    lat, lng = default_coords_for_city(payload.city)
    user = User(
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        name=payload.name.strip(),
        city=payload.city.strip(),
        address=payload.address.strip(),
        lat=lat,
        lng=lng,
        diet=diet,
        allergens=[a.strip().lower() for a in payload.allergens if a.strip()],
        default_budget=payload.default_budget,
        is_eval_user=False,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    token = create_access_token(user.id)
    return {"token": token, "user": _serialize_user(user)}


@router.post("/auth/login")
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == payload.email.lower()))
    user = result.scalar_one_or_none()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = create_access_token(user.id)
    return {"token": token, "user": _serialize_user(user)}


@router.get("/auth/me")
async def get_me(current_user: User = Depends(get_current_user)):
    return {"user": _serialize_user(current_user)}


@router.patch("/auth/profile")
async def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if payload.name is not None:
        current_user.name = payload.name.strip()
    if payload.city is not None:
        current_user.city = payload.city.strip()
        current_user.lat, current_user.lng = default_coords_for_city(current_user.city)
    if payload.address is not None:
        current_user.address = payload.address.strip()
    if payload.diet is not None:
        current_user.diet = normalize_diet(payload.diet)
    if payload.allergens is not None:
        current_user.allergens = [a.strip().lower() for a in payload.allergens if a.strip()]
    if payload.default_budget is not None:
        current_user.default_budget = payload.default_budget

    await db.commit()
    await db.refresh(current_user)
    return {"user": _serialize_user(current_user)}


@router.post("/eval/token")
async def create_eval_token(payload: EvalTokenRequest, db: AsyncSession = Depends(get_db)):
    """Required evaluation contract: creates a fresh isolated user and returns Bearer token."""
    diet = normalize_diet(payload.diet)
    city = payload.city.strip() or "Bengaluru"
    lat, lng = default_coords_for_city(city)
    rand_id = secrets.token_hex(6)

    user = User(
        email=f"eval_{rand_id}@twiggy.local",
        password_hash=hash_password(secrets.token_urlsafe(16)),
        name=f"Eval User {rand_id[:4]}",
        city=city,
        address=f"Central {city}",
        lat=lat,
        lng=lng,
        diet=diet,
        allergens=[a.strip().lower() for a in payload.allergens if a.strip()],
        default_budget=payload.budget,
        is_eval_user=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    token = create_access_token(user.id)
    return {"token": token}