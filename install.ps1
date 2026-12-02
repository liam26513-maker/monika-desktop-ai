<#
  Installa Monika Desktop AI su Windows: venv, dipendenze, sprite da GitHub, controllo hardware.
    .\install.ps1            installazione base (voce edge-tts, funziona subito)
    .\install.ps1 -Voice     in piu': motore di voice cloning locale (richiede GPU NVIDIA)
#>
param([switch]$Voice)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Find-Python {
    # Chatterbox e' testato su Python 3.11: se si installa la voce, preferiscilo.
    $cands = if ($Voice) { @("3.11", "3.12", "3.10") } else { @("3.12", "3.11", "3.13", "3.10") }
    foreach ($v in $cands) {
        try { & py "-$v" -c "import sys" 2>$null; if ($LASTEXITCODE -eq 0) { return @{ Exe = "py"; Args = @("-$v") } } } catch {}
    }
    if (Get-Command python -ErrorAction SilentlyContinue) { return @{ Exe = "python"; Args = @() } }
    throw "Python non trovato. Installa Python 3.11 o 3.12 da https://www.python.org/downloads/ (spunta 'Add to PATH')."
}

$py = Find-Python
Write-Host "==> Python: $($py.Exe) $($py.Args -join ' ')" -ForegroundColor Cyan
if (-not (Test-Path ".venv")) { & $py.Exe @($py.Args) -m venv .venv }
$vpy = ".\.venv\Scripts\python.exe"
& $vpy -m pip install --upgrade pip | Out-Null
Write-Host "==> Dipendenze base (qualche minuto: PySide6 e' grande)..." -ForegroundColor Cyan
& $vpy -m pip install -r requirements.txt

if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env"; Write-Host "==> Creato .env: incollaci le chiavi API." -ForegroundColor Yellow }

Write-Host "==> Download sprite di Monika da GitHub..." -ForegroundColor Cyan
& $vpy scripts\download_sprites.py

if ($Voice) {
    if (-not (Get-Command nvidia-smi -ErrorAction SilentlyContinue)) {
        Write-Host "!! Nessuna GPU NVIDIA rilevata: il cloning locale sarebbe lento. Salto l'installazione della voce (uso edge-tts)." -ForegroundColor Yellow
    } else {
        Write-Host "==> PyTorch con CUDA..." -ForegroundColor Cyan
        & $vpy -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu121
        Write-Host "==> Chatterbox Multilingual..." -ForegroundColor Cyan
        & $vpy -m pip install -r requirements-voice.txt
    }
}

Write-Host "`n==> Controllo ambiente" -ForegroundColor Cyan
& $vpy scripts\check_env.py
Write-Host "`nFatto. 1) Metti le chiavi in .env  2) (opzionale) assets\voice\monika_ref.wav  3) doppio clic su run.bat" -ForegroundColor Green
