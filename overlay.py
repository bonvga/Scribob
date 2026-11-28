"""The on-screen pill shown while dictating: a small rounded capsule at the
bottom of the screen with a colored dot, a word, and a live waveform while
listening. It never takes focus, so the text still lands in the right app.
"""
import queue
import threading
import tkinter as tk
import tkinter.font as tkfont
from collections import deque

from PIL import Image, ImageDraw, ImageTk

import status
from theme import work_area

# Pixels of exactly this color are see-through, which gives the pill its
# rounded shape. Nearly black, so anti-aliased edges blend in invisibly.
_KEY = "#010203"
_KEY_RGB = (1, 2, 3)
_PILL_RGB = (32, 32, 32)
_TEXT = "#f3f3f3"
_BAR = "#e6e6e6"

_STYLES = {
    status.LISTENING: ((255, 95, 87), "Écoute"),
    status.TRANSCRIBING: ((96, 205, 255), "Transcription…"),
    status.POSTPROCESSING: ((180, 160, 255), "Mise en forme…"),
    status.ERROR: ((255, 95, 87), "Erreur · voir Scribob.log"),
}

_BARS = 16


class Overlay:
    def __init__(self, enabled=True):
        self.enabled = enabled
        self._commands = queue.Queue()
        self._ready = threading.Event()
        self._levels = deque([0.0] * _BARS, maxlen=_BARS)
        self._smoothed = 0.0
        self._state = None
        self._images = {}
        self._thread = threading.Thread(target=self._run, daemon=True, name="Overlay")
        self._thread.start()
        self._ready.wait(timeout=3)

    # --- Thread-safe API ---------------------------------------------------------

    def show(self, state):
        if self.enabled:
            self._commands.put(("show", state))

    def set_level(self, value):
        if self.enabled:
            self._commands.put(("level", value))

    def hide(self):
        self._commands.put(("hide", None))

    def destroy(self):
        self._commands.put(("destroy", None))

    # --- Tk thread ----------------------------------------------------------------------

    def _run(self):
        try:
            self.root = tk.Tk()
            self.root.withdraw()
            self.root.overrideredirect(True)
            self.root.attributes("-topmost", True)
            self.root.configure(bg=_KEY)
            try:
                self.root.attributes("-transparentcolor", _KEY)
                self.root.attributes("-alpha", 0.96)
            except Exception:
                pass
            self._scale = max(1.0, self.root.winfo_fpixels("1i") / 96.0)
            self._font = tkfont.Font(root=self.root, family="Segoe UI Semibold", size=10)
            self.canvas = tk.Canvas(self.root, bg=_KEY, highlightthickness=0, bd=0)
            self.canvas.pack()
            self._ready.set()
            self.root.after(40, self._drain)
            self.root.mainloop()
        except Exception as exc:
            print(f"Overlay indisponible: {exc}")
            self._ready.set()

    def _px(self, value):
        return int(round(value * self._scale))

    def _drain(self):
        level_changed = False
        try:
            while True:
                command, value = self._commands.get_nowait()
                if command == "show":
                    self._show_now(value)
                elif command == "hide":
                    self._state = None
                    self.root.withdraw()
                elif command == "level":
                    self._push_level(value)
                    level_changed = True
                elif command == "destroy":
                    self.root.destroy()
                    return
        except queue.Empty:
            pass
        if level_changed and self._state == status.LISTENING:
            self._draw_bars()
        self.root.after(40, self._drain)

    def _push_level(self, value):
        value = max(0.0, min(1.0, value))
        # Fast attack, slower decay: reads as a natural level meter.
        rate = 0.6 if value > self._smoothed else 0.25
        self._smoothed += (value - self._smoothed) * rate
        self._levels.append(self._smoothed)

    def _pill(self, width, height, dot_rgb):
        key = (width, height, dot_rgb)
        image = self._images.get(key)
        if image is None:
            factor = 4
            w, h = width * factor, height * factor
            img = Image.new("RGB", (w, h), _KEY_RGB)
            draw = ImageDraw.Draw(img)
            draw.rounded_rectangle((0, 0, w - 1, h - 1), radius=h // 2, fill=_PILL_RGB)
            r = self._px(4) * factor
            cx, cy = self._px(18) * factor, h // 2
            draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=dot_rgb)
            img = img.resize((width, height), Image.LANCZOS)
            image = ImageTk.PhotoImage(img, master=self.root)
            self._images[key] = image
        return image

    def _show_now(self, state):
        if not self.enabled or state not in _STYLES:
            self.root.withdraw()
            return
        dot_rgb, label = _STYLES[state]
        if state != self._state and state == status.LISTENING:
            self._levels.extend([0.0] * _BARS)
            self._smoothed = 0.0
        self._state = state

        px = self._px
        height = px(36)
        text_x = px(32)
        text_w = self._font.measure(label)
        width = text_x + text_w + px(18)
        if state == status.LISTENING:
            self._bars_x = width - px(4)
            width = self._bars_x + _BARS * px(4) + px(16)

        canvas = self.canvas
        canvas.delete("all")
        canvas.configure(width=width, height=height)
        canvas.create_image(0, 0, image=self._pill(width, height, dot_rgb), anchor="nw")
        canvas.create_text(text_x, height // 2, text=label, fill=_TEXT,
                           font=self._font, anchor="w")
        self._bar_ids = []
        if state == status.LISTENING:
            for i in range(_BARS):
                x = self._bars_x + i * px(4)
                self._bar_ids.append(
                    canvas.create_rectangle(x, 0, x + px(2), 0, fill=_BAR, width=0))
            self._draw_bars()

        left, top, right, bottom = work_area(self.root)
        x = left + (right - left - width) // 2
        y = bottom - height - px(28)
        self.root.geometry(f"{width}x{height}+{x}+{y}")
        self.root.deiconify()

    def _draw_bars(self):
        px = self._px
        height = px(36)
        low, high = px(2), px(18)
        for item, level in zip(self._bar_ids, self._levels):
            # Room noise sits around 0.2; spread speech over the full height.
            amount = max(0.0, min(1.0, (level - 0.2) / 0.6))
            bar = low + (high - low) * amount
            x0, _, x1, _ = self.canvas.coords(item)
            self.canvas.coords(item, x0, (height - bar) / 2, x1, (height + bar) / 2)
