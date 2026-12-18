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
        alerts = check_limits({"voltage_mv": sample.get("voltage_mv", int(meas["volts"] * 1000)),
                               "current_ma": sample.get("current_ma", int(meas["amps"] * 1000)),
                               "temp_c": sample.get("temp_c")}, self.limits)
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
