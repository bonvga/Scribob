import gc
import tempfile
import threading
from pathlib import Path

import soundfile as sf

from cuda_runtime import setup_cuda_dlls
from logger import log
from paths import models_dir

setup_cuda_dlls()

from faster_whisper import WhisperModel  # noqa: E402


def _wanted(config):
    return (
        config.get("model", "large-v3-turbo"),
        config.get("device", "cuda"),
        config.get("compute_type", "float16"),
    )


class Transcriber:
    def __init__(self, config):
        self._wanted = _wanted(config)
        self.model_name, self.device, self.compute_type = self._wanted
        self.beam_size = int(config.get("beam_size", 5))
        self._lock = threading.Lock()
        self.model = None
        self.load()

    def reconfigure(self, config):
        """Take new settings into account.

        Returns True when the model itself changed: the caller then unloads
        and reloads it, once no transcription is running.
        """
        self.beam_size = int(config.get("beam_size", 5))
        wanted = _wanted(config)
        if wanted == self._wanted:
            return False
        self._wanted = wanted
        return True

    def load(self):
        """Load the Whisper model if it isn't already in memory. Blocking."""
        with self._lock:
            if self.model is not None:
                return
            # Start from the configured device each time, so a past fallback
            # to CPU doesn't stick once CUDA works again.
            self.model_name, self.device, self.compute_type = self._wanted
            download_root = str(models_dir())

            log.info("Chargement de Whisper : %s / %s / %s",
                     self.model_name, self.device, self.compute_type)

            try:
                self.model = WhisperModel(
                    self.model_name,
                    device=self.device,
                    compute_type=self.compute_type,
                    download_root=download_root,
                )
            except Exception as exc:
                if self.device == "cuda":
                    # Several times slower: worth a trace with the real cause.
                    log.warning("Whisper ne peut pas utiliser la carte graphique (%s) : "
                                "repli sur le processeur.", exc, exc_info=True)
                    self.device = "cpu"
                    self.compute_type = "int8"
                    self.model = WhisperModel(
                        self.model_name,
                        device="cpu",
                        compute_type="int8",
                        download_root=download_root,
                    )
                else:
                    raise
            log.info("Modèle Whisper chargé (%s, %s)", self.device, self.compute_type)

    @property
    def is_loaded(self):
        return self.model is not None

    def unload(self):
        """Release the Whisper model (and its VRAM) from memory."""
        with self._lock:
            if self.model is None:
                return
            self.model = None
            gc.collect()
            log.info("Modèle Whisper déchargé")

    def transcribe(self, audio, language="fr", initial_prompt=None, hotwords=None):
        # Hold our own reference: a concurrent unload() must not pull the
        # model out from under this transcription.
        model = self.model
        if model is None:
            self.load()
            model = self.model

        path = Path(tempfile.mkstemp(suffix=".wav")[1])
        try:
            sf.write(str(path), audio, 16000, subtype="PCM_16")
            segments, _ = model.transcribe(
                str(path),
                language=language or None,
                vad_filter=True,
                beam_size=self.beam_size,
                condition_on_previous_text=False,
                initial_prompt=initial_prompt or None,
                hotwords=hotwords or None,
                temperature=0.0,
                vad_parameters={
                    "min_silence_duration_ms": 500,
                },
            )
            return "".join(segment.text for segment in segments).strip()
        finally:
            try:
                path.unlink()
            except OSError:
                pass
