"""Service (writes) > Cell replacement: one step-by-step page for every supported chip and Makita LXT.

The wizard is only a front end. The writes are done by the existing, tested code:
bms_service.run_cell_service (TI gauges) and bms_obi.clear_errors (Makita LXT). It adds read-only
pre-checks, shows where each key comes from, lists every write before it runs and asks the technician
to type the pack's serial number to start.
"""
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText

import bms_adapters as adapters
import bms_core as core
import bms_keysfile as keysfile
import bms_obi as obi
import bms_profiles as p
import bms_service as svc
import dyson_service as dy
import hw_firmware as hw
from bms_gauges import gauge_for

INK, AMBER, GOOD, BAD, SLATE, TODO = "#16334a", "#b45309", "#15803d", "#b91c1c", "#475569", "#94a3b8"
import theme as _theme
STEPS = ("Identify", "Read & save original", "Verify cells & safety", "Review operations", "Authorise", "Execute",
         "Verify & report")
SPREAD_MAX_MV, CELL_MIN_MV, TEMP_RANGE_C, REST_MAX_MA = 50, 3000, (0.0, 45.0), 100
# Controller profile -> service chip (the Default profile lets the technician pick the exact TI gauge).
PROFILE_CHIP = {"BQ40Z60": "bq40z60", "BQ78Z100": "bq78z100", "BQ4050": "bq4050", "BQ40Z80": "bq40z80", "BQ78350-R1": "bq78350",
                "BQ30Z554-R1": "bq30z554", "BQ28Z610": "bq28z610"}
DEFAULT_CHIPS = ("bq40z50", "bq4050", "bq40z80", "bq78350", "bq40z60", "bq30z554", "bq28z610", "bq78z100", "tibqcustom")
DYSON_HOWTO = (
    "Dyson packs are NOT read through the app's adapters (Simulated, CP2112, DIY Uno/ESP32-C3, USB-ISS, EV2400). "
    "Leave the top-bar adapter disconnected; nothing is selected or connected there for this job.",
    "You need a PICkit 3, 4 or 5 and its own Microchip software (PICkit 3 Programmer app or MPLAB IPE). "
    "Wiring and settings: Connect > Adapter & wiring, Dyson section of docs/HARDWARE.md.",
    "1. Read the EEPROM with the PICkit software (EEPROM only, Program Memory unticked) and export the HEX file.",
    "2. Import that file here (next step). The app checks it and makes a backup.",
    "3. The app makes the patched file (only bytes 0x1E-0x21 change).",
    "4. Write the patched file back with the PICkit software, EEPROM only, no erase.",
    "5. Read again with the PICkit software and import the re-read here: the app verifies it.",
)
SIM_DEMO = ("bq30z554", "bq78z100", "bq28z610")   # simulated pack of the right kind for these chips


def precheck_verdict(cells, temp_c, current_ma):
    """Read-only pre-check rules before a PF clear. Returns a list of (ok, text). Unknown values are not passes."""
    out = []
    if len(cells) >= 2:
        spread = max(cells) - min(cells)
        out.append((spread <= SPREAD_MAX_MV, "Cells %s mV, spread %d mV (limit %d mV)"
                    % (" / ".join(str(c) for c in cells), spread, SPREAD_MAX_MV)))
        out.append((min(cells) >= CELL_MIN_MV, "Lowest cell %d mV (minimum %d mV)" % (min(cells), CELL_MIN_MV)))
    else:
        out.append((None, "Cell voltages not readable through this adapter"))
    if temp_c is None:
        out.append((None, "Temperature not read"))
    else:
        out.append((TEMP_RANGE_C[0] <= temp_c <= TEMP_RANGE_C[1], "Temperature %.1f °C (allowed %g to %g °C)"
                    % (temp_c, TEMP_RANGE_C[0], TEMP_RANGE_C[1])))
    if current_ma is None:
        out.append((None, "Current not read"))
    else:
        out.append((abs(current_ma) <= REST_MAX_MA, "Current %d mA (pack at rest: within ±%d mA)" % (current_ma, REST_MAX_MA)))
    return out


def planned_writes(chip):
    """Plain list of what the service will write, for the confirm step. Key words are never shown."""
    if chip == "makita":
        return ["Test mode command (open-battery-information, MIT)", "Clear errors command",
                "Then read the lock state again"]
    if chip == "dyson":
        return ["Nothing is sent to the pack by this app. It saves two files next to your PICkit read:",
                "a backup HEX of the read, unchanged",
                "a patched EEPROM-only HEX: only bytes 0x1E-0x21 change, to 00 00 7F 00",
                "You write the patched file with the PICkit, EEPROM only (Program Memory unticked)",
                "You read the EEPROM again and open it here: the app checks the bytes and the header"]
    c = core.SVC[chip]
    via = "AltManufacturerAccess 0x3E (I2C)" if c.get("transport") == "i2c_altmac" else "ManufacturerAccess 0x00"
    if c.get("auth") == "hmac":
        first = ["Unseal: 0x%04X, then the SHA-1 key handshake on 0x2F" % c["unseal_cmd"],
                 "Full access: 0x%04X, then the SHA-1 key handshake on 0x2F" % c["full_cmd"]]
    else:
        first = ["Unseal: two key words to " + via, "Full access: two key words to " + via]
    return first + ["0x%04X Permanent Fail Data Reset to %s" % (c["pf"], via),
                    "0x%04X Device Reset to %s" % (c["reset"], via),
                    "0x%04X Seal to %s (only if the gauge is not sealed after the reset)" % (c["seal"], via),
                    "Reads after each step: OperationStatus, PFStatus, SafetyStatus, cells"]


class ServiceWizard:
    def _tab_wizard(self, nb):
        page = self.wizard_page = ttk.Frame(nb, padding=(10, 6))
        nb.add(page, text="Cell replacement")
        self.wz = {}
        self.wz_title = ttk.Label(page, text="Cell replacement service", font=("TkDefaultFont", 14, "bold"))
        self.wz_title.pack(anchor="w")
        ttk.Label(page, text="For a pack you own or are authorised to repair, after the faulty cells are replaced. "
                  "Reads first, writes only after you confirm.", foreground=SLATE, wraplength=820).pack(anchor="w")
        bar = tk.Frame(page, bg=_theme.P["bg"], height=30)
        bar._theme_skip = True
        bar.pack(fill="x", pady=8)
        self.wz_steps = []
        for i, name in enumerate(STEPS):
            lab = tk.Label(bar, text="%d  %s" % (i + 1, name), bg=_theme.P["card2"], fg=_theme.P["text2"], padx=11, pady=5,
                           font=("TkDefaultFont", 9, "bold"))
            lab._theme_skip = True
            self.wz_steps.append(lab)

        def wrap_steps(event=None, bar=bar):
            # Lay the step labels out left to right and start a new row when the page is too narrow for all seven.
            width = max(bar.winfo_width() if event is None else event.width, 200)
            x = y = line = 0
            for lab in self.wz_steps:
                w, h = lab.winfo_reqwidth(), lab.winfo_reqheight()
                if x and x + w > width:
                    x, y = 0, y + line + 4
                lab.place(x=x, y=y)
                x, line = x + w + 4, max(line, h)
            if int(bar.cget("height") or 0) != y + line:
                bar.configure(height=y + line)
        bar.bind("<Configure>", wrap_steps, add="+")
        wrap_steps()
        self.wz_body = ttk.Frame(page)
        self.wz_body.pack(fill="both", expand=True)
        nav = ttk.Frame(page)
        nav.pack(fill="x", pady=(6, 0))
        self.wz_back = ttk.Button(nav, text="◀ Back", command=lambda: self.wz_show(self.wz_at - 1))
        self.wz_back.pack(side="left")
        ttk.Button(nav, text="Start over", command=self.wz_reset).pack(side="left", padx=6)
        self.wz_next = ttk.Button(nav, text="Next ▶", style="Accent.TButton", command=self.wz_forward)
        self.wz_next.pack(side="right")
        self.wz_hint = ttk.Label(nav, foreground=SLATE)
        self.wz_hint.pack(side="right", padx=10)
        self.wz_at = 0
        self.wz_running = False

    # ---- navigation ----
    def open_wizard(self):
        self.wz_reset()
        self.go(self.wizard_page)

    def wz_reset(self):
        if self.wz_running:
            return
        self.wz = {}
        self.wz_show(0)

    def wz_show(self, at):
        if self.wz_running or at < 0:
            return
        if getattr(self, "_wz_auth_trace", None):
            self.accepted.trace_remove("write", self._wz_auth_trace)
            self._wz_auth_trace = None
        self.wz_at = at
        for i, lab in enumerate(self.wz_steps):
            lab.config(bg=_theme.P["green_btn"] if i < at else _theme.P["blue_btn"] if i == at else _theme.P["card2"],
                       fg="white" if i <= at else _theme.P["text2"],
                       text=("✓ " if i < at else "%d  " % (i + 1)) + STEPS[i])
        for child in self.wz_body.winfo_children():
            child.destroy()
        self.wz_back.config(state="normal" if 0 < at < 5 else "disabled")
        self.wz_next.config(text="Next ▶", state="disabled")
        self.wz_hint.config(text="")
        (self._wz_identify, self._wz_backup, self._wz_checks, self._wz_keys, self._wz_confirm, self._wz_run,
         self._wz_report)[at]()

    def wz_forward(self):
        if self.wz_at == 6:
            self.wz_reset()
            return self.go(self.home_page)
        if self.wz_at == 4:
            return self._wz_start()
        if self.wz_at == 3 and not self._wz_take_keys():
            return
        self.wz_show(self.wz_at + 1)

    def _wz_ready(self, ok, hint=""):
        self.wz_next.config(state="normal" if ok else "disabled")
        self.wz_hint.config(text=hint)

    def _wz_box(self, title, color=INK):
        box = tk.Frame(self.wz_body, bg="white", padx=12, pady=8, highlightthickness=1,
                       highlightbackground=color if color != INK else "#cbd9e3")
        box.pack(fill="x", pady=4)
        tk.Label(box, text=title, bg="white", fg=color, font=("TkDefaultFont", 10, "bold")).pack(anchor="w")
        return box

    def _wz_line(self, box, text, color=INK):
        tk.Label(box, text=text, bg="white", fg=color, anchor="w", justify="left", wraplength=800).pack(fill="x")

    # ---- step 1: identify ----
    def _wz_identify(self):
        model = self.profile.get()
        if model in p.SPECIAL:
            box = self._wz_box(model)
            self._wz_line(box, p.catalog.status(model))
            if model == p.catalog.DYSON:
                self.wz["chip"] = "dyson"
                for line in DYSON_HOWTO:
                    self._wz_line(box, line)
                return self._wz_ready(True)
            self.wz["chip"] = None
            self._wz_line(box, p.catalog.details(model))
            ttk.Button(box, text="Open Reset & checks", command=lambda:self.go(self.reset_page)).pack(anchor="w")
            return self._wz_ready(False, "No hardware service for this profile")
        box = self._wz_box("Controller: " + model)
        if model == p.MAKITA:
            self.wz["chip"] = "makita"
            port = self.selected_port()
            self.wz["port"] = port
            self._wz_line(box, "Makita LXT over an ArduinoOBI fixture (not SMBus). Use the single port selector and Connect in the top bar.")
            self._wz_line(box, "Selected port: " + (port or "none"))
            ready = bool(port) and self.obi_verified == port and not self.controller_busy() and not self.adapter
            return self._wz_ready(ready, "" if ready else "Verify the OBI adapter using Connect first.")
        if model == p.DEFAULT:
            row = tk.Frame(box, bg="white")
            row.pack(anchor="w", pady=4)
            tk.Label(row, text="Exact TI gauge:", bg="white", fg=INK).pack(side="left")
            pick = ttk.Combobox(row, width=40, state="readonly",
                                values=["%s  —  %s" % (k, core.SVC[k]["name"]) for k in DEFAULT_CHIPS])
            chip = self.wz.get("chip") if self.wz.get("chip") in DEFAULT_CHIPS else "bq40z50"
            pick.set("%s  —  %s" % (chip, core.SVC[chip]["name"]))
            pick.pack(side="left", padx=6)
            doc = tk.Label(box, bg="white", fg=SLATE, anchor="w", justify="left", wraplength=800)
            doc.pack(fill="x")

            def chose(*_):
                self.wz["chip"] = pick.get().split()[0]
                doc.config(text="Procedure source: " + core.SVC[self.wz["chip"]]["doc"])
                self._wz_ready(True)
            pick.bind("<<ComboboxSelected>>", chose)
            return chose()
        chip = PROFILE_CHIP.get(model)
        if not chip:
            self.wz["chip"] = None
            self._wz_line(box, "No documented cell replacement procedure for this controller, so the app will not "
                               "write to it. Use the maker's own service tool. Read-only diagnostics stay available "
                               "under Diagnose.", BAD)
            return self._wz_ready(False, "Not supported for this controller")
        self.wz["chip"] = chip
        self._wz_line(box, "Gauge: %s" % core.SVC[chip]["name"])
        self._wz_line(box, "Procedure source: " + core.SVC[chip]["doc"], SLATE)
        self._wz_ready(True)

    # ---- step 2: read and save the original data (read-only) ----
    def _wz_backup(self):
        """Save what the pack reports before anything is written: SBS registers, the documented status words and,
        where the adapter and gauge allow it, a twice-read data-flash image. Nothing is written in this step."""
        chip = self.wz["chip"]
        box = self._wz_box("Read and save the original data (read-only, nothing is written)")
        if chip in ("dyson", "makita"):
            how = ("Read the PIC EEPROM with the PICkit software and keep that file; the wizard asks for it again in "
                   "the verify step." if chip == "dyson" else
                   "The Makita LXT clear step reads the pack itself first and stores that reading in the report.")
            self._wz_line(box, how)
            self.wz["original"] = "Original data: " + ("PICkit EEPROM file kept by the technician" if chip == "dyson"
                                                      else "LXT reading taken by the clear step")
            return self._wz_ready(True)
        if not self.adapter:
            self._wz_line(box, "Connect the adapter (top bar), then press Read and save.", AMBER)
        out = tk.Frame(box, bg="white")
        out.pack(fill="x")
        row = tk.Frame(box, bg="white")
        row.pack(anchor="w", pady=4)
        ttk.Button(row, text="Read and save original data", command=lambda: self._wz_save_original(out)).pack(side="left")
        tools = getattr(self, "svc_tools", None)
        df_ok = tools is not None and self.adapter is not None and __import__("service_tools").can_backup(self.adapter)
        df = ttk.Button(row, text="Data-flash backup", state="normal" if df_ok else "disabled",
                        command=lambda: self._wz_df_backup(out))
        df.pack(side="left", padx=6)
        if not df_ok:
            self._wz_line(box, "Data-flash backup needs a CP2112 (or the simulator) and an unsealed TI gauge; it is "
                               "also in Reset & recovery → Service tools.", SLATE)
        for line in self.wz.get("original_lines", []):
            self._wz_line(out, line, GOOD)
        self._wz_ready(bool(self.wz.get("original_file")), "" if self.wz.get("original_file") else "Save the original data first")

    def _wz_save_original(self, out):
        import hashlib
        import json
        import bms_sbs as sbs
        if not self._need_adapter():
            return
        target = self._wz_target()[0]
        rows = sbs.read_all(target)
        status = {}
        c = core.SVC.get(self.wz["chip"])
        if c:
            g = gauge_for(target, c)
            for name, sub in (("SafetyStatus", 0x51), ("PFStatus", 0x53), ("OperationStatus", 0x54)):
                try:
                    status[name] = "0x%08X" % g.read_mac_block(sub)
                except Exception as exc:  # noqa: BLE001 - recorded, not fatal
                    status[name] = "not read (%s)" % exc
        good = {r["name"]: r["text"] for r in rows if r.get("ok")}
        serial = good.get("SerialNumber") or "unknown"
        data = {"kind": "original pack data before service", "chip": self.wz["chip"], "profile": self.profile.get(),
                "adapter": getattr(target, "name", ""), "time": time.strftime("%Y-%m-%d %H:%M:%S"),
                "sbs": {r["name"]: {"ok": r["ok"], "text": r["text"], "unit": r["unit"]} for r in rows},
                "status": status}
        blob = json.dumps(data, indent=1, sort_keys=True).encode("utf-8")
        tools = getattr(self, "svc_tools", None)
        folder = tools.folder if tools is not None else __import__("pathlib").Path.home()
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / ("original-%s-%s-%s.json" % ("".join(ch for ch in serial if ch.isalnum()) or "pack",
                                                     self.wz["chip"], time.strftime("%Y%m%d-%H%M%S")))
        if path.exists():
            return messagebox.showwarning("Original data", "A file with this name exists; nothing was overwritten.")
        path.write_bytes(blob)
        sha = hashlib.sha256(blob).hexdigest()
        self.wz["original_file"] = str(path)
        self.wz.setdefault("original_lines", []).append("Saved %d registers and %d status words to %s (SHA-256 %s…)"
                                                        % (len(good), len(status), path.name, sha[:12]))
        self.wz["original"] = "Original data: %s, SHA-256 %s" % (path, sha)
        self._wz_backup()

    def _wz_df_backup(self, out):
        tools = self.svc_tools
        try:
            tools.chip.set(self.wz["chip"])
        except Exception:  # noqa: BLE001 - the tools page keeps its own default
            pass
        result = tools.take_backup(wait=True) or {}
        if result.get("path"):
            self.wz.setdefault("original_lines", []).append("Data-flash backup: " + result["path"].name)
            self.wz["df_backup"] = str(result["path"])
        self._wz_backup()

    # ---- step 3: verify cells and safety (read-only) ----
    def _wz_checks(self):
        chip = self.wz["chip"]
        box = self._wz_box("Pre-checks (read-only, nothing is written)")
        self.wz_manual = tk.BooleanVar(value=False)
        if chip == "dyson":
            return self._wz_dyson_checks(box)
        if chip == "makita":
            self._wz_line(box, "The clear step reads the pack first and refuses to run if any cell is under 3.0 V or "
                               "the cells differ by more than 100 mV.")
            tk.Checkbutton(box, variable=self.wz_manual, bg="white", command=lambda: self._wz_ready(self.wz_manual.get()),
                           text="The faulty cells are replaced with matched cells, all within 50 mV of each other "
                                "(checked with a meter)").pack(anchor="w", pady=4)
            self.wz["pre"] = "Makita LXT: technician confirmed replaced, matched cells."
            return self._wz_ready(False, "Confirm the cells")
        if not self.adapter:
            self._wz_line(box, "Connect the adapter (top bar) to read the pack, then press Run pre-checks.", AMBER)
        self.wz_check_out = tk.Frame(box, bg="white")
        self.wz_check_out.pack(fill="x")
        ttk.Button(box, text="Run pre-checks", command=self._wz_read_checks).pack(anchor="w", pady=4)
        self._wz_ready(False, "Run the pre-checks")
        if self.wz.get("checks"):
            self._wz_draw_checks()

    def _wz_read_checks(self):
        if not self._need_adapter():
            return
        target = self._wz_target()[0]
        gauge = gauge_for(target, core.SVC[self.wz["chip"]])
        cells, temp, cur, serial = [], None, None, None
        try:
            cells = [c for c in adapters.read_cells(gauge) if c]
        except Exception:  # noqa: BLE001
            cells = []
        for cmd, name in ((0x08, "temp"), (0x0A, "cur"), (0x1C, "serial")):
            try:
                v = gauge.read_word(cmd)
            except Exception:  # noqa: BLE001
                continue
            if v in (None, 0xFFFF) and name != "cur":
                continue
            if name == "temp":
                temp = v / 10.0 - 273.15
            elif name == "cur":
                cur = v - 0x10000 if v & 0x8000 else v
            else:
                serial = str(v)
        checks = precheck_verdict(cells, temp, cur)
        try:
            safety = gauge.read_mac_block(core.SVC[self.wz["chip"]]["safety"])
            checks.append((safety == 0, "SafetyStatus 0x%08X (%s)" % (safety, "no active protection" if safety == 0
                                                                       else "a protection is active now")))
        except Exception:  # noqa: BLE001
            checks.append((False, "SafetyStatus not readable: an active fault cannot be ruled out"))
        tools = getattr(self, "svc_tools", None)
        if tools is not None:          # 1.8.0: backup, recorded replacement and cell resistance are mandatory
            checks += tools.wizard_rows(tools.pack_id.get().strip() or serial or "")
        self.wz.update(checks=checks, serial=serial, cells=cells)
        self._wz_draw_checks()

    def _wz_draw_checks(self):
        for child in self.wz_check_out.winfo_children():
            child.destroy()
        checks = self.wz["checks"]
        lines = []
        for ok, text in checks:
            mark, color = ("✔", GOOD) if ok else ("✖", BAD) if ok is False else ("?", AMBER)
            tk.Label(self.wz_check_out, text="%s  %s" % (mark, text), bg="white", fg=color, anchor="w").pack(fill="x")
            lines.append("%s %s" % (mark, text))
        serial = self.wz.get("serial")
        tk.Label(self.wz_check_out, text="Serial number: " + (serial or "not read"), bg="white", fg=INK,
                 anchor="w").pack(fill="x")
        self.wz["pre"] = "\n".join(lines + ["Serial number: " + (serial or "not read")])
        failed = any(ok is False for ok, _ in checks)
        unknown = any(ok is None for ok, _ in checks)
        if failed:
            return self._wz_ready(False, "Fix the failed check first")
        if unknown:
            tk.Checkbutton(self.wz_check_out, variable=self.wz_manual, bg="white",
                           command=lambda: self._wz_ready(self.wz_manual.get()),
                           text="I measured what the app could not read: every cell at least 3.0 V and within 50 mV, "
                                "pack at room temperature and at rest").pack(anchor="w", pady=4)
            return self._wz_ready(self.wz_manual.get(), "Confirm the values you measured")
        self._wz_ready(True)

    # ---- step 3: keys ----
    def _wz_keys(self):
        chip = self.wz["chip"]
        box = self._wz_box("Keys", AMBER)
        self.wz_key_entries = {}
        self.wz_save_key = tk.BooleanVar(value=False)
        if chip in ("makita", "dyson"):
            self._wz_line(box, "Makita LXT packs have no unseal or seal step, so no key is needed." if chip == "makita"
                          else "Dyson packs have no key. The PICkit writes the EEPROM directly.")
            return self._wz_ready(True)
        c = core.SVC[chip]
        hmac = c.get("auth") == "hmac"
        saved = keysfile.find(self.keys_entries, chip, self.wz.get("serial") or "") or \
            self.store.find(chip, self.wz.get("serial") or "")
        grid = tk.Frame(box, bg="white")
        grid.pack(anchor="w", pady=4)
        for row, (name, label, default) in enumerate((("unseal", "Unseal key", c.get("unseal")),
                                                      ("full", "Full-access key", c.get("full")))):
            tk.Label(grid, text=label, bg="white", fg=INK, width=16, anchor="w").grid(row=row, column=0, sticky="w")
            entry = ttk.Entry(grid, width=36 if hmac else 16)
            entry.grid(row=row, column=1, padx=6, pady=2)
            source = "type the pack's 128-bit key (32 hex digits); the TI manual prints no default" if hmac else \
                "type the pack's own key (two 16-bit words)"
            if saved and saved.get(name) and not hmac:
                entry.insert(0, saved[name])
                source = "from your saved keys"
            elif default and not hmac:
                entry.insert(0, " ".join("%04X" % w for w in default))
                source = "TI published default for this gauge"
            if self.wz.get("typed_" + name):
                entry.delete(0, "end")
                entry.insert(0, self.wz["typed_" + name])
            tk.Label(grid, text="from: " + source, bg="white", fg=SLATE).grid(row=row, column=2, sticky="w")
            self.wz_key_entries[name] = entry
        if not hmac:
            tk.Checkbutton(box, variable=self.wz_save_key, bg="white",
                           text="Save this key to my keys (%s) if the unseal is confirmed" % self.save_target.get()
                           ).pack(anchor="w")
        self._wz_ready(True)

    def _wz_take_keys(self):
        chip = self.wz["chip"]
        if chip in ("makita", "dyson"):
            self.wz["keys"] = {}
            return True
        hmac = core.SVC[chip].get("auth") == "hmac"
        keys = {}
        try:
            for name, entry in self.wz_key_entries.items():
                text = entry.get().strip()
                self.wz["typed_" + name] = text
                if not text:
                    continue
                if hmac:
                    keys[name + "_key"] = core.parse_key128(text)
                else:
                    keys[name] = core.parse_key(text)
            if not hmac:
                core.plan_action(chip, "unseal", keys)
                core.plan_action(chip, "fullaccess", keys)
            elif len(keys) != 2:
                raise ValueError("Enter both 128-bit keys.")
        except ValueError as exc:
            messagebox.showerror("Keys", str(exc))
            return False
        self.wz["keys"] = keys
        self.wz["save_key"] = self.wz_save_key.get()
        return True

    # ---- step 4: confirm ----
    def _wz_confirm(self):
        chip = self.wz["chip"]
        box = self._wz_box("What happens next" if chip == "dyson" else "These writes will run, in this order", AMBER)
        for n, line in enumerate(planned_writes(chip), 1):
            self._wz_line(box, "%d. %s" % (n, line))
        if chip == "dyson":
            self._wz_line(box, "Clearing the lockout does not repair hardware. A weak cell group, a failed FET or a "
                               "damaged ISL94208 will lock the pack again. Bench-test it before it goes back in use.",
                          SLATE)
        else:
            self._wz_line(box, "Clearing PF does not repair hardware. A blown fuse, failed FET or damaged AFE will trip "
                               "again. Bench-test the pack (charge, load, temperature) before it goes back in use.", SLATE)
        ok_box = self._wz_box("Confirm")
        auth = tk.Label(ok_box, bg="white", anchor="w")
        auth.pack(fill="x")
        word = self.wz.get("serial") or "SERVICE"
        self._wz_line(ok_box, "Type %s to start:" % ("the pack serial number " + word if self.wz.get("serial")
                                                     else "SERVICE (the serial number was not read)"))
        typed = ttk.Entry(ok_box, width=20)
        typed.pack(anchor="w", pady=4)

        def check(*_):
            if not self.accepted.get():
                auth.config(text="✖  Tick 'Authorised for this pack' (top right) first.", fg=BAD)
            else:
                auth.config(text="✔  Authorised for this pack is ticked.", fg=GOOD)
            ready = self.accepted.get() and typed.get().strip() == word
            self._wz_ready(ready, "" if ready else "Tick Authorised and type %s" % word)
        typed.bind("<KeyRelease>", check)
        self._wz_auth_trace = self.accepted.trace_add("write", check)
        self.wz_next.config(text="Make the files ▶" if chip == "dyson" else "Start service ▶")
        check()

    def _wz_target(self):
        """The adapter the service talks to. On the simulator, a simulated pack of the chosen kind."""
        chip = self.wz.get("chip")
        if isinstance(self.adapter, adapters.SimAdapter) and chip in SIM_DEMO:
            k = adapters.SimAdapter.DEMO_HMAC_KEY
            target = adapters.SimAdapter(swapped=chip in ("bq30z554", "bq78z100"), hmac=chip == "bq30z554")
            keys = ({"unseal_key": k, "full_key": k} if chip == "bq30z554"
                    else {"unseal": [0x1234, 0x5678], "full": [0xFFFF, 0xFFFF]})
            return target, keys
        return self.adapter, None

    def _wz_start(self):
        chip = self.wz.get("chip")
        if not chip or (self.profile.get() in p.SPECIAL and
                        (self.profile.get() != p.catalog.DYSON or chip != "dyson")):
            return self.wz_reset()
        if chip == "makita" and (self.profile.get() != p.MAKITA or self.controller_busy()
                                  or not self.obi_verified or self.obi_verified != self.wz.get("port")
                                  or self.selected_port() != self.obi_verified):
            return self.wz_reset()
        if not self.accepted.get():
            return
        if chip not in ("makita", "dyson") and not self._need_adapter():
            return
        self.wz_show(5)

    # ---- step 5: run ----
    def _wz_run(self):
        chip = self.wz["chip"]
        box = self._wz_box("Running…", AMBER)
        self.wz_log = ScrolledText(self.wz_body, height=12, wrap="word")
        self.wz_log.pack(fill="both", expand=True)
        self.wz_log.insert("end", "Started %s\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
        self.wz_running = True
        self.wz_back.config(state="disabled")
        target, demo_keys = (None, None) if chip in ("makita", "dyson") else self._wz_target()
        keys = demo_keys or self.wz.get("keys") or {}
        port = self.wz.get("port")
        if chip == "makita":
            self.board_busy = True

        def worker():
            try:
                if chip == "dyson":
                    files = dy.save_job(self.wz["dy_before"], self.wz["dy_src"], serial=self.wz.get("serial") or "")
                    r = {"log": ["Saved backup (unchanged read): " + files[0],
                                 "Saved patched EEPROM-only HEX: " + files[1],
                                 "Changed bytes: " + ", ".join("0x%02X %02X->%02X" % c for c in dy.changed(
                                     self.wz["dy_before"], dy.patch(self.wz["dy_before"]))),
                                 "Nothing was sent to the pack. Write the patched file with the PICkit, then verify."],
                         "source": dy.SOURCE, "done": False, "files": list(files)}
                elif chip == "makita":
                    r = obi.clear_errors(port, True)
                    r = {"log": r["log"], "source": r["source"], "done": bool(r.get("ok", r.get("unlocked")))}
                else:
                    r = svc.run_cell_service(target, chip, keys)
            except Exception as exc:  # noqa: BLE001
                r = {"log": ["Not done. " + str(exc)], "source": "", "done": False, "error": True}

            def finish():
                self.wz_running = False
                if chip == "makita":
                    self.board_busy = False
                    self.clear_obi_connection()
                self.wz["report"] = r
                self.wz["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
                if getattr(self, "auto_job", None) is not None and self.auto_job.get():
                    if not self.job_dir and self.wz.get("serial"):
                        from diagnose_ui import jobs_root, job_name
                        self.job_dir = jobs_root() / job_name({"SerialNumber": self.wz["serial"]})
                    saved = self.save_job_file("service", self.wz_text()) if self.job_dir else None
                    if saved:
                        self.wz["saved_job"] = str(saved)
                        self.refresh_recent()
                if r.get("done") and chip not in ("makita", "dyson"):
                    self.update_lock_chip("SEALED")
                    self.set_chip("pf", "PF: clear", "good")
                    if self.wz.get("save_key") and self.wz.get("typed_unseal") and not demo_keys:
                        self.wz["saved_to"] = self._save_key(chip, self.wz["typed_unseal"], self.wz.get("typed_full", ""),
                                                             self.wz.get("serial") or "", note="saved after cell service")
                self.wz_show(6)
            self._post(finish)
        threading.Thread(target=worker, daemon=True).start()

    # ---- step 6: verify & report ----
    def _wz_report(self):
        if self.wz["chip"] == "dyson":
            return self._wz_dyson_report()
        r = self.wz.get("report") or {}
        done = r.get("done")
        box = self._wz_box("DONE: gauge reports clean" + (" and sealed" if self.wz["chip"] != "makita" else "")
                           if done else "NOT finished", GOOD if done else BAD)
        text = ScrolledText(self.wz_body, height=11, wrap="word")
        text.pack(fill="both", expand=True)
        text.insert("end", self.wz_text())
        text.config(state="disabled")
        if done:
            self._wz_line(box, "Now bench-test the pack: charge, discharge under load and watch the temperature.")
        else:
            self._wz_line(box, "Nothing more was written after the step that failed. Read the log, fix the cause and "
                               "start over. If the pack was left unsealed, use Seal below.", BAD)
        row = tk.Frame(box, bg="white")
        row.pack(anchor="w", pady=4)
        ttk.Button(row, text="Save report…", command=self.wz_save).pack(side="left")
        if not done and self.wz["chip"] not in ("makita",) and core.SVC[self.wz["chip"]].get("auth") != "hmac":
            ttk.Button(row, text="Seal now…", command=self.wz_seal).pack(side="left", padx=4)
        self._wz_ready(True)
        self.wz_next.config(text="Finished: back to Home")

    def wz_text(self):
        r = self.wz.get("report") or {}
        chip = self.wz.get("chip")
        name = ("Makita LXT" if chip == "makita" else "Dyson V6/V7/V8 (PIC16LF1847, PICkit EEPROM)" if chip == "dyson"
                else core.SVC[chip]["name"])
        lines = ["Shubietah Battery BMS Analyzer: cell replacement service report",
                 "Gauge: %s   Controller profile: %s" % (name, self.profile.get()),
                 "Serial: %s   Finished: %s" % (self.wz.get("serial") or "not read", self.wz.get("finished", "")),
                 "", "ORIGINAL DATA", self.wz.get("original", "not saved"),
                 ("Data-flash backup: " + self.wz["df_backup"]) if self.wz.get("df_backup") else "Data-flash backup: not taken",
                 "", "BEFORE (pre-checks)", self.wz.get("pre", "not run"), "", "SERVICE LOG"] + list(r.get("log", []))
        if chip == "dyson":
            lines += ["", "VERIFY (re-read after the PICkit write)"] + (self.wz.get("dy_verify") or ["not done yet"])
        lines += ["", "Result: " + ("DONE" if r.get("done") else "NOT finished"), "Source: " + r.get("source", "")]
        if self.wz.get("saved_to"):
            lines.append("Key saved to " + self.wz["saved_to"])
        if self.wz.get("saved_job"):
            lines.append("Report saved to " + self.wz["saved_job"])
        return "\n".join(lines) + "\n"

    # ---- Dyson V6/V7/V8: file-based steps ----
    def _wz_dyson_checks(self, box):
        self._wz_line(box, "PICkit and files only: no app adapter is used for Dyson.", AMBER)
        self._wz_line(box, "1. Measure every cell group with a meter (6 groups) and type the voltages, e.g. "
                           "3.91 3.90 3.92 3.91 3.89 3.90")
        cells = ttk.Entry(box, width=50)
        cells.insert(0, self.wz.get("dy_cells_text", ""))
        cells.pack(anchor="w", pady=2)
        self._wz_line(box, "2. Pack serial number from its label (optional; you will type it to confirm)")
        serial = ttk.Entry(box, width=24)
        serial.insert(0, self.wz.get("serial") or "")
        serial.pack(anchor="w", pady=2)
        self._wz_line(box, "3. Read the EEPROM with the PICkit's own software (target power off, Program Memory "
                           "unticked, EEPROM ticked), export the HEX and import it here.")
        out = tk.Frame(box, bg="white")

        def update(*_):
            for child in out.winfo_children():
                child.destroy()
            self.wz["serial"] = serial.get().strip() or None
            self.wz["dy_cells_text"] = cells.get().strip()
            try:
                cok, ctext = dy.cells_verdict(dy.parse_cells(cells.get()))
            except ValueError:
                cok, ctext = False, "cell voltages: numbers only"
            rows = [(cok, "Cells: " + ctext)]
            c = self.wz.get("dy_check")
            if c is None:
                rows.append((None, "EEPROM read: not opened yet"))
            else:
                rows.append((c["ok"] and not c["cleared"], "EEPROM read %s: %s" % (self.wz["dy_src"], c["why"])))
                if c["cleared"]:
                    rows.append((False, "The lockout bytes are already cleared, so the lock comes from something "
                                        "else: check the cells, the fuse and the ISL94208."))
            for ok, text in rows:
                mark, color = ("✔", GOOD) if ok else ("✖", BAD) if ok is False else ("?", AMBER)
                tk.Label(out, text="%s  %s" % (mark, text), bg="white", fg=color, anchor="w", justify="left",
                         wraplength=800).pack(fill="x")
            self.wz["pre"] = "\n".join("%s %s" % ("OK" if ok else "FAIL" if ok is False else "?", t) for ok, t in rows)
            ready = all(ok for ok, _ in rows)
            self._wz_ready(ready, "" if ready else "Fix the failed check first")

        def open_read():
            path = filedialog.askopenfilename(title="PICkit EEPROM read", filetypes=[
                ("PICkit / IPE export", "*.hex *.txt *.bin"), ("All files", "*.*")])
            if not path:
                return
            try:
                data = dy.load_eeprom(path)
            except (OSError, dy.EepromError) as exc:
                return messagebox.showerror("EEPROM read", str(exc))
            self.wz.update(dy_before=data, dy_src=path, dy_check=dy.check(data))
            update()
        ttk.Button(box, text="Import PICkit EEPROM file…", command=open_read).pack(anchor="w", pady=4)
        out.pack(fill="x")
        cells.bind("<KeyRelease>", update)
        serial.bind("<KeyRelease>", update)
        update()

    def _wz_dyson_report(self):
        r = self.wz.get("report") or {}
        done = r.get("done")
        box = self._wz_box("DONE: re-read verified" if done else "Files ready: write with the PICkit, then verify",
                           GOOD if done else AMBER)
        if not done:
            for line in ("1. Keep the PICkit on the ICSP pads, target power off, board awake on its own cells.",
                         "2. PICkit 3 app: untick Program Memory, keep EEPROM ticked, File > Import Hex, pick the "
                         "_lockclear_ file, Write. MPLAB IPE: Advanced mode, select only the EEPROM memory, then "
                         "Program. Program memory must not be written.",
                         "3. Read the EEPROM again, export it, and open that read here."):
                self._wz_line(box, line)
            if r.get("files"):
                self._wz_line(box, "Patched file: " + r["files"][1], SLATE)
        else:
            self._wz_line(box, "Disconnect the PICkit, reassemble, then bench-test: charge, discharge under load, "
                               "watch the temperature and the LED.")
        text = ScrolledText(self.wz_body, height=10, wrap="word")
        text.pack(fill="both", expand=True)
        text.insert("end", self.wz_text())
        text.config(state="disabled")
        row = tk.Frame(box, bg="white")
        row.pack(anchor="w", pady=4)
        ttk.Button(row, text="Open re-read and verify…", command=self._wz_dyson_verify).pack(side="left")
        ttk.Button(row, text="Save report…", command=self.wz_save).pack(side="left", padx=4)
        self._wz_ready(True)
        self.wz_next.config(text="Finished: back to Home")

    def _wz_dyson_verify(self):
        path = filedialog.askopenfilename(title="EEPROM re-read after the write", filetypes=[
            ("PICkit / IPE export", "*.hex *.txt *.bin"), ("All files", "*.*")])
        if not path:
            return
        try:
            after = dy.load_eeprom(path)
        except (OSError, dy.EepromError) as exc:
            return messagebox.showerror("EEPROM re-read", str(exc))
        ok, lines = dy.verify(self.wz["dy_before"], after)
        self.wz["dy_verify"] = ["Re-read: " + path] + lines
        rep = self.wz.setdefault("report", {"log": [], "source": dy.SOURCE})
        rep["done"] = ok
        self.wz["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
        self.wz_show(6)

    def wz_save(self):
        name = "service-%s-%s.txt" % (self.wz.get("serial") or "pack", time.strftime("%Y%m%d-%H%M"))
        path = filedialog.asksaveasfilename(defaultextension=".txt", initialfile=name)
        if path:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(self.wz_text())

    def wz_seal(self):
        chip = self.wz["chip"]
        if not self.adapter or not messagebox.askyesno("Seal", "Send the documented Seal command (0x%04X) to %s?"
                                                       % (core.SVC[chip]["seal"], core.SVC[chip]["name"])):
            return
        try:
            res = svc.run_action(self._wz_target()[0], chip, "seal", self.wz.get("keys"))
            mode = svc.read_security_mode(self._wz_target()[0], chip)["mode"]
            self.update_lock_chip(mode)
            messagebox.showinfo("Seal", "Seal %s. Gauge now %s." % ("confirmed" if res["confirmed"] else "NOT confirmed", mode))
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Seal", str(exc))
