import json
import os
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

import sounddevice as sd

from paths import config_path, icon_tk_path
from postprocessor import PRESET_LABELS, PostProcessor
from vocabulary import from_text, to_text

# Same palette as the overlay's level meter, for a consistent "ready/loaded"
# vs. "off" color language across the app.
_STATUS_GREEN = "#4dd671"
_STATUS_RED = "#e6553a"


class SettingsWindow:
    def __init__(self, app, tkroot):
        self.app = app
        self.tkroot = tkroot
        self.win = None

    def open(self):
        self.tkroot.run(self._show)

    def _show(self):
        if self.win is not None:
            try:
                if self.win.winfo_exists():
                    self.win.deiconify()
                    self.win.lift()
                    return
            except Exception:
                pass
        self._build()

    def _on_close(self):
        self.win.destroy()
        self.win = None

    def _build(self):
        c = dict(self.app.config)

        win = tk.Toplevel(self.tkroot.root)
        self.win = win
        win.title("Scribob — Paramètres")
        win.geometry("600x900")
        win.resizable(False, False)
        try:
            win.iconbitmap(str(icon_tk_path()))
        except Exception:
            pass

        frm = ttk.Frame(win, padding=18)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(0, weight=1)

        section_row = 0

        def section(title):
            nonlocal section_row
            box = ttk.LabelFrame(frm, text=title, padding=(12, 8))
            box.grid(row=section_row, column=0, sticky="ew", pady=(0, 12))
            box.columnconfigure(1, weight=1)
            section_row += 1
            return box

        def field(box, row, text):
            ttk.Label(box, text=text).grid(row=row, column=0, sticky="w", pady=6)
            return row

        # --- Dictée -----------------------------------------------------
        dictee = section("Dictée")
        row = 0

        field(dictee, row, "Raccourci global")
        hotkey = tk.StringVar(master=win, value=c.get("hotkey", "ctrl+space"))
        ttk.Entry(dictee, textvariable=hotkey, width=34).grid(row=row, column=1, sticky="ew")
        row += 1

        field(dictee, row, "Mode")
        mode = tk.StringVar(master=win, value=c.get("mode", "push_to_talk"))
        ttk.Combobox(
            dictee, textvariable=mode,
            values=("push_to_talk", "toggle"),
            state="readonly", width=31
        ).grid(row=row, column=1, sticky="ew")
        row += 1

        field(dictee, row, "Microphone")
        names, values = self._microphones()
        current = c.get("microphone")
        display = "Par défaut"
        if current not in (None, "", "default"):
            try:
                display = names[values.index(int(current))]
            except (ValueError, IndexError):
                pass
        mic_var = tk.StringVar(master=win, value=display)
        ttk.Combobox(
            dictee, textvariable=mic_var, values=names,
            state="readonly", width=31
        ).grid(row=row, column=1, sticky="ew")
        row += 1

        ttk.Label(
            dictee,
            text=(
                "Maintenir : garder le raccourci enfoncé pendant toute la dictée. "
                "Bascule : appuyer une fois pour démarrer, une seconde fois pour terminer. "
                "Le silence n'arrête jamais la capture."
            ),
            wraplength=520, foreground="#555",
        ).grid(row=row, column=0, columnspan=2, sticky="w", pady=(4, 0))
        row += 1

        # --- Transcription (Whisper) -------------------------------------
        transcription = section("Transcription (Whisper)")
        row = 0

        field(transcription, row, "Modèle Whisper")
        model = tk.StringVar(master=win, value=c.get("model", "large-v3-turbo"))
        ttk.Combobox(
            transcription, textvariable=model,
            values=("large-v3-turbo", "large-v3", "medium", "small", "base"),
            state="readonly", width=31
        ).grid(row=row, column=1, sticky="ew")
        row += 1

        whisper_row = ttk.Frame(transcription)
        whisper_row.grid(row=row, column=0, columnspan=2, sticky="w", pady=(0, 4))
        whisper_dot = ttk.Label(whisper_row, text="●", font=("Segoe UI", 10))
        whisper_dot.pack(side="left")
        whisper_text = tk.StringVar(master=win)
        ttk.Label(whisper_row, textvariable=whisper_text, foreground="#555").pack(
            side="left", padx=(6, 0)
        )
        row += 1

        def _refresh_whisper_status():
            t = self.app.transcriber
            loaded = t.is_loaded
            whisper_dot.configure(foreground=_STATUS_GREEN if loaded else _STATUS_RED)
            whisper_text.set(
                "Modèle chargé : %s (%s, %s)" % (t.model_name, t.device, t.compute_type)
                if loaded else "Modèle non chargé"
            )

        _refresh_whisper_status()

        field(transcription, row, "Langue")
        language = tk.StringVar(master=win, value=c.get("language", "fr"))
        ttk.Entry(transcription, textvariable=language, width=34).grid(row=row, column=1, sticky="ew")
        row += 1

        field(transcription, row, "Beam size")
        beam = tk.IntVar(master=win, value=int(c.get("beam_size", 5)))
        ttk.Spinbox(transcription, from_=1, to=10, textvariable=beam, width=8).grid(row=row, column=1, sticky="w")
        row += 1

        field(transcription, row, "Prompt initial")
        prompt = tk.StringVar(master=win, value=c.get("initial_prompt") or "")
        ttk.Entry(transcription, textvariable=prompt, width=34).grid(row=row, column=1, sticky="ew")
        row += 1

        field(transcription, row, "Vocabulaire")
        vocab = list(c.get("vocabulary") or [])
        vocab_row = ttk.Frame(transcription)
        vocab_row.grid(row=row, column=1, sticky="ew")
        vocab_summary = tk.StringVar(master=win)
        ttk.Label(vocab_row, textvariable=vocab_summary, foreground="#555").pack(side="left")
        row += 1

        def _refresh_vocab_summary(pending=False):
            n = len(vocab)
            text = "Aucun terme" if n == 0 else "%d terme%s" % (n, "s" if n > 1 else "")
            if pending:
                text += " (non enregistré)"
            vocab_summary.set(text)

        _refresh_vocab_summary()

        def edit_vocab():
            self._edit_vocabulary(win, vocab, lambda: _refresh_vocab_summary(pending=True))

        ttk.Button(vocab_row, text="Modifier…", command=edit_vocab).pack(side="right")

        # --- Post-traitement IA (local) ----------------------------------
        postprocess = section("Post-traitement IA (local)")
        row = 0

        pp_enabled = tk.BooleanVar(master=win, value=bool(c.get("postprocess_enabled", False)))
        ttk.Checkbutton(
            postprocess,
            text="Activer le post-traitement (nettoie/résume le texte dicté avant injection)",
            variable=pp_enabled,
        ).grid(row=row, column=0, columnspan=2, sticky="w", pady=4)
        row += 1

        field(postprocess, row, "Type de post-traitement")
        preset_keys = list(PRESET_LABELS.keys())
        preset_display = [PRESET_LABELS[k] for k in preset_keys]
        current_preset = c.get("postprocess_preset", "resume")
        preset_var = tk.StringVar(
            master=win,
            value=PRESET_LABELS.get(current_preset, preset_display[0]),
        )
        ttk.Combobox(
            postprocess, textvariable=preset_var,
            values=preset_display, state="readonly", width=31,
        ).grid(row=row, column=1, sticky="ew")
        row += 1

        pp_probe = PostProcessor(c)
        model_available = pp_probe.is_model_available()

        pp_status = tk.StringVar(
            master=win,
            value=(
                "Modèle prêt (%s)" % pp_probe.model_path().name
                if model_available
                else "Modèle non téléchargé (~2 Go, requis pour activer le post-traitement)"
            ),
        )
        ttk.Label(postprocess, textvariable=pp_status, wraplength=520, foreground="#555").grid(
            row=row, column=0, columnspan=2, sticky="w"
        )
        row += 1

        pp_loaded_row = ttk.Frame(postprocess)
        pp_loaded_row.grid(row=row, column=0, columnspan=2, sticky="w")
        pp_dot = ttk.Label(pp_loaded_row, text="●", font=("Segoe UI", 10))
        pp_dot.pack(side="left")
        pp_loaded_text = tk.StringVar(master=win)
        ttk.Label(pp_loaded_row, textvariable=pp_loaded_text, foreground="#555").pack(
            side="left", padx=(6, 0)
        )
        row += 1

        def _refresh_pp_status():
            loaded = self.app.postprocessor.is_loaded
            pp_dot.configure(foreground=_STATUS_GREEN if loaded else _STATUS_RED)
            pp_loaded_text.set(
                "Modèle chargé en mémoire" if loaded else "Modèle non chargé en mémoire"
            )

        _refresh_pp_status()

        pp_download_btn = ttk.Button(postprocess, text="Télécharger le modèle")
        pp_download_btn.grid(row=row, column=0, sticky="w", pady=4)
        if model_available:
            pp_download_btn.state(["disabled"])
        row += 1

        def do_download():
            pp_download_btn.state(["disabled"])

            def on_progress(done, total):
                pct = f"{done * 100 // total}%" if total else f"{done // (1024 * 1024)} Mo"
                win.after(0, lambda: pp_status.set(f"Téléchargement… {pct}"))

            def on_done(error=None):
                if error:
                    pp_status.set(f"Échec du téléchargement : {error}")
                    pp_download_btn.state(["!disabled"])
                else:
                    pp_status.set("Modèle prêt (%s)" % pp_probe.model_path().name)

            def worker():
                try:
                    pp_probe.download_model(progress_callback=on_progress)
                    win.after(0, on_done)
                except Exception as exc:
                    win.after(0, lambda: on_done(str(exc)))

            threading.Thread(target=worker, daemon=True).start()

        pp_download_btn.configure(command=do_download)

        # --- Comportement -------------------------------------------------
        comportement = section("Comportement")
        row = 0

        prepend = tk.BooleanVar(master=win, value=bool(c.get("prepend_space", False)))
        sound_start = tk.BooleanVar(master=win, value=bool(c.get("sound_start", True)))
        sound_end = tk.BooleanVar(master=win, value=bool(c.get("sound_end", True)))
        sound_ready = tk.BooleanVar(master=win, value=bool(c.get("sound_ready", True)))
        overlay = tk.BooleanVar(master=win, value=bool(c.get("overlay", True)))
        autostart = tk.BooleanVar(master=win, value=bool(c.get("autostart", False)))

        for text, var in (
            ("Ajouter un espace avant le texte", prepend),
            ("Son au début", sound_start),
            ("Son à la fin", sound_end),
            ("Son quand le texte est prêt", sound_ready),
            ("Afficher l'overlay", overlay),
            ("Démarrer avec Windows", autostart),
        ):
            ttk.Checkbutton(comportement, text=text, variable=var).grid(
                row=row, column=0, columnspan=2, sticky="w", pady=4
            )
            row += 1

        button_frame = ttk.Frame(frm)
        button_frame.grid(row=section_row, column=0, sticky="e", pady=(4, 0))

        def save():
            selected = mic_var.get()
            mic_index = None
            if selected != "Par défaut":
                try:
                    mic_index = values[names.index(selected)]
                except (ValueError, IndexError):
                    pass

            new = dict(c)
            new.update({
                "hotkey": hotkey.get().strip() or "ctrl+space",
                "mode": mode.get(),
                "microphone": mic_index,
                "model": model.get(),
                "language": language.get().strip() or "fr",
                "beam_size": int(beam.get()),
                "initial_prompt": prompt.get().strip() or None,
                "vocabulary": vocab,
                "prepend_space": prepend.get(),
                "sound_start": sound_start.get(),
                "sound_end": sound_end.get(),
                "sound_ready": sound_ready.get(),
                "overlay": overlay.get(),
                "autostart": autostart.get(),
                "postprocess_enabled": pp_enabled.get(),
                "postprocess_preset": preset_keys[preset_display.index(preset_var.get())]
                if preset_var.get() in preset_display else "resume",
            })

            config_path().write_text(
                json.dumps(new, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            self.app.apply_config(new)
            self._set_autostart(new["autostart"])
            _refresh_vocab_summary()

            messagebox.showinfo(
                "Scribob",
                "Paramètres enregistrés.\n\n"
                "Le modèle Whisper et le raccourci seront appliqués au prochain lancement.",
                parent=win,
            )

        ttk.Button(button_frame, text="Enregistrer", command=save).pack(side="right", padx=5)
        ttk.Button(button_frame, text="Fermer", command=self._on_close).pack(side="right")
        win.protocol("WM_DELETE_WINDOW", self._on_close)

        def _poll_model_status():
            try:
                if not win.winfo_exists():
                    return
            except Exception:
                return
            _refresh_whisper_status()
            _refresh_pp_status()
            win.after(1000, _poll_model_status)

        win.after(1000, _poll_model_status)

    @staticmethod
    def _edit_vocabulary(parent, vocab, on_change):
        """Modal editor for the custom vocabulary; updates `vocab` in place."""
        dlg = tk.Toplevel(parent)
        dlg.title("Scribob — Vocabulaire")
        dlg.geometry("520x420")
        dlg.transient(parent)
        try:
            dlg.iconbitmap(str(icon_tk_path()))
        except Exception:
            pass

        body = ttk.Frame(dlg, padding=14)
        body.pack(fill="both", expand=True)

        ttk.Label(
            body,
            text=(
                "Un terme par ligne, suivi éventuellement de ses alias :\n"
                "    Adyen = ADN, adienne, a dienne\n\n"
                "Le terme aide Whisper à le reconnaître ; chaque alias trouvé dans "
                "la transcription (mot entier, sans tenir compte de la casse) est "
                "remplacé par le terme. Attention aux alias qui sont aussi des mots "
                "courants : ils seront remplacés partout."
            ),
            wraplength=490, foreground="#555", justify="left",
        ).pack(anchor="w", pady=(0, 8))

        editor = tk.Text(body, height=10, wrap="none", undo=True)
        editor.pack(fill="both", expand=True)
        editor.insert("1.0", to_text(vocab))
        editor.focus_set()

        def ok():
            vocab[:] = from_text(editor.get("1.0", "end"))
            on_change()
            dlg.destroy()

        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=(10, 0))
        ttk.Button(buttons, text="Valider", command=ok).pack(side="right", padx=(5, 0))
        ttk.Button(buttons, text="Annuler", command=dlg.destroy).pack(side="right")

        dlg.grab_set()

    @staticmethod
    def _microphones():
        names = ["Par défaut"]
        values = [None]
        for idx, device in enumerate(sd.query_devices()):
            if device.get("max_input_channels", 0) > 0:
                names.append(device["name"])
                values.append(idx)
        return names, values

    @staticmethod
    def _set_autostart(enabled):
        startup = (
            Path(os.environ["APPDATA"])
            / "Microsoft/Windows/Start Menu/Programs/Startup"
        )
        startup.mkdir(parents=True, exist_ok=True)
        target = startup / "Scribob.cmd"

        if not enabled:
            try:
                target.unlink()
            except FileNotFoundError:
                pass
            return

        if getattr(os.sys, "frozen", False):
            command = f'start "" "{os.sys.executable}"'
        else:
            main = Path(__file__).resolve().parent / "main.py"
            command = f'start "" "{os.sys.executable}" "{main}"'

        target.write_text(
            "@echo off\r\n"
            f"{command}\r\n",
            encoding="utf-8",
        )
