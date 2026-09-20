import threading
import time

import keyboard
import pyperclip


def inject_text(text, prepend_space=False):
    text = text.strip()
    if not text:
        return

    if prepend_space and not text.startswith((" ", "\n", "\t")):
        text = " " + text

    try:
        previous = pyperclip.paste()
    except Exception:
        previous = None

    pyperclip.copy(text)
    time.sleep(0.05)
    keyboard.press_and_release("ctrl+v")

    # Let the target application consume Ctrl+V before restoring clipboard.
    if previous is not None:
        threading.Timer(0.55, _restore_clipboard, args=(previous,)).start()


def _restore_clipboard(previous):
    try:
        pyperclip.copy(previous)
    except Exception:
        pass
