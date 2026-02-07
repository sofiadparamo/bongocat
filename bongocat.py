# bongocat.py
"""Always-on-top, borderless, **scroll-to-resize** Bongo Cat overlay for Windows 11.

Required assets (same folder as this script):
  • frame_idle.png - idle pose
  • frame1.png - tap pose 1
  • frame2.png - tap pose 2
  • frame_meow.png - meow pose
  • meow.wav - meow sound
  • bongoicon.png - app logo (tray, window, installer)

Run: `python bongocat.py` or via the bundled EXE.
"""
from __future__ import annotations
import os
import sys
import time
import threading
import json
import random
import winsound
import tkinter as tk
import tkinter.messagebox as messagebox
from pathlib import Path
from PIL import Image, ImageTk
import pystray
from pynput import keyboard

if getattr(sys, 'frozen', False):
    BASE_DIR = Path(sys._MEIPASS)
else:
    BASE_DIR = Path(__file__).resolve().parent

DEFAULTS = {
    "scale":0.5,
    "autostart":False,
    "upside_down":False,
    "activate_audio":False
}

appdata = os.getenv("APPDATA") or str(Path.home() / "AppData" / "Roaming")
CONFIG_DIR = Path(appdata) / "BongoCat"
CONFIG_FILE = CONFIG_DIR / "config.json"
CONFIG_DIR.mkdir(parents=True, exist_ok=True)
if not CONFIG_FILE.exists():
    CONFIG_FILE.write_text(json.dumps(DEFAULTS, indent=2))

LOGO_FILE = BASE_DIR / "bongoicon.png"
IDLE_FRAME_FILE = BASE_DIR / "frame_idle.png"
TAP_FRAME_FILES = [BASE_DIR / "frame1.png", BASE_DIR / "frame2.png"]
MEOW_FRAME_FILE = BASE_DIR / "frame_meow.png"
MEOW_SOUND_FILE = BASE_DIR / "meow.wav"

IDLE_TIMEOUT_MS = 3000
START_POSITION = (100, 100)
TRANSPARENT_COLOR = "magenta"
MIN_SIZE = 64
SCALE_STEP = 1.1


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
        self.cfg = load_config()
        self._current_scale = self.cfg.get("scale", 1.0)

        self.root = root
        self.root.configure(bg=TRANSPARENT_COLOR)
        self.root.attributes("-topmost", True)
        self.root.attributes("-transparentcolor", TRANSPARENT_COLOR)

        try:
            ico_img = Image.open(LOGO_FILE)
            ico = ImageTk.PhotoImage(ico_img)
            self.root.iconphoto(False, ico)
            self._window_icon_ref = ico
        except Exception:
            pass

        self.base_idle = Image.open(IDLE_FRAME_FILE)
        self.base_tap = [Image.open(p) for p in TAP_FRAME_FILES]
        self.base_meow = Image.open(MEOW_FRAME_FILE)

        self._create_tray_icon()

        self.label = tk.Label(root, bg=TRANSPARENT_COLOR, bd=0, highlightthickness=0)
        self.label.pack()

        self.frames_idle: ImageTk.PhotoImage | None = None
        self.frames_tap: list[ImageTk.PhotoImage] = []
        self.frame_meow: ImageTk.PhotoImage | None = None
        self._current_index = 0
        self._is_idle = True
        self._is_upside_down = self.cfg.get("upside_down", False)
        self._is_meowing = False
        self._audio_enabled = self.cfg.get("activate_audio", True)

        self._build_frames()
        self._show_idle()
        self.root.geometry(f"{self.frames_idle.width()}x{self.frames_idle.height()}+{START_POSITION[0]}+{START_POSITION[1]}")
        self.root.overrideredirect(True)

        self._setup_bindings()
        self._start_keyboard_listener()
        self._schedule_meow()

    def _flip(self):
        self._is_upside_down = not self._is_upside_down
        self._build_frames()

    def _create_tray_icon(self):
        try:
            logo = Image.open(LOGO_FILE)
        except Exception:
            logo = self.base_idle
        tray_img = logo.resize((16, 16), Image.LANCZOS)

        menu = pystray.Menu(
            pystray.MenuItem("Increase size", lambda i, v: self.root.after(0, lambda: self._change_scale(0.1))),
            pystray.MenuItem("Decrease size", lambda i, v: self.root.after(0, lambda: self._change_scale(-0.1))),
            pystray.MenuItem("Flip", lambda i, v: self.root.after(0, lambda: self._flip())),
            pystray.MenuItem(
                "Mute",
                lambda i, v: self.root.after(0, self._toggle_audio),
                checked=lambda item: not self._audio_enabled
            ),
            pystray.MenuItem("Exit", lambda i, v: self.root.after(0, self.close))
        )

        self.tray = pystray.Icon("BongoCat", tray_img, "Bongo Cat", menu)
        threading.Thread(target=self.tray.run, daemon=True).start()

    def _toggle_audio(self):
        self._audio_enabled = not self._audio_enabled
        self.cfg["activate_audio"] = self._audio_enabled
        save_config(self.cfg)

    def _schedule_meow(self):
        interval = random.randint(200, 600) * 1000
        self.root.after(interval, self._trigger_meow)

    def _trigger_meow(self):
        if not self._audio_enabled:
            self._schedule_meow()
            return

        self._is_meowing = True
        self.label.configure(image=self.frame_meow)

        def play():
            time.sleep(0.15)
            winsound.PlaySound(str(MEOW_SOUND_FILE), winsound.SND_FILENAME)

        threading.Thread(target=play, daemon=True).start()

        self.root.after(1500, self._end_meow)

    def _end_meow(self):
        self._is_meowing = False
        if self._is_idle:
            self.label.configure(image=self.frames_idle)
        else:
            self.label.configure(image=self.frames_tap[self._current_index])
        self._schedule_meow()

    def _build_frames(self):
        w = max(MIN_SIZE, int(self.base_idle.width * self._current_scale))
        h = max(MIN_SIZE, int(self.base_idle.height * self._current_scale))
        def clean(img):
            scaled = img.resize((w, h), Image.LANCZOS)
            if scaled.mode != "RGBA":
                scaled = scaled.convert("RGBA")
            *rgb, alpha = scaled.split()
            alpha = alpha.point(lambda v: 255 if v >= 200 else 0)
            scaled.putalpha(alpha)
            if self._is_upside_down:
                scaled = scaled.transpose(Image.ROTATE_180)
            return scaled

        self.frames_idle = ImageTk.PhotoImage(clean(self.base_idle))
        self.frames_tap = [ImageTk.PhotoImage(clean(img)) for img in self.base_tap]
        self.frame_meow = ImageTk.PhotoImage(clean(self.base_meow))

    def _show_idle(self):
        if not self._is_meowing:
            self.label.configure(image=self.frames_idle)

    def _setup_bindings(self):
        self._dx = self._dy = 0
        self.label.bind("<ButtonPress-1>", self._start_move)
        self.label.bind("<B1-Motion>", self._do_move)
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.label.bind(ev, self._on_mouse_wheel)
        self.root.bind("<Escape>", lambda e: self.close())

    def _start_keyboard_listener(self):
        self.listener = keyboard.Listener(on_press=self._on_key_press, daemon=True)
        self.listener.start()
        self._idle_after_id = self.root.after(IDLE_TIMEOUT_MS, self._go_idle)

    def _on_key_press(self, _):
        if self._is_meowing:
            return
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
        if not self._is_meowing:
            self.label.configure(image=(self.frames_idle if self._is_idle else self.frames_tap[self._current_index]))
        self._apply_window_size()

    def _on_mouse_wheel(self, ev):
        up = (ev.num == 4) or (getattr(ev, "delta", 0) > 0)
        factor = SCALE_STEP if up else 1/SCALE_STEP
        self._current_scale *= factor
        self._build_frames()
        if not self._is_meowing:
            self.label.configure(image=(self.frames_idle if self._is_idle else self.frames_tap[self._current_index]))
        self._apply_window_size()

    def _apply_window_size(self):
        w, h = self.frames_idle.width(), self.frames_idle.height()
        x, y = self.root.winfo_x(), self.root.winfo_y()
        self.root.geometry(f"{w}x{h}+{x}+{y}")

    def _start_move(self, e):
        self._dx, self._dy = e.x, e.y

    def _do_move(self, e):
        self.root.geometry(f"+{e.x_root - self._dx}+{e.y_root - self._dy}")

    def close(self):
        self.cfg["scale"] = self._current_scale
        self.cfg["upside_down"] = self._is_upside_down
        self.cfg["activate_audio"] = self._audio_enabled
        save_config(self.cfg)
        if hasattr(self, "tray"):
            self.tray.stop()
        if hasattr(self, "listener"):
            self.listener.stop()
        self.root.destroy()

if __name__ == "__main__":
    root = tk.Tk()
    app = BongoCatApp(root)
    root.mainloop()
