import json
import threading
import tkinter as tk
from datetime import datetime
from tkinter import ttk

from paths import config_path, icon_tk_path
from postprocessor import PRESET_LABELS

PREVIEW_LENGTH = 80
DEFAULT_GEOMETRY = "1040x660"


class HistoryWindow:
    """History (left) + local LLM post-processing tools (right)."""

    def __init__(self, app, tkroot):
        self.app = app
        self.tkroot = tkroot
        self.win = None
        self._entries = []
        self._selected_text = None
        self._last_saved_geometry = None

    def open(self):
        self.tkroot.run(self._show)

    def refresh(self):
        """Refresh the list live if the window is currently open.

        Safe to call from any thread (e.g. the transcription worker).
        """
        self.tkroot.run(self._refresh_if_open)

    def _refresh_if_open(self):
        if self.win is not None and self.win.winfo_exists():
            self._refresh_history()

    def _show(self):
        if self.win is not None:
            try:
                if self.win.winfo_exists():
                    self.win.deiconify()
                    self.win.lift()
                    self._refresh_history()
                    return
            except Exception:
                pass
        self._build()

    def _on_close(self):
        self.persist_geometry()
        self.win.destroy()
        self.win = None

    def persist_geometry(self):
        """Save the window's current position/size to config, if it's open."""
        if self.win is None:
            return
        try:
            if not self.win.winfo_exists():
                return
            geometry = self.win.geometry()
        except Exception:
            return
        if not geometry or geometry == self._last_saved_geometry:
            return
        new = dict(self.app.config)
        new["history_window_geometry"] = geometry
        config_path().write_text(
            json.dumps(new, ensure_ascii=False, indent=2), encoding="utf-8",
        )
        self.app.apply_config(new)
        self._last_saved_geometry = geometry

    def _build(self):
        win = tk.Toplevel(self.tkroot.root)
        self.win = win
        win.title("Scribob — Historique")
        win.geometry(self.app.config.get("history_window_geometry") or DEFAULT_GEOMETRY)
        win.minsize(760, 480)
        try:
            win.iconbitmap(str(icon_tk_path()))
        except Exception:
            pass

        paned = ttk.PanedWindow(win, orient="horizontal")
        paned.pack(fill="both", expand=True, padx=12, pady=12)

        left = self._build_history_pane(paned)
        paned.add(left, weight=2)

        right = self._build_tools_pane(paned, win)
        paned.add(right, weight=1)

        win.protocol("WM_DELETE_WINDOW", self._on_close)
        self._refresh_history()

    # --- Left pane: history -------------------------------------------------

    def _build_history_pane(self, parent):
        left = ttk.Frame(parent, padding=(0, 0, 8, 0))

        ttk.Label(left, text="Historique", font=("Segoe UI", 11, "bold")).pack(anchor="w")

        list_frame = ttk.Frame(left)
        list_frame.pack(fill="both", expand=True, pady=(6, 6))

        tree = ttk.Treeview(
            list_frame, columns=("time", "preview"), show="headings",
            selectmode="browse",
        )
        tree.heading("time", text="Heure")
        tree.heading("preview", text="Aperçu")
        tree.column("time", width=80, anchor="w", stretch=False)
        tree.column("preview", width=380, anchor="w")
        tree.pack(side="left", fill="both", expand=True)

        scroll = ttk.Scrollbar(list_frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        tree.bind("<<TreeviewSelect>>", self._on_select)
        self._tree = tree

        ttk.Label(left, text="Avant post-traitement").pack(anchor="w", pady=(8, 0))
        before_detail = tk.Text(left, height=4, wrap="word")
        before_detail.pack(fill="both", pady=(4, 6))
        before_detail.configure(state="disabled")
        self._before_detail = before_detail

        ttk.Label(left, text="Texte complet (après post-traitement)").pack(anchor="w", pady=(4, 0))
        detail = tk.Text(left, height=8, wrap="word")
        detail.pack(fill="both", pady=(4, 6))
        detail.configure(state="disabled")
        self._detail = detail

        buttons = ttk.Frame(left)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Copier", command=self._copy_selected).pack(side="left")
        ttk.Button(
            buttons, text="Vider l'historique", command=self._clear_history
        ).pack(side="left", padx=(8, 0))

        return left

    def _refresh_history(self):
        if self.win is None:
            return
        previous = None
        selection = self._tree.selection()
        if selection:
            previous = self._entries[int(selection[0])]

        tree = self._tree
        tree.delete(*tree.get_children())
        self._entries = self.app.history.all()
        restored_iid = None
        for idx, entry in enumerate(self._entries):
            stamp = self._format_time(entry)
            preview = " ".join(entry["text"].split())
            if len(preview) > PREVIEW_LENGTH:
                preview = preview[:PREVIEW_LENGTH].rstrip() + "…"
            tree.insert("", "end", iid=str(idx), values=(stamp, preview))
            if (
                previous is not None
                and entry.get("timestamp") == previous.get("timestamp")
                and entry.get("text") == previous.get("text")
            ):
                restored_iid = str(idx)

        if restored_iid is not None:
            tree.selection_set(restored_iid)
            tree.see(restored_iid)
            entry = self._entries[int(restored_iid)]
            self._selected_text = entry["text"]
            self._set_detail(entry)
        else:
            self._selected_text = None
            self._set_detail(None)

    @staticmethod
    def _format_time(entry):
        try:
            return datetime.fromisoformat(entry["timestamp"]).strftime("%H:%M:%S")
        except Exception:
            return "??:??:??"

    def _on_select(self, event):
        selection = self._tree.selection()
        if not selection:
            self._selected_text = None
            self._set_detail(None)
            return
        entry = self._entries[int(selection[0])]
        self._selected_text = entry["text"]
        self._set_detail(entry)

    def _set_detail(self, entry):
        text = entry["text"] if entry else ""
        raw_text = entry.get("raw_text") if entry else None
        if entry is None:
            before_text = ""
        else:
            before_text = raw_text if raw_text else "(identique au texte après post-traitement)"

        self._before_detail.configure(state="normal")
        self._before_detail.delete("1.0", "end")
        self._before_detail.insert("1.0", before_text)
        self._before_detail.configure(state="disabled")

        self._detail.configure(state="normal")
        self._detail.delete("1.0", "end")
        self._detail.insert("1.0", text)
        self._detail.configure(state="disabled")

    def _copy_selected(self):
        if self._selected_text:
            self.app._copy_to_clipboard(self._selected_text)

    def _clear_history(self):
        self.app._clear_history()

    # --- Right pane: post-processing tools -----------------------------------

    def _build_tools_pane(self, parent, win):
        right = ttk.Frame(parent, padding=(8, 0, 0, 0))

        preset_keys = list(PRESET_LABELS.keys())
        preset_display = [PRESET_LABELS[k] for k in preset_keys]

        right.grid_rowconfigure(1, weight=1)
        right.grid_columnconfigure(0, weight=1)

        default_box = self._build_default_box(right, win, preset_keys, preset_display)
        default_box.grid(row=0, column=0, sticky="ew", pady=(0, 12))

        apply_box = self._build_apply_box(right, win, preset_keys, preset_display)
        apply_box.grid(row=1, column=0, sticky="nsew")

        return right

    def _build_default_box(self, parent, win, preset_keys, preset_display):
        box = ttk.LabelFrame(parent, text="Post-traitement automatique", padding=(10, 8))

        c = self.app.config
        pp_enabled = tk.BooleanVar(master=win, value=bool(c.get("postprocess_enabled", False)))
        ttk.Checkbutton(
            box, text="Activer pour chaque dictée", variable=pp_enabled
        ).pack(anchor="w")

        current_preset = c.get("postprocess_preset", "resume")
        default_preset_var = tk.StringVar(
            master=win, value=PRESET_LABELS.get(current_preset, preset_display[0])
        )
        ttk.Combobox(
            box, textvariable=default_preset_var, values=preset_display, state="readonly",
        ).pack(fill="x", pady=(6, 6))

        def save_default():
            new = dict(self.app.config)
            new["postprocess_enabled"] = pp_enabled.get()
            new["postprocess_preset"] = (
                preset_keys[preset_display.index(default_preset_var.get())]
                if default_preset_var.get() in preset_display else "resume"
            )
            config_path().write_text(
                json.dumps(new, ensure_ascii=False, indent=2), encoding="utf-8",
            )
            self.app.apply_config(new)

        ttk.Button(box, text="Enregistrer", command=save_default).pack(anchor="e")

        return box

    def _build_apply_box(self, parent, win, preset_keys, preset_display):
        box = ttk.LabelFrame(parent, text="Appliquer à l'entrée sélectionnée", padding=(10, 8))
        box.grid_columnconfigure(0, weight=1)

        ttk.Label(box, text="Prompt prédéfini").pack(anchor="w")
        apply_preset_var = tk.StringVar(master=win, value=preset_display[0])
        ttk.Combobox(
            box, textvariable=apply_preset_var, values=preset_display, state="readonly",
        ).pack(fill="x", pady=(2, 8))

        ttk.Label(
            box, text="Prompt libre (remplace le prompt prédéfini s'il est rempli)"
        ).pack(anchor="w")
        free_prompt = tk.Text(box, height=5, wrap="word")
        free_prompt.pack(fill="both", expand=True, pady=(2, 8))

        status_var = tk.StringVar(master=win, value="")
        ttk.Label(box, textvariable=status_var, foreground="#555").pack(anchor="w")

        apply_btn = ttk.Button(box, text="Appliquer au texte sélectionné")
        apply_btn.pack(anchor="e", pady=(4, 8))

        ttk.Label(box, text="Résultat").pack(anchor="w")
        result_text = tk.Text(box, height=8, wrap="word")
        result_text.pack(fill="both", expand=True, pady=(2, 6))
        result_text.configure(state="disabled")

        def copy_result():
            content = result_text.get("1.0", "end").strip()
            if content:
                self.app._copy_to_clipboard(content)

        ttk.Button(box, text="Copier le résultat", command=copy_result).pack(anchor="w")

        def do_apply():
            if self._selected_text is None:
                status_var.set("Sélectionnez d'abord une entrée dans l'historique.")
                return

            text = self._selected_text
            custom = free_prompt.get("1.0", "end").strip()
            preset_key = (
                preset_keys[preset_display.index(apply_preset_var.get())]
                if apply_preset_var.get() in preset_display else None
            )

            apply_btn.state(["disabled"])
            status_var.set("Traitement en cours…")

            def worker():
                error = None
                try:
                    processed = self.app.postprocessor.process(
                        text, preset_key=preset_key, custom_instruction=custom or None,
                    )
                except Exception as exc:
                    processed = None
                    error = str(exc)

                def done():
                    apply_btn.state(["!disabled"])
                    if error:
                        status_var.set(f"Échec : {error}")
                        return
                    status_var.set("Terminé.")
                    result_text.configure(state="normal")
                    result_text.delete("1.0", "end")
                    result_text.insert("1.0", processed or "")
                    result_text.configure(state="disabled")

                win.after(0, done)

            threading.Thread(target=worker, daemon=True, name="AdHocPostProcess").start()

        apply_btn.configure(command=do_apply)

        return box
