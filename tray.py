import ctypes

import pystray
from PIL import Image, ImageDraw

import status
from paths import logo_path
from version import get_version

_WM_LBUTTONUP = 0x0202
_WM_RBUTTONUP = 0x0205


def _icon_class(on_click):
    """pystray.Icon where any click opens the Scribob panel.

    There is deliberately no context menu: everything the old right-click
    menu offered lives in the panel, so both buttons lead to the same place.
    """

    class PanelIcon(pystray.Icon):
        def __call__(self):
            on_click()

        def _on_notify(self, wparam, lparam):
            if lparam in (_WM_LBUTTONUP, _WM_RBUTTONUP):
                # Make our process the foreground one, so the panel is
                # allowed to take focus (and to hide again when it loses it).
                try:
                    ctypes.windll.user32.SetForegroundWindow(self._hwnd)
                except Exception:
                    pass
                on_click()

    return PanelIcon


class Tray:
    def __init__(self, on_click):
        self._label = f"Scribob v{get_version()}"
        self._images = self._build_images()
        self._current = self._images["normal"]
        self.icon = _icon_class(on_click)("Scribob", self._current, self._label)

    @staticmethod
    def _build_images():
        base = Image.open(logo_path()).convert("RGBA").resize((64, 64), Image.LANCZOS)

        paused = base.convert("LA").convert("RGBA")
        paused.putalpha(base.getchannel("A").point(lambda a: int(a * 0.5)))

        listening = base.copy()
        draw = ImageDraw.Draw(listening)
        draw.ellipse((38, 38, 63, 63), fill=(255, 255, 255, 255))
        draw.ellipse((42, 42, 59, 59), fill=(220, 53, 56, 255))

        return {"normal": base, "paused": paused, "listening": listening}

    def run(self):
        self.icon.run()

    def stop(self):
        try:
            self.icon.stop()
        except Exception:
            pass

    def set_state(self, state):
        if state == status.DISABLED:
            image = self._images["paused"]
        elif state == status.LISTENING:
            image = self._images["listening"]
        else:
            image = self._images["normal"]
        try:
            self.icon.title = f"{self._label} — {status.LABELS.get(state, state)}"
            if image is not self._current:
                self._current = image
                self.icon.icon = image
        except Exception:
            pass
