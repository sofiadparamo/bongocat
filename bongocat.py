# bongocat.py
"""Always‑on‑top, borderless, **scroll‑to‑resize** Bongo Cat overlay for Windows 11.

Required PNGs (same folder):
  • frame_idle.png  – idle pose
  • frame1.png      – tap pose 1
  • frame2.png      – tap pose 2

Run: `python bongocat.py`

Key Features
────────────
• **Any key** → cat alternates between tap frames.
• After *IDLE_TIMEOUT_MS* ms of no keys → cat idles.
• **Drag** the cat to move the overlay.
• **Mouse‑wheel** over the cat → zoom (wheel up = bigger, wheel down = smaller).
• **Esc** quits.
"""
from __future__ import annotations
import tkinter as tk
from pathlib import Path
from time import monotonic

import threading, json, os, sys, winreg
import pystray
from PIL import Image, ImageTk  # pip install pillow
from pynput import keyboard      # pip install pynput

# ───────────── CONFIG & PERSISTENCE ────────────── #
CONFIG_DIR  = Path(os.getenv("APPDATA")) / "BongoCat"
CONFIG_FILE = CONFIG_DIR / "config.json"

DEFAULTS = {
    "scale":     1.0,
    "autostart": False,
}

def load_config():
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    if CONFIG_FILE.exists():
        try:
            return json.loads(CONFIG_FILE.read_text())
        except json.JSONDecodeError:
            return DEFAULTS.copy()
    return DEFAULTS.copy()

def save_config(cfg: dict):
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2))

# ───────────── CONSTANTS ────────────── #
IDLE_FRAME_FILE   = "frame_idle.png"
TAP_FRAME_FILES   = ["frame1.png", "frame2.png"]
IDLE_TIMEOUT_MS   = 3000               # ms to idle
START_POSITION    = (100, 100)          # screen coords
TRANSPARENT_COLOR = "magenta"          # key colour (keep out of sprites!)
MIN_SIZE          = 64                  # px lower bound for width/height
SCALE_STEP        = 1.1                 # mouse‑wheel scaling factor
# ─────────────────────────────────────── #

class BongoCatApp:
    def __init__(self, root: tk.Tk):
        # Load & apply user preferences
        self.cfg = load_config()
        self._current_scale = self.cfg.get("scale", 1.0)

        # Main window config
        self.root = root
        self.root.configure(bg=TRANSPARENT_COLOR)
        self.root.attributes("-topmost", True)
        self.root.attributes("-transparentcolor", TRANSPARENT_COLOR)

        # Load sprites
        self.base_idle = Image.open(Path(IDLE_FRAME_FILE))
        self.base_tap  = [Image.open(Path(p)) for p in TAP_FRAME_FILES]

        # Create tray icon with settings menu
        self._create_tray_icon()

        # Display widget
        self.label = tk.Label(root, bg=TRANSPARENT_COLOR, borderwidth=0, highlightthickness=0)
        self.label.pack()

        # Initial state
        self.frames_idle: ImageTk.PhotoImage | None = None
        self.frames_tap: list[ImageTk.PhotoImage]  = []
        self._current_index = 0
        self._is_idle      = True

        # Build first set of images & show
        w = max(MIN_SIZE, int(self.base_idle.width  * self._current_scale))
        h = max(MIN_SIZE, int(self.base_idle.height * self._current_scale))
        self._rebuild_scaled_frames(w, h)
        self._show_idle()

        # Position window then remove borders
        self.root.geometry(f"{self.frames_idle.width()}x{self.frames_idle.height()}+{START_POSITION[0]}+{START_POSITION[1]}")
        self.root.overrideredirect(True)

        # Movement binding
        self._dx = self._dy = 0
        self.label.bind("<ButtonPress-1>", self._start_move)
        self.label.bind("<B1-Motion>",   self._do_move)

        # Wheel resize binding
        self.label.bind("<MouseWheel>", self._on_mouse_wheel)
        self.label.bind("<Button-4>",  self._on_mouse_wheel)
        self.label.bind("<Button-5>",  self._on_mouse_wheel)

        # Keyboard hook & idle timer
        self.listener = keyboard.Listener(on_press=self._on_key_press, daemon=True)
        self.listener.start()
        self._idle_after_id: int | None = None
        self._schedule_idle()

        # Esc quits
        self.root.bind("<Escape>", lambda _e: self.close())

    # ─── System tray menu ─── #
    def _create_tray_icon(self):
        tray_img = self.base_idle.resize((16, 16), Image.LANCZOS)
        menu = pystray.Menu(
            pystray.MenuItem(
                "Increase size",
                lambda icon, item: self.root.after(0, lambda: self._change_scale(0.1))
            ),
            pystray.MenuItem(
                "Decrease size",
                lambda icon, item: self.root.after(0, lambda: self._change_scale(-0.1))
            ),
            pystray.MenuItem(
                "Start on boot",
                lambda icon, item: self.root.after(0, self._toggle_autostart_item),
                checked=lambda item: self.cfg.get("autostart", False)
            ),
            pystray.MenuItem(
                "Exit",
                lambda icon, item: self.root.after(0, self.close)
            )
        )
        # show menu on right-click by default; left-click triggers default item (increase size)
        self.tray = pystray.Icon("BongoCat", tray_img, "Bongo Cat", menu)
        threading.Thread(target=self.tray.run, daemon=True).start()

    def _toggle_autostart_item(self):
        new = not self.cfg.get("autostart", False)
        self._toggle_autostart(new)
        self.cfg["autostart"] = new
        save_config(self.cfg)

    def _toggle_autostart(self, enabled: bool):
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0, winreg.KEY_SET_VALUE
        )
        exe = sys.executable if getattr(sys, "frozen", False) else sys.argv[0]
        if enabled:
            winreg.SetValueEx(key, "BongoCat", 0, winreg.REG_SZ, exe)
        else:
            try:
                winreg.DeleteValue(key, "BongoCat")
            except FileNotFoundError:
                pass
        key.Close()

    # ─── Scale helper ─── #
    def _change_scale(self, delta: float):
        self._current_scale = max(0.1, self._current_scale + delta)
        target_w = max(MIN_SIZE, int(self.base_idle.width  * self._current_scale))
        target_h = max(MIN_SIZE, int(self.base_idle.height * self._current_scale))
        self._rebuild_scaled_frames(target_w, target_h)
        self._apply_window_size(self.frames_idle.width(), self.frames_idle.height())

    # ─── Keyboard / idle ─── #
    def _on_key_press(self, _key):
        self.root.after(0, self._handle_tap)

    def _handle_tap(self):
        if self._idle_after_id:
            self.root.after_cancel(self._idle_after_id)
            self._idle_after_id = None
        self._is_idle = False
        self._current_index ^= 1
        self.label.configure(image=self.frames_tap[self._current_index])
        self._schedule_idle()

    def _schedule_idle(self):
        self._idle_after_id = self.root.after(IDLE_TIMEOUT_MS, self._go_idle)

    def _go_idle(self):
        self._is_idle = True
        self._show_idle()
        self._idle_after_id = None

    # ─── Movement ─── #
    def _start_move(self, event):
        self._dx, self._dy = event.x, event.y

    def _do_move(self, event):
        self.root.geometry(f"+{event.x_root - self._dx}+{event.y_root - self._dy}")

    # ─── Wheel‑based resizing ─── #
    def _on_mouse_wheel(self, event):
        direction_up = (event.num == 4) or (getattr(event, "delta", 0) > 0)
        factor = SCALE_STEP if direction_up else 1 / SCALE_STEP
        self._current_scale *= factor
        target_w = max(MIN_SIZE, int(self.base_idle.width  * self._current_scale))
        target_h = max(MIN_SIZE, int(self.base_idle.height * self._current_scale))
        self._rebuild_scaled_frames(target_w, target_h)
        self._apply_window_size(self.frames_idle.width(), self.frames_idle.height())
        self.label.configure(image=self.frames_idle if self._is_idle else self.frames_tap[self._current_index])

    # ─── Helper: set window size keeping top‑left ─── #
    def _apply_window_size(self, w: int, h: int):
        self.root.geometry(f"{w}x{h}+{self.root.winfo_x()}+{self.root.winfo_y()}")

    # ─── Sprite scaling ─── #
    def _rebuild_scaled_frames(self, target_w: int, target_h: int):
        ALPHA_THRESHOLD = 200
        def _scale_and_clean(img: Image.Image):
            w, h = img.size
            ratio = max(1e-3, min(target_w / w, target_h / h))
            scaled = img.resize((int(w * ratio), int(h * ratio)), Image.LANCZOS)
            if scaled.mode != "RGBA":
                scaled = scaled.convert("RGBA")
            *rgb, alpha = scaled.split()
            alpha = alpha.point(lambda v: 255 if v >= ALPHA_THRESHOLD else 0)
            scaled.putalpha(alpha)
            return scaled
        new_idle = ImageTk.PhotoImage(_scale_and_clean(self.base_idle))
        new_tap  = [ImageTk.PhotoImage(_scale_and_clean(img)) for img in self.base_tap]
        self.label.configure(image=new_idle, width=new_idle.width(), height=new_idle.height())
        self.frames_idle = new_idle
        self.frames_tap  = new_tap

    def _show_idle(self):
        self.label.configure(image=self.frames_idle)

    # ─── Cleanup ─── #
    def close(self):
        self.cfg["scale"] = self._current_scale
        save_config(self.cfg)
        if hasattr(self, "tray"):
            self.tray.stop()
        self.listener.stop()
        self.root.destroy()

if __name__ == "__main__":
    root = tk.Tk()
    app  = BongoCatApp(root)
    root.mainloop()
