# ============================================================
#  BeHive Demo Startup Script
#  Run this ONCE before every test / showcase session.
#  Usage:  .\demo_start.ps1
# ============================================================

$API_URL = "https://behive.onrender.com"
$API_KEY = "Os8F4Z82NGRKJEuoWI4cMUFbfQJH2FXZIg8xp1rXnf8"

$env:BEHIVE_API_URL = $API_URL
$env:BEHIVE_API_KEY  = $API_KEY

Write-Host ""
Write-Host "  BeHive Demo Startup" -ForegroundColor Cyan
Write-Host "  ===================" -ForegroundColor Cyan
Write-Host ""

# ── Step 1: Wake Render (free tier sleeps after 15 min) ─────
Write-Host "  [1/3] Waking Render backend..." -ForegroundColor Yellow
try {
    $response = Invoke-WebRequest -Uri "$API_URL/" -TimeoutSec 60 -UseBasicParsing
    Write-Host "        Backend online ✅  ($API_URL)" -ForegroundColor Green
} catch {
    Write-Host "        ERROR: Could not reach $API_URL" -ForegroundColor Red
    Write-Host "        Check https://dashboard.render.com for service status." -ForegroundColor Red
    exit 1
}

# ── Step 2: Reset demo to clean 24-hour normal baseline ─────
Write-Host "  [2/3] Resetting demo to clean normal baseline..." -ForegroundColor Yellow
python "$PSScriptRoot\Backend\behive_demo.py" reset
if ($LASTEXITCODE -ne 0) {
    Write-Host "        ERROR: Reset failed. Check API key or backend logs." -ForegroundColor Red
    exit 1
}

# ── Step 3: Confirm current status ──────────────────────────
Write-Host "  [3/3] Current simulation status:" -ForegroundColor Yellow
python "$PSScriptRoot\Backend\behive_demo.py" status

Write-Host ""
Write-Host "  ✅ Ready! App on phone should show Normal baseline." -ForegroundColor Green
Write-Host ""
Write-Host "  Demo commands:" -ForegroundColor Cyan
Write-Host "    python .\Backend\behive_demo.py heat --duration 2h --target 42 --speed 120"
Write-Host "    python .\Backend\behive_demo.py trigger-critical"
Write-Host "    python .\Backend\behive_demo.py trigger-red-alert"
Write-Host "    python .\Backend\behive_demo.py reset"
Write-Host ""
