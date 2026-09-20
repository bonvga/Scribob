import pystray
from PIL import Image, ImageDraw


class Tray:
    def __init__(self, callbacks):
        self.callbacks = callbacks
        self.icon = pystray.Icon(
            "LocalDictation",
            self._icon_image(),
            "Local Dictation",
            menu=pystray.Menu(
                pystray.MenuItem("🎙️ Prêt", self._noop, enabled=False),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Paramètres…", self._settings),
                pystray.MenuItem("Quitter", self._quit),
            ),
        )

    @staticmethod
    def _icon_image():
        im = Image.new("RGBA", (64, 64), (32, 32, 32, 255))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((18, 8, 46, 48), radius=12, outline="white", width=4)
        d.arc((10, 26, 54, 58), 0, 180, fill="white", width=4)
        d.line((25, 58, 39, 58), fill="white", width=4)
        return im

    def run(self):
        self.icon.run()

    def set_title(self, status):
        try:
            self.icon.title = f"Local Dictation — {status}"
        except Exception:
            pass

    def _noop(self, icon, item):
        pass

    def _settings(self, icon, item):
        self.callbacks["settings"]()

    def _quit(self, icon, item):
        self.callbacks["quit"]()
        icon.stop()
