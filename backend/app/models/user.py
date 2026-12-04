from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    phone: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    profile: Mapped["FarmerProfile"] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")


class FarmerProfile(Base):
    __tablename__ = "farmer_profiles"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True)
    is_farmer: Mapped[bool] = mapped_column(Boolean, default=True)
    name: Mapped[str | None] = mapped_column(String(120))
    language: Mapped[str] = mapped_column(String(5), default="ta")
    village: Mapped[str | None] = mapped_column(String(120))
    district: Mapped[str | None] = mapped_column(String(120), index=True)
    state: Mapped[str] = mapped_column(String(60), default="Tamil Nadu")
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    budget_inr: Mapped[int | None] = mapped_column(Integer)
    has_tractor: Mapped[bool | None] = mapped_column(Boolean)
    machinery: Mapped[str | None] = mapped_column(Text)
    has_cattle: Mapped[bool] = mapped_column(Boolean, default=False)
    experience_years: Mapped[int | None] = mapped_column(Integer)
    current_crop: Mapped[str | None] = mapped_column(String(60))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    user: Mapped[User] = relationship(back_populates="profile")
    land: Mapped["LandDetail"] = relationship(back_populates="farmer", uselist=False, cascade="all, delete-orphan")
    soil: Mapped["SoilInformation"] = relationship(back_populates="farmer", uselist=False, cascade="all, delete-orphan")


class LandDetail(Base):
    __tablename__ = "land_details"
    id: Mapped[int] = mapped_column(primary_key=True)
    farmer_id: Mapped[int] = mapped_column(ForeignKey("farmer_profiles.id", ondelete="CASCADE"), unique=True, index=True)
    area_acres: Mapped[float | None] = mapped_column(Float)
    groundwater: Mapped[str | None] = mapped_column(String(20))  # good / moderate / poor / none / unknown
    water_source: Mapped[str | None] = mapped_column(String(40))  # borewell / open_well / canal / tank / river / rainfed
    irrigation_method: Mapped[str | None] = mapped_column(String(30))  # flood / furrow / drip / sprinkler
    farmer: Mapped[FarmerProfile] = relationship(back_populates="land")


class SoilInformation(Base):
    __tablename__ = "soil_information"
    id: Mapped[int] = mapped_column(primary_key=True)
    farmer_id: Mapped[int] = mapped_column(ForeignKey("farmer_profiles.id", ondelete="CASCADE"), unique=True, index=True)
    soil_type: Mapped[str | None] = mapped_column(String(40))  # red / black / alluvial / laterite / sandy / clay_loam
    soil_quality: Mapped[str | None] = mapped_column(String(20))  # good / average / poor / unknown
    ph: Mapped[float | None] = mapped_column(Float)
    nitrogen: Mapped[float | None] = mapped_column(Float)
    phosphorus: Mapped[float | None] = mapped_column(Float)
    potassium: Mapped[float | None] = mapped_column(Float)
    farmer: Mapped[FarmerProfile] = relationship(back_populates="soil")
