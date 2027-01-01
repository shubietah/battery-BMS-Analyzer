#!/usr/bin/env python3
"""Shubietah BMS Workbench — standalone desktop app (Tkinter).

A local Windows/desktop tool for servicing battery packs you own or are authorised to service, modelled on
the layout of tools like NLBA but with NO scraped key database. It reuses the Firmware Studio command logic
(bms_core / bms_service) and adapter drivers.

    python3 bms_app.py

Safety rules (enforced in bms_core / bms_service): writes only to ManufacturerAccess (SMBus 0x00); documented
command values only; the key store starts empty and is the user's own; charge/discharge is monitor+log only.
"""
import csv
from tkinter.scrolledtext import ScrolledText
from pathlib import Path
import os
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bms_core as core
import connection_catalog as cc
from connection_ui import ConnectionUI
from pack_view import PackView
from profile_ui import ProfileUI
from eeprom_ui import EEPROMUI
from workbench_ui import Workbench
from nav_ui import SideNav
from ev_workshop import Workshop
from home_ui import HomeUI
from service_wizard import ServiceWizard
from diagnose_ui import DiagnoseUI
from dashboard_ui import DashboardUI
from sections_ui import SectionsUI, LibraryUpdatesMixin
from pack_state import PackState
import theme
import ui_kit as kit
import bms_obi as obi
import bms_dyson as dyson
import bms_profiles as profiles
import bms_diagnostics as diagnostics
import bms_service as svc
import bms_adapters as adapters
import bms_scpi as scpi
import bms_power as power
import bms_sbs as sbs
import sbs_search
import bms_pinout as pinout
import bms_tools as tools
import bms_script as scr
import bms_live as live
import bms_autocycle as autocyc
import hw_firmware as hwfw
import hw_adapters
from bms_keystore import KeyStore, default_path
import bms_keysfile as keysfile

VERSION_FILE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1])) / "VERSION"
APP = "battery-BMS-Analyzer v" + VERSION_FILE.read_text(encoding="ascii").strip()
# Workshop supports offline records and selected read-only pack protocols.
EV_WORKSHOP = os.environ.get("BMS_EV_WORKSHOP", "1") == "1"


class App(SectionsUI, LibraryUpdatesMixin, DashboardUI, ConnectionUI, HomeUI, ServiceWizard, DiagnoseUI, PackView, ProfileUI, EEPROMUI, Workbench):
    SAVE_INI = "keys.ini (editable text file)"
    SAVE_STORE = "encrypted key store"

    def __init__(self, root):
        self.root = root
        self.last_snapshot = None
        self.last_report = None
        self.pack_identity = {}
        self.adapter = None
        self.adapter_kind = tk.StringVar(value="sim" if os.environ.get("FWSTUDIO_BMS_FAKE") else "cp2112")
        self.chip = tk.StringVar(value="bq40z50")
        self.accepted = tk.BooleanVar(value=False)
        self.autosave = tk.BooleanVar(value=False)
        self.monitoring = False
        self.monitor_thread = None
        self.store = KeyStore()
        self.store_path = default_path()
        self._load_store_quiet()
        self.keys_path = keysfile.default_path()          # keys.ini next to the app: editable by hand, local only
        self.keys_entries, self.keys_errors = keysfile.load(self.keys_path)
        self.save_target = tk.StringVar(value=self.SAVE_INI)
        root.title(APP + "  —  " + diagnostics.COPYRIGHT)
        root.geometry("%dx%d" % (min(1090,root.winfo_screenwidth()-30),min(770,root.winfo_screenheight()-85)))
        self._theme()
        self._build()

    def _theme(self):
        theme.choose()
        theme.apply(self.root)
        theme.watch(self.root)
        theme.autowrap(self.root)
        c = theme.P
        self.header = header = kit.frame(self.root, bg=c["bg"], padx=14, pady=8)
        header.pack(fill="x")
        kit.icon(header, "battery", 18, c["green"]).pack(side="left")
        kit.label(header, "Shubietah BMS Analyzer", 13, "bold").pack(side="left", padx=(8, 0))
        # Keep one primary application entry. EV/smart-pack tools remain available
        # as an internal workflow from supported Smart BMS controller profiles.
        self.mode_buttons = []
        self.ev = None
        btn = ttk.Button(header, text="‹  BMS Analyzer", command=lambda: self.switch_mode(0))
        self.mode_buttons.append(btn)       # shown only while the EV workshop replaces the main window
        kit.label(header, "v" + APP.split(" v")[-1], 10, "bold", c["text2"]).pack(side="right", padx=(10, 0))
        ttk.Button(header, text="Help", style="Accent.TButton", command=self.open_help).pack(side="right", padx=(6, 0))
        self.legacy_tools = kit.frame(header, bg=c["bg"])
        self.legacy_tools.pack(side="right")
        kit.frame(self.root, bg=c["line"], height=1).pack(fill="x", padx=14)
        self.root.bind("<F1>", lambda _e: self.open_help())
        self.root.bind("<Configure>", self._narrow, add="+")

    def _narrow(self, event):
        """Responsive header: below 1100 px the header shortcuts and top-bar chips make room (pages keep them)."""
        if event.widget is not self.root or not hasattr(self, "chips"):
            return
        narrow = event.width < 1100
        if narrow != getattr(self, "_is_narrow", None):
            self._is_narrow = narrow
            if narrow:
                self.legacy_tools.pack_forget()
            else:
                self.legacy_tools.pack(side="right")

    # ---- shared top bar ----
    def _build(self):
        c = theme.P
        self.pack_state = PackState()
        self.manual_series = tk.IntVar(value=int(theme.load_settings().get("series", 0) or 0))
        self.topbar = kit.frame(self.root, bg=c["bg"], padx=14, pady=6)
        self.topbar.pack(fill="x")
        nav = self.nav = SideNav(self.root)
        self.main_nb = nav
        home = self.overview_group = nav.group("Overview")
        connect = self.connection_group = nav.group("Connection")
        info = nav.group("Diagnostics")
        ctl = self.service_group = nav.group("Battery service", "write")
        files = nav.group("Firmware")
        test = nav.group("Bench testing")
        ref = nav.group("Database")
        settings = nav.group("Settings")
        # Connection setup page holds the controller and device rows; the compact top bar keeps Connect everywhere.
        setup = self._connection_setup(connect)
        self._controller_bar(setup.battery_box)
        # Second row: connection status and Authorised on the left, status chips on the right, so nothing is squeezed.
        chipbox = self.chipbar = kit.frame(self.root, bg=c["bg"], padx=14)
        chipbox.pack(fill="x", after=self.topbar)
        inner = kit.frame(chipbox, bg=c["bg"])
        inner.pack(side="right")
        self._pack_chips(inner)
        left = kit.frame(chipbox, bg=c["bg"])
        left.pack(side="left")
        self.build_connection(self.topbar, setup.adapter_box, left)
        self._tab_dashboard(home)
        self._tab_home(home)
        # Pages that belong together share one menu entry, with small tabs inside the page.
        adapter = self._combo(connect, "Adapter & wiring")
        plugs = self.tool_tabs = self._combo(connect, "Connectors & pinouts")
        self._service_header(ctl)
        self._tab_wizard(ctl)
        lock = self._combo(ctl, "Lock & security")
        recovery = self.recovery_page = self._combo(ctl, "Reset & recovery")
        advanced = self._combo(ctl, "Advanced")
        charge = self._combo(test, "Charge / discharge")
        notes = self._combo(settings, "Help & about")
        # Pages are built in their original order (some read widgets made by earlier ones), then sorted per group.
        self._tab_diagnosis(info)
        self._tab_read(home)
        self._tab_cellscheck(info)
        self._tab_registers(info)
        self._profile_tab(info)
        from pack_link_ui import PackLinks, TITLE as pack_links_title
        self.pack_links = PackLinks(info, self)
        from service_ui import ServiceTools
        self.svc_tools = ServiceTools(recovery, self)
        from bench_ui import PackBench
        self.pack_bench = PackBench(test, self, history=self.svc_tools.history)
        self._tab_monitor(charge)
        self._tab_service(lock)
        self._tab_reset(recovery)
        self._tab_keys(lock)
        self._tab_selftest(adapter)
        self._tab_scpi(charge)
        self._tab_calibrate(ctl)
        self._tab_script(advanced)
        import fw_updates
        self.fw_updates = fw_updates.Updates()
        self._merge_catalog()
        self._firmware_studio(files)
        from protocol_ui import Studio
        self.studio = Studio(files, self)
        from library_ui import LibraryPage
        self.fw_library = LibraryPage(files)
        from contrib_ui import Contributions
        self.contrib = self.fw_library.contrib = Contributions(self)
        self._tab_library_updates(files)
        self._tab_recover(advanced)
        self._tab_eeprom(advanced)
        self._tab_measure(test)
        self._tab_dflash(advanced)
        self._tab_hwfw(files)
        self._tab_pinout(plugs)
        self._tab_chips(ref)
        self._tab_drivers(adapter)
        self._laptop_tab(plugs)
        from cp2112_recovery_ui import Cp2112RecoveryPage
        self.adapter_recovery = Cp2112RecoveryPage(connect, self)
        self._tab_preferences(settings)
        self._tab_help(notes)
        self._tab_about(notes)
        for inner, order in ((adapter, (self.driver_page, self.wire_page, self.selftest_page)),
                             (plugs, (self.laptop_page, self.pinout_page)),
                             (lock, (self.service_page, self.keys_page)),
                             (recovery, (self.reset_page, self.svc_tools)),
                             (advanced, (self.dflash_page, self.eeprom_page, self.recover_page, self.script_page)),
                             (charge, (self.scpi_page, self.monitor_page))):
            for pos, page in enumerate(order):
                inner.insert(pos, page)
            inner.select(order[0])
        for group, order in ((home, ("Battery overview", "Summary", "Home")),
                             (connect, ("Connection setup", "Adapter & wiring", "Connectors & pinouts", "Adapter recovery")),
                             (info, ("Diagnosis", "Cells", "Registers", "BMS profiles", pack_links_title)),
                             (ctl, ("Cell replacement", "Lock & security", "Reset & recovery", "Calibrate", "Advanced")),
                             (files, ("Firmware Studio", "Firmware library", "Library updates", "Protocol Studio", "Hardware firmware")),
                             (test, ("Charge / discharge", "Bench", "Pack bench tools")),
                             (ref, ("Chips",)),
                             (settings, ("Preferences", "Help & about"))):
            nav.reorder(group, order)
        for label, page in (("Wiring", self.wire_page), ("USB setup", self.driver_page)):
            ttk.Button(self.legacy_tools, text=label, command=lambda p=page: self.go(p)).pack(side="right",padx=2)
        from laptop_battery import open_reader
        ttk.Button(self.legacy_tools, text="Workshop", command=self.open_catalog).pack(side="right", padx=2)
        ttk.Button(self.legacy_tools, text="Laptop battery", command=lambda: open_reader(self.root, notify=self._notify_found)).pack(side="right", padx=2)
        self.profile.trace_add("write", lambda *_: self.profile_changed())
        self.profile_changed()
        self.refresh_recent()
        home.select(self.dashboard_page)
        self.legacy_parts = [(w, w.pack_info()) for w in self.root.pack_slaves() if w is not self.header]
        self.pack_state.subscribe(lambda _s: self._service_states())
        self.pack_state.subscribe(self._mirror_chips)

    def _mirror_chips(self, state):
        """Top-bar chips follow the independent states (security and PF), never a lock guess."""
        sec, pf = state.get("security"), state.get("pf")
        if sec not in ("UNKNOWN", "NOT CONNECTED"):
            self.set_chip("lock", "Security: " + sec.title(), "good" if sec == "SEALED" else "warn")
        if pf in ("ACTIVE", "CLEAR"):
            self.set_chip("pf", "PF: " + pf.title(), "good" if pf == "CLEAR" else "warn")

    def switch_mode(self, index):
        if index:
            if self.adapter is not None or self.obi_verified or self.board_busy or self.monitoring or self._reader_active() or self.sc_running:
                return messagebox.showinfo("EV Workshop", "Stop pack tasks and disconnect the pack adapter first.")
            if self.ev is None:
                self.ev = Workshop(self.root)
            for widget, _ in self.legacy_parts:
                widget.pack_forget()
            self.legacy_tools.pack_forget()
            self.ev.pack(fill="both", expand=True)
        elif self.ev is not None:
            if self.ev.worker:
                return messagebox.showinfo("EV Workshop", "Cancel the read or wait for it to finish.")
            self.ev.pack_forget()
            for widget, options in self.legacy_parts:
                widget.pack(**options)
            self.legacy_tools.pack(side="right")
        for btn in self.mode_buttons:
            btn.configure(style="Accent.TButton")
            if index:
                btn.pack(side="left", padx=(12, 0))
            else:
                btn.pack_forget()


    def go(self, page):
        """Open any page by its frame, also one inside a combined page (used by Home and the header buttons)."""
        self.nav.reveal(page)

    def _combo(self, group, title):
        """One menu entry holding several pages as small tabs; returns the inner notebook the builders add to."""
        page = ttk.Frame(group, padding=(0, 4, 0, 0))
        page.combo = True
        group.add(page, text=title)
        inner = ttk.Notebook(page)
        inner.pack(fill="both", expand=True)
        return inner


    def _kind(self):
        return self._adapter_cb.get().split(" — ")[0]

    def connect(self):
        kind=self._kind()
        mode=cc.mode(self.profile.get(),kind)
        if self.controller_busy() or self.pending_close is not None:
            return messagebox.showinfo(APP, "Finish adapter operations first.")
        if self.adapter:
            return messagebox.showinfo(APP, "Disconnect the existing adapter first.")
        if mode in ('workflow','external'):
            return self.open_connection_workflow(kind)
        if mode not in ('native','simulation'):
            return messagebox.showinfo("Controller", "No native connection for this choice. See Chip guide.")
        self.clear_pack_chips()
        self.clear_profile()
        self.clear_faults()
        try:
            if kind in ('diy','usbiss') and not os.environ.get("FWSTUDIO_BMS_FAKE"):
                port=self.selected_port()
                if not port:
                    port=simpledialog.askstring(APP,"Select the confirmed adapter's serial port",
                        initialvalue=self._fw_port_name() or os.environ.get("FWSTUDIO_DIY_PORT" if kind=='diy' else "FWSTUDIO_USBISS_PORT",""))
                if not port:
                    return
                from hw_adapters import DiyBridgeAdapter, UsbIssAdapter
                self.adapter=(DiyBridgeAdapter if kind=='diy' else UsbIssAdapter)(port.strip())
            elif kind == "cp2112" and not os.environ.get("FWSTUDIO_BMS_FAKE"):
                selected = self.selected_port()
                usb_id = hw_adapters.parse_cp2112_id(selected) if selected else None
                self.adapter = hw_adapters.CP2112Adapter(usb_id)
            else:
                self.adapter = adapters.open_adapter(kind)
            info = self.adapter.probe()
            if kind=='diy' and not isinstance(self.adapter,adapters.SimAdapter):
                version=hwfw.parse_version("V "+info.get("detail",""))
                minimum=4 if self.profile.get() in profiles.OFFLINE else 3 if self.profile.get() in profiles.DIRECT else 1
                if not version or version['version']<minimum:
                    raise RuntimeError("Wrong or outdated SMBus bridge firmware. Required v%d+. See Adapter firmware." % minimum)
            self.adapter_detail = info.get("detail", info.get("adapter", ""))
            self.pack_state.connected(isinstance(self.adapter, adapters.SimAdapter))
            self.refresh_actions()
            self.session_buttons(True)
            self.status.config(text="simulated pack" if isinstance(self.adapter,adapters.SimAdapter) else "adapter connected", foreground="#15803d")
            self.connection_note.configure(text=info.get("detail",info.get("adapter",""))+" • pack identity unverified")
        except Exception as e:  # noqa: BLE001
            if self.adapter:
                self.adapter.close()
            self.adapter = None
            self.session_buttons(False)
            self.status.config(text="connection error", foreground="#b45309")
            messagebox.showerror(APP, "Could not open the adapter:\n%s" % e)

    def disconnect(self):
        if getattr(self,"wz_running",False) or getattr(self,"sc_running",False) or self.board_busy:
            return messagebox.showinfo(APP,"Finish the active service/script/adapter operation first.")
        if self.obi_verified or self._kind()=="obi":
            self.clear_obi_connection()
            self.clear_profile()
            self.wz_reset()
            return
        self.clear_pack_chips()
        self.clear_profile()
        if hasattr(self, "reset_txt"):
            self.clear_faults()
        self.reset_sample()
        self.stop_monitor()
        if getattr(self, "scpi_test", None):
            self.scpi_test.stop()
        if getattr(self, "wake", None):
            self.wake.stop()
        if self.adapter and self.reg_busy:
            self.pending_close = self.adapter
        elif self.adapter:
            try:
                self.adapter.close()
            except Exception:
                pass
        self.last_snapshot = None
        self.last_report = None
        self.adapter = None
        self.update_connection_options()
        self.refresh_actions()
        if self.profile.get() in profiles.SPECIAL or self.profile.get() in profiles.catalog.INDEX:
            self.show_record()
        self.status.config(text="not connected", foreground="#b45309")
        self.adapter_detail = ""
        self.pack_state.disconnected()

    def show_sample(self, rows):
        PackView.show_sample(self, rows)
        self.dashboard_update(rows)

    def _reader_active(self):
        return getattr(self,"reg_busy",False) or self.reg_cont.get()

    def _need_adapter(self, polling=False):
        if hasattr(self, "profile") and self.profile.get() in profiles.SPECIAL:
            return False
        if not polling and self._reader_active():
            messagebox.showinfo(APP,"Stop the battery reader before starting another operation.")
            return False
        if not self.adapter:
            messagebox.showwarning(APP, "Connect a physical adapter first.")
            return False
        return True

    # ---- About / disclaimer ----
    def _tab_about(self, nb):
        f = ttk.Frame(nb, padding=10)
        nb.add(f, text="About / notice")
        t = tk.Text(f, wrap="word", height=16)
        t.insert("1.0", APP + "  —  " + diagnostics.COPYRIGHT + "\n\n" + svc.DISCLAIMER)
        t.config(state="disabled")
        t.pack(fill="both", expand=True)
        ttk.Checkbutton(f, variable=self.accepted,
                        text="I am authorised to service this pack and I accept the above.").pack(anchor="w", pady=6)

    # ---- Balance ----
    def _tab_balance(self, nb):
        f = ttk.Frame(nb, padding=8)
        self.balance_page = f
        nb.add(f, text="Cells")
        ttk.Button(f, text="Read cell balance", command=self.do_balance).pack(anchor="w")
        self.balance_txt = tk.Text(f, wrap="word", height=14)
        self.balance_txt.pack(fill="both", expand=True, pady=6)

    def do_balance(self):
        if not self._need_adapter():
            return
        self.balance_txt.delete("1.0", "end")
        try:
            b = svc.read_balance(self.adapter)
        except NotImplementedError as e:
            self.balance_txt.insert("end", "Per-cell read not available on this adapter:\n%s\n" % e)
            return
        lines = ["Cells (mV): " + ", ".join(str(v) for v in b["cells"])]
        if b["delta"] is not None:
            lines += ["Min %d mV   Max %d mV   Delta %d mV" % (b["min"], b["max"], b["delta"]),
                      "Verdict: " + b["verdict"], "", b["bleed_note"]]
        else:
            lines.append("Verdict: " + b["verdict"])
        self.balance_txt.insert("end", "\n".join(lines))

    # ---- Service ----
    def _tab_service(self, nb):
        page = self.service_page = ttk.Frame(nb)
        nb.add(page, text="Service")
        self.legacy_service = f = ttk.Frame(page, padding=8)
        self.alt_service = ttk.Frame(page, padding=8)
        self.service_actions = ttk.Frame(self.alt_service)
        self.service_actions.pack(fill="x")
        self.alt_text = tk.Text(self.alt_service, wrap="word", state="disabled")
        self.alt_text.pack(fill="both", expand=True)
        row = ttk.Frame(f)
        row.pack(fill="x")
        ttk.Label(row, textvariable=self.profile).pack(side="left")
        ttk.Checkbutton(row, text="Other TI gauge (technician key)", variable=self.chip,
                        onvalue="tibqcustom", offvalue="bq40z50").pack(side="left", padx=10)
        ttk.Button(row, text="Load saved key", command=self.load_saved_key).pack(side="left", padx=4)

        keyf = ttk.LabelFrame(f, text="Keys (used this session only unless you save them)", padding=6)
        keyf.pack(fill="x", pady=6)
        ttk.Label(keyf, text="Unseal key (two 16-bit words, e.g. 0414 3672):").grid(row=0, column=0, sticky="w")
        self.e_unseal = ttk.Entry(keyf, width=24)
        self.e_unseal.grid(row=0, column=1, padx=4)
        ttk.Label(keyf, text="Full-access key:").grid(row=1, column=0, sticky="w")
        self.e_full = ttk.Entry(keyf, width=24)
        self.e_full.grid(row=1, column=1, padx=4)
        ttk.Label(keyf, text="Pack id (optional, for saving):").grid(row=2, column=0, sticky="w")
        self.e_packid = ttk.Entry(keyf, width=24)
        self.e_packid.grid(row=2, column=1, padx=4)
        self.e_packid.bind("<FocusOut>", self.autofill_key)
        ttk.Checkbutton(keyf, variable=self.autosave,
                        text="Auto-save a key here after it successfully unseals a pack (local only)"
                        ).grid(row=3, column=0, columnspan=2, sticky="w", pady=2)
        ttk.Label(keyf, text="Default keys exist only for the TI bq40z50 family. For any other pack, enter its own key.",
                  foreground="#6b7280").grid(row=4, column=0, columnspan=2, sticky="w")

        btns = ttk.Frame(f)
        btns.pack(fill="x", pady=4)
        for label, action in [("Unseal", "unseal"), ("Full access", "fullaccess"), ("Seal", "seal")]:
            ttk.Button(btns, text=label, command=lambda a=action: self.do_action(a)).pack(side="left", padx=2)
        ttk.Button(btns, text="Read lock status", command=self.do_lock).pack(side="left", padx=10)
        ttk.Button(btns, text="Cell replacement service…", command=self.open_wizard).pack(side="left", padx=2)
        manual_row=ttk.Frame(f)
        manual_row.pack(fill="x",pady=4)
        for label,action in (("Read service status","status"),("Clear PF after repair…","pfclear"),("Device reset…","reset")):
            ttk.Button(manual_row,text=label,command=lambda a=action:self.individual_service(a)).pack(side="left",padx=2)
        ttk.Label(f, text="Cell replacement service opens the step-by-step page: pre-checks, keys, confirm, run, report.",
                  foreground="#6b7280").pack(anchor="w")
        self.service_txt = tk.Text(f, wrap="word", height=12)
        self.service_txt.pack(fill="both", expand=True, pady=6)

    def _collect_keys(self):
        keys = {}
        if self.e_unseal.get().strip():
            keys["unseal"] = core.parse_key(self.e_unseal.get())
        if self.e_full.get().strip():
            keys["full"] = core.parse_key(self.e_full.get())
        return keys

    def do_action(self, action, out=None):
        if not self.allow_legacy_service():
            return
        if out is None:
            out = self.service_txt
        if not self.accepted.get():
            messagebox.showwarning(APP, "Tick 'Authorised for this pack' (top right) first. Untick it before the next pack.")
            return
        if not self._need_adapter():
            return
        if not messagebox.askyesno(APP, "Run '%s' on chip %s?\nWrites go only to ManufacturerAccess (0x00)."
                                   % (action, self.chip.get())):
            return
        try:
            keys = self._collect_keys()
            res = svc.run_action(self.adapter, self.chip.get(), action, keys)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(APP, str(e))
            return
        self.last_report = None
        out.delete("1.0", "end")
        out.insert("end", "\n".join(res["log"]))
        out.insert("end", "\n\nResult: %s (%s)\nSource: %s" %
                                ("CONFIRMED" if res["confirmed"] else "NOT confirmed", res["mode"], res["source"]))
        # opt-in auto-save after a confirmed unseal/service
        if res["confirmed"] and action in ("unseal", "service") and self.autosave.get() and self.e_unseal.get().strip():
            where = self._save_key(self.chip.get(), self.e_unseal.get().strip(), self.e_full.get().strip(),
                                   self.e_packid.get().strip(), note="autosaved after a successful unseal")
            out.insert("end", "\nKey auto-saved to %s." % where)

    def _lookup_key(self):
        """keys.ini first (the file you edit), then the encrypted store."""
        e = keysfile.find(self.keys_entries, self.chip.get(), self.e_packid.get().strip())
        return e or self.store.find(self.chip.get(), self.e_packid.get().strip())

    def autofill_key(self, *_):
        """Fill the key boxes from your keys file when the chip / pack id matches a row (never overwrites typing)."""
        if self.e_unseal.get().strip():
            return
        e = self._lookup_key()
        if e:
            self.e_unseal.insert(0, e.get("unseal", ""))
            if not self.e_full.get().strip():
                self.e_full.insert(0, e.get("full", ""))

    def _save_key(self, chip, unseal, full, pack_id, note=""):
        """Write the key where the owner chose. Returns a short description of where it went."""
        if self.save_target.get() == self.SAVE_INI:
            action = keysfile.upsert(self.keys_path, chip, unseal, full, pack_id)
            self.keys_entries, self.keys_errors = keysfile.load(self.keys_path)
            self._refresh_keys()
            return "%s (%s)" % (self.keys_path, action)
        self.store.add(chip, unseal, full, pack_id=pack_id, label="", note=note)
        self.save_store()
        self._refresh_keys()
        return "your encrypted key store"

    def load_saved_key(self):
        e = self._lookup_key()
        if not e:
            messagebox.showinfo(APP, "No saved key for this chip/pack in keys.ini or your key store.")
            return
        self.e_unseal.delete(0, "end")
        self.e_unseal.insert(0, e.get("unseal", ""))
        self.e_full.delete(0, "end")
        self.e_full.insert(0, e.get("full", ""))

    # ---- Monitor (charge/discharge logging, monitor only) ----
    def _tab_monitor(self, nb):
        f = ttk.Frame(nb, padding=8)
        self.monitor_page = f
        nb.add(f, text="Monitor / Log")
        lim = ttk.LabelFrame(f, text="Stop limits (the monitor logs and alerts — it never drives current)", padding=6)
        lim.pack(fill="x")
        self.lim = {}
        for i, (k, label, default) in enumerate([("vmax_mv", "Max voltage (mV)", "16800"),
                                                 ("vmin_mv", "Min voltage (mV)", "12000"),
                                                 ("tmax_c", "Max temp (C)", "45"),
                                                 ("imax_ma", "Max |current| (mA)", "8000")]):
            ttk.Label(lim, text=label).grid(row=i, column=0, sticky="w")
            e = ttk.Entry(lim, width=10)
            e.insert(0, default)
            e.grid(row=i, column=1, padx=4)
            self.lim[k] = e
        row = ttk.Frame(f)
        row.pack(fill="x", pady=4)
        ttk.Label(row, text="Interval (s):").pack(side="left")
        self.e_interval = ttk.Entry(row, width=6)
        self.e_interval.insert(0, "5")
        self.e_interval.pack(side="left", padx=4)
        ttk.Button(row, text="Start logging", command=self.start_monitor).pack(side="left", padx=2)
        ttk.Button(row, text="Stop", command=self.stop_monitor).pack(side="left", padx=2)
        self.monitor_txt = tk.Text(f, wrap="word", height=14)
        self.monitor_txt.pack(fill="both", expand=True, pady=6)

    def start_monitor(self):
        if not self._need_adapter() or self.monitoring:
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", title="Save monitor log",
                                            initialfile="bms_monitor_%s.csv" % time.strftime("%Y%m%d_%H%M%S"))
        if not path:
            return
        try:
            limits = {k: int(e.get()) for k, e in self.lim.items() if e.get().strip()}
            interval = max(1, int(self.e_interval.get()))
        except ValueError:
            messagebox.showerror(APP, "Limits and interval must be whole numbers.")
            return
        self.monitoring = True
        self.monitor_txt.insert("end", "Logging to %s (monitor only)\n" % path)
        self.monitor_thread = threading.Thread(target=self._monitor_loop, args=(path, limits, interval), daemon=True)
        self.monitor_thread.start()

    def _monitor_loop(self, path, limits, interval):
        with open(path, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["time", "voltage_mv", "current_ma", "temp_c", "rsoc", "alerts"])
            while self.monitoring:
                try:
                    volt = self.adapter.read_word(0x09)
                    cur = core.interpret(0x0A, self.adapter.read_word(0x0A))["value"]
                    temp = core.interpret(0x08, self.adapter.read_word(0x08))["value"]
                    rsoc = self.adapter.read_word(0x0D)
                    sample = {"voltage_mv": volt, "current_ma": cur, "temp_c": temp, "rsoc": rsoc}
                    alerts = core.check_limits(sample, limits)
                    w.writerow([time.strftime("%H:%M:%S"), volt, cur, temp, rsoc, "; ".join(alerts)])
                    fh.flush()
                    self._post(lambda s=sample, a=alerts: self._monitor_line(s, a))
                    if alerts:
                        self.monitoring = False
                        self._post(lambda a=alerts: messagebox.showwarning(APP, "Limit reached — stopping:\n" + "\n".join(a)))
                        break
                except Exception as e:  # noqa: BLE001
                    self._post(lambda err=e: self.monitor_txt.insert("end", "read error: %s\n" % err))
                time.sleep(interval)

    def _monitor_line(self, s, alerts):
        self.monitor_txt.insert("end", "%s  V=%s mV  I=%s mA  T=%s C  SOC=%s%%  %s\n" %
                                (time.strftime("%H:%M:%S"), s["voltage_mv"], s["current_ma"],
                                 s["temp_c"], s["rsoc"], " / ".join(alerts)))
        self.monitor_txt.see("end")

    def _post(self, fn):
        try:
            self.root.after(0, fn)
        except RuntimeError:
            pass

    def stop_monitor(self):
        self.monitoring = False

    # ---- SCPI charge/discharge (bench PSU + electronic load) ----
    def _tab_scpi(self, nb):
        f = ttk.Frame(nb, padding=8)
        self.scpi_page = f
        nb.add(f, text="Charge / Discharge")
        ttk.Label(f, text="Controlled charge (bench PSU) or discharge (electronic load) over SCPI, with hard "
                  "ceilings and stop limits. This drives bench gear only — it never overrides the pack's "
                  "protection and has no force path.", wraplength=800, foreground="#6b7280").pack(anchor="w")
        g = ttk.LabelFrame(f, text="Instrument", padding=6)
        g.pack(fill="x", pady=4)
        self.scpi_kind = tk.StringVar(value="fake")
        ttk.Label(g, text="Transport:").grid(row=0, column=0, sticky="w")
        ttk.Combobox(g, textvariable=self.scpi_kind, width=10, state="readonly",
                     values=["fake", "tcp", "serial", "esp32"]).grid(row=0, column=1, padx=4)
        ttk.Label(g, text="Target (host:port, port:baud, or the esp32 board's port):").grid(row=0, column=2, sticky="w")
        self.scpi_target = ttk.Entry(g, width=18)
        self.scpi_target.insert(0, "192.168.0.10:5025")
        self.scpi_target.grid(row=0, column=3, padx=4)
        self.scpi_mode = tk.StringVar(value="charge")
        ttk.Label(g, text="Mode:").grid(row=1, column=0, sticky="w")
        ttk.Combobox(g, textvariable=self.scpi_mode, width=10, state="readonly",
                     values=["charge", "discharge"]).grid(row=1, column=1, padx=4)
        self.scpi_fields = {}
        specs = [("set_a", "Set current (A)", "1.0"), ("i_ceil", "Current ceiling (A)", "2.0"),
                 ("v_ceil", "Voltage ceiling (V)", "16.8"), ("vmax", "Stop V max (mV)", "16800"),
                 ("tmax", "Stop temp (C)", "45"), ("interval", "Interval (s)", "5")]
        gg = ttk.LabelFrame(f, text="Limits (hard — a breach turns the output OFF)", padding=6)
        gg.pack(fill="x", pady=4)
        for i, (k, label, dv) in enumerate(specs):
            ttk.Label(gg, text=label).grid(row=i // 3, column=(i % 3) * 2, sticky="w")
            e = ttk.Entry(gg, width=10)
            e.insert(0, dv)
            e.grid(row=i // 3, column=(i % 3) * 2 + 1, padx=4, pady=2)
            self.scpi_fields[k] = e
        self._power_frame(f)
        wf = ttk.LabelFrame(f, text="Wake a sleeping pack (optional) — current-limited, uses the instrument above", padding=6)
        wf.pack(fill="x", pady=4)
        self.wk = {}
        for i, (k, label, dv) in enumerate([("cells", "Cells in series", "4"), ("ma", "Wake current (mA, max 500)", "100"),
                                            ("vpc", "Volts per cell", "3.7"), ("tmo", "Timeout (s)", "60")]):
            ttk.Label(wf, text=label).grid(row=0, column=i * 2, sticky="w")
            e = ttk.Entry(wf, width=7)
            e.insert(0, dv)
            e.grid(row=0, column=i * 2 + 1, padx=4)
            self.wk[k] = e
        self.wk_ramp = tk.BooleanVar(value=True)
        ttk.Checkbutton(wf, variable=self.wk_ramp, text="Step the voltage up from about 1.5 V below the target (recommended for deeply discharged packs)"
                        ).grid(row=4, column=0, columnspan=8, sticky="w")
        self.wk_hold = tk.BooleanVar(value=False)
        ttk.Checkbutton(wf, variable=self.wk_hold, text="Keep the supply on after the gauge answers (still limited)"
                        ).grid(row=1, column=0, columnspan=6, sticky="w")
        ttk.Label(wf, text="Wire the supply + to PACK+ and − to PACK− (common ground with the adapter). Connect the adapter "
                  "first and press Connect so the app can see the gauge answer. Never use on swollen, hot or ~0 V cells.",
                  wraplength=780, foreground="#92400e").grid(row=2, column=0, columnspan=8, sticky="w")
        ttk.Button(wf, text="Start wake", command=self.start_wake).grid(row=3, column=0, pady=3, sticky="w")
        sf = ttk.LabelFrame(f, text="Stop conditions (blank = off; any one turns the output OFF)", padding=6)
        sf.pack(fill="x", pady=4)
        self.stop_f = {}
        for i, (k, label, dv) in enumerate(live.STOP_FIELDS):
            ttk.Label(sf, text=label).grid(row=i // 3, column=(i % 3) * 2, sticky="w")
            e = ttk.Entry(sf, width=7)
            e.insert(0, dv)
            e.grid(row=i // 3, column=(i % 3) * 2 + 1, padx=4, pady=2)
            self.stop_f[k] = e
        row = ttk.Frame(f)
        row.pack(fill="x", pady=4)
        ttk.Button(row, text="Start test", command=self.start_scpi).pack(side="left", padx=2)
        ttk.Button(row, text="Stop (output off)", command=self.stop_scpi).pack(side="left", padx=2)
        self.live = live.Live()
        self.live_pause = tk.BooleanVar(value=False)
        ttk.Checkbutton(row, variable=self.live_pause, text="Pause graph", command=self._live_pause).pack(side="left", padx=10)
        ttk.Button(row, text="Clear graph", command=self._live_clear).pack(side="left", padx=2)
        ttk.Button(row, text="Reset min/max", command=self._live_reset).pack(side="left", padx=2)
        self.chart = tk.Canvas(f, height=190, bg="white", highlightthickness=1, highlightbackground="#d1d5db")
        self.chart.pack(fill="x", pady=4)
        self.readout_f = ttk.Frame(f)
        self.readout_f.pack(fill="x")
        self._draw_live()
        self.scpi_txt = tk.Text(f, wrap="word", height=8)
        self.scpi_txt.pack(fill="both", expand=True, pady=6)
        self.scpi_test = None

    def start_scpi(self):
        if self._reader_active():
            return messagebox.showinfo(APP,"Stop the battery reader first.")
        if not self.accepted.get():
            messagebox.showwarning(APP, "Tick 'Authorised for this pack' (top right) first. Untick it before the next pack.")
            return
        if self.scpi_test and self.scpi_test.running:
            return
        esp = self.scpi_kind.get() == "esp32"
        try:
            fld = {k: float(e.get()) for k, e in self.scpi_fields.items()}
            tr = None if esp else scpi.open_transport(self.scpi_kind.get(), self.scpi_target.get().strip())
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(APP, "Could not open the instrument:\n%s" % e)
            return
        limits = {"vmax_mv": int(fld["vmax"]), "tmax_c": fld["tmax"]}
        try:
            self.stops = live.parse_stops({k: e.get() for k, e in self.stop_f.items()})
        except ValueError as e:
            messagebox.showerror(APP, str(e))
            return
        self.scpi_t0 = time.time()
        self._live_clear()
        read_pack = None
        if self.adapter:
            def read_pack():
                d = {"voltage_mv": self.adapter.read_word(0x09),
                     "current_ma": core.interpret(0x0A, self.adapter.read_word(0x0A))["value"],
                     "temp_c": core.interpret(0x08, self.adapter.read_word(0x08))["value"]}
                try:
                    d["rsoc"] = self.adapter.read_word(0x0D)
                except Exception:  # noqa: BLE001
                    pass
                try:
                    d["cells_mv"] = list(adapters.read_cells(self.adapter))
                except Exception:  # noqa: BLE001
                    d["cells_mv"] = []
                return d
        if esp:
            if not self._power_confirm(self.scpi_mode.get(), fld):
                return
            try:
                inst = self._esp_instrument(self.scpi_mode.get(), fld)
            except Exception as e:  # noqa: BLE001
                return messagebox.showerror(APP, "Power board not ready:\n%s" % e)
        elif self.scpi_mode.get() == "charge":
            inst = scpi.Psu(tr, v_ceiling=fld["v_ceil"], i_ceiling=fld["i_ceil"])
        else:
            inst = scpi.Load(tr, i_ceiling=fld["i_ceil"])
        self.scpi_test = scpi.ChargeDischargeTest(inst, self.scpi_mode.get(), fld["set_a"], limits, read_pack)
        try:
            self.scpi_test.start()
            self.scpi_txt.insert("end", "%s started on %s\n" % (self.scpi_mode.get(), inst.idn()))
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(APP, str(e))
            return
        threading.Thread(target=self._scpi_loop, args=(int(fld["interval"]),), daemon=True).start()

    def _scpi_loop(self, interval):
        test = self.scpi_test
        while test and test.running:
            try:
                sample, alerts = test.step(core.check_limits)
                extra = live.stop_alerts(sample, test.mode, getattr(self, "stops", {}), time.time() - getattr(self, "scpi_t0", time.time()))
                if extra:
                    test.stop()
                    alerts = list(alerts) + extra
                self._post(lambda s=sample, a=alerts: self._scpi_line(s, a))
                if alerts:
                    self._post(lambda a=alerts: messagebox.showwarning(APP, "Stopped — limit reached:\n" + "\n".join(a)))
                    break
            except Exception as e:  # noqa: BLE001
                self._post(lambda err=e: self.scpi_txt.insert("end", "error: %s\n" % err))
                test.stop()
                break
            time.sleep(max(1, interval))

    def _live_pause(self):
        self.live.paused = self.live_pause.get()

    def _live_clear(self):
        self.live.clear()
        self._draw_live()

    def _live_reset(self):
        self.live.reset_minmax()
        self._draw_live()

    def _draw_live(self):
        c = self.chart
        c.delete("all")
        w = max(c.winfo_width(), 600)
        h = int(c.cget("height"))
        for i in range(1, 4):
            c.create_line(0, h * i / 4, w, h * i / 4, fill="#f3f4f6")
        for ser in self.live.series:
            pts = ser.pts
            if len(pts) < 2:
                continue
            t0, t1 = pts[0][0], pts[-1][0]
            lo, hi = min(p[1] for p in pts), max(p[1] for p in pts)
            span = (hi - lo) or 1.0       # each curve is scaled to its own range so all stay visible together
            xy = []
            for t, v in pts:
                xy += [8 + (w - 16) * (t - t0) / ((t1 - t0) or 1), h - 8 - (h - 16) * (v - lo) / span]
            c.create_line(*xy, fill=ser.color, width=2)
        for wd in self.readout_f.winfo_children():
            wd.destroy()
        for n, (name, mn, cur, mx, unit) in enumerate(self.live.readout()):
            tk.Label(self.readout_f, text="%s  min %s / now %s / max %s %s" % (name, mn, cur, mx, unit),
                     fg=self.live.series[n].color, font=("TkDefaultFont", 8)).grid(row=n // 2, column=n % 2, sticky="w", padx=8)

    def _scpi_line(self, s, alerts):
        self.live.add_sample(time.time() - getattr(self, "scpi_t0", time.time()), s)
        self._draw_live()
        self.scpi_txt.insert("end", "%s  inst %.3f V / %.3f A   pack %s mV  %s\n" %
                             (s.get("t", ""), s.get("inst_volts", 0), s.get("inst_amps", 0),
                              s.get("voltage_mv", "?"), " / ".join(alerts)))
        self.scpi_txt.see("end")

    def start_wake(self):
        if self.scpi_kind.get() == "esp32":
            return messagebox.showinfo(APP, "Wake needs a SCPI supply whose current the app can limit. The ESP32 power board only "
                                       "switches a charger, so use a current-limited bench supply or the pack's OEM charger to wake a pack.")
        if self._reader_active():
            return messagebox.showinfo(APP,"Stop the battery reader first.")
        if not self.accepted.get():
            return messagebox.showwarning(APP, "Tick 'Authorised for this pack' (top right) first. Untick it before the next pack.")
        if not self.adapter:
            return messagebox.showwarning(APP, "Connect the SMBus adapter first, so the app can see the gauge wake up.")
        if self.scpi_test and self.scpi_test.running:
            return messagebox.showinfo(APP, "Stop the running charge/discharge test first.")
        try:
            fld = {k: float(e.get()) for k, e in self.scpi_fields.items()}
            tr = scpi.open_transport(self.scpi_kind.get(), self.scpi_target.get().strip())
            psu = scpi.Psu(tr, v_ceiling=fld["v_ceil"], i_ceiling=min(fld["i_ceil"], scpi.WAKE_MAX_A))
            ad = self.adapter
            self.wake = scpi.WakeAssist(psu, int(float(self.wk["cells"].get())), wake_a=float(self.wk["ma"].get()) / 1000.0,
                                        v_per_cell=float(self.wk["vpc"].get()), timeout_s=float(self.wk["tmo"].get()),
                                        tmax_c=fld["tmax"], hold=self.wk_hold.get(), ramp=self.wk_ramp.get(),
                                        probe=lambda: ad.read_word(0x09),
                                        read_temp=lambda: core.interpret(0x08, ad.read_word(0x08))["value"])
            self.wake.start()
        except Exception as e:  # noqa: BLE001
            return messagebox.showerror(APP, "Wake not started:\n%s" % e)
        self.scpi_txt.insert("end", "wake: %.2f V, %.0f mA limit, timeout %s s\n" %
                             (self.wake.volts, self.wake.wake_a * 1000, self.wk["tmo"].get()))
        threading.Thread(target=self._wake_loop, daemon=True).start()

    def _wake_loop(self):
        w = self.wake
        while w and w.state in ("waiting", "awake"):
            st, msg = w.step()
            self._post(lambda st=st, msg=msg: (self.scpi_txt.insert("end", "wake: %s — %s\n" % (st, msg)), self.scpi_txt.see("end")))
            if st in ("stopped", "awake"):
                break
            time.sleep(1)

    def stop_scpi(self):
        if getattr(self, "wake", None):
            self.wake.stop()
        if self.scpi_test:
            self.scpi_test.stop()
        self.scpi_txt.insert("end", "stopped (output off)\n")

    # ---- ESP32 power board (Transport = esp32): relay to a CC/CV charger + switched / constant-current load ----
    def _power_frame(self, f):
        pf = ttk.LabelFrame(f, text="ESP32 power board (Transport = esp32, Target = its serial port)", padding=6)
        pf.pack(fill="x", pady=4)
        self.pw_f = {}
        for i, (k, label, dv) in enumerate([("vmin", "Pack minimum (mV)", "12000"), ("wd", "Board watchdog (s)", "2")]):
            ttk.Label(pf, text=label).grid(row=0, column=i * 2, sticky="w")
            e = ttk.Entry(pf, width=8)
            e.insert(0, dv)
            e.grid(row=0, column=i * 2 + 1, padx=4)
            self.pw_f[k] = e
        self.pw_load = tk.StringVar(value="resistor")
        ttk.Label(pf, text="Load:").grid(row=0, column=4, sticky="w")
        ttk.Combobox(pf, textvariable=self.pw_load, width=16, state="readonly",
                     values=["resistor", "constant current"]).grid(row=0, column=5, padx=4)
        ttk.Button(pf, text="Check board", command=self.power_check).grid(row=0, column=6, padx=2)
        ttk.Button(pf, text="Clear trip", command=self.power_clear).grid(row=0, column=7, padx=2)
        ttk.Label(pf, text="The board connects your current-limited CC/CV charger through a relay and switches a discharge load. "
                  "Set the charger's current and voltage on the charger itself, at or below the ceilings above; the board "
                  "cannot raise a current. It trips on its own (current, voltage, temperature, lost link) and stays off until "
                  "Clear trip. The voltage ceiling is the board's maximum and the pack minimum is its discharge floor. "
                  "Wiring and safe first tests: docs/ESP32-POWER.md.", wraplength=780, foreground="#92400e"
                  ).grid(row=1, column=0, columnspan=8, sticky="w")
        self.pboard = None
        self.pboard_port = None

    def _power_board(self):
        port = self.scpi_target.get().strip()
        if self.pboard and self.pboard_port == port:
            return self.pboard
        if self.pboard:
            self.pboard.close()
            self.pboard = None
        self.pboard = power.open_board(port)
        self.pboard_port = port
        return self.pboard

    def _esp_instrument(self, mode, fld):
        pw = {k: float(e.get()) for k, e in self.pw_f.items()}
        board = self._power_board()
        wd = int(round(pw["wd"] * 1000))
        if mode == "charge":
            return power.EspCharger(board, fld["v_ceil"], fld["i_ceil"], int(pw["vmin"]), tmax_c=fld["tmax"], wd_ms=wd)
        return power.EspLoad(board, fld["i_ceil"], int(pw["vmin"]), int(round(fld["v_ceil"] * 1000)), tmax_c=fld["tmax"],
                             wd_ms=wd, cc=self.pw_load.get() == "constant current",
                             load_fs_ma=board.info().get("load_fs", 5000))

    def _power_confirm(self, mode, fld):
        if mode == "charge":
            what = ("Your CC/CV charger is set on its own knobs to at most %.2f A and a CV voltage at or below %.2f V, "
                    "measured at its output" % (fld["set_a"], fld["v_ceil"]))
        elif self.pw_load.get() == "constant current":
            what = "The constant-current stage is fitted, with its heatsink and fan"
        else:
            what = ("The load resistor is sized so that pack voltage / resistance stays below %.2f A, on a heatsink"
                    % fld["i_ceil"])
        return messagebox.askyesno(APP, "%s through the ESP32 power board?\n\n- %s.\n- Fuses are fitted in PACK+, the charger "
                                   "lead and the load lead.\n- The pack NTC is taped to the cells and the load NTC is on the heatsink.\n"
                                   "- You stay with the pack and stop on heat or swelling.\n\nContinue?" % (mode.capitalize(), what))

    def power_check(self):
        if self.scpi_kind.get() != "esp32":
            return messagebox.showinfo(APP, "Set Transport to esp32 and Target to the power board's serial port first.")
        try:
            b = self._power_board()
            v, info, st = b.identify(), b.info(), b.status()
        except Exception as e:  # noqa: BLE001
            return messagebox.showerror(APP, "Power board not answering:\n%s" % e)
        t = lambda x: "n/a" if x is None else "%.1f C" % x
        n = lambda x: "n/a" if x is None else x
        self.scpi_txt.insert("end", "power board %s v%d: shunt %d mOhm, max %d mV / %d mA, CC full scale %d mA\n"
                             % (v["board"], v["version"], info.get("shunt_mohm", 0), info.get("vmax_abs", 0),
                                info.get("imax_abs", 0), info.get("load_fs", 0)))
        self.scpi_txt.insert("end", "  state %s, pack %s mV, %s mA, pack NTC %s, load NTC %s%s\n"
                             % (st["state"], n(st["mv"]), n(st["ma"]), t(st["t_pack_c"]), t(st["t_load_c"]),
                                (", tripped: " + power.trip_text(st["reason"])) if st["reason"] else ""))
        self.scpi_txt.see("end")

    def power_clear(self):
        if self.scpi_test and self.scpi_test.running:
            return messagebox.showinfo(APP, "Stop the running test first.")
        if not self.pboard:
            return messagebox.showinfo(APP, "Press Check board first.")
        try:
            self.pboard.clear()
            self.scpi_txt.insert("end", "power board trip cleared (outputs stay off until the next start)\n")
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(APP, str(e))

    # ---- Recover ----
    def _tab_recover(self, nb):
        f = ttk.Frame(nb, padding=8)
        self.recover_page = f
        nb.add(f, text="Recover")
        ttk.Label(f, text="Load 3+ reads (binary dumps) of the SAME chip. Every byte is taken by majority vote; "
                  "bytes with no majority stay uncertain. Loaded files are never changed.",
                  wraplength=800, foreground="#6b7280").pack(anchor="w")
        ttk.Button(f, text="Load reads and vote…", command=self.do_recover).pack(anchor="w", pady=4)
        self.recover_txt = tk.Text(f, wrap="none", height=18)
        self.recover_txt.pack(fill="both", expand=True, pady=6)

    def do_recover(self):
        paths = filedialog.askopenfilenames(title="Choose 3+ reads of the same chip")
        if not paths:
            return
        reads = []
        for p in paths:
            try:
                with open(p, "rb") as fh:
                    reads.append({"name": os.path.basename(p), "data": fh.read()})
            except OSError as e:
                reads.append({"name": os.path.basename(p), "data": None, "err": str(e)})
        out = svc.run_recover(reads)
        self.recover_txt.delete("1.0", "end")
        self.recover_txt.insert("end", out["report"])
        if out["vote"].get("out") and messagebox.askyesno(APP, "Save the vote result to a file?"):
            dst = filedialog.asksaveasfilename(defaultextension=".bin", initialfile="recover_vote.bin")
            if dst:
                with open(dst, "wb") as fh:
                    fh.write(out["vote"]["out"])

    # ---- Hardware firmware (flash OUR bridge firmware onto the adapter board) ----
    def _tab_hwfw(self, nb):
        self.hwfw_page = f = ttk.Frame(nb, padding=8)
        nb.add(f, text="Hardware firmware")
        ttk.Label(f, text="Adapter firmware only. Detach the pack and close all serial tools. Selecting another firmware "
                  "replaces the current adapter function. CP2112 and EV2400 use their vendor tools.", wraplength=790).pack(anchor="w")
        options = ttk.Frame(f)
        options.pack(fill="x", pady=2)
        self.fw_target = tk.StringVar(value="SMBus bridge")
        ttk.Combobox(options, textvariable=self.fw_target, state="readonly", width=26,
                     values=["SMBus bridge", "Makita OBI", "ESP32 power board"]).pack(side="left")
        self.old_nano = tk.BooleanVar(value=False)
        ttk.Checkbutton(options, text="Legacy Nano bootloader (57600)", variable=self.old_nano).pack(side="left")
        self.fw_board = tk.StringVar(value="uno")
        self.fw_port = tk.StringVar()
        row = ttk.Frame(f)
        row.pack(fill="x", pady=6)
        ttk.Label(row, text="Board:").pack(side="left")
        ttk.Combobox(row, textvariable=self.fw_board, width=10, state="readonly",
                     values=list(hwfw.ADAPTER_BOARDS)).pack(side="left", padx=4)
        ttk.Label(row, text="Port:").pack(side="left")
        self.fw_port_cb = ttk.Combobox(row, textvariable=self.fw_port, width=34)
        self.fw_port_cb.pack(side="left", padx=4)
        ttk.Button(row, text="Detect", command=self.fw_detect).pack(side="left", padx=2)
        self.fw_info = ttk.Label(f, text="", foreground="#374151")
        self.fw_info.pack(anchor="w")
        row2 = ttk.Frame(f)
        row2.pack(fill="x", pady=6)
        ttk.Button(row2, text="Read installed version", command=self.fw_read).pack(side="left", padx=2)
        ttk.Button(row2, text="Flash bundled firmware…", command=self.fw_flash).pack(side="left", padx=2)
        ttk.Button(row2, text="SWD programmers…", command=self.swd_programmer_setup).pack(side="left", padx=2)
        if not (getattr(sys,"frozen",False) and os.name=="nt"):
            ttk.Button(row2, text="Fetch esptool (pip)", command=self.fw_fetch_esptool).pack(side="left", padx=2)
        self.fw_txt = tk.Text(f, wrap="word", height=14)
        self.fw_txt.pack(fill="both", expand=True, pady=4)
        self._fw_ports = []
        try:
            self.fw_man = hwfw.load_manifest()
            have = ", ".join("%s v%d" % (k, v["version"]) for k, v in self.fw_man["boards"].items()) or "none"
            self.fw_info.config(text="SMBus bridge: " + have + "    •    Makita OBI: Uno / Nano 328P and ESP32-C3 (web release v1.1.0)")
        except Exception as e:  # noqa: BLE001
            self.fw_man = None
            self.fw_info.config(text="No bundled firmware manifest found (%s)" % e)

    def _fw_log(self, line):
        self.fw_txt.insert("end", line + "\n")
        self.fw_txt.see("end")

    def fw_detect(self):
        ports, why = hwfw.list_ports()
        self._fw_ports = ports
        if why:
            self._fw_log(why)
            return
        self.fw_port_cb["values"] = ["%s — %s %s" % (p["port"], p["desc"], p["note"]) for p in ports]
        if not ports:
            self._fw_log("No serial ports found. Plug in the board and click Detect.")
            return
        for p in ports:
            self._fw_log("%s  %s  %s" % (p["port"], p["desc"], ("-> looks like " + p["note"]) if p["note"] else ""))
        guess = next((p for p in ports if p["board"]), ports[0])
        self.fw_port.set(guess["port"])
        self._fw_log("Confirm the board manually. USB IDs can be shared by different boards.")

    def _fw_port_name(self):
        return self.fw_port.get().split(" — ")[0].strip()

    def fw_read(self):
        if self.board_busy or self.adapter or self.obi_verified:
            return messagebox.showinfo(APP, "Disconnect the top adapter and wait for other operations.")
        port = self._fw_port_name()
        if not port:
            return messagebox.showinfo(APP, "Choose or detect a port first.")
        try:
            if self.fw_target.get() == "Makita OBI":
                return self._fw_log("ArduinoOBI firmware " + obi.read(port, version_only=True))
            v = hwfw.read_version(port)
        except Exception as e:  # noqa: BLE001
            return self._fw_log("could not talk to %s: %s" % (port, e))
        if not v:
            return self._fw_log("No bridge response. Check port, firmware selection and board.")
        bundled = (self.fw_man or {}).get("boards", {}).get(v["board"] or self.fw_board.get(), {}).get("version")
        st = hwfw.update_state(v["version"], bundled) if bundled else "unknown"
        self._fw_log("Installed: %s firmware v%d (%s). %s" % (v.get("firmware", "bridge"), v["version"], v["board"] or "board not reported",
                     {"update": "A newer bundled version (v%s) is available — flash to update." % bundled,
                      "up_to_date": "Up to date.", "newer": "Newer than this app's bundled firmware.",
                      "unknown": ""}[st]))

    def fw_flash(self):
        board, port = self.fw_board.get(), self._fw_port_name()
        target = self.fw_target.get()
        if target == "ESP32 power board":
            board = "esp32c3_power"           # its own image; the board is an ESP32-C3
        if self.adapter or self.obi_verified or self.board_busy or self.sc_running:
            return messagebox.showinfo(APP, "Stop scripts and disconnect the top adapter first.")
        ports, reason = hwfw.list_ports()
        if not port or not any(item["port"] == port for item in ports):
            return messagebox.showwarning(APP, reason or "Detect and select a connected serial port.")
        if target != "Makita OBI" and board not in (self.fw_man or {}).get("boards", {}):
            return messagebox.showwarning(APP, "No %s image for this board in this build." % target)
        if board == "esp32c3" and target == "SMBus bridge":
            if not messagebox.askyesno(APP, "Experimental ESP32-C3 bridge for 4 MB flash and native USB CDC. "
                                       "Confirm the exact chip, flash size and native USB port. "
                                       "The merged image replaces the bootloader and partition table. Continue?"):
                return
        if board == "esp32c3_power":
            if not messagebox.askyesno(APP, "Power board image for an ESP32-C3 with 4 MB flash and native USB. Disconnect the "
                                       "charger, the load and the pack from the board first. The merged image replaces the "
                                       "bootloader and partition table. Continue?"):
                return
        baud = 57600 if board == "uno" and self.old_nano.get() else None
        if (self.profile.get() == profiles.MAKITA) != (target == "Makita OBI"):
            if not messagebox.askyesno(APP, "Firmware and selected controller use different protocols. "
                                       "Only continue if preparing an adapter for another pack. Proceed?"):
                return
        if not messagebox.askyesno(APP, "Replace adapter firmware with %s on %s, %s?\n"
                                   "Confirm exact board and bootloader, pack disconnected and all other tools closed. "
                                   "Existing adapter firmware will be overwritten." % (target, hwfw.BOARD_NAMES[board], port)):
            return
        self.board_busy = True
        self._fw_log("Updating %s on %s with %s…" % (board, port, target))
        def work():
            def output(line):
                self._post(lambda: self._fw_log(line))
            try:
                if target == "Makita OBI":
                    msg = obi.update(board, port, True, on_line=output, baud=baud)
                else:
                    result = hwfw.flash_and_verify(self.fw_man, board, port, True, on_line=output, baud=baud)
                    msg = ("Firmware verified v%d" % result["want"] if result["verified"] else
                           "Firmware update unverified. Check the log and re-read the installed version.")
            except Exception as exc:
                msg = "Update incomplete or unverified. " + str(exc)
            def finish():
                self.board_busy = False
                self._fw_log(msg)
            self._post(finish)
        threading.Thread(target=work, daemon=True).start()

    def fw_fetch_esptool(self):
        if getattr(sys, "frozen", False):
            return self._fw_log("Install esptool externally and add esptool to PATH, then reopen the app.")
        if not messagebox.askyesno(APP, "Download esptool from PyPI with pip (needs internet)?"):
            return
        ok_, log = hwfw.fetch_esptool()
        self._fw_log(("esptool installed." if ok_ else "esptool install failed:") + "\n" + log[-500:])

    # ---- Keys (keys.ini + optional encrypted store) ----
    def _tab_keys(self, nb):
        f = ttk.Frame(nb, padding=8)
        self.keys_page = f
        nb.add(f, text="Keys")
        ttk.Label(f, text="Your own keys only — stored on this computer, never uploaded, never shipped with the app. "
                  "Two places: keys.ini (a plain text file you can edit by hand) and an optional encrypted store "
                  "protected by a master password. Both start empty.", wraplength=800, foreground="#6b7280").pack(anchor="w")
        self.keys_path_lbl = ttk.Label(f, text="", foreground="#374151")
        self.keys_path_lbl.pack(anchor="w")
        self.keys_err_lbl = ttk.Label(f, text="", foreground="#b91c1c", wraplength=800)
        self.keys_err_lbl.pack(anchor="w")
        top = ttk.Frame(f)
        top.pack(fill="x", pady=2)
        ttk.Button(top, text="Open keys file", command=self.open_keys_file).pack(side="left", padx=2)
        ttk.Button(top, text="Reload", command=self.reload_keys).pack(side="left", padx=2)
        ttk.Button(top, text="Choose file…", command=self.choose_keys_file).pack(side="left", padx=2)
        ttk.Label(top, text="   Save keys to:").pack(side="left")
        ttk.Combobox(top, textvariable=self.save_target, width=30, state="readonly",
                     values=[self.SAVE_INI, self.SAVE_STORE]).pack(side="left", padx=4)
        cols = ("source", "chip", "pack_id", "unseal", "full")
        self.keys_tv = ttk.Treeview(f, columns=cols, show="headings", height=9)
        for c, w in zip(cols, (140, 110, 130, 120, 120)):
            self.keys_tv.heading(c, text=c.title())
            self.keys_tv.column(c, width=w, anchor="w")
        self.keys_tv.pack(fill="both", expand=True, pady=6)
        row = ttk.Frame(f)
        row.pack(fill="x")
        ttk.Button(row, text="Save current Service keys", command=self.save_current_key).pack(side="left", padx=2)
        ttk.Button(row, text="Remove selected", command=self.remove_key).pack(side="left", padx=2)
        ttk.Button(row, text="Set / change master password", command=self.set_master).pack(side="left", padx=2)
        ttk.Button(row, text="Clear encrypted store", command=self.clear_store).pack(side="left", padx=2)
        self._refresh_keys()

    def _refresh_keys(self):
        self.keys_path_lbl.config(text="keys.ini: %s%s    |    encrypted store: %s" % (
            self.keys_path, "" if os.path.exists(self.keys_path) else " (not created yet)", self.store_path))
        self.keys_err_lbl.config(text="; ".join("line %d: %s" % (n, m) for n, m, _ in self.keys_errors[:4]) +
                                 (" …" if len(self.keys_errors) > 4 else ""))
        for i in self.keys_tv.get_children():
            self.keys_tv.delete(i)
        self._key_rows = []
        for e in self.keys_entries:
            self.keys_tv.insert("", "end", values=("keys.ini", e["chip"], e["pack_id"], e["unseal"], e["full"]))
            self._key_rows.append(("ini", e))
        for e in self.store.entries:
            self.keys_tv.insert("", "end", values=("encrypted store", e["chip"], e.get("pack_id", ""),
                                                    e.get("unseal", ""), e.get("full", "")))
            self._key_rows.append(("store", e))

    def reload_keys(self):
        self.keys_entries, self.keys_errors = keysfile.load(self.keys_path)
        self._refresh_keys()

    def open_keys_file(self):
        if not os.path.exists(self.keys_path):
            try:
                os.makedirs(os.path.dirname(os.path.abspath(self.keys_path)), exist_ok=True)
                with open(self.keys_path, "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(keysfile.HEADER)
            except OSError as e:
                return messagebox.showerror(APP, "Could not create %s:\n%s" % (self.keys_path, e))
        try:
            if os.name == "nt":
                os.startfile(self.keys_path)  # noqa: S606 — opens the user's own file in their editor
            else:
                import subprocess
                subprocess.Popen(["xdg-open", self.keys_path])
        except Exception as e:  # noqa: BLE001
            messagebox.showinfo(APP, "Open this file in any text editor:\n%s\n(%s)" % (self.keys_path, e))
        self._refresh_keys()

    def choose_keys_file(self):
        p = filedialog.asksaveasfilename(title="Choose or create your keys file", initialfile="keys.ini",
                                         defaultextension=".ini", confirmoverwrite=False)
        if p:
            self.keys_path = p
            self.reload_keys()

    def save_current_key(self):
        if not self.e_unseal.get().strip():
            messagebox.showinfo(APP, "Enter an unseal key on the Service tab first.")
            return
        try:
            where = self._save_key(self.chip.get(), self.e_unseal.get().strip(), self.e_full.get().strip(),
                                   self.e_packid.get().strip())
        except ValueError as e:
            return messagebox.showerror(APP, str(e))
        except OSError as e:
            return messagebox.showerror(APP, "Could not write the keys file:\n%s" % e)
        messagebox.showinfo(APP, "Saved to %s." % where)

    def remove_key(self):
        sel = self.keys_tv.selection()
        if not sel:
            return
        src, e = self._key_rows[self.keys_tv.index(sel[0])]
        if src == "ini":
            keysfile.remove(self.keys_path, e["chip"], e["pack_id"])
            self.reload_keys()
        else:
            self.store.entries = [x for x in self.store.entries if x is not e]
            self.save_store()
            self._refresh_keys()

    def clear_store(self):
        if messagebox.askyesno(APP, "Remove all keys from the ENCRYPTED store on this computer? (keys.ini is not touched.)"):
            self.store.clear()
            self.save_store()
            self._refresh_keys()

    def set_master(self):
        pw = simpledialog.askstring(APP, "Master password (blank = no password, file stays readable):", show="*")
        if pw is None:
            return
        self._master = pw or None
        self.save_store()
        messagebox.showinfo(APP, "Key store %s." % ("encrypted" if self._master else "saved unencrypted"))

    def save_store(self):
        pw = getattr(self, "_master", None)
        try:
            self.store.save(self.store_path, pw)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(APP, "Could not save the key store:\n%s" % e)

    def _load_store_quiet(self):
        self._master = None
        try:
            if KeyStore.is_encrypted_file(self.store_path):
                pw = None
                try:
                    pw = simpledialog.askstring(APP, "Master password for your key store:", show="*")
                except tk.TclError:
                    pw = None
                self.store = KeyStore.load(self.store_path, pw)
                self._master = pw
            else:
                self.store = KeyStore.load(self.store_path)
        except Exception:  # noqa: BLE001 — start empty if it can't be read
            self.store = KeyStore()

    # ---- Chips (honest table) ----
    def _tab_chips(self, nb):
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text="Chips")
        bar=ttk.Frame(f)
        bar.pack(fill="x")
        ttk.Button(bar,text="Chip guide",command=self.chip_guide,style="Accent.TButton").pack(side="left")
        ttk.Label(bar,text="Search adapters, firmware, wiring, checks and reset support.",foreground="#476078").pack(side="left",padx=10)
        cols = ("family", "key", "status")
        tv = ttk.Treeview(f, columns=cols, show="headings", height=16)
        for c, w in zip(cols, (300, 280, 220)):
            tv.heading(c, text=c.title())
            tv.column(c, width=w, anchor="w")
        tv.pack(fill="both", expand=True, pady=6)
        for cid, c in core.SVC.items():
            key = "factory default (published)" if not c.get("needs_keys") else "technician enters the key"
            tv.insert("", "end", values=(c["name"], key, "EXECUTABLE here"))
        for fam, key, where in core.SVC_UNDOC:
            tv.insert("", "end", values=(fam, key, "reference / " + where))
        for grp, names in core.CLONE_COMPAT.items():
            tv.insert("", "end", values=("%s: %s" % (grp, ", ".join(names)), "n/a (vendor list of a clone adapter)",
                                         "hardware-compatibility claim only; read/reference, NOT executable"))


    # ---- lock status (TI family, read-type subcommand) ----
    def do_lock(self):
        if not self.allow_legacy_service():
            return
        if not self._need_adapter():
            return
        try:
            r = svc.read_security_mode(self.adapter, self.chip.get())
            msg = "%s   (OperationStatus 0x%08X, SEC=%d, %s)" % (r["text"], r["op"], r["sec"], r["mode"])
            self.update_lock_chip(r["mode"], op=r["op"])
        except Exception as e:  # noqa: BLE001
            self.set_chip("lock", "Security: —")
            msg = "Could not read lock status: %s" % e
        self.service_txt.delete("1.0", "end")
        self.service_txt.insert("end", msg + "\n\nThe SEC bit layout is the documented TI bq40z50-family one; confirm against your gauge's reference manual.")

    # ---- Battery Info > Registers (every SBS register, flag grids, export) ----
    def _tab_registers(self, nb):
        f = ttk.Frame(nb, padding=8)
        self.register_page = f
        nb.add(f, text="Registers")
        bar = ttk.Frame(f)
        bar.pack(fill="x")
        ttk.Button(bar, text="Read all once", command=self.reg_once).pack(side="left", padx=2)
        self.reg_cont = tk.BooleanVar(value=False)
        self.reg_generation = 0
        self.find_once = False   # Find battery: stop after the first full reading
        self.reg_cont.trace_add("write", self._reader_controls)
        self.presence = sbs_search.Presence()
        ttk.Checkbutton(bar, variable=self.reg_cont, text="Continuous (every", command=self.reg_continuous).pack(side="left", padx=2)
        self.reg_every = ttk.Entry(bar, width=4)
        self.reg_every.insert(0, "3")
        self.reg_every.pack(side="left")
        ttk.Label(bar, text="s)").pack(side="left")
        ttk.Label(bar, text="  Imbalance warn (mV):").pack(side="left")
        self.reg_warn = ttk.Entry(bar, width=5)
        self.reg_warn.insert(0, "50")
        self.reg_warn.pack(side="left", padx=2)
        actions = ttk.Frame(f)
        actions.pack(fill="x")
        ttk.Button(actions, text="Chip name / TI IDs…", command=self.reg_chip).pack(side="left", padx=2)
        ttk.Button(actions, text="Save text…", command=lambda: self.reg_save("txt")).pack(side="left", padx=2)
        ttk.Button(actions, text="Save CSV…", command=lambda: self.reg_save("csv")).pack(side="left", padx=2)
        cols = ("cmd", "name", "value", "unit", "raw")
        table = ttk.Frame(f)
        table.pack(fill="both",expand=True,pady=4)
        self.reg_tv = ttk.Treeview(table, columns=cols, show="headings", height=8)
        for c, w in zip(cols, (50, 190, 230, 80, 140)):
            self.reg_tv.heading(c, text=c.title())
            self.reg_tv.column(c, width=w, anchor="w")
        table.columnconfigure(0,weight=1)
        table.rowconfigure(0,weight=1)
        self.reg_tv.grid(row=0,column=0,sticky="nsew")
        vs = ttk.Scrollbar(table,orient="vertical",command=self.reg_tv.yview)
        hs = ttk.Scrollbar(table,orient="horizontal",command=self.reg_tv.xview)
        vs.grid(row=0,column=1,sticky="ns")
        hs.grid(row=1,column=0,sticky="ew")
        self.reg_tv.configure(yscrollcommand=vs.set,xscrollcommand=hs.set)
        self.reg_flags = ttk.Frame(f)
        self.reg_flags.pack(fill="x")
        self.reg_sum = ScrolledText(f, wrap="word", height=4)
        self.reg_sum.pack(fill="x", pady=4)
        self.reg_rows = []
        self.reg_busy = False
        self.pending_close = None

    def _reader_controls(self,*_):
        active = self.reg_cont.get()
        self.live_btn.config(text="Stop reading" if active else "Find battery")
        if hasattr(self, "dash_find"):
            self.dash_find.config(text="Stop reading" if active else "Find battery")
        self.single_btn.config(state="disabled" if active else "normal")

    def reset_sample(self):
        self.reg_generation += 1
        self.reg_cont.set(False)
        self._reg_draw([])

    def reg_once(self):
        if self.offline_profile():
            return self.show_profiles()
        if self.reg_cont.get() or not self.profile_ready():
            return
        if isinstance(self.adapter, adapters.SimAdapter):
            self._reg_draw(sbs.read_all(self.adapter))
            return
        if self.reg_busy:
            return
        # Physical transactions may time out on a sleeping or absent battery.
        # Keep the same adapter for the next read and yield between non-HID commands.
        self.reg_generation += 1
        token, adapter = self.reg_generation, self.adapter
        self.reg_busy = True
        self.single_btn.config(state="disabled")
        self.live_btn.config(state="disabled")
        self.sample.config(text="Reading SBS registers…", foreground="#476078")

        def finish(rows):
            self.reg_busy = False
            if self.pending_close is not None:
                try:
                    self.pending_close.close()
                except Exception:
                    pass
                self.pending_close = None
            self.live_btn.config(state="normal")
            self._reader_controls()
            if token != self.reg_generation or self.adapter is not adapter:
                return
            self._reg_draw(rows)
            if rows and not any(r["ok"] for r in rows):
                reason = next((r.get("err") for r in rows if r.get("err")), "No SBS response")
                self.sample.config(text="No battery data • "+reason, foreground="#944b0f")

        def worker():
            rows = []
            for reg in sbs.REGS:
                if token != self.reg_generation or self.adapter is not adapter:
                    break
                rows.extend(sbs.read_all(adapter,[reg]))
            self._post(lambda:finish(rows))
        def advance(rows, index=0):
            # Other adapters may have thread affinity (including TI COM).
            if token != self.reg_generation or self.adapter is not adapter or index == len(sbs.REGS):
                return finish(rows)
            rows.extend(sbs.read_all(adapter,[sbs.REGS[index]]))
            self.root.after(1,advance,rows,index+1)

        if isinstance(adapter, hw_adapters.CP2112Adapter):
            threading.Thread(target=worker,daemon=True).start()
        else:
            self.root.after(1,advance,[])

    def reg_continuous(self):
        """Registers → Continuous: live polling until stopped."""
        self.find_once = False
        self.reg_toggle()

    def reg_toggle(self):
        self.reg_generation += 1
        if not self.reg_cont.get():
            self.sample.config(text="Stopped  •  Last reading" if self.reg_rows else "Search stopped",foreground="#476078")
            return
        if self.reg_busy:
            self.reg_cont.set(False)
            self.sample.config(text="Finishing last read • try again shortly")
            return
        if self.offline_profile() or not self.profile_ready(polling=True):
            self.reg_cont.set(False)
            return
        self.presence = sbs_search.Presence()
        self._reg_draw([])
        self.sample.config(text="Searching  •  SBS 0x0B",foreground="#944b0f")
        self._read_next(self.reg_generation,self.adapter)

    def _notify_found(self):
        if not self.sound.get():
            return
        if os.name == "nt":
            try:
                import winsound
                winsound.MessageBeep()
                return
            except (ImportError,RuntimeError,OSError):
                pass
        try:
            self.root.bell()
        except tk.TclError:
            pass

    def _read_next(self,token,adapter):
        def current():
            return token == self.reg_generation and self.adapter is adapter
        if not current() or self.reg_busy:
            return
        self.reg_busy = True
        def release():
            self.reg_busy = False
            if self.pending_close is not None:
                try:
                    self.pending_close.close()
                except Exception:
                    pass
                self.pending_close = None

        def schedule(delay):
            release()
            if current():
                self.root.after(delay,self._read_next,token,adapter)

        def show_full(rows):
            if not current():
                return release()
            self._reg_draw(sorted(rows,key=lambda row: row["cmd"]))
            if self.find_once:
                # Read rule: a full reading arrived, so stop and keep it on screen.
                release()
                self.reg_generation += 1
                self.reg_cont.set(False)
                self.sample.config(text=("SIMULATED" if isinstance(adapter,adapters.SimAdapter) else "Battery found")
                                   + "  •  Read complete  •  " + time.strftime("%H:%M:%S"),foreground="#00756a")
                return
            try:
                delay = min(3600, max(1, float(self.reg_every.get())))
            except ValueError:
                delay = 3
            schedule(int(delay*1000))

        def extend(rows,index=0):
            # TI's COM control belongs to the UI thread. Yield between commands.
            if not current():
                return release()
            if index == len(sbs_search.REST):
                return show_full(rows)
            rows.extend(sbs.read_all(adapter,[sbs_search.REST[index]]))
            self.root.after(1,extend,rows,index+1)

        def collect(rows):
            for reg in sbs_search.REST:
                if not current():
                    break
                rows.extend(sbs.read_all(adapter,[reg]))
            self._post(lambda:show_full(rows))

        def detected(rows, reason=""):
            if not current():
                return release()
            found = self.presence.update(rows)
            if not self.presence.present:
                if self.reg_rows:
                    self._reg_draw([])
                label = "Confirming response" if rows else "Searching for SBS"
                self.sample.config(text=f"{label}  •  Attempt {self.presence.attempts}"+(" • "+reason if reason else ""),foreground="#944b0f")
                return schedule(250 if rows else 900)
            if found:
                self._reg_draw(list(rows))
                self.sample.config(text="Simulator found" if isinstance(adapter,adapters.SimAdapter) else
                                   "Battery responding  •  Reading…",foreground="#00756a")
                self._notify_found()
            if isinstance(adapter,hw_adapters.EV2400Adapter):
                self.root.after(1,extend,rows)
            else:
                threading.Thread(target=collect,args=(rows,),daemon=True).start()

        def worker():
            errors = []
            rows = sbs_search.probe(adapter,current,errors.append)
            self._post(lambda:detected(rows,errors[-1] if errors else ""))
        if isinstance(adapter,hw_adapters.EV2400Adapter):
            detected(sbs_search.probe(adapter,current))
        else:
            threading.Thread(target=worker,daemon=True).start()

    def _reg_draw(self, rows):
        self.show_sample(rows)
        self.reg_rows = rows
        for i in self.reg_tv.get_children():
            self.reg_tv.delete(i)
        mode = sbs.by_name(rows).get("BatteryMode", {})
        for r in rows:
            raw = ("0x%04X" % r["raw"]) if isinstance(r["raw"], int) else (r["raw"].hex().upper() if r["raw"] else "")
            unit = r["unit"]
            if unit == "mAh":
                unit = ("10 mWh" if mode["raw"] & 0x8000 else "mAh") if mode.get("ok") else "raw"
            self.reg_tv.insert("", "end", values=("0x%02X" % r["cmd"], r["name"], r["text"], unit, raw))
        for w in self.reg_flags.winfo_children():
            w.destroy()
        for reg, bits in sbs.flag_rows(rows).items():
            lf = ttk.LabelFrame(self.reg_flags, text=reg + "  (red = set, green = clear)", padding=2)
            lf.pack(fill="x", pady=2)
            for n, (bit, name, on) in enumerate(bits):
                tk.Label(lf, text="%s" % name, width=6, fg="white", bg="#dc2626" if on else "#16a34a",
                         font=("TkDefaultFont", 8)).grid(row=n//8, column=n%8, padx=1)
        d = sbs.by_name(rows)
        lines = list(sbs.summary_notes(rows))
        try:
            warn = float(self.reg_warn.get())
        except ValueError:
            warn = 50
        cells, _ = sbs.cell_check(rows)
        im = sbs.imbalance(cells, warn_mv=warn)
        if im["delta"] is not None:
            lines.append("Cell balance: %s, max imbalance %d mV (%s)%s" % (im["label"], im["delta"], im["cells"],
                         "  ** WARNING: above %d mV **" % warn if im["warn"] else ""))
        fcc, dc, cy = (d.get(n, {}).get("value") if d.get(n, {}).get("ok") else None for n in ("FullChargeCapacity", "DesignCapacity", "CycleCount"))
        h = sbs.health_estimate(fcc, dc, cy)
        if h["pct"] is not None:
            lines.append("Capacity health estimate: %.1f%% (%s), %s cycles. %s" % (h["pct"], h["label"], cy, h["note"]))
        self.reg_sum.delete("1.0", "end")
        self.reg_sum.insert("end", "\n".join(lines))

    def reg_save(self, kind):
        if not self.reg_rows:
            messagebox.showinfo(APP, "Read the registers first.")
            return
        dst = filedialog.asksaveasfilename(defaultextension="." + kind, initialfile="sbs_registers." + kind)
        if dst:
            with open(dst, "w", encoding="utf-8", newline="") as fh:
                fh.write(sbs.to_csv(self.reg_rows) if kind == "csv" else sbs.to_text(self.reg_rows))

    def reg_chip(self):
        """Chip name from the local database next to the live SMBus DeviceName; TI raw IDs only after a confirm."""
        if not self._need_adapter():
            return
        live = ""
        try:
            live = bytes(self.adapter.read_block(0x21)).decode("ascii", "replace").strip("\x00 ")
        except Exception as e:  # noqa: BLE001
            live = "n/a (%s)" % e
        rec = pinout.find_chip(pinout.load_chips(), live)
        ident = {"model": "" if live.startswith("n/a") else live, "chip": rec["chip"] if rec else "", "version": "", "serial": ""}
        try:
            ident["serial"] = str(self.adapter.read_word(0x1C))
        except Exception:  # noqa: BLE001
            pass
        lines = ["Live DeviceName (SMBus 0x21): %s" % (live or "empty"),
                 "Local database: %s" % (("%s  (%s)" % (rec["chip"], rec["note"])) if rec else
                                          "no entry. Add one in Tools > Pinout > chip table (chips.user.txt).")]
        if self.profile.get() == profiles.DEFAULT and messagebox.askyesno(APP, "Also read the TI DeviceType / FirmwareVersion words?\n"
                               "This writes the documented read subcommands 0x0001/0x0002 to ManufacturerAccess. "
                               "Use it only on TI bq-family gauges."):
            try:
                ids = svc.read_ti_device(self.adapter)
                ident["version"] = "FW 0x" + ids["FirmwareVersion"]
                ident["device_type"] = "0x" + ids["DeviceType"]
                lines.append("TI DeviceType 0x%s, FirmwareVersion 0x%s (raw; not interpreted here)" % (ids["DeviceType"], ids["FirmwareVersion"]))
            except Exception as e:  # noqa: BLE001
                lines.append("TI ID read failed: %s" % e)
        self.pack_identity = ident
        lines.append("Saved for Firmware library forms: " + (" · ".join(v for v in ident.values() if v) or "nothing identified"))
        self.reg_sum.insert("end", "\n\n" + "\n".join(lines))
        self.show_sample(self.reg_rows)
        messagebox.showinfo("Controller identification", "\n".join(lines) + "\n\nSBS or database identity is a hint, not proof of the chip.")

    def library_defaults(self, **extra):
        """Prefill for Firmware library forms from the last Identify chip read. Blank fields stay blank."""
        ident = self.pack_identity or {}
        out = {k: ident.get(k, "") for k in ("model", "chip", "version")}
        if ident.get("serial"):
            out["source"] = "Own read • pack S/N " + ident["serial"]
        out.update({k: v for k, v in extra.items() if v})
        return out

    # ---- Calibrate (learning-cycle assistant; snapshots only) ----
    def _tab_calibrate(self, nb):
        f = self.calibrate_page = ttk.Frame(nb, padding=8)
        nb.add(f, text="Calibrate")
        ttk.Label(f, text="\n".join(tools.CALIB_STEPS), wraplength=820, justify="left").pack(anchor="w")
        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=6)
        ttk.Button(bar, text="Snapshot BEFORE", command=lambda: self.calib_snap("a")).pack(side="left", padx=2)
        ttk.Button(bar, text="Snapshot AFTER + compare", command=lambda: self.calib_snap("b")).pack(side="left", padx=2)
        self.calib = {}
        self.calib_txt = tk.Text(f, wrap="word", height=8)
        self.calib_txt.pack(fill="both", expand=True)
        af = ttk.LabelFrame(f, text="Autocycle (EXPERIMENTAL): charge, rest, discharge, rest, charge - N times", padding=6)
        af.pack(fill="x", pady=4)
        self.ac_f = {}
        for i, (k, label, dv) in enumerate([("cycles", "Cycles (1-10)", "1"), ("ca", "Charge A", "1.0"), ("da", "Discharge A", "1.0"),
                                            ("vmax", "Charge limit mV", "16800"), ("vmin", "Discharge stop mV", "12000"),
                                            ("rest", "Rest min", "120")]):
            ttk.Label(af, text=label).grid(row=i // 3, column=(i % 3) * 2, sticky="w")
            e = ttk.Entry(af, width=8)
            e.insert(0, dv)
            e.grid(row=i // 3, column=(i % 3) * 2 + 1, padx=4)
            self.ac_f[k] = e
        ttk.Label(af, text="Uses the power supply set on the Charge / Discharge tab, plus an electronic load (transport / target):").grid(row=2, column=0, columnspan=6, sticky="w")
        self.ac_kind = tk.StringVar(value="fake")
        ttk.Combobox(af, textvariable=self.ac_kind, width=8, state="readonly", values=["fake", "tcp", "serial"]).grid(row=3, column=0)
        self.ac_target = ttk.Entry(af, width=22)
        self.ac_target.insert(0, "192.168.0.11:5025")
        self.ac_target.grid(row=3, column=1, columnspan=2, padx=4)
        ttk.Button(af, text="Start autocycle", command=self.ac_start).grid(row=3, column=3, padx=4)
        ttk.Button(af, text="Stop (both off)", command=self.ac_stop).grid(row=3, column=4)
        ttk.Label(af, text="Limits come from the Charge / Discharge tab (current ceilings, max temperature). Writes nothing to the gauge; "
                  "a limit breach switches both instruments off. Stay with the pack.", wraplength=800, foreground="#92400e").grid(row=4, column=0, columnspan=6, sticky="w")
        self.ac = None

    def calib_snap(self, which):
        if not self._need_adapter():
            return
        self.calib[which] = tools.calib_snapshot(self.adapter)
        self.calib_txt.delete("1.0", "end")
        if which == "a" or "a" not in self.calib:
            self.calib_txt.insert("end", "BEFORE snapshot taken:\n" + "\n".join("  %s = %s" % kv for kv in self.calib[which].items()))
            return
        rows, verdict = tools.calib_compare(self.calib["a"], self.calib["b"])
        self.calib_txt.insert("end", "%-24s %-10s %-10s %s\n" % ("field", "before", "after", "change"))
        for k, x, y, c in rows:
            self.calib_txt.insert("end", "%-24s %-10s %-10s %s\n" % (k, x, y, c))
        self.calib_txt.insert("end", "\n" + verdict)

    def ac_start(self):
        if not self.accepted.get():
            messagebox.showwarning(APP, "Accept the authorised-servicing notice first.")
            return
        if not self._need_adapter() or (self.ac and self.ac.state == "running"):
            return
        try:
            v = {k: float(e.get()) for k, e in self.ac_f.items()}
            fld = {k: float(e.get()) for k, e in self.scpi_fields.items()}
            inst_fault = None
            if self.scpi_kind.get() == "esp32":       # one ESP32 power board does both the charge and the discharge
                psu, load = self._esp_instrument("charge", fld), self._esp_instrument("discharge", fld)
                inst_fault = psu.fault
            else:
                psu = scpi.Psu(scpi.open_transport(self.scpi_kind.get(), self.scpi_target.get().strip()), v_ceiling=fld["v_ceil"], i_ceiling=fld["i_ceil"])
                load = scpi.Load(scpi.open_transport(self.ac_kind.get(), self.ac_target.get().strip()), i_ceiling=fld["i_ceil"])
            ad = self.adapter
            def read_pack():
                d = {"voltage_mv": ad.read_word(0x09), "current_ma": core.interpret(0x0A, ad.read_word(0x0A))["value"],
                     "temp_c": core.interpret(0x08, ad.read_word(0x08))["value"], "rsoc": ad.read_word(0x0D)}
                try:
                    d["cells_mv"] = list(adapters.read_cells(ad))
                except Exception:  # noqa: BLE001
                    d["cells_mv"] = []
                return d
            self.ac = autocyc.Autocycle(psu, load, read_pack, cycles=int(v["cycles"]), charge_a=v["ca"], discharge_a=v["da"],
                                        vmax_mv=int(v["vmax"]), vmin_mv=int(v["vmin"]), tmax_c=fld["tmax"], rest_s=v["rest"] * 60,
                                        read_fcc=lambda: ad.read_word(0x10), inst_fault=inst_fault)
            if not messagebox.askyesno(APP, "Start %d autocycle(s)? This can run for many hours and will charge and discharge the pack "
                                       "through your instruments within the limits shown. Stay with it." % self.ac.cycles):
                return
            self.calib_txt.delete("1.0", "end")
            self.calib_txt.insert("end", self.ac.start() + "\n")
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(APP, str(e))
            self.ac = None
            return
        threading.Thread(target=self._ac_loop, args=(self.ac,), daemon=True).start()

    def _ac_loop(self, a):
        while a.state == "running":
            try:
                ev = a.step()
            except Exception as e:  # noqa: BLE001
                ev = [a.stop("error: %s" % e)]
            if ev:
                self._post(lambda ev=ev: (self.calib_txt.insert("end", "\n".join(ev) + "\n"), self.calib_txt.see("end")))
            time.sleep(5)
        self._post(lambda: self.calib_txt.insert("end", "\n" + a.report() + "\n"))

    def ac_stop(self):
        if self.ac:
            self.calib_txt.insert("end", self.ac.stop() + "\n")

    # ---- Cells Check extra: cell sum vs pack voltage ----
    def do_cellsum(self):
        if not self._need_adapter():
            return
        r = tools.cells_check(self.adapter)
        t = "Cells: %s\nSum %s mV, pack Voltage %s mV -> %s\nImbalance: %s" % (
            ", ".join("C%d=%d" % c for c in r["cells"]) or "n/a", r["sum_mv"], r["pack_mv"],
            {True: "consistent", False: "MISMATCH (>2%)", None: "n/a"}[r["sum_ok"]],
            "%s (%s mV, %s)" % (r["imbalance"]["label"], r["imbalance"]["delta"], r["imbalance"]["cells"]))
        self.balance_txt.insert("end", "\n\n" + t)

    def _tab_cellscheck_extra(self, f):
        row = ttk.Frame(f)
        row.pack(anchor="w", fill="x")
        ttk.Button(row, text="Cell sum vs pack voltage", command=self.do_cellsum).pack(side="left")
        ttk.Button(row, text="IR point A", command=lambda: self.ir_take("a")).pack(side="left", padx=(16, 2))
        ttk.Button(row, text="IR point B + compute", command=lambda: self.ir_take("b")).pack(side="left", padx=2)
        ttk.Label(row, text="Internal resistance: take A at one load current, change the load by 300 mA or more, take B.",
                  foreground="#6b7280").pack(side="left", padx=8)
        self.ir_pts = {}

    def ir_take(self, which):
        if not self._need_adapter():
            return
        self.ir_pts[which] = tools.ir_point(self.adapter)
        pt = self.ir_pts[which]
        self.balance_txt.insert("end", "\nIR point %s: %s mV, %s mA" % (which.upper(), pt["voltage_mv"], pt["current_ma"]))
        if which == "b" and "a" in self.ir_pts:
            r = tools.ir_estimate(self.ir_pts["a"], self.ir_pts["b"])
            if not r["ok"]:
                self.balance_txt.insert("end", "\n" + r["note"])
            else:
                self.balance_txt.insert("end", "\nInternal resistance: %.1f mOhm (dV %d mV / dI %d mA)%s\n%s" % (
                    r["pack_mohm"], r["delta_mv"], r["delta_ma"],
                    ("; per cell mOhm: " + ", ".join(str(x) for x in r["cells_mohm"])) if r["cells_mohm"] else "", r["note"]))

    def _tab_cellscheck(self, nb):
        self._tab_balance(nb)
        self._tab_cellscheck_extra(nb.nametowidget(nb.tabs()[-1]))

    # ---- Test: bus self-test ----
    def _tab_selftest(self, nb):
        f = ttk.Frame(nb, padding=8)
        self.selftest_page = f
        nb.add(f, text="Bus self-test")
        ttk.Label(f, text="Reads a few standard registers repeatedly and checks they are stable and plausible. "
                  "Read-only. A flaky wire shows up as read errors or a drifting 'stable' value.",
                  wraplength=820, foreground="#6b7280").pack(anchor="w")
        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=4)
        ttk.Label(bar, text="Repeats:").pack(side="left")
        self.st_reps = ttk.Entry(bar, width=4)
        self.st_reps.insert(0, "5")
        self.st_reps.pack(side="left", padx=4)
        ttk.Button(bar, text="Run test", command=self.do_selftest).pack(side="left")
        self.st_txt = tk.Text(f, wrap="word", height=14)
        self.st_txt.pack(fill="both", expand=True)

    def do_selftest(self):
        if not self._need_adapter():
            return
        try:
            reps = int(self.st_reps.get())
        except ValueError:
            reps = 5
        r = tools.selftest(self.adapter, reps)
        self.st_txt.delete("1.0", "end")
        for n, ok, t in r["checks"]:
            self.st_txt.insert("end", "%s  %s - %s\n" % ("PASS" if ok else "FAIL", n, t))
        self.st_txt.insert("end", "\nOverall: %s (%d reads, %d errors)" % ("PASS" if r["ok"] else "CHECK WIRING / ADAPTER", r["reads"], r["errors"]))

    # ---- Test > Custom script (restricted API: reads, log, guarded actions) ----
    def scripts_dir(self):
        d = os.path.join(os.path.dirname(os.path.abspath(self.keys_path)) if self.keys_path else ".", "scripts")
        os.makedirs(d, exist_ok=True)
        return d

    def _tab_script(self, nb):
        f = self.script_page = ttk.Frame(nb, padding=8)
        nb.add(f, text="Custom script")
        ttk.Label(f, text="Write your own read/log test sequence. The script gets one object, 'pack': pack.read(\"Voltage\"), "
                  "pack.log(...), pack.sleep(s), pack.action(\"unseal\"...) (asks you to confirm each time; MAC 0x00 only). "
                  "No raw writes, no files, no network imports. This is a guard rail for your own scripts, not a sandbox "
                  "against hostile code: read a script before you run it.", wraplength=820, foreground="#6b7280").pack(anchor="w")
        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=4)
        ttk.Button(bar, text="Open…", command=self.sc_open).pack(side="left", padx=2)
        ttk.Button(bar, text="Save…", command=self.sc_save).pack(side="left", padx=2)
        ttk.Button(bar, text="Check", command=self.sc_check).pack(side="left", padx=2)
        ttk.Button(bar, text="Run", command=self.sc_run).pack(side="left", padx=8)
        ttk.Button(bar, text="Stop", command=self.sc_stop).pack(side="left", padx=2)
        self.sc_ed = tk.Text(f, wrap="none", height=12, font=("TkFixedFont", 10))
        self.sc_ed.insert("1.0", scr.EXAMPLE)
        self.sc_ed.pack(fill="both", expand=True)
        self.sc_log = tk.Text(f, wrap="word", height=8)
        self.sc_log.pack(fill="both", expand=True, pady=4)
        self.sc_stop_ev = threading.Event()
        self.sc_running = False

    def sc_open(self):
        p = filedialog.askopenfilename(initialdir=self.scripts_dir(), filetypes=[("Python script", "*.py"), ("All", "*")])
        if p:
            with open(p, "r", encoding="utf-8") as fh:
                self.sc_ed.delete("1.0", "end")
                self.sc_ed.insert("1.0", fh.read())

    def sc_save(self):
        p = filedialog.asksaveasfilename(initialdir=self.scripts_dir(), defaultextension=".py", initialfile="my_test.py")
        if p:
            with open(p, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(self.sc_ed.get("1.0", "end"))

    def _sc_say(self, t):
        self._post(lambda: (self.sc_log.insert("end", t + "\n"), self.sc_log.see("end")))

    def sc_check(self):
        try:
            scr.validate(self.sc_ed.get("1.0", "end"))
            self._sc_say("Check OK: only allowed names and imports.")
        except scr.ScriptError as e:
            self._sc_say("Check failed: %s" % e)

    def sc_stop(self):
        self.sc_stop_ev.set()

    def _sc_confirm(self, name):
        """Called from the script thread: ask on the GUI thread, run the app's own guarded action."""
        out = {}
        done = threading.Event()
        def ask():
            try:
                if not self.accepted.get():
                    messagebox.showwarning(APP, "Accept the authorised-servicing notice first.")
                elif not self.allow_legacy_service():
                    return
                elif messagebox.askyesno(APP, "A script asks to run '%s' on chip %s.\nWrites go only to ManufacturerAccess (0x00).\nAllow?" % (name, self.chip.get())):
                    out["res"] = svc.run_action(self.adapter, self.chip.get(), name, self._collect_keys())
            except Exception as e:  # noqa: BLE001
                self._sc_say("action error: %s" % e)
            finally:
                done.set()
        self._post(ask)
        done.wait(300)
        res = out.get("res")
        if res:
            self._sc_say("action %s: %s (%s)" % (name, "CONFIRMED" if res["confirmed"] else "NOT confirmed", res["mode"]))
        return res

    def sc_run(self):
        if not self._need_adapter() or self.sc_running:
            return
        src = self.sc_ed.get("1.0", "end")
        try:
            scr.validate(src)
        except scr.ScriptError as e:
            self._sc_say("Not run: %s" % e)
            return
        self.sc_stop_ev.clear()
        self.sc_running = True
        self.family.config(state="disabled")
        self.controller.config(state="disabled")
        self.sc_log.delete("1.0", "end")
        def work():
            try:
                scr.run(src, self.adapter, self._sc_say, self._sc_confirm, self.sc_stop_ev)
                self._sc_say("-- finished --")
            except scr.ScriptError as e:
                self._sc_say("-- ended: %s --" % e)
            finally:
                self.sc_running = False
                self._post(lambda: [w.config(state="readonly") for w in (self.family,self.controller)])
        threading.Thread(target=work, daemon=True).start()

    # ---- Reset ----
    def _tab_reset(self, nb):
        f = self.reset_page = ttk.Frame(nb, padding=8)
        nb.add(f, text="Reset")
        self.reset_actions = ttk.Frame(f)
        self.reset_actions.pack(fill="x")
        self.reset_txt = ScrolledText(f, wrap="word", padx=12, pady=10, height=16, font=("TkDefaultFont",10))
        self.reset_txt.pack(fill="both", expand=True)

    def clear_faults(self):
        self.last_snapshot = self.last_report = None
        self.reset_txt.delete("1.0", "end")

    def read_faults(self):
        if not self.allow_legacy_service():
            return
        if not self._need_adapter():
            return
        if self.chip.get() != "bq40z50":
            messagebox.showwarning(APP, "R4 diagnostics are unavailable for Other TI gauge (technician key).")
            return
        if self.monitoring or self.reg_cont.get() or getattr(self.scpi_test, "running", False) or (
                getattr(getattr(self, "wake", None), "running", False) or getattr(self.ac, "state", "") == "running"):
            messagebox.showwarning(APP, "Stop active monitoring and bench tests before reading faults.")
            return
        if not isinstance(self.adapter, adapters.SimAdapter) and not messagebox.askyesno(
                APP, "Have you confirmed BQ40Z50-R4 and stopped scripts and other adapter software? "
                "This sends three read selectors to ManufacturerAccess."):
            return
        self.reset_txt.delete("1.0", "end")
        self.last_report = None
        try:
            current = diagnostics.snapshot(self.adapter, diagnostics.PROFILE)
            self.last_report = diagnostics.report(current, self.last_snapshot)
            self.last_snapshot = current
            self.reset_txt.insert("end", self.last_report)
            mode = core.decode_sec(current["OperationStatus"], "bq40z50")[1]
            self.pack_state.from_security_read(mode, "BQ40Z50-R4", current["OperationStatus"])
            self.pack_state.from_pf_status(current["PFStatus"], "BQ40Z50-R4")
        except Exception as exc:
            self.reset_txt.insert("end", "Status unavailable. No fault conclusion. " + str(exc))

    def save_faults(self):
        if not self.last_report:
            messagebox.showinfo(APP, "Read R4 faults successfully first.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".txt", initialfile="Shubietah-R4.txt")
        if path:
            try:
                with open(path, "w", encoding="utf-8") as stream:
                    stream.write(self.last_report + "\n")
            except OSError as exc:
                messagebox.showerror(APP, str(exc))

    # ---- Tools > Data flash files (no on-device data-flash access) ----
    def _tab_dflash(self, nb):
        f = self.dflash_page = ttk.Frame(nb, padding=8)
        nb.add(f, text="Data flash files")
        ttk.Label(f,text="Analyse or compare saved DFI and BIN files. For supported design fields see Tools → Bench. "
                  "Use the OEM tool for full data flash access. Program ROM is never written.",wraplength=750).pack(anchor="w")
        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=6)
        ttk.Button(bar, text="Analyse a file…", command=self.do_df_analyse).pack(side="left", padx=2)
        ttk.Button(bar, text="Compare two files…", command=self.do_df_diff).pack(side="left", padx=2)
        ttk.Button(bar, text="Save a file to library…", command=lambda: self.fw_library.run(
            lambda: self.fw_library.add(self.library_defaults(kind="Data flash / EEPROM")))).pack(side="left", padx=2)
        self.df_txt = tk.Text(f, wrap="word", height=16)
        self.df_txt.pack(fill="both", expand=True)

    def do_df_analyse(self):
        p = filedialog.askopenfilename(title="Data-flash / dump file")
        if not p:
            return
        with open(p, "rb") as fh:
            r = tools.analyze_file(fh.read())
        self.df_txt.delete("1.0", "end")
        self.df_txt.insert("end", "\n".join("%s: %s" % kv for kv in r.items()))

    def do_df_diff(self):
        ps = filedialog.askopenfilenames(title="Choose exactly two files")
        if len(ps) != 2:
            messagebox.showinfo(APP, "Choose exactly two files.")
            return
        data = []
        for p in ps:
            with open(p, "rb") as fh:
                data.append(fh.read())
        r = tools.diff_files(*data)
        self.df_txt.delete("1.0", "end")
        self.df_txt.insert("end", "sizes %d / %d bytes; differing bytes: %d\n" % (r["len_a"], r["len_b"], r["differing_bytes"]))
        for off, n in r["runs"]:
            self.df_txt.insert("end", "  offset 0x%X, %d byte(s)\n" % (off, n))

    # ---- Tools > Pinout ----
    def _tab_pinout(self, nb):
        f = ttk.Frame(nb, padding=8)
        self.pinout_page = f
        nb.add(f, text="Pinout")
        ttk.Label(f, text="Verify with a multimeter on the DISCONNECTED connector. Community-sourced, unverified (see Help).",
                  foreground="#b91c1c").pack(anchor="w")
        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=4)
        ttk.Label(bar, text="Brand (or blank):").pack(side="left")
        self.po_brand = ttk.Entry(bar, width=12)
        self.po_brand.pack(side="left", padx=4)
        ttk.Label(bar, text="Part:").pack(side="left")
        self.po_part = ttk.Entry(bar, width=18)
        self.po_part.pack(side="left", padx=4)
        ttk.Button(bar, text="Search", command=self.po_search).pack(side="left", padx=2)
        ttk.Button(bar, text="List all", command=lambda: self.po_search(True)).pack(side="left", padx=2)
        self.po_txt = tk.Text(f, wrap="none", height=12)
        self.po_txt.pack(fill="both", expand=True, pady=4)
        add = ttk.LabelFrame(f, text="Add to my database (local file pinouts.user.txt)", padding=4)
        add.pack(fill="x")
        self.po_new = {}
        for i, (k, w, d) in enumerate([("brand", 10, ""), ("part", 14, ""), ("pins", 4, ""), ("pinout", 28, "-1,T4,D6,C7,+9"), ("note", 22, "")]):
            ttk.Label(add, text=k).grid(row=0, column=i * 2)
            e = ttk.Entry(add, width=w)
            e.grid(row=0, column=i * 2 + 1, padx=2)
            self.po_new[k] = e
        ttk.Button(add, text="Add", command=self.po_add).grid(row=0, column=10, padx=4)
        self.po_note = ttk.Label(add, text="", foreground="#6b7280")
        self.po_note.grid(row=1, column=0, columnspan=11, sticky="w")

    def po_search(self, everything=False):
        rows = pinout.load_pinouts()
        hits = rows if everything else pinout.find_pinout(rows, self.po_brand.get(), self.po_part.get())
        self.po_txt.delete("1.0", "end")
        if not hits:
            self.po_txt.insert("end", "No match. Check the part number on the pack label, or add it below.")
            return
        for r in hits:
            try:
                p = pinout.parse_pinout(r["pinout"], r["pins"] or None)
            except ValueError as e:
                self.po_txt.insert("end", "%s %s: bad row (%s)\n\n" % (r["brand"], r["part"], e))
                continue
            self.po_txt.insert("end", "%s  %s  [%s]  %s\n%s\n%s\n%s\n\n" % (r["brand"], r["part"], r["source"], r["note"],
                               pinout.ascii_diagram(p), pinout.hookup(p), "\n".join("  " + x for x in pinout.describe(p))))

    def po_add(self):
        v = {k: e.get() for k, e in self.po_new.items()}
        try:
            res = pinout.add_pinout(v["brand"], v["part"], v["pins"] or None, v["pinout"], v["note"])
            self.po_note.config(text="Row %s in pinouts.user.txt" % res, foreground="#15803d")
        except (ValueError, OSError) as e:
            self.po_note.config(text=str(e), foreground="#b91c1c")

    # ---- Help ----
    def _tab_help(self, nb):
        from workshop_help import WorkshopHelp, build_topics
        from profile_ui import SERVICE_CHIP
        topics = build_topics(SERVICE_CHIP, pinout.CONNECTOR_HELP, svc.UNSEAL_HELP,
                              dyson.SERVICE_NOTES, self.fw_man)
        self.help_page = WorkshopHelp(nb, self, topics)
        nb.add(self.help_page, text="Workshop guide")
        # Illustrated help: PCB photographs, annotated pinouts and wiring diagrams sit one click away.
        pics = ttk.Frame(self.help_page)
        pics.pack(fill="x", pady=(0, 6), before=self.help_page.winfo_children()[0])
        ttk.Button(pics, text="Pictures, pinouts & chip guide", style="Accent.TButton",
                   command=self.chip_guide).pack(side="left")
        ttk.Button(pics, text="Wiring diagrams", command=lambda: self.go(self.wire_page)).pack(side="left", padx=6)
        ttk.Button(pics, text="Pinout finder",
                   command=lambda: __import__("pinout_finder_ui").open_finder(self)).pack(side="left")
        ttk.Button(pics, text="Laptop connectors", command=lambda: self.go(self.laptop_page)).pack(side="left", padx=6)
        self.root.bind("<F1>", lambda _event: self.go(self.help_page))


SELFTEST_PAGES = 28   # menu pages in 1.9.0: 1.8.1's 27 plus Connection > Adapter recovery


def main():
    if getattr(sys,"frozen",False) and os.name=="nt" and sys.argv[1:2]==["--internal-esptool"]:
        import io
        import esptool
        if sys.stdout is None:
            sys.stdout=sys.stderr=io.StringIO()
        esptool.main(sys.argv[2:])
        return
    root = tk.Tk()
    app = App(root)
    if sys.argv[1:] == ["--self-test"]:
        import hid
        import serial
        import statistics
        if getattr(sys,"frozen",False) and os.name=="nt":
            import win32com.client
            import esptool
            if not hwfw.find_tool("avrdude"):
                raise RuntimeError("Missing AVR tool")
        from usb_guide import GUIDE, WIRING
        for name in GUIDE:
            app.show_device(name)
            if GUIDE[name][3] not in app.usb_text.get("1.0","end"):
                raise RuntimeError("Missing adapter instructions")
        for name in WIRING:
            app.wire_pick.set(name)
            app.render_wire()
            if not app.canvas_wire.find_all():
                raise RuntimeError("Missing wiring diagram")
        # 1.9: contribution policy, Ed25519 verifier and CP2112 recovery rules are bundled and behave.
        import fw_contrib, ed25519_verify, cp2112_recovery
        if not fw_contrib.load_policy()["grants"] or not fw_contrib.migrate_candidates():
            raise RuntimeError("Missing firmware contribution policy or bundled open firmware")
        if not ed25519_verify._pure_verify(bytes.fromhex("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"), b"",
                bytes.fromhex("e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b")):
            raise RuntimeError("Ed25519 verifier failed")
        if fw_contrib.assess(b"\x00" * 64, {"library_kind": "Data flash / EEPROM"})["eligible"] or \
                not cp2112_recovery.NEVER_SEND.issuperset({0x20, 0x21, 0x22, 0x23, 0x24}):
            raise RuntimeError("Sharing or recovery safety rules missing")
        root.withdraw()
        root.update()
        if not pinout.load_pinouts() or not app.fw_man:
            raise RuntimeError("Missing bundled data")
        if APP not in root.title():
            raise RuntimeError("Missing desktop version")
        hwfw.verify_image(app.fw_man, "uno")
        if getattr(sys, "frozen", False) or "esp32c3" in app.fw_man["boards"]:
            hwfw.verify_image(app.fw_man, "esp32c3")
        if getattr(sys, "frozen", False) or "esp32c3_power" in app.fw_man["boards"]:
            hwfw.verify_image(app.fw_man, "esp32c3_power")
        if not app.pw_f or app.scpi_kind.get() == "esp32":
            raise RuntimeError("Power board controls missing")
        for board in obi.IMAGES:
            obi.image(board)
        for pack in app.pack_links.profiles:
            if pack["codec"]:
                app.pack_links.category.set(pack["category"])
                app.pack_links.pick_category()
                app.pack_links.model.set(pack["name"])
                app.pack_links.pick_model()
                app.pack_links.example()
                if app.pack_links.session.damaged or not app.pack_links.table.get_children():
                    raise RuntimeError("Pack example failed: "+pack["id"])
                if pack["photo"] and app.pack_links.photo is None:
                    raise RuntimeError("Missing pack photo")
        if len(app.mode_buttons) != 1:
            raise RuntimeError("Unexpected top-level mode buttons; EV Workshop is opened from the Smart BMS workflow")
        if EV_WORKSHOP:
            app.switch_mode(1)
            app.ev.demo()
            if len(app.ev.tabs) != 22:
                raise RuntimeError("Missing EV menu options")
            for number in range(1, 23):
                app.ev.show(number)
                if not app.ev.pages[number].winfo_manager():
                    raise RuntimeError(f"EV page {number} did not open")
            app.ev.show(7)
            app.ev.demo_after()
            if "G042" not in app.ev.summary() or not app.ev.models:
                raise RuntimeError("EV Workshop comparison failed")
        app.switch_mode(0)
        app.connect()
        if not isinstance(app.adapter, adapters.SimAdapter):
            raise RuntimeError("Simulator unavailable")
        app.do_read()
        if app.fields["Voltage"].cget("text") != "15.950 V" or app.adapter.writes:
            raise RuntimeError("SBS dashboard failed")
        if app.main_nb.tabs() != ("Overview", "Connection", "Diagnostics", "Battery service", "Firmware", "Bench testing", "Database", "Settings") or len(app.nav.order) != SELFTEST_PAGES or not {app.studio, app.fw_library, app.pack_links, app.pack_bench, app.adapter_recovery}.issubset({page for _,page in app.nav.order}) or not str(app.svc_tools).startswith(str(app.recovery_page)):
            raise RuntimeError("Unexpected navigation")
        for group, page in list(app.nav.order):
            group.select(page)
            if app.nav.shown is not page or not page.winfo_manager() or not group.winfo_manager() or any(other.winfo_manager() for other in app.nav.groups if other is not group):
                raise RuntimeError("Menu page did not open: " + group.names[str(page)])
        app.go(app.help_page)
        app.help_page.query.set("CP2112")
        root.update_idletasks()
        if not app.help_page.matches or not app.help_page.winfo_manager():
            raise RuntimeError("Workshop Help search or navigation failed")
        app.help_page.query.set("no-such-help-topic-000")
        if app.help_page.matches:
            raise RuntimeError("Workshop Help search returned an unexpected topic")
        app.help_page.clear()
        app.home_charge()
        app.home_service()
        if app.nav.shown is not app.wizard_page or "spread" not in app.chips["cells"].cget("text"):
            raise RuntimeError("Home shortcuts or status chips failed")
        for page in (app.laptop_page, app.pinout_page, app.keys_page, app.monitor_page, app.recover_page,
                     app.wire_page, app.selftest_page, app.eeprom_page):
            app.go(page)
            root.update_idletasks()
            if not page.winfo_ismapped() and not page.winfo_manager():
                raise RuntimeError("Combined page did not open")
        app.open_laptop()
        # Laptop battery window: the read rule must keep trying, beep once and stop; the real OS readers must run.
        import laptop_battery, host_battery
        host_tries, host_beeps = [], []
        def fake_laptop():
            host_tries.append(True)
            if len(host_tries) < 3:
                return []
            return [laptop_battery.describe("Battery 1", "Test", "1", "Idle", 80, 57000, 45600, 36480, "Wh", 12100, 212)]
        reader_win = laptop_battery.open_reader(root, reader=fake_laptop, notify=lambda: host_beeps.append(True), interval=0.05)
        deadline = time.time() + 10
        while "Read at" not in reader_win.status.get() and time.time() < deadline:
            root.update()
            time.sleep(0.01)
        if host_beeps != [True] or len(host_tries) != 3:
            raise RuntimeError("Laptop battery read rule failed: tries=%d beeps=%d" % (len(host_tries), len(host_beeps)))
        reader_win.destroy()
        try:   # CI runners have no battery: the driver reader must still run without a coding error
            host_battery.read_windows_ioctl() if os.name == "nt" else host_battery.read_linux()
        except OSError:
            pass
        app.auto_job.set(False)          # the self-test must not write into the user's Documents
        if app.run_diagnosis()["verdict"] != "Pack reads OK" or app.adapter.writes:
            raise RuntimeError("Diagnosis failed")
        app.go(app.summary_page)
        app.filter_part.set("BK03XL")
        if not any("BK03XL" in row["part"] for row in app.pack_rows):
            raise RuntimeError("Pack lookup failed")
        app.filter_part.set("")
        for index in range(len(app.pack_rows)+1):
            app.pack_pick.current(index)
            app.draw_connector()
        for name in profiles.CHOICES:
            app.profile.set(name)
            root.update_idletasks()
            legacy = name == profiles.DEFAULT
            if (app.controller.get() != name or bool(app.legacy_service.winfo_manager()) != legacy
                    or bool(app.alt_service.winfo_manager()) == legacy
                    or name not in app.reset_actions.winfo_children()[0].cget("text")
                    or "SIMULATED" in app.reset_txt.get("1.0", "end")):
                raise RuntimeError("Controller selection failed for " + name)
            if not legacy and name not in app.service_actions.winfo_children()[0].cget("text"):
                raise RuntimeError("Service selection failed for " + name)
            if name in profiles.PFS:
                app.demo_profile()
            if name == profiles.MAKITA:
                app.obi_demo()
            if name in profiles.PFS or name == profiles.MAKITA:
                for view in (app.profile_text, app.alt_text, app.reset_txt):
                    if "SIMULATED" not in view.get("1.0", "end"):
                        raise RuntimeError("Missing demo for " + name)
            if name in profiles.PFS:
                app.demo_profile()
                if "Previous" not in app.reset_txt.get("1.0", "end"):
                    raise RuntimeError("Missing comparison for " + name)
            if name == profiles.DYSON_PIC:
                app.dyson_leds()
                if "32 red blinks" not in app.profile_text.get("1.0", "end"):
                    raise RuntimeError("Missing Dyson LED guide")
            if name == profiles.DYSON_LINE and not hasattr(app, "dyson_btn"):
                raise RuntimeError("Missing Read Dyson button")
        app.profile.set(profiles.DEFAULT)
        app.connect()
        notifications = []
        app._notify_found = lambda: notifications.append(True)
        # Simulate a missing connection on the first probe.
        original = app.adapter.read_word
        attempts = []
        def delayed_read(cmd):
            if cmd == 9:
                attempts.append(cmd)
                if len(attempts) == 1:
                    raise IOError("Simulated missing contact")
            return original(cmd)
        app.adapter.read_word = delayed_read
        def done():
            if not app.reg_busy and len(app.reg_rows) == len(sbs.REGS):
                root.quit()
            else:
                root.after(50,done)
        root.after(10000,root.quit)
        root.after(10,app.toggle_live)
        root.after(60,done)
        root.mainloop()
        if (len(attempts) < 3 or notifications != [True] or app.adapter.writes or
                len(app.reg_rows) != len(sbs.REGS) or app.fields["health"].cget("text") != "100.0 %"
                or app.reg_cont.get() or "Read complete" not in app.sample.cget("text")):
            raise RuntimeError(f"Battery search failed: probes={len(attempts)}, alerts={len(notifications)}, rows={len(app.reg_rows)}, busy={app.reg_busy}, live={app.reg_cont.get()}")
        app.disconnect()
        root.destroy()
        return
    root.mainloop()


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        try:
            main()
        except Exception:
            import traceback
            with open("startup-error.log","w",encoding="utf-8") as log:
                traceback.print_exc(file=log)
            raise SystemExit(1)
    else:
        main()
