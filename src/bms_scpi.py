"""battery-BMS-Analyzer — SCPI control of a programmable PSU and electronic load.

For CONTROLLED charge / discharge TESTING of a pack on a bench, with logging and hard limit enforcement.

SAFETY (this is bench-equipment control, NOT a way around the pack's protection):
  * This drives EXTERNAL bench gear (a programmable power supply to charge, an electronic load to discharge).
    It never talks to the pack's protection and never overrides it.
  * Every set-current and set-voltage is CLAMPED to a ceiling you configure; a command that asks for more is
    refused. A test step that reads past a stop limit turns the output/input OFF immediately.
  * There is no "force" path. If the pack's own protection opens, the test simply reads the result and stops.

Transports (lazy-imported so the app runs without them):
  * SocketTransport  — LXI / raw-socket SCPI over TCP (default port 5025). Uses the stdlib `socket`.
  * SerialTransport  — SCPI over a serial/USB-TMC-to-serial link. Needs `pyserial`.
  * FakeTransport    — a simulated PSU+load for the tests and the demo (no hardware).

The SCPI command set below is the common/standard one (SCPI 1999: VOLT, CURR, OUTP, MEAS:..?, FUNC, INP).
Some instruments differ; the command strings are in one place here so a profile can override them.
"""
import time


# ---- transports -----------------------------------------------------------------------------------
class SocketTransport:
    def __init__(self, host, port=5025, timeout=3.0):
        import socket
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.settimeout(timeout)

    def write(self, line):
        self.sock.sendall((line + "\n").encode("ascii"))

    def query(self, line):
        self.write(line)
        buf = b""
        while not buf.endswith(b"\n"):
            chunk = self.sock.recv(256)
            if not chunk:
                break
            buf += chunk
        return buf.decode("ascii", "replace").strip()

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass


class SerialTransport:
    def __init__(self, port, baud=9600, timeout=3.0):
        import serial  # pyserial
        self.ser = serial.Serial(port, baud, timeout=timeout)

    def write(self, line):
        self.ser.write((line + "\n").encode("ascii"))

    def query(self, line):
        self.write(line)
        return self.ser.readline().decode("ascii", "replace").strip()

    def close(self):
        try:
            self.ser.close()
        except Exception:
            pass


class FakeTransport:
    """A simulated PSU + electronic load that answers standard SCPI. For tests and the demo only."""
    def __init__(self, idn="FAKE,PSU-LOAD,0,1.0"):
        self.idn = idn
        self.volt_set = 0.0
        self.curr_set = 0.0
        self.output = False
        self.func = "CURR"
        self.log = []

    def write(self, line):
        self.log.append(line)
        parts = line.strip().split()
        head = parts[0].upper()
        if head in ("VOLT", "SOUR:VOLT") and len(parts) > 1:
            self.volt_set = float(parts[1])
        elif head in ("CURR", "SOUR:CURR") and len(parts) > 1:
            self.curr_set = float(parts[1])
        elif head in ("OUTP", "INP") and len(parts) > 1:
            self.output = parts[1].upper() in ("ON", "1")
        elif head == "FUNC" and len(parts) > 1:
            self.func = parts[1].upper()

    def query(self, line):
        self.write(line)
        u = line.strip().upper()
        if u.startswith("*IDN?"):
            return self.idn
        if "MEAS:VOLT" in u:
            return "%.4f" % (self.volt_set if self.output else 0.0)
        if "MEAS:CURR" in u:
            return "%.4f" % (self.curr_set if self.output else 0.0)
        return "0"

    def close(self):
        pass


# ---- instruments ----------------------------------------------------------------------------------
class Instrument:
    def __init__(self, transport):
        self.t = transport

    def idn(self):
        return self.t.query("*IDN?")

    def close(self):
        self.t.close()


class Psu(Instrument):
    """Programmable power supply (charge source)."""
    def __init__(self, transport, v_ceiling=None, i_ceiling=None):
        super().__init__(transport)
        self.v_ceiling = v_ceiling     # hard limits the operator sets; set_* refuses to exceed them
        self.i_ceiling = i_ceiling

    def set_voltage(self, volts):
        if self.v_ceiling is not None and volts > self.v_ceiling:
            raise ValueError("voltage %.3f V exceeds the configured ceiling %.3f V" % (volts, self.v_ceiling))
        self.t.write("VOLT %.4f" % volts)

    def set_current(self, amps):
        if self.i_ceiling is not None and amps > self.i_ceiling:
            raise ValueError("current %.3f A exceeds the configured ceiling %.3f A" % (amps, self.i_ceiling))
        self.t.write("CURR %.4f" % amps)

    def output(self, on):
        self.t.write("OUTP ON" if on else "OUTP OFF")

    def measure(self):
        return {"volts": float(self.t.query("MEAS:VOLT?")), "amps": float(self.t.query("MEAS:CURR?"))}


class Load(Instrument):
    """Electronic load (discharge sink) in constant-current mode."""
    def __init__(self, transport, i_ceiling=None):
        super().__init__(transport)
        self.i_ceiling = i_ceiling

    def set_mode(self, mode="CC"):
        self.t.write("FUNC CURR" if mode.upper() == "CC" else "FUNC %s" % mode.upper())

    def set_current(self, amps):
        if self.i_ceiling is not None and amps > self.i_ceiling:
            raise ValueError("current %.3f A exceeds the configured ceiling %.3f A" % (amps, self.i_ceiling))
        self.t.write("CURR %.4f" % amps)

    def input(self, on):
        self.t.write("INP ON" if on else "INP OFF")

    def measure(self):
        return {"volts": float(self.t.query("MEAS:VOLT?")), "amps": float(self.t.query("MEAS:CURR?"))}


def open_transport(kind, target):
    """kind: 'fake' | 'tcp' | 'serial'. target: 'host:port' for tcp, 'port[:baud]' for serial."""
    if kind == "fake":
        return FakeTransport()
    if kind == "tcp":
        host, _, port = target.partition(":")
        return SocketTransport(host, int(port or 5025))
    if kind == "serial":
        port, _, baud = target.partition(":")
        return SerialTransport(port, int(baud or 9600))
    raise ValueError("unknown SCPI transport: %s" % kind)


class ChargeDischargeTest:
    """Run a controlled charge or discharge with hard stop limits, reading the pack via a BMS adapter and
    the instrument via SCPI, logging every sample. Any breached limit turns the output/input OFF.

    mode: 'charge' (PSU) or 'discharge' (Load). The instrument is clamped by its own ceilings (above)."""
    def __init__(self, instrument, mode, set_current_a, limits, read_pack=None):
        self.inst = instrument
        self.mode = mode
        self.set_current = set_current_a
        self.limits = limits                 # core.check_limits thresholds (mV / C / mA)
        self.read_pack = read_pack           # callable -> {'voltage_mv','current_ma','temp_c','rsoc'} or None
        self.rows = []
        self.running = False

    def start(self):
        if self.mode == "charge":
            self.inst.set_current(self.set_current)          # raises if over the ceiling
            if self.limits.get("vmax_mv"):
                self.inst.set_voltage(self.limits["vmax_mv"] / 1000.0)
            self.inst.output(True)
        else:
            self.inst.set_mode("CC")
            self.inst.set_current(self.set_current)
            self.inst.input(True)
        self.running = True

    def step(self, check_limits):
        """Take one sample; return (sample, alerts). Stops the test if any limit is breached."""
        meas = self.inst.measure()
        sample = {"inst_volts": meas["volts"], "inst_amps": meas["amps"], "t": time.strftime("%H:%M:%S")}
        if self.read_pack:
            pk = self.read_pack() or {}
            sample.update(pk)
        if sample.get("temp_c") is None and meas.get("temp_c") is not None:
            sample["temp_c"] = meas["temp_c"]        # an instrument with its own pack sensor (the ESP32 power board)
        alerts = check_limits({"voltage_mv": sample.get("voltage_mv", int(meas["volts"] * 1000)),
                               "current_ma": sample.get("current_ma", int(meas["amps"] * 1000)),
                               "temp_c": sample.get("temp_c")}, self.limits)
        if meas.get("trip"):
            alerts = list(alerts) + ["power board tripped: %s" % meas["trip"]]
        self.rows.append(sample)
        if alerts:
            self.stop()
        return sample, alerts

    def stop(self):
        self.running = False
        try:
            if self.mode == "charge":
                self.inst.output(False)
            else:
                self.inst.input(False)
        except Exception:
            pass


# ---- wake assist: bring a sleeping gauge up with a current-limited supply -------------------------------
MAX_OVER_PACK_V = 0.5   # never set the supply more than this above the pack's own voltage
WAKE_MAX_A = 0.5     # hard cap of this helper (ours, conservative). For more current use the pack's OEM charger.


class WakeAssist:
    """Apply a LOW, current-limited voltage across PACK+ / PACK- so a gauge that is asleep or unpowered (flat or
    replaced cells, protection latched) starts answering on SMBus. It then watches for the gauge to answer and
    stops (or holds, if you ask) and ALWAYS stops on a limit.

    SAFETY: this is not a way to charge a bad cell. The current is clamped to WAKE_MAX_A and to your own setting,
    the voltage is clamped to cells x v_max_per_cell, it stops on a timeout, on measured current at the clamp, and on
    pack temperature over the limit. Do not use it on swollen/hot packs or cells at ~0 V — replace those cells.
    Use the maker's documented wake/pre-charge current where you have one (it must be <= the cap here)."""

    def __init__(self, psu, cells, wake_a=0.1, v_per_cell=3.7, v_max_per_cell=4.2, timeout_s=60,
                 tmax_c=45.0, hold=False, probe=None, read_temp=None, clock=time.monotonic,
                 ramp=False, ramp_step_v=0.5, ramp_every_s=10, pack_v=None):
        if not (1 <= int(cells) <= 16):
            raise ValueError("cells must be 1..16")
        if not (0 < wake_a <= WAKE_MAX_A):
            raise ValueError("wake current must be between 0 and %.2f A (use the OEM charger for more)" % WAKE_MAX_A)
        if v_per_cell > v_max_per_cell:
            raise ValueError("wake voltage per cell exceeds the per-cell maximum")
        self.psu, self.cells, self.wake_a = psu, int(cells), wake_a
        self.volts = round(self.cells * v_per_cell, 3)
        self.vmax = round(self.cells * v_max_per_cell, 3)
        if pack_v is not None and pack_v >= 1.0 and self.volts > pack_v + MAX_OVER_PACK_V:
            raise ValueError("set voltage %.2f V is more than %.1f V above the measured pack voltage %.2f V — lower it" %
                             (self.volts, MAX_OVER_PACK_V, pack_v))
        # stepped start (a published practice for over-discharged packs): begin about 1.5 V below the target, raise gradually
        self.ramp, self.ramp_step_v, self.ramp_every_s = bool(ramp), float(ramp_step_v), float(ramp_every_s)
        self.cur_v = max(1.0, self.volts - 1.5) if self.ramp else self.volts
        self.timeout_s, self.tmax_c, self.hold = timeout_s, tmax_c, hold
        self.probe, self.read_temp, self.clock = probe, read_temp, clock
        self.state, self.t0 = "idle", None

    def start(self):
        # the instrument's own ceilings must allow it; clamp so we can never exceed them
        self.psu.set_current(self.wake_a)
        self.psu.set_voltage(min(self.cur_v, self.vmax))
        self.t_step = None
        self.psu.output(True)
        self.t0, self.state = self.clock(), "waiting"
        self.t_step = self.t0

    def step(self):
        """One poll. Returns (state, message). States: waiting | awake | awake_holding | stopped."""
        if self.state in ("idle", "stopped"):
            return self.state, ""
        m = self.psu.measure()
        why = None
        if self.read_temp:
            try:
                t = self.read_temp()
                if t is not None and t >= self.tmax_c:
                    why = "pack temperature %.1f C >= %.1f C — stopped" % (t, self.tmax_c)
            except Exception:
                pass
        if why is None and m["amps"] >= self.wake_a * 0.98 and self.state == "waiting" and self.clock() - self.t0 > 5:
            # sitting at the current clamp for a while means the pack is taking the full wake current without waking
            why = "supply is at its current limit and the pack still does not answer — stopped (cells may need replacing)"
        if why is None and self.clock() - self.t0 > self.timeout_s and self.state == "waiting":
            why = "no answer within %d s — stopped" % self.timeout_s
        if why:
            self.stop()
            return "stopped", why
        if self.state == "waiting":
            ok = False
            try:
                ok = bool(self.probe and self.probe() is not None)
            except Exception:
                ok = False
            if ok:
                if self.hold:
                    self.state = "awake"
                    return "awake_holding", "gauge answered; supply stays ON at the same limits until you press Stop"
                self.stop()
                return "awake", "gauge answered; supply switched OFF. Run your service now (it may sleep again — re-wake if so)"
            if self.ramp and self.cur_v < self.volts and self.clock() - self.t_step >= self.ramp_every_s:
                self.cur_v = min(self.volts, round(self.cur_v + self.ramp_step_v, 3))
                self.psu.set_voltage(min(self.cur_v, self.vmax))
                self.t_step = self.clock()
                return "waiting", "raised the supply to %.2f V (stepping up, current still limited)" % self.cur_v
            return "waiting", "waiting for the gauge to answer…"
        return "awake_holding", "holding"

    def stop(self):
        self.state = "stopped"
        try:
            self.psu.output(False)
        except Exception:
            pass
