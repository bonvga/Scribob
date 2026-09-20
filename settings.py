import json
import os
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

import sounddevice as sd

from paths import config_path


class SettingsWindow:
    def __init__(self, app):
        self.app = app
        self.win = None
        self._thread = None

    def open(self):
        if self.win is not None:
            try:
                if self.win.winfo_exists():
                    self.win.deiconify()
                    self.win.lift()
                    return
            except Exception:
                pass

        # Tk belongs to a dedicated thread so the tray remains responsive.
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        c = dict(self.app.config)

        win = tk.Tk()
        self.win = win
        win.title("Local Dictation — Paramètres")
        win.geometry("560x610")
        win.resizable(False, False)

        frm = ttk.Frame(win, padding=18)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(1, weight=1)

        row = 0

        def label(text):
            nonlocal row
            ttk.Label(frm, text=text).grid(row=row, column=0, sticky="w", pady=6)
            return row

        label("Raccourci global")
        hotkey = tk.StringVar(value=c.get("hotkey", "ctrl+space"))
        ttk.Entry(frm, textvariable=hotkey, width=34).grid(row=row, column=1, sticky="ew")
        row += 1

        label("Mode")
        mode = tk.StringVar(value=c.get("mode", "push_to_talk"))
        ttk.Combobox(
            frm, textvariable=mode,
            values=("push_to_talk", "toggle"),
            state="readonly", width=31
        ).grid(row=row, column=1, sticky="ew")
        row += 1

        label("Microphone")
        names, values = self._microphones()
        current = c.get("microphone")
        display = "Par défaut"
        if current not in (None, "", "default"):
            try:
                display = names[values.index(int(current))]
            except (ValueError, IndexError):
                pass
        mic_var = tk.StringVar(value=display)
        ttk.Combobox(
            frm, textvariable=mic_var, values=names,
            state="readonly", width=31
        ).grid(row=row, column=1, sticky="ew")
        row += 1

        label("Modèle Whisper")
        model = tk.StringVar(value=c.get("model", "large-v3-turbo"))
        ttk.Combobox(
            frm, textvariable=model,
            values=("large-v3-turbo", "large-v3", "medium", "small", "base"),
            state="readonly", width=31
        ).grid(row=row, column=1, sticky="ew")
        row += 1

        label("Langue")
        language = tk.StringVar(value=c.get("language", "fr"))
        ttk.Entry(frm, textvariable=language, width=34).grid(row=row, column=1, sticky="ew")
        row += 1

        label("Beam size")
        beam = tk.IntVar(value=int(c.get("beam_size", 5)))
        ttk.Spinbox(frm, from_=1, to=10, textvariable=beam, width=8).grid(row=row, column=1, sticky="w")
        row += 1

        label("Prompt initial")
        prompt = tk.StringVar(value=c.get("initial_prompt") or "")
        ttk.Entry(frm, textvariable=prompt, width=34).grid(row=row, column=1, sticky="ew")
        row += 1

        prepend = tk.BooleanVar(value=bool(c.get("prepend_space", False)))
        sound_start = tk.BooleanVar(value=bool(c.get("sound_start", True)))
        sound_end = tk.BooleanVar(value=bool(c.get("sound_end", True)))
        overlay = tk.BooleanVar(value=bool(c.get("overlay", True)))
        autostart = tk.BooleanVar(value=bool(c.get("autostart", False)))

        for text, var in (
            ("Ajouter un espace avant le texte", prepend),
            ("Son au début", sound_start),
            ("Son à la fin", sound_end),
            ("Afficher l'overlay", overlay),
            ("Démarrer avec Windows", autostart),
        ):
            ttk.Checkbutton(frm, text=text, variable=var).grid(
                row=row, column=0, columnspan=2, sticky="w", pady=4
            )
            row += 1

        ttk.Separator(frm).grid(row=row, column=0, columnspan=2, sticky="ew", pady=12)
        row += 1

        ttk.Label(
            frm,
            text=(
                "Maintenir : garder le raccourci enfoncé pendant toute la dictée. "
                "Bascule : appuyer une fois pour démarrer, une seconde fois pour terminer. "
                "Le silence n'arrête jamais la capture."
            ),
            wraplength=510,
        ).grid(row=row, column=0, columnspan=2, sticky="w")
        row += 1

        button_frame = ttk.Frame(frm)
        button_frame.grid(row=row, column=0, columnspan=2, sticky="e", pady=16)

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
                "prepend_space": prepend.get(),
                "sound_start": sound_start.get(),
                "sound_end": sound_end.get(),
                "overlay": overlay.get(),
                "autostart": autostart.get(),
            })

            config_path().write_text(
                json.dumps(new, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            self.app.apply_config(new)
            self._set_autostart(new["autostart"])

            messagebox.showinfo(
                "Local Dictation",
                "Paramètres enregistrés.\n\n"
                "Le modèle Whisper et le raccourci seront appliqués au prochain lancement.",
                parent=win,
            )

        ttk.Button(button_frame, text="Enregistrer", command=save).pack(side="right", padx=5)
        ttk.Button(button_frame, text="Fermer", command=win.destroy).pack(side="right")
        win.protocol("WM_DELETE_WINDOW", win.destroy)
        win.mainloop()
        self.win = None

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
        target = startup / "LocalDictation.cmd"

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
