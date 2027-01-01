"""1.8.1 visual theme: dark workshop palette from the approved mockups, with an optional light palette.

Colour roles (same in both palettes):
  blue   actions and measured values (Find battery, pack voltage)
  green  OK / connected / unlocked (Connect, Read all, SBS OK)
  orange warning, sealed, high cycle count, imbalance
  red    locked, permanent failure active, low charge
  gray   unknown / not read

Older pages were drawn for a light background with hard-coded colours. ``restyle`` walks a widget tree and maps
those light backgrounds and dark text colours to the active palette, so every existing page stays readable without
being rewritten. Canvases keep their own drawing colours (connector drawings, charts) and are left as panels.
"""
import json
import os
import sys
import tkinter as tk
from tkinter import ttk

DARK = dict(
    name="dark",
    bg="#121417", panel="#181b20", card="#1d2026", card2="#24282f", border="#363b44", line="#2b3038",
    side="#13223a", side_hover="#1b3052", side_sel="#2563eb", side_fg="#e6edf7", side_muted="#93a4bd",
    text="#f3f4f6", text2="#cfd5dd", muted="#9aa3ae",
    blue="#3b82f6", blue_btn="#2563eb", blue_dark="#1d4ed8",
    green="#22c55e", green_btn="#15803d", green_dark="#166534",
    orange="#f59e0b", orange2="#f97316", red="#ef4444",
    badge_gray=("#2c3038", "#e5e7eb"), badge_green=("#123d22", "#4ade80"),
    badge_orange=("#43230a", "#fb923c"), badge_red=("#4a1414", "#f87171"), badge_blue=("#172a4d", "#93c5fd"),
    track="#2d323a", entry="#24282f", select="#2563eb", pill_sel=("#f3f4f6", "#111827"),
)
LIGHT = dict(
    name="light",
    bg="#f1f5f9", panel="#e8eef4", card="#ffffff", card2="#f4f7fa", border="#cbd5e1", line="#e2e8f0",
    side="#16334a", side_hover="#23496a", side_sel="#2563eb", side_fg="#ffffff", side_muted="#b8c7d6",
    text="#16334a", text2="#334155", muted="#64748b",
    blue="#1d4ed8", blue_btn="#2563eb", blue_dark="#1d4ed8",
    green="#15803d", green_btn="#15803d", green_dark="#166534",
    orange="#b45309", orange2="#c2410c", red="#b91c1c",
    badge_gray=("#e2e8f0", "#334155"), badge_green=("#dcfce7", "#166534"),
    badge_orange=("#ffedd5", "#9a3412"), badge_red=("#fee2e2", "#991b1b"), badge_blue=("#dbeafe", "#1e40af"),
    track="#e2e8f0", entry="#ffffff", select="#2563eb", pill_sel=("#16334a", "#ffffff"),
)
P = dict(DARK)          # the active palette; modules read theme.P[...] when they draw
FONT = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"


def font(size=10, weight="normal"):
    return (FONT, size, weight)


def settings_path():
    appdata = os.environ.get("APPDATA")
    base = os.path.join(appdata, "ShubietahBMS") if appdata else os.path.join(os.path.expanduser("~"), ".config", "shubietah-bms")
    return os.path.join(base, "settings.json")


def load_settings(path=None):
    try:
        with open(path or settings_path(), encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def show_simulator(path=None):
    """The simulated pack is hidden from the adapter lists unless turned on in Settings › Preferences
    (or for automated tests, which set FWSTUDIO_BMS_FAKE)."""
    if os.environ.get("FWSTUDIO_BMS_FAKE"):
        return True
    return bool(load_settings(path).get("show_simulator"))


def save_settings(values, path=None):
    path = path or settings_path()
    data = load_settings(path)
    data.update(values)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)
    os.replace(tmp, path)
    return data


def choose(name=None):
    """Select the palette by name ('dark' default, 'light'); BMS_THEME overrides the saved choice."""
    name = os.environ.get("BMS_THEME") or name or load_settings().get("theme") or "dark"
    P.clear()
    P.update(LIGHT if name == "light" else DARK)
    return P["name"]


# ---- colour helpers -------------------------------------------------------------------------------------------
def _rgb(widget, color):
    try:
        r, g, b = widget.winfo_rgb(color)
    except tk.TclError:
        return None
    return r / 65535, g / 65535, b / 65535


def _lum(rgb):
    r, g, b = rgb
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(c * 255))) for c in rgb)


def map_bg(widget, color):
    """Light backgrounds of older pages -> dark card shades; saturated colours keep their hue but darken."""
    rgb = _rgb(widget, color)
    if rgb is None:
        return color
    lum = _lum(rgb)
    spread = max(rgb) - min(rgb)
    if lum >= 0.93:
        return P["card"]
    if lum >= 0.8 and spread < 0.12:
        return P["card2"]
    if lum >= 0.7:                          # tinted light panels (e.g. pale teal, pale amber)
        return _hex(tuple(0.16 + 0.22 * c for c in rgb))
    return color


def map_fg(widget, color):
    """Dark text of older pages -> light text; dark saturated status colours brighten, keeping their hue."""
    rgb = _rgb(widget, color)
    if rgb is None:
        return color
    lum = _lum(rgb)
    if lum >= 0.45:
        return color
    spread = max(rgb) - min(rgb)
    if spread < 0.18:                       # ink, slate, black
        return P["text"] if lum < 0.2 else P["text2"]
    top = max(rgb)
    k = min(3.2, 0.85 / max(top, 0.05))
    lifted = tuple(min(1.0, c * k) for c in rgb)
    return _hex(tuple(0.75 * c + 0.25 * 1.0 for c in lifted))


_TK_BG = ("background", "activebackground", "highlightbackground", "selectcolor", "insertbackground")
_TK_FG = ("foreground", "activeforeground", "disabledforeground")
SKIP = "_theme_skip"   # widgets created by the new UI (already in palette colours) carry this attribute


def restyle(widget):
    """Map hard-coded light colours under ``widget`` to the dark palette. No-op in the light palette."""
    if P["name"] != "dark":
        return
    stack = [widget]
    while stack:
        w = stack.pop()
        if getattr(w, SKIP, False):
            continue
        stack.extend(w.winfo_children())
        cls = w.winfo_class()
        if cls == "Canvas" or getattr(w, "_themed", False):
            continue
        try:
            if isinstance(w, ttk.Widget):
                if cls in ("TLabel", "TCheckbutton", "TRadiobutton"):
                    fg = str(w.cget("foreground") or "")
                    if fg:
                        w.configure(foreground=map_fg(w, fg))
                    bg = str(w.cget("background") or "")
                    if bg:
                        w.configure(background=map_bg(w, bg))
                w._themed = True
                continue
            keys = w.keys()
            for key in _TK_BG:
                if key in keys:
                    value = str(w.cget(key))
                    if value:
                        new = map_bg(w, value) if key != "insertbackground" else P["text"]
                        if new != value:
                            w.configure({key: new})
            for key in _TK_FG:
                if key in keys:
                    value = str(w.cget(key))
                    if value:
                        new = map_fg(w, value)
                        if new != value:
                            w.configure({key: new})
            if cls == "Text":
                for tag in w.tag_names():
                    for key, fn in (("foreground", map_fg), ("background", map_bg)):
                        value = str(w.tag_cget(tag, key) or "")
                        if value:
                            w.tag_configure(tag, **{key: fn(w, value)})
            w._themed = True
        except tk.TclError:
            pass


def watch(root):
    """Restyle every widget the first time it is shown, including pages and dialogs built later."""
    if P["name"] != "dark":
        return

    def mapped(event):
        w = event.widget
        if isinstance(w, tk.Misc) and not getattr(w, "_themed", False):
            restyle(w)
    for cls in ("Toplevel", "Frame", "Label", "Text", "Listbox", "Button", "Checkbutton", "Radiobutton",
                "Labelframe", "Message", "Entry", "Spinbox", "Scale", "TFrame", "TLabelframe", "TNotebook",
                "Treeview", "TLabel", "TPanedwindow"):
        root.bind_class(cls, "<Map>", mapped, add="+")


def autowrap(root):
    """Labels with a fixed wraplength wrap to the space they actually get, so narrow windows don't clip text."""
    def resized(event):
        w = event.widget
        try:
            current = int(w.winfo_fpixels(str(w.cget("wraplength")) or "0"))
        except (tk.TclError, ValueError, AttributeError):
            return
        first = getattr(w, "_wrap0", None)
        if first is None:
            if current <= 0:
                return
            w._wrap0 = first = current
        new = max(160, min(first, event.width))
        if abs(new - current) > 3:
            w.configure(wraplength=new)
    for cls in ("Label", "TLabel"):
        root.bind_class(cls, "<Configure>", resized, add="+")


def apply(root):
    """ttk styles for the active palette, plus defaults for classic Tk widgets."""
    c = P
    style = ttk.Style(root)
    style.theme_use("clam")
    root.configure(background=c["bg"])
    for opt, value in (("*Text.background", c["card"]), ("*Text.foreground", c["text"]),
                       ("*Text.insertBackground", c["text"]), ("*Text.selectBackground", c["select"]),
                       ("*Text.relief", "flat"), ("*Text.highlightThickness", 0),
                       ("*Listbox.background", c["card"]), ("*Listbox.foreground", c["text"]),
                       ("*Listbox.selectBackground", c["select"]), ("*Entry.background", c["entry"]),
                       ("*Entry.foreground", c["text"]), ("*TCombobox*Listbox.background", c["card2"]),
                       ("*TCombobox*Listbox.foreground", c["text"]),
                       ("*TCombobox*Listbox.selectBackground", c["select"]),
                       ("*Menu.background", c["card2"]), ("*Menu.foreground", c["text"]),
                       ("*Toplevel.background", c["bg"])):
        root.option_add(opt, value)
    style.configure(".", background=c["bg"], foreground=c["text"], bordercolor=c["border"],
                    lightcolor=c["card2"], darkcolor=c["card2"], focuscolor=c["blue"], troughcolor=c["track"],
                    fieldbackground=c["entry"], selectbackground=c["select"], selectforeground="white",
                    insertcolor=c["text"], font=font(10))
    style.map(".", foreground=[("disabled", c["muted"])])
    style.configure("TFrame", background=c["bg"])
    style.configure("Card.TFrame", background=c["card"])
    style.configure("TLabel", background=c["bg"], foreground=c["text"])
    style.configure("Heading.TLabel", foreground=c["text"], font=font(12, "bold"))
    style.configure("TLabelframe", background=c["bg"], bordercolor=c["border"])
    style.configure("TLabelframe.Label", background=c["bg"], foreground=c["text2"], font=font(10, "bold"))
    style.configure("TButton", padding=(10, 5), background=c["card2"], foreground=c["text"],
                    bordercolor=c["border"], lightcolor=c["card2"], darkcolor=c["card2"], relief="flat")
    style.map("TButton", background=[("disabled", c["panel"]), ("pressed", c["border"]), ("active", c["border"])],
              foreground=[("disabled", c["muted"])])
    for name, base, dark in (("Accent", c["blue_btn"], c["blue_dark"]), ("Blue", c["blue_btn"], c["blue_dark"]),
                             ("Green", c["green_btn"], c["green_dark"])):
        style.configure(name + ".TButton", background=base, foreground="white", bordercolor=base,
                        lightcolor=base, darkcolor=base, font=font(10, "bold"))
        style.map(name + ".TButton", background=[("disabled", c["card2"]), ("pressed", dark), ("active", dark)],
                  foreground=[("disabled", c["muted"]), ("!disabled", "white")])
        style.configure("Big" + name + ".TButton", background=base, foreground="white", bordercolor=base,
                        lightcolor=base, darkcolor=base, font=font(11, "bold"), padding=(14, 9))
        style.map("Big" + name + ".TButton", background=[("disabled", c["card2"]), ("pressed", dark), ("active", dark)],
                  foreground=[("disabled", c["muted"]), ("!disabled", "white")])
    style.configure("TCheckbutton", background=c["bg"], foreground=c["text"], indicatorbackground=c["entry"],
                    indicatorforeground=c["text"])
    style.map("TCheckbutton", background=[("active", c["bg"])], indicatorbackground=[("selected", c["blue_btn"])])
    style.configure("TRadiobutton", background=c["bg"], foreground=c["text"], indicatorbackground=c["entry"])
    style.map("TRadiobutton", background=[("active", c["bg"])], indicatorbackground=[("selected", c["blue_btn"])])
    style.configure("TEntry", fieldbackground=c["entry"], foreground=c["text"], bordercolor=c["border"],
                    lightcolor=c["border"], darkcolor=c["border"], insertcolor=c["text"])
    style.configure("TCombobox", fieldbackground=c["entry"], background=c["card2"], foreground=c["text"],
                    arrowcolor=c["text2"], bordercolor=c["border"], lightcolor=c["border"], darkcolor=c["border"])
    style.map("TCombobox", fieldbackground=[("readonly", c["entry"]), ("disabled", c["panel"])],
              selectbackground=[("readonly", c["entry"])], selectforeground=[("readonly", c["text"])],
              foreground=[("disabled", c["muted"])])
    style.configure("TSpinbox", fieldbackground=c["entry"], foreground=c["text"], arrowcolor=c["text2"],
                    bordercolor=c["border"], background=c["card2"])
    style.configure("TNotebook", background=c["bg"], bordercolor=c["border"], tabmargins=(2, 4, 2, 0))
    style.configure("TNotebook.Tab", padding=(12, 5), background=c["card"], foreground=c["text2"],
                    bordercolor=c["border"], lightcolor=c["card"])
    style.map("TNotebook.Tab", background=[("selected", c["blue_btn"]), ("active", c["card2"])],
              foreground=[("selected", "white"), ("!selected", c["text2"])])
    style.configure("Treeview", background=c["card"], fieldbackground=c["card"], foreground=c["text"],
                    rowheight=25, bordercolor=c["border"])
    style.configure("Treeview.Heading", background=c["card2"], foreground=c["text"], padding=5,
                    bordercolor=c["border"], lightcolor=c["card2"], darkcolor=c["card2"])
    style.map("Treeview", background=[("selected", c["select"])], foreground=[("selected", "white")])
    style.map("Treeview.Heading", background=[("active", c["border"])])
    style.configure("Vertical.TScrollbar", background=c["card2"], troughcolor=c["bg"], bordercolor=c["bg"],
                    arrowcolor=c["muted"], lightcolor=c["card2"], darkcolor=c["card2"])
    style.configure("Horizontal.TScrollbar", background=c["card2"], troughcolor=c["bg"], bordercolor=c["bg"],
                    arrowcolor=c["muted"], lightcolor=c["card2"], darkcolor=c["card2"])
    style.configure("TProgressbar", background=c["blue"], troughcolor=c["track"], bordercolor=c["track"])
    style.configure("TSeparator", background=c["line"])
    style.configure("TScale", background=c["card2"], troughcolor=c["track"])
    style.configure("TPanedwindow", background=c["bg"])
    return style
