"""Home page (three common jobs) and the pack status chips under the adapter bar."""
import tkinter as tk
from tkinter import ttk

import bms_profiles as profiles

INK, TEAL, AMBER, BLUE, SLATE = "#16334a", "#006c67", "#b45309", "#1d4ed8", "#475569"
GOOD, WARN, IDLE = ("#15803d", "#e7f6ec"), ("#b45309", "#fdf1e4"), (SLATE, "#e9eff4")
SPREAD_WARN_MV = 50  # same limit the cell replacement service uses for matched cells


class HomeUI:
    # ---- status chips ----
    def _pack_chips(self, bar):
        self.chips = {}
        for key, tip, target in (("cells", "Cells: —", "balance_page"),
                                 ("lock", "Security: —", "service_page"),
                                 ("pf", "PF: —", "reset_page")):
            import theme
            lab = tk.Label(bar, text=tip, bg=theme.P["badge_gray"][0], fg=theme.P["badge_gray"][1], padx=8, pady=3,
                           cursor="hand2", font=theme.font(9, "bold"))
            lab._theme_skip = True
            lab.pack(side="left", padx=(8 if key == "cells" else 2, 2))
            lab.bind("<Button-1>", lambda _, t=target: self.go(getattr(self, t)) if hasattr(self, t) else None)
            self.chips[key] = lab

    def set_chip(self, key, text, state="idle"):
        ps = getattr(self, "pack_state", None)
        if key == "pf" and ps is not None and text in ("PF: clear", "PF: active"):
            ps.set("pf", "CLEAR" if text == "PF: clear" else "ACTIVE", "service read-back (PFStatus)")
            ps._derive_lock("service read-back")
        mirror = getattr(self, "overview_status", {}).get(key)
        if mirror is not None:
            mirror.config(text=text.replace("—", "unknown"))
        if not getattr(self, "chips", None):
            return
        import theme
        pal = theme.P
        bg, fg = {"good": pal["badge_green"], "warn": pal["badge_orange"]}.get(state, pal["badge_gray"])
        self.chips[key].config(text=text, fg=fg, bg=bg)

    def clear_pack_chips(self):
        """New pack or new controller: forget what was read and ask for the authorisation again."""
        self.accepted.set(False)
        self.last_serial = None
        self.job_dir = None
        self.set_chip("cells", "Cells: —")
        self.set_chip("lock", "Security: —")
        self.set_chip("pf", "PF: —")

    def update_cells_chip(self, result):
        serial = result.get("SerialNumber")
        if serial and serial != getattr(self, "last_serial", None):
            if getattr(self, "last_serial", None):
                self.accepted.set(False)        # a different pack answered: authorise it again
                self.set_chip("lock", "Security: —")
                self.set_chip("pf", "PF: —")
            self.last_serial = serial
        mv = []
        for i in range(1, 17):
            text = result.get("Cell%dVoltage" % i, "")
            if text.endswith("mV"):
                try:
                    value = int(text.split()[0])
                except ValueError:
                    continue
                if value > 0:
                    mv.append(value)
        if len(mv) < 2:
            return self.set_chip("cells", "Cells: —")
        spread = max(mv) - min(mv)
        self.set_chip("cells", "%d cells read · spread %d mV" % (len(mv), spread),
                      "warn" if spread > SPREAD_WARN_MV else "good")

    def update_lock_chip(self, mode, op=None):
        """Gauge security mode read-back. Sealed is an access mode, never proof that the battery is locked."""
        text = {"SEALED": "Sealed", "UNSEALED": "Unsealed", "FULL ACCESS": "Full access"}.get(mode, mode or "unknown")
        self.set_chip("lock", "Security: " + text, "good" if mode == "SEALED" else "warn")
        state = getattr(self, "pack_state", None)
        if state is not None:
            state.from_security_read(mode, self.chip.get() if hasattr(self, "chip") else "gauge", op)

    # ---- Home page ----
    def _tab_home(self, nb):
        page = self.home_page = ttk.Frame(nb, padding=(16, 10))
        nb.add(page, text="Home")
        ttk.Label(page, text="What do you want to do with this pack?", style="Heading.TLabel",
                  font=("TkDefaultFont", 15, "bold")).pack(anchor="w")
        ttk.Label(page, text="Pick the adapter above and press Connect (to practise without hardware, turn on the simulated pack in Settings › Preferences). "
                  "Every screen is also in the menu on the left.", foreground=SLATE,
                  wraplength=820).pack(anchor="w", pady=(2, 12))
        row = ttk.Frame(page)
        row.pack(fill="x")
        for col in range(3):
            row.columnconfigure(col, weight=1, uniform="card")
        cards = (
            ("1  Diagnose a pack", "Read-only. Nothing is written to the battery.",
             ("Reads the live data, cells and SBS status", "Plain verdict and the next step",
              "Report saved to the pack's job folder"), TEAL, "Start diagnosis", self.home_diagnose),
            ("2  Service after cell swap", "Writes, after checks and your confirmation.",
             ("For a pack you own or are authorised to repair", "Unseal, PF clear, reset, reseal and test",
              "Every step is read back"), AMBER, "Open service", self.home_service),
            ("3  Charge / capacity test", "Bench power supply and electronic load with hard limits.",
             ("Wake a sleeping pack", "Charge, discharge, live graph and log", "Calibrate and autocycle"),
             BLUE, "Set up test", self.home_charge),
        )
        for col, (title, sub, lines, color, button, call) in enumerate(cards):
            card = tk.Frame(row, bg="white", padx=14, pady=12, highlightthickness=2, highlightbackground=color)
            card.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 5, 0 if col == 2 else 5))
            tk.Label(card, text=title, bg="white", fg=color, anchor="w",
                     font=("TkDefaultFont", 13, "bold")).pack(fill="x")
            tk.Label(card, text=sub, bg="white", fg=SLATE, anchor="w", justify="left",
                     wraplength=225).pack(fill="x", pady=(2, 8))
            for line in lines:
                tk.Label(card, text="•  " + line, bg="white", fg=INK, anchor="w", justify="left",
                         wraplength=225).pack(fill="x")
            tk.Button(card, text=button + "  ▶", command=call, bg=color, fg="white", activebackground=INK,
                      activeforeground="white", relief="flat", padx=10, pady=5,
                      font=("TkDefaultFont", 10, "bold"), cursor="hand2").pack(anchor="w", pady=(12, 0))
        steps = ttk.LabelFrame(page, text="Before you start", padding=10)
        steps.pack(fill="x", pady=(16, 0))
        for text in ("1. Wire the adapter to the pack (USB setup and Wiring buttons at the top right).",
                     "2. Connect, then press Identify SBS device or choose the exact controller.",
                     "3. Tick 'Authorised for this pack' only for a pack you own or are authorised to service. "
                     "Untick it before the next pack."):
            ttk.Label(steps, text=text, wraplength=800).pack(anchor="w", pady=1)
        self.recent_box = ttk.LabelFrame(page, text="Recent jobs", padding=10)
        self.recent_box.pack(fill="x", pady=(12, 0))

    def home_diagnose(self):
        self.go(self.diagnosis_page)
        self.run_diagnosis()

    def home_service(self):
        self.open_wizard()

    def home_charge(self):
        self.go(self.scpi_page)
