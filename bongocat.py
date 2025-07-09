# bongocat.py
"""Always‑on‑top, borderless, **scroll‑to‑resize** Bongo Cat overlay for Windows 11.

Required assets (same folder as this script):
  • frame_idle.png  – idle pose
  • frame1.png      – tap pose 1
  • frame2.png      – tap pose 2
  • bongoicon.png   – app logo (tray, window, installer)

Run: `python bongocat.py` or via the bundled EXE.
"""
from __future__ import annotations
import os
import sys
import threading
import json
import winreg
import tkinter as tk
import tkinter.messagebox as messagebox
from pathlib import Path
from PIL import Image, ImageTk  # pip install pillow
import pystray
from pynput import keyboard     # pip install pynput

# ───────────── PATH SETUP ────────────── #
# Determine base directory (handles PyInstaller bundle)
if getattr(sys, 'frozen', False):
    BASE_DIR = Path(sys._MEIPASS)
else:
    BASE_DIR = Path(__file__).resolve().parent

# Config paths
appdata = os.getenv("APPDATA") or str(Path.home() / "AppData" / "Roaming")
CONFIG_DIR  = Path(appdata) / "BongoCat"
CONFIG_FILE = CONFIG_DIR / "config.json"
# Ensure config dir exists
CONFIG_DIR.mkdir(parents=True, exist_ok=True)

# Asset file paths
LOGO_FILE        = BASE_DIR / "bongoicon.png"
IDLE_FRAME_FILE  = BASE_DIR / "frame_idle.png"
TAP_FRAME_FILES  = [BASE_DIR / "frame1.png", BASE_DIR / "frame2.png"]

# Default settings
DEFAULTS = {"scale":1.0, "autostart":False}

# Idle timeout and scaling constants
IDLE_TIMEOUT_MS   = 3000
START_POSITION    = (100, 100)
TRANSPARENT_COLOR = "magenta"
MIN_SIZE          = 64
SCALE_STEP        = 1.1
# ─────────────────────────────────────── #

def load_config() -> dict:
    if CONFIG_FILE.exists():
        try:
            return json.loads(CONFIG_FILE.read_text())
        except json.JSONDecodeError:
            return DEFAULTS.copy()
    return DEFAULTS.copy()

def save_config(cfg: dict) -> None:
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(json.dumps(cfg, indent=2))
    except Exception as e:
        messagebox.showerror("Error", f"Failed to save config: {e}")

class BongoCatApp:
    def __init__(self, root: tk.Tk):
        # Load config and initialize scale
        self.cfg = load_config()
        self._current_scale = self.cfg.get("scale", 1.0)

        # Main window setup
        self.root = root
        self.root.configure(bg=TRANSPARENT_COLOR)
        self.root.attributes("-topmost", True)
        self.root.attributes("-transparentcolor", TRANSPARENT_COLOR)

        # Set window icon
        try:
            ico_img = Image.open(LOGO_FILE)
            ico = ImageTk.PhotoImage(ico_img)
            self.root.iconphoto(False, ico)
            self._window_icon_ref = ico  # keep reference
        except Exception:
            pass

        # Load sprites
        self.base_idle = Image.open(IDLE_FRAME_FILE)
        self.base_tap  = [Image.open(p) for p in TAP_FRAME_FILES]

        # Create system tray icon and menu
        self._create_tray_icon()

        # Image label
        self.label = tk.Label(root, bg=TRANSPARENT_COLOR, bd=0, highlightthickness=0)
        self.label.pack()

        # Animation state
        self.frames_idle: ImageTk.PhotoImage | None = None
        self.frames_tap: list[ImageTk.PhotoImage] = []
        self._current_index = 0
        self._is_idle = True

        # Initial draw & positioning
        self._build_frames()
        self._show_idle()
        self.root.geometry(f"{self.frames_idle.width()}x{self.frames_idle.height()}+{START_POSITION[0]}+{START_POSITION[1]}")
        self.root.overrideredirect(True)

        # Bind drag, scroll, keyboard, and escape
        self._setup_bindings()
        self._start_keyboard_listener()

    def _create_tray_icon(self):
        # Prepare tray icon image
        try:
            logo = Image.open(LOGO_FILE)
        except Exception:
            logo = self.base_idle
        tray_img = logo.resize((16, 16), Image.LANCZOS)

        # Build menu
        menu = pystray.Menu(
            pystray.MenuItem("Increase size", lambda i, v: self.root.after(0, lambda: self._change_scale(0.1))),
            pystray.MenuItem("Decrease size", lambda i, v: self.root.after(0, lambda: self._change_scale(-0.1))),
            pystray.MenuItem(
                "Start on boot",
                lambda i, v: self.root.after(0, self._toggle_autostart_item),
                checked=lambda item: self.cfg.get("autostart", False)
            ),
            pystray.MenuItem("Open config folder", lambda i, v: self._open_config_folder()),
            pystray.MenuItem("Exit", lambda i, v: self.root.after(0, self.close))
        )

        # Run tray icon in background
        self.tray = pystray.Icon("BongoCat", tray_img, "Bongo Cat", menu)
        threading.Thread(target=self.tray.run, daemon=True).start()

    def _open_config_folder(self):
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            os.startfile(str(CONFIG_DIR))
        except Exception as e:
            messagebox.showerror("Error", f"Cannot open config folder: {e}")

    def _toggle_autostart_item(self):
        new = not self.cfg.get("autostart", False)
        self._toggle_autostart(new)
        self.cfg["autostart"] = new
        save_config(self.cfg)

    def _toggle_autostart(self, enabled: bool):
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                              r"Software\Microsoft\Windows\CurrentVersion\Run",
                              0, winreg.KEY_SET_VALUE)
        exe = sys.executable if getattr(sys, "frozen", False) else sys.argv[0]
        if enabled:
            winreg.SetValueEx(key, "BongoCat", 0, winreg.REG_SZ, exe)
        else:
            try:
                winreg.DeleteValue(key, "BongoCat")
            except FileNotFoundError:
                pass
        key.Close()

    def _build_frames(self):
        # Scale and build PhotoImage frames
        w = max(MIN_SIZE, int(self.base_idle.width * self._current_scale))
        h = max(MIN_SIZE, int(self.base_idle.height * self._current_scale))
        def clean(img):
            scaled = img.resize((int(img.width * (w/img.width)), int(img.height * (h/img.height))), Image.LANCZOS)
            if scaled.mode != "RGBA":
                scaled = scaled.convert("RGBA")
            *rgb, alpha = scaled.split()
            alpha = alpha.point(lambda v: 255 if v >= 200 else 0)
            scaled.putalpha(alpha)
            return scaled

        self.frames_idle = ImageTk.PhotoImage(clean(self.base_idle))
        self.frames_tap = [ImageTk.PhotoImage(clean(img)) for img in self.base_tap]

    def _show_idle(self):
        self.label.configure(image=self.frames_idle)

    def _setup_bindings(self):
        # Drag
        self._dx = self._dy = 0
        self.label.bind("<ButtonPress-1>", self._start_move)
        self.label.bind("<B1-Motion>", self._do_move)
        # Scroll
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.label.bind(ev, self._on_mouse_wheel)
        # Escape
        self.root.bind("<Escape>", lambda e: self.close())

    def _start_keyboard_listener(self):
        self.listener = keyboard.Listener(on_press=self._on_key_press, daemon=True)
        self.listener.start()
        self._idle_after_id = self.root.after(IDLE_TIMEOUT_MS, self._go_idle)

    # ─── Input handlers ─── #
    def _on_key_press(self, _):
        if self._idle_after_id:
            self.root.after_cancel(self._idle_after_id)
        self._is_idle = False
        self._current_index ^= 1
        self.label.configure(image=self.frames_tap[self._current_index])
        self._idle_after_id = self.root.after(IDLE_TIMEOUT_MS, self._go_idle)

    def _go_idle(self):
        self._is_idle = True
        self._show_idle()

    def _change_scale(self, delta: float):
        self._current_scale = max(0.1, self._current_scale + delta)
        self._build_frames()
        self.label.configure(image=(self.frames_idle if self._is_idle else self.frames_tap[self._current_index]))
        self._apply_window_size()

    def _on_mouse_wheel(self, ev):
        up = (ev.num == 4) or (getattr(ev, "delta", 0) > 0)
        factor = SCALE_STEP if up else 1/SCALE_STEP
        self._current_scale *= factor
        self._build_frames()
        self.label.configure(image=(self.frames_idle if self._is_idle else self.frames_tap[self._current_index]))
        self._apply_window_size()

    # ─── Geometry ─── #
    def _apply_window_size(self):
        w, h = self.frames_idle.width(), self.frames_idle.height()
        x, y = self.root.winfo_x(), self.root.winfo_y()
        self.root.geometry(f"{w}x{h}+{x}+{y}")

    def _start_move(self, e):
        self._dx, self._dy = e.x, e.y

    def _do_move(self, e):
        self.root.geometry(f"+{e.x_root - self._dx}+{e.y_root - self._dy}")

    # ─── Cleanup ─── #
    def close(self):
        # save config
        self.cfg["scale"] = self._current_scale
        save_config(self.cfg)
        # stop tray
        if hasattr(self, "tray"):
            self.tray.stop()
        # stop listener
        if hasattr(self, "listener"):
            self.listener.stop()
        self.root.destroy()

if __name__ == "__main__":
    root = tk.Tk()
    app = BongoCatApp(root)
    root.mainloop()
