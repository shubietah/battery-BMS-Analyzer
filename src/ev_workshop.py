"""EV Workshop workspace. Independent from the legacy pack controller."""
import csv
import queue
import statistics
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText

from ev_menu import MENU, FILES, FORMS, inspect_file
import ev_data as ev
import ev_links as links
import pack_status as ps
import ebike_bms as ebike
import time

BG, PANEL, LINE, WHITE, MUTED, MINT, GOLD = (
    "#101824", "#1c2a3b", "#33465a", "#f1f6fa", "#b5c7da", "#64e1cc", "#ffc277")
CATEGORIES = ("BEV", "HEV / mild hybrid", "Plug-in hybrid", "E-bike", "Scooter",
              "Electric motorcycle", "Utility vehicle", "Stationary / storage", "Other smart pack")
DATA = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1])) / "data"
CHECKS = ("Exact pack ID, chemistry and approved service level confirmed",
          "Original codes, configuration and measurements preserved",
          "Replacement part compatibility and matching verified by technician",
          "OEM registration / relearn completed or documented as unnecessary",
          "OEM electrical, thermal, sealing and fault checks documented")


def box(parent, bg=PANEL, **kw):
    return tk.Frame(parent, bg=bg, **kw)


def label(parent, text, color=WHITE, size=10, **kw):
    return tk.Label(parent, text=text, bg=parent["bg"], fg=color, anchor="w",
                    font=("TkDefaultFont", size, "bold" if size >= 12 else "normal"), **kw)


def button(parent, title, action, primary=False):
    return tk.Button(parent, text=title, command=action, bd=0, padx=11, pady=6,
                     relief="flat", cursor="hand2", bg=MINT if primary else LINE,
                     fg=BG if primary else WHITE, activebackground=WHITE, activeforeground=BG)


def table(parent, headings, widths):
    wrap = box(parent)
    wrap.pack(fill="both", expand=True)
    tree = ttk.Treeview(wrap, columns=headings, show="headings", height=5, style="EV.Treeview")
    for h, w in zip(headings, widths):
        tree.column(h, width=w, minwidth=42, anchor="w")
        tree.heading(h, text=h, anchor="w")
    bar = ttk.Scrollbar(wrap, command=tree.yview)
    tree.configure(yscrollcommand=bar.set)
    bar.pack(side="right", fill="y")
    tree.pack(fill="both", expand=True)
    return tree


class Workshop(tk.Frame):
    def __init__(self, parent):
        super().__init__(parent, bg=BG, padx=15, pady=10)
        self.rows, self.after_rows, self.volts = [], [], ()
        self.worker = None
        self.live_sample = self.baseline = self.followup = None
        self.live_text = tk.StringVar(value="Select JBD, Daly or JK PB under 01 and enter the interface details.")
        self.source = "No capture"
        self.vehicle = tk.StringVar(value="")
        self.identity = None
        self.sample_after = ()
        self.read_config = None
        self.kind = tk.StringVar(value=CATEGORIES[0])
        style = ttk.Style(self)
        style.configure("EV.Treeview", background=PANEL, fieldbackground=PANEL,
                        foreground=WHITE, rowheight=26, borderwidth=0)
        style.configure("EV.Treeview.Heading", background=LINE, foreground=WHITE)
        style.map("EV.Treeview", background=[("selected", "#006c67")])
        top = box(self, BG)
        top.pack(fill="x")
        label(top, "EV WORKSHOP", MINT, 15).pack(side="left")
        self.status = label(top, "", GOLD)
        self.status.pack(side="left", padx=15)
        button(top, "Export report", self.export).pack(side="right")
        button(top, "New job", self.clear).pack(side="right", padx=6)
        self.files = {}
        self.forms = {n: [tk.StringVar() for _ in names] for n, (_, names) in FORMS.items()}
        self.pages = [box(self, BG) for _ in range(23)]
        self.menu_bar = box(self, BG)
        self.menu_bar.pack(fill="x", pady=8)
        button(self.menu_bar, "☰   Main menu", lambda: self.show(0), True).pack(side="left")
        self.heading = label(self.menu_bar, "", WHITE, 12)
        self.heading.pack(side="left", padx=14)
        button(self.menu_bar, "Next  ›", lambda: self.show(self.index % 22 + 1)).pack(side="right")
        button(self.menu_bar, "‹  Back", lambda: self.show(max(0, self.index-1))).pack(side="right", padx=4)
        menu = self.pages[0]
        self.tabs = []
        groups = (
            ("1  Identify & connect", (1, 2, 22)),
            ("2  Measure & monitor", (3, 4, 6, 14)),
            ("3  Diagnose battery health", (5, 8, 11, 19)),
            ("4  Vehicle systems", (12, 13, 17)),
            ("5  Repair & verify", (7, 9, 10, 20, 21)),
            ("6  Electronics & bench", (15, 16, 18)),
        )
        self.tabs = [None] * len(MENU)
        for col in (0, 1):
            menu.columnconfigure(col, weight=1, uniform="menu")
        for group_index, (name, numbers) in enumerate(groups):
            section = box(menu)
            section.grid(row=group_index // 2, column=group_index % 2,
                         sticky="nsew", padx=4, pady=4)
            label(section, name, MINT, 12).pack(fill="x", padx=8, pady=(5, 3))
            for number in numbers:
                i = number - 1
                title, mode = MENU[i]
                tile = box(section)
                tile.pack(fill="x", padx=4, pady=1)
                action = lambda n=i+1: self.show(n)
                badge = label(tile, mode, GOLD if mode in ("OEM record","Rules only","Draft only") else MINT, 9)
                badge.pack(side="right", padx=12)
                btn = button(tile, f"{i+1:02}     {title}", action)
                btn.configure(anchor="w", bg=PANEL, pady=2, font=("TkDefaultFont", 10, "bold"),
                              activebackground=LINE, activeforeground=MINT, highlightthickness=1,
                              highlightbackground=PANEL, highlightcolor=MINT)
                btn.pack(side="left", fill="both", expand=True)
                btn.bind("<Return>", lambda event, fn=action: fn())
                badge.configure(cursor="hand2")
                badge.bind("<Button-1>", lambda event, fn=action: fn())
                btn.bind("<Enter>", lambda event: event.widget.configure(bg=LINE))
                btn.bind("<Leave>", lambda event: event.widget.configure(bg=PANEL))
                self.tabs[i] = btn
        self.identify()
        self.repair()
        self.show(0)

    def show(self, index):
        if self.worker and len(self.worker) == 2 and index != 3:
            self.cancel()

        self.index = index
        for page in self.pages:
            page.pack_forget()
        page = self.pages[index]
        page.pack(fill="both", expand=True)
        self.heading.config(text=f"{index:02}    {MENU[index-1][0]}" if index else "Choose a workshop tool")
        self.status.configure(text=self.source + "   /   No BMS writes")
        if index in (4, 5):
            self.analyze(index)
        elif index not in (0, 1, 7):
            for widget in page.winfo_children():
                widget.destroy()
            self.tool(index, page)

    def tool(self, n, page):
        body = box(page, padx=18, pady=12)
        body.pack(fill="both", expand=True)
        def tip(text):
            label(body, text, MUTED, 11, wraplength=870, justify="left").pack(fill="x", pady=(0,12))
        def go(title, action):
            button(body, title, action, True).pack(anchor="w", pady=(0,8))
        def display(text):
            view = ScrolledText(body, wrap="word", bg=BG, fg=WHITE, padx=12, pady=10, height=6)
            view.pack(fill="both", expand=True)
            view.insert("1.0", text)
            view.config(state="disabled")
        if n in FORMS:
            intro, names = FORMS[n]
            tip(intro + "   •   Included in the job report.")
            for title, var in zip(names, self.forms[n]):
                label(body, title, MINT).pack(fill="x", pady=(9,3))
                ttk.Entry(body, textvariable=var).pack(fill="x")
        elif n in FILES:
            tip(FILES[n])
            go("Open local file", lambda: self.import_tool(n))
            display(self.files.get(n, "No file loaded for this job."))
        elif n == 3:
            tip("JBD / Daly / JK PB   •   Experimental read-only polling. Leaving this page stops the connection.")
            tools = box(body)
            tools.pack(fill="x", pady=4)
            for name, action in (("Start live", self.start_live), ("Stop", self.cancel),
                                 ("Save baseline", lambda: self.freeze_live(False)),
                                 ("Save follow-up", lambda: self.freeze_live(True))):
                button(tools, name, action, name == "Start live").pack(side="left", padx=3)
            panel = ScrolledText(body, height=9, bg=BG, fg=MINT, padx=10, pady=8, wrap="word")
            panel.pack(fill="both", expand=True, pady=5)
            def redraw(*_):
                panel.config(state="normal")
                panel.delete("1.0", "end")
                panel.insert("1.0", self.live_text.get())
                panel.config(state="disabled")
            redraw()
            trace = self.live_text.trace_add("write", redraw)
            panel.bind("<Destroy>", lambda _: self.live_text.trace_remove("write", trace))
            go("Select measurement source", lambda: self.show(1))
            if self.rows or self.volts:
                go("Inspect captured voltages", lambda: self.show(4))
                display(self.source + "\n" +
                        "\n".join(f"{r.module} / {r.group}   {r.load:g} mV" for r in self.rows) +
                        "\n".join(f"Group {i}   {v} mV" for i,v in enumerate(self.volts,1)))
        elif n == 8:
            tip("Relative voltage spread only. Compare the same conditions and consult manufacturer limits. No balancing command is sent.")
            if self.volts or self.rows:
                go("Inspect group chart", lambda: self.show(4))
                sets = [("Snapshot",self.volts)] if self.volts else [
                    ("Rest",[r.rest for r in self.rows]), ("Loaded",[r.load for r in self.rows])]
                if self.after_rows:
                    sets.extend([("After at rest",[r.rest for r in self.after_rows]),
                                 ("After under load",[r.load for r in self.after_rows])])
                if self.sample_after:
                    sets.append(("After snapshot",self.sample_after))
                display("\n\n".join(f"{name}     {min(v):g} – {max(v):g} mV     Spread {max(v)-min(v):g} mV"
                                    for name,v in sets))
            else:
                go("Load readings", lambda: self.show(1))
        elif n in (11,19):
            tip("Local rule-based review. No AI model is connected. Validate findings with the OEM procedure." if n == 19
                else "Review captured evidence and record the final diagnosis under Cell & Module Replacement.")
            go("Troubleshooting guide", self.guide)
            go("Open repair record", lambda: self.show(7))
            result = "No measurements. Choose Vehicle Identification to add evidence."
            if self.rows:
                r = ev.rank(self.rows)[0]
                delta = r.sag - statistics.median(x.sag for x in self.rows)
                result = (f"Largest absolute sag deviation   {r.module} / {r.group}   {delta:+g} mV\n"
                          "Compare sample timing, temperature, connections and sense channels before attributing the result to a cell.")
            elif self.volts:
                result = f"Voltage spread {max(self.volts)-min(self.volts)} mV. A single snapshot cannot establish resistance or capacity."
            display((self.live_report() or result) + "\n\n" + self.files.get(2, "No external fault scan imported."))
        elif n == 14:
            tip("Temperature observations from paired CSV data, ordered from highest to lowest. Confirm sensor placement.")
            if not self.rows:
                go("Import paired measurements", lambda: self.show(1))
            else:
                mid = statistics.median(r.temp for r in self.rows)
                display(f"Median {mid:g} °C\n\n" + "\n".join(
                    f"{r.module} / {r.group}    {r.temp:g} °C    {r.temp-mid:+g} °C vs median"
                    for r in sorted(self.rows, key=lambda r: -r.temp)))
        elif n == 20:
            tip("Draft technician report only. No certification, SOH guarantee or return-to-service approval.")
            go("Export technician report", self.export)
            display(self.report())
        elif n == 21:
            tip("Open an earlier exported report for review. The current job remains unchanged.")
            go("Open saved report", lambda: self.import_tool(21))
            display(getattr(self, "previous_report", "No prior report selected."))
        elif n == 22:
            tip("Model-year entries identify candidates only. Confirm BMS hardware and firmware independently.")
            go("Use Vehicle Identification to select a model", lambda: self.show(1))
            query = tk.StringVar()
            ttk.Entry(body, textvariable=query).pack(fill="x", pady=6)
            t = table(body, ("Make","Model","Year","Type","Source"), (130,290,80,145,100))
            def update(*_):
                words = query.get().casefold().split()
                t.delete(*t.get_children())
                for model in self.models:
                    if all(w in " ".join(model).casefold() for w in words):
                        t.insert("", "end", values=model)
            query.trace_add("write", update)
            update()

    def import_tool(self, n):
        path = filedialog.askopenfilename(parent=self)
        if not path:
            return
        try:
            if n == 21:
                with Path(path).open("rb") as stream:
                    text = stream.read(1048577)
                if len(text) > 1048576 or not text.startswith(b"EV Workshop |"):
                    raise ValueError("Choose an exported EV Workshop report up to 1 MiB.")
                self.previous_report = text.decode("utf-8")
            else:
                self.files[n] = Path(path).name + "\n" + inspect_file(n, path)
            self.show(n)
        except (ValueError, OSError, csv.Error) as error:
            messagebox.showerror("Import rejected", str(error), parent=self)

    def identify(self):
        page = self.pages[1]
        left = box(page, padx=14, pady=10)
        page.rowconfigure(0, weight=1)
        page.columnconfigure(0, weight=1, uniform="identify")
        page.columnconfigure(1, weight=1, uniform="identify")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        right = box(page, padx=14, pady=10)
        right.grid(row=0, column=1, sticky="nsew")
        label(left, "Vehicle or pack", WHITE, 14).pack(fill="x")
        label(left, "Application  /  choose independently of model year", MUTED).pack(fill="x", pady=(8, 3))
        ttk.Combobox(left, textvariable=self.kind, values=CATEGORIES, state="readonly").pack(fill="x")
        label(left, "Search or enter model, year and variant", MUTED).pack(fill="x", pady=(10, 3))
        ttk.Entry(left, textvariable=self.vehicle).pack(fill="x")
        self.count = label(left, "", MINT, 9)
        self.count.pack(fill="x", pady=6)
        self.catalog = table(left, ("Make", "Model", "Year", "Type"), (97, 163, 51, 90))
        with (DATA / "ev_models.csv").open(encoding="utf-8") as f:
            self.models = list(csv.reader(f))[1:]
        self.vehicle.trace_add("write", self.search)
        self.search()
        self.catalog.bind("<Double-1>", self.pick)
        self.catalog.bind("<Return>", self.pick)
        label(left, "Double-click to select. Catalog entries identify models only.\nConfirm the exact BMS and pack from the label.", MUTED, 9, justify="left").pack(fill="x", pady=7)
        label(right, "Measurement source", WHITE, 14).pack(fill="x")
        row = box(right)
        row.pack(fill="x", pady=8)
        for title, fn in (("Import CSV", self.load), ("Demo", self.demo), ("E-bike BMS guide", self.ebike_guide), ("E-bike demo", self.ebike_demo), ("J2534 inventory", self.inventory)):
            button(row, title, fn).pack(side="left", padx=2)
        form = box(right)
        form.pack(fill="x")
        form.columnconfigure(1, weight=1, minsize=90)
        self.fields = []
        for i, (name, default, values) in enumerate((
            ("Interface", links.LINKS[0], links.LINKS),
            ("Protocol", links.CSV, (links.CSV, links.JBD, links.DALY, ps.JK, links.RTU)),
            ("Port / host", "", ()), ("Baud / TCP port", "", ()), ("Group count", "", ()),
            ("RTU unit", "", ()), ("RTU start register", "", ()))):
            label(form, name, MUTED).grid(row=i, column=0, sticky="w", pady=3, padx=(0, 8))
            var = tk.StringVar(value=default)
            self.fields.append(var)
            if i == 2:
                field = self.port_box = ttk.Combobox(form, textvariable=var, width=12, postcommand=self.refresh_ports)
            elif values:
                field = ttk.Combobox(form, textvariable=var, values=values, state="readonly", width=12)
            else:
                field = ttk.Entry(form, textvariable=var)
            field.grid(row=i, column=1, sticky="ew", pady=2)
        self.hint = label(right, "", MUTED, 9, justify="left", wraplength=420)
        self.hint.pack(fill="x", pady=7)
        for var in self.fields[:2]:
            var.trace_add("write", self.hints)
        self.hints()
        row = box(right)
        row.pack(fill="x")
        self.read_btn = button(row, "Read snapshot", self.read, True)
        self.read_btn.pack(side="left")
        button(row, "Live data", lambda: self.show(3)).pack(side="left", padx=4)
        button(row, "Cancel", self.cancel).pack(side="left", padx=3)
        button(row, "Guide", self.interface_guide).pack(side="left")
        self.notice = label(right, "", GOLD, 9, wraplength=390, justify="left")
        self.notice.pack(fill="x", pady=5)

    def refresh_ports(self):
        if self.fields[0].get()==links.NETWORK:
            self.port_box.configure(values=())
            return
        try:
            from serial.tools import list_ports
            ports=sorted({p.device for p in list_ports.comports() if p.device})
        except (ImportError,OSError):
            ports=[]
        self.port_box.configure(values=ports)
        self.notice.configure(text=f"{len(ports)} serial ports. Select the confirmed adapter or enter the port manually.")

    def interface_guide(self):
        from chip_guide_ui import show
        name=self.fields[0].get()
        target={links.UART:"USB-UART • TTL","RS-232":"RS-232","RS-485":"RS-485","USB serial":"USB-UART • TTL"}
        show(self,target.get(name,"Bluetooth / TCP"))

    def hints(self, *_):
        network = self.fields[0].get() == links.NETWORK
        protocol = self.fields[1].get()
        tip = "Use a trusted transparent TCP bridge." if network else "Confirm isolated adapter, pinout and signal levels. Serial uses 8N1."
        if self.fields[0].get()==links.UART:
            tip="Isolated UART • confirm TTL level and TX/RX, leave VCC disconnected. 8N1. Open Port / host for devices."
        self.hint.configure(text=tip + " " + {
            links.CSV: "Receive a blank-line terminated Workshop CSV. No group count needed.",
            links.RTU: "FC04, unsigned mV per register, zero-based offset. Not Modbus TCP.",
            links.JBD: "Use 03 for live status, 04 for snapshot results.",
            ps.JK: "JK PB Modbus unit 1–15, 2–32 groups. Open 03 for live readings.",
            links.DALY: "Daly host 0x40. Confirm exact group count and address."}[protocol])

    def search(self, *_):
        tokens = self.vehicle.get().lower().split()
        rows = [r for r in self.models if all(t in " ".join(r[:4]).lower() for t in tokens)]
        self.catalog.delete(*self.catalog.get_children())
        for r in rows[:150]:
            self.catalog.insert("", "end", values=r[:4])
        self.count.configure(text=f"{len(rows):,} matches   /   showing {min(150,len(rows))}   •   identification only")

    def pick(self, _):
        if self.catalog.focus():
            make, model, year, kind = self.catalog.item(self.catalog.focus(), "values")
            self.vehicle.set(f"{make} {model} {year}")
            if kind in ("BEV", "PHEV"):
                self.kind.set(CATEGORIES[0 if kind == "BEV" else 2])

    def inventory(self):
        messagebox.showinfo("J2534 • installed drivers only", "\n\n".join(ev.drivers()) +
                            "\n\nNo DLL loaded. Vehicle decoding requires a validated profile.", parent=self)

    def start_live(self):
        if self.worker or self.rows or self.volts:
            return messagebox.showinfo("Live", "Stop any read and start a new job first.", parent=self)
        link, proto, target, speed, count, unit, _ = (v.get().strip() for v in self.fields)
        try:
            if not target or not 1 <= int(speed) <= (65535 if link == links.NETWORK else 4000000):
                raise ValueError("Enter port and speed in 01.")
            config = (link,target,int(speed),proto,int(count),int(unit) if proto == ps.JK else 1)
            ps.validate(*config[3:])
        except ValueError as exc:
            return messagebox.showerror("Check 01 settings", str(exc), parent=self)
        if not messagebox.askokcancel("Confirm smart pack",
                f"{proto}   •   {link} / {target}   •   {count} groups\n"
                "Verify the exact protocol revision, isolated interface and wiring. "
                "Start repeated status and group reads until stopped?", parent=self):
            return
        self.live_config = config
        self.live_identity = self.kind.get(), self.vehicle.get()
        self.live_sample = None
        self.live_text.set("Waiting for the first verified frame…")
        stop, results = threading.Event(), queue.Queue()
        self.worker = (stop, results)
        def work():
            try:
                ps.monitor(config, stop, lambda sample: results.put((time.monotonic(), sample)))
                results.put((None, "Stopped"))
            except Exception as exc:
                results.put((None, "Stopped" if stop.is_set() else str(exc)))
        threading.Thread(target=work, daemon=True).start()
        self.after(100, self.poll_live)

    def poll_live(self):
        stop, results = self.worker
        while not results.empty():
            stamp, value = results.get()
            if stamp is None:
                self.worker = None
                self.live_sample = None
                self.live_text.set("Offline • no current data. " + value)
                return
            if not stop.is_set():
                self.live_sample = stamp, value
        if stop.is_set():
            self.live_text.set("Stopping…")
        elif self.live_sample:
            stamp, sample = self.live_sample
            age = time.monotonic()-stamp
            self.live_text.set("Stale • awaiting a complete refresh" if age > 8 else
                f"{self.live_config[3]}    /    {age:.1f} s ago\n\n" + sample.describe())
        self.after(250, self.poll_live)

    def freeze_live(self, follow):
        if not self.live_sample or not self.worker or self.worker[0].is_set() or time.monotonic()-self.live_sample[0] > 8:
            return messagebox.showinfo("Live", "Wait for fresh data.", parent=self)
        if follow != bool(self.baseline):
            return messagebox.showinfo("Live", "Save the baseline first, or start a new job to replace it.", parent=self)
        if follow and (self.live_config, self.live_identity) != self.baseline[:2]:
            return messagebox.showerror("Mismatch", "Restore the baseline pack and interface settings.", parent=self)
        if follow and not messagebox.askokcancel("Verify identity",
                "Confirm the same physical pack, group order, temperature, SOC and load conditions. "
                "This protocol cannot verify the serial number.", parent=self):
            return
        record = (self.live_config,self.live_identity,self.live_sample[1],time.strftime("%Y-%m-%d %H:%M:%S"))
        if follow:
            self.followup = record
        else:
            self.baseline = record
            self.identity = self.live_identity
            self.source = "Saved baseline / " + self.live_config[3]
            self.after_btn.config(text="Open live comparison")
        self.result.config(text="See 11 for saved readings and flag comparison.")
        self.cancel()
        self.show(11)

    def live_report(self):
        if not self.baseline:
            return ""
        a = self.baseline[2]
        text = f"Baseline   {self.baseline[0][3]}   {self.baseline[3]}\n" + a.describe()
        if self.followup:
            b = self.followup[2]
            diffs = [v-u for u,v in zip(a.cells,b.cells)]
            i = max(range(len(diffs)), key=lambda j: abs(diffs[j]))
            text += ("\n\nFollow-up   " + self.followup[3] + "\n" + b.describe() +
                     f"\nNew flags 0x{b.mask & ~a.mask:X}   •   Still set 0x{a.mask & b.mask:X}"
                     f"   •   No longer set 0x{a.mask & ~b.mask:X}\nLargest change G{i+1}   {diffs[i]:+d} mV"
                     "\nNo reset performed. Reported flags cannot certify the repair.")
        return text

    def cancel(self):
        if self.worker:
            self.worker[0].set()
            self.notice.config(text="Cancelling. Waiting for the interface to close.")

    def read(self, follow=False):
        if self.fields[1].get() == ps.JK and not follow:
            return self.show(3)
        if self.baseline or self.worker or self.rows or (self.volts and not follow):
            return messagebox.showinfo("Capture", "Start a new job before another baseline.", parent=self)
        link, proto, target, number, count, unit, start = (v.get().strip() for v in self.fields)
        config = (link, proto, target, number, count, unit, start)
        if follow and (not self.volts or config != self.read_config or self.identity != (self.kind.get(), self.vehicle.get())):
            return messagebox.showerror("Cannot compare", "Restore the original job identity and interface settings.", parent=self)
        try:
            network = link == links.NETWORK
            rate = int(number)
            if not target or not 1 <= rate <= (65535 if network else 4000000):
                raise ValueError("Check port or host and speed.")
            if proto != links.CSV:
                args = (proto, int(count), int(unit) if proto == links.RTU else 1,
                        int(start) if proto == links.RTU else 0)
                links.request(*args)
                if not messagebox.askokcancel("Confirm documented read",
                        f"{link}  /  {target}  /  {proto}\nConfirm the exact pinout, electrical interface, "
                        "protocol and group count. Send one voltage read request?", parent=self):
                    return
        except ValueError as exc:
            return self.notice.config(text=str(exc))
        stop, result = threading.Event(), queue.Queue()
        self.worker = stop, result, config, follow
        self.pending_identity = self.kind.get(), self.vehicle.get()
        self.read_btn.config(state="disabled")
        self.notice.config(text="Waiting for one snapshot…")
        def work():
            try:
                if proto == links.CSV:
                    value = ev.capture(ev.TCP if network else ev.SERIAL, target, rate, stop)
                else:
                    value = links.read_volts(link, target, rate, *args, stop)
                result.put((value, link + " / " + proto))
            except Exception as exc:
                result.put((None, str(exc)))
        threading.Thread(target=work, daemon=True).start()
        self.after(80, self.poll)

    def poll(self):
        stop, result, config, follow = self.worker
        if result.empty():
            return self.after(80, self.poll)
        value, info = result.get()
        self.worker = None
        self.read_btn.config(state="normal")
        if stop.is_set() or value is None:
            self.notice.config(text="Cancelled" if stop.is_set() else info)
            if follow:
                self.result.config(text="Read failed. Previous results retained. " + info)
            return
        if self.pending_identity != (self.kind.get(), self.vehicle.get()):
            return messagebox.showerror("Read discarded", "Job identity changed during read.", parent=self)
        if follow:
            self.sample_after = value
            self.result.config(text=self.summary())
            return
        self.read_config = config
        self.notice.config(text="Snapshot received")
        self.accept(value, info)

    def accept(self, value, source):
        self.identity = self.kind.get(), self.vehicle.get()
        self.source = source
        if isinstance(value, tuple):
            self.volts = value
            self.after_btn.config(text="Read after snapshot")
        else:
            self.rows = value
            self.source = ("DEMO • " if value[0].pack.startswith("DEMO-") else "") + source
        self.show(4)


    def ebike_guide(self):
        win = tk.Toplevel(self)
        win.title("E-bike BMS • compatibility & adapters")
        win.geometry("900x650")
        win.transient(self.winfo_toplevel())
        frame = box(win, BG, padx=12, pady=10)
        frame.pack(fill="both", expand=True)
        label(frame, "E-BIKE BMS SUPPORT", MINT, 14).pack(anchor="w")
        label(frame, "Read-only protocol coverage • physical validation pending", GOLD, 10).pack(anchor="w", pady=(3,8))
        view = ScrolledText(frame, wrap="word", bg=PANEL, fg=WHITE, padx=12, pady=10)
        view.pack(fill="both", expand=True)
        view.insert("1.0", ebike.support_report())
        view.configure(state="disabled")
        button(frame, "Close", win.destroy).pack(anchor="e", pady=(8,0))

    def ebike_demo(self):
        if not self.clear():
            return
        self.kind.set("E-bike")
        self.vehicle.set("Synthetic 13S training pack — no hardware")
        self.source = "Synthetic e-bike demo • no hardware"
        self.live_sample = None
        self.live_text.set(ebike.demo_report())
        self.show(3)

    def demo(self):
        if not self.clear():
            return
        self.vehicle.set("Training pack")
        self.accept(ev.parse(ev.demo()), "Simulated 96 groups")

    def load(self, follow=False):
        if self.worker:
            return
        if follow and self.baseline:
            return self.show(3)
        if follow and self.volts:
            if messagebox.askokcancel("Compare voltage snapshots",
                "Confirm the same pack, channel order, SOC, temperature and load conditions. "
                "The protocol cannot verify identity. Read the second sample?", parent=self):
                self.result.config(text="Waiting for second snapshot…")
                self.read(True)
            return
        if follow and not self.rows:
            return messagebox.showinfo("Comparison", "Load a paired CSV baseline first.", parent=self)
        path = filedialog.askopenfilename(parent=self, filetypes=[("Workshop CSV", "*.csv")])
        if not path:
            return
        try:
            rows = ev.read_file(path)
            if follow:
                ev.compare(self.rows, rows)
                self.after_rows = rows
                self.result.config(text=self.summary())
            elif self.clear(keep_identity=True):
                self.accept(rows, "CSV / " + rows[0].pack)
        except (ValueError, OSError, csv.Error) as exc:
            messagebox.showerror("Capture rejected", str(exc), parent=self)

    def clear(self, keep_identity=False):
        if self.worker:
            self.cancel()
            return False
        if (self.baseline or self.files or any(v.get() for group in self.forms.values() for v in group) or
                self.rows or self.volts or self.notes.get("1.0","end").strip() or any(v.get() for v in self.checks)
                or any(v.get() for v in self.record)) and not messagebox.askyesno(
                    "New job", "Discard the current measurements and repair record?", parent=self):
            return False
        self.rows, self.after_rows, self.volts = [], [], ()
        self.source = "No capture"
        self.baseline = self.followup = self.live_sample = None
        self.live_text.set("Ready for smart pack readings.")
        self.files.clear()
        self.previous_report = "No prior report selected."
        for group in self.forms.values():
            for var in group:
                var.set("")
        self.read_config = self.identity = None
        self.sample_after = ()
        self.after_btn.config(text="Import after CSV")
        if not keep_identity:
            self.vehicle.set("")
            self.kind.set(CATEGORIES[0])
        for var in self.checks:
            var.set(False)
        for var in self.record:
            var.set("")
        self.notes.delete("1.0", "end")
        self.result.config(text="No comparison yet")
        self.notice.config(text="")
        self.show(1)
        return True

    def analyze(self, index):
        if self.baseline:
            self.volts = self.baseline[2].cells
            try:
                self.render_analysis(index)
            finally:
                self.volts = ()
        else:
            self.render_analysis(index)

    def render_analysis(self, index):
        page = self.pages[index]
        for widget in page.winfo_children():
            widget.destroy()
        if not self.rows and not self.volts:
            label(page, "No measurements yet. Choose a source in Vehicle Identification.", MUTED, 13).pack(pady=30)
            button(page, "Vehicle Identification", lambda: self.show(1), True).pack()
            return
        advanced = index == 5
        rows = ev.rank(self.rows) if advanced and self.rows else self.rows
        volts = self.volts or [r.load for r in rows]
        single = bool(self.volts)
        center = statistics.median(volts)
        ids = sorted(range(len(volts)), key=lambda i: -abs(volts[i]-center)) if advanced and self.volts else range(len(volts))
        title = ("Voltage snapshot" if self.volts else f"{rows[0].pack}   /   {rows[0].soc:g}% SOC   /   {rows[0].step:g} A step")
        label(page, title, WHITE, 13).pack(fill="x")
        metrics = box(page, BG)
        metrics.pack(fill="x", pady=9)
        for i, (name, value) in enumerate((("GROUPS", str(len(volts))), ("MINIMUM", f"{min(volts):g} mV"),
              ("MAXIMUM", f"{max(volts):g} mV"), ("SPREAD", f"{max(volts)-min(volts):g} mV"),
              ("TEMP RANGE", "Unavailable" if self.volts else f"{min(r.temp for r in rows):g} – {max(r.temp for r in rows):g} °C"))):
            metrics.columnconfigure(i, weight=1, uniform="k")
            card = box(metrics, padx=10, pady=7)
            card.grid(row=0, column=i, sticky="ew", padx=3)
            label(card, name, MUTED, 9).pack(fill="x")
            label(card, value, GOLD if i == 3 else MINT, 13).pack(fill="x")
        if not advanced:
            chart = tk.Canvas(page, bg=PANEL, height=115, highlightthickness=0)
            chart.pack(fill="x", pady=(0, 8))
            def draw(e):
                chart.delete("all")
                chart.create_text(12, 15, text=("Loaded" if rows else "Measured") +
                    f" voltage relative to median ({center:g} mV)   /   select a bar to inspect",
                    fill=MUTED, anchor="w")
                scale = 38/max(1, max(abs(v-center) for v in volts))
                step = (e.width-24)/len(volts)
                chart.create_line(12, 68, e.width-12, 68, fill=LINE)
                for j, v in enumerate(volts):
                    x = 12 + step*(j+.5)
                    chart.create_line(x, 68, x, 68-(v-center)*scale if v != center else 67,
                                      fill=GOLD if v == min(volts) else MINT, width=max(1, step*.68))
            chart.bind("<Configure>", draw)
        else:
            button(page, "Troubleshooting guide", self.guide).pack(side="bottom", anchor="e")
            label(page, "Ranked by absolute deviation from median " + ("sag" if rows else "voltage") +
                  ". Compare peers under matching conditions. Rank alone does not identify a failed cell.", MUTED, 10,
                  wraplength=900, justify="left").pack(fill="x", pady=(0, 9))
        detail = label(page, "", GOLD, 10, wraplength=920, justify="left")
        detail.pack(side="bottom", fill="x", pady=7)
        tree = table(page, ("Module", "Group", "Rest mV", "Load / mV", "Sag mV", "Est. mΩ", "Temp °C", "Δ peer mV"),
                     (90, 85, 85, 95, 80, 80, 80, 95))
        if single:
            tree.heading("Load / mV", text="Sample mV")
        peer = statistics.median(r.sag for r in rows) if rows else center
        for i in ids:
            if rows:
                r = rows[i]
                vals = (r.module, r.group, f"{r.rest:g}", f"{r.load:g}", f"{r.sag:g}",
                        "—" if r.resistance is None else f"{r.resistance:.2f}", f"{r.temp:g}", f"{r.sag-peer:+g}")
            else:
                vals = ("—", str(i+1), "—", str(volts[i]), "—", "—", "—", f"{volts[i]-center:+g}")
            tree.insert("", "end", iid=str(i), values=vals)
        def inspect(_=None):
            if not tree.selection():
                return
            i = int(tree.selection()[0])
            msg = f"Group {i+1}   •   One sample only. Verify sensing and repeat before attributing a voltage difference to a cell."
            if rows:
                r = rows[i]
                tip = ("Voltage rose. Verify current direction and sample timing." if r.sag < 0 else
                       "Higher sag than peers. Check sensing, connections and repeatability before replacement." if r.sag > peer else
                       "Compare repeated readings at matched SOC, temperature and current.")
                msg = f"{r.module}  /  {r.group}    •    Sag vs median {r.sag-peer:+g} mV    •    Temp vs median {r.temp-statistics.median(x.temp for x in rows):+g} °C\n{tip}"
            detail.config(text=msg)
        def select(i):
            tree.selection_set(str(i))
            tree.see(str(i))
            inspect()
        tree.bind("<<TreeviewSelect>>", inspect)
        if not advanced:
            chart.bind("<Button-1>", lambda e: select(max(0, min(len(volts)-1,
                int((e.x-12)*len(volts)/max(1, e.widget.winfo_width()-24))))))
        select(next(iter(ids)) if advanced else volts.index(min(volts)))

    def guide(self):
        messagebox.showinfo("Advanced diagnostics • evidence to collect",
            "Voltage low at rest and under load — compare repeated readings at matched SOC and temperature. "
            "Check the measurement channel before attributing the difference to a module.\n\n"
            "Large sag only under load — compare the same current step and sample delay. A connection, "
            "sensor error or cell impedance can have a similar signature.\n\n"
            "Neighboring channels shift in opposite directions — check sense-line diagnostics and mapping.\n\n"
            "Temperature outlier — confirm probe location, cooling and sensor plausibility.\n\n"
            "Communication loss — preserve codes, check profile and transport. Missing data is not zero.\n\n"
            "Isolation, interlock, crash, overheating or contactor fault — stop and refer to qualified "
            "high-voltage service. Do not clear protections to test.", parent=self)

    def repair(self):
        page = self.pages[7]
        left = box(page, padx=14, pady=10)
        left.pack(side="left", fill="both", expand=True, padx=(0, 9))
        right = box(page, padx=14, pady=10)
        right.pack(side="left", fill="both", expand=True)
        label(left, "Replacement record", WHITE, 14).pack(fill="x")
        self.record = []
        for name in ("Pack ID / BMS hardware and firmware", "Module or group / original part", "Replacement part / serial",
                     "OEM procedure and revision", "Fault codes before / after"):
            label(left, name, MUTED).pack(fill="x", pady=(4, 1))
            var = tk.StringVar()
            self.record.append(var)
            ttk.Entry(left, textvariable=var).pack(fill="x")
        label(left, "Service notes and test results", MUTED).pack(fill="x", pady=4)
        self.notes = ScrolledText(left, width=38, height=4, wrap="word")
        self.notes.pack(fill="both", expand=True)
        label(right, "Verification checklist", WHITE, 14).pack(fill="x")
        label(right, "Record external OEM work here. No reset, registration or protection changes are sent.",
              GOLD, 10, wraplength=440, justify="left").pack(fill="x", pady=7)
        self.checks = []
        for title in CHECKS:
            var = tk.BooleanVar()
            self.checks.append(var)
            tk.Checkbutton(right, text=title, variable=var, bg=PANEL, fg=WHITE, selectcolor=BG, anchor="w",
                           activebackground=LINE, activeforeground=WHITE, wraplength=415, justify="left").pack(fill="x", pady=3)
        label(right, "Compare measurements", WHITE, 12).pack(fill="x", pady=(10, 6))
        row = box(right)
        row.pack(fill="x")
        self.after_btn = button(row, "Import after CSV", lambda: self.load(True), True)
        self.after_btn.pack(side="left")
        button(row, "Demo comparison", self.demo_after).pack(side="left", padx=5)
        self.result = label(right, "No comparison yet", MINT, 10, wraplength=425, justify="left")
        self.result.pack(fill="x", pady=9)

    def demo_after(self):
        if self.rows != ev.parse(ev.demo()):
            return messagebox.showinfo("Training only", "Use Vehicle Identification → Demo first.", parent=self)
        self.after_rows = ev.parse(ev.demo(True))
        self.result.config(text=self.summary())

    def summary(self):
        if self.sample_after:
            i = max(range(len(self.volts)), key=lambda i: abs(self.volts[i]-self.sample_after[i]))
            return (f"Largest voltage change at group {i+1}: {self.volts[i]} → {self.sample_after[i]} mV. "
                    "Pack identity and operating conditions require independent verification.")
        if not self.after_rows:
            return "No comparison"
        pairs = ev.compare(self.rows, self.after_rows)
        a, b = max(pairs, key=lambda p: abs(p[0].sag-p[1].sag))
        dt = max(abs(x.temp-y.temp) for x, y in pairs)
        return (f"{len(pairs)} matched groups. Largest sag change at {a.module}/{a.group}: "
                f"{a.sag:g} → {b.sag:g} mV. Max temperature change {dt:g} °C. "
                "Verify comparable conditions. This is not a safety clearance.")

    def report(self):
        lines = ["EV Workshop | Technician record | No BMS writes", *(self.identity or (self.kind.get(), self.vehicle.get())),
                 self.source, self.summary()]
        for field, var in zip(("Pack / BMS", "Original", "Replacement", "Procedure", "DTCs"), self.record):
            lines.append(field + ": " + (var.get() or "Not recorded"))
        if self.baseline:
            lines.append(self.live_report())
        lines.extend(("[x] " if v.get() else "[ ] ") + t for v, t in zip(self.checks, CHECKS))
        lines.append(self.notes.get("1.0", "end"))
        if self.volts:
            lines.append("Group order, mV: " + ", ".join(map(str, self.volts)))
        if self.sample_after:
            lines.append("After, mV: " + ", ".join(map(str, self.sample_after)))
        if self.rows:
            lines.append("Pack, module, group, rest mV, load mV, step A, temp C, SOC %, sag mV, estimated mOhm")
            for title, data in (("Baseline", self.rows), ("After", self.after_rows)):
                if data:
                    lines.append(title)
                    for r in ev.rank(data):
                        ir = "unavailable" if r.resistance is None else f"{r.resistance:.3f}"
                        lines.append(f"{r.pack}, {r.module}, {r.group}, {r.rest}, {r.load}, {r.step}, {r.temp}, {r.soc}, {r.sag}, {ir}")
        for n, fields in self.forms.items():
            for name, var in zip(FORMS[n][1], fields):
                if var.get():
                    lines.append(f"{MENU[n-1][0]} / {name}: {var.get()}")
        for n, text in sorted(self.files.items()):
            lines.extend((MENU[n-1][0], text))
        return "\n".join(lines)

    def export(self):
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".txt", filetypes=[("Report", "*.txt")])
        if path:
            try:
                Path(path).write_text(self.report(), encoding="utf-8")
            except OSError as exc:
                messagebox.showerror("Export failed", str(exc), parent=self)
