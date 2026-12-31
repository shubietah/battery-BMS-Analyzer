"""Small drawing kit for the 1.8.1 layout: vector icons, rounded cards, badges, pill tabs and bar meters.

Everything is plain Tk (Canvas + Frame), so it runs the same on Windows 7, Windows 10/11 and Linux without fonts
that carry icon glyphs. Colours come from ``theme.P`` at creation time.
"""
import tkinter as tk

import theme
from theme import P, font, SKIP


def bg_of(w):
    """Background of a classic Tk widget, or the page colour for ttk widgets (which have no -background)."""
    try:
        return w.cget("background")
    except tk.TclError:
        try:
            from tkinter import ttk
            return ttk.Style(w).lookup(w.winfo_class(), "background") or P["bg"]
        except tk.TclError:
            return P["bg"]


def _mark(w):
    setattr(w, SKIP, True)
    return w


def rounded(canvas, x0, y0, x1, y1, r, **kw):
    r = max(0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
    pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1,
           x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
    return canvas.create_polygon(pts, smooth=True, splinesteps=12, **kw)


# ---- icons ------------------------------------------------------------------------------------------------------
def draw_icon(c, name, x, y, s, color, width=1.6):
    """Line icon of size ``s`` with top-left corner (x, y)."""
    k = s / 16.0

    def P_(px, py):
        return x + px * k, y + py * k

    def line(*pts, **kw):
        flat = []
        for px, py in pts:
            flat.extend(P_(px, py))
        w = kw.pop("width", width)
        c.create_line(*flat, fill=color, width=w, capstyle="round", joinstyle="round", **kw)

    def rect(x0, y0, x1, y1, fill=""):
        c.create_rectangle(*P_(x0, y0), *P_(x1, y1), outline=color, width=width, fill=fill)

    def oval(x0, y0, x1, y1, fill=""):
        c.create_oval(*P_(x0, y0), *P_(x1, y1), outline=color, width=width, fill=fill)

    def arc(x0, y0, x1, y1, start, extent):
        c.create_arc(*P_(x0, y0), *P_(x1, y1), start=start, extent=extent, style="arc", outline=color, width=width)

    if name == "overview":
        rect(2, 2, 7, 7); rect(9, 2, 14, 7); rect(2, 9, 7, 14); rect(9, 9, 14, 14)
    elif name == "connection":
        line((3, 13), (6, 10)); line((10, 6), (13, 3)); rect(5.5, 5.5, 10.5, 10.5)
        line((7, 4), (4, 7)); line((12, 9), (9, 12))
    elif name == "diagnostics":
        rect(2, 2, 14, 14); line((3.5, 9), (6, 9), (7.5, 5.5), (9.5, 11.5), (11, 8), (12.5, 8))
    elif name == "service":
        line((3, 13), (8.5, 7.5), width=width * 1.4); oval(8, 2.5, 13.5, 8); line((11.5, 3), (10, 5.5))
    elif name == "firmware":
        rect(4, 4, 12, 12); rect(6.5, 6.5, 9.5, 9.5)
        for t in (5.5, 8, 10.5):
            line((t, 1.5), (t, 4)); line((t, 12), (t, 14.5)); line((1.5, t), (4, t)); line((12, t), (14.5, t))
    elif name == "bench":
        arc(2, 3, 14, 15, 0, 180); line((8, 9), (11, 5.5)); line((2.5, 9), (13.5, 9))
    elif name == "database":
        oval(3, 2, 13, 5.5); line((3, 3.8), (3, 12.5)); line((13, 3.8), (13, 12.5))
        arc(3, 6.5, 13, 10, 180, 180); arc(3, 10.5, 13, 14, 180, 180)
    elif name == "settings":
        oval(5.5, 5.5, 10.5, 10.5)
        for a, b in (((8, 1.5), (8, 4)), ((8, 12), (8, 14.5)), ((1.5, 8), (4, 8)), ((12, 8), (14.5, 8)),
                     ((3.4, 3.4), (5.2, 5.2)), ((10.8, 10.8), (12.6, 12.6)), ((3.4, 12.6), (5.2, 10.8)),
                     ((10.8, 5.2), (12.6, 3.4))):
            line(a, b)
    elif name == "help":
        oval(1.5, 1.5, 14.5, 14.5); arc(5.5, 4, 10.5, 9, -60, 210); line((8, 9), (8, 10)); oval(7.6, 11.6, 8.4, 12.4, fill=color)
    elif name in ("lock", "unlock"):
        rect(3, 7.5, 13, 14)
        if name == "lock":
            arc(5, 2, 11, 10, 0, 180); line((5, 6), (5, 7.5)); line((11, 6), (11, 7.5))
        else:
            arc(5, 1, 11, 9, 20, 160); line((5, 5), (5, 7.5))
        line((8, 10), (8, 11.5))
    elif name in ("shield", "shield_ok", "shield_warn"):
        line((8, 1.5), (13.5, 3.5), (13, 9), (8, 14.5), (3, 9), (2.5, 3.5), (8, 1.5))
        if name == "shield_ok":
            line((5.5, 8), (7.3, 9.8), (10.8, 6.2))
        elif name == "shield_warn":
            line((8, 5), (8, 8.5)); oval(7.6, 10.6, 8.4, 11.4, fill=color)
    elif name == "key":
        oval(1.5, 6, 7, 11.5); line((7, 8.7), (14.5, 8.7)); line((12, 8.7), (12, 11)); line((14, 8.7), (14, 10.5))
    elif name == "question":
        oval(1.5, 1.5, 14.5, 14.5); arc(5.5, 4, 10.5, 9, -60, 210); line((8, 9), (8, 10)); oval(7.6, 11.6, 8.4, 12.4, fill=color)
    elif name == "unplugged":
        line((2, 14), (5, 11)); line((11, 5), (14, 2)); rect(4.5, 8, 8, 11.5); rect(8, 4.5, 11.5, 8)
        line((6, 6), (4, 4)); line((10, 10), (12, 12))
    elif name == "pulse":
        line((1.5, 8.5), (5, 8.5), (6.5, 4), (9, 13), (10.5, 8.5), (14.5, 8.5))
    elif name == "battery":
        rect(1.5, 4.5, 13, 11.5); line((14.5, 6.5), (14.5, 9.5), width=width * 1.5); line((4, 8), (7, 8)); line((5.5, 6.5), (5.5, 9.5))
    elif name == "search":
        oval(2, 2, 11, 11); line((10, 10), (14, 14), width=width * 1.3)
    elif name == "plug":
        line((5, 2), (5, 5.5)); line((11, 2), (11, 5.5)); line((3, 5.5), (13, 5.5), (12, 9), (8, 11), (4, 9), (3, 5.5)); line((8, 11), (8, 14.5))
    elif name == "folder":
        line((1.5, 4), (6, 4), (7.5, 5.5), (14.5, 5.5), (14.5, 13), (1.5, 13), (1.5, 4))
    elif name == "refresh":
        arc(2.5, 2.5, 13.5, 13.5, 30, 250); line((13, 2.5), (13, 6), (9.5, 6))
    elif name == "upload":
        rect(2.5, 2, 13.5, 14); line((8, 11.5), (8, 5)); line((5.5, 7.5), (8, 5), (10.5, 7.5))
    elif name == "download":
        line((8, 2), (8, 10)); line((5, 7), (8, 10), (11, 7)); line((2.5, 12.5), (2.5, 14), (13.5, 14), (13.5, 12.5))
    elif name == "chevron":
        line((6, 3.5), (10.5, 8), (6, 12.5))
    elif name == "chip":
        draw_icon(c, "firmware", x, y, s, color, width)
    elif name == "bolt":
        line((9.5, 1.5), (4, 9), (8, 9), (6.5, 14.5), (12, 7), (8, 7), (9.5, 1.5))
    else:
        oval(3, 3, 13, 13)


def icon(parent, name, size=16, color=None, bg=None):
    bg = bg or bg_of(parent)
    c = _mark(tk.Canvas(parent, width=size + 2, height=size + 2, bg=bg, highlightthickness=0, bd=0))
    draw_icon(c, name, 1, 1, size, color or P["text2"])
    return c


# ---- rounded card -------------------------------------------------------------------------------------------------
class Card(tk.Canvas):
    """A rounded panel. Put children in ``card.body`` (a tk.Frame in the card colour)."""

    def __init__(self, parent, pad=12, radius=10, fill=None, outline=None, **kw):
        outer = kw.pop("bg", None) or bg_of(parent)
        super().__init__(parent, bg=outer, highlightthickness=0, bd=0, height=40, **kw)
        _mark(self)
        self.pad, self.radius = pad, radius
        self.fill, self.outline = fill or P["card"], outline or P["border"]
        self.body = _mark(tk.Frame(self, bg=self.fill))
        self._win = self.create_window(pad, pad, window=self.body, anchor="nw")
        self.bind("<Configure>", self._layout)
        self.body.bind("<Configure>", self._fit)

    def _fit(self, _=None):
        h = self.body.winfo_reqheight() + 2 * self.pad
        if abs(int(self.cget("height")) - h) > 1:
            self.configure(height=h)

    def _layout(self, event=None):
        w = self.winfo_width()
        h = self.winfo_height()
        self.delete("bg")
        rounded(self, 1, 1, w - 2, h - 2, self.radius, fill=self.fill, outline=self.outline, tags="bg")
        self.tag_lower("bg")
        self.itemconfigure(self._win, width=max(10, w - 2 * self.pad))


class Badge(tk.Canvas):
    """Small rounded status label. ``set(text, tone)`` with tone gray, green, orange, red or blue."""

    def __init__(self, parent, text="Unknown", tone="gray", size=9):
        self.bgc = bg_of(parent)
        super().__init__(parent, bg=self.bgc, highlightthickness=0, bd=0, height=20, width=60)
        _mark(self)
        self.size = size
        self.text, self.tone = "", ""
        self.set(text, tone)

    def set(self, text, tone="gray"):
        if (text, tone) == (self.text, self.tone):
            return
        self.text, self.tone = text, tone
        self.delete("all")
        fill, fg = P.get("badge_" + tone, P["badge_gray"])
        tid = self.create_text(0, 0, text=text, fill=fg, font=font(self.size, "bold"), anchor="nw")
        x0, y0, x1, y1 = self.bbox(tid)
        w, h = x1 - x0 + 16, y1 - y0 + 6
        self.configure(width=w, height=h)
        rounded(self, 0, 0, w - 1, h - 1, h / 2, fill=fill, outline=fill)
        self.coords(tid, 8, 3)
        self.tag_raise(tid)


class PillBar(tk.Frame):
    """A row of rounded tabs, as in the Battery service mockup. ``on_select(index)`` is called on click."""

    def __init__(self, parent, labels=(), on_select=None, **kw):
        super().__init__(parent, bg=kw.pop("bg", None) or bg_of(parent))
        _mark(self)
        self.on_select = on_select
        self.items, self.current = [], None
        for text in labels:
            self.add(text)

    def add(self, text):
        index = len(self.items)
        c = _mark(tk.Canvas(self, bg=bg_of(self), highlightthickness=0, bd=0, height=30, cursor="hand2"))
        c.text = text
        c.pack(side="left", padx=(0, 6), pady=2)
        c.bind("<Button-1>", lambda _e, i=index: self.select(i, notify=True))
        self.items.append(c)
        self._draw(index)
        return index

    def _draw(self, index):
        c = self.items[index]
        c.delete("all")
        selected = index == self.current
        fill, fg = P["pill_sel"] if selected else (P["card"], P["text2"])
        tid = c.create_text(0, 0, text=c.text, fill=fg, font=font(10, "bold" if selected else "normal"), anchor="nw")
        x0, y0, x1, y1 = c.bbox(tid)
        w, h = x1 - x0 + 26, 28
        c.configure(width=w, height=h + 2)
        rounded(c, 1, 1, w - 1, h, h / 2, fill=fill, outline=P["pill_sel"][0] if selected else P["border"])
        c.coords(tid, 13, (h - (y1 - y0)) / 2 + 1)
        c.tag_raise(tid)

    def select(self, index, notify=False):
        old, self.current = self.current, index
        for i in {old, index} - {None}:
            if i < len(self.items):
                self._draw(i)
        if notify and self.on_select:
            self.on_select(index)


class Meter(tk.Canvas):
    """Thin rounded progress bar (SOC, SOH, cell bars)."""

    def __init__(self, parent, height=8, track=None):
        super().__init__(parent, bg=bg_of(parent), highlightthickness=0, bd=0, height=height)
        _mark(self)
        self.h, self.track = height, track or P["track"]
        self.value, self.color = None, P["blue"]
        self.bind("<Configure>", lambda _e: self.draw())

    def set(self, fraction, color=None):
        self.value = None if fraction is None else max(0.0, min(1.0, fraction))
        self.color = color or self.color
        self.draw()

    def draw(self):
        self.delete("all")
        w = self.winfo_width()
        if w < 4:
            return
        rounded(self, 0, 0, w - 1, self.h - 1, self.h / 2, fill=self.track, outline=self.track)
        if self.value:
            rounded(self, 0, 0, max(self.h, (w - 1) * self.value), self.h - 1, self.h / 2, fill=self.color, outline=self.color)


def label(parent, text="", size=10, weight="normal", color=None, **kw):
    bg = kw.pop("bg", None) or bg_of(parent)
    w = tk.Label(parent, text=text, bg=bg, fg=color or P["text"], font=font(size, weight), **kw)
    return _mark(w)


def frame(parent, bg=None, **kw):
    return _mark(tk.Frame(parent, bg=bg or bg_of(parent), **kw))


def separator(parent):
    f = _mark(tk.Frame(parent, bg=P["line"], height=1))
    return f


# status tones used by the security cards
STATE_TONE = {"LOCKED": "red", "UNLOCKED": "green", "SEALED": "orange", "UNSEALED": "green", "FULL ACCESS": "green",
              "ACTIVE": "red", "CLEAR": "green", "BLOCKED": "red", "ALLOWED": "green", "UNKNOWN": "gray",
              "NOT CONNECTED": "gray", "SBS OK": "green", "CONNECTED": "green", "SIMULATED": "blue", "ERROR": "red",
              "NO ANSWER": "orange", "NOT READ": "gray", "WAITING": "gray"}
STATE_ICON = {"LOCKED": "lock", "UNLOCKED": "unlock", "SEALED": "shield", "UNSEALED": "shield_ok",
              "FULL ACCESS": "key", "UNKNOWN": "question", "NOT CONNECTED": "unplugged"}
STATE_TEXT = {
    "UNLOCKED": "Battery lock is inactive. Other protection faults may still exist.",
    "LOCKED": "Battery lock is active. Some operations may be restricted.",
    "SEALED": "Controller access is restricted to permitted commands.",
    "UNSEALED": "Extended controller access is available.",
    "FULL ACCESS": "Highest supported controller access level is verified.",
    "UNKNOWN": "The software cannot reliably determine the current status.",
    "NOT CONNECTED": "Connect a battery and adapter to read its status.",
}


def tone_color(tone):
    return {"green": P["green"], "orange": P["orange2"], "red": P["red"], "blue": P["blue"]}.get(tone, P["text2"])


class ScrollArea(tk.Frame):
    """Vertically scrolling page body. Put children in ``area.inner``; ``on_width(w)`` hooks reflow layouts."""

    def __init__(self, parent, bg=None, on_width=None):
        bg = bg or P["bg"]
        super().__init__(parent, bg=bg)
        _mark(self)
        from tkinter import ttk
        self.canvas = _mark(tk.Canvas(self, bg=bg, highlightthickness=0, bd=0, width=1, height=1))
        self.bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.bar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.inner = _mark(tk.Frame(self.canvas, bg=bg))
        self._win = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.on_width = on_width
        self._last_w = None
        self.inner.bind("<Configure>", lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", self._resize)
        for w in (self.canvas, self.inner):
            w.bind("<Enter>", lambda _e: self.canvas.bind_all("<MouseWheel>", self._wheel), add="+")
            w.bind("<Leave>", lambda _e: self.canvas.unbind_all("<MouseWheel>"), add="+")
            w.bind("<Button-4>", lambda _e: self.canvas.yview_scroll(-2, "units"), add="+")
            w.bind("<Button-5>", lambda _e: self.canvas.yview_scroll(2, "units"), add="+")

    def _resize(self, event):
        self.canvas.itemconfigure(self._win, width=event.width)
        if event.width != self._last_w:
            self._last_w = event.width
            if self.on_width:
                self.on_width(event.width)

    def _wheel(self, event):
        if self.inner.winfo_height() > self.canvas.winfo_height():
            self.canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")


class Flow:
    """Re-grids a list of widgets into 1..n columns for the available width (responsive cards)."""

    def __init__(self, parent, widgets, min_width=300, max_cols=4, padx=6, pady=6):
        self.parent, self.widgets, self.min_width, self.max_cols = parent, list(widgets), min_width, max_cols
        self.padx, self.pady, self.cols = padx, pady, None

    def reflow(self, width):
        cols = max(1, min(self.max_cols, int(width // self.min_width)))
        if cols == self.cols:
            return
        self.cols = cols
        for c in range(self.max_cols):
            self.parent.columnconfigure(c, weight=1 if c < cols else 0, uniform="flow" if c < cols else "")
        for i, w in enumerate(self.widgets):
            w.grid(row=i // cols, column=i % cols, sticky="nsew", padx=(0 if i % cols == 0 else self.padx, 0),
                   pady=(0, self.pady))
