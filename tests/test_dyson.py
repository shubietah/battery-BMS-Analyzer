#!/usr/bin/env python3
"""Dyson support and the shared read rule (read until a reading, then stop).
Run: python3 -I tests/test_dyson.py   (no GUI, no hardware)"""
import itertools
import os
import sys
import tempfile
import unittest
from unittest.mock import Mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

import bms_dyson as d
import bms_obi as obi
import bms_profiles as p
import hexedit
from read_until import Cancelled, Retry, until_found

# One pack data reply recorded on a stock V11 pack fitted to its vacuum (published bus capture in the
# V11_Dyson_BMS project, doc/capture_original_handshake_running.txt). Used as a known-answer vector.
RECORDED = bytes.fromhex(
    "12 38 00 C1 01 C0 02 01 37 01 10 00 81 01 00 00 01 10 01 21 01 00 00 01 10 0D 25 02 00 7E 23 01 10 02 22 "
    "04 00 00 00 00 00 01 10 05 81 02 00 C8 0D 01 10 06 81 01 00 01 BA 3B 2C 2F 12")


def tlv(key, value):
    return bytes([1]) + bytes(key) + len(value).to_bytes(2, "little") + bytes(value)


def pack_reply(soc_x100, runtime=0, charger=0, trigger=0, counter=0x42):
    body = (bytes([0x38, 0x00, d.PACK_DATA, 0x01, 0xC0, 0x02, 0x01, counter])
            + tlv((0x10, 0x00, 0x81), [trigger]) + tlv((0x10, 0x01, 0x21), [charger])
            + tlv((0x10, 0x0D, 0x25), soc_x100.to_bytes(2, "little"))
            + tlv((0x10, 0x02, 0x22), runtime.to_bytes(4, "little"))
            + tlv((0x10, 0x05, 0x81), soc_x100.to_bytes(2, "little")) + tlv((0x10, 0x06, 0x81), [1]))
    frame = bytes([d.DELIM]) + body + d.crc32_dyson(body).to_bytes(4, "little") + bytes([d.DELIM])
    assert frame[1] + 5 == len(frame)
    return frame


class FakeSerial:
    def __init__(self, chunks):
        self.chunks = list(chunks)
        self.closed = False

    def read(self, size=1):
        return self.chunks.pop(0) if self.chunks else b""

    def write(self, data):
        raise AssertionError("must never write")

    def close(self):
        self.closed = True


def ticking():
    counter = itertools.count()
    return lambda: next(counter) * 0.3


class Frames(unittest.TestCase):
    def test_recorded_frame(self):
        frame = d.unstuff(RECORDED)
        self.assertTrue(d.frame_ok(frame))
        rec = d.decode_pack_data(frame)
        self.assertEqual(rec["fields"]["State of charge"][1], 0x237E)      # 90.86 %
        self.assertEqual(rec["fields"]["Trigger"][1], 0)
        self.assertIn("90.86 %", d.render_line(rec, "COM5", (1, 1, 0, 0)))

    def test_built_frame_and_stuffing(self):
        frame = pack_reply(0x1213, runtime=0x01DB, charger=1, trigger=1)    # both stuffed bytes appear
        wire = d.stuff(frame)
        self.assertIn(bytes((d.ESC, d.ESC_DELIM)), wire)
        self.assertIn(bytes((d.ESC, d.ESC_ESC)), wire)
        self.assertEqual(d.unstuff(wire), frame)
        splitter = d.FrameSplitter()
        out = splitter.feed(b"\x00\xff" + wire[:20]) + splitter.feed(wire[20:])
        self.assertEqual(out, [frame])
        rec = d.decode_pack_data(out[0])
        text = d.render_line(rec, "COM7", (1, 1, 0, 0))
        for token in ("46.27 %", "7 min 55 s", "Charger connected", "yes"):
            self.assertIn(token, text)

    def test_corrupt_frames_rejected(self):
        frame = bytearray(pack_reply(5000))
        frame[30] ^= 1
        self.assertFalse(d.frame_ok(bytes(frame)))
        self.assertIsNone(d.decode_pack_data(bytes(frame)))
        self.assertFalse(d.frame_ok(pack_reply(5000)[:-6] + b"\x12"))
        self.assertIsNone(d.decode_pack_data(pack_reply(10001)))

    def test_vacuum_request_crc(self):
        body = bytes([0x21, 0x00, d.VACUUM_DATA, 0x01, 0xC0, 0x01, 0x02, 0x07]) + bytes(24) + b"\xAA\xBB"
        frame = bytes([d.DELIM]) + body + d.crc16_dyson(body).to_bytes(2, "little") + bytes([d.DELIM])
        self.assertTrue(d.frame_ok(frame))
        self.assertIsNone(d.decode_pack_data(frame))


class Listener(unittest.TestCase):
    def test_listens_until_pack_reply_and_never_writes(self):
        wire = d.stuff(pack_reply(7550, counter=9))
        port = FakeSerial([b"", b"", b"", b"", b"\x12\x05garbage\x12", wire[:11], wire[11:]])
        waits = []
        text = d.listen_until("COM3", lambda: False, lambda n, why: waits.append(why),
                              opener=lambda: port, clock=ticking())
        self.assertIn("75.50 %", text)
        self.assertIn("listen only", text)
        self.assertTrue(waits and "silent" in waits[0])
        self.assertTrue(port.closed)

    def test_stop(self):
        port = FakeSerial([])
        stop = iter([False, False, False, True, True, True, True])
        with self.assertRaises(Cancelled):
            d.listen_until("COM3", lambda: next(stop), opener=lambda: port, clock=ticking())
        self.assertTrue(port.closed)

    def test_listen_only_wrapper(self):
        with self.assertRaises(PermissionError):
            d.ListenOnly(FakeSerial([])).write(b"\x12")
        with self.assertRaises(ValueError):
            d.listen_until("", lambda: False)


class ReadRule(unittest.TestCase):
    def test_until_found(self):
        calls = []

        def attempt():
            calls.append(1)
            if len(calls) < 3:
                raise Retry("not yet")
            return "data"
        waits = []
        self.assertEqual(until_found(attempt, lambda: False, lambda n, w: waits.append(n), 0.2, lambda s: None),
                         ("data", 3))
        self.assertEqual(waits, [1, 2])
        with self.assertRaises(Cancelled):
            until_found(attempt, lambda: True)
        with self.assertRaises(KeyError):
            until_found(Mock(side_effect=KeyError("fatal")), lambda: False)

    def test_makita_retries_until_pack_answers(self):
        msg = bytearray(40)
        msg[35] = 0x21
        data = bytearray(29)
        data[0:12] = (19500).to_bytes(2, "little") + (3900).to_bytes(2, "little") * 5
        link = Mock()
        link.write.side_effect = len
        link.read.side_effect = [bytes([1, 3, 0, 2, 5]),
                                 bytes([51, 40]) + b"\xff" * 40,              # no pack yet: blank
                                 bytes([51, 40]) + msg, bytes([204, 16]) + b"BL1850B".ljust(16, b"\0"),
                                 bytes([204, 29]) + data]
        waits = []
        text, tries = obi.read_until("COM4", lambda: False, lambda n, w: waits.append(w), opener=lambda: link,
                                     settle=0, interval=0)
        self.assertEqual(tries, 2)
        self.assertIn("BL1850B", text)
        self.assertIn("Blank", waits[0])
        link.close.assert_called_once()

    def test_makita_adapter_missing_is_not_retried(self):
        link = Mock()
        link.write.side_effect = len
        link.read.return_value = b""
        with self.assertRaises(IOError):
            obi.read_until("COM4", lambda: False, opener=lambda: link, settle=0)
        link.close.assert_called_once()


def fu_eeprom(faults, ticks=12125):
    data = bytearray(b"\xff" * 256)
    data[0:24] = b"Tinfever FU-Dyson-BMS V1".ljust(24, b"\0")
    data[24:28] = bytes(4)
    data[28:32] = ticks.to_bytes(4, "big")
    for i, (code, t) in enumerate(faults):
        data[32 + 6 * i:38 + 6 * i] = code.to_bytes(2, "big") + t.to_bytes(4, "big")
    return bytes(data)


def to_hex(eeprom):
    lines = [":020000040001F9"]
    words = b"".join(bytes((b, 0)) for b in eeprom)
    for off in range(0, len(words), 16):
        chunk = words[off:off + 16]
        addr = 0xE000 + off
        rec = bytes([len(chunk), addr >> 8, addr & 0xFF, 0]) + chunk
        lines.append(":" + (rec + bytes([(-sum(rec)) & 0xFF])).hex().upper())
    return "\n".join(lines + [":00000001FF"]) + "\n"


class Eeprom(unittest.TestCase):
    def setUp(self):
        # trigger + DISCHARGE_OC_SHUNT_PICREAD at 53.728 s; charger + CHARGE_OC_FLAG at 64.608 s
        self.image = fu_eeprom([(0x0081, 1679), (0x0402, 2019)])

    def check(self, data):
        text = d.decode_eeprom(data)
        for token in ("FU-Dyson-BMS", "388.0 s", "Logged faults  2", "53.7 s  trigger  DISCHARGE_OC_SHUNT_PICREAD",
                      "64.6 s  charger  CHARGE_OC_FLAG", "Nothing was written"):
            self.assertIn(token, text)

    def test_formats(self):
        rows = [self.image[i:i + 16] for i in range(0, 256, 16)]
        variants = {
            "read.hex": to_hex(self.image).encode(),
            "pickit.txt": "".join("%02X\t%s\n" % (i * 16, "\t".join("%02X" % b for b in r))
                                  for i, r in enumerate(rows)).encode(),
            "mplabx.txt": "".join("  ".join("%02X" % b for b in r) + "\n\n" for r in rows).encode(),
            "zeros.txt": "".join("".join("%02X00" % b for b in r[:8]) + "\n" +
                                 "".join("%02X00" % b for b in r[8:]) + "\n" for r in rows).encode(),
            "dysEEP.BIN": self.image,
        }
        with tempfile.TemporaryDirectory() as tmp:
            for name, content in variants.items():
                with self.subTest(name=name):
                    path = os.path.join(tmp, name)
                    with open(path, "wb") as f:
                        f.write(content)
                    data = d.load_eeprom(path)
                    self.assertEqual(data, self.image)
                    self.check(data)

    def test_hex_errors(self):
        bad = to_hex(self.image).replace(":10E000", ":10E001", 1)
        with self.assertRaises(ValueError):
            d.eeprom_from_hex(bad)
        with self.assertRaises(ValueError):
            d.eeprom_from_hex(":00000001FF\n")
        with self.assertRaises(ValueError):
            d.eeprom_from_text("0x1234 ABCD")

    def test_stock_and_protected(self):
        self.assertIn("read-protected", d.decode_eeprom(bytes(256)))
        self.assertIn("blank", d.decode_eeprom(b"\xff" * 256))
        self.assertIn("not public", d.decode_eeprom(bytes(range(256))))

    def test_clear_fault_log(self):
        cleared = d.clear_fault_log(self.image)
        self.assertEqual(cleared[:0x19], self.image[:0x19])
        self.assertEqual(cleared[0x1C:0x20], self.image[0x1C:0x20])        # runtime kept
        self.assertEqual(cleared[0x19], 0x20)
        self.assertEqual(cleared[0x20:], b"\xff" * 224)
        self.assertEqual(d.fault_count(self.image), 2)
        self.assertEqual(d.fault_count(cleared), 0)
        self.assertIn("No faults logged", d.decode_eeprom(cleared))
        self.assertEqual(d.eeprom_from_hex(d.eeprom_hex(cleared)), cleared)
        self.assertEqual(d.eeprom_hex(self.image), to_hex(self.image))
        for stock in (bytes(range(256)), self.image[:200]):
            with self.assertRaises(ValueError):
                d.clear_fault_log(stock)

    def test_verify_readback(self):
        cleared = d.clear_fault_log(self.image)
        ok, text = d.verify_readback(cleared, cleared, self.image)
        self.assertTrue(ok)
        self.assertIn("Fault log entries now: 0", text)
        woke = bytearray(cleared)
        woke[0x1F] ^= 0x10                                                  # pack woke: runtime moved
        ok, text = d.verify_readback(cleared, bytes(woke), self.image)
        self.assertTrue(ok)
        self.assertIn("runtime counter moved", text)
        ok, text = d.verify_readback(cleared, self.image, self.image)      # write never happened
        self.assertFalse(ok)
        self.assertIn("NOT VERIFIED", text)
        self.assertFalse(d.verify_readback(cleared, cleared[:128])[0])

    def test_firmware_check(self):
        import hashlib
        data = d.manifest()
        self.assertEqual(len(data["firmware"]), 4)
        for e in data["firmware"]:
            self.assertTrue(e["licence"].startswith("GPL-3.0") and e["source"].startswith("https://"))
        bundled = [e for e in data["firmware"] if e.get("bundled")]
        self.assertEqual(len(bundled), 1)
        import hw_firmware
        path = os.path.join(hw_firmware.DEFAULT_FW_DIR, "dyson", bundled[0]["file"])
        with open(path, "rb") as f:
            self.assertEqual(hashlib.sha256(f.read()).hexdigest(), bundled[0]["sha256"])
        self.assertTrue(os.path.exists(os.path.join(os.path.dirname(path), "COPYING")))
        text = d.check_firmware(path)
        self.assertIn("MATCH  replacement firmware tinfever FU-Dyson-BMS V1", text)
        self.assertIn("PIC16(L)F1xxx firmware", text)
        self.assertIn("FU-Dyson-BMS initial data", text)
        self.assertEqual(len(data["stock_eeprom"]), 6)
        with tempfile.TemporaryDirectory() as tmp:
            stock = bytearray(b"PS1 V16.000.09 \r" + bytes(range(240)))
            image = os.path.join(tmp, "stock.hex")
            with open(image, "w") as f:
                f.write(d.eeprom_hex(bytes(stock)))
            digest = hashlib.sha256(bytes(stock)).hexdigest()
            fake = {"stock_eeprom": [{"pcb": "228499", "model": "V7", "tag": "PS1 V16.000.09", "eeprom_sha256": digest}]}
            text = d.check_firmware(image, fake)
            self.assertIn("PIC EEPROM image only", text)
            self.assertIn("tag PS1 V16.000.09", text)
            self.assertIn("known-good stock EEPROM for PCB 228499", text)
            self.assertIn("Not in the manifest", d.check_firmware(image, {}))
        self.assertEqual(d.stock_tag(b"PS1 V10.002.00 \r\x03"), "PS1 V10.002.00")
        self.assertIsNone(d.stock_tag(self.image))
        self.assertIn("firmware tag PS1", d.decode_eeprom(bytes(stock)))

    def test_profiles_and_guides(self):
        self.assertIn(p.DYSON_LINE, p.CHOICES)
        self.assertIn(p.DYSON_PIC, p.CHOICES)
        self.assertTrue(set(p.DYSON) <= set(p.NO_SBS))
        self.assertTrue(set(p.DYSON) <= set(p.GROUPS["Dyson"]))
        import connection_catalog as cc
        self.assertEqual([r[0] for r in cc.options(p.DYSON_LINE)], ["dyson"])
        self.assertIn("dyson", cc.SERIAL)
        self.assertEqual(p.DYSON_PIC, "Dyson V6 / V7 / V8 • PICkit")
        self.assertIn("32 red blinks", d.LED_GUIDE)
        self.assertIn("Leave adapter TX unconnected", d.SERVICE_NOTES)
        for text in (d.WIRING_LINE, d.WIRING_PIC):
            self.assertIn("GND", text)
        self.assertIn("leave OPEN", d.WIRING_PIC)
        self.assertIn("SWDIO", d.WIRING_LINE)
        self.assertIn("one-way", d.FIRMWARE_GUIDE)


class Library(unittest.TestCase):
    def test_upstream_release_import(self):
        import hashlib
        import dyson_library as lib
        import firmware_library as fl
        with tempfile.TemporaryDirectory() as tmp:
            payload = b":0100000001FE\n:00000001FF\n"
            sha = hashlib.sha256(payload).hexdigest()
            data = d.manifest()
            data["firmware"][2]["assets"] = [{"name": "sample.hex", "size": len(payload),
                                              "sha256": sha, "url": "https://example.invalid/sample.hex"}]
            store = fl.Library(os.path.join(tmp, "store", "firmware.sqlite3"))
            library = lib.Library(store, data, os.path.join(tmp, "work"))
            self.assertEqual(len(library.releases(lib.MODELS[1])), 2)
            asset = library.releases(lib.MODELS[2])[0]
            path = os.path.join(tmp, "sample.hex")
            with open(path, "wb") as f:
                f.write(payload + b"!")
            with self.assertRaises(ValueError):
                library.import_release(path, asset)
            with open(path, "wb") as f:
                f.write(b"x" * len(payload))
            with self.assertRaises(ValueError):
                library.import_release(path, asset)
            self.assertEqual(store.rows(), [])
            with open(path, "wb") as f:
                f.write(payload)
            item = library.import_release(path, asset)
            self.assertTrue(item["known"])
            self.assertEqual(item["model"], lib.MODELS[2])
            self.assertIn("SAMD20 replacement firmware", d.check_firmware(path, data))
            self.assertEqual(library.import_release(path, asset)["record"], item["record"])
            self.assertEqual(len(library.choices(lib.MODELS[2])), 1)
            store.db.close()

    def test_v12_selection_and_research_are_separate(self):
        from contextlib import closing
        import hashlib
        import dyson_library as lib
        import firmware_library as fl
        with tempfile.TemporaryDirectory() as tmp:
            data = d.manifest()
            v12 = data["firmware"][3]
            self.assertEqual(lib.model_of("firmware", v12), lib.MODELS[3])
            store = fl.Library(os.path.join(tmp, "store.db"))
            with closing(store.db):
                library = lib.Library(store, data, tmp)
                asset, = library.releases(lib.MODELS[3])
                self.assertEqual(asset["sha256"], "2ea67b301f478ac2d260a309f4eb235919183b2fa7b7e8805882cfb67d487bdb")
                self.assertNotIn(asset["name"], [a["name"] for a in library.releases(lib.MODELS[2])])
                self.assertTrue(library.references(lib.MODELS[0]))
                self.assertEqual(library.releases(lib.MODELS[0]), [])
                payload = b":0100000001FE\n:00000001FF\n"
                path = os.path.join(tmp, "sample.hex")
                with open(path, "wb") as f:
                    f.write(payload)
                v12["assets"][0].update(size=len(payload), sha256=hashlib.sha256(payload).hexdigest())
                item = library.import_release(path, library.releases(lib.MODELS[3])[0])
                self.assertEqual(item["model"], lib.MODELS[3])
                self.assertEqual(library.choices(lib.MODELS[2]), [])
                self.assertIn("toggle", lib.steps_for(library.ready(item), lib.MODELS[3]))
                self.assertIn("Nothing was written", lib.steps_for(library.ready(item), lib.MODELS[3]))

    def test_import_and_choices(self):
        import hashlib
        import dyson_library as lib
        with tempfile.TemporaryDirectory() as tmp:
            stock = bytes(b"PS1 V14.000.09 \r" + bytes(range(240)))
            src = os.path.join(tmp, "SV10 180207-0104.hex")
            with open(src, "w") as f:
                f.write(d.eeprom_hex(stock))
            mot = os.path.join(tmp, "v10.mot")
            with open(mot, "w") as f:
                f.write("S00600004844521B\nS1130000C0050020212000001D2000001D2000004C\nS9030000FC\n")
            data = d.manifest()
            data = dict(data, stock_eeprom=[{"pcb": "180207", "model": "V8 SV10", "tag": "PS1 V14.000.09",
                                             "name": "SV10 180207-0104.hex",
                                             "eeprom_sha256": hashlib.sha256(stock).hexdigest()}])
            import firmware_library as fl
            store = fl.Library(os.path.join(tmp, "store", "firmware.sqlite3"))
            library = lib.Library(store, data, os.path.join(tmp, "work"))
            got = library.import_file(src)
            self.assertEqual((got["model"], got["kind"]), (lib.MODELS[0], "stock EEPROM image"))
            self.assertEqual(library.import_file(src)["record"], got["record"])     # no duplicate record
            with self.assertRaises(ValueError):
                library.import_file(mot)                       # unknown: needs model and kind
            library.import_file(mot, lib.MODELS[1], "stock firmware", "V10 stock")
            rows = store.rows()                                # shared with Tools → Firmware library
            self.assertEqual(sorted(r["kind"] for r in rows), ["Controller image", "Data flash / EEPROM"])
            pic = library.choices(lib.MODELS[0])
            self.assertTrue(pic[0]["bundled"] and "FU-Dyson-BMS" in pic[0]["label"])
            self.assertIn("SV10 180207-0104.hex", pic[1]["label"])
            v10 = library.choices(lib.MODELS[1])
            self.assertEqual([c["label"] for c in v10], ["V10 stock (stock firmware, your library)"])
            ready = library.ready(v10[0])
            with open(ready["path"]) as f:
                self.assertTrue(f.read().startswith("S0"))
            self.assertIn("chip-erase", lib.steps_for(ready, lib.MODELS[1]))
            self.assertIn("Restore backup", lib.steps_for(library.ready(pic[1]), lib.MODELS[0]))
            with store.db:
                store.db.execute("UPDATE images SET data=? WHERE sha=?", (b"tampered", v10[0]["sha256"]))
            self.assertEqual(library.choices(lib.MODELS[1]), [])   # damaged copy is dropped
            self.assertEqual(library.choices(lib.MODELS[2]), [])
            store.db.close()


class HexEdit(unittest.TestCase):
    def test_edits_and_changes(self):
        buf = hexedit.HexBuffer(bytes(32))
        self.assertEqual(buf.set_hex(0x19, "20"), 1)
        self.assertEqual(buf.set_hex(hexedit.parse_offset("0x1C"), "DE AD be ef"), 4)
        self.assertEqual(buf.changes(), [0x19, 0x1C, 0x1D, 0x1E, 0x1F])
        self.assertIn("0x0019  00 → 20", buf.summary())
        buf.set_ascii(0, "Dy")
        self.assertEqual(buf.row(0)[2][:2], "Dy")
        buf.revert(0x19)
        self.assertNotIn(0x19, buf.changes())
        buf.fill(0x00, 0x01, 0xFF)
        self.assertEqual(bytes(buf.data[:2]), b"\xff\xff")
        buf.revert()
        self.assertEqual(buf.changes(), [])
        self.assertEqual(buf.summary(), "No bytes changed.")
        for offset, text in ((0x40, "00"), (0x1F, "0000"), (0, "G1"), (0, "1"), (0, "")):
            with self.assertRaises(ValueError):
                buf.set_hex(offset, text)
        self.assertEqual(len(buf.original), 32)


if __name__ == "__main__":
    unittest.main()
