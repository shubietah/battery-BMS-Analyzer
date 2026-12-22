"""Windows 7 build guard: the source must stay runnable on Python 3.8, the last Python for Windows 7."""
import ast
from pathlib import Path
import sys
import unittest
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"src"))
import laptop_battery as lb

# Library calls added after Python 3.8 that a plain syntax check does not catch.
NEWER_ATTRS = {"removeprefix", "removesuffix", "is_relative_to", "bit_count", "randbytes", "to_thread",
               "with_stem", "readlink", "hardlink_to", "aiter", "anext"}
NEWER_NAMES = {("functools", "cache"), ("math", "lcm"), ("itertools", "pairwise"), ("zoneinfo", None),
               ("graphlib", None), ("tomllib", None)}


def sources():
    for folder in ("src", "build", "tools", "tests"):
        yield from sorted((ROOT/folder).rglob("*.py"))


class Python38(unittest.TestCase):
    def test_grammar_is_python_38(self):
        for path in sources():
            with self.subTest(path=path.name):
                ast.parse(path.read_text(encoding="utf-8"), str(path), feature_version=(3, 8))

    def test_no_newer_library_calls(self):
        found = []
        for path in sources():
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and node.attr in NEWER_ATTRS:
                    found.append("%s:%d %s" % (path.name, node.lineno, node.attr))
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "zip" \
                        and any(k.arg == "strict" for k in node.keywords):
                    found.append("%s:%d zip(strict=)" % (path.name, node.lineno))
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "write_text" \
                        and any(k.arg == "newline" for k in node.keywords):
                    found.append("%s:%d write_text(newline=)" % (path.name, node.lineno))
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    module = node.module if isinstance(node, ast.ImportFrom) else None
                    for alias in node.names:
                        if (module, alias.name) in NEWER_NAMES or (alias.name if module is None else module, None) in NEWER_NAMES:
                            found.append("%s:%d import %s" % (path.name, node.lineno, alias.name))
                if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) \
                        and (node.value.id, node.attr) in NEWER_NAMES:
                    found.append("%s:%d %s.%s" % (path.name, node.lineno, node.value.id, node.attr))
        self.assertEqual(found, [])

    def test_x11_only_keysym_is_guarded(self):
        text = (ROOT/"src"/"nav_ui.py").read_text(encoding="utf-8")
        self.assertIn('windowingsystem") == "x11"', text)


class LaptopBatteryOnWindows7(unittest.TestCase):
    OUTPUT = "\r\n".join([
        "@system", "Manufacturer=Dell Inc.", "Model=Latitude E6410",
        "@BatteryStatus", r"InstanceName=ACPI\PNP0C0A\1_0", "Active=True", "Charging=False", "Discharging=True",
        "PowerOnline=False", "RemainingCapacity=31000", "Voltage=11850", "DischargeRate=9500", "Capabilities=0",
        "@BatteryStaticData", r"InstanceName=ACPI\PNP0C0A\1_0", "Active=True", "DeviceName=DELL 4M5296",
        "DesignedCapacity=56000",
        "@BatteryFullChargedCapacity", r"InstanceName=ACPI\PNP0C0A\1_0", "Active=True", "FullChargedCapacity=42000",
        "@basic", "Name=DELL 4M5296", "EstimatedChargeRemaining=73", "BatteryStatus=1", ""])

    def test_legacy_output_parses_like_json(self):
        data = lb.parse_legacy(self.OUTPUT)
        self.assertEqual(data["system"]["Model"], "Latitude E6410")
        self.assertIs(data["BatteryStatus"][0]["Discharging"], True)
        self.assertEqual(data["BatteryStatus"][0]["Voltage"], 11850)
        self.assertNotIn("BatteryCycleCount", data)
        row, = lb.windows_rows(data, "Windows WMI")
        self.assertEqual(row["OS interface"], "Windows WMI • ACPI/PNP0C0A")
        self.assertEqual(row["Laptop"], "Dell Inc. Latitude E6410")
        self.assertEqual((row["Capacity health"], row["Voltage"]), ("75 %", "11.85 V"))

    def test_empty_desktop_gives_no_rows(self):
        self.assertEqual(list(lb.windows_rows(lb.parse_legacy("@system\r\nModel=Desktop\r\n"))), [])

    def test_legacy_script_has_no_powershell_3_commands(self):
        for command in ("Get-CimInstance", "ConvertTo-Json", "::new", "[ordered]"):
            self.assertNotIn(command, lb.LEGACY_SCRIPT)
        self.assertFalse(lb.legacy_windows7() and sys.platform != "win32")

    def test_host_battery_wmi_fallback_parses(self):
        import host_battery as hb
        text = "\r\n".join(["@BatteryStaticData", "DeviceName=DELL 4M5296", "DesignedCapacity=56000",
                             "ManufactureDate=20190314000000.000000-000",
                             "@BatteryFullChargedCapacity", "FullChargedCapacity=42000",
                             "@BatteryStatus", "RemainingCapacity=31000", "Voltage=11850", "Charging=False",
                             "Discharging=True", "PowerOnline=False", "DischargeRate=9500",
                             "@Win32_Battery", "Name=DELL 4M5296", "EstimatedChargeRemaining=73", ""])
        b, = hb.from_wmi(hb.parse_wmi_lines(text))
        self.assertEqual((b["design_capacity"], b["full_capacity"], b["voltage_mv"], b["rate_mw"]),
                         (56000, 42000, 11850, -9500))
        self.assertEqual((b["state"], b["manufacture_date"]), ("Discharging", "2019-03-14"))
        self.assertEqual(hb.from_wmi(hb.parse_wmi_lines("")), [])
        for command in ("Get-CimInstance", "ConvertTo-Json", "::new"):
            self.assertNotIn(command, hb.LEGACY_WMI_SCRIPT)


if __name__ == "__main__":
    unittest.main()
