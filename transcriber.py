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


class Transcriber:
    def __init__(self, config):
        self.model_name = config.get("model", "large-v3-turbo")
        self.device = config.get("device", "cuda")
        self.compute_type = config.get("compute_type", "float16")
        self.beam_size = int(config.get("beam_size", 5))
        self._lock = threading.Lock()
        self.model = None
        self.load()

    def load(self):
        """Load the Whisper model if it isn't already in memory. Blocking."""
        with self._lock:
            if self.model is not None:
                return
            download_root = str(models_dir())

            print(
                f"Chargement de Whisper: "
                f"{self.model_name} / {self.device} / {self.compute_type}"
            )

            try:
                self.model = WhisperModel(
                    self.model_name,
                    device=self.device,
                    compute_type=self.compute_type,
                    download_root=download_root,
                )
            except Exception:
                if self.device == "cuda":
                    print("CUDA indisponible. Repli automatique sur CPU.")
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
            log.info("Modèle Whisper chargé")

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
        if self.model is None:
            self.load()

        path = Path(tempfile.mkstemp(suffix=".wav")[1])
        try:
            sf.write(str(path), audio, 16000, subtype="PCM_16")
            segments, _ = self.model.transcribe(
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
