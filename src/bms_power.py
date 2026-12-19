"""battery-BMS-Analyzer — ESP32 power board: low-cost charge / discharge switching beside the SCPI instruments.

The board (firmware/esp32c3/esp32c3_power, wiring in docs/ESP32-POWER.md) switches an EXTERNAL current-limited CC/CV
charger through a relay and switches a discharge load (a power resistor, or an optional constant-current stage). It
measures pack voltage and current with an INA226 and reads a pack NTC and a load heatsink NTC.

SAFETY (same rule as bms_scpi: this is bench-equipment control, NOT a way around the pack's protection):
  * The board cannot raise a charge current. The charger's own current limit sets it; the board only connects or
    disconnects it, and refuses to connect when the pack voltage is at or below the minimum (protection open or
    deeply discharged) or at or above the maximum.
  * The board enforces its own limits without the app: over-current (also in hardware through the INA226 alert pin),
    over/under-voltage, current flowing the wrong way, pack and load temperature, sensor faults, and a link watchdog.
    Any of these switches every output OFF and latches it until the app clears it with the outputs off.
  * The app's own stop limits and stop conditions still apply on top, exactly as with SCPI instruments.

EspCharger / EspLoad offer the same methods as bms_scpi.Psu / bms_scpi.Load, so ChargeDischargeTest and Autocycle use
them unchanged. Both share one PowerBoard (one serial port).
"""
import re
import threading
import time

FIRMWARE = "fwstudio-diy-power"


class PowerError(RuntimeError):
    pass


class SerialLink:
    """The board's native USB serial port (pyserial)."""
    def __init__(self, port, baud=115200, timeout=1.0, settle=0.5):
        import serial  # pyserial
        if not port:
            raise PowerError("choose the power board's serial port (COM5 or /dev/ttyACM0)")
        self.ser = serial.Serial(port, baud, timeout=timeout)
        time.sleep(settle)
        try:
            self.ser.reset_input_buffer()
        except Exception:  # noqa: BLE001
            pass

    def write(self, data):
        self.ser.write(data)

    def readline(self):
        return self.ser.readline()

    def close(self):
        try:
            self.ser.close()
        except Exception:  # noqa: BLE001
            pass


def parse_status(line):
    """'S CHG 14800 2500 250 300 -' -> dict. Temperatures in C (None if the sensor reads NA)."""
    p = (line or "").split()
    if len(p) != 7 or p[0] != "S" or p[1] not in ("OFF", "CHG", "DSG", "TRIP"):
        raise PowerError("bad status from the power board: %r" % line)
    num = lambda x: None if x == "NA" else int(x)
    tc = lambda x: None if x == "NA" else int(x) / 10.0
    return {"state": p[1], "mv": num(p[2]), "ma": num(p[3]), "t_pack_c": tc(p[4]), "t_load_c": tc(p[5]),
            "reason": None if p[6] == "-" else p[6]}


def parse_info(line):
    """'I shunt_mohm=10 vmax_abs=36000 ...' -> {'shunt_mohm': 10, ...}"""
    if not (line or "").startswith("I "):
        raise PowerError("bad info from the power board: %r" % line)
    return {k: int(v) for k, v in re.findall(r"(\w+)=(-?\d+)", line)}


TRIP_TEXT = {
    "OVERCURRENT": "current above the limit", "HW_OC": "hardware over-current (INA226 alert)",
    "OVERVOLT": "pack voltage reached the maximum", "UNDERVOLT": "pack voltage reached the minimum",
    "REVERSE": "current flowing the wrong way (wiring or charger back-feed)", "OVERTEMP": "pack temperature limit",
    "LOAD_HOT": "load heatsink above 85 C", "SENSOR": "sensor fault (INA226 or NTC missing, open or shorted)",
    "LINK": "the app stopped talking to the board (watchdog)", "WDT_RESET": "the board restarted after a firmware hang",
    "PANIC_RESET": "the board restarted after a firmware fault", "BROWNOUT": "the board restarted on low supply voltage",
}


def trip_text(code):
    return "%s (%s)" % (TRIP_TEXT.get(code, "board trip"), code)


class PowerBoard:
    """One ESP32 power board on one link. Thread-safe: the keepalive thread and the test loop share it."""

    def __init__(self, link):
        self.link = link
        self.lock = threading.Lock()
        self.last = None             # last status dict
        self._ka = None              # keepalive thread
        self._ka_stop = threading.Event()
        self._alive = time.monotonic()
        self.app_timeout_s = 30.0

    # ---- protocol ----
    def cmd(self, line):
        with self.lock:
            self.link.write((line + "\n").encode("ascii"))
            r = self.link.readline()
        r = (r.decode("ascii", "replace") if isinstance(r, bytes) else (r or "")).strip()
        if not r:
            raise PowerError("no answer from the power board to %r" % line)
        return r

    def _ok(self, line):
        r = self.cmd(line)
        if r != "K":
            raise PowerError("power board refused %s: %s" % (line.split()[0], r[2:] if r.startswith("E ") else r))

    def identify(self):
        r = self.cmd("V")
        m = re.match(r"^V\s+%s\s+(\d+)\s+(\S+)" % FIRMWARE, r)
        if not m:
            raise PowerError("not the power board firmware (got %r) — flash power_esp32c3.bin in Hardware firmware" % r)
        return {"version": int(m.group(1)), "board": m.group(2), "line": r}

    def info(self):
        return parse_info(self.cmd("I"))

    def status(self):
        s = parse_status(self.cmd("S"))
        self.last = s
        return s

    def set_limits(self, vmax_mv, vmin_mv, imax_ma, tmax_c, wd_ms=2000):
        self._ok("L %d %d %d %d %d" % (int(vmax_mv), int(vmin_mv), int(imax_ma), int(round(tmax_c * 10)), int(wd_ms)))

    def charge_on(self):
        self._ok("C")

    def discharge_on(self, ma=0):
        self._ok("D %d" % int(ma))

    def off(self):
        self._ok("O")

    def clear(self):
        self._ok("X")

    # ---- keepalive: feed the board's link watchdog only while the app's control loop is alive ----
    def alive(self):
        self._alive = time.monotonic()

    def start_keepalive(self, wd_ms):
        self.stop_keepalive()
        self.alive()
        self._ka_stop = threading.Event()
        period = max(0.1, wd_ms / 4000.0)

        def run(stop=self._ka_stop):
            while not stop.wait(period):
                if time.monotonic() - self._alive > self.app_timeout_s:
                    return          # the control loop went quiet: stop feeding so the board's watchdog trips
                try:
                    self.status()
                except Exception:  # noqa: BLE001
                    return
        self._ka = threading.Thread(target=run, daemon=True)
        self._ka.start()

    def stop_keepalive(self):
        self._ka_stop.set()
        self._ka = None

    def safe_off(self):
        self.stop_keepalive()
        try:
            self.off()
        except Exception:  # noqa: BLE001
            pass

    def close(self):
        self.safe_off()
        try:
            self.link.close()
        except Exception:  # noqa: BLE001
            pass


def open_board(port, link=None):
    b = PowerBoard(link or SerialLink(port))
    b.identify()
    return b


class _EspOutput:
    def __init__(self, board, i_ceiling, vmax_mv, vmin_mv, tmax_c, wd_ms):
        if not (1000 <= vmin_mv < vmax_mv):
            raise ValueError("power board: minimum voltage must be at least 1000 mV and below the maximum")
        self.board, self.i_ceiling = board, i_ceiling
        self.vmax_mv, self.vmin_mv, self.tmax_c, self.wd_ms = int(vmax_mv), int(vmin_mv), tmax_c, int(wd_ms)
        self.set_a = None

    def idn(self):
        return self.board.identify()["line"][2:]

    def _arm(self):
        self.board.set_limits(self.vmax_mv, self.vmin_mv, int(round(self.i_ceiling * 1000)), self.tmax_c, self.wd_ms)

    def _measure(self, sign):
        s = self.board.status()
        self.board.alive()
        return {"volts": (s["mv"] or 0) / 1000.0, "amps": sign * (s["ma"] or 0) / 1000.0, "temp_c": s["t_pack_c"],
                "load_temp_c": s["t_load_c"], "state": s["state"],
                "trip": trip_text(s["reason"]) if s["state"] == "TRIP" else None}

    def fault(self):
        """Trip text if the board has tripped, else None (Autocycle polls this)."""
        return self._measure(1)["trip"]

    def close(self):
        self.board.safe_off()


class EspCharger(_EspOutput):
    """Charge side: a relay that connects your current-limited CC/CV charger. Same methods as bms_scpi.Psu.
    The charger's own knobs set the current and the CV voltage; set_current / set_voltage only check them against
    the ceilings so a test that asks for more is refused, as with a SCPI supply."""

    def __init__(self, board, v_ceiling, i_ceiling, vmin_mv, tmax_c=45.0, wd_ms=2000):
        super().__init__(board, i_ceiling, int(round(v_ceiling * 1000)), vmin_mv, tmax_c, wd_ms)
        self.v_ceiling = v_ceiling
        self.set_v = None

    def set_voltage(self, volts):
        if volts > self.v_ceiling:
            raise ValueError("voltage %.3f V exceeds the configured ceiling %.3f V" % (volts, self.v_ceiling))
        self.set_v = volts

    def set_current(self, amps):
        if amps > self.i_ceiling:
            raise ValueError("current %.3f A exceeds the configured ceiling %.3f A" % (amps, self.i_ceiling))
        self.set_a = amps

    def output(self, on):
        if not on:
            self.board.safe_off()
            return
        self._arm()
        self.board.charge_on()
        self.board.start_keepalive(self.wd_ms)

    def measure(self):
        return self._measure(+1)


class EspLoad(_EspOutput):
    """Discharge side: a power resistor (cc=False: the resistor sets the current, I = V / R) or the optional
    constant-current stage (cc=True: set_current is the set point). Same methods as bms_scpi.Load."""

    def __init__(self, board, i_ceiling, vmin_mv, vmax_mv, tmax_c=45.0, wd_ms=2000, cc=False, load_fs_ma=5000):
        super().__init__(board, i_ceiling, vmax_mv, vmin_mv, tmax_c, wd_ms)
        self.cc, self.load_fs_ma = bool(cc), int(load_fs_ma)

    def set_mode(self, mode="CC"):
        if mode.upper() != "CC":
            raise ValueError("the power board load runs in constant current or as a plain resistor only")

    def set_current(self, amps):
        if amps > self.i_ceiling:
            raise ValueError("current %.3f A exceeds the configured ceiling %.3f A" % (amps, self.i_ceiling))
        if self.cc and amps * 1000 > self.load_fs_ma:
            raise ValueError("current %.3f A exceeds the constant-current stage's %.1f A full scale" % (amps, self.load_fs_ma / 1000.0))
        self.set_a = amps

    def input(self, on):
        if not on:
            self.board.safe_off()
            return
        self._arm()
        self.board.discharge_on(int(round((self.set_a or 0) * 1000)) if self.cc else 0)
        self.board.start_keepalive(self.wd_ms)

    def measure(self):
        return self._measure(-1)     # discharge current shown positive, like an electronic load
