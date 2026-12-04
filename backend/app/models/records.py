"""Advisory, crop, logistics, scheme, schedule and cattle tables."""
from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, LargeBinary, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB as PG_JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base

# JSONB on PostgreSQL, plain JSON on SQLite (the zero-install quick start).
JSONB = JSON().with_variant(PG_JSONB(), "postgresql")


def _fk_farmer():
    return mapped_column(ForeignKey("farmer_profiles.id", ondelete="CASCADE"), index=True)


def _created():
    return mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


# ---- Crops -------------------------------------------------------------
class CropInformation(Base):
    """Regional knowledge per crop, seeded from app/knowledge/crops_tn.json."""
    __tablename__ = "crop_information"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    name_en: Mapped[str] = mapped_column(String(80))
    name_ta: Mapped[str] = mapped_column(String(80))
    data: Mapped[dict] = mapped_column(JSONB)


class CropRecommendation(Base):
    __tablename__ = "crop_recommendations"
    id: Mapped[int] = mapped_column(primary_key=True)
    farmer_id: Mapped[int] = _fk_farmer()
    inputs: Mapped[dict] = mapped_column(JSONB)
    results: Mapped[dict] = mapped_column(JSONB)
    model_version: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[datetime] = _created()


class DiseaseDetectionRecord(Base):
    __tablename__ = "disease_detection_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    farmer_id: Mapped[int] = _fk_farmer()
    predicted_label: Mapped[str | None] = mapped_column(String(120))
    confidence: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(20))  # confident / uncertain
    top_k: Mapped[list] = mapped_column(JSONB)
    created_at: Mapped[datetime] = _created()


# ---- Weather & advisories ---------------------------------------------
class WeatherRecord(Base):
    __tablename__ = "weather_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(40), default="open-meteo")
    payload: Mapped[dict] = mapped_column(JSONB)
    fetched_at: Mapped[datetime] = _created()
    __table_args__ = (Index("ix_weather_latlon", "latitude", "longitude"),)


class IrrigationAdvisory(Base):
    __tablename__ = "irrigation_advisories"
    id: Mapped[int] = mapped_column(primary_key=True)
    farmer_id: Mapped[int] = _fk_farmer()
    inputs: Mapped[dict] = mapped_column(JSONB)
    advice: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = _created()


class AdvisoryHistory(Base):
    """Assistant conversations (question, answer, mode)."""
    __tablename__ = "advisory_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    farmer_id: Mapped[int] = _fk_farmer()
    channel: Mapped[str] = mapped_column(String(10))  # text / voice
    language: Mapped[str] = mapped_column(String(5))
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    mode: Mapped[str] = mapped_column(String(20))  # llm / offline
    sources: Mapped[list] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = _created()


class ChatDocument(Base):
    """A photo or document the farmer gave the assistant; used for every question until removed."""
    __tablename__ = "chat_documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    farmer_id: Mapped[int] = _fk_farmer()
    name: Mapped[str] = mapped_column(String(200))
    media_type: Mapped[str] = mapped_column(String(60))
    size_bytes: Mapped[int] = mapped_column(Integer)
    data: Mapped[bytes] = mapped_column(LargeBinary)
    text: Mapped[str | None] = mapped_column(Text)  # extracted text (PDF / text files), for offline answers
    created_at: Mapped[datetime] = _created()


# ---- Storage, harvest, transport, markets -----------------------------
class StorageFacility(Base):
    """Verified facilities only, imported via scripts/import_facilities.py. Never seeded with invented data."""
    __tablename__ = "storage_facilities"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    operator: Mapped[str | None] = mapped_column(String(200))
    district: Mapped[str | None] = mapped_column(String(120), index=True)
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    capacity_tonnes: Mapped[float | None] = mapped_column(Float)
    contact: Mapped[str | None] = mapped_column(String(120))
    source: Mapped[str] = mapped_column(String(300))
    verified_on: Mapped[date | None] = mapped_column(Date)
    # From the WDRA registered-warehouse list (scripts/fetch_wdra_warehouses.py)
    external_id: Mapped[str | None] = mapped_column(String(40), index=True)  # WDRA warehouse ID
    address: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str | None] = mapped_column(String(20))                  # Active / Inactive
    valid_until: Mapped[date | None] = mapped_column(Date)                  # registration valid up to
    location_precision: Mapped[str | None] = mapped_column(String(10))      # town / district (geocoded, approximate)


class HarvestRecord(Base):
    __tablename__ = "harvest_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    farmer_id: Mapped[int] = _fk_farmer()
    grain: Mapped[str] = mapped_column(String(40))
    quantity_kg: Mapped[float] = mapped_column(Float)
    harvest_date: Mapped[date | None] = mapped_column(Date)
    moisture_pct: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = _created()


class StorageRecommendation(Base):
    __tablename__ = "storage_recommendations"
    id: Mapped[int] = mapped_column(primary_key=True)
    farmer_id: Mapped[int] = _fk_farmer()
    harvest_id: Mapped[int | None] = mapped_column(ForeignKey("harvest_records.id", ondelete="SET NULL"))
    risk_level: Mapped[str] = mapped_column(String(10))
    result: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = _created()


class TransportRequest(Base):
    __tablename__ = "transport_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    farmer_id: Mapped[int] = _fk_farmer()
    produce: Mapped[str] = mapped_column(String(60))
    quantity_kg: Mapped[float] = mapped_column(Float)
    destination: Mapped[str] = mapped_column(String(200))
    distance_km: Mapped[float | None] = mapped_column(Float)
    delivery_date: Mapped[date | None] = mapped_column(Date)
    budget_inr: Mapped[int | None] = mapped_column(Integer)
    estimate: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(20), default="estimated")  # estimated / requested
    created_at: Mapped[datetime] = _created()


class MarketInformation(Base):
    """Verified markets only (e.g. Agmarknet/eNAM lists), imported via scripts/import_facilities.py."""
    __tablename__ = "market_information"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    market_type: Mapped[str | None] = mapped_column(String(60))
    district: Mapped[str | None] = mapped_column(String(120), index=True)
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(300))
    verified_on: Mapped[date | None] = mapped_column(Date)


# ---- Schemes ----------------------------------------------------------
class GovernmentScheme(Base):
    __tablename__ = "government_schemes"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(60), unique=True, index=True)
    level: Mapped[str] = mapped_column(String(20), index=True)  # central / tamil_nadu
    category: Mapped[str] = mapped_column(String(40), index=True)
    data: Mapped[dict] = mapped_column(JSONB)  # bilingual fields, official_source, last_verified


# ---- Schedules --------------------------------------------------------
class FarmingSchedule(Base):
    __tablename__ = "farming_schedules"
    id: Mapped[int] = mapped_column(primary_key=True)
    farmer_id: Mapped[int] = _fk_farmer()
    crop: Mapped[str] = mapped_column(String(40))
    sowing_date: Mapped[date] = mapped_column(Date)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = _created()
    tasks: Mapped[list["DailyTask"]] = relationship(back_populates="schedule", cascade="all, delete-orphan", order_by="DailyTask.due_date")


class DailyTask(Base):
    __tablename__ = "daily_tasks"
    id: Mapped[int] = mapped_column(primary_key=True)
    schedule_id: Mapped[int] = mapped_column(ForeignKey("farming_schedules.id", ondelete="CASCADE"), index=True)
    due_date: Mapped[date] = mapped_column(Date, index=True)
    stage: Mapped[str] = mapped_column(String(40))
    title_en: Mapped[str] = mapped_column(String(200))
    title_ta: Mapped[str] = mapped_column(String(200))
    detail_en: Mapped[str | None] = mapped_column(Text)
    detail_ta: Mapped[str | None] = mapped_column(Text)
    weather_sensitive: Mapped[bool] = mapped_column(Boolean, default=False)
    completed: Mapped[bool] = mapped_column(Boolean, default=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    schedule: Mapped[FarmingSchedule] = relationship(back_populates="tasks")


# ---- Cattle -----------------------------------------------------------
class CattleInformation(Base):
    __tablename__ = "cattle_information"
    id: Mapped[int] = mapped_column(primary_key=True)
    farmer_id: Mapped[int] = _fk_farmer()
    cattle_type: Mapped[str] = mapped_column(String(40))  # cow / buffalo / goat / sheep / hen / duck / fish / pig / bullock / other
    breed: Mapped[str | None] = mapped_column(String(60))
    count: Mapped[int] = mapped_column(Integer, default=1)
    vet_name: Mapped[str | None] = mapped_column(String(120))
    vet_phone: Mapped[str | None] = mapped_column(String(20))
    notes: Mapped[str | None] = mapped_column(Text)
    # What the animals give and what they cost; None = use the knowledge-file default (livestock.json).
    product: Mapped[str | None] = mapped_column(String(20))           # milk / meat / eggs / fish / other
    output_qty: Mapped[float | None] = mapped_column(Float)           # per animal, per output_period
    output_period: Mapped[str | None] = mapped_column(String(10))     # day / month / year
    sale_price_inr: Mapped[float | None] = mapped_column(Float)       # per unit of product
    cost_month_inr: Mapped[float | None] = mapped_column(Float)       # feed + care per animal per month
    reminders: Mapped[list["CattleReminder"]] = relationship(cascade="all, delete-orphan", order_by="CattleReminder.due_date")
    milk: Mapped[list["CattleMilkRecord"]] = relationship(cascade="all, delete-orphan", order_by="CattleMilkRecord.day.desc()")


class CattleReminder(Base):
    __tablename__ = "cattle_reminders"
    id: Mapped[int] = mapped_column(primary_key=True)
    cattle_id: Mapped[int] = mapped_column(ForeignKey("cattle_information.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # feeding / vaccination / other
    title: Mapped[str] = mapped_column(String(200))
    due_date: Mapped[date] = mapped_column(Date)
    done: Mapped[bool] = mapped_column(Boolean, default=False)


class CattleMilkRecord(Base):
    __tablename__ = "cattle_milk_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    cattle_id: Mapped[int] = mapped_column(ForeignKey("cattle_information.id", ondelete="CASCADE"), index=True)
    day: Mapped[date] = mapped_column(Date)
    litres: Mapped[float] = mapped_column(Float)
