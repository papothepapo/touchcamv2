from __future__ import annotations

import platform
import threading
import time

import cv2
import numpy as np

from .settings import VisionSettings


class CameraStream:
    def __init__(self) -> None:
        self._capture: cv2.VideoCapture | None = None
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._latest: np.ndarray | None = None
        self._running = threading.Event()
        self.error: str = ""

    @property
    def running(self) -> bool:
        return self._running.is_set()

    def start(self, settings: VisionSettings) -> bool:
        self.stop()
        backend = self._backend(settings.camera_backend)
        capture = cv2.VideoCapture(int(settings.camera_index), backend)
        if not capture.isOpened() and backend != cv2.CAP_ANY:
            capture.release()
            capture = cv2.VideoCapture(int(settings.camera_index), cv2.CAP_ANY)
        if not capture.isOpened():
            self.error = f"Camera {settings.camera_index} could not be opened."
            return False

        capture.set(cv2.CAP_PROP_FRAME_WIDTH, int(settings.capture_width))
        capture.set(cv2.CAP_PROP_FRAME_HEIGHT, int(settings.capture_height))
        capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        self._capture = capture
        self._running.set()
        self.error = ""
        self._thread = threading.Thread(target=self._read_loop, name="TouchCamCamera", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._running.clear()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None
        if self._capture is not None:
            self._capture.release()
        self._capture = None
        with self._lock:
            self._latest = None

    def latest(self) -> np.ndarray | None:
        with self._lock:
            if self._latest is None:
                return None
            return self._latest.copy()

    def _read_loop(self) -> None:
        while self._running.is_set() and self._capture is not None:
            ok, frame = self._capture.read()
            if ok and frame is not None:
                with self._lock:
                    self._latest = frame
            else:
                time.sleep(0.03)

    @staticmethod
    def _backend(name: str) -> int:
        normalized = (name or "auto").lower()
        if normalized == "auto":
            if platform.system() == "Windows":
                return cv2.CAP_DSHOW
            return cv2.CAP_ANY
        if normalized == "directshow":
            return cv2.CAP_DSHOW
        if normalized == "msmf":
            return cv2.CAP_MSMF
        return cv2.CAP_ANY
