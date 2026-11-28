"""Scribob's visual language: palette, fonts, scaling and ttk styles.

A flat, Windows 11-like look shared by the panel. The palette follows the
system light/dark setting at the moment the panel is built.
"""
import ctypes
import sys
import tkinter.font as tkfont
from tkinter import ttk

LIGHT = {
    "bg": "#f3f3f3",
    "surface": "#fbfbfb",
    "surface_hover": "#f2f2f2",
    "surface_pressed": "#ebebeb",
    "bg_hover": "#e9e9e9",
    "field": "#ffffff",
    "border": "#e5e5e5",
    "border_strong": "#d1d1d1",
    "divider": "#ebebeb",
    "scrim": "#d8d8d8",
    "text": "#1a1a1a",
    "text_muted": "#5f5f5f",
    "text_faint": "#8a8a8a",
    "accent": "#005fb8",
    "accent_hover": "#196ebf",
    "accent_pressed": "#3183ca",
    "accent_soft": "#e1edf8",
    "accent_text": "#005fb8",
    "on_accent": "#ffffff",
    "danger": "#c42b1c",
    "danger_hover": "#b02719",
    "danger_text": "#c42b1c",
    "on_danger": "#ffffff",
    "success": "#0f7b0f",
    "warning": "#9d5d00",
    "recording": "#d13438",
    "scroll_thumb": "#c4c4c4",
    "disabled_bg": "#e6e6e6",
    "disabled_fg": "#a3a3a3",
    "switch_off": "#8a8a8a",
}

DARK = {
    "bg": "#202020",
    "surface": "#2b2b2b",
    "surface_hover": "#323232",
    "surface_pressed": "#292929",
    "bg_hover": "#2d2d2d",
    "field": "#333333",
    "border": "#363636",
    "border_strong": "#4a4a4a",
    "divider": "#383838",
    "scrim": "#141414",
    "text": "#ffffff",
    "text_muted": "#c5c5c5",
    "text_faint": "#9a9a9a",
    "accent": "#60cdff",
    "accent_hover": "#5bbae6",
    "accent_pressed": "#52a6cd",
    "accent_soft": "#253845",
    "accent_text": "#60cdff",
    "on_accent": "#000000",
    "danger": "#c42b1c",
    "danger_hover": "#d13d2f",
    "danger_text": "#ff99a4",
    "on_danger": "#ffffff",
    "success": "#6ccb5f",
    "warning": "#fce100",
    "recording": "#ff6b6b",
    "scroll_thumb": "#5c5c5c",
    "disabled_bg": "#3a3a3a",
    "disabled_fg": "#7a7a7a",
    "switch_off": "#9a9a9a",
}

# Segoe Fluent Icons (Windows 11) and Segoe MDL2 Assets (Windows 10) share
# these code points.
ICONS = {
    "back": "",
    "delete": "",
    "edit": "",
    "mic": "",
}


def enable_dpi_awareness():
    """Render crisply on scaled displays instead of being bitmap-stretched.

    Must run before the first Tk window is created. Every hard-coded pixel
    size then goes through Theme.px().
    """
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # system-aware
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def system_prefers_dark():
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as key:
            return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


def round_window_corners(win):
    """Ask DWM (Windows 11) for rounded corners and a native border/shadow."""
    if sys.platform != "win32":
        return
    try:
        hwnd = int(win.wm_frame(), 16)
        preference = ctypes.c_int(2)  # DWMWCP_ROUND
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            hwnd, 33, ctypes.byref(preference), ctypes.sizeof(preference)
        )
    except Exception:
        pass


def work_area(root):
    """(left, top, right, bottom) of the primary screen minus the taskbar."""
    if sys.platform == "win32":
        try:
            from ctypes import wintypes

            rect = wintypes.RECT()
            if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):
                return rect.left, rect.top, rect.right, rect.bottom
        except Exception:
            pass
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()


def _pick(families, *candidates):
    for name in candidates:
        if name in families:
            return name
    return candidates[-1]


class Theme:
    def __init__(self, root, dark=None):
        self.root = root
        self.dark = system_prefers_dark() if dark is None else dark
        self.c = dict(DARK if self.dark else LIGHT)
        self.scale = max(1.0, root.winfo_fpixels("1i") / 96.0)

        families = set(tkfont.families(root))
        text = _pick(families, "Segoe UI Variable Text", "Segoe UI")
        semibold = _pick(families, "Segoe UI Variable Text Semibold", "Segoe UI Semibold")
        display = _pick(families, "Segoe UI Variable Display Semib", "Segoe UI Semibold")
        icons = _pick(families, "Segoe Fluent Icons", "Segoe MDL2 Assets")
        # Sparkles only exist in the Windows 11 icon font; Windows 10 gets a bolt.
        self.ai_icon = "" if icons == "Segoe Fluent Icons" else ""

        def font(family, size):
            return tkfont.Font(root=root, family=family, size=size)

        self.fonts = {
            "body": font(text, 10),
            "small": font(text, 9),
            "strong": font(semibold, 10),
            "section": font(semibold, 10),
            "title": font(display, 13),
            "tab": font(text, 10),
            "tab_active": font(semibold, 10),
            "badge": font(semibold, 8),
            "keycap": font(semibold, 9),
            "icon": font(icons, 10),
            "icon_tile": font(icons, 13),
            "icon_small": font(icons, 8),
            "icon_large": font(icons, 28),
        }
        self._configure_styles()

    def px(self, value):
        return int(round(value * self.scale))

    def _configure_styles(self):
        c = self.c
        s = ttk.Style(self.root)
        s.theme_use("clam")
        pad_y = self.px(5)

        s.configure(
            ".",
            background=c["bg"],
            foreground=c["text"],
            font=self.fonts["body"],
            bordercolor=c["border_strong"],
            lightcolor=c["field"],
            darkcolor=c["field"],
            troughcolor=c["border"],
            focuscolor=c["accent"],
            selectbackground=c["accent"],
            selectforeground=c["on_accent"],
            insertcolor=c["text"],
            fieldbackground=c["field"],
        )

        # Tk labels default to a 2px border that offsets their text from
        # entries and text widgets; drop it for a common left edge.
        self.root.option_add("*Label.borderWidth", 0)

        # No dotted focus ring: focus shows as a colored border instead.
        s.layout("TButton", [("Button.border", {"sticky": "nswe", "border": "1", "children": [
            ("Button.padding", {"sticky": "nswe", "children": [
                ("Button.label", {"sticky": "nswe"})]})]})])
        s.layout("Segment.Toolbutton", [("Toolbutton.border", {"sticky": "nswe", "children": [
            ("Toolbutton.padding", {"sticky": "nswe", "children": [
                ("Toolbutton.label", {"sticky": "nswe"})]})]})])

        def button(name, bg, fg, border, hover, pressed, font=None, padding=None,
                   hover_fg=None):
            s.configure(
                name,
                background=bg,
                foreground=fg,
                bordercolor=border,
                lightcolor=bg,
                darkcolor=bg,
                # clam only draws the border with a raised relief; with equal
                # light/dark colors it still looks flat.
                relief="raised",
                borderwidth=1,
                padding=padding or (self.px(14), pad_y),
                anchor="center",
                font=font or self.fonts["body"],
            )
            focus_border = c["text"] if bg in (c["accent"], c["danger"]) else c["accent"]
            states = [
                ("disabled", c["disabled_bg"] if bg not in (c["bg"], c["surface"]) else bg),
                ("pressed", pressed),
                ("active", hover),
            ]
            s.map(
                name,
                background=states,
                lightcolor=states,
                darkcolor=states,
                foreground=[("disabled", c["disabled_fg"])]
                + ([("active", hover_fg)] if hover_fg else []),
                bordercolor=[
                    ("disabled", c["disabled_bg"] if border != bg else bg),
                    ("focus", focus_border),
                ],
                relief=[("pressed", "raised")],
            )

        button("TButton", c["field"], c["text"], c["border_strong"],
               c["surface_hover"], c["surface_pressed"])
        button("Accent.TButton", c["accent"], c["on_accent"], c["accent"],
               c["accent_hover"], c["accent_pressed"])
        button("Danger.TButton", c["danger"], c["on_danger"], c["danger"],
               c["danger_hover"], c["danger_hover"])
        # Borderless buttons sitting directly on the window background.
        button("Ghost.TButton", c["bg"], c["text_muted"], c["bg"],
               c["bg_hover"], c["border"], hover_fg=c["text"],
               padding=(self.px(10), self.px(4)))
        button("GhostDanger.TButton", c["bg"], c["danger_text"], c["bg"],
               c["bg_hover"], c["border"], padding=(self.px(10), self.px(4)))
        # Borderless buttons sitting on a card, colored like links.
        button("Card.TButton", c["surface"], c["accent_text"], c["surface"],
               c["surface_hover"], c["surface_pressed"],
               padding=(self.px(10), self.px(4)))
        button("Icon.TButton", c["bg"], c["text_muted"], c["bg"],
               c["bg_hover"], c["border"], font=self.fonts["icon"],
               padding=(self.px(8), self.px(6)), hover_fg=c["text"])

        # Segmented control, built from ttk radio buttons.
        s.configure(
            "Segment.Toolbutton",
            background=c["field"],
            foreground=c["text"],
            bordercolor=c["border_strong"],
            lightcolor=c["field"],
            darkcolor=c["field"],
            relief="raised",
            borderwidth=1,
            padding=(self.px(12), pad_y),
            anchor="center",
        )
        seg = [("selected", c["accent"]), ("active", c["surface_hover"])]
        s.map(
            "Segment.Toolbutton",
            background=seg,
            lightcolor=seg,
            darkcolor=seg,
            bordercolor=[("selected", c["accent"]), ("focus", c["accent"])],
            foreground=[("selected", c["on_accent"])],
            relief=[("selected", "raised"), ("pressed", "raised")],
        )

        field_border = [("focus", c["accent"]), ("hover", c["text_faint"])]
        s.configure(
            "TEntry",
            fieldbackground=c["field"],
            foreground=c["text"],
            bordercolor=c["border_strong"],
            lightcolor=c["field"],
            darkcolor=c["field"],
            padding=(self.px(8), pad_y),
            insertcolor=c["text"],
            selectbackground=c["accent"],
            selectforeground=c["on_accent"],
        )
        s.map("TEntry", bordercolor=field_border,
              lightcolor=[("focus", c["accent"])])

        s.configure(
            "TCombobox",
            fieldbackground=c["field"],
            background=c["field"],
            foreground=c["text"],
            bordercolor=c["border_strong"],
            lightcolor=c["field"],
            darkcolor=c["field"],
            arrowcolor=c["text_muted"],
            arrowsize=self.px(12),
            padding=(self.px(8), pad_y),
        )
        s.map(
            "TCombobox",
            fieldbackground=[("readonly", c["field"]), ("disabled", c["disabled_bg"])],
            background=[("readonly", "hover", c["surface_hover"]), ("readonly", c["field"])],
            foreground=[("disabled", c["disabled_fg"]), ("readonly", c["text"])],
            selectbackground=[("readonly", c["field"])],
            selectforeground=[("readonly", c["text"])],
            bordercolor=field_border,
            lightcolor=[("focus", c["accent"])],
            arrowcolor=[("disabled", c["disabled_fg"])],
        )
        s.configure(
            "ComboboxPopdownFrame",
            background=c["surface"],
            bordercolor=c["border_strong"],
            lightcolor=c["surface"],
            darkcolor=c["surface"],
            relief="solid",
            borderwidth=1,
        )
        self.root.option_add("*TCombobox*Listbox.background", c["surface"])
        self.root.option_add("*TCombobox*Listbox.foreground", c["text"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", c["accent_soft"])
        self.root.option_add("*TCombobox*Listbox.selectForeground", c["text"])
        self.root.option_add("*TCombobox*Listbox.font", self.fonts["body"])
        self.root.option_add("*TCombobox*Listbox.borderWidth", 0)
        self.root.option_add("*TCombobox*Listbox.highlightThickness", 0)
        self.root.option_add("*TCombobox*Listbox.activeStyle", "none")

        s.layout(
            "Thin.Vertical.TScrollbar",
            [("Vertical.Scrollbar.trough", {
                "sticky": "ns",
                "children": [("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})],
            })],
        )
        s.configure(
            "Thin.Vertical.TScrollbar",
            background=c["scroll_thumb"],
            troughcolor=c["bg"],
            bordercolor=c["bg"],
            lightcolor=c["scroll_thumb"],
            darkcolor=c["scroll_thumb"],
            arrowsize=self.px(6),
            width=self.px(6),
            gripcount=0,
            relief="flat",
        )
        s.map("Thin.Vertical.TScrollbar",
              background=[("active", c["text_faint"])],
              lightcolor=[("active", c["text_faint"])],
              darkcolor=[("active", c["text_faint"])])

        s.configure(
            "Accent.Horizontal.TProgressbar",
            troughcolor=c["border"],
            background=c["accent"],
            bordercolor=c["border"],
            lightcolor=c["accent"],
            darkcolor=c["accent"],
            thickness=self.px(4),
        )

        # Enter activates the focused button, like Space does.
        self.root.bind_class("TButton", "<Return>", lambda e: e.widget.invoke())
