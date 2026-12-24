"""Auth & Shop settings routes."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import AuthContext, create_session, get_auth, hash_password, verify_password
from ..database import get_db
from ..models import AuthSession, Shop, User
from ..schemas import LoginRequest, RegisterRequest, ShopUpdateRequest, serialize_shop, serialize_user

router = APIRouter(tags=["auth"])


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, db: Session = Depends(get_db)):
    email = body.email.lower().strip()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    shop = Shop(
        name=body.shop_name.strip(),
        owner_name=body.owner_name.strip(),
        phone=(body.phone or "").strip() or None,
        preferred_language=body.preferred_language,
    )
    db.add(shop)
    db.flush()
    user = User(
        shop_id=shop.id,
        name=body.owner_name.strip(),
        email=email,
        password_hash=hash_password(body.password),
        role="owner",
    )
    db.add(user)
    db.flush()
    token = create_session(db, user)
    db.commit()
    return {"token": token, "user": serialize_user(user), "shop": serialize_shop(shop)}


@router.post("/auth/login")
def login(body: LoginRequest, db: Session = Depends(get_db)):
    email = body.email.lower().strip()
    user = db.scalar(select(User).where(User.email == email))
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled")
    shop = db.get(Shop, user.shop_id)
    token = create_session(db, user)
    db.commit()
    return {"token": token, "user": serialize_user(user), "shop": serialize_shop(shop)}


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)):
    sess = db.scalar(select(AuthSession).where(AuthSession.token_hash == auth.token_hash))
    if sess:
        db.delete(sess)
        db.commit()


@router.get("/auth/me")
def me(auth: AuthContext = Depends(get_auth)):
    return {"user": serialize_user(auth.user), "shop": serialize_shop(auth.shop)}


@router.patch("/shop")
def update_shop(body: ShopUpdateRequest, auth: AuthContext = Depends(get_auth), db: Session = Depends(get_db)):
    shop = db.get(Shop, auth.shop.id)
    for field in ("name", "owner_name", "phone", "address", "preferred_language", "voice_confirm_mode"):
        val = getattr(body, field)
        if val is not None:
            setattr(shop, field, val.strip() if isinstance(val, str) else val)
    db.commit()
    db.refresh(shop)
    return serialize_shop(shop)
