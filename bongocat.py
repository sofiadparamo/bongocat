# bongocat.py
"""Always‑on‑top, borderless (no shadow), **resizable** Bongo Cat overlay for Windows 11.

Required PNGs (same folder):
  • frame_idle.png  – idle pose
  • frame1.png      – tap pose 1
  • frame2.png      – tap pose 2

Run: `python bongocat.py`

Controls
────────
• Tap **any key** ⇒ cat alternates between the two tap frames.
• No keys for *IDLE_TIMEOUT_MS* ⇒ cat returns to idle.
• Drag the cat to move the window.
• Drag the little triangle at the bottom‑right to resize the sprite.
• Hit **Esc** while the window is focused to quit.
"""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from time import monotonic

from PIL import Image, ImageTk  # pip install pillow
from pynput import keyboard      # pip install pynput

# ---------------------------- CONFIG ------------------------------------ #
IDLE_FRAME_FILE = "frame_idle.png"
TAP_FRAME_FILES = ["frame1.png", "frame2.png"]
IDLE_TIMEOUT_MS = 3000               # milliseconds → idle
START_POSITION = (100, 100)          # screen coords
TRANSPARENT_COLOR = "magenta"        # chroma‑key colour (must NOT appear in cat)
MIN_SIZE = 64                        # px – stop shrinking below this
GRIP_SIZE = 18                       # px – resize grip square
# ------------------------------------------------------------------------ #


class BongoCatApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        # Window appearance (do NOT set -alpha, that hid the window)
        self.root.configure(bg=TRANSPARENT_COLOR)
        self.root.attributes("-topmost", True)
        self.root.attributes("-transparentcolor", TRANSPARENT_COLOR)

        # ---------------- Load sprites ---------------------------------- #
        self.base_idle = Image.open(Path(IDLE_FRAME_FILE))
        self.base_tap = [Image.open(Path(p)) for p in TAP_FRAME_FILES]

        # Widget to show frames
        self.label = tk.Label(root, bg=TRANSPARENT_COLOR, borderwidth=0, highlightthickness=0)
        self.label.pack()

        # Build initial PhotoImages
        self.frames_idle: ImageTk.PhotoImage | None = None
        self.frames_tap: list[ImageTk.PhotoImage] = []
        self._current_index = 0
        self._is_idle = True
        w0, h0 = self.base_idle.size
        self._rebuild_scaled_frames(w0, h0)
        self._show_idle()

        # Place window at start position & correct size **before** removing borders
        self.root.geometry(f"{w0}x{h0}+{START_POSITION[0]}+{START_POSITION[1]}")
        self.root.update_idletasks()  # ensure geometry is applied

        # Now strip title bar & shadow (doing it earlier made the window invisible on some Win 11 builds)
        self.root.overrideredirect(True)

        # ---------------- Movement ------------------------------------- #
        self._dx = self._dy = 0
        self.label.bind("<ButtonPress-1>", self._start_move)
        self.label.bind("<B1-Motion>", self._do_move)

        # ---------------- Resize grip ---------------------------------- #
        self.grip = tk.Label(root, bg=TRANSPARENT_COLOR, cursor="size_nw_se")
        self.grip.place(relx=1.0, rely=1.0, anchor="se", width=GRIP_SIZE, height=GRIP_SIZE)
        self.grip.bind("<ButtonPress-1>", self._start_resize)
        self.grip.bind("<B1-Motion>", self._do_resize)

        # React to window resizes to keep grip anchored
        self.root.bind("<Configure>", self._on_configure)

        # ---------------- Keyboard hook & idle ------------------------- #
        self.listener = keyboard.Listener(on_press=self._on_key_press, daemon=True)
        self.listener.start()

        self._idle_after_id: int | None = None
        self._schedule_idle()

        # Esc quits
        self.root.bind("<Escape>", lambda _e: self.close())

    # ---------------- Key handling / idle ----------------------------- #
    def _on_key_press(self, _key):
        self.root.after(0, self._handle_tap)

    def _handle_tap(self):
        if self._idle_after_id is not None:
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

    # ---------------- Movement ---------------------------------------- #
    def _start_move(self, event):
        self._dx, self._dy = event.x, event.y

    def _do_move(self, event):
        self.root.geometry(f"+{event.x_root - self._dx}+{event.y_root - self._dy}")

    # ---------------- Resizing ---------------------------------------- #
    def _start_resize(self, event):
        self._orig_w = self.root.winfo_width()
        self._orig_h = self.root.winfo_height()
        self._orig_x = event.x_root
        self._orig_y = event.y_root

    def _do_resize(self, event):
        dw = event.x_root - self._orig_x
        dh = event.y_root - self._orig_y
        new_w = max(MIN_SIZE, self._orig_w + dw)
        new_h = max(MIN_SIZE, self._orig_h + dh)
        self.root.geometry(f"{new_w}x{new_h}+{self.root.winfo_x()}+{self.root.winfo_y()}")
        # <Configure> will trigger rescaling

    def _on_configure(self, _event):
        # keep grip glued to bottom‑right
        self.grip.place(relx=1.0, rely=1.0, anchor="se")

    # ---------------- Image helpers ----------------------------------- #
    def _rebuild_scaled_frames(self, target_w: int, target_h: int):
        if target_w <= 0 or target_h <= 0:
            return

        def _scale(img):
            w, h = img.size
            ratio = min(target_w / w, target_h / h)
            return img.resize((int(w * ratio), int(h * ratio)), Image.LANCZOS)

        self.frames_idle = ImageTk.PhotoImage(_scale(self.base_idle))
        self.frames_tap = [ImageTk.PhotoImage(_scale(img)) for img in self.base_tap]
        self.label.configure(image=self.frames_idle, width=self.frames_idle.width(), height=self.frames_idle.height())

    def _show_idle(self):
        self.label.configure(image=self.frames_idle)

    # ---------------- Cleanup ----------------------------------------- #
    def close(self):
        self.listener.stop()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = BongoCatApp(root)
    root.mainloop()
