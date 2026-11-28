"""Small custom widgets the stock Tk/ttk set lacks, styled by a Theme."""
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageDraw, ImageTk

# --- Text layout helpers ------------------------------------------------------


def wrap_lines(text, font, width):
    """Word-wrap `text` the way a Tk label/text would, measuring with `font`."""
    lines = []
    for paragraph in str(text).split("\n"):
        words = paragraph.split(" ")
        line = ""
        for word in words:
            candidate = f"{line} {word}" if line else word
            if font.measure(candidate) <= width or not line:
                line = candidate
            else:
                lines.append(line)
                line = word
        lines.append(line)
    return lines


def clamp_text(text, font, width, max_lines):
    """Collapse whitespace and cut `text` to `max_lines` wrapped lines, with "…"."""
    text = " ".join(str(text).split())
    lines = wrap_lines(text, font, width)
    if len(lines) <= max_lines:
        return text
    kept = lines[:max_lines]
    last = kept[-1]
    while last and font.measure(last + " …") > width:
        last = last[:-1]
    kept[-1] = last.rstrip() + " …"
    return " ".join(kept)


# --- Mouse wheel routing --------------------------------------------------------


_SCROLLABLES = {}


def install_wheel_routing(root):
    """Scroll whichever ScrollFrame is under the pointer.

    Readonly comboboxes would otherwise cycle their value on wheel, which
    silently changes settings while scrolling the page.
    """

    def route(event):
        try:
            widget = event.widget.winfo_containing(event.x_root, event.y_root)
        except Exception:
            return
        if isinstance(widget, tk.Text):
            first, last = widget.yview()
            if first > 0.0 or last < 1.0:
                return  # the text scrolls itself
        while widget is not None:
            target = _SCROLLABLES.get(str(widget))
            if target is not None:
                target.scroll_wheel(event.delta)
                return
            widget = getattr(widget, "master", None)

    def combobox_wheel(event):
        route(event)
        return "break"

    root.bind_all("<MouseWheel>", route, add="+")
    root.bind_class("TCombobox", "<MouseWheel>", combobox_wheel)


class ScrollFrame(tk.Frame):
    """A vertically scrolling container; put children in `.body`."""

    def __init__(self, master, theme, bg=None):
        bg = bg or theme.c["bg"]
        super().__init__(master, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.body = tk.Frame(self.canvas, bg=bg)
        self._window = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.bar = ttk.Scrollbar(
            self, orient="vertical", command=self.canvas.yview,
            style="Thin.Vertical.TScrollbar",
        )
        self._bar_visible = False
        self._bar_inset = theme.px(3)
        self.canvas.configure(yscrollcommand=self._on_yview)
        self.body.bind("<Configure>", self._on_body_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        _SCROLLABLES[str(self.canvas)] = self
        _SCROLLABLES[str(self)] = self
        self.bind("<Destroy>", self._forget, add="+")

    def _forget(self, event):
        if event.widget is self:
            _SCROLLABLES.pop(str(self.canvas), None)
            _SCROLLABLES.pop(str(self), None)

    def _on_body_configure(self, event):
        self.canvas.configure(scrollregion=(0, 0, event.width, event.height))

    def _on_canvas_configure(self, event):
        self.canvas.itemconfigure(self._window, width=event.width)

    def _on_yview(self, first, last):
        needed = float(first) > 0.0 or float(last) < 1.0
        if needed and not self._bar_visible:
            # Overlaid on the right edge so showing it never reflows the content.
            self.bar.place(relx=1.0, x=-self._bar_inset, y=0, relheight=1.0, anchor="ne")
            self._bar_visible = True
        elif not needed and self._bar_visible:
            self.bar.place_forget()
            self._bar_visible = False
        self.bar.set(first, last)

    def scroll_wheel(self, delta):
        first, last = self.canvas.yview()
        if first <= 0.0 and last >= 1.0:
            return
        self.canvas.yview_scroll(int(-delta / 120) * 3, "units")

    def scroll_to(self, fraction=0.0):
        self.canvas.yview_moveto(fraction)

    def scroll_into_view(self, widget):
        self.update_idletasks()
        total = self.body.winfo_height()
        if total <= 0:
            return
        y = widget.winfo_rooty() - self.body.winfo_rooty()
        self.canvas.yview_moveto(max(0.0, (y - 8) / total))


# --- Switch -----------------------------------------------------------------------


class Switch(tk.Label):
    """A Windows 11 style on/off toggle bound to a BooleanVar."""

    _cache = {}

    def __init__(self, master, theme, variable, command=None, bg=None):
        self.theme = theme
        self.variable = variable
        self.command = command
        self._hover = False
        self._enabled = True
        bg = bg or theme.c["surface"]
        super().__init__(
            master, bg=bg, bd=0, highlightthickness=0, cursor="hand2",
            takefocus=1,
        )
        self.bind("<Button-1>", self._toggle)
        self.bind("<space>", self._toggle)
        self.bind("<Return>", self._toggle)
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self._trace = variable.trace_add("write", lambda *a: self._render())
        self.bind("<Destroy>", self._untrace, add="+")
        self._render()

    def _untrace(self, event):
        if event.widget is self:
            try:
                self.variable.trace_remove("write", self._trace)
            except Exception:
                pass

    def set_enabled(self, enabled):
        self._enabled = enabled
        self.configure(cursor="hand2" if enabled else "arrow")
        self._render()

    def _set_hover(self, value):
        self._hover = value
        self._render()

    def _toggle(self, event=None):
        if not self._enabled:
            return "break"
        self.variable.set(not self.variable.get())
        if self.command:
            self.command()
        return "break"

    def _render(self):
        on = bool(self.variable.get())
        key = (id(self.theme), on, self._hover, self._enabled)
        image = Switch._cache.get(key)
        if image is None:
            image = self._draw(on, self._hover, self._enabled)
            Switch._cache[key] = image
        self.configure(image=image)

    def _draw(self, on, hover, enabled):
        c = self.theme.c
        factor = 4
        w, h = self.theme.px(40) * factor, self.theme.px(20) * factor
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        r = h // 2
        stroke = max(factor, self.theme.px(1) * factor)
        if not enabled:
            track, knob, outline = None, c["disabled_fg"], c["disabled_fg"]
            if on:
                track, knob, outline = c["disabled_fg"], c["surface"], None
        elif on:
            track = c["accent_hover"] if hover else c["accent"]
            knob, outline = c["on_accent"], None
        else:
            track = c["surface_hover"] if hover else None
            knob = outline = c["text_muted"] if hover else c["switch_off"]
        d.rounded_rectangle(
            (0, 0, w - 1, h - 1), radius=r, fill=track,
            outline=outline, width=stroke if outline else 0,
        )
        knob_r = int(h * (0.3 if on or hover else 0.25))
        cx = w - r if on else r
        cy = h // 2
        d.ellipse((cx - knob_r, cy - knob_r, cx + knob_r, cy + knob_r), fill=knob)
        img = img.resize((w // factor, h // factor), Image.LANCZOS)
        return ImageTk.PhotoImage(img, master=self.theme.root)


class QuickToggle(tk.Frame):
    """A Windows 11 quick-settings tile: icon, title and state, click to toggle.

    `subtitle` is a callable returning the second line, so it can reflect more
    than on/off (e.g. the selected style).
    """

    def __init__(self, master, theme, icon, title, variable, command, subtitle):
        super().__init__(master, highlightthickness=1, cursor="hand2", takefocus=1)
        px, f = theme.px, theme.fonts
        self.theme = theme
        self.variable = variable
        self.command = command
        self._subtitle = subtitle
        self._hover = False

        self._icon = tk.Label(self, text=icon, font=f["icon_tile"])
        self._icon.pack(side="left", padx=(px(12), px(10)))
        texts = tk.Frame(self)
        texts.pack(side="left", fill="x", expand=True, pady=px(9), padx=(0, px(8)))
        self._title = tk.Label(texts, text=title, font=f["strong"], anchor="w")
        self._title.pack(fill="x")
        self._sub = tk.Label(texts, font=f["small"], anchor="w")
        self._sub.pack(fill="x")
        self._texts = texts

        for widget in (self, self._icon, texts, self._title, self._sub):
            widget.bind("<Button-1>", self._toggle)
            widget.bind("<Enter>", self._on_enter)
            widget.bind("<Leave>", self._on_leave)
        self.bind("<space>", self._toggle)
        self.bind("<Return>", self._toggle)
        self.bind("<FocusIn>", lambda e: self.render(), add="+")
        self.bind("<FocusOut>", lambda e: self.render(), add="+")
        self.bind("<Configure>", lambda e: self.render(), add="+")  # re-fit subtitle
        self._trace = variable.trace_add("write", lambda *a: self.render())
        self.bind("<Destroy>", self._untrace, add="+")
        self.render()

    def _untrace(self, event):
        if event.widget is self:
            try:
                self.variable.trace_remove("write", self._trace)
            except Exception:
                pass

    def _toggle(self, event=None):
        self.variable.set(not self.variable.get())
        self.command()
        return "break"

    def _on_enter(self, event):
        if not self._hover:
            self._hover = True
            self.render()

    def _on_leave(self, event):
        def check():
            try:
                x, y = self.winfo_pointerxy()
                inside = self.winfo_containing(x, y)
            except Exception:
                inside = None
            while inside is not None and inside is not self:
                inside = getattr(inside, "master", None)
            if inside is None and self._hover:
                self._hover = False
                self.render()

        self.after(15, check)

    def render(self):
        c = self.theme.c
        try:
            focused = self.focus_get() is self
        except (KeyError, tk.TclError):
            focused = False
        if self.variable.get():
            bg = c["accent_hover"] if self._hover else c["accent"]
            fg = sub_fg = c["on_accent"]
            border = c["text"] if focused else bg
        else:
            bg = c["surface_hover"] if self._hover else c["surface"]
            fg, sub_fg = c["text"], c["text_muted"]
            border = c["accent"] if focused else c["border_strong"]
        for widget in (self, self._icon, self._texts, self._title, self._sub):
            widget.configure(bg=bg)
        self._icon.configure(fg=fg)
        self._title.configure(fg=fg)
        width = self.winfo_width() - self._icon.winfo_reqwidth() - self.theme.px(34)
        text = self._subtitle()
        if width > 20:
            text = clamp_text(text, self.theme.fonts["small"], width, 1)
        self._sub.configure(fg=sub_fg, text=text)
        self.configure(highlightbackground=border, highlightcolor=border)


# --- Small building blocks -----------------------------------------------------------


def card(master, theme, **pack):
    frame = tk.Frame(
        master, bg=theme.c["surface"], highlightthickness=1,
        highlightbackground=theme.c["border"], highlightcolor=theme.c["border"],
    )
    if pack:
        frame.pack(**pack)
    return frame


def divider(master, theme, color=None, **pack):
    line = tk.Frame(master, bg=color or theme.c["divider"], height=1)
    line.pack(fill="x", **pack)
    return line


def keycaps(master, theme, keys, bg):
    """A row of keyboard-key chips, e.g. [Ctrl] + [Espace]."""
    c = theme.c
    row = tk.Frame(master, bg=bg)
    for i, key in enumerate(keys):
        if i:
            tk.Label(row, text="+", bg=bg, fg=c["text_faint"],
                     font=theme.fonts["small"]).pack(side="left", padx=theme.px(3))
        tk.Label(
            row, text=key, bg=c["field"], fg=c["text"], font=theme.fonts["keycap"],
            padx=theme.px(7), pady=theme.px(1), highlightthickness=1,
            highlightbackground=c["border_strong"], highlightcolor=c["border_strong"],
        ).pack(side="left")
    return row


def link(master, theme, text, command, bg, fg=None, hover_fg=None, font=None):
    """A clickable text label (used where a ttk button would clash with a hover bg)."""
    c = theme.c
    fg = fg or c["text_muted"]
    hover_fg = hover_fg or c["text"]
    label = tk.Label(master, text=text, bg=bg, fg=fg, cursor="hand2",
                     font=font or theme.fonts["body"])
    label.bind("<Enter>", lambda e: label.configure(fg=hover_fg))
    label.bind("<Leave>", lambda e: label.configure(fg=fg))
    label.bind("<Button-1>", lambda e: (command(), "break")[1])
    return label


class ReadOnlyText(tk.Text):
    """Selectable, copyable, non-editable text that sizes itself to its content."""

    _NAV_KEYS = {"Left", "Right", "Up", "Down", "Home", "End", "Prior", "Next",
                 "Shift_L", "Shift_R", "Control_L", "Control_R"}

    def __init__(self, master, theme, bg, max_lines=14, font=None):
        c = theme.c
        self.theme = theme
        self.max_lines = max_lines
        self._font = font or theme.fonts["body"]
        super().__init__(
            master, wrap="word", relief="flat", bd=0, highlightthickness=0,
            bg=bg, fg=c["text"], font=self._font, height=1, padx=0, pady=0,
            insertwidth=0, cursor="xterm", selectbackground=c["accent_soft"],
            selectforeground=c["text"], inactiveselectbackground=c["accent_soft"],
            spacing1=0, spacing3=theme.px(2),
        )
        self.bind("<Key>", self._block_edits)
        for sequence in ("<<Paste>>", "<<Cut>>", "<<Clear>>", "<<PasteSelection>>"):
            self.bind(sequence, lambda e: "break")

    def _block_edits(self, event):
        if event.keysym in self._NAV_KEYS:
            return None
        if event.state & 0x4 and event.keysym.lower() in ("c", "a", "insert"):
            if event.keysym.lower() == "a":
                self.tag_add("sel", "1.0", "end-1c")
                return "break"
            return None
        return "break"

    def set_text(self, text, width):
        self.delete("1.0", "end")
        self.insert("1.0", text)
        lines = len(wrap_lines(text, self._font, width))
        self.configure(height=max(1, min(lines, self.max_lines)))


def autowrap(label):
    """Re-wrap a label to whatever width its layout gives it (pack it fill="x")."""

    def rewrap(event):
        inset = 2 * (int(label.cget("borderwidth")) + int(label.cget("padx")))
        label.configure(wraplength=max(1, event.width - inset))

    label.bind("<Configure>", rewrap, add="+")
    return label


def bind_hover(container, normal_bg, hover_bg, skip=()):
    """Tint `container` and its descendants while the pointer is over it."""

    def descendants(widget):
        for child in widget.winfo_children():
            yield child
            yield from descendants(child)

    widgets = [container] + list(descendants(container))

    def paint(color):
        for w in widgets:
            if w in skip or not isinstance(w, (tk.Frame, tk.Label)):
                continue
            try:
                w.configure(bg=color)
            except tk.TclError:
                pass

    def on_enter(event):
        paint(hover_bg)

    def on_leave(event):
        def check():
            try:
                x, y = container.winfo_pointerxy()
                inside = container.winfo_containing(x, y)
            except Exception:
                inside = None
            while inside is not None and inside is not container:
                inside = getattr(inside, "master", None)
            if inside is None:
                paint(normal_bg)

        container.after(15, check)

    for w in widgets:
        w.bind("<Enter>", on_enter, add="+")
        w.bind("<Leave>", on_leave, add="+")
