"""Application states, shared by the tray icon, the overlay and the panel."""

READY = "ready"
LISTENING = "listening"
TRANSCRIBING = "transcribing"
POSTPROCESSING = "postprocessing"
DISABLED = "disabled"
LOADING = "loading"
ERROR = "error"

LABELS = {
    READY: "Prêt",
    LISTENING: "Écoute…",
    TRANSCRIBING: "Transcription…",
    POSTPROCESSING: "Mise en forme…",
    DISABLED: "En pause",
    LOADING: "Chargement du modèle…",
    ERROR: "Erreur",
}

# States worth the on-screen overlay: the user is actively dictating.
OVERLAY_STATES = (LISTENING, TRANSCRIBING, POSTPROCESSING, ERROR)
