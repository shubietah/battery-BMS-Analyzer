"""AI-Logic-Analyzer / sigrok / LogicAnalyzer capture import: UART and I2C decoding into the pack decoders."""
import base64
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import capture_import as ci
import pack_transport as link


def uart_wave(data, rate, baud, invert=False, parity="N", idle_bits=20, gap_after=None):
    spb = rate / baud
    bits = [1] * idle_bits
    for n, byte in enumerate(data):
        frame = [0] + [(byte >> i) & 1 for i in range(8)]
        if parity == "E":
            frame.append(sum(frame[1:]) % 2)
        frame += [1]
        bits += frame
        if gap_after and n in gap_after:
            bits += [1] * 40
    bits += [1] * idle_bits
    out = bytearray()
    for i, b in enumerate(bits):
        out += bytes([b ^ invert]) * (int(round((i + 1) * spb)) - int(round(i * spb)))
    return bytes(out)


def i2c_wave(transfers, half=5):
    """transfers: list of (address, read, data, restart_before). Returns (scl, sda) 0/1 sample bytes."""
    scl, sda = [1] * 20, [1] * 20

    def put(c, d, n=half):
        scl.extend([c] * n)
        sda.extend([d] * n)

    for addr, read, data, restart in transfers:
        if restart:
            put(0, 1); put(1, 1)
        put(1, 0)                                  # START: SDA falls while SCL high
        for byte in [addr << 1 | read] + list(data):
            for bit in [(byte >> (7 - i)) & 1 for i in range(8)] + [0]:   # always ACK
                put(0, bit); put(1, bit)
            put(0, 0)
        if not restart or transfers[-1] == (addr, read, data, restart):
            pass
    put(0, 0); put(1, 0); put(1, 1)                # STOP
    put(1, 1, 20)
    return bytes(scl), bytes(sda)


def write_sr(path, rate, channels, names):
    width = (len(channels) + 7) // 8
    raw = bytearray()
    for row in zip(*channels):
        raw += sum(v << i for i, v in enumerate(row)).to_bytes(width, "little")
    meta = ["[global]", "sigrok version=0.5.2", "[device 1]", "capturefile=logic-1", f"total probes={len(channels)}",
            f"samplerate={rate // 1000} kHz", "total analog=0", f"unitsize={width}"]
    meta += [f"probe{i + 1}={n}" for i, n in enumerate(names)]
    half = len(raw) // 2 // width * width
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("version", "2")
        z.writestr("metadata", "\n".join(meta) + "\n")
        z.writestr("logic-1-1", bytes(raw[:half]))
        z.writestr("logic-1-2", bytes(raw[half:]))


NINEBOT_REPLY = bytes.fromhex("5AA50C22200430230 0F00F500096003 20F2E2DD9FC".replace(" ", ""))


class Uart(unittest.TestCase):
    def test_plain_inverted_parity_and_baud_guess(self):
        data = bytes(range(0, 256, 7))
        for invert in (False, True):
            wave = uart_wave(data, 1_000_000, 115200, invert=invert)
            out = ci.decode_uart(wave, 1_000_000, 115200, invert=invert)
            self.assertEqual(bytes(b.value for b in out), data)
            self.assertFalse([b for b in out if b.error])
            self.assertEqual(ci.guess_baud(wave, 1_000_000), 115200)
        wave = uart_wave(b"\x55\x03", 100_000, 9600, parity="E")
        out = ci.decode_uart(wave, 100_000, 9600, parity="E")
        self.assertEqual([(b.value, b.error) for b in out], [(0x55, ""), (0x03, "")])
        self.assertTrue(any(b.error for b in ci.decode_uart(wave, 100_000, 9600, parity="O")))

    def test_too_slow_sample_rate_is_refused(self):
        with self.assertRaises(ValueError):
            ci.decode_uart(b"\x01" * 100, 100_000, 115200)

    def test_chunks_split_on_gaps_and_feed_the_pack_decoder(self):
        req = bytes.fromhex("5AA5012022013 00C7FFF".replace(" ", ""))
        wave = uart_wave(req + NINEBOT_REPLY, 2_000_000, 115200, gap_after={len(req) - 1})
        chunks, bad = ci.uart_chunks(ci.decode_uart(wave, 2_000_000, 115200), 115200)
        self.assertEqual((bad, [c for _, c in chunks]), (0, [req, NINEBOT_REPLY]))
        session = link.Session("ninebot-es")
        for _, data in chunks:
            session.feed(link.Chunk(data))
        self.assertEqual((session.good, session.damaged), (2, 0))
        self.assertEqual(session.telemetry.voltage, 38.9)


class Files(unittest.TestCase):
    def test_sr_two_chunks_and_lac(self):
        wave = uart_wave(NINEBOT_REPLY, 1_000_000, 115200)
        other = bytes(len(wave))
        with tempfile.TemporaryDirectory() as tmp:
            sr = Path(tmp) / "a.sr"
            write_sr(sr, 1_000_000, [other, wave], ["CLK", "RX"])
            cap = ci.read_capture(sr)
            self.assertEqual((cap.rate, cap.names, cap.channels[1]), (1_000_000, ["CLK", "RX"], wave))
            self.assertIn("2 channels", ci.summary(cap))
            lac = Path(tmp) / "a.lac"
            lac.write_text(json.dumps({"Settings": {"Frequency": 1_000_000, "PreTriggerSamples": 0,
                                                    "PostTriggerSamples": len(wave), "LoopCount": 0,
                                                    "CaptureChannels": [{"ChannelNumber": 0, "ChannelName": "RX",
                                                                         "Samples": base64.b64encode(wave).decode()}]}}))
            cap = ci.read_capture(lac)
            self.assertEqual((cap.names, cap.channels[0]), (["RX"], wave))
            bad = Path(tmp) / "b.lac"
            bad.write_text(json.dumps({"Settings": {"Frequency": 1000, "LoopCount": 2, "CaptureChannels": []}}))
            with self.assertRaises(ValueError):
                ci.read_capture(bad)
            junk = Path(tmp) / "c.sr"
            junk.write_bytes(b"not a zip")
            with self.assertRaises(ValueError):
                ci.read_capture(junk)
            with self.assertRaises(ValueError):
                ci.read_capture(Path(tmp) / "x.csv")


class I2c(unittest.TestCase):
    def test_smbus_word_read(self):
        scl, sda = i2c_wave([(0x0B, 0, [0x09], False), (0x0B, 1, [0x4E, 0x3E], True)])
        transfers = ci.decode_i2c(scl, sda, 100_000)
        self.assertEqual([(t.address, t.read, t.data, t.restart) for t in transfers],
                         [(0x0B, False, [0x09], False), (0x0B, True, [0x4E, 0x3E], True)])
        reads = ci.smbus_reads(transfers)
        self.assertEqual(reads[0][1:], (0x0B, 0x09, b"\x4E\x3E"))
        line = ci.smbus_table(reads)[0]
        self.assertIn("Voltage", line)
        self.assertIn("15950", line)


if __name__ == "__main__":
    unittest.main()
