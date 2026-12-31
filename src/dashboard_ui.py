"""Overview dashboard (1.8.1): large value cards, independent security & status, chip identification and the
dynamic cell monitor. It only presents readings that the existing readers produced; it sends nothing itself.
"""
import re
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import bms_sbs as sbs
import cell_monitor as cm
import chip_identify as cid
import ui_kit as kit
from bms_adapters import SimAdapter
from theme import P

DASH = "—"
STATUS_ROWS = (("lock", "Battery lock", {"LOCKED": "lock", "UNLOCKED": "unlock"}, "lock"),
               ("security", "Security mode", {"SEALED": "shield", "UNSEALED": "shield_ok", "FULL ACCESS": "key"}, "shield"),
               ("pf", "Permanent failure", {}, "shield_warn"),
               ("path", "Charging / discharging", {}, "bolt"),
               ("comm", "Communication", {}, "pulse"))


def _numbers(rows):
    good = {r["name"]: r for r in rows or () if r.get("ok") and (r.get("raw") != 65535 or r.get("kind") == "sword")}
    return {k: r.get("value") for k, r in good.items()}, good


def bus_speed(detail):
    """Bus clock from the adapter's own probe text ('clock 100000 Hz', '100 kHz'); None when not reported."""
    m = re.search(r"clock\s+(\d+)\s*Hz", detail or "", re.I)
    if m:
        hz = int(m.group(1))
        return "%g kHz" % (hz / 1000)
    m = re.search(r"(\d+(?:\.\d+)?)\s*kHz", detail or "", re.I)
    return (m.group(1) + " kHz") if m else None


class DashboardUI:
    def _tab_dashboard(self, nb):
        page = self.dashboard_page = ttk.Frame(nb)
        nb.add(page, text="Battery overview")
        area = kit.ScrollArea(page, on_width=self._dash_reflow)
        area.pack(fill="both", expand=True)
        root = self.dash_root = area.inner
        self.dash = {}
        # connection line + main actions
        self.dash_line = kit.label(root, "Not connected · choose an adapter in Connection", 10, color=P["text2"], anchor="w")
        self.dash_line.pack(fill="x", pady=(0, 8))
        actions = kit.frame(root)
        actions.pack(fill="x", pady=(0, 10))
        actions.columnconfigure(0, weight=1, uniform="a")
        actions.columnconfigure(1, weight=1, uniform="a")
        self.dash_find = ttk.Button(actions, text="Find battery", style="BigBlue.TButton", command=self.toggle_live)
        self.dash_find.grid(row=0, column=0, sticky="ew", padx=(0, 5))
        ttk.Button(actions, text="Read all", style="BigGreen.TButton", command=self.do_read).grid(row=0, column=1, sticky="ew", padx=(5, 0))
        # value cards
        cards = kit.frame(root)
        cards.pack(fill="x")
        made = []
        for key, title, color, meter in (("Voltage", "Pack voltage", P["blue"], False),
                                         ("CycleCount", "Cycle count", P["orange"], False),
                                         ("RelativeStateOfCharge", "Charge (SOC)", P["red"], True),
                                         ("health", "Health (SOH)", P["orange"], True),
                                         ("Current", "Current", P["text"], False),
                                         ("Temperature", "Temperature", P["text"], False),
                                         ("capacity", "Full charge / design", P["text"], False),
                                         ("RemainingCapacity", "Remaining capacity", P["text"], False)):
            card = kit.Card(cards, pad=12)
            kit.label(card.body, title, 10, color=P["text2"], anchor="w").pack(fill="x")
            value = kit.label(card.body, DASH, 22 if len(made) < 4 else 15, "bold", P["muted"], anchor="w")
            value.base_color = color
            value.pack(fill="x", pady=(2, 0))
            bar = None
            if meter:
                bar = kit.Meter(card.body, height=8)
                bar.pack(fill="x", pady=(8, 0))
            self.dash[key] = (value, bar)
            made.append(card)
        self.dash_cards = kit.Flow(cards, made, min_width=230, max_cols=4, padx=10, pady=10)
        # two columns below: status + identification | cells + identity
        cols = self.dash_cols = kit.frame(root)
        cols.pack(fill="x", pady=(2, 0))
        self.dash_status_card = self._dash_status(cols)
        self.dash_id_card = self._dash_identity(cols)
        cells = kit.Card(cols, pad=14)
        self.cell_monitor = cm.CellMonitor(cells.body)
        self.cell_monitor.pack(fill="x")
        self.dash_cells_card = cells
        self.dash_pack_card = self._dash_pack(cols)
        self.dash_flow = kit.Flow(cols, (self.dash_status_card, self.dash_cells_card, self.dash_id_card,
                                         self.dash_pack_card), min_width=470, max_cols=2, padx=10, pady=10)
        self.pack_state.subscribe(self._dash_states)
        return page

    def _dash_reflow(self, width):
        self.dash_cards.reflow(width)
        self.dash_flow.reflow(width)

    def _dash_status(self, parent):
        card = kit.Card(parent, pad=14)
        kit.label(card.body, "Battery security & status", 12, "bold", anchor="w").pack(fill="x", pady=(0, 6))
        self.dash_state_rows = {}
        for i, (key, title, icons, default_icon) in enumerate(STATUS_ROWS):
            if i:
                kit.separator(card.body).pack(fill="x", pady=5)
            row = kit.frame(card.body)
            row.pack(fill="x")
            ic = kit.icon(row, default_icon, 16, P["text2"])
            ic.pack(side="left")
            kit.label(row, title, 10).pack(side="left", padx=8)
            badge = kit.Badge(row, "Not connected", "gray")
            badge.pack(side="right")
            self.dash_state_rows[key] = (ic, badge, icons, default_icon)
        self.dash_state_note = kit.label(card.body, "", 8, color=P["muted"], anchor="w", justify="left", wraplength=420)
        self.dash_state_note.pack(fill="x", pady=(8, 0))
        return card

    def _dash_identity(self, parent):
        card = kit.Card(parent, pad=14)
        head = kit.frame(card.body)
        head.pack(fill="x")
        kit.label(head, "Controller identification", 12, "bold").pack(side="left")
        self.dash_conf = kit.Badge(head, "Not read", "gray")
        self.dash_conf.pack(side="right")
        grid = kit.frame(card.body)
        grid.pack(fill="x", pady=(8, 4))
        grid.columnconfigure(1, weight=1)
        self.dash_id = {}
        for r, (key, title) in enumerate((("chip_manufacturer", "Chip manufacturer"), ("model", "Model / revision"),
                                          ("device_type", "Raw device ID"), ("firmware", "Firmware"),
                                          ("protocol", "Protocol"), ("bus_address", "Bus address"),
                                          ("candidates", "Candidates"))):
            kit.label(grid, title, 9, color=P["text2"], anchor="w").grid(row=r, column=0, sticky="w", pady=1)
            v = kit.label(grid, DASH, 9, "bold", anchor="e", justify="right", wraplength=260)
            v.grid(row=r, column=1, sticky="e", pady=1)
            self.dash_id[key] = v
        self.dash_evidence = kit.label(card.body, "", 8, color=P["muted"], anchor="w", justify="left", wraplength=430)
        self.dash_evidence.pack(fill="x", pady=(4, 6))
        btns = kit.frame(card.body)
        btns.pack(fill="x")
        ttk.Button(btns, text="Confirm chip ID…", command=self.reg_chip).pack(side="left")
        ttk.Button(btns, text="Chip guide", command=self.chip_guide).pack(side="left", padx=4)
        ttk.Button(btns, text="Pinout", command=lambda: self.go(self.pinout_page)).pack(side="left")
        ttk.Button(btns, text="Export ID", command=self.export_identification).pack(side="right")
        return card

    def _dash_pack(self, parent):
        card = kit.Card(parent, pad=14)
        kit.label(card.body, "Battery identity", 12, "bold", anchor="w").pack(fill="x", pady=(0, 6))
        grid = kit.frame(card.body)
        grid.pack(fill="x")
        grid.columnconfigure(1, weight=1)
        self.dash_pack = {}
        for r, (key, title) in enumerate((("ManufacturerName", "Pack maker"), ("DeviceName", "Device name"),
                                          ("DeviceChemistry", "Chemistry"), ("SerialNumber", "Serial"),
                                          ("ManufactureDate", "Built"), ("DesignCapacity", "Design capacity"),
                                          ("DesignVoltage", "Rated voltage"))):
            kit.label(grid, title, 9, color=P["text2"], anchor="w").grid(row=r, column=0, sticky="w", pady=1)
            v = kit.label(grid, DASH, 9, "bold", anchor="e")
            v.grid(row=r, column=1, sticky="e", pady=1)
            self.dash_pack[key] = v
        return card

    # ---- updates ----
    def _dash_states(self, state):
        if not hasattr(self, "dash_state_rows"):
            return
        notes = []
        for key, (ic, badge, icons, default_icon) in self.dash_state_rows.items():
            value = state.get(key)
            tone = kit.STATE_TONE.get(value, "gray")
            badge.set(value.title() if value not in ("SBS OK",) else value, tone)
            ic.delete("all")
            kit.draw_icon(ic, icons.get(value, default_icon), 1, 1, 16, kit.tone_color(tone) if tone != "gray" else P["text2"])
            if state.evidence.get(key):
                notes.append("%s: %s" % (dict((k, t) for k, t, *_ in STATUS_ROWS)[key], state.evidence[key]))
        self.dash_state_note.configure(text="\n".join(notes) or "States stay Unknown until the controller reports them. "
                                       "Sealed is a gauge access mode and never means locked.")
        self.dash_update_line()

    def dash_update_line(self):
        if not hasattr(self, "dash_line"):
            return
        group = getattr(self, "overview_group", None)
        if self.adapter is None:
            self.dash_line.configure(text="Not connected · choose an adapter in Connection")
            if group:
                group.set_badge("Not connected", "gray")
            return
        detail = getattr(self, "adapter_detail", "")
        name = self._kind().upper() if hasattr(self, "_adapter_cb") else "adapter"
        sim = isinstance(self.adapter, SimAdapter)
        speed = bus_speed(detail) or ("bus speed not reported" if not sim else "simulated bus")
        self.dash_line.configure(text="%s · SMBus · %s" % ("Simulated pack" if sim else name, speed))
        if group:
            comm = self.pack_state.get("comm")
            group.set_badge("Simulation" if sim else "Connected", "blue" if sim else "green" if comm in ("SBS OK", "CONNECTED") else "orange")

    def dashboard_update(self, rows):
        if not hasattr(self, "dash"):
            return
        self.last_rows = list(rows or [])
        nums, good = _numbers(rows)
        fmt = {}
        if "Voltage" in nums:
            fmt["Voltage"] = ("%.2f V" % (nums["Voltage"] / 1000), None)
        if "CycleCount" in nums:
            n = nums["CycleCount"]
            fmt["CycleCount"] = ("%d" % n, None)
        rsoc = nums.get("RelativeStateOfCharge")
        if isinstance(rsoc, int) and 0 <= rsoc <= 100:
            fmt["RelativeStateOfCharge"] = ("%d%%" % rsoc, rsoc / 100)
        health = sbs.health_estimate(nums.get("FullChargeCapacity"), nums.get("DesignCapacity"))["pct"]
        if health is not None:
            fmt["health"] = ("%.1f%%" % health, min(1, health / 100))
        if "Current" in nums:
            fmt["Current"] = ("%.3f A" % (nums["Current"] / 1000), None)
        if "Temperature" in nums:
            fmt["Temperature"] = ("%.1f °C" % nums["Temperature"], None)
        mode = nums.get("BatteryMode")
        unit = "mAh" if mode is None or not mode & 0x8000 else "0 mWh"
        if nums.get("FullChargeCapacity") is not None and nums.get("DesignCapacity"):
            fmt["capacity"] = ("%d / %d %s" % (nums["FullChargeCapacity"], nums["DesignCapacity"], unit), None)
        if nums.get("RemainingCapacity") is not None:
            fmt["RemainingCapacity"] = ("%d %s" % (nums["RemainingCapacity"], unit), None)
        for key, (label, bar) in self.dash.items():
            text, frac = fmt.get(key, (DASH, None))
            label.configure(text=text, fg=label.base_color if text != DASH else P["muted"])
            if key == "RelativeStateOfCharge" and frac is not None:
                color = P["red"] if frac < 0.2 else P["orange"] if frac < 0.5 else P["green"]
                label.configure(fg=color)
            elif key == "health" and frac is not None:
                color = P["red"] if frac < 0.6 else P["orange"] if frac < 0.8 else P["green"]
                label.configure(fg=color)
            elif key == "CycleCount" and text != DASH:
                label.configure(fg=P["orange"] if nums["CycleCount"] >= 500 else P["text"])
            else:
                color = None
            if bar is not None:
                bar.set(frac, color if frac is not None else None)
        for key, label in self.dash_pack.items():
            r = good.get(key)
            text = DASH
            if r is not None:
                text = str(r.get("text") or DASH)
                if key == "DesignCapacity":
                    text += " " + unit
                if key == "DesignVoltage":
                    text = "%.2f V" % (r["value"] / 1000)
            label.configure(text=text)
        # cells: series count only from a verified source or the manual setting
        series, src = self.series_setting()
        chem = str(nums.get("DeviceChemistry") or "li-ion")
        cells = cm.from_sbs_rows(rows, series=series, series_source=src, chemistry=chem) if rows else cm.CellSet()
        self.cell_monitor.set(cells, "Simulated readings" if isinstance(self.adapter, SimAdapter) and rows else "")
        # identification
        if rows:
            total = len(rows)
            self.pack_state.pack_serial(str(nums.get("SerialNumber") or ""))
            self.pack_state.sbs_answer(len(good), total, isinstance(self.adapter, SimAdapter))
        self.update_identification(rows)

    def series_setting(self):
        """(series count, source) from the manual setting; None when not configured (never from pack voltage)."""
        value = getattr(self, "manual_series", None)
        n = value.get() if value is not None else 0
        return (n, "manual setting") if n else (None, "")

    def update_identification(self, rows=None):
        rows = rows if rows is not None else getattr(self, "reg_rows", None) or []
        ident = getattr(self, "pack_identity", {}) or {}
        ti = None
        if ident.get("device_type"):
            ti = {"DeviceType": ident["device_type"].replace("0x", ""),
                  "FirmwareVersion": ident.get("version", "").replace("FW 0x", "")}
        rec = cid.identify(rows, ti_ids=ti, adapter_name=self._kind() if hasattr(self, "_adapter_cb") else "",
                           selected_profile=self.profile.get(), chip_db_hint=ident.get("chip") or None)
        self.identification = rec
        # A profile is chosen automatically only for a verified (documented) raw-ID match, once per pack.
        if (rec.get("auto_select") and rec.get("profile") and rec["profile"] != self.profile.get()
                and getattr(self, "_auto_profile_for", None) != rec.get("device_type")
                and not self.controller_busy()):
            self._auto_profile_for = rec.get("device_type")
            self.profile.set(rec["profile"])
            rec["evidence"].append("profile selected automatically: " + rec["profile"])
        tone = {"verified": "green", "likely": "blue", "hint": "orange"}.get(rec["confidence"], "gray")
        self.dash_conf.set({"verified": "Verified ID", "hint": "Hint only", "likely": "Likely"}.get(rec["confidence"],
                           "Not read" if not rows else "Unknown"), tone)
        for key, label in self.dash_id.items():
            value = rec.get(key)
            if key == "model" and rec.get("revision"):
                value = "%s %s" % (value, rec["revision"])
            if key == "candidates":
                value = ", ".join(value) if value else ("none" if rows else DASH)
            label.configure(text=value or DASH)
        self.dash_evidence.configure(text=("Evidence: " + "; ".join(rec["evidence"])) if rec["evidence"] else
                                     "Identification reads only; it never writes, unseals or resets.")
        for hook in ("_detection_update", "_service_states"):
            if hasattr(self, hook):
                getattr(self, hook)()
        return rec

    def export_identification(self):
        rec = getattr(self, "identification", None) or self.update_identification()
        path = filedialog.asksaveasfilename(defaultextension=".json", initialfile="controller_id.json")
        if path:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(cid.export_text(rec))
            messagebox.showinfo("Controller identification", "Saved raw identification evidence to\n" + path)
