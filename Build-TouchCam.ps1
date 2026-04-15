param(
    [string]$Python = ""
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Venv = Join-Path $Root ".venv"
$Installer = Join-Path $Root "Install-TouchCam.ps1"
$TempRoot = Join-Path $Root ".tmp-build"

function Invoke-Checked {
    param(
        [Parameter(Mandatory = $true)]
        [scriptblock]$Command
    )

    & $Command
    if ($LASTEXITCODE -ne 0) {
        throw "Command failed with exit code $LASTEXITCODE"
    }
}

& $Installer -Python $Python

New-Item -ItemType Directory -Path $TempRoot -Force | Out-Null
$env:TEMP = $TempRoot
$env:TMP = $TempRoot
$env:PIP_CACHE_DIR = Join-Path $TempRoot "pip-cache"
$env:PIP_DISABLE_PIP_VERSION_CHECK = "1"

$VenvPython = Join-Path $Venv "Scripts\python.exe"
Invoke-Checked { & $VenvPython -m pip install -r (Join-Path $Root "requirements-build.txt") }
Invoke-Checked { & $VenvPython -m PyInstaller --noconfirm --windowed --name TouchCam --collect-all pyautogui --collect-all cv2 (Join-Path $Root "touchcam_launcher.py") }

Remove-Item -LiteralPath $TempRoot -Recurse -Force -ErrorAction SilentlyContinue

Write-Host "Build complete: $(Join-Path $Root 'dist\TouchCam\TouchCam.exe')"
