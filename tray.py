from datetime import datetime

import pystray
from PIL import Image

from paths import logo_path

MAX_PREVIEW_LENGTH = 40


class Tray:
    def __init__(self, callbacks):
        self.callbacks = callbacks
        self.icon = pystray.Icon(
            "Scribob",
            self._icon_image(),
            "Scribob",
            menu=pystray.Menu(self._menu_items),
        )

    @staticmethod
    def _icon_image():
        return Image.open(logo_path()).convert("RGBA").resize((64, 64), Image.LANCZOS)

    def run(self):
        self.icon.run()

    def set_title(self, status):
        try:
            self.icon.title = f"Scribob — {status}"
        except Exception:
            pass

    def refresh_history(self):
        try:
            self.icon.update_menu()
        except Exception:
            pass

    def _menu_items(self):
        yield pystray.MenuItem("🎙️ Prêt", self._noop, enabled=False)
        yield pystray.Menu.SEPARATOR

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

    def _settings(self, icon, item):
        self.callbacks["settings"]()

    def _quit(self, icon, item):
        self.callbacks["quit"]()
        icon.stop()
