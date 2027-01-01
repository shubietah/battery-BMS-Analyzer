"""Battery service > Service tools: status per function, cell-replacement record, data-flash backup,
pre-checks, service error clear and balancing status. PF clear itself stays in Cell replacement."""
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, simpledialog, ttk
from tkinter.scrolledtext import ScrolledText

import bms_adapters as adapters
import bms_core as core
import bench_tools as bt
import service_tools as st
from bms_gauges import gauge_for

TITLE = "Service tools"
CHIPS = [k for k in core.SVC]


def backup_root():
    return Path.home() / "Documents" / "BMS Analyzer" / "backups"


class ServiceTools(ttk.Frame):
    def __init__(self, nb, app, history=None, folder=None):
        super().__init__(nb, padding=8)
        nb.add(self, text=TITLE)
        self.app, self.history = app, history or bt.History()
        self.folder = Path(folder) if folder else backup_root()
        self.backups = {}                 # pack id -> backup .json path, this session
        self.checks = []
        self.busy = False
        ttk.Label(self, text=TITLE, font=("TkDefaultFont", 13, "bold")).pack(anchor="w")
        ttk.Label(self, wraplength=840, foreground="#b45309", text="Writes only documented service commands, only "
                  "after a data-flash backup and passed pre-checks, and only on packs you own or are authorised to "
                  "repair. Protection limits, MOSFET overrides and firmware are never changed here.").pack(anchor="w")
        table = ttk.Treeview(self, columns=("chips", "state"), height=9)
        for col, text, width in (("#0", "Function", 200), ("chips", "Chips / packs", 330), ("state", "Status", 300)):
            table.heading(col, text=text)
            table.column(col, width=width)
        for name, chips, state, why in st.STATUS:
            table.insert("", "end", text=name, values=(chips, state + ". " + why))
        table.pack(fill="x", pady=6)
        row = ttk.Frame(self)
        row.pack(fill="x")
        ttk.Label(row, text="Pack ID").pack(side="left")
        self.pack_id = ttk.Entry(row, width=22)
        self.pack_id.pack(side="left", padx=4)
        ttk.Label(row, text="Gauge").pack(side="left", padx=(10, 0))
        self.chip = ttk.Combobox(row, state="readonly", width=12, values=CHIPS)
        self.chip.set("bq40z50")
        self.chip.pack(side="left", padx=4)
        buttons = ttk.Frame(self)
        buttons.pack(fill="x", pady=6)
        self.buttons = {}
        for key, label, action in (("record", "Record cell replacement…", self.record_replacement),
                                   ("backup", "Back up data flash", self.take_backup),
                                   ("check", "Run pre-checks", self.run_checks),
                                   ("clear", "Clear service errors…", self.clear_errors),
                                   ("balance", "Balancing status", self.balance_status)):
            b = ttk.Button(buttons, text=label, command=action, style="Accent.TButton" if key == "clear" else "TButton")
            b.pack(side="left", padx=2)
            self.buttons[key] = b
        self.progress = ttk.Label(self, text="")
        self.progress.pack(anchor="w")
        self.log = ScrolledText(self, height=12, wrap="word", state="disabled")
        self.log.pack(fill="both", expand=True)

    # ---- helpers ----
    def say(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _pack(self):
        pack = self.pack_id.get().strip()
        if not pack:
            serial = self._read_serial()
            if serial:
                self.pack_id.insert(0, serial)
                pack = serial
        if not pack:
            raise ValueError("Type the Pack ID (the serial number) first.")
        return pack

    def _read_serial(self):
        a = getattr(self.app, "adapter", None)
        if a is None:
            return ""
        try:
            v = a.read_word(0x1C)
            return "" if v in (None, 0xFFFF) else str(v)
        except Exception:  # noqa: BLE001
            return ""

    def _adapter(self):
        a = getattr(self.app, "adapter", None)
        if a is None:
            raise ValueError("Connect the adapter (top bar) first. To practise without hardware, turn on the simulated pack in Settings › Preferences.")
        return a

    def run(self, action):
        try:
            return action()
        except st.Refused as exc:
            self.say("REFUSED: " + str(exc))
            messagebox.showwarning(TITLE, str(exc), parent=self)
        except (ValueError, OSError, RuntimeError, NotImplementedError) as exc:
            self.say("STOPPED: " + str(exc))
            messagebox.showerror(TITLE, str(exc), parent=self)
        return None

    # ---- actions ----
    def record_replacement(self, note=None):
        def go():
            pack = self._pack()
            text = note if note is not None else simpledialog.askstring(
                TITLE, "Which cells were replaced, with what (maker, model, capacity)?", parent=self)
            if not text:
                return None
            r = self.history.add(pack, "service: cells replaced", {}, text.strip())
            self.say(f"Recorded cell replacement for {pack}: {text.strip()}")
            return r
        return self.run(go)

    def take_backup(self, wait=False):
        def go():
            pack, adapter, chip = self._pack(), self._adapter(), self.chip.get()
            if not st.can_backup(adapter):
                raise st.Refused("This adapter cannot read data flash blocks. Use a CP2112 or the simulator.")
            self.busy = True
            self.progress.configure(text="Reading data flash twice…")
            result = {}

            def work():
                try:
                    result["path"] = st.backup(adapter, chip, self.folder, pack,
                                               progress=lambda n, total: result.__setitem__("n", (n, total)))
                except Exception as exc:  # noqa: BLE001 - shown to the user
                    result["error"] = exc

            thread = threading.Thread(target=work, daemon=True)
            thread.start()
            if wait:
                thread.join()
                self._backup_done(pack, result)
            else:
                self._poll(thread, pack, result)
            return result
        return self.run(go)

    def _poll(self, thread, pack, result):
        if thread.is_alive():
            if "n" in result:
                self.progress.configure(text="Reading data flash: block %d of %d" % result["n"])
            self.after(100, lambda: self._poll(thread, pack, result))
        else:
            self._backup_done(pack, result)

    def _backup_done(self, pack, result):
        self.busy = False
        self.progress.configure(text="")
        if "error" in result:
            self.say("BACKUP FAILED: " + str(result["error"]))
            return messagebox.showerror(TITLE, str(result["error"]), parent=self)
        self.backups[pack] = result["path"]
        self.history.add(pack, "service: data-flash backup", {}, result["path"].name)
        self.say(f"Backup saved: {result['path']} (read twice, identical)")

    def gather(self):
        """Read cells, temperature, current and SafetyStatus; add IR, backup and replacement from this session."""
        pack, adapter, chip = self._pack(), self._adapter(), self.chip.get()
        g = gauge_for(adapter, core.SVC[chip])
        try:
            cells = [c for c in adapters.read_cells(g) if c]
        except Exception:  # noqa: BLE001
            cells = []
        temp = cur = safety = None
        try:
            t = g.read_word(0x08)
            temp = None if t in (None, 0xFFFF) else t / 10.0 - 273.15
            c = g.read_word(0x0A)
            cur = c - 0x10000 if c & 0x8000 else c
        except Exception:  # noqa: BLE001
            pass
        try:
            safety = g.read_mac_block(core.SVC[chip]["safety"])
        except Exception:  # noqa: BLE001
            safety = None
        return st.precheck(cells, [temp], cur, self._ir(pack), safety, self._backup_ok(pack), self._replaced(pack))

    def _ir(self, pack):
        r = self.history.last(pack, "cell resistance")
        return r["values"].get("ir_mohm") if r else None

    def _replaced(self, pack):
        r = self.history.last(pack, "service: cells replaced")
        return f"{r['time']}: {r['note']}" if r else None

    def _backup_ok(self, pack):
        path = self.backups.get(pack)
        return st.check_backup(path, pack) if path else None

    def run_checks(self):
        def go():
            self.checks = self.gather()
            for ok, text in self.checks:
                self.say(("PASS " if ok else "FAIL " if ok is False else "  ?  ") + text)
            self.say("Pre-checks passed." if st.passed(self.checks) else "Not passed: fix or measure the items above.")
            return self.checks
        return self.run(go)

    def clear_errors(self, confirm=None):
        def go():
            pack, adapter, chip = self._pack(), self._adapter(), self.chip.get()
            if not getattr(self.app, "accepted", None) or not self.app.accepted.get():
                raise st.Refused("Tick Authorised for this pack in the top bar first.")
            checks = self.gather()
            if not st.passed(checks):
                raise st.Refused("Pre-checks not passed: " + "; ".join(st.failures(checks)))
            c = core.SVC[chip]
            question = (f"Clear service errors on {pack} ({c['name']})?\n\nThe app sends 0x{c['reset']:04X} Device "
                        f"Reset and, if the gauge is not sealed afterwards, 0x{c['seal']:04X} Seal. A permanent failure "
                        f"is refused. Source: {c['doc']}")
            if not (confirm if confirm is not None else messagebox.askokcancel(TITLE, question, parent=self)):
                return None
            report = st.clear_service_errors(adapter, chip, checks)
            for line in report["log"]:
                self.say(line)
            self.history.add(pack, "service: error clear", {"ok": report["ok"]}, "; ".join(report["log"]))
            return report
        return self.run(go)

    def balance_status(self):
        def go():
            value = st.read_cbstatus(self._adapter(), self.chip.get())
            self.say(f"CBStatus (0x0076) raw 0x{value:08X}. Bit meaning is not decoded here; manual balancing is "
                     "not offered because TI documents no command for it.")
            return value
        return self.run(go)

    # ---- for the cell replacement wizard ----
    def wizard_rows(self, pack):
        """Extra mandatory rows for the PF clear pre-checks: backup, recorded replacement, cell resistance."""
        rows = []
        b = self._backup_ok(pack)
        rows.append(b if b else (False, "No data-flash backup taken this session (Service tools > Back up data flash)"))
        r = self._replaced(pack)
        rows.append((True, "Cell replacement recorded " + r) if r else
                    (False, "Cell replacement not recorded (Service tools > Record cell replacement)"))
        ir = self._ir(pack)
        if ir:
            rows.append(st.ir_row(ir))
        else:
            rows.append((False, "Cell resistance not measured (Bench testing > Pack bench tools > Cell resistance)"))
        return rows
