"""The one Scribob window: a flyout anchored above the notification area.

Opened by clicking the tray icon, it gathers everything: status and on/off
switch, dictation history, custom vocabulary and settings. Like Windows 11's
own flyouts it has no title bar, stays out of the taskbar and Alt+Tab, and
hides as soon as it loses focus (or on Escape, or on a second click).
"""
import threading
import time
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageTk

import hotkey
import status
from page_history import HistoryPage
from page_settings import SettingsPage
from page_vocabulary import VocabularyPage
from paths import logo_path
from postprocessor import PRESET_LABELS
from theme import ICONS, Theme, round_window_corners, system_prefers_dark, work_area
from version import get_version
from widgets import QuickToggle, autowrap, divider, install_wheel_routing

WIDTH = 440
HEIGHT = 720
MARGIN = 12

TABS = (
    ("history", "Historique"),
    ("vocabulary", "Vocabulaire"),
    ("settings", "Réglages"),
)


class Panel:
    def __init__(self, app, tkroot):
        self.app = app
        self.tkroot = tkroot
        self.win = None
        self.theme = None
        self.pages = {}
        self._current_tab = "history"
        self._visible = False
        self._wheel_installed = False
        self._last_toggle = 0.0
        self._last_autohide = 0.0
        self._flash_job = None
        self._poll_job = None
        self._sheet = None
        self._target = (0, 0)

    # --- Thread-safe entry points ----------------------------------------------

    def prepare(self):
        """Build the window ahead of time so the first click opens it instantly."""
        self.tkroot.run(self._ensure_built)

    def toggle(self):
        self.tkroot.run(self._toggle)

    def notify_state(self):
        self.tkroot.run(self._refresh_state)

    def notify_history(self):
        self.tkroot.run(self._refresh_history)

    # --- Show / hide ---------------------------------------------------------------

    def _toggle(self):
        now = time.monotonic()
        if now - self._last_toggle < 0.3:
            return  # double click on the tray icon
        self._last_toggle = now
        if self._visible:
            self._hide()
        elif now - self._last_autohide < 0.4:
            # This very click took focus away and already closed the panel.
            return
        else:
            self._show()

    def _ensure_built(self):
        dark = system_prefers_dark()
        if self.win is not None and self.theme.dark != dark:
            self._destroy()
        if self.win is None:
            self._build(dark)

    def _show(self):
        self._ensure_built()
        win = self.win
        x, y, w, h = self._geometry()
        self._target = (x, y)
        offset = self.theme.px(14)
        win.geometry(f"{w}x{h}+{x}+{y + offset}")
        self._refresh_state()
        for page in self.pages.values():
            page.refresh()
        try:
            win.attributes("-alpha", 0.0)
        except tk.TclError:
            pass
        win.deiconify()
        win.lift()
        win.update_idletasks()
        round_window_corners(win)
        win.focus_force()
        self._visible = True
        self._animate_in(1, w, h)
        self._poll()

    def _animate_in(self, step, w, h, steps=6):
        if not self._visible or self.win is None:
            return
        progress = 1 - (1 - step / steps) ** 3  # ease-out
        x, y = self._target
        offset = int(self.theme.px(14) * (1 - progress))
        try:
            self.win.geometry(f"{w}x{h}+{x}+{y + offset}")
            self.win.attributes("-alpha", progress)
        except tk.TclError:
            return
        if step < steps:
            self.win.after(14, self._animate_in, step + 1, w, h, steps)

    def _hide(self, auto=False):
        if not self._visible:
            return
        self._visible = False
        if auto:
            self._last_autohide = time.monotonic()
        self.close_sheet()
        for page in self.pages.values():
            page.on_hide()
        if self._poll_job is not None:
            self.win.after_cancel(self._poll_job)
            self._poll_job = None
        self.win.withdraw()

    def _destroy(self):
        self._visible = False
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        self.win = None
        self.pages = {}
        self._sheet = None

    def _geometry(self):
        root = self.tkroot.root
        px = self.theme.px
        left, top, right, bottom = work_area(root)
        margin = px(MARGIN)
        w = px(WIDTH)
        h = min(px(HEIGHT), bottom - top - 2 * margin)
        # Hug the corner next to the taskbar, wherever it is docked.
        taskbar_left = left > 0
        taskbar_top = top > 0 and bottom >= root.winfo_screenheight()
        x = left + margin if taskbar_left else right - w - margin
        y = top + margin if taskbar_top else bottom - h - margin
        return x, y, w, h

    def _on_focus_out(self, event):
        if self._visible:
            self.win.after(120, self._check_focus)

    def _check_focus(self):
        if not self._visible or self.win is None:
            return
        try:
            focused = self.win.tk.call("focus")
        except tk.TclError:
            focused = ""
        if not str(focused):
            self._hide(auto=True)

    def _on_escape(self, event=None):
        if self._sheet is not None:
            self.close_sheet()
            return "break"
        page = self.pages.get(self._current_tab)
        if page is not None and page.on_escape():
            return "break"
        self._hide()
        return "break"

    def _poll(self):
        """Refresh live statuses (models loading, downloads…) while visible."""
        if not self._visible or self.win is None:
            return
        for page in self.pages.values():
            page.tick()
        self._ai_tile.render()  # the AI model may have finished downloading
        self._poll_job = self.win.after(1000, self._poll)

    # --- Build ---------------------------------------------------------------------

    def _build(self, dark):
        root = self.tkroot.root
        self.theme = theme = Theme(root, dark=dark)
        c, px = theme.c, theme.px
        if not self._wheel_installed:
            install_wheel_routing(root)
            self._wheel_installed = True

        # Width of a full-width card, used by pages to wrap text precisely.
        self.content_width = px(WIDTH) - 2 - 2 * px(16)

        win = tk.Toplevel(root)
        self.win = win
        win.withdraw()
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.title("Scribob")
        win.configure(bg=c["border_strong"])

        shell = tk.Frame(win, bg=c["bg"])
        shell.pack(fill="both", expand=True, padx=1, pady=1)
        self.shell = shell

        self._build_header(shell)
        self._build_quick_toggles(shell)
        self._build_tabs(shell)
        self._build_footer(shell)

        self.body = tk.Frame(shell, bg=c["bg"])
        self.body.pack(fill="both", expand=True)
        self.pages = {
            "history": HistoryPage(self, self.body),
            "vocabulary": VocabularyPage(self, self.body),
            "settings": SettingsPage(self, self.body),
        }
        self.select_tab(self._current_tab)

        win.bind("<Escape>", self._on_escape)
        win.bind("<FocusOut>", self._on_focus_out, add="+")
        win.bind("<Control-Tab>", lambda e: self._cycle_tab())
        for index, (key, _label) in enumerate(TABS, start=1):
            win.bind(f"<Control-Key-{index}>", lambda e, k=key: self._shortcut_tab(k))

    def _build_header(self, parent):
        theme = self.theme
        c, px, f = theme.c, theme.px, theme.fonts
        header = tk.Frame(parent, bg=c["bg"])
        header.pack(fill="x", padx=px(16), pady=(px(16), px(10)))

        size = px(36)
        logo = Image.open(logo_path()).convert("RGBA").resize((size, size), Image.LANCZOS)
        self._logo = ImageTk.PhotoImage(logo, master=self.win)
        tk.Label(header, image=self._logo, bg=c["bg"]).pack(side="left")

        texts = tk.Frame(header, bg=c["bg"])
        texts.pack(side="left", fill="x", expand=True, padx=(px(10), 0))
        tk.Label(
            texts, text="Scribob", font=f["title"], fg=c["text"], bg=c["bg"], anchor="w",
        ).pack(fill="x")
        line = tk.Frame(texts, bg=c["bg"])
        line.pack(fill="x")
        self._status_dot = tk.Label(line, text="●", font=f["small"], bg=c["bg"])
        self._status_dot.pack(side="left", anchor="n")
        self._status_text = autowrap(tk.Label(
            line, font=f["small"], fg=c["text_muted"], bg=c["bg"], anchor="w",
            justify="left",
        ))
        self._status_text.pack(side="left", fill="x", expand=True, padx=(px(4), 0))

    def _build_quick_toggles(self, parent):
        """The two things worth flipping in one click: dictation and AI."""
        theme = self.theme
        px = theme.px
        row = tk.Frame(parent, bg=theme.c["bg"])
        row.pack(fill="x", padx=px(16), pady=(0, px(12)))
        row.columnconfigure((0, 1), weight=1, uniform="tiles")

        self._enabled_var = tk.BooleanVar(master=self.win, value=self.app.enabled)
        self._dictation_tile = QuickToggle(
            row, theme, ICONS["mic"], "Dictée", self._enabled_var,
            command=self._on_switch,
            subtitle=lambda: "Activée" if self._enabled_var.get() else "En pause",
        )
        self._dictation_tile.grid(row=0, column=0, sticky="nsew", padx=(0, px(4)))

        # Shared with the switch in Réglages, so both always agree.
        self.ai_var = tk.BooleanVar(
            master=self.win, value=bool(self.app.config.get("postprocess_enabled", False)))
        self._ai_tile = QuickToggle(
            row, theme, theme.ai_icon, "Mise en forme IA", self.ai_var,
            command=self._on_ai_toggle, subtitle=self._ai_subtitle,
        )
        self._ai_tile.grid(row=0, column=1, sticky="nsew", padx=(px(4), 0))

    def _ai_subtitle(self):
        if not self.ai_var.get():
            return "Désactivée"
        if not self.app.postprocessor.is_model_available():
            return "Modèle à télécharger"
        key = self.app.config.get("postprocess_preset", "resume")
        label = PRESET_LABELS.get(key, next(iter(PRESET_LABELS.values())))
        return label.split(" (")[0]

    def _on_ai_toggle(self):
        enabled = self.ai_var.get()
        try:
            self.app.update_config({"postprocess_enabled": enabled})
        except Exception:
            self.ai_var.set(not enabled)
            self.flash("Échec de l'enregistrement (voir Scribob.log)", error=True)
            return
        if enabled and not self.app.postprocessor.is_model_available():
            self.open_settings("ai")
            self.flash("Téléchargez le modèle IA pour l'utiliser", error=True)
        else:
            self.flash("Mise en forme IA activée" if enabled else "Mise en forme IA désactivée")

    def config_changed(self):
        """A page saved settings: refresh what summarizes them up top."""
        self._refresh_state()
        self._ai_tile.render()

    def _build_tabs(self, parent):
        theme = self.theme
        c, px, f = theme.c, theme.px, theme.fonts
        bar = tk.Frame(parent, bg=c["bg"])
        bar.pack(fill="x", padx=px(16))
        self._tabs = {}
        for key, label in TABS:
            column = tk.Frame(bar, bg=c["bg"])
            column.pack(side="left", padx=(0, px(22)))
            text = tk.Label(
                column, text=label, font=f["tab"], fg=c["text_muted"], bg=c["bg"],
                cursor="hand2", pady=px(6),
            )
            text.pack()
            indicator = tk.Frame(column, height=px(3), bg=c["bg"])
            indicator.pack(fill="x", padx=px(2))
            text.bind("<Button-1>", lambda e, k=key: self.select_tab(k))
            text.bind("<Enter>", lambda e, t=text: t.configure(fg=c["text"]))
            text.bind("<Leave>", lambda e, k=key: self._paint_tab(k))
            self._tabs[key] = (text, indicator)
        divider(parent, theme, color=c["border"])

    def _paint_tab(self, key):
        c = self.theme.c
        text, indicator = self._tabs[key]
        active = key == self._current_tab
        text.configure(fg=c["text"] if active else c["text_muted"])
        indicator.configure(bg=c["accent"] if active else c["bg"])

    def _build_footer(self, parent):
        theme = self.theme
        c, px, f = theme.c, theme.px, theme.fonts
        footer = tk.Frame(parent, bg=c["bg"])
        footer.pack(side="bottom", fill="x", padx=(px(16), px(8)), pady=px(6))
        divider(parent, theme, color=c["border"], side="bottom")

        tk.Label(
            footer, text=f"v{get_version()}", font=f["small"], fg=c["text_faint"],
            bg=c["bg"],
        ).pack(side="left")
        ttk.Button(
            footer, text="Quitter Scribob", style="Ghost.TButton", command=self._quit,
        ).pack(side="right")
        self._flash = tk.Label(footer, font=f["small"], fg=c["success"], bg=c["bg"],
                               anchor="w")
        self._flash.pack(side="left", fill="x", expand=True, padx=(px(12), 0))

    # --- Navigation ------------------------------------------------------------------

    def select_tab(self, key):
        if key not in self.pages:
            return
        previous = self.pages.get(self._current_tab)
        if previous is not None:
            previous.frame.pack_forget()
        self._current_tab = key
        self.pages[key].frame.pack(fill="both", expand=True)
        for tab in self._tabs:
            self._paint_tab(tab)
        if self._visible:
            self.pages[key].refresh()

    def _capturing_hotkey(self):
        settings = self.pages.get("settings")
        return settings is not None and settings.capturing

    def _shortcut_tab(self, key):
        # Keys typed while recording a new hotkey are not navigation.
        if not self._capturing_hotkey():
            self.select_tab(key)
        return "break"

    def _cycle_tab(self):
        if not self._capturing_hotkey():
            keys = [k for k, _ in TABS]
            self.select_tab(keys[(keys.index(self._current_tab) + 1) % len(keys)])
        return "break"

    def open_settings(self, section=None):
        self.select_tab("settings")
        if section:
            self.pages["settings"].reveal(section)

    # --- State -------------------------------------------------------------------------

    def _refresh_state(self):
        if self.win is None:
            return
        c = self.theme.c
        state = self.app.state
        colors = {
            status.READY: c["success"],
            status.LISTENING: c["recording"],
            status.TRANSCRIBING: c["accent"],
            status.POSTPROCESSING: c["accent"],
            status.DISABLED: c["text_faint"],
            status.LOADING: c["warning"],
            status.ERROR: c["danger_text"],
        }
        config = self.app.config
        keys = hotkey.describe(config.get("hotkey"))
        if state == status.READY:
            if config.get("mode", "push_to_talk") == "toggle":
                text = f"Prêt · appuyez sur {keys} pour dicter"
            else:
                text = f"Prêt · maintenez {keys} pour dicter"
        elif state == status.DISABLED:
            text = "En pause · la dictée est désactivée"
        elif state == status.ERROR:
            text = "Erreur · détails dans Scribob.log"
        else:
            text = status.LABELS.get(state, state)
        self._status_dot.configure(fg=colors.get(state, c["text_faint"]))
        self._status_text.configure(text=text)
        if self._enabled_var.get() != self.app.enabled:
            self._enabled_var.set(self.app.enabled)

    def _refresh_history(self):
        page = self.pages.get("history")
        if page is not None and self._visible:
            page.refresh()

    def _on_switch(self):
        if self._enabled_var.get() != self.app.enabled:
            self.app.toggle_enabled()

    def _quit(self):
        self._hide()
        # quit() joins the Tk thread, so it cannot run on it.
        threading.Thread(target=self.app.quit, daemon=True, name="Quit").start()

    # --- Feedback ------------------------------------------------------------------------

    def flash(self, message, error=False):
        """Brief confirmation in the footer ("Copié", "Réglage enregistré"…)."""
        if self.win is None:
            return
        c = self.theme.c
        self._flash.configure(
            text=message if error else f"✓  {message}",
            fg=c["danger_text"] if error else c["success"],
        )
        if self._flash_job is not None:
            self.win.after_cancel(self._flash_job)
        self._flash_job = self.win.after(
            4000 if error else 2200, lambda: self._flash.configure(text="")
        )

    def confirm(self, title, message, action_label, on_confirm):
        """Modal confirmation drawn inside the panel; the safe choice has focus."""
        theme = self.theme
        c, px, f = theme.c, theme.px, theme.fonts
        self.close_sheet()

        sheet = tk.Label(self.shell, bg=c["scrim"])
        backdrop = self._backdrop()
        if backdrop is not None:
            sheet.configure(image=backdrop)
            sheet.image = backdrop
        sheet.place(x=0, y=0, relwidth=1, relheight=1)
        self._sheet = sheet

        box = tk.Frame(sheet, bg=c["surface"], highlightthickness=1,
                       highlightbackground=c["border_strong"])
        box.place(relx=0.5, rely=0.42, anchor="center", width=px(WIDTH - 64))
        inner = tk.Frame(box, bg=c["surface"])
        inner.pack(fill="both", expand=True, padx=px(20), pady=(px(18), px(16)))

        tk.Label(inner, text=title, font=f["title"], fg=c["text"], bg=c["surface"],
                 anchor="w").pack(fill="x")
        autowrap(tk.Label(
            inner, text=message, font=f["body"], fg=c["text_muted"], bg=c["surface"],
            anchor="w", justify="left",
        )).pack(fill="x", pady=(px(8), 0))

        buttons = tk.Frame(inner, bg=c["surface"])
        buttons.pack(fill="x", pady=(px(20), 0))
        buttons.columnconfigure((0, 1), weight=1, uniform="buttons")

        def accept():
            self.close_sheet()
            on_confirm()

        ttk.Button(buttons, text=action_label, style="Danger.TButton",
                   command=accept).grid(row=0, column=0, sticky="ew", padx=(0, px(4)))
        cancel = ttk.Button(buttons, text="Annuler", command=self.close_sheet)
        cancel.grid(row=0, column=1, sticky="ew", padx=(px(4), 0))
        sheet.bind("<Button-1>", lambda e: self.close_sheet() if e.widget is sheet else None)
        cancel.focus_set()

    def _backdrop(self):
        """The panel as it looks now, dimmed and blurred, to sit behind a dialog."""
        try:
            from PIL import ImageFilter, ImageGrab

            shell = self.shell
            shell.update_idletasks()
            x, y = shell.winfo_rootx(), shell.winfo_rooty()
            w, h = shell.winfo_width(), shell.winfo_height()
            shot = ImageGrab.grab((x, y, x + w, y + h), all_screens=True).convert("RGB")
            shot = shot.filter(ImageFilter.GaussianBlur(self.theme.px(2)))
            shade = Image.new("RGB", shot.size, (0, 0, 0))
            shot = Image.blend(shot, shade, 0.55 if self.theme.dark else 0.32)
            return ImageTk.PhotoImage(shot, master=self.win)
        except Exception:
            return None

    def close_sheet(self):
        if self._sheet is not None:
            try:
                self._sheet.destroy()
            except tk.TclError:
                pass
            self._sheet = None
