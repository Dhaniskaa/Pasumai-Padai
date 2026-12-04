#!/usr/bin/env bash
# AgriMate AI one-command start for Linux, macOS and GitHub Codespaces.
#   ./start.sh               # http://localhost:8000
#   ./start.sh --setup-only  # install + train, do not start
# First run: creates backend/.venv, installs packages, writes backend/.env (SQLite, random secret)
# and trains the crop, budget and soil models. Later runs start in seconds.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
PORT="${PORT:-8000}"
PY="$ROOT/backend/.venv/bin/python"

if [ ! -x "$PY" ]; then
  echo "Creating Python environment (first run, a few minutes)..."
  python3 -m venv "$ROOT/backend/.venv"
  "$PY" -m pip install --quiet --upgrade pip
  "$PY" -m pip install --quiet -r "$ROOT/backend/requirements.txt"
fi

if [ ! -f "$ROOT/backend/.env" ]; then
  cat > "$ROOT/backend/.env" <<EOF
DATABASE_URL=sqlite:///$ROOT/agrimate.db
JWT_SECRET=$("$PY" -c "import secrets;print(secrets.token_urlsafe(48))")
ANTHROPIC_API_KEY=
CORS_ORIGINS=http://localhost,https://localhost,capacitor://localhost,http://localhost:$PORT,http://127.0.0.1:$PORT
EOF
  echo "Wrote backend/.env (SQLite database agrimate.db). Add ANTHROPIC_API_KEY there for the AI assistant."
fi

cd "$ROOT"
for pair in "crop_rf:train_crop_model" "budget_rf:train_budget_model" "soil_npk_rf:train_soil_model"; do
  model="models/${pair%%:*}.joblib"; script="scripts/${pair##*:}.py"
  [ -f "$model" ] || { echo "Training $model..."; "$PY" "$script" > /dev/null; }
done

[ "${1:-}" = "--setup-only" ] && { echo "Setup done."; exit 0; }

if [ -n "${CODESPACE_NAME:-}" ]; then
  URL="https://${CODESPACE_NAME}-${PORT}.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}"
  # Best effort: make the link openable by anyone (judges, teammates). Ports tab > Port Visibility does the same.
  (sleep 8; gh codespace ports visibility "${PORT}:public" -c "$CODESPACE_NAME" >/dev/null 2>&1 \
     && echo "Port $PORT is public. Share: $URL" || echo "To share, open the Ports tab, right-click $PORT, Port Visibility > Public.") &
  echo; echo "AgriMate is starting: $URL"; echo
else
  echo; echo "AgriMate is starting: open http://localhost:$PORT  (Ctrl+C to stop)"; echo
fi
exec "$PY" -m uvicorn app.main:app --app-dir "$ROOT/backend" --host 0.0.0.0 --port "$PORT"
