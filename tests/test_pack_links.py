"""Pack links: framing, decoders, replay, read-only links, profiles and the page."""
import os
import random
import struct
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pack_catalog
import pack_decoders as dec
import pack_transport as link
from pack_frames import FROM_PACK, TO_PACK, Splitter, Telemetry

CAPTURES = ROOT / "data" / "pack_captures"


def capture(name):
    return link.parse_capture((CAPTURES / (name + ".txt")).read_text(encoding="utf-8"))


def decoded(name):
    session, results = link.replay(name, capture(name)[1])
    return session.telemetry, session, results


def one(codec, raw, direction=FROM_PACK, context=None):
    session = link.Session(codec)
    session.context.update(context or {})
    results = session.feed(link.Chunk(raw, direction))
    return session.telemetry, results


class RealCaptures(unittest.TestCase):
    def test_every_example_decodes_without_damage(self):
        self.assertEqual({p.stem for p in CAPTURES.glob("*.txt")}, set(dec.CODECS))
        for name in dec.CODECS:
            with self.subTest(name):
                meta, _ = capture(name)
                self.assertEqual(meta["codec"], name)
                self.assertIn(meta["origin"], ("real capture", "synthetic"))
                self.assertTrue(meta["source"].startswith("https://") and meta["licence"])
                _, session, results = decoded(name)
                self.assertGreater(session.good, 0)
                self.assertEqual((session.damaged, session.skipped), (0, 0), [r[2] for r in results])

    def test_g11(self):
        t, _, results = decoded("xiaomi-g11")
        states = [d.telemetry for f, d, _ in results if d.name == "Charge state"]
        self.assertEqual((states[0].soc, states[0].state), (100, "Charger not connected"))
        self.assertEqual((t.soc, t.state), (63, "Charger connected"))
        self.assertGreater(max(d.telemetry.power or 0 for _, d, _ in results), 300)
        # The protocol carries none of these, so nothing may be shown.
        self.assertEqual((t.cells, t.temperatures, t.voltage, t.current, t.cycles, t.soh, t.faults), (None,) * 7)

    def test_g11_documented_frames_and_unknown_status(self):
        t, _ = one("xiaomi-g11", bytes.fromhex("FC42415F00D50601BE01FB"))
        self.assertEqual(t.power, 95)
        self.assertIn(("Load current (raw, probably mA)", "1749"), t.extra)
        body = bytes([0x45, 0x41, 0x40, 50, 0x64, 0])
        t, _ = one("xiaomi-g11", b"\xFC" + body + struct.pack("<H", sum(body)) + b"\xFB")
        self.assertEqual(t.state, "Undocumented status 0x40")

    def test_m365(self):
        t, _, _ = decoded("xiaomi-m365")
        self.assertEqual((t.voltage, t.current, t.soc, t.soh, t.remaining_ah, t.cycles), (41.05, 0.01, 99, 98, 7.734, 1))
        self.assertEqual(t.cells, (4098, 4106, 4107, 4105, 4102, 4109, 4110, 4109, 4111, 4103))
        self.assertEqual([v for _, v in t.temperatures], [29, 29])
        self.assertIsNone(t.faults)                     # the recording has no status register

    def test_scooter_status_bits_and_charge_current(self):
        data = struct.pack("<6H", 1 << 6 | 1 << 9 | 1 << 10, 1000, 50, 0xFF38, 3700, 20 << 8 | 10)
        body = bytes([len(data) + 2, 0x25, 1, 0x30]) + data
        t, _ = one("xiaomi-m365", b"\x55\xAA" + body + struct.pack("<H", 0xFFFF ^ sum(body)))
        self.assertEqual((t.current, t.faults), (-2.0, ("Overvoltage", "Overheated")))
        self.assertEqual([v for _, v in t.temperatures], [-10, 0])

    def test_ninebot(self):
        t, _, _ = decoded("ninebot-es")
        self.assertEqual((t.serial, t.firmware, t.voltage, t.current, t.full_ah), ("EXAMPLE0000001", "1.1.5", 38.9, 1.5, 5.1))

    def test_jk_ttl(self):
        t, _, _ = decoded("jk-ttl")
        self.assertEqual((t.voltage, t.current, t.soc, len(t.cells), t.cells[:2]), (53.13, 0, 94, 13, (4092, 4047)))
        self.assertEqual((t.charge_fet, t.discharge_fet, t.faults), (False, False, ()))

    def test_jk_current_sign_negative_temperature_and_unknown_tag(self):
        def frame(body):
            raw = b"NW" + struct.pack(">H", len(body) + 18) + bytes(4) + b"\x06\x00\x01" + body + bytes(4) + b"\x68\0\0"
            return raw + struct.pack(">H", sum(raw[:-2]) & 0xFFFF)
        t, _ = one("jk-ttl", frame(bytes.fromhex("80 0065 84 80D0 C0 01")))
        self.assertEqual((t.current, t.temperatures), (-2.08, (("MOSFET", -1),)))
        t, _ = one("jk-ttl", frame(bytes.fromhex("84 00D0")))
        self.assertIsNone(t.current)                    # encoding not declared: raw only
        t, results = one("jk-ttl", frame(bytes.fromhex("85 40 46 00 64")))
        self.assertIn("Undocumented register 0x46", results[0][2])
        self.assertIsNone(t.soc)

    def test_ant(self):
        t, _, results = decoded("ant-old")
        first = results[0][1].telemetry
        self.assertEqual((first.voltage, first.current, first.soc, len(first.cells)), (48.8, 8.0, 41, 14))
        self.assertEqual(len(t.temperatures), 4)        # -40 marks sensors that are not fitted
        t, _, _ = decoded("ant-new")
        self.assertEqual((t.voltage, t.current, t.soc, t.soh, t.state), (52.84, 0.3, 91, 100, "Idle"))
        self.assertEqual((t.cells[0], t.cells[15], t.design_ah, t.model), (3300, 3305, 280.0, "16ZM"))

    def test_seplos_and_pace(self):
        t, _, _ = decoded("seplos-v2")
        self.assertEqual((t.voltage, t.current, t.soc, t.cycles, t.remaining_ah, t.full_ah), (52.8, 6.76, 78.7, 70, 133.9, 170))
        self.assertEqual((t.cells[0], t.temperatures[0][1], t.faults), (3287, 25.1, ("Cell 11 low", "Cell difference")))
        t, _, _ = decoded("pace-v25")
        self.assertEqual((t.voltage, t.current, t.cycles, t.remaining_ah, t.design_ah), (52.429, 2.25, 140, 48.19, 100))
        self.assertEqual((t.temperatures[0][1], t.soc, t.charge_fet, t.discharge_fet), (24.1, None, True, True))
        self.assertIn("another profile", one("pace-v25", capture("seplos-v2")[1][1].data)[1][0][2])

    def test_jbd_daly_metabo_bosch(self):
        t, _, _ = decoded("jbd")
        self.assertEqual((t.voltage, t.soc, len(t.cells), t.cells[6]), (58.88, 72, 15, 3895))
        t, _, _ = decoded("daly")
        self.assertEqual((t.voltage, t.current, t.soc, len(t.cells), t.cells[-1]), (48.1, 3.5, 76.5, 13, 3712))
        t, _, _ = decoded("metabo-cas")
        self.assertEqual((t.cells, t.voltage, t.design_ah), ((3710, 3712, 3709, 3711, 3650), 18.492, 4.0))
        t, _, _ = decoded("bosch-powerpack")
        self.assertEqual(t.soc, 100)
        self.assertAlmostEqual(t.voltage, 41.65, delta=0.2)

    def test_metabo_fault_and_unknown_scale(self):
        self.assertEqual(one("metabo-cas", bytes.fromhex("80060179"))[0].faults, ("Pack fault flag, code 0x01",))
        t, _ = one("metabo-cas", bytes([0x8A, 0xE4, 0x02, -(0x8A + 0xE4 + 2) & 255]))
        self.assertIsNone(t.cells)                      # no guess while the scale is unknown
        self.assertIn("raw", t.extra[0][0])

    def test_daly_cells_out_of_order_are_refused(self):
        frames = [c.data for c in capture("daly")[1] if c.data[2] == 0x95 and c.direction == FROM_PACK]
        t, results = one("daly", frames[1] + frames[0], context={"daly_count": 6})
        self.assertEqual(results[0][2], "Cell frame out of order")
        self.assertIsNone(t.cells)

    def test_xgt(self):
        t, _, _ = decoded("makita-xgt")
        self.assertEqual((t.model, t.cells, t.soc), ("BL4050F", None, None))

        def reply(low, high):
            body = bytes([0xC0, 0, low, high, 0])
            return bytes([0xCC, (0xCC + sum(body)) & 255]) + body + b"\x33"
        requests = dec.requests("makita-xgt")
        session = link.Session("makita-xgt")
        session.feed(link.Chunk(reply(5, 0), FROM_PACK))
        self.assertEqual((session.unknown, session.telemetry), (1, Telemetry()))    # register not known
        session.feed(link.Chunk(requests[0], TO_PACK))
        session.feed(link.Chunk(reply(5, 1), FROM_PACK))
        self.assertEqual(session.telemetry.cycles, 261)


class DamagedData(unittest.TestCase):
    def test_single_bit_errors_are_never_accepted(self):
        for name in dec.CODECS:
            if name == "bosch-powerpack":               # the CAN controller checks its own frames
                continue
            chunk = next(c for c in capture(name)[1] if c.direction != TO_PACK)
            for bit in range(0, len(chunk.data) * 8, 3):
                raw = bytearray(chunk.data)
                raw[bit // 8] ^= 1 << bit % 8
                splitter = Splitter(dec.CODECS[name]())
                frames = splitter.feed(raw, chunk.direction) + splitter.flush()
                self.assertFalse([f for f in frames if not f.error and len(f.raw) == len(raw)], (name, bit))

    def test_truncated_then_good(self):
        for name in dec.CODECS:
            if name == "bosch-powerpack":
                continue
            chunk = next(c for c in capture(name)[1] if c.direction != TO_PACK)
            session = link.Session(name)
            results = session.feed(link.Chunk(chunk.data[:-3], chunk.direction))
            results += session.quiet()
            self.assertEqual((session.good, session.damaged > 0), (0, True), name)
            results = session.feed(chunk) + session.quiet()
            self.assertEqual(session.good, 1, name)

    def test_byte_by_byte_and_noise(self):
        for name in dec.CODECS:
            if name == "bosch-powerpack":
                continue
            _, chunks = capture(name)
            whole, _ = link.replay(name, chunks)
            slow = link.Session(name)
            for chunk in chunks:
                slow.feed(link.Chunk(b"\x00\x01", chunk.direction))
                for byte in chunk.data:
                    slow.feed(link.Chunk(bytes([byte]), chunk.direction))
            slow.quiet()
            self.assertEqual((slow.good, slow.telemetry), (whole.good, whole.telemetry), name)
            self.assertEqual(slow.skipped, 2 * len(chunks), name)

    def test_random_bytes_never_crash_and_stay_bounded(self):
        rng = random.Random(56)
        for name, codec in dec.CODECS.items():
            session = link.Session(name)
            for _ in range(400):
                data = bytearray(rng.randrange(256) for _ in range(rng.randrange(1, 60)))
                if codec.starts and rng.random() < 0.5:
                    data[:1] = getattr(codec, "HEAD", bytes([rng.choice(codec.starts)]))
                if codec.starts:
                    session.feed(link.Chunk(bytes(data)))
                    self.assertLessEqual(sum(map(len, session.splitter.pending.values())), 2048 + 60)
                else:
                    session.feed(link.Chunk(bytes(data[:8]), can_id=rng.choice((0x203, 0x2AA, 0x111))))
            session.quiet()

    def test_mutated_captures_with_valid_checksums_never_crash(self):
        # Contents that pass the checksum but make no sense must end as an error, not an exception.
        rng = random.Random(57)
        for name in dec.CODECS:
            codec = dec.CODECS[name]()
            raws = [c for c in capture(name)[1] if c.direction != TO_PACK]
            with mock.patch.object(type(codec), "check", return_value=""):
                for _ in range(300):
                    chunk = rng.choice(raws)
                    data = bytearray(chunk.data)
                    for _ in range(rng.randrange(1, 5)):
                        data[rng.randrange(len(data))] = rng.randrange(256)
                    link.replay(name, [link.Chunk(bytes(data), chunk.direction, chunk.can_id)])

    def test_out_of_range_values_are_refused(self):
        for bad in (dict(soc=101), dict(voltage=-1), dict(cells=(7000,)), dict(temperatures=(("x", 300),))):
            with self.assertRaises(ValueError):
                Telemetry(**bad)
        body = bytes([0x45, 0x41, 0x44, 200, 0x64, 0])
        t, results = one("xiaomi-g11", b"\xFC" + body + struct.pack("<H", sum(body)) + b"\xFB")
        self.assertIn("soc 200", results[0][2])
        self.assertIsNone(t.soc)


class CaptureFiles(unittest.TestCase):
    def test_round_trip(self):
        for name in dec.CODECS:
            meta, chunks = capture(name)
            self.assertEqual(link.parse_capture(link.format_capture(chunks, **meta)), (meta, chunks), name)

    def test_other_tools(self):
        _, chunks = link.parse_capture("(1700.5) can0 203#001A3CDA62000000\n")
        self.assertEqual((chunks[0].can_id, chunks[0].time, chunks[0].data[4]), (0x203, 1700.5, 98))
        _, chunks = link.parse_capture("t_ms,id_hex,ext,rtr,rpt,dlc,data_hex\n1000,2AA,0,0,0,8,738CA25400000000\n5,1,0,1,0,0,\n")
        self.assertEqual(link.replay("bosch-powerpack", chunks)[0].telemetry.voltage, 41.556)
        _, chunks = link.parse_capture("Time [s],Value,Parity Error\n0.1,0xFC,\n0.2,0x45,\n")
        self.assertEqual(b"".join(c.data for c in chunks), b"\xFC\x45")

    def test_bad_files(self):
        for text in ("", "# only a comment", "hello", "FC 4", "FFFFFFFF#00", "203#001122334455667788", "id,data\nzz,00"):
            with self.assertRaises(ValueError, msg=text):
                link.parse_capture(text)
        with self.assertRaises(ValueError):
            link.replay("jbd", [link.Chunk(b"\0", can_id=1)])
        with self.assertRaises(ValueError):
            link.replay("bosch-powerpack", [link.Chunk(b"\0")])


class Links(unittest.TestCase):
    def test_requests_are_reads(self):
        """The full list of what can ever be transmitted, checked per protocol."""
        self.assertEqual((dec.requests("xiaomi-g11"), dec.requests("bosch-powerpack")), ((), ()))
        self.assertTrue(all(q[2:5] == b"\x03\x22\x01" for q in dec.requests("xiaomi-m365")))
        self.assertTrue(all(q[2:6] == b"\x01\x20\x22\x01" for q in dec.requests("ninebot-es")))
        self.assertEqual([q[8] for q in dec.requests("jk-ttl")], [6])
        self.assertEqual([q[2] for q in dec.requests("ant-new")], [1])
        self.assertEqual([q.hex() for q in dec.requests("ant-old")], ["5a5a00000101"])
        self.assertEqual([q[1:3] for q in dec.requests("jbd")], [b"\xA5\x03", b"\xA5\x04", b"\xA5\x05"])
        self.assertEqual([q[2] for q in dec.requests("daly")], [0x90, 0x94, 0x92, 0x93, 0x95, 0x98])
        self.assertTrue(all(q[1:3] == b"\0\0" and q[0] not in (0xC0, 0xC4) for q in dec.requests("metabo-cas")))
        self.assertEqual({q[2] for q in dec.requests("makita-xgt")}, {0xC0, 0xDD})
        for name in ("seplos-v2", "pace-v25"):
            self.assertEqual([q[7:9] for q in dec.requests(name, 1)], [b"42", b"44"])
            with self.assertRaises(ValueError):
                dec.requests(name, 16)
        self.assertEqual(dec.requests("seplos-v2")[0], b"~20004642E00200FD37\r")
        self.assertEqual(dec.requests("pace-v25", 1), (b"~25014642E00201FD30\r", b"~25014644E00201FD2E\r"))
        for name in dec.CODECS:                         # each request is a well-formed frame of its protocol
            for q in dec.requests(name) if name != "ant-old" else ():
                self.assertEqual(one(name, q, TO_PACK)[1][0][1].name, "Read request", name)

    def test_nothing_else_can_be_sent(self):
        port = mock.Mock()
        sender = link.ReadLink(port, "jbd")
        for packet in (b"", bytes.fromhex("DDA5E1020002FF1B77"), bytes.fromhex("DD5A000256780000"), sender.requests[0] + b"\0"):
            with self.assertRaises(PermissionError):
                sender.send(packet)
        port.send.assert_not_called()
        with self.assertRaises(ValueError):
            link.poll(port, "xiaomi-g11", threading.Event(), lambda c: None)
        port.send.assert_not_called()

    def test_no_reset_command_is_shipped(self):
        source = "".join((ROOT / "src" / n).read_text(encoding="utf-8") for n in
                         ("pack_decoders.py", "pack_transport.py", "pack_frames.py", "pack_link_ui.py", "pack_catalog.py"))
        for text in ("0xD9", "0xD2", "0x96, 0xA5", "SecurityAccess"):
            self.assertNotIn(text, source)

    def test_simulated_read(self):
        clock = iter(i * 0.1 for i in range(10 ** 6))
        for name, echo in (("metabo-cas", True), ("daly", False), ("ant-new", False), ("ninebot-es", True)):
            seen = []
            port = link.SimulatedLink(capture(name)[1], echo)
            link.poll(port, name, threading.Event(), seen.append, rounds=1, clock=lambda: next(clock))
            session = link.Session(name)
            for chunk in seen:
                session.quiet() if chunk is None else session.feed(chunk)
            self.assertEqual(session.damaged, 0, name)
            self.assertIsNotNone(session.telemetry.voltage or session.telemetry.cells, name)

    def test_silent_pack_times_out(self):
        clock = iter(i * 0.1 for i in range(10 ** 6))
        seen = []
        n = link.poll(link.SimulatedLink([]), "jbd", threading.Event(), seen.append, rounds=1, clock=lambda: next(clock))
        self.assertEqual((n, [c.direction for c in seen if c]), (0, [TO_PACK] * 3))

    def test_listen_never_sends(self):
        port, stop, seen = mock.Mock(), threading.Event(), []
        data = [b"\xFC\x45", b"", b""]
        port.receive.side_effect = lambda: data.pop(0) if data else stop.set()
        times = iter(range(100))
        link.listen(port, stop, seen.append, clock=lambda: next(times))
        self.assertEqual((seen[0].data, seen[1]), (b"\xFC\x45", None))
        port.send.assert_not_called()

    def test_msb_first_serial(self):
        with mock.patch.dict(sys.modules, serial=mock.Mock()):
            port = link.SerialLink("COM1", 9600, "E", True)
            sys.modules["serial"].Serial.assert_called_once()
            self.assertEqual(sys.modules["serial"].Serial.call_args[1]["parity"], "E")
            port.port.in_waiting = 2
            port.port.read.return_value = b"\xA5\x33"
            self.assertEqual(port.receive(), b"\xA5\xCC")
            port.send(b"\xCC\x54")
            port.port.write.assert_called_once_with(b"\x33\x2A")

    def test_can_needs_linux(self):
        with mock.patch.object(sys, "platform", "win32"), self.assertRaises(ValueError):
            link.CanLink("can0")


class Profiles(unittest.TestCase):
    def setUp(self):
        self.data = pack_catalog.load()

    def test_every_decoder_has_a_profile_and_every_vacuum_is_listed(self):
        profiles = self.data["profiles"]
        self.assertEqual({p["codec"] for p in profiles} - {None}, set(dec.CODECS))
        text = " ".join(m for p in profiles for m in p["models"])
        for model in ("G9", "G10", "G11", "K10", "V11", "T10", "T20", "T30", "Roborock"):
            self.assertIn(model, text)

    def test_nothing_claims_hardware_or_recovery(self):
        for p in self.data["profiles"]:
            self.assertIn(p["status"], ("research-only", "simulated"))
            self.assertEqual(p["recovery"]["state"], "disabled")
            self.assertIn("Disabled.", pack_catalog.guide(p))
            if p["codec"]:
                self.assertEqual(capture(p["codec"])[0]["origin"], p["evidence"])

    def test_validation_blocks_false_claims(self):
        def broken(index, **change):
            data = pack_catalog.load()
            data["profiles"][index].update(change)
            with self.assertRaises(ValueError):
                pack_catalog.validate(data)
        broken(0, recovery=dict(state="enabled", reason="x"))
        broken(0, modes=["listen", "read"])
        broken(0, sources=[])
        broken(0, status="supported")
        broken(1, reads=["Voltage"])
        broken(1, id=self.data["profiles"][0]["id"])

    def test_photo_is_bundled(self):
        for p in self.data["profiles"]:
            if p["photo"]:
                self.assertTrue((ROOT / p["photo"]).is_file())
        self.assertTrue((ROOT / "docs/visual-help/LICENSE-XIAOMI-G11.txt").is_file())


@unittest.skipIf(sys.platform.startswith("linux") and not os.environ.get("DISPLAY"), "Tk needs a display")
class Page(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        from tkinter import ttk
        import pack_link_ui
        self.ui = pack_link_ui
        self.root = tk.Tk()
        self.addCleanup(self.root.destroy)
        nb = ttk.Notebook(self.root)
        nb.pack()
        self.app = mock.Mock(adapter=None)
        self.app.controller_busy.return_value = False
        self.page = pack_link_ui.PackLinks(nb, self.app)
        self.root.update()

    def choose(self, ident):
        p = next(p for p in self.page.profiles if p["id"] == ident)
        self.page.category.set(p["category"])
        self.page.pick_category()
        self.page.model.set(p["name"])
        self.page.pick_model()
        self.root.update()

    def rows(self):
        t = self.page.table
        return {t.item(i, "text"): t.item(i, "values")[0] for i in t.get_children()}

    def on(self):
        return {k for k, b in self.page.buttons.items() if str(b.cget("state")) == "normal"}

    def test_buttons_follow_the_profile(self):
        for p in self.page.profiles:
            self.choose(p["id"])
            expected = {"logic"} | (set() if p["status"] == "research-only" else {"example", "open"} | set(p["modes"]))
            self.assertEqual(self.on(), expected, p["id"])
            self.assertIn(p["name"], self.page.help.get("1.0", "end"))

    def test_example_is_labelled_and_cleared(self):
        for p in self.page.profiles:
            if p["codec"]:
                self.choose(p["id"])
                self.page.example()
                self.assertTrue(self.page.status.cget("text").startswith("EXAMPLE, not your pack"))
                self.assertTrue(self.rows())
        self.choose("dreame")
        self.assertEqual((self.rows(), self.page.status.cget("text")), ({}, ""))

    def test_logic_capture_decodes_or_keeps_raw(self):
        sys.path.insert(0, str(ROOT / "tests"))
        from test_capture_import import NINEBOT_REPLY, uart_wave, i2c_wave
        import capture_import as ci
        cap = ci.Capture(1_000_000, ["RX"], [uart_wave(NINEBOT_REPLY, 1_000_000, 115200)], "test.sr")
        self.choose("ninebot-es")
        self.assertEqual(self.page.take_logic(cap, 0, "uart", 115200), 1)
        self.assertEqual(self.rows()["Voltage"], "38.90 V")
        self.choose("dreame")                           # research only: raw bytes kept for saving, nothing decoded
        self.page.take_logic(cap, 0, "uart", 115200)
        self.assertIn("save", self.on())
        self.assertEqual(self.rows(), {})
        self.assertIn("no decoder yet", self.page.log.get("1.0", "end"))
        with self.assertRaises(ValueError):
            self.page.take_logic(ci.Capture(1_000_000, ["RX"], [b"\x01" * 5000], "idle.sr"), 0, "uart", 9600)
        scl, sda = i2c_wave([(0x0B, 0, [0x09], False), (0x0B, 1, [0x4E, 0x3E], True)])
        self.page.take_logic(ci.Capture(100_000, ["SCL", "SDA"], [scl, sda], "i2c.sr"), 0, "i2c", sda=1)
        self.assertIn("Voltage", self.page.log.get("1.0", "end"))

    def test_save_open_and_wrong_model(self):
        self.choose("jbd")
        self.page.example()
        before = self.rows()
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.txt")
            with mock.patch.object(self.ui.filedialog, "asksaveasfilename", return_value=path):
                self.page.save()
                self.page.clear()
                self.page.load(path)
                self.assertEqual(self.rows(), before)
                self.page.report()
                self.assertIn("58.88 V", Path(path).read_text(encoding="utf-8"))
                self.page.save()
            self.choose("daly")
            with self.assertRaises(ValueError):
                self.page.load(path)

    def test_live_read_with_simulated_pack(self):
        self.choose("jbd")
        self.page.port.set("COM9")
        port = link.SimulatedLink(capture("jbd")[1])
        with mock.patch.object(self.page, "open_link", return_value=port), \
                mock.patch.object(self.ui.messagebox, "askokcancel", return_value=True):
            self.page.connect("read")
            self.assertEqual(self.on(), {"stop"})
            self.wait(lambda: "Cell 15" in self.rows())
            self.page.buttons["stop"].invoke()
            self.wait(lambda: not self.page.busy)
        self.assertEqual(self.rows()["Voltage"], "58.88 V")
        self.assertIn("save", self.on())

    def test_failures_are_shown(self):
        self.choose("jbd")
        with self.assertRaises(ValueError):
            self.page.connect("read")                   # no port
        self.page.port.set("COM9")
        self.app.adapter = object()
        with self.assertRaises(ValueError):
            self.page.connect("read")                   # main adapter still connected
        self.app.adapter = None
        with mock.patch.object(self.page, "open_link", side_effect=OSError("port is busy")), \
                mock.patch.object(self.ui.messagebox, "askokcancel", return_value=True), \
                mock.patch.object(self.ui.messagebox, "showerror") as shown:
            self.page.connect("read")
            self.wait(lambda: not self.page.busy)
        self.assertEqual(shown.call_args[0][1], "port is busy")

    def wait(self, ready, seconds=10):
        import time
        end = time.monotonic() + seconds
        while not ready():
            self.assertLess(time.monotonic(), end, "timed out")
            self.root.update()
            time.sleep(0.02)


if __name__ == "__main__":
    unittest.main()
