"""1.8.1 section pages: Connection setup, Battery service header, Firmware Studio and Preferences.

These pages arrange existing controls and readers; every action button calls an existing backend method.
Adapters that are listed but not implemented are shown as "Not implemented" and cannot be selected.
"""
import tkinter as tk
from tkinter import ttk, messagebox

import bms_adapters as adapters
import bms_profiles as profiles
import connection_catalog as cc
import firmware_library as fwlib
import theme
import ui_kit as kit
from theme import P

# Adapter registry grouped for the Connection menu. Implemented rows point at an existing adapter kind or route;
# proposed rows are only shown, never selectable.
REGISTRY = (
    ("SMBus / I²C adapters", (
        ("sim", "Simulation (no hardware)", "implemented", "Built-in simulated SBS pack"),
        ("cp2112", "CP2112 — Standard Silicon Labs", "implemented", "10C4:EA90 HID factory firmware"),
        ("cp2112", "CP2112 — Non-standard / compatible", "implemented", "89C4:001D, 45EB:1451 or an exact VID:PID entered in Device / port"),
        ("mcp2221", "MCP2221 / MCP2221A", "experimental", "SBS reads only"),
        ("ev2400", "TI EV2300 / EV2400", "implemented", "Windows with TI BQ80xRW runtime"),
        ("diy", "Arduino UNO / ESP32-C3 SMBus bridge", "implemented", "Shubietah bridge firmware v3/v4"),
        ("usbiss", "Devantech USB-ISS", "implemented", "I²C mode, word access"),
    )),
    ("Serial adapters", (
        ("uart", "USB-UART (TTL): CP2102, CH340, FT232 and similar", "implemented", "Smart BMS profiles (JBD, Daly)"),
        ("rs485", "Isolated USB-RS485", "implemented", "JBD, Daly, JK PB, generic FC04 map"),
        ("dyson", "USB-serial 3.3 V listen-only", "implemented", "Dyson V11 / V15 data line"),
        ("obi", "ArduinoOBI LXT fixture", "implemented", "Makita LXT workflow"),
        ("m18", "Milwaukee M18 USB-UART fixture", "external", "External m18-protocol project"),
    )),
    ("CAN / J2534 adapters", (
        ("socketcan", "Linux SocketCAN interface", "implemented", "Bosch PowerPack and Protocol Studio receive"),
        (None, "Tactrix OpenPort 2.0", "proposed", "Not implemented"),
        (None, "Scanmatik 2 / 2 Pro", "proposed", "Not implemented"),
        (None, "VXDIAG / Mini VCI / other J2534", "proposed", "Not implemented"),
    )),
    ("Firmware programmers", (
        ("pico", "Raspberry Pi Pico debug probe (CMSIS-DAP)", "implemented", "Probe firmware setup only"),
        ("cmsis-dap", "CMSIS-DAP / DAPLink", "implemented", "Identify only; no generic updater"),
        ("avr", "Arduino programmer (bridge firmware)", "implemented", "Flashes the Shubietah bridge, not packs"),
        ("pickit", "External PICkit", "external", "Dyson EEPROM files; PICkit software"),
        (None, "SEGGER J-Link / Atmel-ICE", "proposed", "Not implemented"),
    )),
    ("Offline tools", (
        ("sim", "Simulation", "implemented", "No hardware"),
        ("capture", "Import logic analyzer capture (.sr / .lac)", "implemented", "Diagnostics › Vacuum & other packs"),
        ("csv", "Import measurements (CSV)", "implemented", "Smart BMS and custom profiles"),
        ("os", "This computer's battery (Windows / Linux)", "implemented", "Laptop battery reader"),
        ("offline", "Offline firmware analysis", "implemented", "Firmware library and data-flash files"),
    )),
)
TONE = {"implemented": "green", "experimental": "orange", "external": "blue", "proposed": "gray"}
STATE_LABEL = {"implemented": "Supported", "experimental": "Experimental", "external": "External tool",
               "proposed": "Not implemented"}

# Firmware Studio folders: (title, subtitle, test on a catalog/manifest row)
FOLDERS = (
    ("Dyson V6 / V7 / V8", "PIC-based BMS", lambda r: "PIC16" in r.get("chip", "")),
    ("Dyson V10", "Controller-specific firmware (your stock file stays private)", lambda r: "V10" in r.get("model", "")),
    ("Dyson V11 / V15", "Controller-specific firmware", lambda r: "ATSAMD20" in r.get("chip", "")),
    ("Dyson V12", "Compatibility profile", lambda r: "V12" in r.get("model", "")),
    ("Laptop batteries", "TI / Renesas / Sanyo", lambda r: r.get("kind") in ("TI firmware", "OEM utility")),
    ("Makita", "Tool battery controllers", lambda r: "makita" in (r.get("model", "") + r.get("chip", "")).lower()),
    ("Generic BMS", "VESC and other open BMS images", lambda r: "VESC" in r.get("chip", "") or r.get("chip") == "Confirm board"),
)


class SectionsUI:
    # ---- Connection setup ----
    def _connection_setup(self, nb):
        page = self.connection_page = ttk.Frame(nb)
        nb.add(page, text="Connection setup")
        area = kit.ScrollArea(page, on_width=lambda w: self._conn_flow.reflow(w))
        area.pack(fill="both", expand=True)
        root = area.inner
        cols = kit.frame(root)
        cols.pack(fill="x")
        a = kit.Card(cols, pad=14)
        head = kit.frame(a.body)
        head.pack(fill="x")
        kit.icon(head, "connection", 16, P["blue"]).pack(side="left")
        kit.label(head, "1. Communication adapter", 12, "bold").pack(side="left", padx=8)
        kit.label(a.body, "Adapter type is selected in the bar at the top, so Connect works from every page.",
                  9, color=P["text2"], anchor="w", justify="left", wraplength=440).pack(fill="x", pady=(6, 2))
        page.adapter_box = kit.frame(a.body)
        page.adapter_box.pack(fill="x")
        b = kit.Card(cols, pad=14)
        head = kit.frame(b.body)
        head.pack(fill="x")
        kit.icon(head, "battery", 16, P["green"]).pack(side="left")
        kit.label(head, "2. Battery selection", 12, "bold").pack(side="left", padx=8)
        kit.label(b.body, "Controller family, then controller model. Find battery identifies read-only; a profile "
                  "is chosen automatically only on a verified ID.", 9, color=P["text2"], anchor="w",
                  justify="left", wraplength=440).pack(fill="x", pady=(6, 4))
        page.battery_box = kit.frame(b.body)
        page.battery_box.pack(fill="x")
        series = kit.frame(b.body)
        series.pack(fill="x", pady=(6, 0))
        kit.label(series, "Series cells (manual, 0 = from controller only)", 9, color=P["text2"]).pack(side="left")
        ttk.Spinbox(series, from_=0, to=32, width=4, textvariable=self.manual_series,
                    command=self._series_changed).pack(side="left", padx=6)
        saved = kit.frame(b.body)
        saved.pack(fill="x", pady=(8, 0))
        kit.label(saved, "Saved setups", 9, color=P["text2"]).pack(side="left")
        self.saved_pick = ttk.Combobox(saved, state="readonly", width=24)
        self.saved_pick.pack(side="left", padx=6)
        ttk.Button(saved, text="Load", command=self.load_connection_profile).pack(side="left")
        ttk.Button(saved, text="Save current…", command=self.save_connection_profile).pack(side="left", padx=4)
        self._refresh_saved()
        btns = kit.frame(root)
        btns.pack(fill="x", pady=(10, 10))
        btns.columnconfigure(0, weight=1, uniform="b")
        btns.columnconfigure(1, weight=1, uniform="b")
        ttk.Button(btns, text="Find battery", style="BigBlue.TButton", command=self.toggle_live).grid(row=0, column=0, sticky="ew", padx=(0, 5))
        ttk.Button(btns, text="Connect", style="BigGreen.TButton", command=self.connect).grid(row=0, column=1, sticky="ew", padx=(5, 0))
        res = kit.Card(root, pad=14)
        res.pack(fill="x")
        kit.label(res.body, "3. Detection results", 12, "bold", anchor="w").pack(fill="x", pady=(0, 6))
        self.detect_rows = {}
        for key, title in (("adapter", "Adapter connection"), ("comm", "Communication test"),
                           ("maker", "Battery manufacturer"), ("chip", "BMS chip ID"), ("fw", "Firmware version"),
                           ("series", "Series cell count"), ("lock", "Battery lock status"),
                           ("security", "Security mode"), ("pf", "Permanent failure")):
            row = kit.frame(res.body)
            row.pack(fill="x", pady=1)
            kit.label(row, title, 10).pack(side="left")
            badge = kit.Badge(row, "Pending", "gray")
            badge.pack(side="right")
            self.detect_rows[key] = badge
        reg = kit.Card(root, pad=14)
        reg.pack(fill="x", pady=(10, 0))
        self._registry_card(reg.body)
        self._conn_flow = kit.Flow(cols, (a, b), min_width=440, max_cols=2, padx=10, pady=0)
        self.pack_state.subscribe(lambda _s: self._detection_update())
        return page

    def _refresh_saved(self):
        names = sorted((theme.load_settings().get("connection_profiles") or {}))
        self.saved_pick.configure(values=names)
        if names and not self.saved_pick.get():
            self.saved_pick.set(names[0])

    def save_connection_profile(self, name=None):
        from tkinter import simpledialog
        name = name or simpledialog.askstring("Saved setup", "Name for this adapter and controller setup:")
        if not name:
            return None
        data = theme.load_settings().get("connection_profiles") or {}
        data[name.strip()[:40]] = {"adapter": self._kind(), "port": self.selected_port(), "profile": self.profile.get(),
                                   "series": int(self.manual_series.get() or 0)}
        theme.save_settings({"connection_profiles": data})
        self._refresh_saved()
        return data[name.strip()[:40]]

    def load_connection_profile(self, name=None):
        name = name or self.saved_pick.get()
        prof = (theme.load_settings().get("connection_profiles") or {}).get(name)
        if not prof:
            return None
        if self.adapter is not None or self.controller_busy():
            messagebox.showinfo("Saved setup", "Disconnect and stop running tasks before loading a setup.")
            return None
        if prof.get("profile") in profiles.CHOICES:
            self.profile.set(prof["profile"])
        rows = {r[0]: r for r in cc.options(self.profile.get())}
        if prof.get("adapter") in rows:
            self._adapter_cb.set(cc.label(rows[prof["adapter"]]))
            self.adapter_changed()
        if prof.get("port"):
            self.connection_port.set(prof["port"])
        self.manual_series.set(int(prof.get("series") or 0))
        return prof

    def _series_changed(self):
        try:
            theme.save_settings({"series": int(self.manual_series.get())})
        except (OSError, ValueError, tk.TclError):
            pass
        self.dashboard_update(getattr(self, "reg_rows", []) or [])

    def _registry_card(self, body):
        head = kit.frame(body)
        head.pack(fill="x")
        kit.icon(head, "connection", 16, P["blue"]).pack(side="left")
        kit.label(head, "Adapter configuration", 12, "bold").pack(side="left", padx=8)
        kit.label(body, "Every adapter the app supports, by bus. Pick one to use it in the top bar; listed rows "
                  "without support are shown for planning only.", 9, color=P["text2"], anchor="w",
                  justify="left", wraplength=900).pack(fill="x", pady=(4, 6))
        self.registry_rows = []
        for title, rows in REGISTRY:
            kit.label(body, title, 10, "bold", P["text2"], anchor="w").pack(fill="x", pady=(8, 3))
            for kind, name, state, note in rows:
                if kind == "sim" and not theme.show_simulator():
                    continue
                row = kit.frame(body, bg=P["card2"], padx=10, pady=6, cursor="hand2" if state != "proposed" else "")
                row.pack(fill="x", pady=2)
                dot = kit.icon(row, "shield_ok" if state != "proposed" else "question", 14,
                               kit.tone_color(TONE[state]) if state != "proposed" else P["muted"], bg=P["card2"])
                dot.pack(side="left")
                kit.label(row, name, 10, "bold" if state != "proposed" else "normal",
                          P["text"] if state != "proposed" else P["muted"], bg=P["card2"]).pack(side="left", padx=8)
                kit.label(row, note, 9, color=P["muted"], bg=P["card2"]).pack(side="left")
                kit.Badge(row, STATE_LABEL[state], TONE[state]).pack(side="right")
                if state != "proposed":
                    for w in (row, *row.winfo_children()):
                        w.bind("<Button-1>", lambda _e, k=kind, n=name: self.pick_registry(k, n))
                self.registry_rows.append((kind, name, state))

    def pick_registry(self, kind, name):
        """Select an implemented registry row: an adapter kind in the top bar, or open its existing workflow."""
        if kind in dict(adapters.ADAPTERS):
            rows = {r[0]: r for r in cc.options(self.profile.get())}
            if kind not in rows:
                return messagebox.showinfo("Adapter", "%s is not offered for the selected controller (%s). Choose a "
                                           "compatible controller first." % (name, self.profile.get()))
            if self.adapter is not None:
                return messagebox.showinfo("Adapter", "Disconnect the current adapter first.")
            self._adapter_cb.set(cc.label(rows[kind]))
            self.adapter_changed()
            if "Non-standard" in name:
                self.connection_port.focus_set()
                self.status.configure(text="enter VID:PID in Device / port")
            return
        target = {"capture": "pack_links", "socketcan": "studio", "offline": "fw_library", "csv": "profile_frame",
                  "pico": "hwfw_page", "cmsis-dap": "hwfw_page", "avr": "hwfw_page", "os": "laptop_page",
                  "uart": "profile_frame", "rs485": "profile_frame", "obi": "profile_frame", "dyson": "profile_frame",
                  "m18": "profile_frame", "pickit": "profile_frame"}.get(kind)
        page = getattr(self, target, None) if target else None
        if page is not None:
            self.go(page)

    def _detection_update(self):
        if not hasattr(self, "detect_rows"):
            return
        st = self.pack_state
        rec = getattr(self, "identification", None) or {}
        conn = self.adapter is not None
        rows = getattr(self, "last_rows", []) or []
        sim = isinstance(self.adapter, adapters.SimAdapter)
        vals = {
            "adapter": (("Simulated" if sim else "Connected"), "blue" if sim else "green") if conn else ("Not connected", "gray"),
            "comm": (st.get("comm").title() if st.get("comm") != "SBS OK" else "SBS OK",
                     kit.STATE_TONE.get(st.get("comm"), "gray")) if conn else ("Pending", "gray"),
            "maker": ((rec.get("pack_maker") or "Not reported"), "green" if rec.get("pack_maker") else "gray") if rows else ("Pending", "gray"),
            "chip": ((rec.get("device_type") or rec.get("model") or "Unknown"),
                     "green" if rec.get("confidence") == "verified" else "orange" if rec.get("candidates") else "gray") if rows else ("Pending", "gray"),
            "fw": ((rec.get("firmware") or "Not read"), "green" if rec.get("firmware") else "gray") if rows else ("Pending", "gray"),
        }
        series, src = self.series_setting()
        vals["series"] = (("%dS (%s)" % (series, src)) if series else "Not verified", "green" if series else "gray") if rows or series else ("Pending", "gray")
        for key in ("lock", "security", "pf"):
            v = st.get(key)
            vals[key] = (v.title(), kit.STATE_TONE.get(v, "gray")) if conn else ("Pending", "gray")
        for key, badge in self.detect_rows.items():
            badge.set(*vals[key])

    # ---- Battery service header ----
    def _service_header(self, group):
        card = kit.Card(group.extra, pad=14)
        card.pack(fill="x", pady=(4, 0))
        self.svc_title = kit.label(card.body, "Controller not identified", 13, "bold", anchor="w")
        self.svc_title.pack(fill="x")
        self.svc_sub = kit.label(card.body, "Connect and read the battery first", 10, color=P["text2"], anchor="w")
        self.svc_sub.pack(fill="x", pady=(2, 2))
        self.svc_caps = kit.label(card.body, "", 9, color=P["muted"], anchor="w", justify="left", wraplength=900)
        self.svc_caps.pack(fill="x", pady=(0, 6))
        kit.separator(card.body).pack(fill="x", pady=(0, 6))
        grid = kit.frame(card.body)
        grid.pack(fill="x")
        self.svc_badges = {}
        for i, (key, title) in enumerate((("lock", "Battery lock"), ("security", "Security mode"),
                                          ("pf", "Permanent failure"), ("cycles", "Cycle count"))):
            row = kit.frame(grid)
            row.grid(row=i // 2, column=i % 2, sticky="ew", padx=(0, 18) if i % 2 == 0 else 0, pady=2)
            grid.columnconfigure(i % 2, weight=1, uniform="svc")
            kit.label(row, title, 10).pack(side="left")
            if key == "cycles":
                v = kit.label(row, "—", 11, "bold")
                v.pack(side="right")
            else:
                v = kit.Badge(row, "Not connected", "gray")
                v.pack(side="right")
            self.svc_badges[key] = v
        safety = kit.Card(group.extra, pad=10, fill=P["panel"], outline=P["border"])
        safety.pack(fill="x", pady=(8, 0))
        row = kit.frame(safety.body)
        row.pack(fill="x")
        kit.icon(row, "shield_ok", 16, P["green"]).pack(side="left")
        kit.label(row, "Service safety", 11, "bold").pack(side="left", padx=8)
        kit.label(safety.body, "Write operations stay disabled until controller compatibility, battery condition and "
                  "technician authorisation are verified. Automatic detection never writes.", 9, color=P["text2"],
                  anchor="w", justify="left", wraplength=900).pack(fill="x", pady=(4, 0))
        return card

    def _service_states(self):
        if not hasattr(self, "svc_badges"):
            return
        st = self.pack_state
        for key in ("lock", "security", "pf"):
            v = st.get(key)
            self.svc_badges[key].set(v.title(), kit.STATE_TONE.get(v, "gray"))
        rec = getattr(self, "identification", None) or {}
        rows = {r["name"]: r for r in getattr(self, "last_rows", []) or [] if r.get("ok")}
        cyc = rows.get("CycleCount", {}).get("value")
        self.svc_badges["cycles"].configure(text=str(cyc) if cyc is not None else "—")
        model = rec.get("model") if rec.get("confidence") == "verified" else None
        self.svc_title.configure(text=model and ("%s %s" % (rec.get("chip_manufacturer", ""), model)).strip()
                                 or "Selected: " + self.profile.get())
        parts = [rec.get("device_name") or "", ("%dS" % self.series_setting()[0]) if self.series_setting()[0] else "",
                 self._kind().upper() if self.adapter is not None else "not connected"]
        self.svc_sub.configure(text=" · ".join(p for p in parts if p))
        sim = isinstance(self.adapter, adapters.SimAdapter)
        self.service_group.set_badge("Simulation" if sim else "", "blue")
        self.svc_caps.configure(text=self.service_capabilities())

    def service_capabilities(self):
        """What this controller and adapter can do here, so unavailable functions are explained, not hidden."""
        import bms_core as core
        import service_wizard as wz
        model = self.profile.get()
        chip = wz.PROFILE_CHIP.get(model) or ("bq40z50" if model == profiles.DEFAULT else None)
        kind = self._kind()
        parts = []
        if model == profiles.MAKITA:
            parts.append("Makita LXT: OBI read and documented clear-errors workflow")
        elif chip in core.SVC:
            parts.append("Documented service: %s (%s)" % (core.SVC[chip]["name"], core.SVC[chip]["doc"].split(":")[0]))
        elif model in profiles.SPECIAL:
            parts.append("Reference / dedicated workflow only: no write service for this profile")
        else:
            parts.append("No documented write service for this controller: diagnostics are read-only")
        parts.append("Adapter: " + cc.capabilities(model, kind))
        return " · ".join(parts)

    # ---- Firmware Studio landing page ----
    def _firmware_studio(self, nb):
        page = self.studio_page = ttk.Frame(nb)
        nb.add(page, text="Firmware Studio")
        area = kit.ScrollArea(page, on_width=lambda w: self._fw_flow.reflow(w))
        area.pack(fill="both", expand=True)
        root = area.inner
        tiles = kit.frame(root)
        tiles.pack(fill="x")
        made = []
        for icon_name, color, title, cmd in (("refresh", P["blue"], "Check updates", self.fw_check_updates),
                                             ("upload", P["green"], "Import firmware", self.fw_import),
                                             ("download", "#a855f7", "Download library", self.fw_download)):
            card = kit.Card(tiles, pad=10, fill=P["card"])
            inner = kit.frame(card.body, cursor="hand2")
            inner.pack(fill="x")
            ic = kit.icon(inner, icon_name, 18, color)
            ic.pack(pady=(2, 4))
            lab = kit.label(inner, title, 10, "bold")
            lab.pack()
            for w in (card, card.body, inner, ic, lab):
                w.bind("<Button-1>", lambda _e, c=cmd: c())
            made.append(card)
        self._fw_flow = kit.Flow(tiles, made, min_width=180, max_cols=3, padx=8, pady=8)
        self.fw_query = tk.StringVar()
        box = kit.Card(root, pad=8, radius=18, fill=P["card"])
        box.pack(fill="x", pady=(6, 8))
        row = kit.frame(box.body)
        row.pack(fill="x")
        kit.icon(row, "search", 15, P["muted"]).pack(side="left", padx=(6, 6))
        search = tk.Entry(row, textvariable=self.fw_query, font=theme.font(11), bg=P["card"], fg=P["text"],
                          insertbackground=P["text"], relief="flat", highlightthickness=0)
        kit._mark(search)
        search.pack(side="left", fill="x", expand=True, ipady=3)
        hint = kit.label(row, "Search battery, chip or firmware…", 11, color=P["muted"], bg=P["card"])
        hint.place(in_=search, x=2, rely=0.5, anchor="w")
        hint.bind("<Button-1>", lambda _e: search.focus_set())
        self.fw_query.trace_add("write", lambda *_: hint.place_forget() if self.fw_query.get() else
                                hint.place(in_=search, x=2, rely=0.5, anchor="w"))
        self.fw_query.trace_add("write", lambda *_: self._fw_folders())
        self.fw_folder_box = kit.Card(root, pad=8)
        self.fw_folder_box.pack(fill="x")
        self._fw_folders()
        return page

    def _fw_rows(self):
        rows = [dict(r) for r in fwlib.CATALOG]
        for item in fwlib.KNOWN.values() if isinstance(fwlib.KNOWN, dict) else ():
            if isinstance(item, dict):
                rows.append({"model": " ".join(item.get("packs", [])) if isinstance(item.get("packs"), list) else str(item.get("pack", "")),
                             "chip": item.get("chip", ""), "kind": "Bundled"})
        return rows

    def _fw_folders(self):
        body = self.fw_folder_box.body
        for w in body.winfo_children():
            w.destroy()
        q = self.fw_query.get().casefold().strip()
        rows = self._fw_rows()
        shown = 0
        for title, sub, test in FOLDERS:
            hits = [r for r in rows if test(r)]
            text = (title + " " + sub + " " + " ".join(r.get("chip", "") + " " + r.get("model", "") for r in hits)).casefold()
            if q and q not in text:
                continue
            if shown:
                kit.separator(body).pack(fill="x", pady=4)
            shown += 1
            row = kit.frame(body, cursor="hand2", pady=4)
            row.pack(fill="x")
            kit.icon(row, "folder", 18, P["orange"]).pack(side="left", padx=(4, 10))
            txt = kit.frame(row)
            txt.pack(side="left", fill="x", expand=True)
            kit.label(txt, title, 11, "bold", anchor="w").pack(fill="x")
            kit.label(txt, sub, 9, color=P["text2"], anchor="w").pack(fill="x")
            kit.label(row, "%d catalogued" % len(hits) if hits else "no files", 9, color=P["muted"]).pack(side="left", padx=8)
            kit.icon(row, "chevron", 14, P["text2"]).pack(side="right")
            for w in (row, txt, *row.winfo_children(), *txt.winfo_children()):
                w.bind("<Button-1>", lambda _e, t=title: self.go(self.fw_library))
        if not shown:
            kit.label(body, "No folder matches '%s'." % q, 10, color=P["muted"]).pack(anchor="w")

    def fw_check_updates(self):
        self.go(self.updates_page)
        self.upd_check()

    def fw_import(self):
        self.go(self.fw_library)
        try:
            self.fw_library.add()
        except Exception:  # noqa: BLE001
            pass

    def fw_download(self):
        self.go(self.updates_page)
        self.upd_download()

    # ---- Preferences ----
    def _tab_preferences(self, nb):
        page = self.preferences_page = ttk.Frame(nb, padding=4)
        nb.add(page, text="Preferences")
        card = kit.Card(page, pad=14)
        card.pack(fill="x")
        kit.label(card.body, "Appearance", 12, "bold", anchor="w").pack(fill="x")
        self.theme_choice = tk.StringVar(value=theme.P["name"])
        row = kit.frame(card.body)
        row.pack(fill="x", pady=6)
        for value, text in (("dark", "Dark workshop theme"), ("light", "Light theme")):
            ttk.Radiobutton(row, text=text, value=value, variable=self.theme_choice,
                            command=self._theme_changed).pack(side="left", padx=(0, 16))
        kit.label(card.body, "The theme applies the next time the app starts.", 9, color=P["muted"], anchor="w").pack(fill="x")
        kit.label(card.body, "Training", 12, "bold", anchor="w").pack(fill="x", pady=(12, 0))
        self.sim_choice = tk.BooleanVar(value=bool(theme.load_settings().get("show_simulator")))
        ttk.Checkbutton(card.body, text="Show the simulated pack in the adapter list (no hardware, not real measurements)",
                        variable=self.sim_choice, command=self._sim_changed).pack(anchor="w", pady=(6, 0))
        demo = kit.Card(page, pad=14)
        demo.pack(fill="x", pady=(10, 0))
        head = kit.frame(demo.body)
        head.pack(fill="x")
        kit.label(head, "Cell monitor preview", 12, "bold").pack(side="left")
        kit.Badge(head, "Simulation", "blue").pack(side="right")
        kit.label(demo.body, "Sample values only, to check how the monitor adapts to a pack size. Real packs show "
                  "only cells the controller reports.", 9, color=P["text2"], anchor="w", justify="left",
                  wraplength=860).pack(fill="x", pady=(4, 6))
        sizes = (1, 3, 4, 5, 7, 13, 16, 20, 23)
        self.cell_preview = None

        def show(i):
            self.cell_preview.set(__import__("cell_monitor").demo(sizes[i]), "simulation preview")
        pills = kit.PillBar(demo.body, ["%dS" % n for n in sizes], on_select=show)
        pills.pack(fill="x", pady=(0, 8))
        import cell_monitor as cm
        self.cell_preview = cm.CellMonitor(demo.body, title="Battery cell monitor")
        self.cell_preview.pack(fill="x")
        pills.select(5, notify=True)
        return page

    def _sim_changed(self):
        try:
            theme.save_settings({"show_simulator": bool(self.sim_choice.get())})
        except OSError as exc:
            messagebox.showerror("Preferences", str(exc))
        self.update_connection_options()

    def _theme_changed(self):
        try:
            theme.save_settings({"theme": self.theme_choice.get()})
        except OSError as exc:
            messagebox.showerror("Preferences", str(exc))

    def open_help(self):
        page = getattr(self, "help_page", None)
        if page is not None:
            self.go(page)


class LibraryUpdatesMixin:
    """Firmware › Library updates page: check, preview, install, rollback, export and import of the catalogue."""

    def _tab_library_updates(self, nb):
        import fw_updates as fu
        self.fw_updates = getattr(self, "fw_updates", None) or fu.Updates()
        page = self.updates_page = ttk.Frame(nb)
        nb.add(page, text="Library updates")
        card = kit.Card(page, pad=14)
        card.pack(fill="x")
        head = kit.frame(card.body)
        head.pack(fill="x")
        kit.icon(head, "refresh", 16, P["blue"]).pack(side="left")
        kit.label(head, "Firmware library updates", 12, "bold").pack(side="left", padx=8)
        self.upd_badge = kit.Badge(head, "Not checked", "gray")
        self.upd_badge.pack(side="right")
        self.upd_info = kit.label(card.body, "", 10, color=P["text2"], anchor="w", justify="left", wraplength=900)
        self.upd_info.pack(fill="x", pady=(6, 6))
        row = kit.frame(card.body)
        row.pack(fill="x")
        ttk.Button(row, text="Check for library updates", style="Blue.TButton", command=self.upd_check).pack(side="left")
        self.upd_install_btn = ttk.Button(row, text="Install update", style="Green.TButton", state="disabled",
                                          command=self.upd_install)
        self.upd_install_btn.pack(side="left", padx=6)
        ttk.Button(row, text="Roll back", command=self.upd_rollback).pack(side="left")
        ttk.Button(row, text="Download files", command=self.upd_download).pack(side="left", padx=6)
        ttk.Button(row, text="Export library", command=self.upd_export).pack(side="right")
        ttk.Button(row, text="Import bundle", command=self.upd_import).pack(side="right", padx=6)
        self.upd_text = tk.Text(page, height=16, wrap="word", padx=10, pady=8)
        self.upd_text.pack(fill="both", expand=True, pady=(10, 0))
        self.upd_pending = None
        self.upd_refresh()
        return page

    def upd_say(self, text):
        self.upd_text.configure(state="normal")
        self.upd_text.delete("1.0", "end")
        self.upd_text.insert("end", text)
        self.upd_text.configure(state="disabled")

    def upd_refresh(self):
        u = self.fw_updates
        st = u.state()
        hist = st.get("history", [])
        self.upd_info.configure(text="Active catalogue: %s · %d source records (%d bundled with the app, never removed). "
                                     "Private imports and original backups are separate and never published or "
                                     "overwritten. Nothing is ever flashed from here." %
                                     (u.version(), len(u.catalog()), len(u.bundled)))
        lines = ["Installed versions:"] + ["  %s  %s  %s (%s)" % (h["version"], h["installed"], h["trust"], h["detail"])
                                            for h in hist] if hist else ["No catalogue update installed yet."]
        self.upd_say("\n".join(lines))

    def upd_check(self):
        import fw_updates as fu
        try:
            blob = fu.fetch()
            manifest = fu.parse(blob)
            trust, why = fu.verify_signature(manifest)
        except fu.UpdateError as exc:
            self.upd_badge.set("Check failed", "orange")
            return self.upd_say(str(exc))
        pv = self.fw_updates.preview(manifest)
        self.upd_pending = (blob, trust, why)
        new = bool(pv["added"] or pv["changed"]) and not pv["same_version"]
        self.upd_badge.set("Update %s" % pv["version"] if new else "Up to date", "blue" if new else "green")
        self.upd_install_btn.configure(state="normal" if new else "disabled")
        lines = ["Library %s from %s" % (pv["version"], fu.DEFAULT_URL),
                 "Signature: %s (%s)" % (trust, why), "",
                 "New source records: %d" % len(pv["added"])] + ["  + %s %s" % (r.get("chip"), r.get("model", "")) for r in pv["added"]]
        lines += ["Revised records: %d" % len(pv["changed"])] + ["  ~ %s %s" % (r.get("chip"), r.get("model", "")) for r in pv["changed"]]
        lines += ["Kept unchanged: %d" % len(pv["kept"])]
        self.upd_say("\n".join(lines))

    def upd_install(self):
        import fw_updates as fu
        if not self.upd_pending:
            return
        blob, trust, why = self.upd_pending
        if trust != "signed" and not messagebox.askyesno("Library update", "This manifest is unsigned (%s).\nEach "
                                                         "file still has its pinned SHA-256. Install it?" % why, default="no"):
            return
        try:
            manifest, trust, why = self.fw_updates.install(blob, allow_unsigned=True)
        except fu.UpdateError as exc:
            return messagebox.showerror("Library update", str(exc))
        self._merge_catalog()
        self.upd_badge.set("Installed " + manifest["library"], "green")
        self.upd_install_btn.configure(state="disabled")
        self.upd_refresh()

    def upd_rollback(self):
        import fw_updates as fu
        try:
            prev = self.fw_updates.rollback()
        except fu.UpdateError as exc:
            return messagebox.showinfo("Library update", str(exc))
        messagebox.showinfo("Library update", "Active catalogue: " + (prev or "bundled with the app") +
                            "\nRecords added by the newer version stay hidden until you install it again.")
        self.upd_refresh()

    def upd_download(self):
        import fw_updates as fu
        rows = [r for r in self.fw_updates.catalog() if r.get("download_url")]
        if not messagebox.askyesno("Library files", "Download %d public files with pinned hashes into the local "
                                   "cache? Nothing is flashed." % len(rows)):
            return
        try:
            done = self.fw_updates.download_assets(rows)
        except (fu.UpdateError, ValueError, OSError) as exc:
            return messagebox.showerror("Library files", "Stopped: %s\nFiles already verified stay in the cache." % exc)
        messagebox.showinfo("Library files", "%d files verified in %s" % (len(done), self.fw_updates.folder / "files"))

    def upd_export(self):
        from tkinter import filedialog
        path = filedialog.asksaveasfilename(defaultextension=".zip", initialfile="bms-firmware-library.zip")
        if path:
            self.fw_updates.export(path)
            messagebox.showinfo("Library", "Exported the active catalogue and cached files to\n" + path)

    def upd_import(self):
        import fw_updates as fu
        from tkinter import filedialog
        path = filedialog.askopenfilename(filetypes=[("Library bundle", "*.zip")])
        if not path:
            return
        try:
            self.fw_updates.import_bundle(path, allow_unsigned=messagebox.askyesno(
                "Library", "Import an unsigned bundle if it has no trusted signature? Hashes are still checked.",
                default="no"))
        except (fu.UpdateError, OSError, ValueError) as exc:
            return messagebox.showerror("Library", str(exc))
        self._merge_catalog()
        self.upd_refresh()

    def _merge_catalog(self):
        """Make installed update rows visible to the Firmware library page (bundled rows stay as they are)."""
        import fw_updates as fu
        have = {fu.row_key(r) for r in fwlib.CATALOG}
        for r in self.fw_updates.catalog():
            if fu.row_key(r) not in have and r.get("origin", "").startswith("update"):
                fwlib.CATALOG.append({k: v for k, v in r.items() if k != "origin"})
        if hasattr(self, "fw_folder_box"):
            self._fw_folders()
