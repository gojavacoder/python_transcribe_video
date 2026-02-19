# ═══════════════════════════════════════════════════════════════════════════════
# VideoComment AI — Environment Setup Script (Windows PowerShell)
# Usage:  powershell -ExecutionPolicy Bypass -File bin\setup.ps1
# ═══════════════════════════════════════════════════════════════════════════════

param(
    [switch]$SkipOllama,
    [switch]$SkipFFmpeg
)

$ErrorActionPreference = "Stop"

# ─── Configuration ────────────────────────────────────────────────────────────
$ScriptDir    = Split-Path -Parent $MyInvocation.MyCommand.Definition
$ProjectRoot  = Split-Path -Parent $ScriptDir
$VenvDir      = Join-Path $ProjectRoot ".venv"
$ReqFile      = Join-Path $ProjectRoot "requirements.txt"
$InputDir     = Join-Path $ProjectRoot "input"
$OutputDir    = Join-Path $ProjectRoot "output"
$PythonMinVer = [version]"3.9"
$OllamaModel  = "llama3.2:3b"
$script:UsePyLauncher = $false

# ─── Helpers ──────────────────────────────────────────────────────────────────
function Write-Banner {
    Write-Host ""
    Write-Host "  ╔═══════════════════════════════════════════════╗" -ForegroundColor Cyan
    Write-Host "  ║     🎬  VideoComment AI — Setup               ║" -ForegroundColor Cyan
    Write-Host "  ╚═══════════════════════════════════════════════╝" -ForegroundColor Cyan
    Write-Host ""
}

function Write-Step  { param($msg) Write-Host "`n  ━━━ $msg" -ForegroundColor Cyan }
function Write-Ok    { param($msg) Write-Host "  ✔  $msg" -ForegroundColor Green }
function Write-Warn  { param($msg) Write-Host "  ⚠  $msg" -ForegroundColor Yellow }
function Write-Err   { param($msg) Write-Host "  ✖  $msg" -ForegroundColor Red }

function Test-Command { param($cmd) return [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }

# ─── 1. Check Python ─────────────────────────────────────────────────────────
function Check-Python {
    Write-Step "Checking Python"

    $pythonCmd = $null
    foreach ($cmd in @("python", "python3", "py")) {
        if (Test-Command $cmd) {
            try {
                $versionStr = & $cmd --version 2>&1
                if ($versionStr -match "(\d+\.\d+\.\d+)") {
                    $ver = [version]$Matches[1]
                    if ($ver -ge $PythonMinVer) {
                        $pythonCmd = $cmd
                        Write-Ok "Found $cmd ($ver)"
                        break
                    }
                }
            } catch { }
        }
    }

    # Windows-specific: try py launcher with version flag
    if (-not $pythonCmd -and (Test-Command "py")) {
        try {
            $versionStr = & py -3 --version 2>&1
            if ($versionStr -match "(\d+\.\d+\.\d+)") {
                $ver = [version]$Matches[1]
                if ($ver -ge $PythonMinVer) {
                    $pythonCmd = "py"
                    $script:UsePyLauncher = $true
                    Write-Ok "Found py -3 ($ver)"
                }
            }
        } catch { }
    }

    if (-not $pythonCmd) {
        Write-Err "Python $PythonMinVer+ is required but not found."
        Write-Host "     Download from: https://www.python.org/downloads/" -ForegroundColor Cyan
        Write-Host "     IMPORTANT: Check 'Add Python to PATH' during installation." -ForegroundColor Yellow
        exit 1
    }

    return $pythonCmd
}

# ─── 2. Check FFmpeg ─────────────────────────────────────────────────────────
function Check-FFmpeg {
    Write-Step "Checking FFmpeg"

    if (Test-Command "ffmpeg") {
        $version = (ffmpeg -version 2>&1 | Select-Object -First 1) -replace '.*version\s+([\d.]+).*','$1'
        Write-Ok "FFmpeg found (version $version)"
        return
    }

    Write-Warn "FFmpeg not found."

    # Try installing via winget
    if (Test-Command "winget") {
        Write-Warn "Attempting to install FFmpeg via winget..."
        try {
            winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements 2>&1 | Out-Null
            # Refresh PATH
            $env:Path = [System.Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path", "User")
            if (Test-Command "ffmpeg") {
                Write-Ok "FFmpeg installed successfully via winget."
                return
            }
        } catch { }
    }

    # Try installing via choco
    if (Test-Command "choco") {
        Write-Warn "Attempting to install FFmpeg via Chocolatey..."
        try {
            choco install ffmpeg -y 2>&1 | Out-Null
            $env:Path = [System.Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path", "User")
            if (Test-Command "ffmpeg") {
                Write-Ok "FFmpeg installed successfully via Chocolatey."
                return
            }
        } catch { }
    }

    # Try installing via scoop
    if (Test-Command "scoop") {
        Write-Warn "Attempting to install FFmpeg via Scoop..."
        try {
            scoop install ffmpeg 2>&1 | Out-Null
            if (Test-Command "ffmpeg") {
                Write-Ok "FFmpeg installed successfully via Scoop."
                return
            }
        } catch { }
    }

    Write-Err "Could not install FFmpeg automatically."
    Write-Host "     Install manually:" -ForegroundColor Yellow
    Write-Host "       Option 1: winget install Gyan.FFmpeg" -ForegroundColor Cyan
    Write-Host "       Option 2: choco install ffmpeg" -ForegroundColor Cyan
    Write-Host "       Option 3: Download from https://ffmpeg.org/download.html" -ForegroundColor Cyan
    Write-Host "       Then add the bin\ folder to your system PATH." -ForegroundColor Yellow
    exit 1
}

# ─── 3. Check Ollama ─────────────────────────────────────────────────────────
function Check-Ollama {
    Write-Step "Checking Ollama"

    if (Test-Command "ollama") {
        Write-Ok "Ollama found."
    } else {
        Write-Warn "Ollama not found."

        # Try winget
        if (Test-Command "winget") {
            Write-Warn "Attempting to install Ollama via winget..."
            try {
                winget install --id Ollama.Ollama -e --accept-source-agreements --accept-package-agreements 2>&1 | Out-Null
                $env:Path = [System.Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path", "User")
            } catch { }
        }

        if (-not (Test-Command "ollama")) {
            Write-Err "Could not install Ollama automatically."
            Write-Host "     Download from: https://ollama.com/download/windows" -ForegroundColor Cyan
            exit 1
        }
        Write-Ok "Ollama installed successfully."
    }

    # Check if Ollama is serving
    Write-Step "Checking Ollama service"
    $ollamaRunning = $false
    try {
        $response = Invoke-WebRequest -Uri "http://localhost:11434/api/tags" -UseBasicParsing -TimeoutSec 3 -ErrorAction SilentlyContinue
        if ($response.StatusCode -eq 200) { $ollamaRunning = $true }
    } catch { }

    if ($ollamaRunning) {
        Write-Ok "Ollama service is already running."
    } else {
        Write-Warn "Ollama service is not running. Starting it..."
        Start-Process "ollama" -ArgumentList "serve" -WindowStyle Hidden
        Start-Sleep -Seconds 3
        try {
            $response = Invoke-WebRequest -Uri "http://localhost:11434/api/tags" -UseBasicParsing -TimeoutSec 5 -ErrorAction SilentlyContinue
            if ($response.StatusCode -eq 200) {
                Write-Ok "Ollama service started."
            } else {
                Write-Warn "Could not verify Ollama service. You may need to start it manually: ollama serve"
            }
        } catch {
            Write-Warn "Could not verify Ollama service. You may need to start it manually: ollama serve"
        }
    }

    # Pull model
    Write-Step "Pulling LLM model: $OllamaModel"
    $modelList = ollama list 2>&1
    if ($modelList -match ($OllamaModel -replace ':.*','')) {
        Write-Ok "Model $OllamaModel is already available."
    } else {
        Write-Warn "Downloading model $OllamaModel (this may take a few minutes)..."
        ollama pull $OllamaModel
        Write-Ok "Model downloaded successfully."
    }
}

# ─── 4. Create virtual environment & install dependencies ────────────────────
function Setup-Venv {
    param($PythonCmd)

    Write-Step "Setting up Python virtual environment"

    if (Test-Path $VenvDir) {
        Write-Ok "Virtual environment already exists at .venv"
    } else {
        if ($script:UsePyLauncher) {
            & py -3 -m venv $VenvDir
        } else {
            & $PythonCmd -m venv $VenvDir
        }
        Write-Ok "Created virtual environment at .venv"
    }

    # Activate (dot-source so the venv stays active in this scope)
    $activateScript = Join-Path $VenvDir "Scripts" "Activate.ps1"
    if (Test-Path $activateScript) {
        . $activateScript
        Write-Ok "Activated virtual environment."
    } else {
        Write-Err "Could not find activation script at $activateScript"
        exit 1
    }

    # Upgrade pip
    python -m pip install --quiet --upgrade pip 2>&1 | Out-Null

    # Install dependencies
    Write-Step "Installing Python dependencies"
    if (Test-Path $ReqFile) {
        pip install --quiet -r $ReqFile
        Write-Ok "All Python packages installed from requirements.txt"
    } else {
        Write-Err "requirements.txt not found!"
        exit 1
    }
}

# ─── 5. Create project directories ───────────────────────────────────────────
function Create-Dirs {
    Write-Step "Creating project directories"
    New-Item -ItemType Directory -Force -Path $InputDir  | Out-Null
    New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null
    Write-Ok "Created input\ and output\ directories."
}

# ─── Summary ──────────────────────────────────────────────────────────────────
function Write-Summary {
    Write-Host ""
    Write-Host "  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━" -ForegroundColor Green
    Write-Host "    ✅  Setup complete!" -ForegroundColor Green
    Write-Host "  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━" -ForegroundColor Green
    Write-Host ""
    Write-Host "  Quick Start:" -ForegroundColor White
    Write-Host ""
    Write-Host "    1. Drop a video file into the input\ folder." -ForegroundColor White
    Write-Host ""
    Write-Host "    2a. Run the CLI pipeline:" -ForegroundColor White
    Write-Host "        .venv\Scripts\activate" -ForegroundColor Cyan
    Write-Host "        python transcribe_and_comment.py" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "    2b. Or start the web UI:" -ForegroundColor White
    Write-Host "        .venv\Scripts\activate" -ForegroundColor Cyan
    Write-Host "        python -m src.app" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "    3. Check results in the output\ folder." -ForegroundColor White
    Write-Host ""
}

# ═══════════════════════════════════════════════════════════════════════════════
# Main
# ═══════════════════════════════════════════════════════════════════════════════
Write-Banner
Write-Host "  OS: Windows $([System.Environment]::OSVersion.Version)" -ForegroundColor White
Write-Host ""

$pythonCmd = Check-Python

if (-not $SkipFFmpeg)  { Check-FFmpeg }
if (-not $SkipOllama)  { Check-Ollama }

Setup-Venv -PythonCmd $pythonCmd
Create-Dirs
Write-Summary
