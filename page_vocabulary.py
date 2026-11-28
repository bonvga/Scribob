"""Vocabulary tab: words Whisper mishears, and how it tends to mishear them."""
import tkinter as tk
from tkinter import ttk

from logger import log
from theme import ICONS
from widgets import ScrollFrame, autowrap, bind_hover, card, divider, link


class VocabularyPage:
    def __init__(self, panel, parent):
        self.panel = panel
        self.app = panel.app
        self.theme = panel.theme
        c = self.theme.c
        self.frame = tk.Frame(parent, bg=c["bg"])
        self._vocab = []
        self._editing = None
        self._build()

    # --- Page protocol ---------------------------------------------------------------

    def refresh(self):
        self._vocab = [dict(e) for e in self.app.config.get("vocabulary") or []]
        self._render_list()

    def tick(self):
        pass

    def on_hide(self):
        self._error.configure(text="")

    def on_escape(self):
        if self._editing is not None:
            self._reset_form()
            return True
        return False

    # --- Build ---------------------------------------------------------------------------

    def _build(self):
        theme = self.theme
        c, px, f = theme.c, theme.px, theme.fonts
        surface = c["surface"]

        autowrap(tk.Label(
            self.frame, font=f["small"], fg=c["text_muted"], bg=c["bg"], anchor="w",
            justify="left",
            text="Les mots que Scribob entend mal : noms propres, marques, acronymes. "
                 "Le mot aide la reconnaissance, et chaque variante entendue est "
                 "remplacée par lui.",
        )).pack(fill="x", padx=px(16), pady=(px(12), px(10)))

        form = card(self.frame, theme, fill="x", padx=px(16))
        inner = tk.Frame(form, bg=surface)
        inner.pack(fill="x", padx=px(12), pady=px(12))
        self._form_title = tk.Label(inner, text="Ajouter un mot", font=f["strong"],
                                    fg=c["text"], bg=surface, anchor="w")
        self._form_title.pack(fill="x", pady=(0, px(8)))

        self._term = tk.StringVar(master=self.frame)
        self._aliases = tk.StringVar(master=self.frame)
        tk.Label(inner, text="Mot correct", font=f["small"], fg=c["text_muted"],
                 bg=surface, anchor="w").pack(fill="x")
        self._term_entry = ttk.Entry(inner, textvariable=self._term)
        self._term_entry.pack(fill="x", pady=(px(3), px(8)))
        tk.Label(inner, text="Variantes entendues à sa place, séparées par des virgules",
                 font=f["small"], fg=c["text_muted"], bg=surface, anchor="w").pack(fill="x")
        alias_entry = ttk.Entry(inner, textvariable=self._aliases)
        alias_entry.pack(fill="x", pady=(px(3), px(4)))
        autowrap(tk.Label(
            inner, font=f["small"], fg=c["text_faint"], bg=surface, anchor="w",
            justify="left",
            text="Ex. : Adyen ← ADN, adienne. Évitez les variantes qui sont aussi des "
                 "mots courants : elles seraient remplacées partout.",
        )).pack(fill="x", pady=(0, px(10)))

        actions = tk.Frame(inner, bg=surface)
        actions.pack(fill="x")
        self._submit = ttk.Button(actions, text="Ajouter", style="Accent.TButton",
                                  command=self._on_submit)
        self._submit.pack(side="left")
        self._cancel = ttk.Button(actions, text="Annuler", command=self._reset_form)
        self._error = tk.Label(actions, font=f["small"], fg=c["danger_text"], bg=surface,
                               anchor="w")
        self._error.pack(side="left", fill="x", expand=True, padx=(px(10), 0))
        for entry in (self._term_entry, alias_entry):
            entry.bind("<Return>", lambda e: self._on_submit())

        header = tk.Frame(self.frame, bg=c["bg"])
        header.pack(fill="x", padx=px(16), pady=(px(16), px(6)))
        self._count = tk.Label(header, font=f["section"], fg=c["text"], bg=c["bg"])
        self._count.pack(side="left")

        self.scroll = ScrollFrame(self.frame, theme)
        self.scroll.pack(fill="both", expand=True)

    # --- List ------------------------------------------------------------------------------

    def _render_list(self):
        theme = self.theme
        c, px, f = theme.c, theme.px, theme.fonts
        surface = c["surface"]
        for child in self.scroll.body.winfo_children():
            child.destroy()

        count = len(self._vocab)
        self._count.configure(
            text="Mes mots" if not count else f"Mes mots ({count})"
        )
        if not count:
            autowrap(tk.Label(
                self.scroll.body, font=f["small"], fg=c["text_faint"], bg=c["bg"],
                anchor="w", justify="left",
                text="Aucun mot pour l'instant.",
            )).pack(fill="x", padx=px(16))
            return

        box = card(self.scroll.body, theme, fill="x", padx=px(16), pady=(0, px(16)))
        for index, entry in enumerate(self._vocab):
            if index:
                divider(box, theme)
            row = tk.Frame(box, bg=surface, cursor="hand2")
            row.pack(fill="x")

            buttons = tk.Frame(row, bg=surface)
            buttons.pack(side="right", padx=(0, px(6)))
            edit = link(buttons, theme, ICONS["edit"], lambda i=index: self._start_edit(i),
                        bg=surface, font=f["icon"])
            edit.configure(padx=px(7), pady=px(6))
            edit.pack(side="left")
            delete = link(buttons, theme, ICONS["delete"], lambda i=index: self._delete(i),
                          bg=surface, font=f["icon"], hover_fg=c["danger_text"])
            delete.configure(padx=px(7), pady=px(6))
            delete.pack(side="left")

            texts = tk.Frame(row, bg=surface)
            texts.pack(side="left", fill="x", expand=True, padx=(px(12), 0), pady=px(8))
            term = tk.Label(texts, text=entry.get("term", ""), font=f["strong"],
                            fg=c["text"], bg=surface, anchor="w")
            term.pack(fill="x")
            aliases = ", ".join(entry.get("aliases") or [])
            detail = autowrap(tk.Label(
                texts, font=f["small"], fg=c["text_muted"], bg=surface, anchor="w",
                justify="left",
                text=f"Remplace : {aliases}" if aliases else "Aide seulement la reconnaissance",
            ))
            detail.pack(fill="x")
            for widget in (row, texts, term, detail):
                widget.bind("<Button-1>", lambda e, i=index: self._start_edit(i))
            bind_hover(row, surface, c["surface_hover"])

    # --- Editing ----------------------------------------------------------------------------

    def _start_edit(self, index):
        entry = self._vocab[index]
        self._editing = index
        self._term.set(entry.get("term", ""))
        self._aliases.set(", ".join(entry.get("aliases") or []))
        self._form_title.configure(text=f"Modifier « {entry.get('term', '')} »")
        self._submit.configure(text="Enregistrer")
        self._cancel.pack(side="left", padx=(self.theme.px(6), 0), after=self._submit)
        self._error.configure(text="")
        self._term_entry.focus_set()
        self._term_entry.icursor("end")

    def _reset_form(self):
        self._editing = None
        self._term.set("")
        self._aliases.set("")
        self._form_title.configure(text="Ajouter un mot")
        self._submit.configure(text="Ajouter")
        self._cancel.pack_forget()
        self._error.configure(text="")

    def _on_submit(self):
        term = " ".join(self._term.get().split())
        aliases = [a.strip() for a in self._aliases.get().split(",") if a.strip()]
        if not term:
            self._error.configure(text="Saisissez le mot correct.")
            self._term_entry.focus_set()
            return
        for index, entry in enumerate(self._vocab):
            if index != self._editing and entry.get("term", "").casefold() == term.casefold():
                self._error.configure(text=f"« {term} » est déjà dans la liste.")
                return

        vocab = list(self._vocab)
        new_entry = {"term": term, "aliases": aliases}
        if self._editing is not None:
            vocab[self._editing] = new_entry
        else:
            vocab.insert(0, new_entry)
        if self._save(vocab, "Mot enregistré"):
            self._reset_form()
            self._term_entry.focus_set()

    def _delete(self, index):
        vocab = list(self._vocab)
        removed = vocab.pop(index)
        if self._editing == index:
            self._reset_form()
        elif self._editing is not None and self._editing > index:
            self._editing -= 1
        self._save(vocab, f"« {removed.get('term', '')} » supprimé")

    def _save(self, vocab, message):
        try:
            self.app.update_config({"vocabulary": vocab})
        except Exception as exc:
            log.exception("Impossible d'enregistrer le vocabulaire: %s", exc)
            self.panel.flash("Échec de l'enregistrement (voir Scribob.log)", error=True)
            return False
        self._vocab = vocab
        self._render_list()
        self.panel.flash(message)
        return True
