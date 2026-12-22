"""Hex editor window (offset, 16 bytes, ASCII), like the BIOS/ME tool's. Edits a copy; nothing is written to a
device from here. on_apply(new_bytes, buffer) decides what happens next (backup, confirm, file, verify)."""
import tkinter as tk
from tkinter import ttk, messagebox

import hexedit

WIDTH = 16


class HexEditor:
    def __init__(self, root, title, data, on_apply, note=""):
        self.buf = hexedit.HexBuffer(data)
        self.on_apply = on_apply
        self.win = tk.Toplevel(root)
        self.win.title(title)
        self.win.geometry("900x560")
        if note:
            ttk.Label(self.win, text=note, wraplength=860, justify="left").pack(anchor="w", padx=8, pady=(8, 2))
        bar = ttk.Frame(self.win, padding=(8, 4))
        bar.pack(fill="x")
        ttk.Label(bar, text="Offset").pack(side="left")
        self.offset = ttk.Entry(bar, width=8)
        self.offset.pack(side="left", padx=4)
        ttk.Label(bar, text="Hex bytes").pack(side="left")
        self.value = ttk.Entry(bar, width=28)
        self.value.pack(side="left", padx=4)
        self.value.bind("<Return>", lambda _: self.write_at())
        ttk.Button(bar, text="Write at offset", command=self.write_at).pack(side="left", padx=2)
        ttk.Button(bar, text="Go to", command=self.goto).pack(side="left", padx=2)
        ttk.Button(bar, text="Revert all", command=self.revert_all).pack(side="left", padx=2)
        ttk.Button(bar, text="Cancel", command=self.win.destroy).pack(side="right", padx=2)
        ttk.Button(bar, text="Apply changes…", style="Accent.TButton", command=self.apply).pack(side="right", padx=2)
        cols = ["offset"] + ["%02X" % i for i in range(WIDTH)] + ["ascii"]
        self.tree = ttk.Treeview(self.win, columns=cols, show="headings", height=16, selectmode="browse")
        for c in cols:
            self.tree.heading(c, text="" if c == "offset" else c.upper() if c != "ascii" else "ASCII")
            self.tree.column(c, width=60 if c == "offset" else 150 if c == "ascii" else 34, anchor="center",
                             stretch=c == "ascii")
        self.tree.tag_configure("changed", background="#fff1c2")
        self.tree.pack(fill="both", expand=True, padx=8)
        self.tree.bind("<Double-1>", self.edit_cell)
        self.status = tk.Text(self.win, height=6, wrap="word")
        self.status.pack(fill="x", padx=8, pady=6)
        ttk.Label(self.win, text="Double-click a byte to change it. Changed bytes show with * and their row is "
                  "highlighted.", foreground="#476078").pack(anchor="w", padx=8, pady=(0, 6))
        self.editor = None
        self.redraw()

    def redraw(self):
        self.tree.delete(*self.tree.get_children())
        for start in range(0, len(self.buf), WIDTH):
            offset, cells, text = self.buf.row(start, WIDTH)
            marked = [v + ("*" if self.buf.changed(start + i) else "") for i, v in enumerate(cells)]
            marked += [""] * (WIDTH - len(marked))
            changed = any(self.buf.changed(start + i) for i in range(len(cells)))
            self.tree.insert("", "end", iid=str(start), values=[offset] + marked + [text],
                             tags=("changed",) if changed else ())
        self.status.delete("1.0", "end")
        self.status.insert("end", self.buf.summary())

    def _where(self, event):
        row, col = self.tree.identify_row(event.y), self.tree.identify_column(event.x)
        if not row or not col:
            return None
        index = int(col[1:]) - 2           # #1 is the offset column
        if not 0 <= index < WIDTH:
            return None
        offset = int(row) + index
        return (row, col, offset) if offset < len(self.buf) else None

    def edit_cell(self, event):
        spot = self._where(event)
        if not spot:
            return
        row, col, offset = spot
        x, y, w, h = self.tree.bbox(row, col)
        if self.editor:
            self.editor.destroy()
        self.editor = entry = ttk.Entry(self.tree, width=3, justify="center")
        entry.insert(0, "%02X" % self.buf.data[offset])
        entry.select_range(0, "end")
        entry.place(x=x, y=y, width=w, height=h)
        entry.focus_set()

        def commit(_=None):
            try:
                self.buf.set_hex(offset, entry.get())
            except ValueError as exc:
                messagebox.showerror("Hex editor", str(exc), parent=self.win)
                return
            entry.destroy()
            self.editor = None
            self.redraw()
        entry.bind("<Return>", commit)
        entry.bind("<FocusOut>", lambda _: (entry.destroy(), setattr(self, "editor", None)))
        entry.bind("<Escape>", lambda _: (entry.destroy(), setattr(self, "editor", None)))

    def write_at(self):
        try:
            self.buf.set_hex(hexedit.parse_offset(self.offset.get()), self.value.get())
        except ValueError as exc:
            return messagebox.showerror("Hex editor", str(exc), parent=self.win)
        self.redraw()

    def goto(self):
        try:
            offset = hexedit.parse_offset(self.offset.get())
        except ValueError as exc:
            return messagebox.showerror("Hex editor", str(exc), parent=self.win)
        row = str(offset - offset % WIDTH)
        if self.tree.exists(row):
            self.tree.see(row)
            self.tree.selection_set(row)

    def revert_all(self):
        self.buf.revert()
        self.redraw()

    def apply(self):
        if not self.buf.changes():
            return messagebox.showinfo("Hex editor", "No bytes changed.", parent=self.win)
        if self.on_apply(bytes(self.buf.data), self.buf) is not False:
            self.win.destroy()
