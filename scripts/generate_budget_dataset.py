"""Generate the SYNTHETIC crop budget dataset used to train the budget Random Forest.

Usage (from the repository root):
    python scripts/generate_budget_dataset.py [--rows 8000] [--seed 42]
Writes datasets/budget/crop_budget.csv.

This is not survey data. Each row is a simulated Tamil Nadu farm plot:
  1. per-acre cost drawn inside the crop's `cost_per_acre_inr` range in backend/app/knowledge/crops_tn.json
     (itself an estimate, see its _meta block);
  2. split into cost heads with the group shares in SHARES below;
  3. adjusted by soil, water source, irrigation method, tractor and farm size (MODIFIERS below);
  4. +/- 8 % log-normal noise per cost head.
Every number below is a developer assumption. Replace the CSV with Directorate of Economics and
Statistics "Cost of Cultivation of Principal Crops" plot data (or TNAU figures) for real use; the
training script accepts any CSV with the same columns.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.ai.budget.pipeline import COMPONENTS, DATASET_RELPATH  # noqa: E402

# Share of the per-acre cost in each head: seed, fertilizer, labour, irrigation, plant protection, machinery.
SHARES = {
    "cereal":    [0.10, 0.22, 0.35, 0.12, 0.08, 0.13],
    "pulse":     [0.18, 0.15, 0.32, 0.05, 0.15, 0.15],
    "cash":      [0.15, 0.22, 0.33, 0.10, 0.12, 0.08],
    "vegetable": [0.15, 0.22, 0.30, 0.12, 0.15, 0.06],
    "perennial": [0.20, 0.25, 0.30, 0.12, 0.10, 0.03],
}
GROUP = {
    "rice": "cereal", "maize": "cereal", "ragi": "cereal",
    "chickpea": "pulse", "kidneybeans": "pulse", "pigeonpeas": "pulse", "mothbeans": "pulse",
    "mungbean": "pulse", "blackgram": "pulse", "lentil": "pulse",
    "groundnut": "cash", "cotton": "cash", "sugarcane": "cash",
    "tomato": "vegetable", "watermelon": "vegetable", "muskmelon": "vegetable",
    "pomegranate": "perennial", "banana": "perennial", "mango": "perennial", "grapes": "perennial",
    "orange": "perennial", "papaya": "perennial", "coconut": "perennial",
}
SOILS = ["red", "black", "alluvial", "laterite", "sandy", "clay_loam", "unknown"]
QUALITY = {"good": 0.9, "average": 1.0, "poor": 1.2, "unknown": 1.05}           # x fertilizer
SOURCE = {"borewell": 1.15, "open_well": 1.0, "canal": 0.6, "tank": 0.7, "river": 0.8, "rainfed": 0.1}  # x irrigation
# irrigation method -> multipliers on (irrigation, labour, fertilizer); drip adds system cost, saves labour and fertilizer
METHOD = {"flood": (1.0, 1.0, 1.0), "furrow": (0.95, 1.0, 1.0), "sprinkler": (1.15, 0.95, 1.0),
          "drip": (1.3, 0.9, 0.9), "unknown": (1.0, 1.0, 1.0)}
TRACTOR = {"yes": 0.6, "no": 1.0, "unknown": 1.0}                                 # x machinery (own tractor: fuel only)


def generate(rows: int, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    crops = json.loads((ROOT / "backend/app/knowledge/crops_tn.json").read_text(encoding="utf-8"))["crops"]
    usable = {k: v for k, v in crops.items() if v.get("cost_per_acre_inr") and k in GROUP}
    keys = sorted(usable)
    out = []
    for _ in range(rows):
        crop = keys[rng.integers(len(keys))]
        info = usable[crop]
        lo, hi = info["cost_per_acre_inr"]
        # Tamil Nadu holdings are mostly marginal: median about 1.8 acres, capped 0.25-25.
        area = float(np.clip(rng.lognormal(np.log(1.8), 0.8), 0.25, 25))
        soil = rng.choice(SOILS, p=[0.22, 0.18, 0.16, 0.08, 0.1, 0.16, 0.1])
        quality = rng.choice(list(QUALITY), p=[0.25, 0.45, 0.15, 0.15])
        source = rng.choice(list(SOURCE), p=[0.4, 0.15, 0.12, 0.1, 0.03, 0.2])
        method = "unknown" if source == "rainfed" else rng.choice(["flood", "furrow", "sprinkler", "drip", "unknown"], p=[0.45, 0.15, 0.1, 0.2, 0.1])
        tractor = rng.choice(list(TRACTOR), p=[0.2, 0.7, 0.1])

        base = rng.uniform(lo, hi)
        heads = dict(zip(COMPONENTS, base * np.array(SHARES[GROUP[crop]])))
        m_irr, m_lab, m_fert = METHOD[method]
        soil_mismatch = soil != "unknown" and soil not in info["soils"]
        scale = float(np.clip(1 - 0.05 * np.log(area), 0.85, 1.07))  # bigger farms pay less per acre
        heads["fertilizer_inr"] *= QUALITY[quality] * m_fert * (1.1 if soil_mismatch else 1.0)
        heads["irrigation_inr"] *= SOURCE[source] * m_irr
        heads["labour_inr"] *= m_lab * scale * (1.05 if soil_mismatch else 1.0)
        heads["machinery_inr"] *= TRACTOR[tractor] * scale
        heads = {k: round(v * rng.lognormal(0, 0.08)) for k, v in heads.items()}
        per_acre = sum(heads.values())
        out.append({"crop": crop, "area_acres": round(area, 2), "soil_type": soil, "soil_quality": quality,
                    "water_source": source, "irrigation_method": method, "has_tractor": tractor, **heads,
                    "cost_per_acre_inr": per_acre, "total_budget_inr": round(per_acre * area)})
    return pd.DataFrame(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=8000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path, default=ROOT / "datasets" / DATASET_RELPATH)
    args = ap.parse_args()
    df = generate(args.rows, args.seed)
    assert (df[COMPONENTS].sum(axis=1) == df["cost_per_acre_inr"]).all() and (df[COMPONENTS] >= 0).all().all()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(args.out, index=False)
    print(f"Wrote {len(df)} rows, {df['crop'].nunique()} crops to {args.out}")


if __name__ == "__main__":
    main()
