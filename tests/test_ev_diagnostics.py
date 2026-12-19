"""Deterministic EV-only diagnostics and live transport lifecycle tests."""
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import ev_diagnostics as d


class DiagnosticsTests(unittest.TestCase):
    def test_simulated_fault_and_weak_group(self):
        s = d.DeterministicSimulator().read()
        stats = d.analyze(s)
        self.assertEqual(stats["minimum"][0], 3)
        self.assertEqual(stats["faults"][0]["meaning"], "cell undervoltage")
        self.assertGreater(stats["spread_mv"], 190)
        self.assertEqual(s.source, "simulated")

    def test_changing_readings_and_repair(self):
        simulator = d.DeterministicSimulator()
        a, b = simulator.read(), simulator.read()
        self.assertNotEqual(a.groups_mv, b.groups_mv)
        result = d.compare(a, d.DeterministicSimulator(repaired=True).read())
        self.assertLess(result["spread_after_mv"], result["spread_before_mv"])
        self.assertEqual(result["unresolved_fault_bits"], 0)

    def test_reject_cross_job_profile_and_provenance(self):
        baseline = d.DeterministicSimulator().read()
        for other in (d.DeterministicSimulator(job="OTHER").read(),
                      d.DeterministicSimulator().read().__class__(
                          baseline.job, "OTHER", baseline.timestamp, baseline.groups_mv,
                          baseline.current_a, baseline.soc_pct, baseline.temps_c,
                          baseline.flags, baseline.source),
                      d.Sample(baseline.job, baseline.profile, baseline.timestamp,
                               baseline.groups_mv, baseline.current_a, baseline.soc_pct,
                               baseline.temps_c, baseline.flags, "imported")):
            with self.assertRaises(ValueError):
                d.compare(baseline, other)

    def test_unknown_flags_not_healthy(self):
        sample = d.DeterministicSimulator().read()
        sample = d.Sample(sample.job, sample.profile, 0, sample.groups_mv,
                          None, None, (), None, "simulated")
        self.assertIsNone(d.analyze(sample)["faults"])

    def test_invalid_group_scale(self):
        s = d.DeterministicSimulator().read()
        with self.assertRaises(ValueError):
            d.Sample(s.job, s.profile, s.timestamp, (0, 3500), 0, 50, (), 0, "simulated")

    def test_disconnect_stale_reconnect(self):
        sim = d.DeterministicSimulator()
        session = d.LiveSession(sim, interval=0.05)
        session.start()
        deadline = time.monotonic()+2
        while len(session.history) < 2 and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertGreaterEqual(len(session.history), 2)
        self.assertFalse(session.stale)
        sim.connected = False
        session.thread.join(2)
        self.assertTrue(session.stale)
        self.assertTrue(session.error)
        with self.assertRaises(RuntimeError):
            session.start()
        new = d.LiveSession(d.DeterministicSimulator(), interval=0.05)
        new.start()
        time.sleep(0.1)
        self.assertTrue(new.stop())
        self.assertTrue(new.stale)

    def test_export_fidelity(self):
        s = d.DeterministicSimulator().read()
        data = d.export_csv([s])
        self.assertIn(s.raw_hex, data)\n        self.assertTrue(bytes.fromhex(s.raw_hex).startswith(bytes([0xdd, 4, 0, 8])))
        self.assertEqual(data.count("\n"), 5)
        self.assertIn("G003,3510", data)

    def test_mismatch_stops_worker(self):
        class Swapping:
            def __init__(self): self.n = 0
            def read(self):
                self.n += 1
                return d.DeterministicSimulator(job=str(self.n)).read()
            def close(self): pass
        s = d.LiveSession(Swapping(), interval=0.05)
        s.start()
        s.thread.join(2)
        self.assertIn("mismatch", s.error)
        self.assertTrue(s.stale)


if __name__ == "__main__":
    unittest.main()
