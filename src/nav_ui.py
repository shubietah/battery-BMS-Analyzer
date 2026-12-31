"""Left-side menu (1.8.1 layout): one sidebar entry per section, pill tabs for the pages inside a section.

Pages are still built by the existing ``_tab_*`` methods, which call ``nb.add(frame, text=...)``. A ``Group``
answers the small part of the ttk.Notebook API those methods use (add, select, tabs, tab), so pages keep their
builders. ``SideNav`` answers the same calls for the old top-level notebook. Narrow windows collapse the sidebar
to icons (responsive layout).
"""
import tkinter as tk
from tkinter import ttk

import ui_kit as kit
from theme import P, font

# Old tab text -> page label (pages themselves are unchanged).
LABELS = {
    "Summary": "Detailed readings",
    "Home": "Start",
    "Hardware drivers": "USB drivers",
    "Custom script": "Scripts (advanced)",
    "Chips": "Supported chips",
    "About / notice": "About",
    "Bench": "Bench measurements",
    "Monitor / Log": "Monitor & log",
    "Charge / Discharge": "Charge / discharge",
    "Recover": "Recover reads",
    "Hardware firmware": "Adapter firmware",
    "Calibrate": "Calibration",
}
ICONS = {"Overview": "overview", "Connection": "connection", "Diagnostics": "diagnostics",
         "Battery service": "service", "Firmware": "firmware", "Bench testing": "bench", "Database": "database",
         "Settings": "settings"}
COMPACT_BELOW = 960   # window width (px) under which the sidebar shows icons only
SIDE_W, SIDE_W_COMPACT = 178, 52


class Group(ttk.Frame):
    """One menu section. Holds its pages; only one page of one group is shown at a time."""

    def __init__(self, nav, title, kind):
        super().__init__(nav.content)
        self.nav, self.title, self.kind = nav, title, kind
        self.pages, self.names = [], {}
        self.current = None
        self.head = kit.frame(self, bg=P["bg"])
        self.head.pack(fill="x", pady=(2, 6))
        top = kit.frame(self.head)
        top.pack(fill="x")
        self.heading = kit.label(top, title or "Home", 14, "bold")
        self.heading.pack(side="left")
        self.badge = kit.Badge(top, "", "gray")
        self.badge.pack(side="right")
        self.badge.pack_forget()
        self.subtitle = kit.label(self.head, "", 9, color=P["text2"], anchor="w", justify="left")
        self.extra = kit.frame(self.head)          # section-wide strip (e.g. Battery service identity)
        self.extra.pack(fill="x")
        self.pills = kit.PillBar(self.head, on_select=self._pill)
        self.pills.pack(fill="x", pady=(6, 0))
        nav._entry(self)

    def set_badge(self, text, tone="gray"):
        if text:
            self.badge.set(text, tone)
            self.badge.pack(side="right")
        else:
            self.badge.pack_forget()

    def set_subtitle(self, text):
        self.subtitle.configure(text=text)
        if text:
            self.subtitle.pack(fill="x", before=self.extra)
        else:
            self.subtitle.pack_forget()

    def _pill(self, index):
        if index < len(self.pages):
            self.select(self.pages[index])

    def _rebuild_pills(self):
        for w in self.pills.winfo_children():
            w.destroy()
        self.pills.items, self.pills.current = [], None
        for p in self.pages:
            self.pills.add(LABELS.get(self.names[str(p)], self.names[str(p)]))
        if len(self.pages) < 2:
            self.pills.pack_forget()
        elif not self.pills.winfo_manager():
            self.pills.pack(fill="x", pady=(6, 0))

    # --- the ttk.Notebook calls the page builders use ---
    def add(self, child, text=""):
        self.pages.append(child)
        self.names[str(child)] = text
        if self.current is None:
            self.current = child
        self.nav.labels[str(child)] = (self, len(self.pages) - 1)
        self.nav.order.append((self, child))
        self._rebuild_pills()

    def tabs(self):
        return tuple(str(p) for p in self.pages)

    def tab(self, tab_id, option=None):
        text = self.names[str(tab_id)]
        return text if option == "text" else {"text": text}

    def select(self, page=None):
        if page is None:
            return str(self.current) if self.current is not None else ""
        if isinstance(page, str):
            page = self.nametowidget(page)
        self.nav.show(self, page)


class SideNav:
    """Sidebar + content area. ``select(group)`` and ``tabs()`` stand in for the old main notebook."""

    def __init__(self, parent):
        self.root = parent.winfo_toplevel()
        body = kit.frame(parent, bg=P["bg"])
        body.pack(fill="both", expand=True, padx=(10, 10), pady=(4, 8))
        self.side = kit.frame(body, bg=P["bg"])
        self.side.pack(side="left", fill="y")
        self.card = kit.Card(self.side, pad=6, radius=12, fill=P["side"], outline=P["side"], width=SIDE_W)
        self.card.pack(fill="x", anchor="n")
        self.inner = self.card.body
        self.content = ttk.Frame(body)
        self.content.pack(side="left", fill="both", expand=True, padx=(12, 0))
        self.groups, self.labels, self.order = [], {}, []
        self.entries = {}
        self.shown = None
        self.compact = False
        self.root.bind("<Control-Tab>", lambda _: self.step(1))
        self.root.bind("<Control-Shift-Tab>", lambda _: self.step(-1))
        # ISO_Left_Tab is an X11 keysym not available in older Windows Tk.
        if self.root.tk.call("tk", "windowingsystem") == "x11":
            self.root.bind("<Control-ISO_Left_Tab>", lambda _: self.step(-1))
        self.root.bind("<Configure>", self._root_resized, add="+")

    def _root_resized(self, event):
        if event.widget is self.root:
            self.set_compact(event.width < COMPACT_BELOW)

    def set_compact(self, compact):
        if compact == self.compact:
            return
        self.compact = compact
        self.card.configure(width=SIDE_W_COMPACT if compact else SIDE_W)
        for group, (row, ic, text) in self.entries.items():
            if compact:
                text.pack_forget()
            else:
                text.pack(side="left", padx=(8, 0))

    def group(self, title, kind=None):
        g = Group(self, title, kind)
        self.groups.append(g)
        return g

    def _entry(self, group):
        title = group.title or "Home"
        row = kit.frame(self.inner, bg=P["side"], cursor="hand2", padx=10, pady=7)
        row.pack(fill="x", pady=1)
        ic = kit.icon(row, ICONS.get(title, "overview"), 16, P["side_fg"], bg=P["side"])
        ic.pack(side="left")
        text = kit.label(row, title, 10, color=P["side_fg"], bg=P["side"], anchor="w", wraplength=120, justify="left")
        text.pack(side="left", padx=(8, 0))
        self.entries[group] = (row, ic, text)
        for w in (row, ic, text):
            w.bind("<Button-1>", lambda _e, g=group: self._open(g))
            w.bind("<Enter>", lambda _e, g=group: self._hover(g, True))
            w.bind("<Leave>", lambda _e, g=group: self._hover(g, False))
        row.configure(takefocus=True)
        row.bind("<Return>", lambda _e, g=group: self._open(g))
        row.bind("<space>", lambda _e, g=group: self._open(g))

    def _paint(self, group, bg):
        row, ic, text = self.entries[group]
        for w in (row, ic, text):
            w.configure(bg=bg)

    def _hover(self, group, inside):
        if group is not self.shown_group():
            self._paint(group, P["side_hover"] if inside else P["side"])

    def _open(self, group):
        if group.current is not None:
            group.select(group.current)
        return "break"

    def shown_group(self):
        for g in self.groups:
            if self.shown is not None and self.shown in g.pages:
                return g
        return None

    def reorder(self, group, texts):
        """Show a group's pages in this order (old tab texts); pages not listed keep their place at the end."""
        rank = {t: i for i, t in enumerate(texts)}
        pages = sorted(group.pages, key=lambda p: rank.get(group.names[str(p)], len(texts)))
        group.pages[:] = pages
        for i, p in enumerate(pages):
            self.labels[str(p)] = (group, i)
        group._rebuild_pills()
        if pages and self.shown is None:
            group.current = pages[0]
        self.order = [(g, p) for g in self.groups for p in g.pages]

    def show(self, group, page):
        for g in self.groups:
            if g is not group:
                g.pack_forget()
                self._paint(g, P["side"])
        for p in group.pages:
            if p is not page:
                p.pack_forget()
        group.pack(fill="both", expand=True)
        page.pack(fill="both", expand=True)
        group.current = page
        self.shown = page
        self._paint(group, P["side_sel"])
        if page in group.pages:
            group.pills.select(group.pages.index(page))

    def step(self, delta):
        pairs = [(g, p) for g in self.groups for p in g.pages]
        idx = next((i for i, (_, p) in enumerate(pairs) if p is self.shown), 0)
        g, p = pairs[(idx + delta) % len(pairs)]
        g.select(p)
        return "break"

    def reveal(self, widget):
        """Show the page that holds ``widget``, selecting any inner ttk.Notebook tab on the way."""
        w = widget
        while w is not None:
            parent = w.master
            if isinstance(parent, Group):
                return parent.select(w)
            if isinstance(parent, ttk.Notebook):
                parent.select(w)
            w = parent

    def current_page(self):
        """The innermost page on screen: the section page, or the selected tab of a combined page."""
        page = self.shown
        while page is not None:
            if not getattr(page, "combo", False):
                return page
            inner = [c for c in page.winfo_children() if isinstance(c, ttk.Notebook)]
            if not inner or not inner[0].select():
                return page
            page = inner[0].nametowidget(inner[0].select())
        return page

    # --- the old main-notebook calls ---
    def select(self, target=None):
        if target is None:
            return self.shown
        if isinstance(target, Group):
            if target.current is not None:
                target.select(target.current)
        else:
            self.reveal(target)

    def tabs(self):
        return tuple(g.title or "Home" for g in self.groups)
