"""battery-BMS-Analyzer — Autocycle calibration: charge -> rest -> discharge -> rest -> charge, N times (EXPERIMENTAL).

Exercises the pack through its own charge/discharge limits so the gauge can learn a new FullChargeCapacity. It only drives your
bench PSU / electronic load within the ceilings you set; it never forces current into a protected pack, never writes to the
gauge (no calibration data is written), and every limit breach switches BOTH instruments OFF and ends the run.

Pure logic: the GUI supplies the instruments, a pack reader and a clock, so it is testable with fakes.
"""
import bms_core as core

PHASES = ["charge", "rest", "discharge", "rest", "charge"]


class Autocycle:
    def __init__(self, psu, load, read_pack, cycles=1, charge_a=1.0, discharge_a=1.0, vmax_mv=16800, vmin_mv=12000,
                 tmax_c=45.0, rest_s=7200, phase_max_s=6 * 3600, taper_ma=150, clock=None, read_fcc=None, inst_fault=None):
        if not (1 <= int(cycles) <= 10):
            raise ValueError("cycles must be 1..10")
        if charge_a <= 0 or discharge_a <= 0:
            raise ValueError("currents must be positive")
        self.psu, self.load, self.read_pack = psu, load, read_pack
        self.cycles, self.charge_a, self.discharge_a = int(cycles), charge_a, discharge_a
        self.vmax_mv, self.vmin_mv, self.tmax_c = int(vmax_mv), int(vmin_mv), tmax_c
        self.rest_s, self.phase_max_s, self.taper_ma = rest_s, phase_max_s, taper_ma
        import time
        self.clock = clock or time.monotonic
        self.read_fcc = read_fcc
        self.inst_fault = inst_fault   # optional callable -> text when the charge/discharge hardware has tripped
        self.seq = [p for _ in range(self.cycles) for p in PHASES]
        self.idx = -1
        self.state = "idle"            # idle | running | done | aborted
        self.t_phase = None
        self.t_last = None
        self.mah = 0.0                 # capacity counted in the current discharge
        self.discharge_mah = []        # one entry per finished discharge
        self.fcc_before = self.fcc_after = None
        self.log = []

    # ---- helpers ----
    def _off(self):
        for fn in (lambda: self.psu.output(False), lambda: self.load.input(False)):
            try:
                fn()
            except Exception:  # noqa: BLE001
                pass

    def _say(self, t):
        self.log.append(t)
        return t

    def _enter(self, i):
        self._off()
        self.idx = i
        ph = self.seq[i]
        self.t_phase = self.clock()
        self.t_last = self.t_phase
        n = "cycle %d/%d" % (i // len(PHASES) + 1, self.cycles)
        if ph == "charge":
            self.psu.set_current(self.charge_a)                       # raises over the instrument's own ceiling
            self.psu.set_voltage(self.vmax_mv / 1000.0)
            self.psu.output(True)
        elif ph == "discharge":
            self.mah = 0.0
            self.load.set_mode("CC")
            self.load.set_current(self.discharge_a)
            self.load.input(True)
        return self._say("%s: %s" % (n, ph))

    def start(self):
        if self.read_fcc:
            self.fcc_before = self.read_fcc()
        self.state = "running"
        return self._enter(0)

    def stop(self, why="stopped by user"):
        self._off()
        if self.state == "running":
            self.state = "aborted"
        return self._say(why)

    def phase(self):
        return self.seq[self.idx] if 0 <= self.idx < len(self.seq) else None

    def step(self):
        """One poll. Returns a list of event strings (empty when nothing changed)."""
        if self.state != "running":
            return []
        now = self.clock()
        ev = []
        if self.inst_fault and self.phase() != "rest":
            why = self.inst_fault()
            if why:
                ev.append(self.stop("SAFETY STOP: power board tripped: %s" % why))
                return ev
        pk = self.read_pack() or {}
        alerts = core.check_limits(pk, {"vmax_mv": self.vmax_mv + 50, "tmax_c": self.tmax_c})
        if alerts:
            ev.append(self.stop("SAFETY STOP: " + "; ".join(alerts)))
            return ev
        ph = self.phase()
        dt = now - self.t_last
        self.t_last = now
        cur = pk.get("current_ma")
        if ph == "discharge" and cur is not None:
            self.mah += abs(cur) * dt / 3600.0
        elapsed = now - self.t_phase
        done = None
        v, soc = pk.get("voltage_mv"), pk.get("rsoc")
        cells = [c for c in (pk.get("cells_mv") or []) if c]
        if ph == "charge":
            if soc is not None and soc >= 100:
                done = "gauge reports 100%"
            elif v is not None and v >= self.vmax_mv - 20 and cur is not None and 0 <= cur <= self.taper_ma and elapsed > 60:
                done = "charge current tapered to %d mA at the voltage limit" % cur
        elif ph == "discharge":
            low = (v is not None and v <= self.vmin_mv) or (cells and min(cells) <= self.vmin_mv / max(1, len(cells)))
            if soc is not None and soc <= 0:
                done = "gauge reports 0%"
            elif low:
                done = "reached the minimum voltage you set"
            elif cur is not None and abs(cur) < 20 and elapsed > 60:
                done = "pack stopped delivering current (its own cut-off)"
        elif ph == "rest":
            if elapsed >= self.rest_s:
                done = "rest finished"
        if done is None and ph != "rest" and elapsed >= self.phase_max_s:
            done = "phase time limit reached"
        if done:
            ev.append(self._say("%s ended: %s" % (ph, done)))
            if ph == "discharge":
                self.discharge_mah.append(round(self.mah))
                ev.append(self._say("measured discharge capacity: %d mAh" % round(self.mah)))
            if self.idx + 1 >= len(self.seq):
                self._off()
                self.state = "done"
                if self.read_fcc:
                    self.fcc_after = self.read_fcc()
                ev.append(self._say("autocycle finished"))
            else:
                ev.append(self._enter(self.idx + 1))
        return ev

    def report(self, design_mah=None):
        L = ["Autocycle: %d cycle(s), state %s" % (self.cycles, self.state)]
        L += ["Measured discharge capacity per cycle (mAh): %s" % (", ".join(str(x) for x in self.discharge_mah) or "none yet")]
        L.append("FullChargeCapacity before: %s, after: %s" % (self.fcc_before, self.fcc_after))
        if design_mah and self.discharge_mah:
            L.append("Last measured capacity is %.0f%% of design (%s mAh)" % (100.0 * self.discharge_mah[-1] / design_mah, design_mah))
        L.append("If a phase ended on an error the gauge's value stays as it was. This run wrote nothing to the gauge.")
        return "\n".join(L)
