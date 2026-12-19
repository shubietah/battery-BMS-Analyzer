"""EV protocol and workflow regressions. No hardware."""
import sys
import unittest
import threading
import socket
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import ev_data as ev
import ev_links as links


class WorkshopTests(unittest.TestCase):
    def test_demo(self):
        before, after = [ev.parse(ev.demo(flag)) for flag in (False, True)]
        self.assertEqual(ev.rank(before)[0].key, ("M06", "G042"))
        self.assertEqual(ev.rank(before)[0].resistance, 5)
        self.assertEqual(len(ev.compare(before, after[::-1])), 96)
        self.assertEqual(after[41].sag, 57)

    def test_input(self):
        src = ev.demo()
        for raw in (b"", src+src.splitlines(True)[1], src.replace(b",50,", b",0,"),
                    src.replace(b",50,", b",nan,"), src.replace(b",50,", b",60,", 1),
                    src.replace(b"DEMO", b"Z", 1), b"X" * (ev.LIMIT+1)):
            with self.assertRaises(ValueError):
                ev.parse(raw)

    def test_identity(self):
        src = ev.demo()
        for a, b in ((b"G042", b"G999"), (b"DEMO", b"TEST"), (b",62", b",63"), (b",50,", b",45,")):
            with self.assertRaises(ValueError):
                ev.compare(ev.parse(src), ev.parse(src.replace(a,b)))

    def test_fragments(self):
        raw = ev.demo().replace(b"\n", b"\r\n") + b"\r\n"
        chunks = iter(raw[i:i+7] for i in range(0, len(raw), 7))
        self.assertEqual(len(ev.receive(lambda: next(chunks), threading.Event())), 96)
        with self.assertRaises(ValueError):
            ev.receive(lambda: b"", threading.Event())

    def test_jbd(self):
        self.assertEqual(links.request(links.JBD, 2), bytes.fromhex("DDA50400FFFC77"))
        data = bytes.fromhex("dd0400040e100e11ffbf77")
        self.assertEqual(links.decode(links.JBD, data, 2), (3600, 3601))
        for ix in (1,2,3,5,8,10):
            bad = bytearray(data)
            bad[ix] ^= 1
            with self.assertRaises(ValueError):
                links.decode(links.JBD, bad, 2)

    def test_daly(self):
        f = bytes.fromhex("a5019508010e100e110e1200")
        raw = f+bytes([sum(f)%256])
        self.assertEqual(links.decode(links.DALY, raw, 3), (3600,3601,3602))
        for data, n in ((raw,2),(raw[:-1],3),(raw*2,6),(raw[:-1]+b"!",3)):
            with self.assertRaises(ValueError):
                links.decode(links.DALY, data, n)

    def test_rtu(self):
        self.assertEqual(links.request(links.RTU, 2), bytes.fromhex("01040000000271cb"))
        d = bytes.fromhex("0104040e100e11")
        self.assertEqual(links.decode(links.RTU,d+links.crc(d),2), (3600,3601))
        for unit, start in ((0,1),(1,65535),(248,0)):
            with self.assertRaises(ValueError):
                links.request(links.RTU, 2, unit, start)
        with self.assertRaises(ValueError):
            links.decode(links.RTU,d+b"00",2)

    def test_loopback(self):
        with socket.socket() as server:
            server.bind(("127.0.0.1",0))
            server.listen()
            seen = []
            def reply():
                with server.accept()[0] as peer:
                    seen.append(peer.recv(7, socket.MSG_WAITALL))
                    peer.sendall(bytes.fromhex("dd0400040e100e11ffbf77"))
            t = threading.Thread(target=reply, daemon=True)
            t.start()
            values = links.read_volts(links.NETWORK,*server.getsockname(),links.JBD,2,1,0,threading.Event())
            t.join(2)
            self.assertEqual(seen,[links.request(links.JBD,2)])
            self.assertEqual(values,(3600,3601))


if __name__ == "__main__":
    unittest.main()
