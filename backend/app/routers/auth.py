from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_token, hash_password, verify_password
from app.database.session import get_db
from app.models import FarmerProfile, LandDetail, SoilInformation, User
from app.schemas import AuthIn, TokenOut

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=TokenOut, status_code=201)
def register(body: AuthIn, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.phone == body.phone)):
        raise HTTPException(409, "This phone number is already registered. Sign in instead.")
    user = User(phone=body.phone, password_hash=hash_password(body.password))
    user.profile = FarmerProfile(land=LandDetail(), soil=SoilInformation())
    db.add(user)
    db.commit()
    return TokenOut(token=create_token(user.id), onboarded=False)


@router.post("/login", response_model=TokenOut)
def login(body: AuthIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.phone == body.phone))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Phone number or password is wrong.")
    return TokenOut(token=create_token(user.id), onboarded=bool(user.profile and user.profile.name))
