# Setup

Tested on Windows 11 with Python 3.14, Node 24, PostgreSQL 17, Temurin JDK 21 and Android SDK platform 37.

> **Windows path length.** Keep the project in a short path such as `C:\dev\agrimate-ai`. Deep paths break Python DLL loading and the Android Gradle build (the 260-character limit). If you cannot move it, map a drive: `subst W: C:\long\path\agrimate-ai`.

## 1. PostgreSQL

Install PostgreSQL 16 or 17 (`winget install PostgreSQL.PostgreSQL.17`), then create a role and database (use your own password):

```powershell
& "C:\Program Files\PostgreSQL\17\bin\psql.exe" -U postgres -c "CREATE ROLE agrimate LOGIN PASSWORD 'choose-a-password';"
```

```powershell
& "C:\Program Files\PostgreSQL\17\bin\psql.exe" -U postgres -c "CREATE DATABASE agrimate OWNER agrimate;"
```

## 2. Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

Edit `backend/.env`:
- `DATABASE_URL=postgresql+psycopg://agrimate:<password>@localhost:5432/agrimate`
- `JWT_SECRET=` a random string of 32+ characters: `python -c "import secrets;print(secrets.token_urlsafe(48))"`
- `ANTHROPIC_API_KEY=` your key from console.anthropic.com (optional: without it the assistant answers in labelled offline mode)
- `DATA_GOV_IN_API_KEY=` free key from data.gov.in (My Account > API key; optional: without it crop cards show yield but no live mandi price or profit)

Create the tables and start the API (the knowledge base is seeded on startup):

```powershell
alembic upgrade head
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

- API docs: http://localhost:8000/docs
- Browser version of the app: http://localhost:8000/
- Health: http://localhost:8000/api/health

Tests:

```powershell
python -m pytest -q
```

`tests/test_api.py` needs the database from step 1; `tests/test_logic.py` does not.

## 3. Models

See [dataset_guide.md](dataset_guide.md). Short version:

```powershell
python scripts/train_crop_model.py
```

```powershell
pip install -r backend/requirements-ml.txt
python scripts/train_disease_model.py
```

## 4. Android app

Requirements: JDK 21 (`winget install EclipseAdoptium.Temurin.21.JDK`), Android SDK with `platforms;android-37.0` and `platform-tools` (Android Studio installs these), `ANDROID_HOME` pointing at the SDK.

```powershell
cd frontend
npm install
npx cap sync android
cd android
.\gradlew.bat assembleDebug
```

The APK is written to `frontend/android/app/build/outputs/apk/debug/app-debug.apk`. Install with `adb install -r app-debug.apk` or copy it to the phone.

### Pointing the phone at the backend (do not use localhost)

Inside the phone, `localhost` is the phone itself. On first launch the app asks for the **server address**:

1. Run the backend with `--host 0.0.0.0` on a laptop.
2. Find the laptop's LAN IP: `ipconfig` and read "IPv4 Address" (for example `192.168.1.20`).
3. Allow port 8000 through Windows Firewall for private networks:
   `New-NetFirewallRule -DisplayName "AgriMate API" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private`
4. Phone and laptop on the same Wi-Fi; enter `http://192.168.1.20:8000` in the app. It can be changed later in Profile > Server address.

For a deployment, put the API behind HTTPS (any host that runs a FastAPI container and PostgreSQL) and enter the `https://` URL in the app. The app calls from origin `http://localhost`, which `CORS_ORIGINS` already allows; add other origins only for other web clients.

The Android build uses `androidScheme: "http"` and `cleartext: true` (`capacitor.config.json`) so the app can reach a plain-HTTP LAN server during the hackathon. Switch to an HTTPS server and remove `cleartext` for production.

### Permissions

`AndroidManifest.xml` declares INTERNET, ACCESS_FINE/COARSE_LOCATION, RECORD_AUDIO and CAMERA, plus `<queries>` for the speech-recognition and TTS services (Android 11+ package visibility). Location and microphone are requested at the moment they are used.

### Tamil voice on the phone

Speech recognition uses Google's on-device/online recognizer; Tamil (`ta-IN`) works on most phones with the Google app. Spoken Tamil answers need a Tamil voice: Settings > System > Languages > Text-to-speech > Google > install Tamil. Without it the app says so and shows the text.
