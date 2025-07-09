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

from PIL import Image, ImageTk  # pip install pillow
from pynput import keyboard      # pip install pynput

# ───────────── CONFIG ────────────── #
IDLE_FRAME_FILE = "frame_idle.png"
TAP_FRAME_FILES = ["frame1.png", "frame2.png"]
IDLE_TIMEOUT_MS = 3000               # ms to idle
START_POSITION = (100, 100)          # screen coords
TRANSPARENT_COLOR = "magenta"        # key colour (keep out of sprites!)
MIN_SIZE = 64                        # px lower bound for width/height
SCALE_STEP = 1.1                     # mouse‑wheel scaling factor
# ─────────────────────────────────── #


class BongoCatApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.configure(bg=TRANSPARENT_COLOR)
        self.root.attributes("-topmost", True)
        self.root.attributes("-transparentcolor", TRANSPARENT_COLOR)

        # ─── Load sprites ─── #
        self.base_idle = Image.open(Path(IDLE_FRAME_FILE))
        self.base_tap = [Image.open(Path(p)) for p in TAP_FRAME_FILES]

        # Display widget
        self.label = tk.Label(root, bg=TRANSPARENT_COLOR, borderwidth=0, highlightthickness=0)
        self.label.pack()

        # Initial state
        self.frames_idle: ImageTk.PhotoImage | None = None
        self.frames_tap: list[ImageTk.PhotoImage] = []
        self._current_index = 0
        self._is_idle = True
        self._current_scale = 1.0  # overall scale multiplier

        # Build first set of images
        self._rebuild_scaled_frames(self.base_idle.width, self.base_idle.height)
        self._show_idle()

        # Position window then remove borders
        self._apply_window_size(self.frames_idle.width(), self.frames_idle.height())
        self.root.overrideredirect(True)

        # Movement
        self._dx = self._dy = 0
        self.label.bind("<ButtonPress-1>", self._start_move)
        self.label.bind("<B1-Motion>", self._do_move)

        # Wheel resize
        self.label.bind("<MouseWheel>", self._on_mouse_wheel)  # Windows
        self.label.bind("<Button-4>", self._on_mouse_wheel)    # Linux scroll up
        self.label.bind("<Button-5>", self._on_mouse_wheel)    # Linux scroll down

        # Keyboard hook & idle timer
        self.listener = keyboard.Listener(on_press=self._on_key_press, daemon=True)
        self.listener.start()
        self._idle_after_id: int | None = None
        self._schedule_idle()

        # Esc quits
        self.root.bind("<Escape>", lambda _e: self.close())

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

        target_w = max(MIN_SIZE, int(self.base_idle.width * self._current_scale))
        target_h = max(MIN_SIZE, int(self.base_idle.height * self._current_scale))

        # Rebuild sprites & resize window
        self._rebuild_scaled_frames(target_w, target_h)
        self._apply_window_size(self.frames_idle.width(), self.frames_idle.height())

        # Refresh current frame
        self.label.configure(image=self.frames_idle if self._is_idle else self.frames_tap[self._current_index])

    # ─── Helper: set window size keeping top‑left ─── #
    def _apply_window_size(self, w: int, h: int):
        self.root.geometry(f"{w}x{h}+{self.root.winfo_x()}+{self.root.winfo_y()}")

    # ─── Sprite scaling ─── #
    def _rebuild_scaled_frames(self, target_w: int, target_h: int):
        """Scale sprites, then hard‑threshold alpha to prevent pink fringe."""
        ALPHA_THRESHOLD = 200  # 0‑255

        def _scale_and_clean(img):
            w, h = img.size
            ratio = min(target_w / w, target_h / h)
            if ratio <= 0:
                ratio = 1
            scaled = img.resize((int(w * ratio), int(h * ratio)), Image.LANCZOS)
            if scaled.mode != "RGBA":
                scaled = scaled.convert("RGBA")
            *rgb, alpha = scaled.split()
            alpha = alpha.point(lambda v: 255 if v >= ALPHA_THRESHOLD else 0)
            scaled.putalpha(alpha)
            return scaled

        new_idle = ImageTk.PhotoImage(_scale_and_clean(self.base_idle))
        new_tap = [ImageTk.PhotoImage(_scale_and_clean(img)) for img in self.base_tap]

        # Swap label to live image, then update refs
        self.label.configure(image=new_idle, width=new_idle.width(), height=new_idle.height())
        self.frames_idle = new_idle
        self.frames_tap = new_tap

    def _show_idle(self):
        self.label.configure(image=self.frames_idle)

    # ─── Cleanup ─── #
    def close(self):
        self.listener.stop()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = BongoCatApp(root)
    root.mainloop()
