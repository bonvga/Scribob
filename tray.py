import ctypes
from ctypes import wintypes
from datetime import datetime

import pystray
from PIL import Image

from paths import logo_path
from version import get_version

MAX_PREVIEW_LENGTH = 40


def _icon_class():
    """pystray.Icon, patched so a left click opens the context menu too.

    By default pystray (on Windows) only pops the menu on right click; a
    left click merely activates a "default" menu item, and since none of
    ours is marked default, it would otherwise do nothing. Falls back to
    the stock class if pystray's private win32 helpers ever change shape.
    """
    try:
        from pystray._util import win32
    except ImportError:
        return pystray.Icon

    class LeftClickIcon(pystray.Icon):
        def _on_notify(self, wparam, lparam):
            if lparam not in (win32.WM_LBUTTONUP, win32.WM_RBUTTONUP):
                return
            if not self._menu_handle:
                return

            # TrackPopupMenuEx does not behave unless our systray window is
            # the foreground window.
            win32.SetForegroundWindow(self._hwnd)

            point = wintypes.POINT()
            win32.GetCursorPos(ctypes.byref(point))

            hmenu, descriptors = self._menu_handle
            index = win32.TrackPopupMenuEx(
                hmenu,
                win32.TPM_RIGHTALIGN | win32.TPM_BOTTOMALIGN
                | win32.TPM_RETURNCMD,
                point.x,
                point.y,
                self._menu_hwnd,
                None)
            if index > 0:
                descriptors[index - 1](self)

    return LeftClickIcon


class Tray:
    def __init__(self, callbacks):
        self.callbacks = callbacks
        self._label = f"Scribob v{get_version()}"
        try:
            self.icon = _icon_class()(
                "Scribob",
                self._icon_image(),
                self._label,
                menu=pystray.Menu(self._menu_items),
            )
        except Exception:
            self.icon = pystray.Icon(
                "Scribob",
                self._icon_image(),
                self._label,
                menu=pystray.Menu(self._menu_items),
            )

    @staticmethod
    def _icon_image():
        return Image.open(logo_path()).convert("RGBA").resize((64, 64), Image.LANCZOS)

    def run(self):
        self.icon.run()

    def set_title(self, status):
        try:
            self.icon.title = f"{self._label} — {status}"
        except Exception:
            pass

    def refresh_menu(self):
        try:
            self.icon.update_menu()
        except Exception:
            pass

    def _menu_items(self):
        yield pystray.MenuItem(self._label, self._noop, enabled=False)
        yield pystray.Menu.SEPARATOR

        enabled = self.callbacks["is_enabled"]()
        status = "🎙️ Prêt" if enabled else "⏸️ Désactivé"
        yield pystray.MenuItem(status, self._noop, enabled=False)

        toggle_label = "Désactiver la transcription" if enabled else "Activer la transcription"
        yield pystray.MenuItem(toggle_label, self._toggle_enabled)
        yield pystray.Menu.SEPARATOR

        if enabled:
            entries = self.callbacks["get_history"]()
            for entry in entries:
                yield pystray.MenuItem(
                    self._format_label(entry), self._copy_handler(entry["text"])
                )
            if entries:
                yield pystray.Menu.SEPARATOR
                yield pystray.MenuItem("Vider l'historique", self._clear_history)
                yield pystray.Menu.SEPARATOR

        yield pystray.MenuItem("Paramètres…", self._settings)
        yield pystray.MenuItem("Quitter", self._quit)

    @staticmethod
    def _format_label(entry):
        try:
            stamp = datetime.fromisoformat(entry["timestamp"]).strftime("%H:%M:%S")
        except Exception:
            stamp = "??:??:??"
        preview = " ".join(entry["text"].split())
        if len(preview) > MAX_PREVIEW_LENGTH:
            preview = preview[:MAX_PREVIEW_LENGTH].rstrip() + "…"
        return f"{stamp}  {preview}".replace("&", "&&")

    def _copy_handler(self, text):
        def handler(icon, item):
            self.callbacks["copy"](text)

        return handler

    def _clear_history(self, icon, item):
        self.callbacks["clear_history"]()

    def _noop(self, icon, item):
        pass

    def _toggle_enabled(self, icon, item):
        self.callbacks["toggle_enabled"]()

    def _settings(self, icon, item):
        self.callbacks["settings"]()

    def _quit(self, icon, item):
        self.callbacks["quit"]()
        icon.stop()
