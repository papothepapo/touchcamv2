from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from .settings import AppSettings, load_settings, save_settings
from .vision import apply_transform, find_transform, segment_image


def run() -> int:
    camera_points = [(0, 0), (100, 0), (0, 100), (100, 100)]
    screen_points = [(10, 20), (210, 20), (10, 220), (210, 220)]
    homography = find_transform(camera_points, screen_points)
    assert apply_transform(50, 50, homography) == (110, 120)

    frame = np.zeros((24, 32, 3), dtype=np.uint8)
    mask = segment_image(frame, AppSettings().vision)
    assert mask.shape == (24, 32)
    assert mask.dtype == np.uint8

    scratch = Path.cwd() / ".touchcam-selftest"
    scratch.mkdir(exist_ok=True)
    path = scratch / "settings.json"
    try:
        settings = AppSettings()
        settings.vision.capture_width = 800
        save_settings(settings, path)
        loaded = load_settings(path)
        assert loaded.vision.capture_width == 800
    finally:
        if path.exists():
            path.unlink()
        try:
            scratch.rmdir()
        except OSError:
            pass

    cv2.ocl.setUseOpenCL(False)
    print("TouchCam self-test passed.")
    return 0
