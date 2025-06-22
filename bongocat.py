# bongocat.py
"""A tiny always‑on‑top **resizable** Bongo Cat overlay for Windows 11.

Files needed in the same folder:
    frame_idle.png   – idle pose
    frame1.png       – tap pose 1
    frame2.png       – tap pose 2

Run with:
    python bongocat.py

‑ Every key‑press toggles between the two tap frames.
‑ After *IDLE_TIMEOUT_MS* of no keys, the cat returns to the idle frame.
‑ Drag any edge to resize; the sprites scale smoothly.
"""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from time import monotonic

from PIL import Image, ImageTk  # pip install pillow
from pynput import keyboard      # pip install pynput

# ---------------------------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------------------------
IDLE_FRAME_FILE = "frame_idle.png"
TAP_FRAME_FILES = ["frame1.png", "frame2.png"]
IDLE_TIMEOUT_MS = 3000               # milliseconds until idle
START_POSITION = (100, 100)          # initial window position
WINDOW_OPACITY = 1.0                 # 0..1 (1 = opaque)
TRANSPARENT_COLOR = "magenta"        # punched‑out background colour
# ---------------------------------------------------------------------------


class BongoCatApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Bongo Cat")
        self.root.configure(bg=TRANSPARENT_COLOR)
        self.root.attributes("-topmost", True)
        self.root.attributes("-alpha", WINDOW_OPACITY)
        self.root.attributes("-transparentcolor", TRANSPARENT_COLOR)

        # Load source images (PIL) so we can scale later
        self.base_idle = Image.open(Path(IDLE_FRAME_FILE))
        self.base_tap = [Image.open(Path(p)) for p in TAP_FRAME_FILES]

        # Widget that will hold the current frame
        self.label = tk.Label(
            root,
            bg=TRANSPARENT_COLOR,
            borderwidth=0,
            highlightthickness=0,
        )
        self.label.pack()

        # Tk PhotoImages at current size
        self.frames_idle: ImageTk.PhotoImage | None = None
        self.frames_tap: list[ImageTk.PhotoImage] = []
        self._current_index = 0  # tap frame toggle
        self._is_idle = True

        # Build initial images at native resolution
        self._rebuild_scaled_frames(*self.base_idle.size)
        self._show_idle()

        # Drag‑to‑move
        self._dx = self._dy = 0
        self.label.bind("<ButtonPress-1>", self._start_move)
        self.label.bind("<B1-Motion>", self._do_move)

        # Esc quits
        self.root.bind("<Escape>", lambda _e: self.close())

        # Resizable window – adjust sprites on size change
        self.root.resizable(True, True)
        self.root.bind("<Configure>", self._on_configure)

        # Start position
        self.root.geometry(f"+{START_POSITION[0]}+{START_POSITION[1]}")

        # Global keyboard hook
        self.listener = keyboard.Listener(on_press=self._on_key_press, daemon=True)
        self.listener.start()

        # Idle timer
        self._idle_after_id: int | None = None
        self._last_key_ts = monotonic()
        self._schedule_idle()

    # ------------------------------------------------------------------
    # Keyboard & idle handling
    # ------------------------------------------------------------------
    def _on_key_press(self, _key):
        # Listener thread → hand off to Tk thread
        self.root.after(0, self._handle_tap)

    def _handle_tap(self):
        if self._idle_after_id is not None:
            self.root.after_cancel(self._idle_after_id)
            self._idle_after_id = None

        self._is_idle = False
        self._current_index ^= 1
        self.label.configure(image=self.frames_tap[self._current_index])
        self._last_key_ts = monotonic()
        self._schedule_idle()

    def _schedule_idle(self):
        self._idle_after_id = self.root.after(IDLE_TIMEOUT_MS, self._go_idle)

    def _go_idle(self):
        self._is_idle = True
        self.label.configure(image=self.frames_idle)
        self._idle_after_id = None

    # ------------------------------------------------------------------
    # Window movement
    # ------------------------------------------------------------------
    def _start_move(self, event):
        self._dx, self._dy = event.x, event.y

    def _do_move(self, event):
        x = event.x_root - self._dx
        y = event.y_root - self._dy
        self.root.geometry(f"+{x}+{y}")

    # ------------------------------------------------------------------
    # Resizing – rebuild scaled versions of frames
    # ------------------------------------------------------------------
    def _on_configure(self, event):
        # Ignore configure events that are only moves
        if event.width == self.label.winfo_width() and event.height == self.label.winfo_height():
            return
        self._rebuild_scaled_frames(event.width, event.height)
        # Refresh currently shown frame immediately to keep reference alive
        if self._is_idle:
            self._show_idle()
        else:
            self.label.configure(image=self.frames_tap[self._current_index])

    def _rebuild_scaled_frames(self, target_w: int, target_h: int):
        if target_w <= 0 or target_h <= 0:
            return

        def _scale(img: Image.Image):
            w, h = img.size
            ratio = min(target_w / w, target_h / h)
            return img.resize((int(w * ratio), int(h * ratio)), Image.LANCZOS)

        # Build fresh PhotoImages
        new_idle = ImageTk.PhotoImage(_scale(self.base_idle))
        new_tap = [ImageTk.PhotoImage(_scale(img)) for img in self.base_tap]

        # Swap references AFTER creating them, so old images stay alive
        self.frames_idle = new_idle
        self.frames_tap = new_tap

        # Apply new image and resize label to fit
        self.label.configure(
            image=self.frames_idle,
            width=self.frames_idle.width(),
            height=self.frames_idle.height(),
        )

    def _show_idle(self):
        self.label.configure(image=self.frames_idle)

    # ------------------------------------------------------------------
    def close(self):
        self.listener.stop()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = BongoCatApp(root)
    root.mainloop()
