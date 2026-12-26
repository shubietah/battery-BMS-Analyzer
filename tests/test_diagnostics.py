"""Offline transport and UI checks. No battery, key file, display or driver required."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import bms_app
import bms_diagnostics as diag
import bms_service as svc
from bms_adapters import SimAdapter
from hw_adapters import CP2112Adapter, EV2400Adapter, UsbIssAdapter


class Diagnostics(unittest.TestCase):
    def test_sim_report(self):
        sim = SimAdapter()
        before = diag.snapshot(sim, diag.PROFILE)
        first = diag.report(before)
        self.assertIn("CD capacity degradation", first)
        self.assertNotIn("FUSE", first)
        sim._mac[0x53] = (1 << 31) | (1 << 19) | (1 << 27)
        sim._mac[0x51] = 1 << 29
        result = diag.report(diag.snapshot(sim, diag.PROFILE), before)
        for fragment in ("TS4", "FUSE", "Reserved", "OCDL", "Previous", "© 2026 Shubietah"):
            self.assertIn(fragment, result)
        self.assertEqual(sim.writes, [0x51, 0x53, 0x54] * 2)

    def test_wrong_profile(self):
        sim = SimAdapter()
        with self.assertRaises(ValueError):
            diag.snapshot(sim, "unknown")
        self.assertFalse(sim.writes)

    def test_invalid_security(self):
        sim = SimAdapter()
        sim._mac[0x54] = 0
        with self.assertRaises(ValueError):
            diag.snapshot(sim, diag.PROFILE)
        self.assertFalse(bms_app.core.action_confirmed("unseal", 0))

    def test_log_redaction(self):
        result = svc.run_action(SimAdapter(), "bq40z50", "unseal")
        self.assertNotIn("words", result)
        self.assertNotIn("wrote 0x", str(result))

    def test_live_pf_gate(self):
        adapter = Mock()
        with patch.object(svc, "REAL_SERVICE_WRITES", False):
            for action in ("pfclear", "service"):
                with self.assertRaises(ValueError):
                    svc.run_action(adapter, "bq40z50", action)
            with self.assertRaises(ValueError):
                svc.run_cell_service(adapter, "bq40z50")
        self.assertFalse(adapter.mock_calls)
        # owner-approved (19 Dec 2026): real writes allowed, but a reserved security mode still stops everything
        adapter = Mock()
        adapter.read_mac_block.return_value = 0x0000
        with patch.object(svc, "REAL_SERVICE_WRITES", True):
            with self.assertRaises(ValueError):
                svc.run_action(adapter, "bq40z50", "pfclear")
            r = svc.run_cell_service(adapter, "bq40z50", sleep=lambda s: None)
        self.assertFalse(r["done"])
        adapter.write_mac_word.assert_not_called()

    @patch("time.sleep")
    def test_ev2400(self, _):
        adapter = object.__new__(EV2400Adapter)
        adapter.ti = Mock()
        adapter.ti.WriteSMBusWord.return_value = 0
        adapter.ti.ReadSMBusBlock.return_value = (0, bytes.fromhex("00000880"), 4)
        self.assertEqual(adapter.read_mac_block(0x53), 0x80080000)
        adapter.ti.ReadSMBusBlock.assert_called_once_with(0x23, None, 0, 0x16)
        for data in [(0, b"xx", 2), (0, b"xx", 4), (1, bytes(4), 4), (0, bytes([255])*4, 4)]:
            adapter.ti.ReadSMBusBlock.return_value = data
            with self.assertRaises(RuntimeError):
                adapter.read_mac_block(0x53)
        adapter.ti.ReadSMBusWord.assert_not_called()

    @patch("time.sleep")
    def test_cp2112(self, _):
        adapter = object.__new__(CP2112Adapter)
        adapter.dev = Mock()
        done = [22, 2, 0, 0, 0, 0, 5]
        data = [19, 2, 5, 4, 0, 0, 8, 128]
        # Connection setup always switches to bounded manual-send mode.
        # The first status is for the MAC selector, the second for its read.
        adapter.auto = 0
        for _ in range(2):
            adapter.dev.read.side_effect = [done, done, data]
            self.assertEqual(adapter.read_mac_block(0x53), 0x80080000)
        self.assertEqual([c.args[0][0] for c in adapter.dev.write.call_args_list],
                         [0x14, 0x15, 0x11, 0x15, 0x12] * 2)
        for bad in ([], data[:-1], [19, 2, 5, 3, 0, 0, 0, 0]):
            adapter.dev.read.side_effect = [done, done, bad]
            with self.assertRaises(RuntimeError):
                adapter.read_mac_block(0x53)

    def test_usbiss(self):
        with self.assertRaises(RuntimeError):
            object.__new__(UsbIssAdapter).read_mac_block(0x53)

    def test_ui(self):
        app = object.__new__(bms_app.App)
        app.adapter = SimAdapter()
        app.monitoring = False
        app.scpi_test = app.ac = None
        app.reset_txt = Mock()
        app.chip = Mock()
        app.chip.get.return_value = "bq40z50"
        app.reg_cont = Mock()
        app.reg_cont.get.return_value = False
        app.clear_faults()
        app.read_faults()
        app.read_faults()
        self.assertIn("Previous", app.last_report)
        app.adapter._mac[0x54] = 0
        app.read_faults()
        self.assertIsNone(app.last_report)
        app.clear_faults()
        self.assertIsNone(app.last_snapshot)


if __name__ == "__main__":
    unittest.main()
