"""History tab: recent dictations, one click to copy, details to re-process."""
import threading
import tkinter as tk
from datetime import datetime, timedelta
from tkinter import ttk

import hotkey
from postprocessor import PRESET_LABELS
from theme import ICONS
from widgets import (
    ReadOnlyText, ScrollFrame, autowrap, bind_hover, card, clamp_text, keycaps, link,
)

_MONTHS = ("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août",
           "sept.", "oct.", "nov.", "déc.")


def format_when(timestamp, now=None):
    try:
        moment = datetime.fromisoformat(timestamp)
    except (TypeError, ValueError):
        return ""
    now = now or datetime.now()
    seconds = (now - moment).total_seconds()
    if 0 <= seconds < 60:
        return "À l'instant"
    if 0 <= seconds < 3600:
        return f"Il y a {int(seconds // 60)} min"
    clock = moment.strftime("%H:%M")
    if moment.date() == now.date():
        return f"Aujourd'hui, {clock}"
    if moment.date() == (now - timedelta(days=1)).date():
        return f"Hier, {clock}"
    day = f"{moment.day} {_MONTHS[moment.month - 1]}"
    if moment.year != now.year:
        day += f" {moment.year}"
    return f"{day}, {clock}"


class HistoryPage:
    def __init__(self, panel, parent):
        self.panel = panel
        self.app = panel.app
        self.theme = panel.theme
        c = self.theme.c
        self.frame = tk.Frame(parent, bg=c["bg"])
        self._entries = []
        self._detail_entry = None
        self._speaking = None  # (button, token) of the reading in progress
        self.detail_view = None
        self.list_view = tk.Frame(self.frame, bg=c["bg"])
        self.list_view.pack(fill="both", expand=True)
        self._build_list_view()

    # --- Page protocol -----------------------------------------------------------

    def refresh(self):
        self._entries = self.app.history.all()
        self._render_list()
        if self._detail_entry is not None and self._detail_entry not in self._entries:
            self.show_list()

    def tick(self):
        pass

    def on_hide(self):
        pass

    def on_escape(self):
        if self.detail_view is not None:
            self.show_list()
            return True
        return False

    # --- List ------------------------------------------------------------------------

    def _build_list_view(self):
        theme = self.theme
        c, px, f = theme.c, theme.px, theme.fonts
        top = tk.Frame(self.list_view, bg=c["bg"])
        top.pack(fill="x", padx=(px(16), px(10)), pady=(px(12), px(2)))
        tk.Label(top, text="Dernières dictées", font=f["section"], fg=c["text"],
                 bg=c["bg"]).pack(side="left")
        self._clear_button = ttk.Button(
            top, text="Tout effacer", style="GhostDanger.TButton", command=self._ask_clear,
        )
        self._hint = tk.Label(
            self.list_view, text="Cliquez sur une dictée pour la copier.",
            font=f["small"], fg=c["text_faint"], bg=c["bg"], anchor="w",
        )
        self.scroll = ScrollFrame(self.list_view, theme)
        self.scroll.pack(fill="both", expand=True, side="bottom")

    def _render_list(self):
        theme = self.theme
        px = theme.px
        for child in self.scroll.body.winfo_children():
            child.destroy()
        if self._entries:
            self._clear_button.pack(side="right")
            self._hint.pack(fill="x", padx=px(16), pady=(0, px(10)), before=self.scroll)
            for entry in self._entries:
                self._add_card(entry)
        else:
            self._clear_button.pack_forget()
            self._hint.pack_forget()
            self._render_empty()
        self.scroll.scroll_to(0)

    def _render_empty(self):
        theme = self.theme
        c, px, f = theme.c, theme.px, theme.fonts
        bg = c["bg"]
        box = tk.Frame(self.scroll.body, bg=bg)
        box.pack(fill="x", padx=px(24), pady=(px(56), px(24)))
        tk.Label(box, text=ICONS["mic"], font=f["icon_large"], fg=c["text_faint"],
                 bg=bg).pack()
        tk.Label(box, text="Aucune dictée pour l'instant", font=f["strong"],
                 fg=c["text"], bg=bg).pack(pady=(px(14), px(8)))

        toggle = self.app.config.get("mode", "push_to_talk") == "toggle"
        line = tk.Frame(box, bg=bg)
        line.pack()
        tk.Label(line, text="Appuyez sur" if toggle else "Maintenez", font=f["body"],
                 fg=c["text_muted"], bg=bg).pack(side="left")
        keycaps(line, theme, hotkey.labels(self.app.config.get("hotkey")), bg).pack(
            side="left", padx=px(6))
        tk.Label(line, text="et parlez.", font=f["body"], fg=c["text_muted"],
                 bg=bg).pack(side="left")
        then = ("Appuyez à nouveau" if toggle else "Relâchez") + \
            " : le texte s'écrit là où se trouve votre curseur."
        autowrap(tk.Label(box, text=then, font=f["small"], fg=c["text_faint"], bg=bg,
                          justify="center")).pack(fill="x", pady=(px(8), 0))

    def _add_card(self, entry):
        theme = self.theme
        c, px, f = theme.c, theme.px, theme.fonts
        surface = c["surface"]
        box = card(self.scroll.body, theme)
        box.pack(fill="x", padx=px(16), pady=(0, px(8)))
        box.configure(cursor="hand2")

        head = tk.Frame(box, bg=surface)
        head.pack(fill="x", padx=(px(12), px(8)), pady=(px(8), 0))
        when = tk.Label(head, text=format_when(entry.get("timestamp")), font=f["small"],
                        fg=c["text_faint"], bg=surface)
        when.pack(side="left")
        skip = []
        if entry.get("raw_text"):
            badge = tk.Label(head, text="IA", font=f["badge"], fg=c["accent_text"],
                             bg=c["accent_soft"], padx=px(5))
            badge.pack(side="left", padx=(px(8), 0))
            skip.append(badge)
        details = link(head, theme, "Détails  ›", lambda: self.show_detail(entry),
                       bg=surface, font=f["small"])
        details.pack(side="right")

        width = self.panel.content_width - 2 * px(12) - 2
        text = tk.Label(
            box, text=clamp_text(entry["text"], f["body"], width, 3), font=f["body"],
            fg=c["text"], bg=surface, justify="left", anchor="w", wraplength=width,
        )
        text.pack(fill="x", padx=px(12), pady=(px(3), px(10)))

        for widget in (box, head, when, text, *skip):
            widget.bind("<Button-1>", lambda e: self._copy(entry, box))
        bind_hover(box, surface, c["surface_hover"], skip=skip)

    def _copy(self, entry, box):
        self.app.copy_to_clipboard(entry["text"])
        self.panel.flash("Copié dans le presse-papiers")
        c = self.theme.c
        box.configure(highlightbackground=c["accent"], highlightcolor=c["accent"])

        def restore():
            try:
                box.configure(highlightbackground=c["border"], highlightcolor=c["border"])
            except tk.TclError:
                pass

        box.after(700, restore)

    def _ask_clear(self):
        count = len(self._entries)
        if not count:
            return
        if count == 1:
            message = "La dictée enregistrée sera définitivement supprimée."
        else:
            message = f"Les {count} dictées enregistrées seront définitivement supprimées."
        self.panel.confirm(
            "Effacer l'historique ?",
            message + " Cette action est irréversible.",
            "Effacer",
            self._clear,
        )

    def _clear(self):
        self.app.clear_history()
        self.panel.flash("Historique effacé")

    # --- Details -------------------------------------------------------------------

    def show_list(self):
        self._detail_entry = None
        if self.detail_view is not None:
            self.detail_view.destroy()
            self.detail_view = None
        self.list_view.pack(fill="both", expand=True)

    def show_detail(self, entry):
        theme = self.theme
        c, px, f = theme.c, theme.px, theme.fonts
        if self.detail_view is not None:
            self.detail_view.destroy()
        self._detail_entry = entry
        view = tk.Frame(self.frame, bg=c["bg"])
        self.detail_view = view

        top = tk.Frame(view, bg=c["bg"])
        top.pack(fill="x", padx=(px(8), px(16)), pady=(px(8), px(6)))
        ttk.Button(top, text=ICONS["back"], style="Icon.TButton",
                   command=self.show_list).pack(side="left")
        tk.Label(top, text="Dictée", font=f["section"], fg=c["text"],
                 bg=c["bg"]).pack(side="left", padx=(px(4), 0))
        tk.Label(top, text=format_when(entry.get("timestamp")), font=f["small"],
                 fg=c["text_faint"], bg=c["bg"]).pack(side="right")

        scroll = ScrollFrame(view, theme)
        scroll.pack(fill="both", expand=True)
        raw = entry.get("raw_text")
        self._text_block(scroll.body, "Texte mis en forme" if raw else "Texte dicté",
                         entry["text"])
        if raw:
            self._text_block(scroll.body, "Transcription d'origine", raw)
        self._reprocess_block(scroll.body, raw or entry["text"])

        self.list_view.pack_forget()
        view.pack(fill="both", expand=True)

    def _text_block(self, parent, title, text):
        theme = self.theme
        c, px, f = theme.c, theme.px, theme.fonts
        surface = c["surface"]
        box = card(parent, theme)
        box.pack(fill="x", padx=px(16), pady=(0, px(10)))
        head = tk.Frame(box, bg=surface)
        head.pack(fill="x", padx=(px(12), px(4)), pady=(px(4), 0))
        tk.Label(head, text=title, font=f["small"], fg=c["text_muted"],
                 bg=surface).pack(side="left")
        ttk.Button(head, text="Copier", style="Card.TButton",
                   command=lambda: self._copy_text(text)).pack(side="right")
        listen = ttk.Button(head, text="Écouter", style="Card.TButton")
        listen.configure(command=lambda: self._listen(text, listen))
        listen.pack(side="right")
        body = ReadOnlyText(box, theme, bg=surface)
        body.pack(fill="x", padx=px(12), pady=(0, px(12)))
        body.set_text(text, self.panel.content_width - 2 * px(12) - 2)
        return box

    def _copy_text(self, text):
        self.app.copy_to_clipboard(text)
        self.panel.flash("Copié dans le presse-papiers")

    def _listen(self, text, button):
        """Read a text aloud; a second click on the same button stops it."""
        current = self._speaking
        if current is not None and current[0] is button and self.app.synthesizer.is_speaking:
            self.app.stop_speaking()
            return

        token = object()  # identifies this reading among quick successive clicks

        def done(error):
            self.panel.tkroot.run(lambda: finished(error))

        def finished(error):
            latest = self._speaking
            if latest is not None and latest[1] is token:
                self._speaking = None
            elif latest is not None and latest[0] is button:
                return  # a newer reading from this same button is under way
            try:
                button.configure(text="Écouter")
            except tk.TclError:
                pass  # the detail view was closed meanwhile
            if error:
                self.panel.flash("Lecture impossible (voir Scribob.log)", error=True)

        if not self.app.speak(text, on_done=done):
            self.panel.open_settings("tts")
            self.panel.flash("Téléchargez une voix pour la lecture à voix haute",
                             error=True)
            return
        self._speaking = (button, token)
        button.configure(text="Arrêter")

    def _reprocess_block(self, parent, source):
        theme = self.theme
        c, px, f = theme.c, theme.px, theme.fonts
        surface = c["surface"]
        box = card(parent, theme)
        box.pack(fill="x", padx=px(16), pady=(0, px(16)))
        inner = tk.Frame(box, bg=surface)
        inner.pack(fill="x", padx=px(12), pady=px(12))

        tk.Label(inner, text="Retraiter avec l'IA", font=f["strong"], fg=c["text"],
                 bg=surface, anchor="w").pack(fill="x")
        autowrap(tk.Label(
            inner, font=f["small"], fg=c["text_muted"], bg=surface, anchor="w",
            justify="left",
            text="Repart de la transcription d'origine. Le résultat n'est pas collé : "
                 "copiez-le où vous voulez.",
        )).pack(fill="x", pady=(px(2), px(10)))

        postprocessor = self.app.postprocessor
        if not postprocessor.is_model_available():
            autowrap(tk.Label(
                inner, text="Le modèle IA local n'est pas encore téléchargé.",
                font=f["body"], fg=c["warning"], bg=surface, anchor="w", justify="left",
            )).pack(fill="x")
            ttk.Button(inner, text="Ouvrir les réglages IA",
                       command=lambda: self.panel.open_settings("ai")).pack(
                anchor="w", pady=(px(8), 0))
            return

        keys = list(PRESET_LABELS)
        names = [PRESET_LABELS[k] for k in keys]
        default = self.app.config.get("postprocess_preset", keys[0])
        preset = tk.StringVar(master=box, value=PRESET_LABELS.get(default, names[0]))
        tk.Label(inner, text="Style", font=f["small"], fg=c["text_muted"], bg=surface,
                 anchor="w").pack(fill="x")
        combo = ttk.Combobox(inner, textvariable=preset, values=names, state="readonly")
        combo.pack(fill="x", pady=(px(3), px(10)))
        combo.bind("<<ComboboxSelected>>", lambda e: combo.selection_clear())

        tk.Label(inner, text="Ou une consigne libre (facultatif)", font=f["small"],
                 fg=c["text_muted"], bg=surface, anchor="w").pack(fill="x")
        custom = tk.Text(
            inner, height=3, wrap="word", font=f["body"], bg=c["field"], fg=c["text"],
            relief="flat", bd=0, highlightthickness=1,
            highlightbackground=c["border_strong"], highlightcolor=c["accent"],
            insertbackground=c["text"], padx=px(8), pady=px(6),
            selectbackground=c["accent"], selectforeground=c["on_accent"],
        )
        custom.pack(fill="x", pady=(px(3), px(12)))

        actions = tk.Frame(inner, bg=surface)
        actions.pack(fill="x")
        apply_button = ttk.Button(actions, text="Appliquer", style="Accent.TButton")
        apply_button.pack(side="left")
        state = tk.Label(actions, font=f["small"], fg=c["text_muted"], bg=surface,
                         anchor="w")
        state.pack(side="left", fill="x", expand=True, padx=(px(10), 0))

        result = tk.Frame(inner, bg=surface)

        def show_result(text):
            for child in result.winfo_children():
                child.destroy()
            head = tk.Frame(result, bg=surface)
            head.pack(fill="x", pady=(px(14), px(4)))
            tk.Label(head, text="Résultat", font=f["small"], fg=c["text_muted"],
                     bg=surface).pack(side="left")
            ttk.Button(head, text="Copier le résultat", style="Card.TButton",
                       command=lambda: self._copy_text(text)).pack(side="right")
            body = ReadOnlyText(result, theme, bg=surface)
            body.pack(fill="x")
            body.set_text(text, self.panel.content_width - 2 * px(12) - 2)
            result.pack(fill="x")

        def run():
            instruction = custom.get("1.0", "end").strip() or None
            label = preset.get()
            preset_key = keys[names.index(label)] if label in names else None
            apply_button.state(["disabled"])
            state.configure(text="Traitement en cours…", fg=c["text_muted"])

            def worker():
                try:
                    output = postprocessor.process(
                        source, preset_key=preset_key, custom_instruction=instruction,
                    )
                    error = None if postprocessor.is_loaded else \
                        "Le modèle IA n'a pas pu être chargé (voir Scribob.log)."
                except Exception as exc:  # process() normally never raises
                    output, error = None, str(exc)
                self.panel.tkroot.run(lambda: done(output, error))

            def done(output, error):
                try:
                    if not box.winfo_exists():
                        return
                except tk.TclError:
                    return
                apply_button.state(["!disabled"])
                if error:
                    state.configure(text=error, fg=c["danger_text"])
                    return
                state.configure(text="")
                show_result(output or "")

            threading.Thread(target=worker, daemon=True, name="AdHocPostProcess").start()

        apply_button.configure(command=run)
