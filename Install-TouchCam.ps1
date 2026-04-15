param(
    [string]$Python = "",
    [switch]$DesktopShortcut
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Venv = Join-Path $Root ".venv"
$Launcher = Join-Path $Root "TouchCam.cmd"
$TempRoot = Join-Path $Root ".tmp"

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

function Resolve-Python {
    param([string]$Requested)

    if ($Requested) {
        return $Requested
    }

    $candidates = @(
        "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
        "$env:ProgramFiles\Python312\python.exe",
        "python"
    )

    foreach ($candidate in $candidates) {
        try {
            $version = & $candidate --version 2>$null
            if ($LASTEXITCODE -eq 0 -and $version -match "Python 3") {
                return $candidate
            }
        } catch {
        }
    }

    throw "Python 3 was not found. Install Python 3.12 or pass -Python C:\Path\To\python.exe."
}

$PythonExe = Resolve-Python $Python
Write-Host "Using Python: $PythonExe"

New-Item -ItemType Directory -Path $TempRoot -Force | Out-Null
$env:TEMP = $TempRoot
$env:TMP = $TempRoot
$env:PIP_CACHE_DIR = Join-Path $TempRoot "pip-cache"
$env:PIP_DISABLE_PIP_VERSION_CHECK = "1"

if (!(Test-Path $Venv)) {
    Invoke-Checked { & $PythonExe -m venv $Venv }
}

$VenvPython = Join-Path $Venv "Scripts\python.exe"
$VenvPythonW = Join-Path $Venv "Scripts\pythonw.exe"

Invoke-Checked { & $VenvPython -m ensurepip --upgrade --default-pip }
Invoke-Checked { & $VenvPython -m pip install --upgrade pip }
Invoke-Checked { & $VenvPython -m pip install -e $Root }

$LauncherText = @"
@echo off
set SCRIPT_DIR=%~dp0
"%SCRIPT_DIR%\.venv\Scripts\pythonw.exe" -m touchcam %*
"@
Set-Content -Path $Launcher -Value $LauncherText -Encoding ASCII

if ($DesktopShortcut) {
    $ShortcutPath = Join-Path ([Environment]::GetFolderPath("Desktop")) "TouchCam.lnk"
    $Shell = New-Object -ComObject WScript.Shell
    $Shortcut = $Shell.CreateShortcut($ShortcutPath)
    $Shortcut.TargetPath = $VenvPythonW
    $Shortcut.Arguments = "-m touchcam"
    $Shortcut.WorkingDirectory = $Root
    $Shortcut.Description = "TouchCam"
    $Shortcut.Save()
    Write-Host "Desktop shortcut created: $ShortcutPath"
}

Remove-Item -LiteralPath $TempRoot -Recurse -Force -ErrorAction SilentlyContinue

Write-Host "TouchCam installed."
Write-Host "Launch with: $Launcher"
