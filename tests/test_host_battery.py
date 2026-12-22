"""This laptop's battery: OS readers, extraction and the read rule. No battery, root or Windows required."""
import os
import struct
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import host_battery as hb
import host_firmware as hf

THINKPAD = """POWER_SUPPLY_NAME=BAT0
POWER_SUPPLY_TYPE=Battery
POWER_SUPPLY_STATUS=Discharging
POWER_SUPPLY_PRESENT=1
POWER_SUPPLY_TECHNOLOGY=Li-poly
POWER_SUPPLY_CYCLE_COUNT=212
POWER_SUPPLY_VOLTAGE_MIN_DESIGN=11520000
POWER_SUPPLY_VOLTAGE_NOW=12100000
POWER_SUPPLY_POWER_NOW=8470000
POWER_SUPPLY_ENERGY_FULL_DESIGN=57000000
POWER_SUPPLY_ENERGY_FULL=45600000
POWER_SUPPLY_ENERGY_NOW=22800000
POWER_SUPPLY_CAPACITY=50
POWER_SUPPLY_MODEL_NAME=5B10W13930
POWER_SUPPLY_MANUFACTURER=SMP
POWER_SUPPLY_SERIAL_NUMBER= 1234
POWER_SUPPLY_CHARGE_CONTROL_END_THRESHOLD=80
"""
DELL = """POWER_SUPPLY_TYPE=Battery
POWER_SUPPLY_STATUS=Charging
POWER_SUPPLY_PRESENT=1
POWER_SUPPLY_CYCLE_COUNT=0
POWER_SUPPLY_VOLTAGE_NOW=16900000
POWER_SUPPLY_CURRENT_NOW=1500000
POWER_SUPPLY_CHARGE_FULL_DESIGN=3500000
POWER_SUPPLY_CHARGE_FULL=3150000
POWER_SUPPLY_CHARGE_NOW=1000000
POWER_SUPPLY_TEMP=312
POWER_SUPPLY_MANUFACTURE_YEAR=2022
POWER_SUPPLY_MANUFACTURE_MONTH=3
POWER_SUPPLY_MANUFACTURE_DAY=9
"""
MOUSE = "POWER_SUPPLY_TYPE=Battery\nPOWER_SUPPLY_SCOPE=Device\nPOWER_SUPPLY_CAPACITY=90\n"
AC = "POWER_SUPPLY_TYPE=Mains\nPOWER_SUPPLY_ONLINE=0\n"


def sysfs(tmp, entries):
    for name, text in entries.items():
        (Path(tmp) / name).mkdir(parents=True)
        (Path(tmp) / name / "uevent").write_text(text)
    return tmp


class Linux(unittest.TestCase):
    def test_energy_battery(self):
        with tempfile.TemporaryDirectory() as tmp:
            bats = hb.read_linux(sysfs(tmp, {"AC": AC, "BAT0": THINKPAD, "hidpp_battery_0": MOUSE}), smapi=tmp + "/x")
        self.assertEqual(len(bats), 1)          # the mouse battery is skipped
        b = bats[0]
        self.assertEqual((b["cap_unit"], b["design_capacity"], b["full_capacity"], b["remaining"]),
                         ("mWh", 57000, 45600, 22800))
        self.assertEqual((b["health_pct"], b["wear_pct"], b["cycles"], b["voltage_mv"]), (80.0, 20.0, 212, 12100))
        self.assertEqual(b["rate_mw"], -8470)    # discharging
        self.assertEqual(b["current_ma"], -700)  # worked out from power / voltage
        self.assertIs(b["ac"], False)
        self.assertEqual(b["serial"], "1234")
        self.assertEqual(b["extra"]["Charge stop threshold %"], "80")
        text = hb.to_text(bats)
        for frag in ("80.0 %", "20.0 %", "57000 mWh", "12.100 V", "from power ÷ voltage", "not exposed"):
            self.assertIn(frag, text)
        self.assertTrue(hb.has_data(b))

    def test_charge_battery_and_tp_smapi(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = sysfs(Path(tmp) / "ps", {"BAT1": DELL})
            smapi = Path(tmp) / "smapi" / "BAT1"
            smapi.mkdir(parents=True)
            (smapi / "first_use_date").write_text("2022-04-01\n")
            b = hb.read_linux(root, smapi=Path(tmp) / "smapi")[0]
        self.assertEqual((b["cap_unit"], b["design_capacity"], b["full_capacity"]), ("mAh", 3500, 3150))
        self.assertEqual((b["temperature_c"], b["manufacture_date"], b["cycles"]), (31.2, "2022-03-09", 0))
        self.assertEqual((b["current_ma"], b["health_pct"]), (1500, 90.0))
        self.assertEqual(b["extra"]["First use date"], "2022-04-01")
        self.assertIn("tp_smapi", b["source"])

    def test_no_battery(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(hb.read_linux(sysfs(tmp, {"AC": AC})), [])
            self.assertEqual(hb.read_linux(tmp + "/missing"), [])
        self.assertFalse(hb.has_data(hb.blank("BAT0", "x")))


class Windows(unittest.TestCase):
    def test_ioctl_codes(self):
        self.assertEqual((hb.IOCTL_BATTERY_QUERY_TAG, hb.IOCTL_BATTERY_QUERY_INFORMATION, hb.IOCTL_BATTERY_QUERY_STATUS),
                         (0x294040, 0x294044, 0x29404C))

    def test_structures(self):
        info = hb.parse_information(struct.pack("<IB3x4sIIIIII", 0x80000000, 1, b"LION", 57000, 45600, 0, 0, 0, 212))
        status = hb.parse_status(struct.pack("<IIIi", 2, 22800, 12100, -8470))
        b = hb.from_ioctl("Battery 1", info, status,
                          {"device_name": hb.parse_wstr("5B10W13930\0junk".encode("utf-16-le")),
                           "manufacture_name": "SMP", "serial": "1234"},
                          temperature=3043, seconds=9720, date=hb.parse_date(struct.pack("<BBH", 9, 3, 2022)))
        self.assertEqual((b["chemistry"], b["model"], b["manufacture_date"]), ("Li-ion", "5B10W13930", "2022-03-09"))
        self.assertEqual((b["health_pct"], b["cycles"], b["state"], b["temperature_c"]), (80.0, 212, "Discharging", 31.2))
        self.assertEqual((b["current_ma"], hb.text_value(b, "time_left")), (-700, "2 h 42 min"))
        unknown = hb.parse_status(struct.pack("<IIIi", 1, 0xFFFFFFFF, 0xFFFFFFFF, -0x80000000))
        self.assertEqual((unknown["capacity"], unknown["voltage"], unknown["rate"]), (None, None, None))
        self.assertIsNone(hb.parse_date(b"\0\0\0\0"))

    def test_wmi(self):
        data = {"BatteryStaticData": [{"DeviceName": "DELL 7FHHV", "ManufactureName": "SMP", "SerialNumber": "77",
                                       "Chemistry": 1313818956, "DesignedCapacity": 97000,
                                       "ManufactureDate": "20210407000000.000000-000"}],
                "BatteryFullChargedCapacity": [{"FullChargedCapacity": 87300}],
                "BatteryStatus": [{"RemainingCapacity": 50000, "Voltage": 12500, "ChargeRate": 0, "DischargeRate": 9000,
                                   "PowerOnline": False, "Discharging": True}],
                "BatteryCycleCount": {"CycleCount": 33}, "Win32_Battery": [{"Chemistry": 6}]}
        b = hb.from_wmi(data)[0]
        self.assertEqual((b["chemistry"], b["manufacture_date"], b["health_pct"], b["rate_mw"], b["cycles"]),
                         ("Li-ion", "2021-04-07", 90.0, -9000, 33))
        self.assertEqual(hb.from_wmi({}), [])


class Extraction(unittest.TestCase):
    def test_scan(self):
        dsdt = (b"DSDT" + b"\0" * 32 + b"\x5b\x80ECF0\x03\x0a\x00\x0a\xff" + b"\x08_HID" + hf.PNP0C0A
                + b"\x14_BIX\x00\x14_BST\x00")
        found = hf.scan_tables({"DSDT": dsdt})
        self.assertEqual(found["control_method_battery"], 1)
        self.assertEqual(found["regions"], {"EmbeddedControl": ["DSDT:ECF0"]})
        self.assertIn("no host path", found["verdict"])
        sbs = hf.scan_tables({"SSDT1": b"ACPI0002\x5b\x80SMBX\x04"})
        self.assertIn("SMBus host controller", sbs["verdict"])
        self.assertIn("No ACPI tables", hf.scan_tables({})["verdict"])

    def test_extract_is_read_only_and_explains(self):
        b = hb.derive(dict(hb.blank("BAT0", "test"), design_capacity=100, full_capacity=90, cap_unit="mWh"))
        reads = []

        def ec():
            reads.append(True)
            return bytes(range(256)), None

        with tempfile.TemporaryDirectory() as tmp:
            text = hf.extract(Path(tmp) / "out", [b], include_ec=True, ec_reader=ec,
                              tables_reader=lambda: ({"DSDT": b"x" + hf.PNP0C0A}, ["SSDT2: needs root"]))
            out = Path(tmp) / "out"
            self.assertEqual((out / "acpi" / "DSDT.bin").read_bytes(), b"x" + hf.PNP0C0A)
            self.assertEqual(len((out / "ec-ram.bin").read_bytes()), 256)
            self.assertIn("0010  10 11 12", (out / "ec-ram.txt").read_text())
            self.assertIn("90.0 %", (out / "battery-report.txt").read_text(encoding="utf-8"))
        for frag in ("needs root", "instruction flash", "data flash", "external adapter", "PNP0C0A"):
            self.assertIn(frag, text)
        self.assertEqual(reads, [True])

    def test_ec_missing_and_linux_tables(self):
        data, problem = hf.ec_snapshot("/nonexistent/ec0/io")
        self.assertIsNone(data)
        # Windows has no ec_sys file to look for, so it says why EC RAM isn't read there instead.
        self.assertIn("kernel driver on Windows" if os.name == "nt" else "does not load modules", problem)
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "DSDT").write_bytes(b"dsdt")
            (Path(tmp) / "SSDT1").write_bytes(b"ssdt")
            (Path(tmp) / "FACP").write_bytes(b"facp")
            tables, problems = hf.linux_tables(tmp)
        self.assertEqual((sorted(tables), problems), (["DSDT", "SSDT1"], []))


class LaptopWindow(unittest.TestCase):
    """Your Laptop battery window: the driver read adds fields, and the read rule keeps trying, beeps once, stops."""

    def host(self):
        b = hb.blank("Battery 1", "Windows battery driver (IOCTL, read-only)")
        b.update(manufacturer="SMP", chemistry="Li-ion", manufacture_date="2022-03-09", serial="1234",
                 model="5B10W13930", design_capacity=57000, full_capacity=45600, remaining=22800, cap_unit="mWh",
                 voltage_mv=12100, cycles=212, temperature_c=31.2)
        return [hb.derive(b)]

    def test_enrich_and_fallback(self):
        import laptop_battery as lb
        row, = lb.windows_rows({"basic": [dict(Name="Battery", EstimatedChargeRemaining=50)]})
        self.assertEqual(row["Cycles"], "—")
        row, = lb.read_full(lambda: [row], self.host)
        self.assertEqual((row["Manufacturer"], row["Chemistry"], row["Manufactured"]), ("SMP", "Li-ion", "2022-03-09"))
        self.assertEqual((row["Cycles"], row["Voltage"], row["Temperature"], row["Charge"]), ("212", "12.1 V", "31.2 °C", "50 %"))
        # The window's own read fails (no PowerShell): the driver reading still gives a full row.
        def broken():
            raise OSError("no shell")
        row, = lb.read_full(broken, self.host)
        self.assertEqual((row["Capacity health"], row["Design"], row["Full charge"]), ("80 %", "57 Wh", "45.6 Wh"))
        with self.assertRaises(OSError):
            lb.read_full(broken, lambda: [])
        self.assertFalse(lb.usable(lb.read_full(lambda: [], lambda: [])))

    def test_read_rule(self):
        try:
            import tkinter as tk
            root = tk.Tk()
        except Exception as exc:  # noqa: BLE001
            self.skipTest("no display: %s" % exc)
        root.withdraw()
        import laptop_battery as lb
        calls, beeps = [], []

        def reader():
            calls.append(True)
            if len(calls) == 1:
                raise OSError("not ready")
            if len(calls) < 4:
                return [lb.describe("Battery 1", None, None, None, None, None, None, None, "Wh", None, None)]
            return lb.read_full(lambda: [], self.host)

        win = lb.open_reader(root, reader=reader, notify=lambda: beeps.append(True), interval=0.02)
        deadline = time.time() + 5
        while "Read at" not in win.status.get() and time.time() < deadline:
            root.update()
            time.sleep(0.005)
        time.sleep(0.1)
        root.update()
        self.assertEqual((len(calls), beeps), (4, [True]))
        self.assertIn("after 4 attempts", win.status.get())
        with tempfile.TemporaryDirectory() as tmp:
            out = win.extract(Path(tmp) / "x")
            self.assertTrue((out / "README.txt").is_file())
        win.start()
        win.halt()
        n = len(calls)
        time.sleep(0.1)
        root.update()
        self.assertLessEqual(len(calls), n + 1)
        self.assertIn("Stopped", win.status.get())
        root.destroy()


if __name__ == "__main__":
    unittest.main()
