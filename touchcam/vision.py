from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import time
from pathlib import Path
from typing import Iterable

import cv2
import numpy as np

from .settings import VisionSettings


LINE_WIDTH = 2
LINE_HEIGHT = 100
CIRCLE_RADIUS = 6
FINGER_RADIUS = 32
PURPLE = (255, 0, 255)
CYAN = (255, 255, 0)
BLUE = (255, 0, 0)
GREEN = (0, 255, 0)
YELLOW = (0, 0, 255)
RED = (42, 42, 245)
WHITE = (255, 255, 255)


@dataclass(slots=True)
class Detection:
    x: int
    y: int
    is_touch: bool


@dataclass(slots=True)
class ProcessedFrame:
    frame: np.ndarray
    detection: Detection | None
    screen_point: tuple[int, int] | None
    status: str
    elapsed_ms: float


def calibration_points(width: int, height: int) -> list[tuple[int, int]]:
    xs = (0.15, 0.5, 0.85)
    ys = (0.18, 0.55, 0.87)
    points: list[tuple[int, int]] = []
    for y_index, y_frac in enumerate(ys):
        for x_index, x_frac in enumerate(xs):
            if y_index == 0 and x_index != 1:
                continue
            points.append((int(width * x_frac), int(height * y_frac)))
    return points


def segment_image(frame: np.ndarray, settings: VisionSettings) -> np.ndarray:
    lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
    return cv2.inRange(
        lab[:, :, 2],
        int(settings.finger_color_low),
        int(settings.finger_color_high),
    )


def _contours(mask: np.ndarray) -> list[np.ndarray]:
    result = cv2.findContours(mask.copy(), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if len(result) == 2:
        contours, _ = result
    else:
        _, contours, _ = result
    return list(contours)


def _row_center(mask: np.ndarray, row: int) -> float:
    xs = np.flatnonzero(mask[row] == 255)
    if xs.size == 0:
        return mask.shape[1] / 2.0
    return float(xs[0] + (xs[-1] - xs[0]) / 2.0)


def find_touch_point(
    contour: np.ndarray,
    x: int,
    y: int,
    w: int,
    h: int,
    settings: VisionSettings,
) -> tuple[int | None, int | None, int | None, int | None]:
    if w <= 0 or h <= 0:
        return None, None, None, None

    buf = np.zeros((h, w), dtype=np.uint8)
    cv2.drawContours(buf, [contour], -1, 255, 1, offset=(-x, -y))

    top = int(round(h * settings.midpoint_skip_zone))
    bottom = int(round(h * (1 - settings.midpoint_skip_zone)))
    top = max(0, min(h - 1, top))
    bottom = max(top, min(h - 1, bottom))

    rows_rel, xs = np.nonzero(buf[top : bottom + 1] == 255)
    if rows_rel.size == 0:
        return None, None, None, None

    rows = rows_rel + top
    min_x = np.full(h, w, dtype=np.int32)
    max_x = np.full(h, -1, dtype=np.int32)
    np.minimum.at(min_x, rows, xs)
    np.maximum.at(max_x, rows, xs)
    valid_rows = np.flatnonzero(max_x >= min_x)
    if valid_rows.size == 0:
        return None, None, None, None

    widths = max_x[valid_rows] - min_x[valid_rows]
    thin_y = int(valid_rows[int(np.argmin(widths))])
    thin_x = int(min_x[thin_y] + widths.min() / 2.0)

    valid_start = int(round(h * settings.midpoint_ignore_zone))
    valid_stop = int(round(h * (1 - settings.midpoint_ignore_zone)))
    if not (valid_start < thin_y < valid_stop):
        return None, None, None, None

    width_row = int(thin_y + settings.finger_width_location_ratio * (valid_stop - thin_y))
    width_row = max(0, min(h - 1, width_row))
    row_xs = np.flatnonzero(buf[width_row] == 255)
    if row_xs.size == 0:
        return None, None, None, None

    width_left = int(row_xs[0])
    width = int(row_xs[-1] - row_xs[0])
    return thin_x + x, thin_y + y, width_left + x, width


def find_hover_point(
    contour_big: np.ndarray,
    x1: int,
    y1: int,
    w1: int,
    h1: int,
    contour_small: np.ndarray,
    x2: int,
    y2: int,
    w2: int,
    h2: int,
) -> tuple[int, int]:
    buf1 = np.zeros((h1, w1), dtype=np.uint8)
    cv2.drawContours(buf1, [contour_big], -1, 255, 1, offset=(-x1, -y1))
    mid1 = _row_center(buf1, 0)

    buf2 = np.zeros((h2, w2), dtype=np.uint8)
    cv2.drawContours(buf2, [contour_small], -1, 255, 1, offset=(-x2, -y2))
    mid2 = _row_center(buf2, h2 - 1)

    mid_y = (y1 + y2 + h2) / 2.0
    mid_x = (x1 + mid1 + x2 + mid2) / 2.0
    return int(mid_x), int(mid_y)


def detect_touch(
    segmented_image: np.ndarray,
    settings: VisionSettings,
    debug_frame: np.ndarray | None = None,
) -> Detection | None:
    by_area = [(cv2.contourArea(c), c) for c in _contours(segmented_image)]
    by_area = [item for item in by_area if item[0] > 0]
    by_area.sort(key=lambda item: item[0])
    if not by_area:
        return None

    largest_area, largest_contour = by_area[-1]
    if largest_area < settings.min_finger_size:
        return None

    x1, y1, w1, h1 = cv2.boundingRect(largest_contour)
    if len(by_area) >= 2:
        smaller_area, smaller_contour = by_area[-2]
        x2, y2, w2, h2 = cv2.boundingRect(smaller_contour)
        overlaps_x = not (x1 + w1 < x2 or x2 + w2 < x1)
        reflection_above = y2 + h2 < y1
        ratio = smaller_area / largest_area if largest_area else 0.0
        if overlaps_x and reflection_above and ratio >= settings.reflection_min_ratio:
            if debug_frame is not None:
                if settings.show_contours:
                    cv2.drawContours(debug_frame, [largest_contour, smaller_contour], -1, GREEN, LINE_WIDTH)
                if settings.show_boxes:
                    cv2.rectangle(debug_frame, (x1, y1), (x1 + w1, y1 + h1), RED, LINE_WIDTH)
                    cv2.rectangle(debug_frame, (x2, y2), (x2 + w2, y2 + h2), RED, LINE_WIDTH)
            hover_x, hover_y = find_hover_point(
                largest_contour,
                x1,
                y1,
                w1,
                h1,
                smaller_contour,
                x2,
                y2,
                w2,
                h2,
            )
            return Detection(hover_x, hover_y, False)

    touch_x, touch_y, width_loc, width = find_touch_point(largest_contour, x1, y1, w1, h1, settings)
    if touch_x is None or touch_y is None:
        return None

    if debug_frame is not None:
        if settings.show_contours:
            cv2.drawContours(debug_frame, [largest_contour], -1, GREEN, LINE_WIDTH)
        if settings.show_boxes:
            cv2.rectangle(debug_frame, (x1, y1), (x1 + w1, y1 + h1), RED, LINE_WIDTH)
        if settings.show_width and width_loc is not None and width is not None:
            cv2.line(debug_frame, (width_loc, touch_y + LINE_HEIGHT), (width_loc, touch_y - LINE_HEIGHT), BLUE, LINE_WIDTH)
            cv2.line(
                debug_frame,
                (width_loc + width, touch_y + LINE_HEIGHT),
                (width_loc + width, touch_y - LINE_HEIGHT),
                BLUE,
                LINE_WIDTH,
            )
    return Detection(touch_x, touch_y, True)


def find_transform(
    camera_points: Iterable[tuple[float, float]],
    screen_points: Iterable[tuple[float, float]],
) -> np.ndarray:
    camera = np.array(list(camera_points), dtype=np.float32)
    screen = np.array(list(screen_points), dtype=np.float32)
    if len(camera) < 4 or len(screen) < 4:
        raise ValueError("Calibration needs at least four detected points.")
    homography, _ = cv2.findHomography(camera, screen, method=cv2.RANSAC, ransacReprojThreshold=5.0)
    if homography is None:
        raise ValueError("OpenCV could not solve a calibration transform.")
    return homography


def apply_transform(x: float, y: float, homography: np.ndarray) -> tuple[int, int]:
    inp = np.array([[[float(x), float(y)]]], dtype=np.float32)
    res = cv2.perspectiveTransform(inp, homography)
    tx, ty = res[0, 0]
    return int(round(tx)), int(round(ty))


def save_calibration(path: Path, homography: np.ndarray, samples: list[list[tuple[int, int]]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "homography": homography.tolist(),
        "samples": samples,
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def load_calibration(path: Path) -> np.ndarray | None:
    if not path.exists():
        return None
    raw = json.loads(path.read_text(encoding="utf-8"))
    homography = raw.get("homography")
    if not isinstance(homography, list):
        return None
    matrix = np.array(homography, dtype=np.float64)
    if matrix.shape != (3, 3):
        return None
    return matrix


def solve_calibration(
    samples: list[list[tuple[int, int]]],
    points: list[tuple[int, int]],
) -> np.ndarray:
    camera_points: list[tuple[int, int]] = []
    screen_points: list[tuple[int, int]] = []
    for point_samples, screen_point in zip(samples, points):
        for sample in point_samples:
            camera_points.append(sample)
            screen_points.append(screen_point)
    return find_transform(camera_points, screen_points)


class TouchProcessor:
    def __init__(self, settings: VisionSettings) -> None:
        self.settings = settings
        self.homography: np.ndarray | None = None
        self._last_screen_point: tuple[int, int] | None = None
        self._mouse_is_down = False

    @property
    def calibrated(self) -> bool:
        return self.homography is not None

    def load_calibration(self, path: Path) -> bool:
        matrix = load_calibration(path)
        self.homography = matrix
        self._last_screen_point = None
        return matrix is not None

    def set_calibration(self, homography: np.ndarray) -> None:
        self.homography = homography
        self._last_screen_point = None

    def release_pointer(self, pointer: object | None) -> None:
        if self._mouse_is_down and pointer is not None:
            pointer.release()
        self._mouse_is_down = False

    def reset_tracking_state(self, pointer: object | None = None) -> None:
        self.release_pointer(pointer)
        self._last_screen_point = None

    def inspect(self, frame: np.ndarray) -> tuple[np.ndarray, Detection | None, str]:
        if self.settings.flip_horizontal:
            frame = cv2.flip(frame, 1)

        segmented = segment_image(frame, self.settings)
        if self.settings.mask_preview:
            draw_frame = cv2.cvtColor(segmented, cv2.COLOR_GRAY2BGR)
        else:
            draw_frame = frame.copy()

        detection = detect_touch(segmented, self.settings, draw_frame)
        status = "Waiting for finger"
        if detection is not None:
            cv2.circle(draw_frame, (detection.x, detection.y), CIRCLE_RADIUS, PURPLE, -1)
            status = "Touch" if detection.is_touch else "Hover"
        return draw_frame, detection, status

    def process(
        self,
        frame: np.ndarray,
        pointer_enabled: bool = False,
        pointer: object | None = None,
    ) -> ProcessedFrame:
        started = time.perf_counter()
        draw_frame, detection, status = self.inspect(frame)
        screen_point: tuple[int, int] | None = None

        if detection is not None and self.homography is not None:
            sx, sy = apply_transform(detection.x, detection.y, self.homography)
            if self._last_screen_point is not None:
                weight = float(self.settings.smoothing)
                sx = int(sx * weight + self._last_screen_point[0] * (1.0 - weight))
                sy = int(sy * weight + self._last_screen_point[1] * (1.0 - weight))
            self._last_screen_point = (sx, sy)
            screen_point = (sx, sy)
            cv2.circle(draw_frame, (detection.x, detection.y), FINGER_RADIUS, CYAN, 2)

            if pointer_enabled and pointer is not None:
                pointer.move_to(sx, sy)
                if detection.is_touch:
                    pointer.mouse_down(sx, sy)
                    self._mouse_is_down = True
                elif self._mouse_is_down:
                    pointer.mouse_up(sx, sy)
                    self._mouse_is_down = False
        else:
            self._last_screen_point = None
            if self._mouse_is_down and pointer_enabled and pointer is not None:
                pointer.release()
                self._mouse_is_down = False

        if not pointer_enabled and self._mouse_is_down and pointer is not None:
            pointer.release()
            self._mouse_is_down = False

        elapsed_ms = (time.perf_counter() - started) * 1000.0
        return ProcessedFrame(draw_frame, detection, screen_point, status, elapsed_ms)
