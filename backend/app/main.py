from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.ai.budget import pipeline as budget_pipeline
from app.ai.crop_recommendation import pipeline
from app.ai.disease_detection import predictor
from app.ai.soil_nutrients import pipeline as soil_pipeline
from app.core.config import REPO_DIR, get_settings
from app import models  # noqa: F401  (registers tables for create_all)
from app.database.session import IS_SQLITE, Base, SessionLocal, engine
from app.routers import advisory, assistant, auth, crops, disease, farmer, farmlife
from app.services.seed import seed_knowledge


@asynccontextmanager
async def lifespan(_: FastAPI):
    if IS_SQLITE:  # no Alembic needed for the SQLite quick start
        Base.metadata.create_all(engine)
    try:
        with SessionLocal() as db:
            seed_knowledge(db)
    except SQLAlchemyError as e:  # tables missing: run `alembic upgrade head`
        print(f"[startup] knowledge not seeded: {type(e).__name__}. Run alembic upgrade head.")
    yield


settings = get_settings()
app = FastAPI(title="AgriMate AI API", version="1.0.0", lifespan=lifespan,
              description="Smart Farming. Smarter Decisions. Sustainable Future.")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_list, allow_credentials=False,
                   allow_methods=["*"], allow_headers=["Authorization", "Content-Type"])

for r in (auth, farmer, crops, disease, assistant, advisory, farmlife):
    app.include_router(r.router)


@app.middleware("http")
async def no_stale_web_files(request, call_next):
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-cache"  # revalidate via ETag so demos never run old JS
    return response


@app.get("/api/health", tags=["meta"])
def health():
    try:
        with SessionLocal() as db:
            db.execute(text("select 1"))
        database = "ok"
    except SQLAlchemyError as e:
        database = f"error: {type(e).__name__}"
    models = settings.models_path
    return {
        "database": database,
        "crop_model": (models / pipeline.MODEL_FILENAME).exists(),
        "budget_model": (models / budget_pipeline.MODEL_FILENAME).exists(),
        "soil_model": (models / soil_pipeline.MODEL_FILENAME).exists(),
        "disease_model": (models / predictor.MODEL_DIR / predictor.MODEL_FILE).exists(),
        "llm_configured": bool(settings.anthropic_api_key),
    }


# Serve the web build for browser demos; the Android app bundles the same files.
WEB_DIR = REPO_DIR / "frontend" / "www"
if WEB_DIR.exists():
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
