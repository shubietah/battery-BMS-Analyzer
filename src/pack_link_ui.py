"""One page for vacuum, scooter, tool, e-bike and smart BMS packs: pick a model, read, listen or replay."""
import queue
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

import pack_catalog
import pack_decoders
import pack_transport as link

TITLE = "Vacuum & other packs"
LOG_LINES = 2000
KEEP_CHUNKS = 50000
STATUS_COLOUR = {"research-only": "#8a5a00", "simulated": "#006c67", "read-verified": "#137333",
                 "recovery-verified": "#137333"}


class PackLinks(ttk.Frame):
    def __init__(self, nb, app):
        super().__init__(nb, padding=8)
        nb.add(self, text=TITLE)
        self.app = app
        data = pack_catalog.load()
        self.adapters, self.profiles = data["adapters"], data["profiles"]
        self.worker = None
        self.stop = threading.Event()
        self.events = queue.Queue()
        self.chunks = []
        self.session = None
        self.origin = ""
        self.photo = None
        self._widgets()
        self.category.set(self.profiles[0]["category"])
        self.pick_category()
        self.bind("<Destroy>", lambda e: self.stop.set() if e.widget is self else None)

    # ---- layout ----
    def _widgets(self):
        ttk.Label(self, text=TITLE, font=("TkDefaultFont", 13, "bold")).pack(anchor="w")
        ttk.Label(self, text="Reads and shows values only. This page has no reset, unlock or write function.",
                  foreground="#006c67").pack(anchor="w", pady=(2, 6))
        grid = ttk.Frame(self)
        grid.pack(fill="x")
        grid.columnconfigure((1, 3), weight=1)

        def choice(row, col, label, command=None, **kw):
            ttk.Label(grid, text=label).grid(row=row, column=col, sticky="w", padx=4, pady=3)
            box = ttk.Combobox(grid, width=26, **kw)
            box.grid(row=row, column=col + 1, sticky="ew", padx=(0, 8))
            if command:
                box.bind("<<ComboboxSelected>>", lambda _: command())
            return box

        self.category = choice(0, 0, "Type", self.pick_category, state="readonly",
                               values=list(dict.fromkeys(p["category"] for p in self.profiles)))
        self.model = choice(0, 2, "Model", self.pick_model, state="readonly")
        self.adapter = choice(1, 0, "Adapter", self.pick_adapter, state="readonly")
        self.port = choice(1, 2, "Port")
        self.port.configure(postcommand=self.ports)
        ttk.Label(grid, text="Address").grid(row=1, column=4, sticky="w")
        self.address = ttk.Spinbox(grid, from_=0, to=15, width=4)
        self.address.set("0")
        self.address.grid(row=1, column=5, padx=4)
        self.badge = ttk.Label(self, wraplength=760)
        self.badge.pack(anchor="w", pady=(6, 2))
        row = ttk.Frame(self)
        row.pack(fill="x", pady=4)
        self.buttons = {}
        for key, label, action in (("read", "Read", lambda: self.connect("read")),
                                   ("listen", "Listen only", lambda: self.connect("listen")),
                                   ("stop", "Stop", self.stop.set), ("example", "Example", self.example),
                                   ("open", "Open recording…", self.open), ("save", "Save recording…", self.save),
                                   ("report", "Save report…", self.report)):
            button = ttk.Button(row, text=label, command=lambda a=action: self.run(a))
            button.pack(side="left", padx=2)
            self.buttons[key] = button
        self.status = ttk.Label(self, text="", wraplength=760)
        self.status.pack(anchor="w")
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True, pady=(4, 0))
        guide, values, log = ttk.Frame(self.tabs), ttk.Frame(self.tabs), ttk.Frame(self.tabs)
        for pane, label in ((guide, "Help & wiring"), (values, "Values"), (log, "Raw log")):
            self.tabs.add(pane, text=label)
        self.help = ScrolledText(guide, wrap="word", height=14, state="disabled")
        self.help.pack(fill="both", expand=True)
        self.help.tag_configure("link", foreground="#0b57d0", underline=True)
        self.table = ttk.Treeview(values, columns=("value",), height=14)
        self.table.heading("#0", text="Item")
        self.table.heading("value", text="Reported by the pack")
        self.table.column("#0", width=220)
        self.table.column("value", width=460)
        bar = ttk.Scrollbar(values, command=self.table.yview)
        self.table.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.table.pack(fill="both", expand=True)
        self.log = ScrolledText(log, font="TkFixedFont", height=14, wrap="none", state="disabled")
        self.log.pack(fill="both", expand=True)

    def run(self, action):
        try:
            action()
        except (ValueError, OSError, PermissionError) as exc:
            messagebox.showerror(TITLE, str(exc), parent=self)

    # ---- selection ----
    @property
    def profile(self):
        return next(p for p in self.profiles
                    if p["name"] == self.model.get() and p["category"] == self.category.get())

    @property
    def busy(self):
        return self.worker is not None

    def pick_category(self):
        names = [p["name"] for p in self.profiles if p["category"] == self.category.get()]
        self.model.configure(values=names)
        self.model.set(names[0])
        self.pick_model()

    def pick_model(self):
        p = self.profile
        names = [self.adapters[a]["name"] for a in p["adapters"]]
        self.adapter.configure(values=names)
        self.adapter.set(names[0] if names else "")
        text = pack_catalog.STATUS[p["status"]] + ". " + pack_catalog.EVIDENCE[p["evidence"]] + "."
        self.badge.configure(text=text, foreground=STATUS_COLOUR[p["status"]])
        self.clear()
        self.pick_adapter()
        self.tabs.select(0)

    def pick_adapter(self):
        self.port.set("")
        key = self.adapter_key()
        self.show_help(pack_catalog.guide(self.profile, self.adapters.get(key)))
        self.refresh()

    def adapter_key(self):
        return next((k for k in self.profile["adapters"] if self.adapters[k]["name"] == self.adapter.get()), None)

    def ports(self):
        key, names = self.adapter_key(), []
        if key == "socketcan":
            net = Path("/sys/class/net")
            names = sorted(n.name for n in net.glob("*can*")) if net.is_dir() else []
        elif key and key != "tcp":
            try:
                from serial.tools import list_ports
                names = sorted(p.device for p in list_ports.comports() if p.device)
            except (ImportError, OSError):
                pass
        self.port.configure(values=names)

    def refresh(self):
        p, busy = self.profile, self.busy
        ready = {"read": "read" in p["modes"], "listen": "listen" in p["modes"], "example": bool(p["codec"]),
                 "open": bool(p["codec"]), "save": bool(self.chunks), "report": self.session is not None}
        for key, button in self.buttons.items():
            on = busy if key == "stop" else ready[key] and not busy
            button.configure(state="normal" if on else "disabled")
        for box in (self.category, self.model, self.adapter):
            box.configure(state="disabled" if busy else "readonly")
        self.port.configure(state="disabled" if busy or not p["adapters"] else "normal")
        addressed = p["codec"] in ("seplos-v2", "pace-v25")
        self.address.configure(state="normal" if addressed and not busy else "disabled")

    # ---- output ----
    def show_help(self, text):
        box = self.help
        box.configure(state="normal")
        box.delete("1.0", "end")
        self.photo = None
        if self.profile["photo"]:
            try:
                self.photo = tk.PhotoImage(master=self, file=str(pack_catalog.ROOT / self.profile["photo"]))
                box.image_create("end", image=self.photo)
                box.insert("end", "\nPhoto: G11 project author, MIT licence\n\n")
            except tk.TclError:
                self.photo = None
        for number, line in enumerate(text.splitlines()):
            found = line.find("https://")
            if found < 0:
                box.insert("end", line + "\n")
                continue
            url = line[found:].split()[0]
            tag = f"url{number}"
            box.insert("end", line[:found])
            box.insert("end", url, ("link", tag))
            box.insert("end", line[found + len(url):] + "\n")
            box.tag_bind(tag, "<Button-1>", lambda _, u=url: webbrowser.open(u))
        box.configure(state="disabled")

    def clear(self):
        self.chunks, self.session, self.origin = [], None, ""
        self.table.delete(*self.table.get_children())
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self.status.configure(text="")

    def begin(self, origin):
        self.clear()
        self.origin = origin
        self.session = link.Session(self.profile["codec"])

    def take(self, items):
        """Decode chunks (None = the line went quiet) and update the log, table and counters."""
        lines = []
        for chunk in items:
            if chunk is not None and len(self.chunks) < KEEP_CHUNKS:
                self.chunks.append(chunk)
            for frame, decoded, error in self.session.quiet() if chunk is None else self.session.feed(chunk):
                raw = link.format_chunk(link.Chunk(frame.raw, frame.direction, frame.can_id))
                note = "DAMAGED: " + error if error else decoded.name + ("" if decoded.known else " (not documented)")
                lines.append(f"{raw}\n      {note}\n")
        if lines:
            self.log.configure(state="normal")
            self.log.insert("end", "".join(lines[-LOG_LINES:]))
            extra = int(self.log.index("end-1c").split(".")[0]) - LOG_LINES
            if extra > 0:
                self.log.delete("1.0", f"{extra}.0")
            self.log.see("end")
            self.log.configure(state="disabled")
        rows = link.describe(self.session.telemetry)
        current = self.table.get_children()
        for item, (label, value) in zip(current, rows):
            self.table.item(item, text=label, values=(value,))
        for label, value in rows[len(current):]:
            self.table.insert("", "end", text=label, values=(value,))
        self.table.delete(*current[len(rows):])
        self.status.configure(text=f"{self.origin}. {link.counters(self.session)}.")

    # ---- recordings ----
    def replay(self, chunks, origin):
        # Decode first: a wrong file must not wipe what is on screen.
        link.replay(self.profile["codec"], chunks)
        self.begin(origin)
        self.take(list(chunks) + [None])
        self.refresh()
        self.tabs.select(1)

    def example(self):
        meta, chunks = link.parse_capture(pack_catalog.example(self.profile))
        kind = "recording of a real pack" if meta["origin"] == "real capture" else "invented values"
        self.replay(chunks, f"EXAMPLE, not your pack ({kind})")

    def open(self):
        path = filedialog.askopenfilename(parent=self, filetypes=[("Recordings", "*.txt *.log *.csv *.hex"), ("All", "*")])
        if path:
            self.load(path)

    def load(self, path):
        with open(path, "rb") as handle:
            data = handle.read(link.MAX_CAPTURE + 1)
        meta, chunks = link.parse_capture(data.decode("utf-8-sig", "replace"))
        if meta.get("codec") and meta["codec"] != self.profile["codec"]:
            raise ValueError(f"This recording was made with another model ({meta['codec']}). Select that model first.")
        self.replay(chunks, "Recording " + Path(path).name)

    def save(self):
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".txt", filetypes=[("Recording", "*.txt")])
        if path:
            Path(path).write_text(link.format_capture(self.chunks, codec=self.profile["codec"], origin=self.origin,
                                                      profile=self.profile["id"]), encoding="utf-8")

    def report(self):
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".txt", filetypes=[("Report", "*.txt")])
        if path:
            note = f"{self.origin}. {self.badge.cget('text')}"
            Path(path).write_text(link.report(self.session, self.profile["name"], note), encoding="utf-8")

    # ---- live ----
    def connect(self, mode):
        p, key, target = self.profile, self.adapter_key(), self.port.get().strip()
        if self.app is not None and (self.app.adapter is not None or self.app.controller_busy()):
            raise ValueError("Stop active tasks and disconnect the main adapter first.")
        if not target:
            raise ValueError("Select or type the port first.")
        address = 0
        if str(self.address.cget("state")) == "normal":
            if not self.address.get().isdigit() or int(self.address.get()) > 15:
                raise ValueError("Address must be 0 to 15.")
            address = int(self.address.get())
        adapter, count = self.adapters[key], len(pack_decoders.requests(p["codec"], address))
        what = "The app only receives." if mode == "listen" else f"The app sends {count} fixed read requests and repeats them."
        if not messagebox.askokcancel(TITLE, f"{p['name']} on {target}\n\n{what}\n\nSignal: {adapter['levels']}\n"
                                      f"{adapter['isolation']}\n{adapter['note']}\n\nIs the wiring correct?", parent=self):
            return
        self.start(mode, lambda: self.open_link(key, target, p["line"]), target, address)

    @staticmethod
    def open_link(key, target, line):
        if key == "socketcan":
            return link.CanLink(target)
        return link.SerialLink(target, line["rate"], line["parity"], line["msb_first"], tcp=key == "tcp")

    def start(self, mode, opener, target, address=0):
        codec = self.profile["codec"]
        self.begin(("Reading" if mode == "read" else "Listening on") + " " + target)
        stop, events = self.stop, self.events = threading.Event(), queue.Queue()
        self.buttons["stop"].configure(command=stop.set)

        def work():
            port = None
            try:
                port = opener()
                if mode == "read":
                    link.poll(port, codec, stop, lambda c: events.put(("data", c)), address)
                else:
                    link.listen(port, stop, lambda c: events.put(("data", c)))
                events.put(("end", ""))
            except Exception as exc:        # shown to the user; drivers raise many types
                events.put(("end", str(exc) or type(exc).__name__))
            finally:
                if port is not None:
                    port.close()

        self.worker = threading.Thread(target=work, daemon=True)
        self.refresh()
        self.tabs.select(1)
        self.worker.start()
        self.after(80, self.pump)

    def pump(self):
        if not self.winfo_exists():
            return
        items, error, done = [], "", False
        while not done and len(items) < 500:
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == "end":
                error, done = value, True
            else:
                items.append(value)
        if items:
            try:
                self.take(items)
            except ValueError as exc:
                self.stop.set()
                error = error or str(exc)
        if not done:
            self.after(80, self.pump)
            return
        self.worker = None
        self.refresh()
        if error:
            self.status.configure(text="Stopped: " + error)
            messagebox.showerror(TITLE, error, parent=self)
        elif not self.session.good:
            self.status.configure(text="No valid data received. Check the wiring, signal polarity, adapter and model.")
