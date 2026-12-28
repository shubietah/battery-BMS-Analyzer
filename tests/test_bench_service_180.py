"""1.8.0: analog board check, bench tools (capacity, IR, history, PDF) and service tools (backup, error clear)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import analog_board as ab
import bench_tools as bt
import bms_adapters as adapters
import service_tools as st


def levels(findings):
    return [f.level for f in findings]


class Analog(unittest.TestCase):
    def test_healthy_pack(self):
        f = ab.check([3950, 3960, 3955, 3948], b_mv=15813, p_mv=15800, chip="s-8254a")
        self.assertNotIn("bad", levels(f))
        self.assertIn("switched on", ab.text(f))

    def test_low_cell_explains_output_off(self):
        f = ab.check([2960, 3090, 1850, 3030], b_mv=10930, p_mv=0, chip="s-8254a")
        text = ab.text(f)
        self.assertIn("below every published over-discharge limit", text)
        self.assertIn("readings above explain it", text)
        f = ab.check([2960, 3090, 2590, 3030], chip="s-8254a")
        self.assertIn("may be in over-discharge", ab.text(f))
        f = ab.check([2960, 3090, 2590, 3030], chip="s-8254a", od_mv=2700)
        self.assertIn("at or below this chip's over-discharge detection (2700 mV)", ab.text(f))

    def test_board_fault_and_wiring(self):
        f = ab.check([3900, 3900, 3900, 3900], b_mv=15600, p_mv=200, chip="s-8254a")
        self.assertIn("look at the board", ab.text(f))
        f = ab.check([3900, 3900, 3900, 3900], b_mv=14000)
        self.assertIn("tap wire", ab.text(f))
        with self.assertRaises(ValueError):
            ab.check([3900], chip="s-8254a", ov_mv=4800)
        self.assertIn("protects 3 or 4 cells", ab.text(ab.check([3900] * 6, chip="s-8254a")))

    def test_parse(self):
        self.assertEqual(ab.parse_mv("3.95, 3960 3.9"), [3950, 3960, 3900])
        self.assertEqual(ab.parse_one("15.8"), 15800)
        self.assertIsNone(ab.parse_one(" "))
        with self.assertRaises(ValueError):
            ab.parse_mv("7000")

    def test_ir(self):
        out = ab.ir_per_cell([4000, 4000, 4000, 4000], [3960, 3961, 3958, 3900], 2.0)
        self.assertEqual([lvl for _, _, lvl in out], ["ok", "ok", "ok", "bad"])
        self.assertEqual(out[0][1], 20.0)
        with self.assertRaises(ValueError):
            ab.ir_per_cell([4000], [4010], 2.0)


class Bench(unittest.TestCase):
    def test_capacity_from_csv(self):
        text = "time,current\n" + "\n".join(f"{t},{-2.0}" for t in range(0, 3601, 10))
        result = bt.capacity(bt.parse_current_log(text), rated_mah=2500)
        self.assertEqual((result["mah"], result["health_pct"]), (2000, 80.0))
        self.assertIn("80.0 %", bt.capacity_text(result))
        self.assertEqual(bt.parse_current_log("0,1\n1,1\n"), [(0.0, 1.0), (1.0, 1.0)])
        with self.assertRaises(ValueError):
            bt.capacity([(0, 1), (1000, 1)])
        with self.assertRaises(ValueError):
            bt.parse_current_log("volts,amps-ish\n1,2\n")

    def test_history_report_pdf(self):
        with tempfile.TemporaryDirectory() as tmp:
            h = bt.History(tmp)
            h.add("SN 123/A", "capacity test", {"mah": 2000, "health_pct": 80.0})
            h.add("SN 123/A", "service: cells replaced", {"spread_mv": 8}, note="4 cells replaced")
            h.add("SN 123/A", "capacity test", {"mah": 2450, "health_pct": 98.0})
            self.assertEqual(h.packs(), ["SN 123/A"])
            trend = h.trend("SN 123/A")
            self.assertIn("(+450)", trend[-1])
            with self.assertRaises(ValueError):
                h.add("../evil", "x", {})
            sections = bt.repair_report("SN 123/A", "Roborock BRR-2P4S-5200S", h, "Physical validation pending (ünïcode)")
            path = Path(tmp) / "r.pdf"
            pages = bt.write_pdf(path, "Repair report (test)", sections + [("Long", ["x " * 400] * 80)])
            data = path.read_bytes()
            self.assertTrue(data.startswith(b"%PDF-1.4") and data.rstrip().endswith(b"%%EOF"))
            self.assertGreater(pages, 1)
            self.assertIn(b"4 cells replaced", data)
            xref = int(data.rsplit(b"startxref", 1)[1].split()[0])
            self.assertTrue(data[xref:].startswith(b"xref"))


class Service(unittest.TestCase):
    def good_checks(self, backup=(True, "Backup OK")):
        return st.precheck([3990, 3985, 3992, 3983], [25.0], 0, [20, 21, 22, 20], 0, backup, "2026-12-28")

    def test_precheck_rules(self):
        self.assertTrue(st.passed(self.good_checks()))
        bad = st.precheck([3990, 3800, 3992, 3983], [25.0, 50.0], 300, [20, 20, 20, 60], 0x10, None, None)
        self.assertFalse(st.passed(bad))
        self.assertEqual(len(st.failures(bad)), 7)
        self.assertFalse(st.passed(st.precheck([3990, 3985], None, None)))

    def test_backup_needs_unseal_and_is_verified(self):
        sim = adapters.SimAdapter()
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(IOError):
                st.backup(sim, "bq40z50", tmp, "SN1")
            sim.write_mac_word(0x0414)          # simulator: any key word unseals
            meta = st.backup(sim, "bq40z50", tmp, "SN1")
            info = json.loads(meta.read_text())
            self.assertEqual((info["bytes"], info["chip"]), (0x2000, "bq40z50"))
            self.assertEqual(st.check_backup(meta, "SN1")[0], True)
            self.assertFalse(st.check_backup(meta, "SN2")[0])
            self.assertFalse(st.check_backup(meta, "SN1", now=info["time"] + 13 * 3600)[0])
            meta.with_suffix(".bin").write_bytes(b"x")
            self.assertFalse(st.check_backup(meta)[0])
            self.assertTrue(all(w not in (0x0029, 0x0041) for w in sim.writes if isinstance(w, int)))
        with self.assertRaises(st.Refused):
            st.read_data_flash(object())

    def test_error_clear_refuses_pf_and_sealed(self):
        sim = adapters.SimAdapter()             # simulator starts with a PF bit set and SEALED
        with self.assertRaises(st.Refused):
            st.clear_service_errors(sim, "bq40z50", self.good_checks(), sleep=lambda s: None)
        sim._mac[0x0053] = 0
        with self.assertRaises(st.Refused):     # sealed
            st.clear_service_errors(sim, "bq40z50", self.good_checks(), sleep=lambda s: None)
        with self.assertRaises(st.Refused):     # failed pre-checks: nothing written
            before = list(sim.writes)
            st.clear_service_errors(sim, "bq40z50", self.good_checks(backup=(None, "none")), sleep=lambda s: None)
        self.assertEqual(sim.writes, before)
        sim.write_mac_word(0x0414)
        report = st.clear_service_errors(sim, "bq40z50", self.good_checks(), sleep=lambda s: None)
        self.assertTrue(report["ok"])
        self.assertIn(0x0041, sim.writes)
        self.assertNotIn(0x0029, sim.writes)
        self.assertEqual(st.read_cbstatus(sim, "bq40z50"), 0)
        with self.assertRaises(st.Refused):
            st.clear_service_errors(sim, "not-a-chip", self.good_checks())

    def test_status_table_marks_unverified(self):
        text = st.status_text()
        self.assertIn("Calibration: Planned", text)
        self.assertIn("Reset on vacuum and scooter packs: Disabled", text)
        self.assertNotIn("verified on real", text.lower())


if __name__ == "__main__":
    unittest.main()
