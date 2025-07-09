# bongocat.py
"""Always‑on‑top, borderless, **scroll‑to‑resize** Bongo Cat overlay for Windows 11.

Required PNGs (same folder):
  • frame_idle.png  – idle pose
  • frame1.png      – tap pose 1
  • frame2.png      – tap pose 2
  • bongoicon.png   – app logo (tray, window, installer)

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
import os, sys, threading, json, winreg
import tkinter as tk
import tkinter.messagebox as messagebox
from pathlib import Path
from PIL import Image, ImageTk  # pip install pillow
import pystray
from pynput import keyboard      # pip install pynput

# ───────────── LOGO & CONFIG ────────────── #
appdata = os.getenv("APPDATA") or str(Path.home() / "AppData" / "Roaming")
CONFIG_DIR  = Path(appdata) / "BongoCat"
CONFIG_FILE = CONFIG_DIR / "config.json"
# ensure config folder exists
try:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    print("✅ Created config dir at", CONFIG_DIR)
except Exception as e:
    print("❌ Failed to create config dir:", e)
    messagebox.showerror("Config Error", f"Could not create {CONFIG_DIR}:\n{e}")


LOGO_FILE = "bongoicon.png"

DEFAULTS = {
    "scale":     1.0,
    "autostart": False,
}

def load_config() -> dict:
    # load or fallback to defaults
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
        # Load preferences & assets
        self.cfg = load_config()
        self._current_scale = self.cfg.get("scale", 1.0)

        # Main window setup
        self.root = root
        self.root.configure(bg=TRANSPARENT_COLOR)
        self.root.attributes("-topmost", True)
        self.root.attributes("-transparentcolor", TRANSPARENT_COLOR)

        # Window icon (Alt-Tab/taskbar)
        try:
            ico_img = Image.open(Path(LOGO_FILE))
            ico = ImageTk.PhotoImage(ico_img)
            self.root.iconphoto(False, ico)
            self._window_icon_ref = ico
        except Exception:
            pass

        # Load sprites
        self.base_idle = Image.open(Path(IDLE_FRAME_FILE))
        self.base_tap  = [Image.open(Path(p)) for p in TAP_FRAME_FILES]

        # System tray icon & menu
        self._create_tray_icon()

        # Display label
        self.label = tk.Label(root, bg=TRANSPARENT_COLOR, bd=0, highlightthickness=0)
        self.label.pack()

        # State
        self.frames_idle: ImageTk.PhotoImage | None = None
        self.frames_tap: list[ImageTk.PhotoImage]  = []
        self._current_index = 0
        self._is_idle      = True

        # Initial draw
        w = max(MIN_SIZE, int(self.base_idle.width  * self._current_scale))
        h = max(MIN_SIZE, int(self.base_idle.height * self._current_scale))
        self._rebuild_scaled_frames(w, h)
        self._show_idle()

        # Position & borderless
        self.root.geometry(f"{self.frames_idle.width()}x{self.frames_idle.height()}+{START_POSITION[0]}+{START_POSITION[1]}")
        self.root.overrideredirect(True)

        # Drag binding
        self._dx = self._dy = 0
        self.label.bind("<ButtonPress-1>", self._start_move)
        self.label.bind("<B1-Motion>",   self._do_move)

        # Scroll resize binding
        self.label.bind("<MouseWheel>", self._on_mouse_wheel)
        self.label.bind("<Button-4>",  self._on_mouse_wheel)
        self.label.bind("<Button-5>",  self._on_mouse_wheel)

        # Keyboard hook & idle timer
        self.listener = keyboard.Listener(on_press=self._on_key_press, daemon=True)
        self.listener.start()
        self._idle_after_id: int | None = None
        self._schedule_idle()

        # Quit on Esc
        self.root.bind("<Escape>", lambda e: self.close())

    # ─── System tray icon & menu ─── #
    def _create_tray_icon(self):
        # Load logo for tray (fallback to idle frame)
        try:
            logo = Image.open(Path(LOGO_FILE))
        except Exception:
            logo = self.base_idle
        tray_img = logo.resize((16, 16), Image.LANCZOS)
        menu = pystray.Menu(
            pystray.MenuItem("Increase size", lambda icon, item: self.root.after(0, lambda: self._change_scale(0.1))),
            pystray.MenuItem("Decrease size", lambda icon, item: self.root.after(0, lambda: self._change_scale(-0.1))),
            pystray.MenuItem(
                "Start on boot",
                lambda icon, item: self.root.after(0, self._toggle_autostart_item),
                checked=lambda item: self.cfg.get("autostart", False)
            ),
            pystray.MenuItem("Open config folder", lambda icon, item: self._open_config_folder()),
            pystray.MenuItem("Exit", lambda icon, item: self.root.after(0, self.close))
        )
        self.tray = pystray.Icon("BongoCat", tray_img, "Bongo Cat", menu)
        threading.Thread(target=self.tray.run, daemon=True).start()

    def _open_config_folder(self):
        # Ensure it exists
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

    # ─── Scaling ─── #
    def _change_scale(self, delta: float):
        self._current_scale = max(0.1, self._current_scale + delta)
        w = max(MIN_SIZE, int(self.base_idle.width  * self._current_scale))
        h = max(MIN_SIZE, int(self.base_idle.height * self._current_scale))
        self._rebuild_scaled_frames(w, h)
        self._apply_window_size(self.frames_idle.width(), self.frames_idle.height())

    # ─── Keyboard / idle ─── #
    def _on_key_press(self, _key): self.root.after(0, self._handle_tap)
    def _handle_tap(self):
        if self._idle_after_id:
            self.root.after_cancel(self._idle_after_id)
            self._idle_after_id = None
        self._is_idle = False
        self._current_index ^= 1
        self.label.configure(image=self.frames_tap[self._current_index])
        self._schedule_idle()
    def _schedule_idle(self): self._idle_after_id = self.root.after(IDLE_TIMEOUT_MS, self._go_idle)
    def _go_idle(self): self._is_idle, self._show_idle(); self._idle_after_id = None

    # ─── Movement ─── #
    def _start_move(self, e): self._dx, self._dy = e.x, e.y
    def _do_move(self, e): self.root.geometry(f"+{e.x_root-self._dx}+{e.y_root-self._dy}")

    # ─── Wheel resize ─── #
    def _on_mouse_wheel(self, ev):
        up = (ev.num==4) or (getattr(ev,"delta",0)>0)
        self._current_scale *= (SCALE_STEP if up else 1/SCALE_STEP)
        w = max(MIN_SIZE,int(self.base_idle.width*self._current_scale))
        h = max(MIN_SIZE,int(self.base_idle.height*self._current_scale))
        self._rebuild_scaled_frames(w,h)
        self._apply_window_size(self.frames_idle.width(),self.frames_idle.height())
        self.label.configure(image=(self.frames_idle if self._is_idle else self.frames_tap[self._current_index]))

    # ─── Helper: window size ─── #
    def _apply_window_size(self,w,h): self.root.geometry(f"{w}x{h}+{self.root.winfo_x()}+{self.root.winfo_y()}")

    # ─── Sprite scaling ─── #
    def _rebuild_scaled_frames(self,tgt_w,tgt_h):
        TH=200
        def clean(img):
            w,h=img.size; r=max(1e-3,min(tgt_w/w,tgt_h/h)); s=img.resize((int(w*r),int(h*r)),Image.LANCZOS)
            if s.mode!="RGBA": s=s.convert("RGBA")
            *c,alpha=s.split(); alpha=alpha.point(lambda v:255 if v>=TH else 0); s.putalpha(alpha); return s
        ni=ImageTk.PhotoImage(clean(self.base_idle)); nt=[ImageTk.PhotoImage(clean(i)) for i in self.base_tap]
        self.label.configure(image=ni,width=ni.width(),height=ni.height()); self.frames_idle=ni; self.frames_tap=nt

    def _show_idle(self): self.label.configure(image=self.frames_idle)

    # ─── Cleanup ─── #
    def close(self):
        self.cfg["scale"] = self._current_scale; save_config(self.cfg)
        if hasattr(self,"tray"): self.tray.stop()
        self.listener.stop(); self.root.destroy()

if __name__ == "__main__":
    root=tk.Tk(); BongoCatApp(root); root.mainloop()
