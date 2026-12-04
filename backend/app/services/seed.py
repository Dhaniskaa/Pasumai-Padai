"""Upserts the shipped knowledge (crops, schemes) into PostgreSQL. Safe to run repeatedly."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CropInformation, GovernmentScheme
from app.services import knowledge


def seed_knowledge(db: Session) -> dict:
    n_crops = n_schemes = 0
    for key, c in knowledge.crops().items():
        row = db.scalar(select(CropInformation).where(CropInformation.key == key)) or CropInformation(key=key)
        row.name_en, row.name_ta, row.data = c["name_en"], c["name_ta"], c
        db.add(row)
        n_crops += 1
    for s in knowledge.load("schemes")["schemes"]:
        row = db.scalar(select(GovernmentScheme).where(GovernmentScheme.key == s["key"])) or GovernmentScheme(key=s["key"])
        row.level, row.category, row.data = s["level"], s["category"], s
        db.add(row)
        n_schemes += 1
    db.commit()
    return {"crops": n_crops, "schemes": n_schemes}
