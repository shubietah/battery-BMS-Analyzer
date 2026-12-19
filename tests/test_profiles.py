"""No physical adapters or GUI required."""
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import bms_profiles as p
import bms_obi as obi
import bms_adapters
import bms_service


class Profiles(unittest.TestCase):
    def test_tables(self):
        self.assertEqual(len(p.PFS), 9)
        for name in p.PFS:
            with self.subTest(name=name):
                self.assertIn("SOV" if name != "BQ30Z554-R1" else "COV", p.decode(name, 1, 2, 768))
        self.assertIn("OPNCELL", p.decode("BQ4050", 0, 1 << 25, 768))
        self.assertIn("unknown", p.decode("BQ40Z80", 0, 1 << 25, 768))
        self.assertIn("IFC", p.decode("BQ78350-R1", 0, 1 << 16, 768))
        self.assertIn("FBF", p.decode("BQ20Z90-V110", 0, 32768, 0))
        self.assertIn("unknown", p.decode("BQ20Z75", 0, 32768, 0))

    def test_offline(self):
        self.assertEqual(p.parse_hex("00000000 0x00000002 00000300",8),(0,2,768))
        for entry in ("ABC 0000 0300", "0000 0000", "FFFF 0000 ----"):
            with self.assertRaises(ValueError):
                p.parse_hex(entry,4)
        adapter = Mock()
        with self.assertRaises(ValueError):
            p.live(adapter,"BQ28Z610")
        self.assertFalse(adapter.mock_calls)

    def test_generic(self):
        for model in p.GENERIC:
            adapter = Mock()
            adapter.read_word.return_value = 0x1000
            self.assertIn("Over temperature", p.live(adapter,model))
            adapter.write_mac_word.assert_not_called()
            adapter.read_mac_block.assert_not_called()

    def test_legacy(self):
        adapter = Mock()
        adapter.read_word.side_effect = [0,2,0x6000]
        self.assertIn("SS=1 FAS=1",p.live(adapter,"BQ20Z45"))
        adapter.write_mac_word.assert_not_called()

    def test_direct(self):
        a = Mock()
        a.read_block.side_effect = [bytes(4),bytes(4),bytes(2)]
        with self.assertRaises(ValueError):
            p.live(a,"BQ30Z554-R1")

    def test_invalid(self):
        for key in p.PFS:
            with self.assertRaises(ValueError):
                p.decode(key,0,-1,0)
        self.assertIsNone(p.suggest("custom BQ4050"))
        self.assertEqual(p.suggest("bq4050"),"BQ4050")
        self.assertEqual(p.suggest("bq40z50-R4"), p.DEFAULT)
        self.assertIsNone(p.suggest("OEM bq40z50-R4"))

    def test_restarts(self):
        for name in p.BLOCK:
            for status in ((1,0,256),(0,1,256),(0,0,0),(0,0,768),(0,0,0x1100),(0,0,256)):
                a = Mock()
                a.read_block.return_value = name.encode()
                a.read_mac_block.side_effect = status
                a.read_word.return_value = 0
                if status == (0,0,256):
                    self.assertIn("unverified",p.restart(a,name,True))
                    a.write_mac_word.assert_called_once_with(65)
                else:
                    with self.assertRaises(ValueError):
                        p.restart(a,name,True)
                    a.write_mac_word.assert_not_called()

    def test_no_restart(self):
        a = Mock()
        a.read_block.return_value = b"other"
        for model,confirmed in [("BQ4050",False),("BQ4050",True),("BQ20Z45",True)]:
            with self.assertRaises(ValueError):
                p.restart(a, model, confirmed)
        a.write_mac_word.assert_not_called()

    def test_existing_script_service(self):
        sim = bms_adapters.SimAdapter()
        self.assertTrue(bms_service.run_action(sim,"bq40z50","unseal")["confirmed"])
        self.assertTrue(bms_service.run_action(sim,"bq40z50","fullaccess")["confirmed"])
        self.assertTrue(bms_service.run_action(sim,"bq40z50","pfclear")["confirmed"])

    def test_csv(self):
        for n in range(4,24):
            sample = "cell,mV\n" + "".join("%s,%s\n"%(i,3600+i) for i in range(1,n+1))
            self.assertIn("spread %s mV"%(n-1),p.cell_csv(io.StringIO(sample)))
        for bad in ["", "cell,mV\n1,0\n", sample+"24,3999", sample+"1,3800", sample.replace("3601","=SUM()")]:
            with self.assertRaises(ValueError):
                p.cell_csv(io.StringIO(bad))


class OBI(unittest.TestCase):
    def test_frames(self):
        link = Mock()
        link.write.side_effect = len
        msg = bytearray(40)
        msg[28],msg[35] = 1,0x21
        data = bytearray(29)
        data[0:12] = (19500).to_bytes(2,"little") + (3900).to_bytes(2,"little")*5
        link.read.side_effect = [bytes([1,3,0,2,5]),bytes([51,40])+msg,
                                 bytes([204,16])+b"BL1850B".ljust(16,b"\0"),bytes([204,29])+data]
        text = obi.read("demo",opener=lambda:link,settle=0)
        for token in ["BL1850B","LOCKED","estimate 18","Spread 0 mV","19500 mV"]:
            self.assertIn(token,text)
        link.close.assert_called_once()
        self.assertEqual(link.write.call_count,4)

    def test_no_bad_header(self):
        for raw in [b"", bytes([2,3,0,2,5]), bytes([1,3,255,255,255])]:
            port = Mock()
            port.write.side_effect = len
            port.read.return_value = raw
            with self.assertRaises(IOError):
                obi.read("test",opener=lambda:port,settle=0)
            port.close.assert_called_once()
            self.assertEqual(port.write.call_count,1)

    def test_images(self):
        for board in obi.IMAGES:
            image, tool = obi.image(board)
            with tempfile.TemporaryDirectory() as dest:
                folder = Path(dest)/"dist"
                folder.mkdir()
                (folder/Path(image).name).write_bytes(b"tampered")
                with self.assertRaises(ValueError):
                    obi.image(board,dest)
            runner = Mock(return_value=(0,""))
            self.assertIn("0.2.5",obi.update(board,"COM1",True,tool=[tool],runner=runner,probe=lambda *a,**k:"0.2.5"))
            self.assertIn(image, " ".join(runner.call_args[0][0]))

    def test_update_refusal(self):
        runner = Mock()
        for board,confirmed in [("uno",False),("ev2400",True),("cp2112",True)]:
            with self.assertRaises(ValueError):
                obi.update(board,"COM1",confirmed,runner=runner)
        runner.assert_not_called()
        with self.assertRaises(RuntimeError):
            obi.update("uno","COM1",True,runner=lambda *a:(1,""),tool=["stub"])


if __name__ == "__main__":
    unittest.main()
