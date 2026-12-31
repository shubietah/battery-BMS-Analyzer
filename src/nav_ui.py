"""Left-side menu that replaces the two rows of tabs.

Pages are still built by the existing ``_tab_*`` methods, which call ``nb.add(frame, text=...)``. A ``Group``
answers the small part of the ttk.Notebook API those methods use (add, select, tabs, tab), so pages move into
the menu without changing how they are built. ``SideNav`` answers the same calls for the old top-level notebook.
"""
import tkinter as tk
from tkinter import ttk

INK, TEAL, AMBER, MINT = "#16334a", "#006c67", "#f6b26b", "#68e4ce"
HOVER = "#23496a"

# Old tab text -> menu label (pages themselves are unchanged).
LABELS = {
    "Summary": "Battery overview",
    "Hardware drivers": "USB drivers",
    "Custom script": "Scripts (advanced)",
    "Chips": "Supported chips",
    "About / notice": "About",
    "Bench": "Bench measurements",
    "Monitor / Log": "Monitor & log",
    "Charge / Discharge": "Charge / discharge",
    "Recover": "Recover reads",
    "Hardware firmware": "Adapter firmware",
}


class Group(ttk.Frame):
    """One menu section. Holds its pages; only one page of one group is shown at a time."""

    def __init__(self, nav, title, kind):
        super().__init__(nav.content)
        self.nav, self.title, self.kind = nav, title, kind
        self.pages, self.names = [], {}
        self.current = None
        self.section = tk.Frame(nav.inner, bg=INK)
        self.section.pack(fill="x")
        self.header = None
        if title:
            color = AMBER if kind == "write" else MINT
            self.header = tk.Label(self.section, text="  +  " + title, bg=INK, fg=color,
                                   anchor="w", padx=4, pady=7, cursor="hand2",
                                   font=("TkDefaultFont", 10, "bold"), takefocus=True)
            self.header.pack(fill="x")
            self.header.bind("<Button-1>", self._open)
            self.header.bind("<Return>", self._open)
            self.header.bind("<space>", self._open)
        self.items = tk.Frame(self.section, bg=INK)
        if not title:
            self.items.pack(fill="x")

    def _open(self, event=None):
        if self.current is not None:
            self.select(self.current)
        return "break"

    def expanded(self, active):
        if self.header is None:
            return
        self.header.config(text=("  -  " if active else "  +  ") + self.title,
                           bg=HOVER if active else INK)
        if active:
            self.items.pack(fill="x")
        else:
            self.items.pack_forget()

    # --- the ttk.Notebook calls the page builders use ---
    def add(self, child, text=""):
        self.pages.append(child)
        self.names[str(child)] = text
        if self.current is None:
            self.current = child
        self.nav._item(self, child, LABELS.get(text, text))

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
        body = tk.Frame(parent, bg=parent.cget("background"))
        body.pack(fill="both", expand=True, padx=6, pady=4)
        self.side = side = tk.Frame(body, bg=INK, width=232)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        toolbar = tk.Frame(side, bg=INK)
        toolbar.pack(fill="x")
        self._toolbar_title = tk.Label(toolbar, text="WORKSHOP TOOLS", bg=INK, fg=MINT,
                 font=("TkDefaultFont", 9, "bold"), pady=8)
        self._toolbar_title.pack(side="left", padx=4)
        self.canvas = tk.Canvas(side, bg=INK, highlightthickness=0, width=232)
        scroll = ttk.Scrollbar(side,orient="vertical",command=self.canvas.yview)
        scroll.pack(side="right",fill="y")
        self.canvas.configure(yscrollcommand=scroll.set)
        self.canvas.pack(side="left",fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=INK)
        self._win = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda _: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        for w in (self.canvas, self.inner):
            w.bind("<Enter>", lambda _: self.canvas.bind_all("<MouseWheel>", self._wheel))
            w.bind("<Leave>", lambda _: self.canvas.unbind_all("<MouseWheel>"))
        self.content = ttk.Frame(body)
        self.content.pack(side="left", fill="both", expand=True, padx=(6, 0))
        self._layout_width = None
        self._compact = False
        self._body = body
        self._toggle = ttk.Button(toolbar, text="‹", width=3, command=self.toggle_sidebar)
        self._toggle.pack(side="right", padx=3)
        body.bind("<Configure>", self._resize, add="+")
        self.groups, self.labels, self.order = [], {}, []
        self.shown = None
        root = parent.winfo_toplevel()
        root.bind("<Control-Tab>", lambda _: self.step(1))
        root.bind("<Control-Shift-Tab>", lambda _: self.step(-1))
        # ISO_Left_Tab is an X11 keysym not available in older Windows Tk.
        if root.tk.call("tk", "windowingsystem") == "x11":
            root.bind("<Control-ISO_Left_Tab>", lambda _: self.step(-1))

    def toggle_sidebar(self):
        self._compact = not self._compact
        self._layout_width = None
        self._apply_width(self._body.winfo_width())

    def _resize(self, event):
        self._apply_width(event.width)

    def _apply_width(self, available):
        # Reserve more workspace on narrow windows; avoid repeated geometry updates.
        width = 112 if self._compact else (190 if available < 950 else 232)
        if width != self._layout_width:
            self._layout_width = width
            self.side.configure(width=width)
            self._toggle.configure(text="›" if self._compact else "‹")
            self._toolbar_title.configure(text="TOOLS" if self._compact else "WORKSHOP TOOLS")
            self.canvas.configure(width=width)
            for group in self.groups:
                if group.header is not None:
                    group.header.configure(wraplength=width - 28, justify="left")
            for label in self.labels.values():
                label.configure(wraplength=width - 32, justify="left")

    def _wheel(self, event):
        if self.inner.winfo_height() > self.canvas.winfo_height():
            self.canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")

    def group(self, title, kind=None):
        g = Group(self, title, kind)
        self.groups.append(g)
        return g

    def _item(self, group, page, label):
        bold = not group.title
        lab = tk.Label(group.items, text=("  " if bold else "     ") + label, bg=INK, fg="white", anchor="w",
                       font=("TkDefaultFont", 10 if bold else 9, "bold" if bold else "normal"), cursor="hand2", takefocus=True, pady=4)
        lab.pack(fill="x", padx=4)
        lab.bind("<Button-1>", lambda _: group.select(page))
        lab.bind("<Return>", lambda _: group.select(page))
        lab.bind("<space>", lambda _: group.select(page))
        lab.bind("<Enter>", lambda _: lab.configure(bg=HOVER) if self.shown is not page else None)
        lab.bind("<Leave>", lambda _: lab.configure(bg=TEAL if self.shown is page else INK))
        self.labels[str(page)] = lab
        self.order.append((group, page))

    def reorder(self, group, texts):
        """Show a group's menu items in this order (old tab texts); pages not listed keep their place at the end."""
        rank = {t: i for i, t in enumerate(texts)}
        pages = sorted(group.pages, key=lambda p: rank.get(group.names[str(p)], len(texts)))
        for p in pages:
            self.labels[str(p)].pack_forget()
        for p in pages:
            self.labels[str(p)].pack(fill="x", padx=4)
        group.pages[:] = pages
        if pages and self.shown is None:
            group.current = pages[0]
        self.order = [(g, p) for g in self.groups for p in g.pages]

    def show(self, group, page):
        for g in self.groups:
            g.expanded(g is group)
            if g is not group:
                g.pack_forget()
        for p in group.pages:
            if p is not page:
                p.pack_forget()
        group.pack(fill="both", expand=True)
        page.pack(fill="both", expand=True)
        group.current = page
        if self.shown is not None and str(self.shown) in self.labels:
            self.labels[str(self.shown)].configure(bg=INK)
        self.shown = page
        self.labels[str(page)].configure(bg=TEAL)

    def step(self, delta):
        pairs = [(g, p) for g in self.groups for p in g.pages]
        if not pairs:
            return "break"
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

    def current_label(self):
        return self.labels[str(self.shown)].cget("text").strip() if self.shown is not None else ""
