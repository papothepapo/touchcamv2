from __future__ import annotations

import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox, ttk
from typing import Callable

import cv2
from PIL import Image, ImageTk

from .camera import CameraStream
from .pointer import PointerController
from .settings import calibration_path, load_settings, save_settings
from .vision import TouchProcessor, calibration_points, save_calibration, solve_calibration


WINDOW_BG = "#eef2f7"
RAIL_BG = "#f7f8fb"
SURFACE = "#ffffff"
SURFACE_ALT = "#f8fafc"
STAGE_BG = "#0d1117"
TEXT = "#101114"
MUTED = "#69707d"
FAINT = "#8f96a3"
ACCENT = "#0a84ff"
ACCENT_SOFT = "#e8f2ff"
SUCCESS = "#2fb36d"
SUCCESS_SOFT = "#ebfbf3"
WARNING = "#ff9f0a"
WARNING_SOFT = "#fff4e5"
DANGER = "#ff453a"
DANGER_SOFT = "#fff1f0"
BORDER = "#d9e0e8"


class TouchCamApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.settings = load_settings()
        self.processor = TouchProcessor(self.settings.vision)
        self.camera = CameraStream()
        self.pointer: PointerController | None = None
        self.preview_image: ImageTk.PhotoImage | None = None
        self.preview_placeholder: tuple[str, str] | None = None
        self._preview_after: str | None = None
        self._last_frame_time = time.perf_counter()

        self._init_pointer()
        self._build_window()
        self._create_variables()
        self._load_calibration()
        self._build_layout()
        self._sync_settings_from_controls(normalize=True)
        self._refresh_badges("Idle", None)
        self._render_preview_placeholder("Camera offline", "Start the camera to open a live preview.")
        self.protocol("WM_DELETE_WINDOW", self._close)
        self._schedule_preview()

    def _init_pointer(self) -> None:
        try:
            self.pointer = PointerController()
        except Exception:
            self.pointer = None

    def _pick_font(self, *choices: str) -> str:
        available = set(tkfont.families(self))
        for choice in choices:
            if choice in available:
                return choice
        return "TkDefaultFont"

    def _build_window(self) -> None:
        self.title("TouchCam")
        self.geometry("1320x840")
        self.minsize(1120, 720)
        self.configure(bg=WINDOW_BG)

        self.display_family = self._pick_font("SF Pro Display", "Segoe UI Variable Display", "Segoe UI", "Helvetica Neue")
        self.body_family = self._pick_font("SF Pro Text", "Segoe UI Variable Text", "Segoe UI", "Helvetica Neue")
        self.mono_family = self._pick_font("SF Mono", "Cascadia Mono", "Consolas", "Courier New")

        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure(
            "Primary.TButton",
            font=(self.body_family, 10, "bold"),
            padding=(16, 11),
            foreground=SURFACE,
            background=ACCENT,
            borderwidth=0,
        )
        style.map(
            "Primary.TButton",
            background=[("active", "#0070da"), ("pressed", "#005ec2"), ("disabled", "#9fc9f7")],
            foreground=[("disabled", "#eef5ff")],
        )
        style.configure(
            "Secondary.TButton",
            font=(self.body_family, 10),
            padding=(14, 10),
            foreground=TEXT,
            background=SURFACE,
            borderwidth=1,
            relief="solid",
        )
        style.map(
            "Secondary.TButton",
            background=[("active", "#f4f6f9"), ("pressed", "#edf1f5")],
        )
        style.configure(
            "Quiet.TButton",
            font=(self.body_family, 10),
            padding=(10, 8),
            foreground=MUTED,
            background=RAIL_BG,
            borderwidth=0,
        )
        style.map("Quiet.TButton", background=[("active", "#eef2f6")])
        style.configure("Clean.TEntry", padding=8, fieldbackground=SURFACE, bordercolor=BORDER)
        style.configure("Clean.TCombobox", padding=6)
        style.configure("Flat.Horizontal.TScale", background=SURFACE)

    def _create_variables(self) -> None:
        vision = self.settings.vision
        self.camera_index = tk.StringVar(value=str(vision.camera_index))
        self.backend = tk.StringVar(value=vision.camera_backend)
        self.capture_width = tk.StringVar(value=str(vision.capture_width))
        self.capture_height = tk.StringVar(value=str(vision.capture_height))
        self.flip_horizontal = tk.BooleanVar(value=vision.flip_horizontal)
        self.low = tk.DoubleVar(value=float(vision.finger_color_low))
        self.high = tk.DoubleVar(value=float(vision.finger_color_high))
        self.min_size = tk.DoubleVar(value=float(vision.min_finger_size))
        self.reflection = tk.DoubleVar(value=float(vision.reflection_min_ratio))
        self.smoothing = tk.DoubleVar(value=float(vision.smoothing))
        self.mask_preview = tk.BooleanVar(value=vision.mask_preview)
        self.show_contours = tk.BooleanVar(value=vision.show_contours)
        self.show_boxes = tk.BooleanVar(value=vision.show_boxes)
        self.show_width = tk.BooleanVar(value=vision.show_width)
        self.pointer_enabled = tk.BooleanVar(value=self.settings.pointer_enabled)

        self.low_text = tk.StringVar()
        self.high_text = tk.StringVar()
        self.min_size_text = tk.StringVar()
        self.reflection_text = tk.StringVar()
        self.smoothing_text = tk.StringVar()

        self.status_text = tk.StringVar(value="Everything stays local. Calibrate once, then tune until the fingertip is clean.")
        self.metrics_text = tk.StringVar(value="No signal")
        self.capture_note = tk.StringVar(value="Restart the camera after backend or resolution changes.")
        self.calibration_summary = tk.StringVar(value="Calibration not saved")

        self._update_slider_labels()
        for variable in (
            self.low,
            self.high,
            self.min_size,
            self.reflection,
            self.smoothing,
            self.flip_horizontal,
            self.mask_preview,
            self.show_contours,
            self.show_boxes,
            self.show_width,
            self.pointer_enabled,
        ):
            variable.trace_add("write", self._on_live_control_change)

    def _load_calibration(self) -> None:
        try:
            self.processor.load_calibration(calibration_path(self.settings))
        except Exception:
            self.processor.homography = None

    def _build_layout(self) -> None:
        shell = tk.Frame(self, bg=WINDOW_BG)
        shell.pack(fill="both", expand=True, padx=24, pady=22)
        shell.columnconfigure(1, weight=1)
        shell.columnconfigure(2, weight=0)
        shell.rowconfigure(0, weight=1)

        self.rail = tk.Frame(shell, bg=RAIL_BG, width=252, highlightbackground=BORDER, highlightthickness=1)
        self.rail.grid(row=0, column=0, sticky="nsew", padx=(0, 18))
        self.rail.grid_propagate(False)

        self.content = tk.Frame(shell, bg=WINDOW_BG)
        self.content.grid(row=0, column=1, sticky="nsew")
        self.content.columnconfigure(0, weight=1)
        self.content.rowconfigure(1, weight=1)

        self.inspector = tk.Frame(shell, bg=WINDOW_BG, width=360)
        self.inspector.grid(row=0, column=2, sticky="nsew", padx=(18, 0))
        self.inspector.grid_propagate(False)
        self.inspector.columnconfigure(0, weight=1)

        self._build_rail()
        self._build_content()
        self._build_inspector()
        self._refresh_badges("Idle", None)

    def _build_rail(self) -> None:
        brand = tk.Frame(self.rail, bg=RAIL_BG)
        brand.pack(fill="x", padx=22, pady=(24, 18))
        tk.Label(
            brand,
            text="TouchCam",
            bg=RAIL_BG,
            fg=TEXT,
            font=(self.display_family, 26, "bold"),
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            brand,
            text="Mirror-based touch studio",
            bg=RAIL_BG,
            fg=MUTED,
            font=(self.body_family, 10),
            anchor="w",
        ).pack(fill="x", pady=(2, 0))

        readiness = self._card(self.rail)
        readiness.pack(fill="x", padx=18, pady=(0, 14))
        self._card_title(readiness, "Readiness", "Calibration, pointer safety, and session health.")
        self.calibration_badge = self._badge(readiness)
        self.calibration_badge.pack(fill="x", padx=16, pady=(2, 10))
        self.pointer_badge = self._badge(readiness)
        self.pointer_badge.pack(fill="x", padx=16, pady=(0, 16))
        tk.Label(
            readiness,
            textvariable=self.calibration_summary,
            bg=SURFACE,
            fg=MUTED,
            font=(self.body_family, 9),
            wraplength=190,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=16, pady=(0, 16))

        actions = self._card(self.rail)
        actions.pack(fill="x", padx=18, pady=(0, 14))
        self._card_title(actions, "Quick Actions", "The main loop should stay short and obvious.")
        buttons = tk.Frame(actions, bg=SURFACE)
        buttons.pack(fill="x", padx=16, pady=(2, 16))
        buttons.columnconfigure(0, weight=1)
        buttons.columnconfigure(1, weight=1)
        ttk.Button(buttons, text="Start Camera", style="Primary.TButton", command=self.start_camera).grid(
            row=0, column=0, columnspan=2, sticky="ew", pady=(0, 10)
        )
        ttk.Button(buttons, text="Calibrate", style="Secondary.TButton", command=self.start_calibration).grid(
            row=1, column=0, sticky="ew", padx=(0, 6)
        )
        ttk.Button(buttons, text="Stop", style="Secondary.TButton", command=self.stop_camera).grid(
            row=1, column=1, sticky="ew", padx=(6, 0)
        )
        ttk.Button(buttons, text="Save Settings", style="Quiet.TButton", command=self.save).grid(
            row=2, column=0, columnspan=2, sticky="ew", pady=(10, 0)
        )

        notes = self._card(self.rail)
        notes.pack(fill="x", padx=18)
        self._card_title(notes, "Session Notes", "A few things worth keeping in view.")
        for text in (
            "Pointer control stays off until calibration is available.",
            "Mask preview is useful while tuning thresholds, then usually nicer turned off.",
            "Calibration lives in your app data folder, not inside the repo.",
        ):
            tk.Label(
                notes,
                text=text,
                bg=SURFACE,
                fg=MUTED,
                font=(self.body_family, 9),
                wraplength=190,
                justify="left",
                anchor="w",
            ).pack(fill="x", padx=16, pady=(0, 10))

        tk.Label(
            self.rail,
            textvariable=self.status_text,
            bg=RAIL_BG,
            fg=FAINT,
            font=(self.body_family, 9),
            wraplength=200,
            justify="left",
            anchor="sw",
        ).pack(side="bottom", fill="x", padx=22, pady=20)

    def _build_content(self) -> None:
        header = tk.Frame(self.content, bg=WINDOW_BG)
        header.grid(row=0, column=0, sticky="ew", pady=(2, 16))
        header.columnconfigure(0, weight=1)

        tk.Label(
            header,
            text="Studio",
            bg=WINDOW_BG,
            fg=TEXT,
            font=(self.display_family, 30, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w")
        tk.Label(
            header,
            text="Large live preview, calm controls, and a cleaner setup flow.",
            bg=WINDOW_BG,
            fg=MUTED,
            font=(self.body_family, 11),
            anchor="w",
        ).grid(row=1, column=0, sticky="w", pady=(4, 0))

        stage_card = self._card(self.content)
        stage_card.grid(row=1, column=0, sticky="nsew")
        stage_card.columnconfigure(0, weight=1)
        stage_card.rowconfigure(1, weight=1)

        topbar = tk.Frame(stage_card, bg=SURFACE)
        topbar.grid(row=0, column=0, sticky="ew", padx=20, pady=(18, 12))
        topbar.columnconfigure(0, weight=1)

        text_wrap = tk.Frame(topbar, bg=SURFACE)
        text_wrap.grid(row=0, column=0, sticky="w")
        tk.Label(
            text_wrap,
            text="Live Preview",
            bg=SURFACE,
            fg=TEXT,
            font=(self.display_family, 18, "bold"),
            anchor="w",
        ).pack(anchor="w")

        badges = tk.Frame(topbar, bg=SURFACE)
        badges.grid(row=0, column=1, sticky="e")
        self.camera_badge = self._badge(badges)
        self.camera_badge.pack(side="left", padx=(0, 8))
        self.activity_badge = self._badge(badges)
        self.activity_badge.pack(side="left", padx=(0, 8))
        self.coord_badge = self._badge(badges)
        self.coord_badge.pack(side="left")

        tk.Label(
            topbar,
            text="Use the preview to tune detection before you ever enable pointer control.",
            bg=SURFACE,
            fg=MUTED,
            font=(self.body_family, 10),
            anchor="w",
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 0))

        preview_shell = tk.Frame(stage_card, bg=STAGE_BG, highlightbackground="#1f2630", highlightthickness=1)
        preview_shell.grid(row=1, column=0, sticky="nsew", padx=20, pady=(0, 16))
        preview_shell.columnconfigure(0, weight=1)
        preview_shell.rowconfigure(0, weight=1)

        self.preview = tk.Canvas(preview_shell, bg=STAGE_BG, highlightthickness=0)
        self.preview.grid(row=0, column=0, sticky="nsew")
        self.preview.bind("<Configure>", self._on_preview_resize)

        footer = tk.Frame(stage_card, bg=SURFACE_ALT, highlightbackground=BORDER, highlightthickness=1)
        footer.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 20))
        footer.columnconfigure(0, weight=1)
        footer.columnconfigure(1, weight=1)
        tk.Label(
            footer,
            textvariable=self.metrics_text,
            bg=SURFACE_ALT,
            fg=TEXT,
            font=(self.mono_family, 10),
            anchor="w",
        ).grid(row=0, column=0, sticky="w", padx=16, pady=14)
        tk.Label(
            footer,
            textvariable=self.capture_note,
            bg=SURFACE_ALT,
            fg=MUTED,
            font=(self.body_family, 9),
            anchor="e",
        ).grid(row=0, column=1, sticky="e", padx=16, pady=14)

    def _build_inspector(self) -> None:
        section = tk.Frame(self.inspector, bg=WINDOW_BG)
        section.grid(row=0, column=0, sticky="nsew")
        section.columnconfigure(0, weight=1)

        capture = self._card(section)
        capture.grid(row=0, column=0, sticky="ew", pady=(0, 16))
        self._card_title(capture, "Capture", "Backend and sensor settings.")
        body = tk.Frame(capture, bg=SURFACE)
        body.pack(fill="x", padx=18, pady=(0, 18))
        body.columnconfigure(1, weight=1)
        self._entry_row(body, 0, "Camera", self.camera_index)
        self._combo_row(body, 1, "Backend", self.backend, ("auto", "directshow", "msmf", "any"))
        self._resolution_row(body, 2)
        self._toggle_row(body, 3, "Mirror camera", self.flip_horizontal)

        tracking = self._card(section)
        tracking.grid(row=1, column=0, sticky="ew", pady=(0, 16))
        self._card_title(tracking, "Tracking", "Thresholds and motion smoothing.")
        t_body = tk.Frame(tracking, bg=SURFACE)
        t_body.pack(fill="x", padx=18, pady=(0, 18))
        t_body.columnconfigure(1, weight=1)
        self._slider_row(t_body, 0, "Skin low", self.low, self.low_text, 0, 255, integer=True)
        self._slider_row(t_body, 1, "Skin high", self.high, self.high_text, 0, 255, integer=True)
        self._slider_row(t_body, 2, "Min area", self.min_size, self.min_size_text, 500, 20000, integer=True)
        self._slider_row(t_body, 3, "Reflection", self.reflection, self.reflection_text, 0.01, 0.5)
        self._slider_row(t_body, 4, "Smoothing", self.smoothing, self.smoothing_text, 0.05, 0.95)

        preview = self._card(section)
        preview.grid(row=2, column=0, sticky="ew")
        self._card_title(preview, "Preview and Safety", "Debug layers and pointer enablement.")
        p_body = tk.Frame(preview, bg=SURFACE)
        p_body.pack(fill="x", padx=18, pady=(0, 18))
        self._toggle_row(p_body, 0, "Mask preview", self.mask_preview)
        self._toggle_row(p_body, 1, "Show contours", self.show_contours)
        self._toggle_row(p_body, 2, "Show boxes", self.show_boxes)
        self._toggle_row(p_body, 3, "Show width guide", self.show_width)
        self._toggle_row(p_body, 4, "Enable pointer control", self.pointer_enabled, command=self._toggle_pointer)

    def _card(self, parent: tk.Widget) -> tk.Frame:
        return tk.Frame(parent, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)

    def _card_title(self, parent: tk.Widget, title: str, subtitle: str) -> None:
        tk.Label(
            parent,
            text=title,
            bg=SURFACE,
            fg=TEXT,
            font=(self.display_family, 15, "bold"),
            anchor="w",
        ).pack(fill="x", padx=16, pady=(16, 2))
        tk.Label(
            parent,
            text=subtitle,
            bg=SURFACE,
            fg=MUTED,
            font=(self.body_family, 9),
            wraplength=300,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=16, pady=(0, 14))

    def _badge(self, parent: tk.Widget) -> tk.Label:
        return tk.Label(
            parent,
            bg=ACCENT_SOFT,
            fg=ACCENT,
            font=(self.body_family, 9, "bold"),
            padx=10,
            pady=6,
            anchor="center",
        )

    def _set_badge(self, badge: tk.Label, text: str, bg: str, fg: str) -> None:
        badge.configure(text=text, bg=bg, fg=fg)

    def _label(self, parent: tk.Widget, row: int, text: str) -> None:
        tk.Label(
            parent,
            text=text,
            bg=SURFACE,
            fg=MUTED,
            font=(self.body_family, 9),
            anchor="w",
        ).grid(row=row, column=0, sticky="w", padx=(0, 14), pady=6)

    def _entry_row(self, parent: tk.Widget, row: int, label: str, variable: tk.StringVar) -> None:
        self._label(parent, row, label)
        entry = ttk.Entry(parent, textvariable=variable, style="Clean.TEntry", width=12)
        entry.grid(row=row, column=1, sticky="ew", pady=6)
        self._bind_entry_commit(entry)

    def _combo_row(
        self,
        parent: tk.Widget,
        row: int,
        label: str,
        variable: tk.StringVar,
        values: tuple[str, ...],
    ) -> None:
        self._label(parent, row, label)
        combo = ttk.Combobox(parent, textvariable=variable, values=values, state="readonly", style="Clean.TCombobox")
        combo.grid(row=row, column=1, sticky="ew", pady=6)
        combo.bind("<<ComboboxSelected>>", lambda _event: self._sync_settings_from_controls())

    def _resolution_row(self, parent: tk.Widget, row: int) -> None:
        self._label(parent, row, "Resolution")
        wrap = tk.Frame(parent, bg=SURFACE)
        wrap.grid(row=row, column=1, sticky="ew", pady=6)
        wrap.columnconfigure(0, weight=1)
        wrap.columnconfigure(2, weight=1)
        width_entry = ttk.Entry(wrap, textvariable=self.capture_width, style="Clean.TEntry", width=8)
        width_entry.grid(row=0, column=0, sticky="ew")
        tk.Label(wrap, text="x", bg=SURFACE, fg=FAINT, font=(self.body_family, 9)).grid(row=0, column=1, padx=8)
        height_entry = ttk.Entry(wrap, textvariable=self.capture_height, style="Clean.TEntry", width=8)
        height_entry.grid(row=0, column=2, sticky="ew")
        self._bind_entry_commit(width_entry)
        self._bind_entry_commit(height_entry)

    def _toggle_row(
        self,
        parent: tk.Widget,
        row: int,
        label: str,
        variable: tk.BooleanVar,
        command: Callable[[], None] | None = None,
    ) -> None:
        def on_toggle() -> None:
            if command is not None:
                command()
            else:
                self._sync_settings_from_controls()

        check = tk.Checkbutton(
            parent,
            text=label,
            variable=variable,
            command=on_toggle,
            bg=SURFACE,
            activebackground=SURFACE,
            fg=TEXT,
            activeforeground=TEXT,
            selectcolor=SURFACE,
            font=(self.body_family, 10),
            anchor="w",
            padx=0,
            highlightthickness=0,
        )
        check.grid(row=row, column=0, columnspan=2, sticky="w", pady=6)

    def _slider_row(
        self,
        parent: tk.Widget,
        row: int,
        label: str,
        variable: tk.DoubleVar,
        value_text: tk.StringVar,
        from_: float,
        to: float,
        integer: bool = False,
    ) -> None:
        self._label(parent, row, label)
        wrap = tk.Frame(parent, bg=SURFACE)
        wrap.grid(row=row, column=1, sticky="ew", pady=6)
        wrap.columnconfigure(0, weight=1)
        slider = ttk.Scale(
            wrap,
            variable=variable,
            from_=from_,
            to=to,
            style="Flat.Horizontal.TScale",
            command=lambda _value: self._on_slider_change(integer),
        )
        slider.grid(row=0, column=0, sticky="ew")
        tk.Label(
            wrap,
            textvariable=value_text,
            bg=SURFACE,
            fg=MUTED,
            font=(self.mono_family, 9),
            width=8,
            anchor="e",
        ).grid(row=0, column=1, padx=(10, 0))

    def _bind_entry_commit(self, entry: ttk.Entry) -> None:
        entry.bind("<FocusOut>", lambda _event: self._sync_settings_from_controls(normalize=True))
        entry.bind("<Return>", lambda _event: self._sync_settings_from_controls(normalize=True))

    def _on_slider_change(self, _integer: bool) -> None:
        self._update_slider_labels()
        self._sync_settings_from_controls()

    def _on_live_control_change(self, *_args: object) -> None:
        self._update_slider_labels()
        self._sync_settings_from_controls()

    def _update_slider_labels(self) -> None:
        self.low_text.set(f"{int(round(self.low.get()))}")
        self.high_text.set(f"{int(round(self.high.get()))}")
        self.min_size_text.set(f"{int(round(self.min_size.get()))}")
        self.reflection_text.set(f"{self.reflection.get():0.2f}")
        self.smoothing_text.set(f"{self.smoothing.get():0.2f}")

    def _parse_int(self, variable: tk.StringVar, current: int, minimum: int, normalize: bool) -> int:
        value = current
        try:
            value = max(minimum, int(variable.get().strip()))
        except (ValueError, tk.TclError, AttributeError):
            value = current
        if normalize:
            variable.set(str(value))
        return value

    def _sync_settings_from_controls(self, normalize: bool = False) -> None:
        low = int(round(self.low.get()))
        high = int(round(self.high.get()))
        if low >= high:
            high = min(255, low + 1)
            self.high.set(high)

        self.settings.vision.camera_index = self._parse_int(self.camera_index, self.settings.vision.camera_index, 0, normalize)
        self.settings.vision.capture_width = self._parse_int(self.capture_width, self.settings.vision.capture_width, 160, normalize)
        self.settings.vision.capture_height = self._parse_int(self.capture_height, self.settings.vision.capture_height, 120, normalize)
        self.settings.vision.camera_backend = self.backend.get() or "auto"
        self.settings.vision.flip_horizontal = bool(self.flip_horizontal.get())
        self.settings.vision.finger_color_low = low
        self.settings.vision.finger_color_high = high
        self.settings.vision.min_finger_size = max(100, int(round(self.min_size.get())))
        self.settings.vision.reflection_min_ratio = float(self.reflection.get())
        self.settings.vision.smoothing = float(self.smoothing.get())
        self.settings.vision.mask_preview = bool(self.mask_preview.get())
        self.settings.vision.show_contours = bool(self.show_contours.get())
        self.settings.vision.show_boxes = bool(self.show_boxes.get())
        self.settings.vision.show_width = bool(self.show_width.get())
        self.settings.pointer_enabled = bool(self.pointer_enabled.get())
        self._refresh_badges(None, None)

    def _refresh_badges(self, activity: str | None, screen_point: tuple[int, int] | None) -> None:
        if self.processor.calibrated:
            self._set_badge(self.calibration_badge, "Calibration ready", SUCCESS_SOFT, SUCCESS)
            self.calibration_summary.set(f"Saved to {calibration_path(self.settings)}")
        else:
            self._set_badge(self.calibration_badge, "Calibration missing", DANGER_SOFT, DANGER)
            self.calibration_summary.set("Run calibration before enabling pointer control.")

        if self.pointer_enabled.get() and self.processor.calibrated:
            self._set_badge(self.pointer_badge, "Pointer enabled", ACCENT_SOFT, ACCENT)
        else:
            self._set_badge(self.pointer_badge, "Pointer idle", WARNING_SOFT, WARNING)

        if self.camera.running:
            self._set_badge(self.camera_badge, "Camera online", SUCCESS_SOFT, SUCCESS)
        else:
            self._set_badge(self.camera_badge, "Camera offline", DANGER_SOFT, DANGER)

        current_activity = activity or "Idle"
        if current_activity == "Touch":
            self._set_badge(self.activity_badge, "Touch detected", ACCENT_SOFT, ACCENT)
        elif current_activity == "Hover":
            self._set_badge(self.activity_badge, "Hover detected", WARNING_SOFT, WARNING)
        elif self.camera.running:
            self._set_badge(self.activity_badge, "Watching for finger", SURFACE_ALT, TEXT)
        else:
            self._set_badge(self.activity_badge, "Idle", SURFACE_ALT, TEXT)

        if screen_point is None:
            self._set_badge(self.coord_badge, "Unmapped", SURFACE_ALT, MUTED)
        else:
            self._set_badge(self.coord_badge, f"{screen_point[0]}, {screen_point[1]}", SURFACE_ALT, TEXT)

    def _set_status(self, text: str) -> None:
        self.status_text.set(text)

    def _render_preview_placeholder(self, title: str, subtitle: str) -> None:
        self.preview_placeholder = (title, subtitle)
        self.preview_image = None
        self.preview.delete("all")
        width = max(1, self.preview.winfo_width())
        height = max(1, self.preview.winfo_height())
        center_x = width // 2
        center_y = height // 2
        self.preview.create_oval(center_x - 34, center_y - 104, center_x + 34, center_y - 36, fill="#161b22", outline="")
        self.preview.create_oval(center_x - 10, center_y - 80, center_x + 10, center_y - 60, fill=ACCENT, outline="")
        self.preview.create_text(
            center_x,
            center_y - 4,
            text=title,
            fill="#f7fafc",
            font=(self.display_family, 20, "bold"),
        )
        self.preview.create_text(
            center_x,
            center_y + 28,
            text=subtitle,
            width=min(420, max(240, width - 80)),
            fill="#97a1af",
            font=(self.body_family, 11),
            justify="center",
        )

    def _on_preview_resize(self, _event: tk.Event[tk.Widget]) -> None:
        if self.preview_image is None and self.preview_placeholder is not None:
            self._render_preview_placeholder(*self.preview_placeholder)

    def start_camera(self) -> None:
        self._sync_settings_from_controls(normalize=True)
        self.processor.reset_tracking_state(self.pointer)
        if self.camera.start(self.settings.vision):
            self._set_status(
                f"Camera {self.settings.vision.camera_index} is live. Threshold changes apply immediately; capture changes need a restart."
            )
            self.metrics_text.set("Starting camera feed")
            self._refresh_badges("Idle", None)
        else:
            self._refresh_badges("Idle", None)
            self._render_preview_placeholder("Camera unavailable", self.camera.error)
            self._set_status(self.camera.error)
            messagebox.showerror("TouchCam", self.camera.error)

    def _disable_pointer(self, save: bool = False) -> None:
        self.pointer_enabled.set(False)
        self.settings.pointer_enabled = False
        self.processor.release_pointer(self.pointer)
        self._refresh_badges(None, None)
        if save:
            self.save(silent=True)

    def stop_camera(self) -> None:
        self._disable_pointer(save=False)
        self.processor.reset_tracking_state(self.pointer)
        self.camera.stop()
        self.metrics_text.set("No signal")
        self._refresh_badges("Idle", None)
        self._render_preview_placeholder("Camera offline", "Start the camera to open a live preview.")
        self._set_status("Camera stopped. Pointer control was disabled for safety.")

    def _toggle_pointer(self) -> None:
        if self.pointer_enabled.get() and self.pointer is None:
            self._disable_pointer(save=False)
            messagebox.showerror("TouchCam", "PyAutoGUI is not available, so pointer control cannot start.")
            return
        if self.pointer_enabled.get() and not self.processor.calibrated:
            self._disable_pointer(save=False)
            messagebox.showinfo("TouchCam", "Calibrate first, then enable pointer control.")
            return
        self._sync_settings_from_controls()
        if not self.pointer_enabled.get():
            self.processor.release_pointer(self.pointer)
        self._refresh_badges(None, None)
        self.save(silent=True)

    def start_calibration(self) -> None:
        self._disable_pointer(save=False)
        self.processor.reset_tracking_state(self.pointer)
        if not self.camera.running:
            self.start_camera()
        if not self.camera.running:
            return
        self._sync_settings_from_controls(normalize=True)
        CalibrationOverlay(self, self._finish_calibration)

    def _finish_calibration(self, homography, samples: list[list[tuple[int, int]]]) -> None:
        self.processor.set_calibration(homography)
        save_calibration(calibration_path(self.settings), homography, samples)
        self._refresh_badges(None, None)
        self._set_status("Calibration saved. The pointer can be enabled now.")
        self.save(silent=True)

    def save(self, silent: bool = False) -> None:
        self._sync_settings_from_controls(normalize=True)
        path = save_settings(self.settings)
        if not silent:
            self._set_status(f"Settings saved to {path}.")

    def _show_frame(self, frame) -> None:
        width = max(1, self.preview.winfo_width())
        height = max(1, self.preview.winfo_height())
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        image = Image.fromarray(rgb)
        image.thumbnail((width, height), Image.Resampling.LANCZOS)
        self.preview_image = ImageTk.PhotoImage(image)
        self.preview_placeholder = None
        self.preview.delete("all")
        x = (width - image.width) // 2
        y = (height - image.height) // 2
        self.preview.create_image(x, y, image=self.preview_image, anchor="nw")

    def _schedule_preview(self) -> None:
        delay = max(15, int(1000 / max(1, self.settings.preview_fps)))
        self._preview_after = self.after(delay, self._preview_tick)

    def _preview_tick(self) -> None:
        self._preview_after = None
        if self.camera.running:
            frame = self.camera.latest()
            if frame is not None:
                if self.pointer_enabled.get() and not self.processor.calibrated:
                    self._disable_pointer(save=False)
                processed = self.processor.process(frame, self.pointer_enabled.get(), self.pointer)
                self._show_frame(processed.frame)
                now = time.perf_counter()
                fps = 1.0 / max(now - self._last_frame_time, 0.001)
                self._last_frame_time = now
                self.metrics_text.set(f"{fps:0.0f} fps   {processed.elapsed_ms:0.1f} ms")
                self._refresh_badges(processed.status, processed.screen_point)
            else:
                self.metrics_text.set("Waiting for frames")
                self._refresh_badges("Idle", None)
        if self.winfo_exists():
            self._schedule_preview()

    def _close(self) -> None:
        if self._preview_after is not None:
            self.after_cancel(self._preview_after)
            self._preview_after = None
        self.save(silent=True)
        self.processor.reset_tracking_state(self.pointer)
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
        self.top.configure(bg=STAGE_BG)
        self.top.attributes("-fullscreen", True)
        self.top.attributes("-topmost", True)
        self.top.bind("<Escape>", lambda _event: self.cancel())

        self.canvas = tk.Canvas(self.top, bg=STAGE_BG, highlightthickness=0)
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
        self.app.processor.reset_tracking_state(self.app.pointer)
        self._tick()

    def cancel(self) -> None:
        self.cancelled = True
        self.top.destroy()
        self.app.processor.reset_tracking_state(self.app.pointer)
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
            _draw_frame, detection, _status = self.app.processor.inspect(frame)
            if capturing and detection is not None:
                self.samples[self.index].append((detection.x, detection.y))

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
        progress = min(1.0, elapsed / max(total, 0.001))
        panel_width = min(620, self.width - 120)
        panel_height = 168
        panel_left = (self.width - panel_width) // 2
        panel_top = 56

        self.canvas.create_rectangle(panel_left, panel_top, panel_left + panel_width, panel_top + panel_height, fill="#131922", outline="#283241")
        self.canvas.create_text(
            self.width // 2,
            panel_top + 38,
            text="TouchCam Calibration",
            fill="#f9fbff",
            font=(self.app.display_family, 28, "bold"),
        )
        self.canvas.create_text(
            self.width // 2,
            panel_top + 76,
            text="Hold still when the dot turns blue. Press Esc to cancel.",
            fill="#96a1b1",
            font=(self.app.body_family, 13),
        )
        self.canvas.create_text(
            self.width // 2,
            panel_top + 112,
            text=self.message if not capturing else "Hold steady",
            fill="#d6deea",
            font=(self.app.body_family, 16, "bold"),
        )

        ring_color = ACCENT if capturing else SUCCESS
        outer_radius = 30 if capturing else 24
        self.canvas.create_oval(x - outer_radius, y - outer_radius, x + outer_radius, y + outer_radius, fill=ring_color, outline="")
        self.canvas.create_oval(x - 8, y - 8, x + 8, y + 8, fill="#f8fafc", outline="")

        bar_width = int(self.width * 0.34)
        bar_left = (self.width - bar_width) // 2
        bar_top = self.height - 90
        self.canvas.create_rectangle(bar_left, bar_top, bar_left + bar_width, bar_top + 7, fill="#202833", outline="")
        self.canvas.create_rectangle(bar_left, bar_top, bar_left + int(bar_width * progress), bar_top + 7, fill=ACCENT, outline="")
        self.canvas.create_text(
            self.width // 2,
            self.height - 52,
            text=f"Point {self.index + 1} of {len(self.points)}",
            fill="#96a1b1",
            font=(self.app.body_family, 12),
        )

    def _complete(self) -> None:
        try:
            homography = solve_calibration(self.samples, self.points)
        except Exception as exc:
            self.top.destroy()
            self.app.processor.reset_tracking_state(self.app.pointer)
            messagebox.showerror("TouchCam", f"Calibration could not be solved: {exc}")
            self.app._set_status("Calibration failed.")
            return
        self.top.destroy()
        self.app.processor.reset_tracking_state(self.app.pointer)
        self.on_complete(homography, self.samples)


def main() -> None:
    app = TouchCamApp()
    app.mainloop()
