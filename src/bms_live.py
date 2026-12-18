"""battery-BMS-Analyzer — live strip-chart data and extra stop conditions for the Charge / Discharge tab (pure logic).

Layout idea only (curves with min/current/max readouts, pause, clear, reset min/max, stop conditions). The stop conditions
can only turn the instrument OFF; nothing here raises current or touches a protection.
"""
CURVES = [("Battery voltage", "V", "#2563eb"), ("Battery current", "A", "#dc2626"), ("Cell 1", "V", "#16a34a"),
          ("Cell 2", "V", "#9333ea"), ("Cell 3", "V", "#ea580c"), ("Cell 4", "V", "#0891b2")]


class Series:
    def __init__(self, name, unit, color, maxlen=3600):
        self.name, self.unit, self.color, self.maxlen = name, unit, color, maxlen
        self.pts = []                 # (t seconds, value)
        self.min = self.max = self.cur = None

    def add(self, t, v):
        if v is None:
            return
        self.pts.append((t, v))
        if len(self.pts) > self.maxlen:
            del self.pts[0]
        self.cur = v
        self.min = v if self.min is None else min(self.min, v)
        self.max = v if self.max is None else max(self.max, v)

    def reset_minmax(self):
        self.min = self.max = self.cur

    def clear(self):
        self.pts, self.min, self.max, self.cur = [], None, None, None


class Live:
    def __init__(self):
        self.series = [Series(*c) for c in CURVES]
        self.paused = False

    def add_sample(self, t, s):
        """s: dict from the test loop: voltage_mv, current_ma, cells_mv (list), plus inst_volts/inst_amps as fallback.
        While paused, new samples are not drawn or recorded here (the test's own log keeps running)."""
        if self.paused:
            return
        v = s.get("voltage_mv")
        i = s.get("current_ma")
        self.series[0].add(t, v / 1000.0 if v is not None else s.get("inst_volts"))
        self.series[1].add(t, i / 1000.0 if i is not None else s.get("inst_amps"))
        cells = s.get("cells_mv") or []
        for n in range(4):
            self.series[2 + n].add(t, cells[n] / 1000.0 if n < len(cells) and cells[n] else None)

    def reset_minmax(self):
        for x in self.series:
            x.reset_minmax()

    def clear(self):
        for x in self.series:
            x.clear()

    def readout(self):
        f = lambda x: "-" if x is None else "%.3f" % x
        return [(x.name, f(x.min), f(x.cur), f(x.max), x.unit) for x in self.series]


STOP_FIELDS = [("soc", "Target SoC (%)", ""), ("tmax", "Max temperature (C)", "45"), ("tsec", "Max time (min)", "180"),
               ("cmin", "Min cell voltage (mV)", ""), ("cmax", "Max cell voltage (mV)", "4250"), ("imax", "Max current (mA)", "")]


def parse_stops(vals):
    """vals: {key: text}. Blank = not used. -> dict of floats; raises ValueError naming the field."""
    out = {}
    for key, label, _ in STOP_FIELDS:
        t = (vals.get(key) or "").strip()
        if t:
            try:
                out[key] = float(t)
            except ValueError:
                raise ValueError("%s must be a number" % label)
            if out[key] < 0:
                raise ValueError("%s must not be negative" % label)
    return out


def stop_alerts(sample, mode, stops, elapsed_s):
    """Extra stop reasons (list of text). Charge stops at target SoC (>=), discharge at target SoC (<=)."""
    a = []
    soc = sample.get("rsoc")
    if "soc" in stops and soc is not None:
        if (mode == "charge" and soc >= stops["soc"]) or (mode == "discharge" and soc <= stops["soc"]):
            a.append("target SoC %g%% reached (now %s%%)" % (stops["soc"], soc))
    if "tmax" in stops and sample.get("temp_c") is not None and sample["temp_c"] >= stops["tmax"]:
        a.append("temperature %.1f C >= %g C" % (sample["temp_c"], stops["tmax"]))
    if "tsec" in stops and elapsed_s >= stops["tsec"] * 60:
        a.append("max time %g min reached" % stops["tsec"])
    cells = [c for c in (sample.get("cells_mv") or []) if c]
    if cells:
        if "cmax" in stops and max(cells) >= stops["cmax"]:
            a.append("a cell reached %d mV (max %g)" % (max(cells), stops["cmax"]))
        if "cmin" in stops and min(cells) <= stops["cmin"]:
            a.append("a cell fell to %d mV (min %g)" % (min(cells), stops["cmin"]))
    if "imax" in stops and sample.get("current_ma") is not None and abs(sample["current_ma"]) >= stops["imax"]:
        a.append("current %d mA >= %g mA" % (abs(sample["current_ma"]), stops["imax"]))
    return a
