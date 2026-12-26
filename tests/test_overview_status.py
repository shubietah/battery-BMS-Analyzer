import sys
from pathlib import Path
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import bms_profiles as profiles
from pack_view import values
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

    def test_lock_status_mirrors_and_clears(self):
        view = HomeUI()
        view.chips = {}
        view.overview_status = {"lock": Mock(), "pf": Mock()}
        view.accepted = Mock()
        view.update_lock_chip("SEALED")
        view.overview_status["lock"].config.assert_called_with(text="Lock: Sealed (locked)")
        view.clear_pack_chips()
        view.overview_status["lock"].config.assert_called_with(text="Lock: unknown")
        view.overview_status["pf"].config.assert_called_with(text="PF: unknown")


if __name__ == "__main__":
    unittest.main()
