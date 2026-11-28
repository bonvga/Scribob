"""Text-to-speech with Piper: local French voices, downloaded on demand.

Piper runs on the CPU through ONNX Runtime (already shipped for Whisper's
VAD), so speaking costs no VRAM. A voice is a pair of files, the ONNX model
and its JSON config, stored in models/piper/. Voices are loaded lazily, on
first use, and freed with unload() when Scribob is paused.
"""
import gc
import os
import threading
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import sounddevice as sd

from logger import log
from paths import models_dir

VOICES_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
DEFAULT_VOICE = "fr_FR-siwis-medium"
SAMPLE_TEXT = (
    "Bonjour, je suis Scribob. Voici un aperçu de ma voix pour lire vos textes "
    "à voix haute."
)

# Speaking rate presets: Piper's length_scale is the inverse of the speed.
SPEEDS = (
    (0.8, "Lent"),
    (1.0, "Normal"),
    (1.2, "Rapide"),
    (1.4, "Très rapide"),
)


@dataclass(frozen=True)
class Voice:
    """One choice offered to the user: a Piper model, and a speaker in it."""

    id: str          # "model" or "model:speaker", as stored in config
    model: str       # Piper voice key, e.g. "fr_FR-siwis-medium"
    speaker: str | None
    label: str
    size_mb: int


# The French voices worth offering. fr_FR-mls-medium (125 anonymous speakers)
# and the *-low variants of siwis/mls are left out: they add noise to the list
# without adding a distinct, better voice.
VOICES = (
    Voice("fr_FR-siwis-medium", "fr_FR-siwis-medium", None,
          "Siwis · voix féminine (recommandée)", 63),
    Voice("fr_FR-upmc-medium:jessica", "fr_FR-upmc-medium", "jessica",
          "Jessica · voix féminine", 77),
    Voice("fr_FR-upmc-medium:pierre", "fr_FR-upmc-medium", "pierre",
          "Pierre · voix masculine", 77),
    Voice("fr_FR-tom-medium", "fr_FR-tom-medium", None,
          "Tom · voix masculine", 64),
    Voice("fr_FR-gilles-low", "fr_FR-gilles-low", None,
          "Gilles · voix masculine, plus légère", 63),
)
VOICES_BY_ID = {voice.id: voice for voice in VOICES}


def find_voice(voice_id):
    """The Voice for a config value; the default one if it is unknown."""
    return VOICES_BY_ID.get(voice_id or "", VOICES_BY_ID[DEFAULT_VOICE])


def voices_dir() -> Path:
    path = models_dir() / "piper"
    path.mkdir(parents=True, exist_ok=True)
    return path


def model_files(model):
    """(onnx path, json config path) of a Piper voice model."""
    base = voices_dir() / f"{model}.onnx"
    return base, base.with_name(base.name + ".json")


def is_downloaded(model):
    return all(path.exists() and path.stat().st_size > 0 for path in model_files(model))


def downloaded_models():
    """Piper models from the catalog that are present on disk, in catalog order."""
    seen = []
    for voice in VOICES:
        if voice.model not in seen and is_downloaded(voice.model):
            seen.append(voice.model)
    return seen


def _model_url(model, extension):
    # fr_FR-siwis-medium -> fr/fr_FR/siwis/medium/fr_FR-siwis-medium.onnx
    lang_code, name, quality = model.split("-", 2)
    family = lang_code.split("_")[0]
    return f"{VOICES_URL}{family}/{lang_code}/{name}/{quality}/{model}{extension}"


class Synthesizer:
    """Piper voices, local playback, and synthesis for the Wyoming server."""

    def __init__(self, config):
        self.config = config
        self._lock = threading.Lock()
        self._voices = {}  # model key -> PiperVoice
        self._play_lock = threading.Lock()
        self._playback = None  # the running _Playback, if any

    # --- Voices on disk -----------------------------------------------------------

    @property
    def voice(self):
        return find_voice(self.config.get("tts_voice"))

    def is_voice_available(self, voice=None):
        return is_downloaded((voice or self.voice).model)

    def download(self, voice=None, progress_callback=None):
        """Download a voice to models/piper/. Blocking; run off the UI thread."""
        model = (voice or self.voice).model
        onnx_path, json_path = model_files(model)
        # The small config first, so a failure there costs nothing; the model
        # last, since its presence is what marks the voice as downloaded.
        self._fetch(_model_url(model, ".onnx.json"), json_path)
        self._fetch(_model_url(model, ".onnx"), onnx_path, progress_callback)
        log.info("Voix Piper téléchargée : %s", model)

    @staticmethod
    def _fetch(url, dest, progress_callback=None):
        tmp = dest.with_suffix(dest.suffix + ".part")
        req = urllib.request.Request(url, headers={"User-Agent": "Scribob"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            total = int(resp.headers.get("Content-Length", 0))
            done = 0
            with open(tmp, "wb") as f:
                while True:
                    chunk = resp.read(1024 * 256)
                    if not chunk:
                        break
                    f.write(chunk)
                    done += len(chunk)
                    if progress_callback:
                        progress_callback(done, total)
        os.replace(tmp, dest)

    # --- Loading ----------------------------------------------------------------------

    def load(self, model=None):
        """Load a voice model (the chosen one by default) if not in memory yet."""
        return self._load(model or self.voice.model)

    def _load(self, model):
        voice = self._voices.get(model)
        if voice is not None:
            return voice
        with self._lock:
            voice = self._voices.get(model)
            if voice is not None:
                return voice
            onnx_path, json_path = model_files(model)
            if not onnx_path.exists():
                raise FileNotFoundError(f"Voix non téléchargée : {model}")
            from piper import PiperVoice

            log.info("Chargement de la voix Piper : %s", model)
            voice = PiperVoice.load(onnx_path, json_path, use_cuda=False)
            self._voices[model] = voice
            return voice

    def is_loaded(self, voice=None):
        return (voice or self.voice).model in self._voices

    def unload(self):
        """Release every loaded voice from memory."""
        self.stop(wait=True)
        with self._lock:
            if not self._voices:
                return
            self._voices = {}
            gc.collect()
            log.info("Voix Piper déchargées")

    # --- Synthesis ----------------------------------------------------------------------

    def synthesize(self, text, model=None, speaker=None, speed=None):
        """Yield (sample_rate, int16 samples) per sentence, as they are generated.

        `model` and `speaker` default to the voice chosen in the settings;
        `speed` to the configured speaking rate.
        """
        from piper import SynthesisConfig

        if model is None:
            model, speaker = self.voice.model, self.voice.speaker
        voice = self._load(model)
        text = " ".join((text or "").split())
        if not text:
            return

        if speed is None:
            speed = float(self.config.get("tts_speed", 1.0) or 1.0)
        syn_config = SynthesisConfig(length_scale=1.0 / max(0.25, speed))
        if speaker is not None:
            speaker_id = voice.config.speaker_id_map.get(speaker)
            if speaker_id is None and str(speaker).isdigit():
                speaker_id = int(speaker)
            syn_config.speaker_id = speaker_id

        for chunk in voice.synthesize(text, syn_config=syn_config):
            yield chunk.sample_rate, chunk.audio_int16_array

    # --- Local playback ----------------------------------------------------------------

    @property
    def is_speaking(self):
        playback = self._playback
        return playback is not None and playback.active

    def speak(self, text, on_done=None):
        """Read `text` aloud on the default output device, in the background.

        Interrupts what is already being read. `on_done(error)` runs on the
        playback thread when reading ends, with None or the error message.
        Never blocks: the interrupted reading winds down on its own thread.
        """
        with self._play_lock:
            self.stop(wait=False)
            playback = _Playback(self, text, on_done)
            self._playback = playback
            playback.start()

    def stop(self, wait=False):
        """Stop reading aloud, if reading.

        With `wait`, return only once the playback thread has ended (it may be
        finishing a voice load or a sentence): unload() needs the voice free.
        """
        playback = self._playback
        if playback is not None:
            playback.cancel()
            if wait and playback is not threading.current_thread():
                playback.join(timeout=5)


class _Playback(threading.Thread):
    def __init__(self, synthesizer, text, on_done):
        super().__init__(daemon=True, name="Speak")
        self._synthesizer = synthesizer
        self._text = text
        self._on_done = on_done
        self._cancelled = threading.Event()
        self._stream = None

    @property
    def active(self):
        return self.is_alive() and not self._cancelled.is_set()

    def cancel(self):
        self._cancelled.set()
        stream = self._stream
        if stream is not None:
            try:
                stream.abort()
            except Exception:
                pass

    def run(self):
        error = None
        try:
            for rate, samples in self._synthesizer.synthesize(self._text):
                if self._cancelled.is_set():
                    break
                if self._stream is None:
                    self._stream = sd.OutputStream(samplerate=rate, channels=1,
                                                   dtype="int16")
                    self._stream.start()
                    if self._cancelled.is_set():
                        break
                # A short pause between sentences, as a reader would.
                pause = np.zeros(int(rate * 0.18), dtype=np.int16)
                self._stream.write(np.concatenate([samples, pause]))
        except Exception as exc:
            if not self._cancelled.is_set():
                log.exception("Lecture à voix haute impossible: %s", exc)
                error = str(exc)
        finally:
            stream, self._stream = self._stream, None
            if stream is not None:
                try:
                    if not self._cancelled.is_set():
                        stream.stop()  # let the last buffer play out
                    stream.close()
                except Exception:
                    pass
            if self._on_done is not None:
                try:
                    self._on_done(error)
                except Exception:
                    pass
