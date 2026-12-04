# AgriMate AI one-command start for Windows.
#   powershell -ExecutionPolicy Bypass -File start.ps1          # this PC only: http://localhost:8000
#   powershell -ExecutionPolicy Bypass -File start.ps1 -Lan     # also phones on the same Wi-Fi
#   powershell -ExecutionPolicy Bypass -File start.ps1 -SetupOnly
# First run: creates backend\.venv, installs packages, writes backend\.env (SQLite, random secret)
# and trains the crop, budget and soil models. Later runs start in seconds.
param([switch]$Lan, [switch]$SetupOnly, [int]$Port = 8000)
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$backend = Join-Path $root "backend"
$py = Join-Path $backend ".venv\Scripts\python.exe"

if (-not (Test-Path $py)) {
    Write-Host "Creating Python environment (first run, a few minutes)..."
    $base = if (Get-Command python -ErrorAction SilentlyContinue) { "python" } else { "py" }
    & $base -m venv (Join-Path $backend ".venv")
    & $py -m pip install --quiet --upgrade pip
    & $py -m pip install --quiet -r (Join-Path $backend "requirements.txt")
}

$envFile = Join-Path $backend ".env"
if (-not (Test-Path $envFile)) {
    $secret = & $py -c "import secrets;print(secrets.token_urlsafe(48))"
    $db = (Join-Path $root "agrimate.db") -replace "\\", "/"
    $lines = @(
        "DATABASE_URL=sqlite:///$db",
        "JWT_SECRET=$secret",
        "ANTHROPIC_API_KEY=",
        "CORS_ORIGINS=http://localhost,https://localhost,capacitor://localhost,http://localhost:$Port,http://127.0.0.1:$Port"
    )
    [IO.File]::WriteAllLines($envFile, $lines)  # UTF-8 without BOM, so the first key reads correctly
    Write-Host "Wrote backend\.env (SQLite database agrimate.db). Add ANTHROPIC_API_KEY there for the AI assistant."
}

Push-Location $root
try {
    foreach ($m in @(@("models\crop_rf.joblib", "scripts\train_crop_model.py"),
                     @("models\budget_rf.joblib", "scripts\train_budget_model.py"),
                     @("models\soil_npk_rf.joblib", "scripts\train_soil_model.py"))) {
        if (-not (Test-Path $m[0])) { Write-Host "Training $($m[0])..."; & $py $m[1] | Out-Null }
    }
} finally { Pop-Location }

if ($SetupOnly) { Write-Host "Setup done."; exit 0 }
$bind = if ($Lan) { "0.0.0.0" } else { "127.0.0.1" }
Write-Host "`nAgriMate is starting: open http://localhost:$Port  (Ctrl+C to stop)`n"
if ($Lan) {
    $ip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.PrefixOrigin -in "Dhcp", "Manual" -and $_.IPAddress -notlike "169.*" } | Select-Object -First 1).IPAddress
    Write-Host "Phones on the same Wi-Fi: http://${ip}:$Port  (allow Python through Windows Firewall when asked)`n"
}
& $py -m uvicorn app.main:app --app-dir $backend --host $bind --port $Port
