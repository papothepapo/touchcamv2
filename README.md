# TouchCam

TouchCam is a modernized Python 3 runtime for Project Sistine. It keeps the
original mirror-plus-webcam idea, but wraps it in a small native setup and
settings app instead of the old OpenCV window and Python 2 scripts.

The app uses OpenCV for camera frames, NumPy for the homography math, Tkinter
for a lightweight desktop UI, and PyAutoGUI for opt-in pointer events. It does
not install, remove, or edit Windows camera filters.

## Install on Windows

From PowerShell in this folder:

```powershell
.\Install-TouchCam.ps1
```

Then launch:

```powershell
.\TouchCam.cmd
```

The installer creates a local `.venv`, installs the Python dependencies there,
and creates a launcher in this repo. To also create a desktop shortcut:

```powershell
.\Install-TouchCam.ps1 -DesktopShortcut
```

## Run Without the Launcher

```powershell
.\.venv\Scripts\python.exe -m touchcam
```

Old entrypoints still work after installation:

```powershell
.\.venv\Scripts\python.exe sistine.py
.\.venv\Scripts\python.exe sistine_windows.py
```

## Setup Flow

1. Start the camera.
2. Adjust camera index, resolution, mirror mode, and detection thresholds until
   the preview sees a fingertip clearly.
3. Click Calibrate. A full-screen overlay walks through seven points and saves a
   camera-to-screen transform in `%APPDATA%\TouchCam\calibration.json`.
4. Enable Pointer control only after calibration is ready.

Pointer control is intentionally off by default. Pressing Escape cancels
calibration. PyAutoGUI fail-safe remains enabled, so moving the pointer to a
screen corner can abort PyAutoGUI actions.

## Verification

Non-hardware checks:

```powershell
.\.venv\Scripts\python.exe -m touchcam --self-test
```

The self-test validates the homography math, settings round-trip, and OpenCV
segmentation path. A real mirror and camera angle are still required to verify
touch accuracy.

## Optional Standalone Build

```powershell
.\Build-TouchCam.ps1
```

The standalone app is written to `dist\TouchCam\TouchCam.exe`.

## CI/CD Executable Builds

GitHub Actions now builds executables for all supported desktop platforms:

- `windows-x64`
- `macos-arm64`
- `macos-x64`
- `linux-x64`

Workflow file:

- `.github/workflows/build-executables.yml`

Behavior:

1. On pull requests and pushes to `master`, CI builds and uploads per-platform artifacts.
2. On tags matching `v*` (for example `v0.3.0`), CD builds all artifacts and publishes a GitHub Release with attached archives.
3. You can also run it manually from the Actions tab with `workflow_dispatch`.

## Original Project

Project Sistine was prototyped by Anish Athalye, Kevin Kwok, Guillermo Webster,
and Logan Engstrom. This repo still carries the original MIT license and demo
assets.
