import os
import threading
import urllib.request
from pathlib import Path

from logger import log
from paths import models_dir

MODEL_FILENAME = "qwen2.5-3b-instruct-q4_k_m.gguf"
MODEL_URL = (
    "https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF/resolve/main/"
    + MODEL_FILENAME
)

# Presets are prompts applied to the raw dictated transcript before injection.
DEFAULT_PRESETS = {
    "resume": (
        "Tu reçois la transcription brute d'une dictée orale en français. "
        "Réécris-la en supprimant les hésitations, répétitions, digressions et "
        "le blabla, pour ne garder que l'essentiel du message. Garde le même "
        "sens et le même point de vue (ne réponds pas au texte, reformule-le). "
        "Réponds uniquement avec le texte final, sans commentaire ni guillemets."
    ),
    "propre": (
        "Tu reçois la transcription brute d'une dictée orale en français. "
        "Corrige la grammaire, la ponctuation et les hésitations pour obtenir "
        "un texte fluide et bien écrit, sans raccourcir le contenu ni changer "
        "le sens. Réponds uniquement avec le texte final, sans commentaire ni "
        "guillemets."
    ),
    "compte_rendu": (
        "Tu reçois la transcription brute d'une dictée orale en français. "
        "Transforme-la en compte-rendu clair et structuré (phrases courtes, "
        "puces si pertinent), en ne gardant que les points essentiels. "
        "Réponds uniquement avec le texte final, sans commentaire ni "
        "guillemets."
    ),
}

PRESET_LABELS = {
    "resume": "Résumé essentiel (retire le blabla)",
    "propre": "Reformulation propre (rien de supprimé)",
    "compte_rendu": "Compte-rendu structuré",
}


class PostProcessor:
    """Optional local LLM pass that cleans up / summarizes a transcript.

    The model is loaded lazily on first use so a disabled or unused
    post-processor costs nothing at startup.
    """

    def __init__(self, config):
        self.config = config
        self._lock = threading.Lock()
        self._llm = None
        self._load_error = None

    def model_path(self) -> Path:
        name = self.config.get("postprocess_model") or MODEL_FILENAME
        return models_dir() / name

    def is_model_available(self) -> bool:
        return self.model_path().exists()

    def download_model(self, progress_callback=None):
        """Download the GGUF model to the models/ folder. Blocking; run off the UI thread."""
        dest = self.model_path()
        tmp = dest.with_suffix(dest.suffix + ".part")

        req = urllib.request.Request(MODEL_URL, headers={"User-Agent": "Scribob"})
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
        log.info("Modèle de post-traitement téléchargé : %s", dest)

    def _ensure_loaded(self):
        if self._llm is not None:
            return True
        with self._lock:
            if self._llm is not None:
                return True
            path = self.model_path()
            if not path.exists():
                self._load_error = f"Modèle introuvable : {path}"
                return False
            try:
                from llama_cpp import Llama

                log.info("Chargement du modèle de post-traitement : %s", path)
                self._llm = Llama(
                    model_path=str(path),
                    n_ctx=4096,
                    n_threads=max(1, (os.cpu_count() or 4) - 1),
                    verbose=False,
                )
                return True
            except Exception as exc:
                self._load_error = str(exc)
                log.exception("Impossible de charger le modèle de post-traitement: %s", exc)
                return False

    def process(self, text, preset_key=None):
        """Return the post-processed text, or the original text on any failure."""
        if not text:
            return text
        if not self._ensure_loaded():
            log.warning("Post-traitement ignoré : %s", self._load_error)
            return text

        presets = dict(DEFAULT_PRESETS)
        presets.update(self.config.get("postprocess_presets") or {})
        key = preset_key or self.config.get("postprocess_preset", "resume")
        system_prompt = presets.get(key, DEFAULT_PRESETS["resume"])

        try:
            out = self._llm.create_chat_completion(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": text},
                ],
                temperature=0.2,
                max_tokens=1024,
            )
            result = out["choices"][0]["message"]["content"].strip()
            return result or text
        except Exception as exc:
            log.exception("Erreur pendant le post-traitement LLM: %s", exc)
            return text
