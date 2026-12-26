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

    def test_cp2112_usb_variants(self):
        from hw_adapters import enumerate_cp2112, CP2112_USB_IDS
        for vid, pid in CP2112_USB_IDS:
            with self.subTest(vid=vid, pid=pid):
                hid = Mock()
                item = {"vendor_id": vid, "product_id": pid, "path": b"test"}
                hid.enumerate.side_effect = lambda v,p: [item] if (v,p) == (vid,pid) else []
                hid.device.return_value.get_feature_report.side_effect = [
                    [5,12,2], [6,0,1,134,160,2,1],
                    [6,0,1,134,160,2,0,1,244,1,244,1,0,3]]
                hid.device.return_value.read.return_value = []
                with patch.dict(sys.modules, {"hid": hid}):
                    self.assertEqual(enumerate_cp2112(), [item])
                    adapter = CP2112Adapter()
                    hid.device.return_value.open_path.assert_called_once_with(b"test")
                    hid.device.return_value.send_feature_report.assert_called_once_with(
                        [6,0,1,134,160,2,0,1,244,1,244,1,0,3])
                    self.assertEqual(adapter.auto, 0)
                    self.assertIn("%04X:%04X" % (vid,pid), adapter.probe()["detail"])
                    adapter.close()
        hid = Mock()
        hid.enumerate.return_value = [{"path": b"duplicate"}]
        with patch.dict(sys.modules, {"hid": hid}):
            with self.assertRaises(RuntimeError):
                CP2112Adapter()
        hid.device.assert_not_called()

    def test_cp2112_unknown_usb_id(self):
        from hw_adapters import enumerate_cp2112, parse_cp2112_id
        vid, pid = 0x1234, 0xabcd
        item = dict(vendor_id=vid, product_id=pid, path=b"clone",
                    usage_page=0xff00, product_string="CP2112 Bridge")
        keyboard = dict(vendor_id=0xaaaa, product_id=0xbbbb, path=b"keyboard",
                        usage_page=1, product_string="CP2112 keyboard")
        hid = Mock()
        hid.enumerate.side_effect = lambda v,p: [item, keyboard] if (v,p)==(0,0) else [item] if (v,p)==(vid,pid) else []
        self.assertEqual(enumerate_cp2112(hid), [item])
        self.assertEqual(parse_cp2112_id("1234:ABCD"), (vid,pid))
        with self.assertRaises(ValueError):
            parse_cp2112_id("0000:ABCD")
        cfg=[6,0,1,134,160,2,0,1,244,1,244,1,0,3]
        with patch.dict(sys.modules, {"hid": hid}):
            for bad in ([5,11,2], [4,12,2]):
                hid.device.return_value.reset_mock()
                hid.device.return_value.get_feature_report.side_effect = [bad]
                with self.assertRaises(RuntimeError):
                    CP2112Adapter()
                hid.device.return_value.write.assert_not_called()
                hid.device.return_value.send_feature_report.assert_not_called()
            hid.device.return_value.get_feature_report.side_effect = [[5,12,2],cfg,cfg]
            hid.device.return_value.read.return_value = []
            item["product_string"] = "Unknown bridge"
            self.assertEqual(enumerate_cp2112(hid), [])
            adapter = CP2112Adapter((vid,pid))
            self.assertEqual(adapter.usb_id,(vid,pid))
            self.assertIn("1234:ABCD",adapter.probe()["detail"])
            adapter.close()

    def test_cp2112_standard_words(self):
        a=object.__new__(CP2112Adapter)
        a.auto=0
        a.dev=Mock()
        a.dev.read.side_effect=[
            [22,2,0,0,0,0,2],[19,2,2,0xff,0x2a],
            [22,2,0,0,0,0,2],[19,2,2,0x0b,0x00],
            [22,2,0,0,0,0,2],[19,2,2,0x7c,0x0b],
        ]
        self.assertEqual([a.read_word(k) for k in (9,13,8)], [11007,11,2940])
        requests=[call.args[0] for call in a.dev.write.call_args_list if call.args[0][0]==0x11]
        self.assertEqual([r[:6] for r in requests],[[17,22,0,2,1,k] for k in (9,13,8)])

    def test_cp2112_failed_read_recovers_same_handle(self):
        a=object.__new__(CP2112Adapter)
        a.dev=Mock()
        a.dev.read.side_effect=[
            [22,3,0,0,0,0,0], [], # error and drain after cancel
            [22,2,0,0,0,0,2], [19,0,2,0xfc,0x2a],
        ]
        with self.assertRaisesRegex(RuntimeError, "transfer failed"):
            a.read_word(9)
        self.assertEqual(a.read_word(9),11004)
        reports=[c.args[0][0] for c in a.dev.write.call_args_list]
        self.assertEqual(reports,[0x11,0x15,0x17,0x11,0x15,0x12])
        a.dev.close.assert_not_called()

    def test_cp2112_identity_strings(self):
        a=object.__new__(CP2112Adapter)
        a._read_fixed=Mock(side_effect=[b"\x05",b"\x05SANYO"])
        self.assertEqual(a.read_block(0x20), b"SANYO")
        self.assertEqual([c.args for c in a._read_fixed.call_args_list],[(0x20,1),(0x20,6)])
        a._read_fixed=Mock(side_effect=[b"\x05",b"\x04SANYO"])
        with self.assertRaises(RuntimeError):
            a.read_block(0x20)
        a._read_fixed=Mock(return_value=b"\xff")
        with self.assertRaises(RuntimeError):
            a.read_block(0x21)
        with self.assertRaises(RuntimeError):
            a.read_block(0x23)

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
        self.assertIn("89c4",RULE)
        self.assertIn("001d",RULE)
        self.assertIn("45eb",RULE)
        self.assertIn("1451",RULE)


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

    def test_search_error_then_same_adapter(self):
        from sbs_search import probe, Presence
        adapter = Mock()
        adapter.read_word.side_effect = [RuntimeError("CP2112 bus busy"),11004,11,2940,11003,11,2940]
        reasons = []
        present = Presence()
        self.assertFalse(present.update(probe(adapter,on_error=reasons.append)))
        self.assertEqual(reasons,["CP2112 bus busy"])
        self.assertFalse(present.update(probe(adapter,on_error=reasons.append)))
        self.assertTrue(present.update(probe(adapter,on_error=reasons.append)))
        adapter.close.assert_not_called()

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


# ---- ESP32 power board: firmware protocol core (C) + the app's driver talking to it -------------------------
import os
import shutil
import subprocess
import time
import bms_power as power
import bms_scpi as scpi
import bms_core as core
import bms_autocycle as autocyc
import hw_firmware as hwfw
FW = Path(__file__).resolve().parents[1] / "firmware"


def _build(name, *sources):
    exe = os.path.join(tempfile.gettempdir(), "%s_%d" % (name, os.getpid()) + (".exe" if os.name == "nt" else ""))
    subprocess.run(["gcc", "-Wall", "-Wextra", "-Werror", "-o", exe] + [str(FW / s) for s in sources], check=True)
    return exe


class SimLink:
    """The C protocol core built for the host, spoken to over pipes exactly like the board's USB serial."""
    def __init__(self, exe, boot=None):
        self.p = subprocess.Popen([exe] + ([boot] if boot else []), stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def write(self, data):
        self.p.stdin.write(data)
        self.p.stdin.flush()

    def readline(self):
        return self.p.stdout.readline()

    def close(self):
        self.p.stdin.close()
        self.p.wait(5)


@unittest.skipUnless(shutil.which("gcc"), "needs gcc")
class EspPowerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sim_exe = _build("power_sim", "tests/power_sim.c", "common/power_proto.c")

    @classmethod
    def tearDownClass(cls):
        os.remove(cls.sim_exe)

    def setUp(self):
        self.link = SimLink(self.sim_exe)
        self.board = power.open_board("sim", link=self.link)

    def tearDown(self):
        self.board.stop_keepalive()
        self.link.close()

    def hw(self, line):
        """drive the simulated sensors / clock (never part of the firmware protocol)"""
        with self.board.lock:
            self.link.write((line + "\n").encode())
            return self.link.readline().decode().strip()

    def outputs(self):
        q = self.hw("#Q").split()
        return int(q[1]), int(q[2]), int(q[3])

    def test_firmware_core_host_test(self):
        exe = _build("power_host_test", "tests/power_host_test.c", "common/power_proto.c")
        r = subprocess.run([exe], capture_output=True, text=True)
        os.remove(exe)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("all passed", r.stdout)

    def test_identify_info_status(self):
        v = self.board.identify()
        self.assertEqual((v["version"], v["board"]), (1, "esp32c3_power"))
        info = self.board.info()
        self.assertEqual((info["shunt_mohm"], info["imax_abs"], info["vmax_abs"], info["load_fs"]), (10, 8000, 36000, 5000))
        self.hw("#T 20")
        st = self.board.status()
        self.assertEqual((st["state"], st["mv"], st["ma"], st["t_pack_c"], st["reason"]), ("OFF", 14800, 0, 25.0, None))
        with self.assertRaises(power.PowerError):
            power.open_board("x", link=type("L", (), {"write": lambda s, d: None, "readline": lambda s: b"V fwstudio-diy-bridge 4 esp32c3\n"})())

    def test_charge_test_runs_and_board_trip_stops_it(self):
        chg = power.EspCharger(self.board, v_ceiling=16.8, i_ceiling=3.0, vmin_mv=12000, tmax_c=45, wd_ms=2000)
        test = scpi.ChargeDischargeTest(chg, "charge", 2.5, {"vmax_mv": 16800, "tmax_c": 45})
        with self.assertRaises(ValueError):
            chg.set_current(3.5)                       # above the ceiling: refused, nothing switched
        self.assertEqual(self.outputs()[:2], (0, 0))
        test.start()
        self.assertEqual(self.outputs()[:2], (1, 0))
        self.hw("#M 15000 2500 260 300"); self.hw("#T 20")
        sample, alerts = test.step(core.check_limits)
        self.assertEqual(alerts, [])
        self.assertAlmostEqual(sample["inst_amps"], 2.5)
        self.assertEqual(sample["temp_c"], 26.0)       # board NTC stands in when no gauge is read
        self.hw("#M 15000 3200 260 300"); self.hw("#T 20")
        sample, alerts = test.step(core.check_limits)
        self.assertTrue(any("power board tripped" in a and "OVERCURRENT" in a for a in alerts))
        self.assertFalse(test.running)
        self.assertEqual(self.outputs()[:2], (0, 0))
        with self.assertRaises(power.PowerError):    # latched until cleared
            chg.output(True)
        self.hw("#M 15000 0 260 300")
        self.board.clear()
        chg.output(True)
        self.assertEqual(self.outputs()[:2], (1, 0))
        chg.output(False)
        self.assertEqual(self.outputs()[:2], (0, 0))

    def test_charge_refused_outside_voltage_window(self):
        chg = power.EspCharger(self.board, 16.8, 3.0, 12000)
        self.hw("#M 11500 0 250 300")
        with self.assertRaisesRegex(power.PowerError, "vmin"):
            chg.output(True)
        self.hw("#M 16900 0 250 300")
        with self.assertRaisesRegex(power.PowerError, "vmax"):
            chg.output(True)
        self.assertEqual(self.outputs()[:2], (0, 0))

    def test_discharge_resistor_and_constant_current(self):
        load = power.EspLoad(self.board, i_ceiling=3.0, vmin_mv=12000, vmax_mv=16800)
        load.set_mode("CC"); load.set_current(1.5); load.input(True)
        self.assertEqual(self.outputs(), (0, 1, 0))    # resistor: switch only, the resistor sets the current
        self.hw("#M 14000 -1500 250 400"); self.hw("#T 20")
        self.assertAlmostEqual(load.measure()["amps"], 1.5)
        self.hw("#M 11900 -1400 250 400"); self.hw("#T 20")
        self.assertIn("UNDERVOLT", load.measure()["trip"])
        self.assertEqual(self.outputs()[:2], (0, 0))
        self.board.clear()
        cc = power.EspLoad(self.board, 3.0, 12000, 16800, cc=True, load_fs_ma=2000)
        with self.assertRaises(ValueError):
            cc.set_current(2.5)                        # above the CC stage's full scale
        self.hw("#M 14000 0 250 300")
        cc.set_current(1.2); cc.input(True)
        self.assertEqual(self.outputs(), (0, 1, 1200))
        cc.input(False)
        self.assertEqual(self.outputs(), (0, 0, 0))

    def test_link_watchdog_and_keepalive(self):
        chg = power.EspCharger(self.board, 16.8, 3.0, 12000, wd_ms=500)
        chg.output(True)
        self.board.stop_keepalive()                    # the app went silent
        self.hw("#T 600")
        st = self.board.status()
        self.assertEqual((st["state"], st["reason"]), ("TRIP", "LINK"))
        self.assertEqual(self.outputs()[:2], (0, 0))

    def test_autocycle_stops_on_board_trip(self):
        chg = power.EspCharger(self.board, 16.8, 3.0, 12000)
        load = power.EspLoad(self.board, 3.0, 12000, 16800)
        pk = {"voltage_mv": 15000, "current_ma": 1000, "temp_c": 25, "rsoc": 50, "cells_mv": []}
        a = autocyc.Autocycle(chg, load, lambda: pk, cycles=1, charge_a=1.0, discharge_a=1.0, inst_fault=chg.fault)
        a.start()
        self.assertEqual(self.outputs()[:2], (1, 0))
        self.assertEqual(a.step(), [])
        self.hw("#M 15000 1000 610 300"); self.hw("#T 20")   # pack NTC over the 45 C limit
        ev = a.step()
        self.assertEqual(a.state, "aborted")
        self.assertTrue(any("OVERTEMP" in e for e in ev))
        self.assertEqual(self.outputs()[:2], (0, 0))


class KeepaliveTests(unittest.TestCase):
    def test_keepalive_stops_feeding_when_the_app_goes_quiet(self):
        sent = []
        class Link:
            def write(self, d): sent.append(d)
            def readline(self): return b"S CHG 15000 1000 250 300 -\n"
        b = power.PowerBoard(Link())
        b.app_timeout_s = 0.3
        b.start_keepalive(400)                         # polls every 0.1 s
        time.sleep(0.25)
        self.assertGreater(len(sent), 0)
        time.sleep(0.4)
        n = len(sent)
        time.sleep(0.3)
        self.assertEqual(len(sent), n)                 # no more feeding: the board's own watchdog will trip
        b.stop_keepalive()

    def test_parsers(self):
        self.assertEqual(power.parse_status("S TRIP NA NA NA NA WDT_RESET")["reason"], "WDT_RESET")
        with self.assertRaises(power.PowerError):
            power.parse_status("S ON 1 2 3 4 -")
        self.assertIn("watchdog", power.trip_text("LINK"))


class PowerFirmwareFlashTests(unittest.TestCase):
    def test_version_and_flash_command(self):
        self.assertEqual(hwfw.parse_version("V fwstudio-diy-power 1 esp32c3_power"),
                         {"version": 1, "board": "esp32c3_power", "firmware": "power"})
        self.assertNotIn("firmware", hwfw.parse_version("V fwstudio-diy-bridge 4 uno"))
        argv = hwfw.flash_argv("esp32c3_power", "COM7", "power_esp32c3.bin", ["esptool"])
        self.assertEqual(argv[-2:], ["0x0", "power_esp32c3.bin"])
        self.assertNotIn("esp32c3_power", hwfw.ADAPTER_BOARDS)

    def test_bridge_reply_does_not_verify_a_power_flash(self):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "dist"))
        open(os.path.join(d, "dist", "power_esp32c3.bin"), "wb").write(b"img")
        import hashlib, json
        json.dump({"boards": {"esp32c3_power": {"file": "power_esp32c3.bin", "tool": "esptool", "version": 1,
                                                "sha256": hashlib.sha256(b"img").hexdigest()}}},
                  open(os.path.join(d, "manifest.json"), "w"))
        man = hwfw.load_manifest(d)
        class Ser:
            def __init__(self, r): self.r = r
            def reset_input_buffer(self): pass
            def write(self, b): pass
            def readline(self): return self.r
            def close(self): pass
        run = lambda argv, on_line=None: (0, "")
        good = hwfw.flash_and_verify(man, "esp32c3_power", "COM7", True, tool=["esptool"], runner=run, settle=0,
                                     opener=lambda: Ser(b"V fwstudio-diy-power 1 esp32c3_power\n"))
        bad = hwfw.flash_and_verify(man, "esp32c3_power", "COM7", True, tool=["esptool"], runner=run, settle=0,
                                    opener=lambda: Ser(b"V fwstudio-diy-bridge 1 esp32c3_power\n"))
        shutil.rmtree(d)
        self.assertTrue(good["verified"])
        self.assertFalse(bad["verified"])


if __name__=="__main__":
    unittest.main()
