"""The short tones that mark dictation: listening starts, stops, text ready.

They are rendered here rather than played with winsound.Beep(). Since
Windows 7, Beep() is emulated by the system sounds agent. Recorded in
loopback, that emulation plays only half the requested length, starts at
full level with no fade, and cuts off in the middle of a cycle at -5 dBFS.
Those hard edges make the tones click and crackle.

Each tone here gets a soft attack and release, plus a little silence on
both sides so the output device has woken up before the tone and nothing
cuts it short. They play through PlaySound on a worker thread, one after
the other, so the keyboard hook never waits for a sound to finish.
"""
import io
import queue
import threading
import wave
import winsound

import numpy as np

from logger import log

_RATE = 48000  # Windows' usual shared-mode rate: no resampling on most devices
_VOLUME = 0.35  # peak, about -9 dBFS
_ATTACK_MS = 5
_RELEASE_MS = 20
_PAD_MS = 20


def _render(freq, ms):
    """A WAV file, in memory, of a `ms`-long sine at `freq` Hz with soft edges."""
    n = int(_RATE * ms / 1000)
    tone = np.sin(2 * np.pi * freq * np.arange(n) / _RATE)

    envelope = np.ones(n)
    attack = int(_RATE * _ATTACK_MS / 1000)
    release = int(_RATE * _RELEASE_MS / 1000)
    envelope[:attack] = 0.5 - 0.5 * np.cos(np.pi * np.arange(attack) / attack)
    envelope[-release:] = 0.5 + 0.5 * np.cos(np.pi * np.arange(1, release + 1) / release)

    pad = np.zeros(int(_RATE * _PAD_MS / 1000))
    samples = np.concatenate([pad, _VOLUME * tone * envelope, pad])

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(_RATE)
        wav.writeframes(np.round(samples * 32767).astype("<i2").tobytes())
    return buffer.getvalue()


START = _render(880, 70)
END = _render(660, 60)
READY = _render(1040, 70)

_queue = queue.Queue(maxsize=4)
_worker = None
_worker_lock = threading.Lock()


def play(sound):
    """Play one of the tones above in the background, after any already queued."""
    global _worker
    with _worker_lock:
        if _worker is None:
            _worker = threading.Thread(target=_run, daemon=True, name="Sounds")
            _worker.start()
    try:
        _queue.put_nowait(sound)
    except queue.Full:
        pass  # tones are piling up (hotkey hammered): skip this one


def _run():
    while True:
        sound = _queue.get()
        try:
            # SND_MEMORY can't be combined with SND_ASYNC, hence this thread.
            winsound.PlaySound(sound, winsound.SND_MEMORY | winsound.SND_NODEFAULT)
        except Exception as exc:
            log.warning("Son de notification impossible: %s", exc)
