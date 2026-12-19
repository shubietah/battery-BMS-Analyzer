import io
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import eeprom_reader as ee
import bench_extra as tools
from hw_adapters import CP2112Adapter


class Memory:
    def __init__(self,size):
        self.data=bytearray(size)

    def eeprom_chunk(self, address, pointer, length):
        pos=(address-80)*256+int.from_bytes(pointer,"big")
        return bytes(self.data[pos:pos+length])

    def eeprom_byte(self,address,pointer,value):
        self.data[(address-80)*256+int.from_bytes(pointer,"big")]=value


class Bench(unittest.TestCase):
    def test_layout(self):
        for name,size in ee.SIZES.items():
            addresses=list(ee.chunks(name,80))
            self.assertEqual(sum(n for _,_,n in addresses),size)
            self.assertEqual(len(set(addresses)),size//32)
        self.assertEqual(list(ee.chunks("24C04",80))[8],(81,b"\x00",32))
        self.assertEqual(list(ee.chunks("24C512",80))[-1],(80,b"\xff\xe0",32))
        for model,address in [("24C04",81),("24C16",84),("M95640",80)]:
            with self.assertRaises(ValueError):
                ee.layout(model,address)

    def test_double(self):
        for model,size in ee.SIZES.items():
            source=Memory(size)
            source.data[-1]=32
            self.assertEqual(ee.capture(model,80,source,threading.Event(),Mock()),source.data)

    def test_bad(self):
        a=Mock()
        a.eeprom_chunk.side_effect=[bytes(32)]*4+[bytes([1])*32]
        with self.assertRaises(IOError):
            ee.capture("24C01",80,a,threading.Event(),Mock())
        a.eeprom_byte.assert_not_called()
        stop=threading.Event()
        stop.set()
        with self.assertRaises(InterruptedError):
            ee.capture("24C01",80,a,stop,Mock())

    def test_program(self):
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/"original.bin"
            memory=Memory(512)
            image=bytes(511)+b"A"
            args=("24C04",80,image,target,memory,threading.Event(),Mock())
            with self.assertRaises(ValueError):
                ee.program(*args,False)
            self.assertEqual(ee.program(*args,True),1)
            self.assertEqual(target.read_bytes(),bytes(512))
            self.assertEqual(memory.data,image)
            with self.assertRaises(FileExistsError):
                ee.program(*args,True)

    def test_mismatch(self):
        with self.assertRaises(ValueError):
            ee.summary("M95640",bytes(512),"test")
        self.assertIn("uniform",ee.summary("93C66",bytes(512),"test"))

    def test_hid(self):
        a=object.__new__(CP2112Adapter)
        a.auto=0
        a.own_address=2
        a.dev=Mock()
        a.dev.read.side_effect=[[22,2,0,0,0,0,32],[19,2,32]+list(range(32))]
        self.assertEqual(a.eeprom_chunk(81,b"\x00",32),bytes(range(32)))
        self.assertEqual(a.dev.write.call_args_list[0][0][0][:6],[17,162,0,32,1,0])
        with self.assertRaises(ValueError):
            a.eeprom_chunk(11,b"\x00",32)

    def test_design(self):
        a=object.__new__(CP2112Adapter)
        a.dev=Mock()
        a.dev.write.return_value=64
        a._status=Mock()
        a._read_fixed=Mock(return_value=bytes([34,77,68])+bytes(32))
        self.assertEqual(a.design_block("BQ4050"),bytes(6))
        with self.assertRaises(IOError):
            a.design_block("BQ78350-R1")

    def test_copy(self):
        data=b"a"+bytes(6)+b"z"
        new=tools.patch("BQ4050",data,1,(2000,4000,7400))
        self.assertEqual((new[:1],new[-1:]),(b"a",b"z"))
        self.assertEqual(tools.design("BQ4050",new[1:7]),(2000,4000,7400))
        self.assertEqual(data[1:7],bytes(6))
        with self.assertRaises(ValueError):
            tools.patch("BQ4050",data,4,(1,2,3))

    def test_smb(self):
        adapter=Mock()
        for invalid in ["READ_WORD 0x09\nWRITE 0x01","READ_WORD 0x00","READ_WORD 0x09\n"*65]:
            with self.assertRaises(ValueError):
                tools.run_commands(invalid,adapter)
        self.assertFalse(adapter.mock_calls)
        adapter.read_word.return_value=3824
        self.assertIn("0EF0",tools.run_commands("READ_WORD 0x09",adapter))

    def test_measurements(self):
        self.assertIn("+3.000",tools.calibration("4003,4000,212,210,1"))
        self.assertIn("0440",tools.chemistry("ANR26650"))
        with self.assertRaises(ValueError):
            tools.calibration("nan,0,0,0,0")

    def test_session(self):
        a=Mock()
        a.read_block.return_value=b"BQ4050"
        a.read_mac_block.side_effect=[512,768]
        self.assertIn("verified",tools.reseal(a,"BQ4050",True))
        a.write_mac_word.assert_called_once()
        with self.assertRaises(ValueError):
            tools.reseal(a,"BQ2083",True)


class DashboardTests(unittest.TestCase):
    def test_snapshot_read_only(self):
        import bms_sbs as sbs
        from pack_view import values, SimAdapter
        pack = SimAdapter()
        data = values(sbs.read_all(pack))
        self.assertEqual(data["Voltage"], "15.950 V")
        self.assertEqual(data["spread"], "9 mV")
        self.assertEqual(data["health"], "100.0 %")
        self.assertEqual(pack.writes, [])

    def test_missing_and_signed(self):
        import bms_sbs as sbs
        from pack_view import values, SimAdapter
        pack = SimAdapter()
        pack.DEMO = dict.fromkeys(pack.DEMO, 65535)
        data = values(sbs.read_all(pack))
        self.assertEqual(data["Current"], "-1 mA")
        for k in ("Voltage", "health", "RelativeStateOfCharge", "spread"):
            self.assertNotIn(k, data)

    def test_capacity_mode(self):
        import bms_sbs as sbs
        from pack_view import values, SimAdapter
        pack = SimAdapter()
        pack.DEMO = {**pack.DEMO, 3:32768}
        self.assertIn("10 mWh", values(sbs.read_all(pack))["RemainingCapacity"])

    def test_help(self):
        from usb_guide import GUIDE, WIRING, RULE
        self.assertTrue(all(v[-1].startswith("https://") for v in GUIDE.values()))
        self.assertEqual(WIRING["ESP32-C3 • SMBus"][2], ("GPIO8", "GPIO9", "GND"))
        self.assertEqual(WIRING["ESP32-C3 • Makita OBI"][2], ("GPIO1", "GPIO0", "GND"))
        self.assertNotIn("0666",RULE)
        self.assertIn("ea90",RULE)


class SearchTests(unittest.TestCase):
    def test_reacquire(self):
        from sbs_search import Presence, probe
        from bms_adapters import SimAdapter
        adapter = SimAdapter()
        state = Presence()
        rows = probe(adapter)
        self.assertEqual([state.update(x) for x in ([],rows,rows,rows,[],rows,rows)],
                         [False,False,True,False,False,False,True])
        self.assertEqual(adapter.writes, [])

    def test_no_signal(self):
        from sbs_search import probe
        adapter = Mock()
        for word in (0,65535,3000):
            adapter.read_word.return_value = word
            self.assertEqual(probe(adapter),[])
        adapter.read_word.side_effect = TimeoutError()
        self.assertEqual(probe(adapter),[])
        adapter.write_mac_word.assert_not_called()

    def test_unstable(self):
        from sbs_search import Presence, probe
        from bms_adapters import SimAdapter
        adapter = SimAdapter()
        state = Presence()
        self.assertFalse(state.update(probe(adapter)))
        adapter.DEMO = {**adapter.DEMO, 9:12000}
        self.assertFalse(state.update(probe(adapter)))
        self.assertTrue(state.update(probe(adapter)))

    def test_cancel(self):
        from sbs_search import probe
        adapter = Mock()
        self.assertEqual(probe(adapter,lambda:False),[])
        adapter.read_word.assert_not_called()

    def test_partial_read(self):
        from sbs_search import probe
        adapter = Mock()
        adapter.read_word.side_effect = [12111,TimeoutError(),3001]
        self.assertEqual(len(probe(adapter)),3)
        self.assertEqual([c.args[0] for c in adapter.read_word.call_args_list],[9,13,8])


if __name__=="__main__":
    unittest.main()
