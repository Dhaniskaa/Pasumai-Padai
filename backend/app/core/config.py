from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    database_url: str = "postgresql+psycopg://agrimate:agrimate@localhost:5432/agrimate"
    jwt_secret: str = ""
    jwt_expire_minutes: int = 60 * 24 * 7
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-opus-5-5"
    ollama_url: str = ""  # free local AI, e.g. http://localhost:11434; empty = not used
    ollama_model: str = "gemma3:4b"
    data_gov_in_api_key: str = ""  # Agmarknet daily mandi prices (data.gov.in); empty = no live prices
    cors_origins: str = "http://localhost,https://localhost,capacitor://localhost"
    models_dir: str = "models"
    datasets_dir: str = "datasets"

    @property
    def models_path(self) -> Path:
        return REPO_DIR / self.models_dir

    @property
    def datasets_path(self) -> Path:
        return REPO_DIR / self.datasets_dir

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if len(s.jwt_secret) < 32:
        raise RuntimeError("JWT_SECRET missing or shorter than 32 chars. Set it in backend/.env (see .env.example).")
    return s
