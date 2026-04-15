# TouchCam for Windows

TouchCam is the Windows-friendly Project Sistine runtime.

## Quick Start

```powershell
.\Install-TouchCam.ps1
.\TouchCam.cmd
```

If `python` is not on PATH, pass the explicit Python path:

```powershell
.\Install-TouchCam.ps1 -Python "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
```

## Notes

- The app opens a webcam through OpenCV and does not modify installed camera
  filters or registry entries.
- Calibration is saved under `%APPDATA%\TouchCam`.
- Pointer control is off by default and should only be enabled after
  calibration.
- Use `.\.venv\Scripts\python.exe -m touchcam --self-test` for non-hardware
  verification.
