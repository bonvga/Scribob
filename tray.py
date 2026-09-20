import pystray
from PIL import Image

from paths import logo_path


class Tray:
    def __init__(self, callbacks):
        self.callbacks = callbacks
        self.icon = pystray.Icon(
            "Scribob",
            self._icon_image(),
            "Scribob",
            menu=pystray.Menu(
                pystray.MenuItem("🎙️ Prêt", self._noop, enabled=False),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Paramètres…", self._settings),
                pystray.MenuItem("Quitter", self._quit),
            ),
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

    def _noop(self, icon, item):
        pass

    def _settings(self, icon, item):
        self.callbacks["settings"]()

    def _quit(self, icon, item):
        self.callbacks["quit"]()
        icon.stop()
