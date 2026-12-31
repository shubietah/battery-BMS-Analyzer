import sys
from pathlib import Path
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import bms_profiles as profiles
from pack_view import values, controller_hint
import bms_sbs as sbs
from home_ui import HomeUI


class OverviewStatus(unittest.TestCase):
    def test_sanyo_is_generic_not_a_service_controller(self):
        model = "SANYO pack (SBS)"
        self.assertIn(model, profiles.GROUPS["Laptop / SBS"])
        self.assertIn(model, profiles.GENERIC)
        self.assertIn('CP2112', profiles.catalog.adapter(model))
        self.assertNotIn(model, profiles.NO_SBS)
        self.assertNotIn(model, profiles.PFS)
        adapter = Mock()
        adapter.read_word.return_value = 0
        self.assertIn("proprietary PF and authentication unknown", profiles.live(adapter, model))
        self.assertEqual([call.args[0] for call in adapter.read_word.call_args_list], [0x16, 9, 8, 23])
        self.assertEqual(len(adapter.method_calls), 4)

    def test_cycle_count_valid_and_unavailable(self):
        row = dict(name="CycleCount", ok=True, raw=985, value=985, kind="word", unit="count", text="985")
        self.assertEqual(values([row])["CycleCount"], "985")
        self.assertNotIn("CycleCount", values([dict(row, ok=False)]))
        self.assertNotIn("CycleCount", values([dict(row, raw=65535)]))

    def test_lgc_bad_cell_values_and_capacity_units(self):
        adapter = Mock()
        raw = {0x09:4322, 0x03:0x8000, 0x10:64, 0x18:5616, 0x17:508,
               0x3c:18707, 0x3d:0, 0x3e:0, 0x3f:14920}
        adapter.read_word.side_effect = lambda cmd: raw[cmd]
        rows = sbs.read_all(adapter, [r for r in sbs.REGS if r[0] in raw])
        result = values(rows)
        self.assertEqual(result["CycleCount"], "508")
        self.assertNotIn("Cell1Voltage", result)
        self.assertNotIn("Cell4Voltage", result)
        self.assertNotIn("spread", result)
        self.assertIn("implausible", result["cell_check"])
        self.assertIn("0x4913", sbs.to_csv(rows))
        self.assertIn("FullChargeCapacity,64,10 mWh", sbs.to_csv(rows))

    def test_plausible_cell_sum_and_mismatch(self):
        adapter = Mock()
        raw = {0x09:11000, 0x3c:0, 0x3d:3650, 0x3e:3650, 0x3f:3700}
        adapter.read_word.side_effect = lambda cmd: raw[cmd]
        regs = [r for r in sbs.REGS if r[0] in raw]
        result = values(sbs.read_all(adapter, regs))
        self.assertEqual(result["spread"], "50 mV")
        raw[0x09] = 4322
        result = values(sbs.read_all(adapter, regs))
        self.assertNotIn("spread", result)
        self.assertIn("sum differs", result["cell_check"])

    def test_controller_identification_is_only_a_hint(self):
        self.assertEqual(controller_hint("IBM-42T4653", []), ("Unknown", "Chip not confirmed"))
        self.assertEqual(controller_hint("IBM-42T4653", [{"part":"IBM-42T4653","chip":"BQ20Z90"}]),
                         ("BQ20Z90", "Database hint only"))

    def test_lock_status_mirrors_and_clears(self):
        view = HomeUI()
        view.chips = {}
        view.overview_status = {"lock": Mock(), "pf": Mock()}
        view.accepted = Mock()
        view.update_lock_chip("SEALED")
        # 1.8.1: sealed is reported as a security mode, never as "locked" (issue #71)
        view.overview_status["lock"].config.assert_called_with(text="Security: Sealed")
        view.clear_pack_chips()
        view.overview_status["lock"].config.assert_called_with(text="Security: unknown")
        view.overview_status["pf"].config.assert_called_with(text="PF: unknown")


if __name__ == "__main__":
    unittest.main()
