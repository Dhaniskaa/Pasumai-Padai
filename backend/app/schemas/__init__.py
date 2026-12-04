from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.core.security import validate_strong_password

Lang = Literal["en", "ta"]
Soil = Literal["red", "black", "alluvial", "laterite", "sandy", "clay_loam"]
Groundwater = Literal["good", "moderate", "poor", "none", "unknown"]
Method = Literal["flood", "furrow", "sprinkler", "drip"]


class AuthIn(BaseModel):
    phone: str = Field(pattern=r"^\+?[0-9]{10,13}$")
    password: str = Field(min_length=6, max_length=128)


class OtpSendIn(BaseModel):
    phone: str = Field(pattern=r"^\+?[0-9]{10,13}$")


class OtpVerifyIn(BaseModel):
    phone: str = Field(pattern=r"^\+?[0-9]{10,13}$")
    otp: str = Field(pattern=r"^\d{4}$")


class RegisterIn(BaseModel):
    phone: str = Field(pattern=r"^\+?[0-9]{10,13}$")
    password: str = Field(min_length=8, max_length=128)
    verification_token: str = Field(min_length=10)

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, v: str) -> str:
        return validate_strong_password(v)


class TokenOut(BaseModel):
    token: str
    onboarded: bool


LivestockKind = Literal["cow", "buffalo", "goat", "sheep", "hen", "duck", "fish", "pig", "bullock", "other"]


class ProfileIn(BaseModel):
    is_farmer: bool | None = None
    name: str | None = Field(None, max_length=120)
    language: Lang | None = None
    village: str | None = Field(None, max_length=120)
    district: str | None = Field(None, max_length=120)
    state: str | None = Field(None, max_length=60)
    latitude: float | None = Field(None, ge=-90, le=90)
    longitude: float | None = Field(None, ge=-180, le=180)
    budget_inr: int | None = Field(None, ge=0, le=100_000_000)
    has_tractor: bool | None = None
    machinery: str | None = Field(None, max_length=500)
    has_cattle: bool | None = None
    livestock_kinds: list[LivestockKind] | None = None  # creates a livestock group (count 1, editable) for each new kind
    experience_years: int | None = Field(None, ge=0, le=90)
    current_crop: str | None = None
    area_acres: float | None = Field(None, gt=0, le=10_000)
    groundwater: Groundwater | None = None
    water_source: str | None = Field(None, max_length=40)
    irrigation_method: Method | None = None
    soil_type: Soil | None = None
    soil_quality: Literal["good", "average", "poor", "unknown"] | None = None
    ph: float | None = Field(None, ge=0, le=14)
    nitrogen: float | None = Field(None, ge=0, le=500)
    phosphorus: float | None = Field(None, ge=0, le=500)
    potassium: float | None = Field(None, ge=0, le=500)


class CropRecommendIn(BaseModel):
    nitrogen: float | None = Field(None, ge=0, le=500)
    phosphorus: float | None = Field(None, ge=0, le=500)
    potassium: float | None = Field(None, ge=0, le=500)
    temperature: float | None = Field(None, ge=-10, le=55)
    humidity: float | None = Field(None, ge=0, le=100)
    ph: float | None = Field(None, ge=0, le=14)
    rainfall: float = Field(ge=0, le=5000, description="Expected rainfall in mm (dataset unit)")
    soil_type: Soil | None = Field(None, description="Overrides the profile soil type for this recommendation")
    soil_source: Literal["test", "ai"] | None = Field(None, description="'ai' when N/P/K/pH were filled by the soil estimate")
    season: str | None = None
    language: Lang = "en"


class ChatIn(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    language: Lang = "en"
    crop: str | None = None
    growth_stage: str | None = None


class VoiceIn(ChatIn):
    """Speech-to-text runs on the device; the transcript arrives here. Audio upload is a future extension."""
    confidence: float | None = Field(None, ge=0, le=1)


class IrrigationIn(BaseModel):
    crop: str
    stage: Literal["initial", "development", "mid", "late"] | None = None
    days_after_sowing: int | None = Field(None, ge=0, le=400)
    soil_type: Soil | None = None
    soil_moisture: Literal["dry", "moist", "wet"] | None = None
    irrigation_method: Method | None = None
    groundwater: Groundwater | None = None
    area_acres: float | None = Field(None, gt=0)
    language: Lang = "en"


class StorageIn(BaseModel):
    grain: str
    quantity_kg: float = Field(gt=0, le=10_000_000)
    harvest_date: date | None = None
    storage_space: Literal["indoor_room", "open_yard", "none"] = "indoor_room"
    budget_inr: int | None = Field(None, ge=0)
    existing_facilities: list[Literal["platform", "tarpaulin", "hermetic", "bins", "warehouse_access"]] = []
    moisture_pct: float | None = Field(None, ge=0, le=60)
    language: Lang = "en"


class TransportIn(BaseModel):
    produce: str = Field(max_length=60)
    quantity_kg: float = Field(gt=0, le=1_000_000)
    destination: str = Field(min_length=2, max_length=200)
    dest_lat: float | None = Field(None, ge=-90, le=90)
    dest_lon: float | None = Field(None, ge=-180, le=180)
    delivery_date: date | None = None
    budget_inr: int | None = Field(None, ge=0)
    has_own_vehicle: bool = False
    language: Lang = "en"


class ScheduleIn(BaseModel):
    crop: str
    sowing_date: date


class TaskCompleteIn(BaseModel):
    task_id: int
    completed: bool = True


Product = Literal["milk", "meat", "eggs", "fish", "other"]
Period = Literal["day", "month", "year"]


class CattleIn(BaseModel):
    cattle_type: LivestockKind
    breed: str | None = Field(None, max_length=60)
    count: int = Field(1, ge=1, le=100_000)
    vet_name: str | None = Field(None, max_length=120)
    vet_phone: str | None = Field(None, pattern=r"^\+?[0-9 -]{6,20}$")
    notes: str | None = Field(None, max_length=1000)
    product: Product | None = None
    output_qty: float | None = Field(None, ge=0, le=100_000)
    output_period: Period | None = None
    sale_price_inr: float | None = Field(None, ge=0, le=1_000_000)
    cost_month_inr: float | None = Field(None, ge=0, le=1_000_000)


class CattleUpdate(BaseModel):
    """Edit a livestock group; only the fields sent change. Send null for output/price/cost to go back to the default."""
    breed: str | None = Field(None, max_length=60)
    count: int | None = Field(None, ge=1, le=100_000)
    vet_name: str | None = Field(None, max_length=120)
    vet_phone: str | None = Field(None, pattern=r"^\+?[0-9 -]{6,20}$")
    notes: str | None = Field(None, max_length=1000)
    product: Product | None = None
    output_qty: float | None = Field(None, ge=0, le=100_000)
    output_period: Period | None = None
    sale_price_inr: float | None = Field(None, ge=0, le=1_000_000)
    cost_month_inr: float | None = Field(None, ge=0, le=1_000_000)


class ReminderIn(BaseModel):
    kind: Literal["feeding", "vaccination", "other"]
    title: str = Field(min_length=1, max_length=200)
    due_date: date


class MilkIn(BaseModel):
    day: date
    litres: float = Field(ge=0, le=500)
