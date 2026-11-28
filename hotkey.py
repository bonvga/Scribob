"""Hotkey parsing, display and capture.

Hotkeys are stored as `keyboard` library key names joined by "+", e.g.
"ctrl+space". Names are compared lowercased: the library reports "A" rather
than "a" while Shift is held.
"""

_MODIFIER_WORDS = {"ctrl", "control", "shift", "maj", "alt", "gr", "windows", "win"}

# Keys that make sense on their own; anything else needs a modifier, or
# typing that key normally would start a dictation.
_STANDALONE = {
    "pause", "scroll lock", "insert", "menu", "apps", "print screen",
    "num lock", "caps lock",
}

_LABELS = {
    "ctrl": "Ctrl", "left ctrl": "Ctrl", "right ctrl": "Ctrl droite",
    "shift": "Maj", "left shift": "Maj", "right shift": "Maj droite",
    "alt": "Alt", "left alt": "Alt", "right alt": "Alt droite", "alt gr": "Alt Gr",
    "windows": "Win", "left windows": "Win", "right windows": "Win droite",
    "space": "Espace", "enter": "Entrée", "esc": "Échap", "tab": "Tab",
    "backspace": "Retour arr.", "delete": "Suppr", "insert": "Inser",
    "caps lock": "Verr. Maj", "page up": "Page préc.", "page down": "Page suiv.",
    "home": "Début", "end": "Fin", "up": "↑", "down": "↓", "left": "←", "right": "→",
    "print screen": "Impr. écran", "scroll lock": "Arrêt défil.", "pause": "Pause",
    "menu": "Menu", "apps": "Menu",
}

DEFAULT_HOTKEY = "ctrl+space"


def normalize(value):
    return "+".join(parse(value)) or DEFAULT_HOTKEY


def parse(value):
    value = str(value or "").strip().lower()
    return [part.strip() for part in value.replace("-", "+").split("+") if part.strip()]


def is_modifier(name):
    return any(word in _MODIFIER_WORDS for word in name.lower().split())


def _is_function_key(name):
    return name.startswith("f") and name[1:].isdigit()


def validate(parts):
    """Return None if `parts` is a usable hotkey, else a French error message."""
    if not parts:
        return "Aucune touche détectée."
    if any(is_modifier(p) for p in parts):
        return None
    if len(parts) == 1 and (_is_function_key(parts[0]) or parts[0] in _STANDALONE):
        return None
    return "Ajoutez Ctrl, Alt, Maj ou Win : seule, cette touche se déclencherait en tapant."


def labels(value):
    """Human-readable key labels, e.g. "ctrl+space" -> ["Ctrl", "Espace"]."""
    out = []
    for part in parse(value):
        label = _LABELS.get(part)
        if label is None:
            label = part.upper() if len(part) <= 3 else part.capitalize()
        out.append(label)
    return out


def describe(value):
    return " + ".join(labels(value))


class HotkeyCapture:
    """Records the next key combination typed anywhere.

    Fed from the global keyboard hook. The combination is complete once every
    key pressed has been released; Escape on its own cancels. `on_done` gets
    the hotkey string, or None when cancelled.
    """

    def __init__(self, on_done):
        self._on_done = on_done
        self._order = []
        self._down = set()
        self.done = False

    def feed(self, name, is_down):
        if self.done:
            return
        if is_down:
            if name == "esc" and not self._down:
                self._finish(None)
                return
            if name not in self._order:
                self._order.append(name)
            self._down.add(name)
            return
        self._down.discard(name)
        if self._order and not self._down:
            modifiers = [p for p in self._order if is_modifier(p)]
            others = [p for p in self._order if not is_modifier(p)]
            self._finish("+".join(modifiers + others))

    def cancel(self):
        self.done = True

    def _finish(self, value):
        self.done = True
        self._on_done(value)
