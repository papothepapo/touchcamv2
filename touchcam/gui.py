from __future__ import annotations

import time
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

import cv2
from PIL import Image, ImageTk

from .camera import CameraStream
from .pointer import PointerController
from .settings import AppSettings, calibration_path, load_settings, save_settings
from .vision import TouchProcessor, calibration_points, save_calibration, solve_calibration


BG = "#f5f5f7"
PANEL = "#ffffff"
TEXT = "#1d1d1f"
MUTED = "#6e6e73"
BLUE = "#0071e3"
GREEN = "#34c759"
RED = "#ff3b30"
BORDER = "#d2d2d7"


class TouchCamApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.settings = load_settings()
        self.processor = TouchProcessor(self.settings.vision)
        self.camera = CameraStream()
        self.pointer: PointerController | None = None
        self.preview_image: ImageTk.PhotoImage | None = None
        self._last_frame_time = time.perf_counter()

        self._init_pointer()
        self._load_calibration()
        self._build_window()
        self._build_controls()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.after(100, self._preview_tick)

    def _init_pointer(self) -> None:
        try:
            self.pointer = PointerController()
        except Exception:
            self.pointer = None

    def _load_calibration(self) -> None:
        try:
            loaded = self.processor.load_calibration(calibration_path(self.settings))
        except Exception:
            loaded = False
        self._calibration_loaded = loaded

    def _build_window(self) -> None:
        self.title("TouchCam")
        self.geometry("1120x720")
        self.minsize(980, 640)
        self.configure(bg=BG)

        style = ttk.Style(self)
        try:
            style.theme_use("vista")
        except tk.TclError:
            pass
        style.configure("TFrame", background=BG)
        style.configure("Panel.TFrame", background=PANEL)
        style.configure("TLabel", background=BG, foreground=TEXT, font=("Segoe UI", 10))
        style.configure("Muted.TLabel", background=BG, foreground=MUTED, font=("Segoe UI", 9))
        style.configure("Panel.TLabel", background=PANEL, foreground=TEXT, font=("Segoe UI", 10))
        style.configure("Title.TLabel", background=BG, foreground=TEXT, font=("Segoe UI Semibold", 24))
        style.configure("Subtitle.TLabel", background=BG, foreground=MUTED, font=("Segoe UI", 10))
        style.configure("Accent.TButton", font=("Segoe UI Semibold", 10), padding=(14, 8))
        style.configure("Soft.TButton", font=("Segoe UI", 10), padding=(12, 8))
        style.configure("TCheckbutton", background=PANEL, foreground=TEXT, font=("Segoe UI", 10))

        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        self.sidebar = tk.Frame(self, bg=PANEL, width=240, highlightbackground=BORDER, highlightthickness=1)
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)

        self.main = tk.Frame(self, bg=BG)
        self.main.grid(row=0, column=1, sticky="nsew", padx=24, pady=22)
        self.main.columnconfigure(0, weight=1)
        self.main.rowconfigure(1, weight=1)

    def _build_controls(self) -> None:
        self.camera_index = tk.IntVar(value=self.settings.vision.camera_index)
        self.backend = tk.StringVar(value=self.settings.vision.camera_backend)
        self.capture_width = tk.IntVar(value=self.settings.vision.capture_width)
        self.capture_height = tk.IntVar(value=self.settings.vision.capture_height)
        self.flip_horizontal = tk.BooleanVar(value=self.settings.vision.flip_horizontal)
        self.low = tk.IntVar(value=self.settings.vision.finger_color_low)
        self.high = tk.IntVar(value=self.settings.vision.finger_color_high)
        self.min_size = tk.IntVar(value=self.settings.vision.min_finger_size)
        self.reflection = tk.DoubleVar(value=self.settings.vision.reflection_min_ratio)
        self.smoothing = tk.DoubleVar(value=self.settings.vision.smoothing)
        self.mask_preview = tk.BooleanVar(value=self.settings.vision.mask_preview)
        self.show_contours = tk.BooleanVar(value=self.settings.vision.show_contours)
        self.show_boxes = tk.BooleanVar(value=self.settings.vision.show_boxes)
        self.show_width = tk.BooleanVar(value=self.settings.vision.show_width)
        self.pointer_enabled = tk.BooleanVar(value=self.settings.pointer_enabled)
        self.status = tk.StringVar(value="Ready")
        self.metric = tk.StringVar(value="No camera")

        self._build_sidebar()
        self._build_header()
        self._build_body()
        self._refresh_calibration_badge()

    def _build_sidebar(self) -> None:
        tk.Label(
            self.sidebar,
            text="TouchCam",
            bg=PANEL,
            fg=TEXT,
            font=("Segoe UI Semibold", 24),
            anchor="w",
        ).pack(fill="x", padx=22, pady=(28, 2))
        tk.Label(
            self.sidebar,
            text="Project Sistine, modernized",
            bg=PANEL,
            fg=MUTED,
            font=("Segoe UI", 10),
            anchor="w",
        ).pack(fill="x", padx=22, pady=(0, 22))

        self.calibration_badge = tk.Label(
            self.sidebar,
            text="Calibration: missing",
            bg="#fff2f2",
            fg=RED,
            font=("Segoe UI Semibold", 10),
            anchor="w",
            padx=12,
            pady=9,
        )
        self.calibration_badge.pack(fill="x", padx=18, pady=(0, 14))

        self.pointer_toggle = ttk.Checkbutton(
            self.sidebar,
            text="Pointer control",
            variable=self.pointer_enabled,
            command=self._toggle_pointer,
        )
        self.pointer_toggle.pack(fill="x", padx=22, pady=(4, 8))

        ttk.Button(self.sidebar, text="Start Camera", style="Accent.TButton", command=self.start_camera).pack(
            fill="x", padx=18, pady=(18, 8)
        )
        ttk.Button(self.sidebar, text="Stop", style="Soft.TButton", command=self.stop_camera).pack(
            fill="x", padx=18, pady=8
        )
        ttk.Button(self.sidebar, text="Calibrate", style="Soft.TButton", command=self.start_calibration).pack(
            fill="x", padx=18, pady=8
        )
        ttk.Button(self.sidebar, text="Save Settings", style="Soft.TButton", command=self.save).pack(
            fill="x", padx=18, pady=8
        )

        tk.Label(
            self.sidebar,
            textvariable=self.status,
            bg=PANEL,
            fg=MUTED,
            font=("Segoe UI", 9),
            wraplength=190,
            justify="left",
            anchor="sw",
        ).pack(side="bottom", fill="x", padx=22, pady=24)

    def _build_header(self) -> None:
        header = tk.Frame(self.main, bg=BG)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 18))
        header.columnconfigure(0, weight=1)
        ttk.Label(header, text="Setup and Settings", style="Title.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(
            header,
            text="Native camera tracking with local calibration and opt-in pointer control.",
            style="Subtitle.TLabel",
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))
        ttk.Label(header, textvariable=self.metric, style="Subtitle.TLabel").grid(row=0, column=1, sticky="e")

    def _build_body(self) -> None:
        body = tk.Frame(self.main, bg=BG)
        body.grid(row=1, column=0, sticky="nsew")
        body.columnconfigure(0, weight=5)
        body.columnconfigure(1, weight=3)
        body.rowconfigure(0, weight=1)

        preview_panel = tk.Frame(body, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        preview_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 18))
        preview_panel.columnconfigure(0, weight=1)
        preview_panel.rowconfigure(1, weight=1)

        tk.Label(
            preview_panel,
            text="Camera Preview",
            bg=PANEL,
            fg=TEXT,
            font=("Segoe UI Semibold", 14),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 8))

        self.preview = tk.Canvas(preview_panel, bg="#111114", highlightthickness=0)
        self.preview.grid(row=1, column=0, sticky="nsew", padx=18, pady=(0, 18))
        self.preview.create_text(320, 180, text="Camera preview", fill="#f5f5f7", font=("Segoe UI", 18))

        settings_panel = tk.Frame(body, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        settings_panel.grid(row=0, column=1, sticky="nsew")
        settings_panel.columnconfigure(1, weight=1)

        tk.Label(
            settings_panel,
            text="Capture",
            bg=PANEL,
            fg=TEXT,
            font=("Segoe UI Semibold", 14),
            anchor="w",
        ).grid(row=0, column=0, columnspan=2, sticky="ew", padx=18, pady=(16, 10))

        row = 1
        row = self._entry(settings_panel, row, "Camera", self.camera_index)
        row = self._combo(settings_panel, row, "Backend", self.backend, ("auto", "directshow", "msmf", "any"))
        row = self._entry(settings_panel, row, "Width", self.capture_width)
        row = self._entry(settings_panel, row, "Height", self.capture_height)
        row = self._check(settings_panel, row, "Mirror camera", self.flip_horizontal)

        tk.Label(
            settings_panel,
            text="Detection",
            bg=PANEL,
            fg=TEXT,
            font=("Segoe UI Semibold", 14),
            anchor="w",
        ).grid(row=row, column=0, columnspan=2, sticky="ew", padx=18, pady=(18, 10))
        row += 1
        row = self._scale(settings_panel, row, "Skin low", self.low, 0, 255, 1)
        row = self._scale(settings_panel, row, "Skin high", self.high, 0, 255, 1)
        row = self._scale(settings_panel, row, "Min area", self.min_size, 500, 20000, 100)
        row = self._scale(settings_panel, row, "Reflection", self.reflection, 0.01, 0.5, 0.01)
        row = self._scale(settings_panel, row, "Smoothing", self.smoothing, 0.05, 0.95, 0.01)
        row = self._check(settings_panel, row, "Mask preview", self.mask_preview)
        row = self._check(settings_panel, row, "Contours", self.show_contours)
        row = self._check(settings_panel, row, "Boxes", self.show_boxes)
        row = self._check(settings_panel, row, "Width guide", self.show_width)

    def _label(self, parent: tk.Widget, row: int, text: str) -> None:
        tk.Label(parent, text=text, bg=PANEL, fg=MUTED, font=("Segoe UI", 9), anchor="w").grid(
            row=row, column=0, sticky="w", padx=(18, 10), pady=5
        )

    def _entry(self, parent: tk.Widget, row: int, label: str, variable: tk.Variable) -> int:
        self._label(parent, row, label)
        ttk.Entry(parent, textvariable=variable, width=10).grid(row=row, column=1, sticky="ew", padx=(0, 18), pady=5)
        return row + 1

    def _combo(self, parent: tk.Widget, row: int, label: str, variable: tk.StringVar, values: tuple[str, ...]) -> int:
        self._label(parent, row, label)
        ttk.Combobox(parent, textvariable=variable, values=values, state="readonly").grid(
            row=row, column=1, sticky="ew", padx=(0, 18), pady=5
        )
        return row + 1

    def _check(self, parent: tk.Widget, row: int, label: str, variable: tk.BooleanVar) -> int:
        ttk.Checkbutton(parent, text=label, variable=variable, command=self._apply_controls).grid(
            row=row, column=0, columnspan=2, sticky="w", padx=18, pady=4
        )
        return row + 1

    def _scale(
        self,
        parent: tk.Widget,
        row: int,
        label: str,
        variable: tk.Variable,
        from_: float,
        to: float,
        resolution: float,
    ) -> int:
        self._label(parent, row, label)
        frame = tk.Frame(parent, bg=PANEL)
        frame.grid(row=row, column=1, sticky="ew", padx=(0, 18), pady=3)
        frame.columnconfigure(0, weight=1)
        scale = ttk.Scale(frame, variable=variable, from_=from_, to=to, command=lambda _value: self._apply_controls())
        scale.grid(row=0, column=0, sticky="ew")
        value_label = tk.Label(frame, textvariable=variable, bg=PANEL, fg=MUTED, font=("Segoe UI", 9), width=7)
        value_label.grid(row=0, column=1, padx=(8, 0))
        return row + 1

    def _apply_controls(self) -> None:
        try:
            low = int(self.low.get())
            high = int(self.high.get())
            if low >= high:
                high = min(255, low + 1)
                self.high.set(high)
            self.settings.vision.camera_index = int(self.camera_index.get())
            self.settings.vision.camera_backend = self.backend.get()
            self.settings.vision.capture_width = max(160, int(self.capture_width.get()))
            self.settings.vision.capture_height = max(120, int(self.capture_height.get()))
            self.settings.vision.flip_horizontal = bool(self.flip_horizontal.get())
            self.settings.vision.finger_color_low = low
            self.settings.vision.finger_color_high = high
            self.settings.vision.min_finger_size = max(100, int(float(self.min_size.get())))
            self.settings.vision.reflection_min_ratio = float(self.reflection.get())
            self.settings.vision.smoothing = float(self.smoothing.get())
            self.settings.vision.mask_preview = bool(self.mask_preview.get())
            self.settings.vision.show_contours = bool(self.show_contours.get())
            self.settings.vision.show_boxes = bool(self.show_boxes.get())
            self.settings.vision.show_width = bool(self.show_width.get())
            self.settings.pointer_enabled = bool(self.pointer_enabled.get())
        except (tk.TclError, ValueError):
            return

    def _refresh_calibration_badge(self) -> None:
        if self.processor.calibrated:
            self.calibration_badge.configure(text="Calibration: ready", bg="#effaf3", fg="#248a3d")
        else:
            self.calibration_badge.configure(text="Calibration: missing", bg="#fff2f2", fg=RED)

    def _set_status(self, text: str) -> None:
        self.status.set(text)

    def start_camera(self) -> None:
        self._apply_controls()
        if self.camera.start(self.settings.vision):
            self._set_status(f"Camera {self.settings.vision.camera_index} is running.")
        else:
            self._set_status(self.camera.error)
            messagebox.showerror("TouchCam", self.camera.error)

    def stop_camera(self) -> None:
        self.processor.release_pointer(self.pointer)
        self.camera.stop()
        self.metric.set("No camera")
        self._set_status("Camera stopped.")

    def _toggle_pointer(self) -> None:
        if self.pointer_enabled.get() and self.pointer is None:
            self.pointer_enabled.set(False)
            messagebox.showerror("TouchCam", "PyAutoGUI is not available, so pointer control cannot start.")
            return
        if self.pointer_enabled.get() and not self.processor.calibrated:
            self.pointer_enabled.set(False)
            messagebox.showinfo("TouchCam", "Calibrate first, then enable pointer control.")
            return
        self._apply_controls()
        if not self.pointer_enabled.get():
            self.processor.release_pointer(self.pointer)
        self.save(silent=True)

    def start_calibration(self) -> None:
        self.pointer_enabled.set(False)
        self.processor.release_pointer(self.pointer)
        if not self.camera.running:
            self.start_camera()
        if not self.camera.running:
            return
        self._apply_controls()
        CalibrationOverlay(self, self._finish_calibration)

    def _finish_calibration(self, homography, samples: list[list[tuple[int, int]]]) -> None:
        self.processor.set_calibration(homography)
        save_calibration(calibration_path(self.settings), homography, samples)
        self._refresh_calibration_badge()
        self._set_status("Calibration saved.")
        self.save(silent=True)

    def save(self, silent: bool = False) -> None:
        self._apply_controls()
        path = save_settings(self.settings)
        if not silent:
            self._set_status(f"Settings saved to {path}.")

    def _preview_tick(self) -> None:
        if self.camera.running:
            frame = self.camera.latest()
            if frame is not None:
                self._apply_controls()
                if self.pointer_enabled.get() and not self.processor.calibrated:
                    self.pointer_enabled.set(False)
                processed = self.processor.process(frame, self.pointer_enabled.get(), self.pointer)
                self._show_frame(processed.frame)
                now = time.perf_counter()
                fps = 1.0 / max(now - self._last_frame_time, 0.001)
                self._last_frame_time = now
                point = ""
                if processed.screen_point is not None:
                    point = f"  {processed.screen_point[0]}, {processed.screen_point[1]}"
                self.metric.set(f"{processed.status}{point}  {fps:0.0f} fps  {processed.elapsed_ms:0.1f} ms")
        delay = max(15, int(1000 / max(1, self.settings.preview_fps)))
        self.after(delay, self._preview_tick)

    def _show_frame(self, frame) -> None:
        width = max(1, self.preview.winfo_width())
        height = max(1, self.preview.winfo_height())
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        image = Image.fromarray(rgb)
        image.thumbnail((width, height), Image.Resampling.LANCZOS)
        self.preview_image = ImageTk.PhotoImage(image)
        self.preview.delete("all")
        x = (width - image.width) // 2
        y = (height - image.height) // 2
        self.preview.create_image(x, y, image=self.preview_image, anchor="nw")

    def _close(self) -> None:
        self.save(silent=True)
        self.processor.release_pointer(self.pointer)
        self.camera.stop()
        self.destroy()


class CalibrationOverlay:
    def __init__(
        self,
        app: TouchCamApp,
        on_complete: Callable[[object, list[list[tuple[int, int]]]], None],
    ) -> None:
        self.app = app
        self.on_complete = on_complete
        self.top = tk.Toplevel(app)
        self.top.title("TouchCam Calibration")
        self.top.configure(bg=BG)
        self.top.attributes("-fullscreen", True)
        self.top.attributes("-topmost", True)
        self.top.bind("<Escape>", lambda _event: self.cancel())

        self.canvas = tk.Canvas(self.top, bg=BG, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.top.update_idletasks()
        self.width = self.top.winfo_screenwidth()
        self.height = self.top.winfo_screenheight()
        self.points = calibration_points(self.width, self.height)
        self.samples: list[list[tuple[int, int]]] = [[] for _ in self.points]
        self.index = 0
        self.started = time.perf_counter()
        self.message = "Move your finger to the dot"
        self.cancelled = False
        self._tick()

    def cancel(self) -> None:
        self.cancelled = True
        self.top.destroy()
        self.app._set_status("Calibration cancelled.")

    def _tick(self) -> None:
        if self.cancelled:
            return
        if self.index >= len(self.points):
            self._complete()
            return

        elapsed = time.perf_counter() - self.started
        setup = float(self.app.settings.setup_seconds)
        capture = float(self.app.settings.capture_seconds)
        capturing = elapsed >= setup

        frame = self.app.camera.latest()
        if frame is not None:
            processed = self.app.processor.process(frame, pointer_enabled=False, pointer=None)
            if capturing and processed.detection is not None:
                self.samples[self.index].append((processed.detection.x, processed.detection.y))

        self._draw(capturing, elapsed, setup + capture)

        if elapsed >= setup + capture:
            if self.samples[self.index]:
                self.index += 1
                self.started = time.perf_counter()
                self.message = "Move your finger to the dot"
            else:
                self.started = time.perf_counter()
                self.message = "No finger detected. Try this point again."

        self.top.after(25, self._tick)

    def _draw(self, capturing: bool, elapsed: float, total: float) -> None:
        self.canvas.delete("all")
        x, y = self.points[self.index]
        dot_color = RED if capturing else GREEN
        radius = 24 if capturing else 20
        progress = min(1.0, elapsed / max(total, 0.001))

        self.canvas.create_text(
            self.width // 2,
            72,
            text="TouchCam Calibration",
            fill=TEXT,
            font=("Segoe UI Semibold", 28),
        )
        self.canvas.create_text(
            self.width // 2,
            112,
            text=self.message if not capturing else "Hold steady",
            fill=MUTED,
            font=("Segoe UI", 16),
        )
        self.canvas.create_oval(x - radius, y - radius, x + radius, y + radius, fill=dot_color, outline="")
        self.canvas.create_oval(x - 6, y - 6, x + 6, y + 6, fill=PANEL, outline="")
        bar_width = int(self.width * 0.38)
        bar_x = (self.width - bar_width) // 2
        bar_y = self.height - 84
        self.canvas.create_rectangle(bar_x, bar_y, bar_x + bar_width, bar_y + 6, fill="#e5e5ea", outline="")
        self.canvas.create_rectangle(bar_x, bar_y, bar_x + int(bar_width * progress), bar_y + 6, fill=BLUE, outline="")
        self.canvas.create_text(
            self.width // 2,
            self.height - 48,
            text=f"Point {self.index + 1} of {len(self.points)}    Esc cancels",
            fill=MUTED,
            font=("Segoe UI", 11),
        )

    def _complete(self) -> None:
        try:
            homography = solve_calibration(self.samples, self.points)
        except Exception as exc:
            self.top.destroy()
            messagebox.showerror("TouchCam", f"Calibration could not be solved: {exc}")
            self.app._set_status("Calibration failed.")
            return
        self.top.destroy()
        self.on_complete(homography, self.samples)


def main() -> None:
    app = TouchCamApp()
    app.mainloop()
