import hashlib
import hmac
import secrets
import time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    create_phone_verification_token,
    create_token,
    hash_password,
    verify_password,
    verify_phone_verification_token,
)
from app.database.session import get_db
from app.models import FarmerProfile, LandDetail, SoilInformation, User
from app.schemas import AuthIn, OtpSendIn, OtpVerifyIn, RegisterIn, TokenOut

router = APIRouter(prefix="/api/auth", tags=["auth"])

_OTP_TTL_SECONDS = 300
_OTP_MAX_ATTEMPTS = 5
_OTP_STORE: dict[str, dict] = {}


def _otp_digest(phone: str, code: str) -> str:
    secret = get_settings().jwt_secret.encode()
    return hmac.new(secret, f"{phone}:{code}".encode(), hashlib.sha256).hexdigest()


@router.post("/otp/send")
def send_otp(body: OtpSendIn, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.phone == body.phone)):
        raise HTTPException(409, "This phone number is already registered. Sign in instead.")
    code = f"{secrets.randbelow(10000):04d}"
    _OTP_STORE[body.phone] = {
        "hash": _otp_digest(body.phone, code),
        "expires_at": time.monotonic() + _OTP_TTL_SECONDS,
        "attempts": _OTP_MAX_ATTEMPTS,
    }
    return {
        "sent": True,
        "expires_in_seconds": _OTP_TTL_SECONDS,
        "demo_otp": code,
        "message": "4-digit OTP generated (no SMS gateway configured; demo OTP shown).",
    }


@router.post("/otp/verify")
def verify_otp(body: OtpVerifyIn):
    rec = _OTP_STORE.get(body.phone)
    if rec is None or time.monotonic() > rec["expires_at"]:
        _OTP_STORE.pop(body.phone, None)
        raise HTTPException(400, "OTP expired or not requested. Request a new 4-digit OTP.")
    if not hmac.compare_digest(rec["hash"], _otp_digest(body.phone, body.otp)):
        rec["attempts"] -= 1
        if rec["attempts"] <= 0:
            _OTP_STORE.pop(body.phone, None)
            raise HTTPException(400, "Too many wrong OTP attempts. Request a new 4-digit OTP.")
        raise HTTPException(400, f"Invalid OTP. {rec['attempts']} attempt(s) left.")
    _OTP_STORE.pop(body.phone, None)
    return {"verified": True, "verification_token": create_phone_verification_token(body.phone)}


@router.post("/register", response_model=TokenOut, status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    if not verify_phone_verification_token(body.verification_token, body.phone):
        raise HTTPException(400, "Mobile number not verified. Request and verify the 4-digit OTP first.")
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
