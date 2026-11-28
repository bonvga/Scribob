"""Settings tab. Every change is saved and applied immediately."""
import threading
import time
import tkinter as tk
from tkinter import ttk

import sounddevice as sd

import hotkey
import status
from logger import log
from postprocessor import PRESET_LABELS
from synthesizer import SAMPLE_TEXT, SPEEDS, VOICES, find_voice
from widgets import ScrollFrame, Switch, autowrap, card, divider, keycaps
from wyoming_server import DEFAULT_PORT, STT, local_ip

DEFAULT_MIC = "Micro par défaut de Windows"

LANGUAGES = (
    (None, "Détection automatique"),
    ("fr", "Français"),
    ("en", "Anglais"),
    ("es", "Espagnol"),
    ("de", "Allemand"),
    ("it", "Italien"),
    ("pt", "Portugais"),
    ("nl", "Néerlandais"),
    ("pl", "Polonais"),
    ("ru", "Russe"),
    ("uk", "Ukrainien"),
    ("ar", "Arabe"),
    ("zh", "Chinois"),
    ("ja", "Japonais"),
)

MODELS = (
    ("large-v3-turbo", "large-v3-turbo · rapide et précis (recommandé)"),
    ("large-v3", "large-v3 · le plus précis, plus lent"),
    ("medium", "medium · équilibré"),
    ("small", "small · léger"),
    ("base", "base · très léger"),
)

MODES = (("push_to_talk", "Maintenir"), ("toggle", "Mains libres"))
MODE_HINTS = {
    "push_to_talk": "Gardez le raccourci enfoncé pendant que vous parlez, "
                    "relâchez pour écrire le texte.",
    "toggle": "Appuyez une fois pour démarrer, une seconde fois pour écrire le texte. "
              "Le silence n'arrête pas l'écoute.",
}


def list_microphones(current=None):
    """(device index or None, name) pairs for input devices.

    PortAudio lists every device once per Windows audio API; keep only the
    API of the default input device (MME, which resamples to 16 kHz) so each
    microphone appears once.
    """
    items = [(None, DEFAULT_MIC)]
    try:
        devices = sd.query_devices()
        default_input = sd.default.device[0]
        host_api = devices[default_input]["hostapi"] if default_input >= 0 else None
    except Exception as exc:
        log.warning("Liste des micros indisponible: %s", exc)
        return items
    for index, device in enumerate(devices):
        if device.get("max_input_channels", 0) <= 0:
            continue
        name = device["name"]
        if host_api is not None and device["hostapi"] != host_api and index != current:
            continue
        if "mappeur de sons" in name.lower() or "sound mapper" in name.lower():
            continue
        items.append((index, name))
    if current is not None and current not in [i for i, _ in items]:
        items.append((current, f"Périphérique n° {current} (introuvable)"))
    return items


class SettingsPage:
    def __init__(self, panel, parent):
        self.panel = panel
        self.app = panel.app
        self.theme = panel.theme
        c = self.theme.c
        self.frame = tk.Frame(parent, bg=c["bg"])
        self.scroll = ScrollFrame(self.frame, self.theme)
        self.scroll.pack(fill="both", expand=True)
        self._sections = {}
        self._vars = {}
        self._capturing = False
        self._capture_ended = 0.0
        self._downloading = False
        self._download_error = None
        self._prompt_job = None
        self._hotkey_error_job = None
        self._microphones = []
        self._voice_downloading = False
        self._voice_download_error = None
        self._ip = None
        self._build()

    # --- Page protocol -------------------------------------------------------------

    def refresh(self):
        self._refresh_microphones()
        self._render_hotkey()
        self._ip = local_ip()
        self._port.set(str(self.app.config.get("wyoming_port") or DEFAULT_PORT))
        self.tick()

    def tick(self):
        self._refresh_whisper_status()
        self._refresh_ai_status()
        self._refresh_voice_status()
        self._refresh_wyoming_status()

    def on_hide(self):
        self._cancel_capture()
        self._flush_prompt()
        self._flush_port()

    def on_escape(self):
        # The global hook may have already ended the capture on this very
        # Escape press; it must not also close the panel.
        if self._capturing or time.monotonic() - self._capture_ended < 0.5:
            self._cancel_capture()
            return True
        return False

    @property
    def capturing(self):
        return self._capturing

    def reveal(self, section):
        label = self._sections.get(section)
        if label is not None:
            self.scroll.scroll_into_view(label)

    # --- Layout helpers -------------------------------------------------------------------

    def _section(self, key, title):
        theme = self.theme
        c, px = theme.c, theme.px
        label = tk.Label(self.scroll.body, text=title, font=theme.fonts["section"],
                         fg=c["text"], bg=c["bg"], anchor="w")
        label.pack(fill="x", padx=px(16), pady=(px(18) if self._sections else px(12), px(6)))
        self._sections[key] = label
        box = card(self.scroll.body, theme, fill="x", padx=px(16))
        box.rows = 0
        return box

    def _row(self, box, title, description=None, stacked=False):
        """A settings row: title and description, and a frame for the control."""
        theme = self.theme
        c, px, f = theme.c, theme.px, theme.fonts
        surface = c["surface"]
        if box.rows:
            divider(box, theme)
        box.rows += 1
        row = tk.Frame(box, bg=surface)
        row.pack(fill="x", padx=px(14), pady=px(11))
        texts = tk.Frame(row, bg=surface)
        control = tk.Frame(row, bg=surface)
        if stacked:
            texts.pack(fill="x")
            control.pack(fill="x", pady=(px(8), 0))
        else:
            control.pack(side="right", padx=(px(12), 0))
            texts.pack(side="left", fill="x", expand=True)
        autowrap(tk.Label(texts, text=title, font=f["body"], fg=c["text"], bg=surface,
                          anchor="w", justify="left")).pack(fill="x")
        desc = None
        if description is not None:
            desc = autowrap(tk.Label(texts, text=description, font=f["small"],
                                     fg=c["text_muted"], bg=surface, anchor="w",
                                     justify="left"))
            desc.pack(fill="x", pady=(px(1), 0))
        return control, desc

    def _switch_row(self, box, key, title, description=None, default=True, var=None):
        control, _ = self._row(box, title, description)
        if var is None:
            var = tk.BooleanVar(master=self.frame,
                                value=bool(self.app.config.get(key, default)))
        Switch(control, self.theme, var, bg=self.theme.c["surface"],
               command=lambda: self._save({key: var.get()})).pack()
        self._vars[key] = var
        return var

    def _combo(self, parent, values, current, on_select, width=None):
        var = tk.StringVar(master=self.frame, value=current)
        options = {"width": width} if width else {}
        combo = ttk.Combobox(parent, textvariable=var, values=values, state="readonly",
                             **options)
        if width:
            combo.pack(side="right")
        else:
            combo.pack(fill="x")

        def selected(event):
            combo.selection_clear()
            on_select(var.get())

        combo.bind("<<ComboboxSelected>>", selected)
        return var, combo

    def _status_line(self, parent):
        theme = self.theme
        c, px, f = theme.c, theme.px, theme.fonts
        line = tk.Frame(parent, bg=c["surface"])
        dot = tk.Label(line, text="●", font=f["small"], bg=c["surface"])
        dot.pack(side="left", anchor="n")
        text = autowrap(tk.Label(line, font=f["small"], fg=c["text_muted"],
                                 bg=c["surface"], anchor="w", justify="left"))
        text.pack(side="left", fill="x", expand=True, padx=(px(5), 0))
        return line, dot, text

    # --- Build ------------------------------------------------------------------------------

    def _build(self):
        config = self.app.config
        theme = self.theme
        c, px, f = theme.c, theme.px, theme.fonts
        surface = c["surface"]

        # Dictée
        box = self._section("dictation", "Dictée")
        self._hotkey_control, self._hotkey_desc = self._row(
            box, "Raccourci", "Fonctionne depuis n'importe quelle application.",
            stacked=True)

        mode_control, self._mode_desc = self._row(
            box, "Mode", MODE_HINTS.get(config.get("mode", "push_to_talk")), stacked=True)
        self._mode = tk.StringVar(master=self.frame, value=config.get("mode", "push_to_talk"))
        segments = tk.Frame(mode_control, bg=surface)
        segments.pack(fill="x")
        segments.columnconfigure(tuple(range(len(MODES))), weight=1, uniform="mode")
        for column, (value, label) in enumerate(MODES):
            ttk.Radiobutton(
                segments, text=label, value=value, variable=self._mode,
                style="Segment.Toolbutton", command=self._on_mode,
            ).grid(row=0, column=column, sticky="ew")

        mic_control, _ = self._row(box, "Microphone", stacked=True)
        self._mic_var, self._mic_combo = self._combo(
            mic_control, [], DEFAULT_MIC, self._on_microphone)

        # Transcription
        box = self._section("transcription", "Transcription")
        language_control, _ = self._row(box, "Langue parlée")
        current = config.get("language", "fr")
        languages = list(LANGUAGES)
        if current not in [code for code, _ in languages]:
            languages.append((current, str(current)))
        self._languages = languages
        self._combo(
            language_control, [name for _, name in languages],
            next(name for code, name in languages if code == current),
            self._on_language, width=20)

        model_control, _ = self._row(box, "Modèle de reconnaissance", stacked=True)
        models = list(MODELS)
        current = config.get("model", "large-v3-turbo")
        if current not in [name for name, _ in models]:
            models.append((current, current))
        self._models = models
        self._combo(model_control, [label for _, label in models],
                    next(label for name, label in models if name == current),
                    self._on_model)
        line, self._whisper_dot, self._whisper_text = self._status_line(model_control)
        line.pack(fill="x", pady=(px(6), 0))

        # Mise en forme IA
        box = self._section("ai", "Mise en forme par IA")
        self._switch_row(
            box, "postprocess_enabled", "Mettre en forme chaque dictée",
            "Un modèle local retravaille le texte avant de l'écrire. Rien ne quitte "
            "votre PC.", var=self.panel.ai_var)
        style_control, _ = self._row(box, "Style de mise en forme", stacked=True)
        keys = list(PRESET_LABELS)
        current = config.get("postprocess_preset", "resume")
        self._combo(style_control, [PRESET_LABELS[k] for k in keys],
                    PRESET_LABELS.get(current, PRESET_LABELS[keys[0]]), self._on_preset)

        ai_control, _ = self._row(box, "Modèle IA local", stacked=True)
        line, self._ai_dot, self._ai_text = self._status_line(ai_control)
        line.pack(fill="x")
        self._download_row = tk.Frame(ai_control, bg=surface)
        self._download_button = ttk.Button(
            self._download_row, text="Télécharger le modèle (≈ 2 Go)",
            command=self._download)
        self._download_button.pack(side="left")
        self._progress = ttk.Progressbar(
            ai_control, style="Accent.Horizontal.TProgressbar", maximum=100)

        # Synthèse vocale
        box = self._section("tts", "Synthèse vocale")
        voice_control, _ = self._row(
            box, "Voix", "Une voix française locale (Piper) pour lire vos dictées à voix "
                         "haute. Home Assistant peut aussi l'utiliser.", stacked=True)
        self._voice_var, _ = self._combo(
            voice_control, [v.label for v in VOICES],
            find_voice(config.get("tts_voice")).label, self._on_voice)
        line, self._voice_dot, self._voice_text = self._status_line(voice_control)
        line.pack(fill="x", pady=(px(6), 0))
        self._voice_download_row = tk.Frame(voice_control, bg=surface)
        self._voice_download_button = ttk.Button(
            self._voice_download_row, command=self._download_voice)
        self._voice_download_button.pack(side="left")
        self._voice_progress = ttk.Progressbar(
            voice_control, style="Accent.Horizontal.TProgressbar", maximum=100)

        speed_control, _ = self._row(box, "Débit")
        speed = float(config.get("tts_speed", 1.0) or 1.0)
        nearest = min(SPEEDS, key=lambda item: abs(item[0] - speed))
        self._combo(speed_control, [label for _, label in SPEEDS], nearest[1],
                    self._on_speed, width=12)

        sample_control, _ = self._row(box, "Essayer la voix", "Lit une phrase d'exemple.")
        self._sample_button = ttk.Button(sample_control, text="Écouter",
                                         command=self._toggle_sample)
        self._sample_button.pack()

        # Home Assistant
        box = self._section("wyoming", "Home Assistant")
        self._switch_row(
            box, "wyoming_enabled", "Serveur Wyoming",
            "Home Assistant peut utiliser la reconnaissance vocale (Whisper) et la "
            "synthèse vocale de Scribob, depuis votre réseau local.", default=False)
        status_control, _ = self._row(
            box, "Connexion",
            "Home Assistant détecte Scribob tout seul. Sinon, ajoutez l'intégration "
            "« Wyoming Protocol » avec l'hôte et le port ci-dessous.", stacked=True)
        line, self._wyoming_dot, self._wyoming_text = self._status_line(status_control)
        line.pack(fill="x")
        self._switch_row(
            box, "wyoming_zeroconf", "Découverte automatique",
            "Annonce Scribob sur le réseau local (mDNS) pour que Home Assistant le "
            "propose de lui-même.")
        port_control, _ = self._row(
            box, "Port", f"{DEFAULT_PORT} par défaut. Le pare-feu Windows peut demander "
                         "d'autoriser Scribob au premier démarrage du serveur.")
        self._port = tk.StringVar(master=self.frame,
                                  value=str(config.get("wyoming_port") or DEFAULT_PORT))
        port_entry = ttk.Entry(port_control, textvariable=self._port, width=7,
                               justify="center")
        port_entry.pack()
        port_entry.bind("<FocusOut>", lambda e: self._flush_port(), add="+")
        port_entry.bind("<Return>", lambda e: self._flush_port())

        # Pendant la dictée
        box = self._section("feedback", "Pendant la dictée")
        self._switch_row(box, "overlay", "Indicateur à l'écran",
                         "Une pastille discrète en bas de l'écran pendant l'écoute "
                         "et la transcription.")
        self._switch_row(box, "sound_start", "Son au début de l'écoute")
        self._switch_row(box, "sound_end", "Son à la fin de l'écoute")
        self._switch_row(box, "sound_ready", "Son quand le texte est prêt")

        # Général
        box = self._section("general", "Général")
        self._switch_row(box, "prepend_space", "Ajouter un espace avant le texte",
                         "Pratique pour enchaîner plusieurs dictées dans une même phrase.",
                         default=False)
        self._switch_row(box, "autostart", "Lancer Scribob au démarrage de Windows",
                         default=False)

        # Avancé
        box = self._section("advanced", "Avancé")
        beam_control, _ = self._row(
            box, "Précision de la recherche (beam size)",
            "Plus élevé : un peu plus précis, mais plus lent. 5 par défaut.")
        self._combo(beam_control, [str(n) for n in range(1, 11)],
                    str(int(config.get("beam_size", 5))),
                    lambda v: self._save({"beam_size": int(v)}), width=4)

        prompt_control, _ = self._row(
            box, "Prompt initial",
            "Un exemple de texte qui oriente le style de la transcription : "
            "ponctuation, tournures, termes.", stacked=True)
        self._prompt = tk.StringVar(master=self.frame, value=config.get("initial_prompt") or "")
        prompt_entry = ttk.Entry(prompt_control, textvariable=self._prompt)
        prompt_entry.pack(fill="x")
        self._prompt.trace_add("write", lambda *a: self._schedule_prompt_save())
        prompt_entry.bind("<FocusOut>", lambda e: self._flush_prompt(), add="+")
        prompt_entry.bind("<Return>", lambda e: self._flush_prompt())

        autowrap(tk.Label(
            self.scroll.body, text="Les réglages sont enregistrés et appliqués "
                                   "automatiquement.",
            font=f["small"], fg=c["text_faint"], bg=c["bg"], justify="center",
        )).pack(fill="x", padx=px(16), pady=(px(14), px(18)))

    # --- Saving ------------------------------------------------------------------------------

    def _save(self, changes, message="Réglage enregistré"):
        try:
            self.app.update_config(changes)
        except Exception as exc:
            log.exception("Impossible d'enregistrer les réglages: %s", exc)
            self.panel.flash("Échec de l'enregistrement (voir Scribob.log)", error=True)
            return False
        self.panel.flash(message)
        self.panel.config_changed()
        return True

    def _on_mode(self):
        mode = self._mode.get()
        self._mode_desc.configure(text=MODE_HINTS.get(mode, ""))
        self._save({"mode": mode})

    def _on_microphone(self, label):
        for index, name in self._microphones:
            if name == label:
                self._save({"microphone": index})
                return

    def _on_language(self, label):
        code = next(code for code, name in self._languages if name == label)
        self._save({"language": code})

    def _on_model(self, label):
        name = next(name for name, text in self._models if text == label)
        self._save({"model": name}, "Modèle enregistré")
        self.tick()

    def _on_preset(self, label):
        key = next(k for k, text in PRESET_LABELS.items() if text == label)
        self._save({"postprocess_preset": key})

    def _on_voice(self, label):
        voice = next(v for v in VOICES if v.label == label)
        self._voice_download_error = None
        self._save({"tts_voice": voice.id}, "Voix enregistrée")
        self._refresh_voice_status()

    def _on_speed(self, label):
        speed = next(value for value, text in SPEEDS if text == label)
        self._save({"tts_speed": speed})

    def _flush_port(self):
        current = int(self.app.config.get("wyoming_port") or DEFAULT_PORT)
        raw = self._port.get().strip()
        port = int(raw) if raw.isdigit() else 0
        if not 1024 <= port <= 65535:
            self._port.set(str(current))
            if raw != str(current):
                self.panel.flash("Port invalide : choisissez entre 1024 et 65535", error=True)
            return
        if port != current:
            self._save({"wyoming_port": port}, "Port enregistré")

    def _schedule_prompt_save(self):
        if self._prompt_job is not None:
            self.frame.after_cancel(self._prompt_job)
        self._prompt_job = self.frame.after(800, self._flush_prompt)

    def _flush_prompt(self):
        if self._prompt_job is not None:
            self.frame.after_cancel(self._prompt_job)
            self._prompt_job = None
        value = self._prompt.get().strip() or None
        if value != (self.app.config.get("initial_prompt") or None):
            self._save({"initial_prompt": value})

    # --- Microphones -----------------------------------------------------------------------

    def _refresh_microphones(self):
        current = self.app.config.get("microphone")
        if current in ("", "default"):
            current = None
        try:
            current = None if current is None else int(current)
        except (TypeError, ValueError):
            current = None
        self._microphones = list_microphones(current)
        self._mic_combo.configure(values=[name for _, name in self._microphones])
        self._mic_var.set(next(
            (name for index, name in self._microphones if index == current), DEFAULT_MIC))

    # --- Hotkey ----------------------------------------------------------------------------

    def _render_hotkey(self):
        theme = self.theme
        c, px = theme.c, theme.px
        surface = c["surface"]
        for child in self._hotkey_control.winfo_children():
            child.destroy()
        if self._capturing:
            tk.Label(self._hotkey_control, text="Appuyez sur la nouvelle combinaison…",
                     font=theme.fonts["body"], fg=c["accent_text"], bg=surface).pack(
                side="left")
            ttk.Button(self._hotkey_control, text="Annuler",
                       command=self._cancel_capture).pack(side="right")
            return
        keycaps(self._hotkey_control, theme,
                hotkey.labels(self.app.config.get("hotkey")), surface).pack(side="left")
        ttk.Button(self._hotkey_control, text="Modifier",
                   command=self._start_capture).pack(side="right")

    def _start_capture(self):
        if self._capturing:
            return
        self._capturing = True
        self._render_hotkey()
        # Keep keys typed during the capture away from the panel's buttons.
        self.panel.win.focus_set()
        self.app.begin_hotkey_capture(
            lambda value: self.panel.tkroot.run(lambda: self._on_captured(value)))

    def _cancel_capture(self):
        if not self._capturing:
            return
        self._capturing = False
        self.app.cancel_hotkey_capture()
        self._render_hotkey()

    def _on_captured(self, value):
        if not self._capturing:
            return
        self._capturing = False
        self._capture_ended = time.monotonic()
        if value:
            parts = hotkey.parse(value)
            error = hotkey.validate(parts)
            if error:
                self._show_hotkey_error(error)
            else:
                self._save({"hotkey": "+".join(parts)}, "Raccourci enregistré")
        self._render_hotkey()

    def _show_hotkey_error(self, message):
        c = self.theme.c
        self._hotkey_desc.configure(text=message, fg=c["danger_text"])
        if self._hotkey_error_job is not None:
            self.frame.after_cancel(self._hotkey_error_job)

        def restore():
            self._hotkey_error_job = None
            self._hotkey_desc.configure(
                text="Fonctionne depuis n'importe quelle application.",
                fg=c["text_muted"])

        self._hotkey_error_job = self.frame.after(5000, restore)

    # --- Model statuses --------------------------------------------------------------------

    def _refresh_whisper_status(self):
        c = self.theme.c
        transcriber = self.app.transcriber
        if self.app.state == status.LOADING:
            color, text = c["warning"], "Chargement en cours…"
        elif transcriber.is_loaded:
            color = c["success"]
            text = (f"Chargé · {transcriber.model_name} · "
                    f"{str(transcriber.device).upper()} · {transcriber.compute_type}")
        elif not self.app.enabled:
            color, text = c["text_faint"], "Libéré de la mémoire tant que Scribob est en pause"
        else:
            color, text = c["text_faint"], "Non chargé : il le sera à la prochaine dictée"
        self._whisper_dot.configure(fg=color)
        self._whisper_text.configure(text=text)

    def _refresh_ai_status(self):
        if self._downloading:
            return
        c = self.theme.c
        postprocessor = self.app.postprocessor
        if postprocessor.is_model_available():
            name = postprocessor.model_path().name
            if postprocessor.is_loaded:
                color, text = c["success"], f"Prêt · {name} · chargé en mémoire"
            else:
                color, text = c["success"], f"Prêt · {name} · chargé à la première utilisation"
            self._download_row.pack_forget()
        elif self._download_error:
            color = c["danger_text"]
            text = f"Échec du téléchargement : {self._download_error}"
            self._download_row.pack(fill="x", pady=(self.theme.px(8), 0))
        else:
            enabled = self._vars["postprocess_enabled"].get()
            color = c["warning"] if enabled else c["text_faint"]
            text = "Non téléchargé : nécessaire pour la mise en forme."
            self._download_row.pack(fill="x", pady=(self.theme.px(8), 0))
        self._ai_dot.configure(fg=color)
        self._ai_text.configure(text=text)

    def _refresh_voice_status(self):
        if self._voice_downloading:
            return
        c, px = self.theme.c, self.theme.px
        synthesizer = self.app.synthesizer
        voice = synthesizer.voice
        if synthesizer.is_voice_available():
            if synthesizer.is_loaded():
                color, text = c["success"], "Prête · chargée en mémoire"
            else:
                color, text = c["success"], "Prête · chargée à la première lecture"
            self._voice_download_row.pack_forget()
        else:
            if self._voice_download_error:
                color = c["danger_text"]
                text = f"Échec du téléchargement : {self._voice_download_error}"
            else:
                color, text = c["text_faint"], "Non téléchargée : nécessaire pour la lecture."
            self._voice_download_button.configure(
                text=f"Télécharger la voix (≈ {voice.size_mb} Mo)")
            self._voice_download_row.pack(fill="x", pady=(px(8), 0))
        self._voice_dot.configure(fg=color)
        self._voice_text.configure(text=text)
        self._sample_button.configure(
            text="Arrêter" if synthesizer.is_speaking else "Écouter")

    def _download_voice(self):
        if self._voice_downloading:
            return
        c, px = self.theme.c, self.theme.px
        self._voice_downloading = True
        self._voice_download_button.state(["disabled"])
        self._voice_progress.configure(value=0)
        self._voice_progress.pack(fill="x", pady=(px(8), 0))
        self._voice_dot.configure(fg=c["accent"])
        self._voice_text.configure(text="Téléchargement…")
        synthesizer = self.app.synthesizer
        voice = synthesizer.voice
        run = self.panel.tkroot.run

        def on_progress(done, total):
            run(lambda: self._show_voice_progress(done, total))

        def worker():
            try:
                synthesizer.download(voice, progress_callback=on_progress)
                run(lambda: self._voice_download_finished(None))
            except Exception as exc:
                log.exception("Téléchargement de la voix impossible: %s", exc)
                message = str(exc)
                run(lambda: self._voice_download_finished(message))

        threading.Thread(target=worker, daemon=True, name="VoiceDownload").start()

    def _show_voice_progress(self, done, total):
        try:
            if total:
                percent = done * 100 // total
                self._voice_progress.configure(value=percent)
                self._voice_text.configure(
                    text=f"Téléchargement… {percent} % "
                         f"({done // (1024 * 1024)} / {total // (1024 * 1024)} Mo)")
            else:
                self._voice_text.configure(text=f"Téléchargement… {done // (1024 * 1024)} Mo")
        except tk.TclError:
            pass

    def _voice_download_finished(self, error):
        self._voice_downloading = False
        self._voice_download_error = error
        try:
            self._voice_progress.pack_forget()
            self._voice_download_button.state(["!disabled"])
            if not error:
                self.panel.flash("Voix téléchargée")
            self._refresh_voice_status()
        except tk.TclError:
            pass

    def _toggle_sample(self):
        if self.app.synthesizer.is_speaking:
            self.app.stop_speaking()
            self._sample_button.configure(text="Écouter")
            return
        run = self.panel.tkroot.run

        def done(error):
            run(lambda: self._sample_done(error))

        if not self.app.speak(SAMPLE_TEXT, on_done=done):
            self.panel.flash("Téléchargez d'abord la voix", error=True)
            return
        self._sample_button.configure(text="Arrêter")

    def _sample_done(self, error):
        try:
            if not self.app.synthesizer.is_speaking:
                self._sample_button.configure(text="Écouter")
        except tk.TclError:
            return
        if error:
            self.panel.flash("Lecture impossible (voir Scribob.log)", error=True)

    def _refresh_wyoming_status(self):
        c = self.theme.c
        wyoming = self.app.wyoming
        if not wyoming.enabled:
            color, text = c["text_faint"], "Serveur désactivé"
        elif wyoming.error:
            color, text = c["danger_text"], f"Démarrage impossible : {wyoming.error}"
        elif not wyoming.running:
            color, text = c["warning"], "Démarrage…"
        else:
            color = c["success"]
            text = f"Actif · hôte {self._ip or local_ip()}, port {wyoming.port}"
            if wyoming.last_request:
                kind, when = wyoming.last_request
                label = "reconnaissance" if kind == STT else "synthèse"
                text += f" · dernière requête : {label} à {when:%H:%M}"
            if not self.app.synthesizer.is_voice_available():
                text += (" · synthèse vocale indisponible tant qu'aucune voix n'est "
                         "téléchargée")
        self._wyoming_dot.configure(fg=color)
        self._wyoming_text.configure(text=text)

    def _download(self):
        if self._downloading:
            return
        c, px = self.theme.c, self.theme.px
        self._downloading = True
        self._download_button.state(["disabled"])
        self._progress.configure(value=0)
        self._progress.pack(fill="x", pady=(px(8), 0))
        self._ai_dot.configure(fg=c["accent"])
        self._ai_text.configure(text="Téléchargement…")
        postprocessor = self.app.postprocessor
        run = self.panel.tkroot.run

        def on_progress(done, total):
            run(lambda: self._show_progress(done, total))

        def worker():
            try:
                postprocessor.download_model(progress_callback=on_progress)
                run(lambda: self._download_finished(None))
            except Exception as exc:
                log.exception("Téléchargement du modèle IA impossible: %s", exc)
                message = str(exc)
                run(lambda: self._download_finished(message))

        threading.Thread(target=worker, daemon=True, name="ModelDownload").start()

    def _show_progress(self, done, total):
        try:
            if total:
                percent = done * 100 // total
                self._progress.configure(mode="determinate", value=percent)
                self._ai_text.configure(
                    text=f"Téléchargement… {percent} % "
                         f"({done // (1024 * 1024)} / {total // (1024 * 1024)} Mo)")
            else:
                self._ai_text.configure(text=f"Téléchargement… {done // (1024 * 1024)} Mo")
        except tk.TclError:
            pass

    def _download_finished(self, error):
        self._downloading = False
        self._download_error = error
        try:
            self._progress.pack_forget()
            self._download_button.state(["!disabled"])
            if not error:
                self.panel.flash("Modèle IA téléchargé")
            self._refresh_ai_status()
            self.panel.config_changed()
        except tk.TclError:
            pass
