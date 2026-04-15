from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
import json
import os
from pathlib import Path
from typing import Any, TypeVar


APP_NAME = "TouchCam"
SETTINGS_VERSION = 1


@dataclass(slots=True)
class VisionSettings:
    camera_index: int = 0
    camera_backend: str = "auto"
    capture_width: int = 640
    capture_height: int = 480
    flip_horizontal: bool = True
    finger_color_low: int = 90
    finger_color_high: int = 110
    min_finger_size: int = 4500
    reflection_min_ratio: float = 0.07
    midpoint_skip_zone: float = 0.08
    midpoint_ignore_zone: float = 0.1
    finger_width_location_ratio: float = 0.5
    smoothing: float = 0.45
    show_contours: bool = True
    show_boxes: bool = True
    show_width: bool = False
    mask_preview: bool = False


@dataclass(slots=True)
class AppSettings:
    version: int = SETTINGS_VERSION
    vision: VisionSettings = field(default_factory=VisionSettings)
    pointer_enabled: bool = False
    preview_fps: int = 30
    setup_seconds: float = 1.6
    capture_seconds: float = 2.8
    calibration_file: str = ""


T = TypeVar("T")


def user_data_dir() -> Path:
    if os.name == "nt":
        root = os.environ.get("APPDATA")
        if root:
            return Path(root) / APP_NAME
    return Path.home() / ".config" / "touchcam"


def settings_path() -> Path:
    return user_data_dir() / "settings.json"


def calibration_path(settings: AppSettings | None = None) -> Path:
    if settings and settings.calibration_file:
        return Path(settings.calibration_file).expanduser()
    return user_data_dir() / "calibration.json"


def _merge_dataclass(cls: type[T], data: dict[str, Any]) -> T:
    values: dict[str, Any] = {}
    for item in fields(cls):
        if item.name not in data:
            continue
        current = data[item.name]
        if item.name == "vision":
            if isinstance(current, dict):
                values[item.name] = _merge_dataclass(VisionSettings, current)
        else:
            values[item.name] = current
    return cls(**values)


def load_settings(path: Path | None = None) -> AppSettings:
    path = path or settings_path()
    if not path.exists():
        return AppSettings()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return AppSettings()
    if not isinstance(raw, dict):
        return AppSettings()
    return _merge_dataclass(AppSettings, raw)


def save_settings(settings: AppSettings, path: Path | None = None) -> Path:
    path = path or settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(settings), indent=2), encoding="utf-8")
    return path
