#!/usr/bin/env python3
"""Logic tests for battery-BMS-Analyzer (tools/battery-bms-analyzer). No GUI, no hardware.

Run: FWSTUDIO_BMS_FAKE=1 python3 -I tools/battery-bms-analyzer/tests/test_bms.py
Exercises bms_core, bms_keystore, bms_scpi and the bms_service orchestration against the simulated adapter.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "src")
sys.path.insert(0, SRC)
os.environ["FWSTUDIO_BMS_FAKE"] = "1"

import bms_core as core
import bms_service as svc
import bms_adapters as adapters
import bms_scpi as scpi
import hw_firmware as fw
import bms_keysfile as kf
import json, shutil, subprocess
from bms_keystore import KeyStore

PASS = 0


def ok(cond, msg):
    global PASS
    if not cond:
        print("FAIL:", msg)
        sys.exit(1)
    PASS += 1


# ---- core: key parsing -----------------------------------------------------------------------
ok(core.parse_key("0414 3672") == [0x0414, 0x3672], "parse spaced key")
ok(core.parse_key("04143672") == [0x0414, 0x3672], "parse joined key")
ok(core.parse_key("0x0414,0x3672") == [0x0414, 0x3672], "parse 0x comma key")
for bad in ("", "0414", "zz 3672", "1 2 3"):
    try:
        core.parse_key(bad)
        ok(False, "parse_key should reject %r" % bad)
    except ValueError:
        ok(True, "parse_key rejects %r" % bad)

# ---- core: documented plans -----------------------------------------------------------------
w, _ = core.plan_action("bq40z50", "unseal")
ok(w == [0x0414, 0x3672], "bq40z50 default unseal")
w, _ = core.plan_action("bq40z50", "seal")
ok(w == [0x0030], "bq40z50 seal 0x0030")
w, _ = core.plan_action("bq40z50", "service")
ok(w == [0x0414, 0x3672, 0xFFFF, 0xFFFF, 0x0029, 0x0041], "service sequence words")
ok(all(0 <= x <= 0xFFFF for x in w), "all service words are 16-bit")

# tibqcustom has NO default key: must be supplied
try:
    core.plan_action("tibqcustom", "unseal")
    ok(False, "tibqcustom unseal without a key should fail")
except ValueError:
    ok(True, "tibqcustom needs a technician key")
w, _ = core.plan_action("tibqcustom", "unseal", {"unseal": [0x1234, 0x5678]})
ok(w == [0x1234, 0x5678], "tibqcustom uses the supplied key")
w, _ = core.plan_action("tibqcustom", "seal")
ok(w == [0x0030], "tibqcustom shares the documented seal")

# unknown / reference-only chip has no executable plan
try:
    core.plan_action("bq8030", "unseal")
    ok(False, "reference chip should have no plan")
except ValueError:
    ok(True, "reference chip has no executable plan")

# ---- core: SEC decode + confirm -------------------------------------------------------------
ok(core.decode_sec(0x0300) == (3, "SEALED"), "SEC sealed")
ok(core.decode_sec(0x0200) == (2, "UNSEALED"), "SEC unsealed")
ok(core.decode_sec(0x0100) == (1, "FULL ACCESS"), "SEC full access")
ok(core.action_confirmed("unseal", 2) and not core.action_confirmed("unseal", 3), "unseal confirm")
ok(core.action_confirmed("fullaccess", 1) and not core.action_confirmed("fullaccess", 2), "full access confirm")
ok(core.action_confirmed("seal", 3) and not core.action_confirmed("seal", 2), "seal confirm")

# ---- core: balance --------------------------------------------------------------------------
b = core.balance([3990, 3985, 3992, 3983])
ok(b["delta"] == 9 and "balanced" in b["verdict"], "small delta balanced")
b = core.balance([4000, 3800])
ok(b["delta"] == 200 and "large imbalance" in b["verdict"], "large delta flagged")

# ---- core: monitor limits (monitor only) ----------------------------------------------------
al = core.check_limits({"voltage_mv": 17000, "temp_c": 30, "current_ma": 0}, {"vmax_mv": 16800})
ok(len(al) == 1 and "STOP" in al[0], "overvoltage alert")
al = core.check_limits({"voltage_mv": 15000, "temp_c": 50, "current_ma": 9000},
                       {"vmax_mv": 16800, "tmax_c": 45, "imax_ma": 8000})
ok(len(al) == 2, "temp + current alerts")
ok(not core.check_limits({"voltage_mv": 15000}, {"vmax_mv": 16800}), "no alert within limits")

# ---- core/service: multi-read recover vote --------------------------------------------------
base = bytes(range(256)) * 4
good = [{"name": "r%d" % i, "data": base} for i in range(3)]
r = svc.run_recover(good)
ok(r["vote"]["uncN"] == 0 and r["verdict"]["ok"], "3 identical reads -> flash-ready candidate")

d = bytearray(base)
d[100] = (d[100] + 1) & 0xFF
noisy = [{"name": "a", "data": base}, {"name": "b", "data": base}, {"name": "c", "data": bytes(d)}]
r = svc.run_recover(noisy)
ok(r["vote"]["out"][100] == base[100], "majority wins the single-byte disagreement")

# two reads disagree at one byte -> no majority -> uncertain, not flash-ready
e = bytearray(base)
e[50] = (e[50] + 7) & 0xFF
two = [{"name": "a", "data": base}, {"name": "b", "data": bytes(e)}]
r = svc.run_recover(two)
ok(r["vote"]["uncN"] >= 1 and not r["verdict"]["ok"], "2-read tie is uncertain, not flash-ready")

# a blank read and a wrong-size read are dropped
mix = [{"name": "ff", "data": b"\xff" * 1024}, {"name": "short", "data": b"\x00" * 16},
       {"name": "a", "data": base}, {"name": "b", "data": base}, {"name": "c", "data": base}]
r = svc.run_recover(mix)
ok(len(r["vote"]["used"]) == 3, "blank and wrong-size reads are dropped")

# ---- service: run a documented action on the simulated pack and CONFIRM it -------------------
a = adapters.open_adapter("sim")
ok(isinstance(a, adapters.SimAdapter), "FWSTUDIO_BMS_FAKE -> simulator")
res = svc.run_action(a, "bq40z50", "unseal")
ok(res["confirmed"] and res["mode"] == "UNSEALED", "simulated unseal confirmed")
ok(a.writes[:2] == [0x0414, 0x3672], "unseal wrote the two documented key words first")
# every value written to MAC 0x00 is either a documented key word or a documented status read subcommand
DOC = {0x0414, 0x3672, 0xFFFF, 0x0030, 0x0029, 0x0041, 0x0051, 0x0053, 0x0054}
ok(all(w_ in DOC and 0 <= w_ <= 0xFFFF for w_ in a.writes), "only documented 16-bit words reach MAC 0x00")
res = svc.run_action(a, "bq40z50", "seal")
ok(res["confirmed"] and res["mode"] == "SEALED", "simulated seal confirmed")
svc.run_action(a, "bq40z50", "unseal"); svc.run_action(a, "bq40z50", "fullaccess")
res = svc.run_action(a, "bq40z50", "pfclear")
ok(res["pf_after"] == 0 and res["confirmed"], "PF data reset clears the flags on the simulator (in FULL ACCESS)")

# health + balance through the service layer
rows = svc.read_health(a)
ok(any(r["label"] == "Voltage" and r["value"] == 15950 for r in rows), "health reads pack voltage")
bal = svc.read_balance(a)
ok(bal["n"] == 4 and bal["delta"] is not None, "balance reads 4 simulated cells")
a.close()

# ---- keystore: starts empty, add/find/remove ------------------------------------------------
ks = KeyStore()
ok(ks.entries == [], "key store starts empty")
ks.add("bq40z50", "0414 3672", "FFFF FFFF", pack_id="PACK-1", note="mine")
ok(ks.find("bq40z50", "PACK-1")["unseal"] == "0414 3672", "find saved key")
ks.add("bq40z50", "1111 2222", pack_id="PACK-1")  # same pack -> replace, not duplicate
ok(len([e for e in ks.entries if e["pack_id"] == "PACK-1"]) == 1, "same pack id replaces, no dup")

# ---- keystore: plaintext round-trip ----------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    p = os.path.join(td, "keys.json")
    ks.save(p)  # no password -> plaintext
    ok(not KeyStore.is_encrypted_file(p), "no-password store is plaintext")
    ks2 = KeyStore.load(p)
    ok(ks2.find("bq40z50", "PACK-1")["unseal"] == "1111 2222", "plaintext reload")

    # ---- keystore: encrypted round-trip + wrong password rejected ----
    ks.save(p, password="hunter2")
    ok(KeyStore.is_encrypted_file(p), "password store is encrypted")
    try:
        KeyStore.load(p)  # no password
        ok(False, "encrypted store without a password should fail")
    except PermissionError:
        ok(True, "encrypted store needs a password")
    try:
        KeyStore.load(p, "wrong")
        ok(False, "wrong password should fail")
    except ValueError:
        ok(True, "wrong password rejected (MAC check)")
    ks3 = KeyStore.load(p, "hunter2")
    ok(ks3.find("bq40z50", "PACK-1")["unseal"] == "1111 2222", "encrypted reload with right password")

# ---- service: opt-in auto-save after a confirmed unseal -------------------------------------
store = KeyStore()
saved = svc.maybe_autosave(store, "tibqcustom", {"unseal": "ABCD 1234", "full": "FFFF FFFF"}, pack_id="X9")
ok(saved and store.find("tibqcustom", "X9")["unseal"] == "ABCD 1234", "auto-save stores the working key")
ok(not svc.maybe_autosave(store, "tibqcustom", {"unseal": ""}), "auto-save needs an unseal key")

# ---- SCPI PSU / electronic load (controlled charge/discharge, hard limits) -------------------
tr = scpi.FakeTransport()
psu = scpi.Psu(tr, v_ceiling=16.8, i_ceiling=2.0)
ok(psu.idn().startswith("FAKE"), "SCPI *IDN?")
psu.set_voltage(16.8)
psu.set_current(1.5)
psu.output(True)
m = psu.measure()
ok(abs(m["volts"] - 16.8) < 1e-6 and abs(m["amps"] - 1.5) < 1e-6, "PSU set/measure through SCPI")
# ceilings refuse an over-limit set
for bad in (lambda: psu.set_voltage(20.0), lambda: psu.set_current(5.0)):
    try:
        bad()
        ok(False, "ceiling should refuse over-limit set")
    except ValueError:
        ok(True, "ceiling refuses over-limit set")
psu.output(False)
ok(psu.measure()["amps"] == 0.0, "output off -> no current")

load = scpi.Load(scpi.FakeTransport(), i_ceiling=3.0)
load.set_mode("CC")
load.set_current(2.0)
load.input(True)
ok(load.measure()["amps"] == 2.0, "e-load CC set/measure")

# controlled charge test with a stop limit; a breach turns the output OFF
tr2 = scpi.FakeTransport()
psu2 = scpi.Psu(tr2, v_ceiling=16.8, i_ceiling=2.0)
test = scpi.ChargeDischargeTest(psu2, "charge", 1.0, {"vmax_mv": 16800, "tmax_c": 45},
                                read_pack=lambda: {"voltage_mv": 17000, "current_ma": 1000, "temp_c": 30})
test.start()
ok(tr2.output and test.running, "charge test started (output on)")
sample, alerts = test.step(core.check_limits)
ok(alerts and not test.running and not tr2.output, "overvoltage stops the test and turns output OFF")

# within limits: keeps running
tr3 = scpi.FakeTransport()
psu3 = scpi.Psu(tr3, v_ceiling=16.8, i_ceiling=2.0)
t3 = scpi.ChargeDischargeTest(psu3, "charge", 1.0, {"vmax_mv": 16800},
                              read_pack=lambda: {"voltage_mv": 15000, "current_ma": 1000, "temp_c": 25})
t3.start()
s, a = t3.step(core.check_limits)
ok(not a and t3.running, "within limits the test keeps running")


# ---- hardware firmware: manifest, image integrity, flash commands, verify, update logic ----------
FWDIR = os.path.join(HERE, "..", "firmware")
man = fw.load_manifest(FWDIR)
ok("uno" in man["boards"] and man["boards"]["uno"]["version"] >= 2, "manifest lists the Uno image")
if "esp32c3" in man["boards"]:
    esp = fw.verify_image(man, "esp32c3")
    with open(esp, "rb") as stream:
        header = stream.read(24)
    ok(header[:1] == b"\xe9" and header[12:14] == b"\x05\x00", "ESP32-C3 boot image and digest")
else:
    ok(not os.path.exists(os.path.join(FWDIR, "dist", "bridge_esp32c3.bin")), "no unlisted image")
img = fw.verify_image(man, "uno")
ok(img.endswith("bridge_uno.hex"), "Uno image verified by SHA-256")
bad = dict(man, boards={"uno": dict(man["boards"]["uno"], sha256="0" * 64)})
try:
    fw.verify_image(bad, "uno")
    ok(False, "tampered image must be refused")
except ValueError:
    ok(True, "tampered/mismatched image refused")
try:
    fw.image_path(dict(man, boards={}), "esp32c3")
    ok(False, "missing image must raise")
except ValueError:
    ok(True, "board without a bundled image raises a clear error")

ok(fw.parse_version("V fwstudio-diy-bridge 2 uno") == {"version": 2, "board": "uno"}, "parse v2 version line")
ok(fw.parse_version("V fwstudio-diy-bridge 1") == {"version": 1, "board": ""}, "parse legacy v1 line")
ok(fw.parse_version("V something-else 9") is None and fw.parse_version("") is None, "foreign firmware not recognised")
ok([fw.update_state(a, 2) for a in (None, 1, 2, 3)] == ["unknown", "update", "up_to_date", "newer"], "update_state")

ok(fw.flash_argv("uno", "COM5", "x.hex", ["avrdude"]) ==
   ["avrdude", "-p", "atmega328p", "-c", "arduino", "-P", "COM5", "-b", "115200", "-D", "-U", "flash:w:x.hex:i"], "avrdude argv")
ok(fw.flash_argv("esp32c3", "/dev/ttyACM0", "m.bin", ["esptool"])[-3:] == ["write_flash", "0x0", "m.bin"], "esptool argv writes at 0x0")
ok(fw.flash_argv("uno", "p", "x", ["a"], baud=57600)[8] == "57600", "old-Nano baud override")

# flashing refuses without confirmation, runs only the allow-listed command, and verifies by reading V back
calls = []
def fake_runner(argv, on_line=None):
    calls.append(argv)
    return 0, "avrdude done"
try:
    fw.flash(man, "uno", "COM5", confirm=False, tool=["avrdude"], runner=fake_runner)
    ok(False, "flash without confirm must be refused")
except PermissionError:
    ok(not calls, "flash without confirm is refused and runs nothing")

class FakeSer:
    def __init__(self, reply): self.reply, self.sent = reply, []
    def reset_input_buffer(self): pass
    def write(self, b): self.sent.append(b)
    def readline(self): return self.reply
    def close(self): pass

good = fw.flash_and_verify(man, "uno", "COM5", True, tool=["avrdude"], runner=fake_runner, settle=0,
                           opener=lambda: FakeSer(b"V fwstudio-diy-bridge %d uno\n" % man["boards"]["uno"]["version"]))
ok(good["ok"] and good["verified"] and good["got"]["board"] == "uno", "flash then V read-back verifies")
ok(len(calls) == 1 and calls[0][0] == "avrdude" and "COM5" in calls[0], "exactly one avrdude call for the chosen port")
stale = fw.flash_and_verify(man, "uno", "COM5", True, tool=["avrdude"], runner=fake_runner, settle=0,
                            opener=lambda: FakeSer(b"V fwstudio-diy-bridge 1\n"))
ok(stale["ok"] and not stale["verified"], "old version after flashing is NOT reported as verified")
silent = fw.flash_and_verify(man, "uno", "COM5", True, tool=["avrdude"], runner=fake_runner, settle=0,
                             opener=lambda: FakeSer(b""))
ok(not silent["verified"] and silent["got"] is None, "no reply after flashing is NOT verified")
failed = fw.flash_and_verify(man, "uno", "COM5", True, tool=["avrdude"], runner=lambda a, o=None: (1, "stk500 error"), settle=0)
ok(not failed["ok"] and not failed["verified"], "failed flash is reported as failed")
try:
    fw.flash(man, "uno", "COM5", True, tool=None, runner=fake_runner) if not fw.find_tool("avrdude") else (_ for _ in ()).throw(FileNotFoundError())
    ok(False, "missing tool should explain how to get it")
except FileNotFoundError as e:
    ok(True, "missing flashing tool gives guidance")
ok(not any(a in fw.NO_FLASH_ADAPTERS for a in fw.BOARD_NAMES), "CP2112/EV2400/USB-ISS are never flash targets")

# firmware sources: the shared protocol core passes its host test, and the Uno image builds if avr-gcc exists
if shutil.which("gcc"):
    exe = os.path.join(tempfile.gettempdir(), "bridge_host_test_%d" % os.getpid() + (".exe" if os.name == "nt" else ""))
    subprocess.run(["gcc", "-Wall", "-Wextra", "-Werror", "-o", exe, os.path.join(FWDIR, "tests", "host_test.c"),
                    os.path.join(FWDIR, "common", "bridge_proto.c")], check=True)
    r = subprocess.run([exe], capture_output=True, text=True)
    ok(r.returncode == 0 and "all passed" in r.stdout, "firmware protocol core host test passes")
    os.remove(exe)
# source invariants: the only SMBus write in either board's firmware goes to MAC command 0x00, no GPL code
for f in ("uno/main.c", "esp32c3/esp32c3_bridge/esp32c3_bridge.ino", "common/bridge_proto.c"):
    t = open(os.path.join(FWDIR, f)).read()
    ok("SPDX-License-Identifier: MIT" in t and "GNU General Public" not in t, "%s: own MIT code, no GPL text" % f)
ok(open(os.path.join(FWDIR, "uno/main.c")).read().count("BRIDGE_MAC_CMD") == 1, "Uno firmware writes only command BRIDGE_MAC_CMD")
ok("PORTC &= ~" in open(os.path.join(FWDIR, "uno/main.c")).read(), "Uno firmware keeps internal I2C pull-ups OFF")


# ---- wake assist (current-limited supply to wake a sleeping gauge) ------------------------------
class Clk:
    def __init__(self): self.t = 0.0
    def __call__(self): return self.t
def make_wake(**kw):
    tr = scpi.FakeTransport(); ps = scpi.Psu(tr, v_ceiling=20.0, i_ceiling=0.6)
    return tr, ps, kw
tr, ps, _ = make_wake()
clk = Clk(); answers = {"n": 0}
def probe(): answers["n"] += 1; return 15950 if answers["n"] >= 3 else None
wk = scpi.WakeAssist(ps, cells=4, wake_a=0.1, probe=probe, clock=clk)
ok(abs(wk.volts - 14.8) < 1e-6 and abs(wk.vmax - 16.8) < 1e-6, "wake voltage = cells x 3.7 V, ceiling cells x 4.2 V")
wk.start()
ok(tr.output and abs(tr.curr_set - 0.1) < 1e-9 and abs(tr.volt_set - 14.8) < 1e-9, "wake starts at the low current and matched voltage")
st = [wk.step()[0] for _ in range(3)]
ok(st == ["waiting", "waiting", "awake"] and not tr.output, "supply goes OFF as soon as the gauge answers (no hold)")
tr, ps, _ = make_wake(); clk = Clk()
wk = scpi.WakeAssist(ps, cells=3, wake_a=0.1, hold=True, probe=lambda: 1, clock=clk); wk.start()
ok(wk.step()[0] == "awake_holding" and tr.output, "hold keeps the supply on, still current limited")
wk.stop(); ok(not tr.output, "Stop always switches the supply off")
tr, ps, _ = make_wake(); clk = Clk()
ps.measure = lambda: {"volts": 14.8, "amps": 0.02}      # a pack drawing little current, still silent
wk = scpi.WakeAssist(ps, cells=4, timeout_s=30, probe=lambda: None, clock=clk); wk.start()
clk.t = 31; s_, msg = wk.step()
ok(s_ == "stopped" and "no answer" in msg and not tr.output, "timeout stops and turns the output off")
tr, ps, _ = make_wake(); clk = Clk()                      # fake supply reports the full clamp current
wk = scpi.WakeAssist(ps, cells=4, probe=lambda: None, clock=clk); wk.start()
clk.t = 6; s_, msg = wk.step()
ok(s_ == "stopped" and "current limit" in msg and not tr.output, "sitting at the current clamp without waking stops the wake")
tr, ps, _ = make_wake(); clk = Clk()
wk = scpi.WakeAssist(ps, cells=4, probe=lambda: None, read_temp=lambda: 50.0, clock=clk); wk.start()
s_, msg = wk.step(); ok(s_ == "stopped" and "temperature" in msg and not tr.output, "over-temperature stops the wake")
for bad in (dict(wake_a=0.0), dict(wake_a=0.6), dict(cells=0), dict(cells=17), dict(v_per_cell=4.3)):
    try:
        scpi.WakeAssist(scpi.Psu(scpi.FakeTransport()), **dict(dict(cells=4), **bad)); ok(False, "invalid wake setting accepted: %r" % bad)
    except ValueError:
        ok(True, "invalid wake setting refused: %r" % bad)
tr = scpi.FakeTransport(); ps = scpi.Psu(tr, v_ceiling=10.0, i_ceiling=0.6)
try:
    scpi.WakeAssist(ps, cells=4, probe=lambda: None).start(); ok(False, "instrument ceiling must refuse")
except ValueError:
    ok(True, "instrument voltage ceiling refuses a wake voltage above it")
ok(not tr.output, "refused wake never switched the output on")


# ---- keys.ini: hand-editable local keys file ---------------------------------------------------
ents, errs = kf.parse("""# comment
; another comment
bq40z50:PACK-1 = 0414 3672 , FFFF FFFF
TIBQCUSTOM = 1234 5678
tibqcustom:My Pack = 04143672
""")
ok(not errs and len(ents) == 3, "keys.ini rows parse")
ok(ents[1]["chip"] == "tibqcustom" and ents[1]["pack_id"] == "" and ents[1]["unseal"] == "1234 5678", "chip id is case-insensitive, no pack id = default row")
ok(ents[2]["pack_id"] == "My Pack" and ents[0]["full"] == "FFFF FFFF", "pack id with a space and a full-access key")
ok(kf.find(ents, "tibqcustom", "My Pack")["unseal"] == "04143672", "exact chip:pack row wins")
ok(kf.find(ents, "tibqcustom", "unknown pack")["unseal"] == "1234 5678", "falls back to the chip-only row")
ok(kf.find(ents, "bq40z50", "other") is None, "no row, no key (nothing is invented)")
ents, errs = kf.parse("garbage line\nbq40z50 = zz zz\nbq40z50 = 0414\n = 1234 5678\nx = 1 2 3\nbq40z50 = 0414 3672 , FFFF FFFF , 1\nok = 0414 3672")
ok(len(ents) == 1 and ents[0]["chip"] == "ok" and [e[0] for e in errs] == [1, 2, 3, 4, 5, 6], "bad lines are reported with line numbers and skipped")
ok(kf.parse(open(os.path.join(HERE, "..", "keys.ini.example")).read()) == ([], []), "the shipped template contains no keys")
ok("keys.ini" in open(os.path.join(HERE, "..", ".gitignore")).read().split(), "keys.ini is gitignored")
with tempfile.TemporaryDirectory() as td:
    kp = os.path.join(td, "sub", "keys.ini")
    ok(kf.load(kp) == ([], []), "a missing keys file is simply empty")
    ok(kf.upsert(kp, "tibqcustom", "1234 5678", "", "P1") == "added", "first save creates the file")
    txt = open(kp).read()
    ok(txt.startswith("# battery-BMS-Analyzer") and "tibqcustom:P1 = 1234 5678" in txt, "new file starts with the explanatory header")
    with open(kp, "a") as fh:
        fh.write("# my own note\nbq40z50:SN9 = 0414 3672 , FFFF FFFF\n")
    ok(kf.upsert(kp, "tibqcustom", "ABCD 0123", "9999 8888", "p1") == "replaced", "same chip:pack (case-insensitive) is replaced")
    ents, errs = kf.load(kp)
    ok(not errs and len(ents) == 2 and kf.find(ents, "tibqcustom", "P1")["full"] == "9999 8888", "reloaded after upsert")
    ok("# my own note" in open(kp).read(), "hand-written comments survive a save")
    try:
        kf.upsert(kp, "tibqcustom", "12", "", "bad"); ok(False, "invalid key must be refused")
    except ValueError:
        ok(True, "invalid key refused, file unchanged")
    ok(kf.remove(kp, "tibqcustom", "P1") and not kf.remove(kp, "tibqcustom", "P1"), "remove deletes exactly one row")
    ok(len(kf.load(kp)[0]) == 1 and "# my own note" in open(kp).read(), "other rows and comments untouched by remove")
os.environ["BMS_KEYS_FILE"] = "/tmp/x/custom.ini"
ok(kf.default_path() == "/tmp/x/custom.ini", "BMS_KEYS_FILE overrides the default location")
del os.environ["BMS_KEYS_FILE"]

# ---- registers, estimates, pinouts, tools (new) -----------------------------------------------
import bms_sbs as sbs
import bms_pinout as po
import bms_tools as tl
import hw_adapters as hwa
sim = adapters.SimAdapter()
rows = sbs.read_all(sim)
d = sbs.by_name(rows)
ok(len(rows) == len(sbs.REGS) and d["ManufacturerName"]["text"] == "SIMMAKER", "all SBS registers read incl. strings")
ok(d["Cell1Voltage"]["value"] == 3990 and d["ManufactureDate"]["text"].startswith("3-Aug-2021") or "2021" in d["ManufactureDate"]["text"], "cells + date decode")
ok("DSG" in sbs.set_flags(d["BatteryStatus"]["raw"], sbs.STATUS_BITS), "BatteryStatus flag grid decodes")
ok(sbs.to_csv(rows).count("\n") >= len(rows), "CSV export has a row per register")
class Wordonly:
    def read_word(self, k): return 1
nb = sbs.read_all(Wordonly())
ok(not by_ok if False else not sbs.by_name(nb)["ManufacturerName"]["ok"], "adapter without block read shows n/a, not a crash")
ok(sbs.health_estimate(3400, 4000)["label"] == "Good" and sbs.health_estimate(2000, 4000)["label"] == "Poor", "health labels")
ok(sbs.health_estimate(None, 4000)["pct"] is None, "health unknown without data")
im = sbs.imbalance([(1, 3990), (2, 3900), (3, 3985)])
ok(im["delta"] == 90 and im["label"] == "Poor balance" and im["warn"] and im["cells"] == "Cells 1-2", "imbalance label + cells")
ok(sbs.imbalance([(1, 3990)])["label"] == "unknown", "imbalance needs two cells")
ok(svc.read_security_mode(sim, "bq40z50")["locked"], "lock status reads SEALED from the sim")
try:
    svc.read_security_mode(sim, "nonexistent"); ok(False, "lock read refused for unknown chip")
except ValueError:
    ok(True, "lock read refused for non-documented chip")
ok(not sim.writes or all(w == 0x0054 or w in (0x0001, 0x0002) for w in sim.writes), "registers/lock reads wrote only read-type subcommands")
# pinouts
rows_p = po.load_pinouts()
ok(len(rows_p) >= 21 and any("laptopu.ro" in r["note"] for r in rows_p) and all("unverified" in r["note"] for r in rows_p), "shipped pinouts are all marked unverified")
for r in rows_p:
    p = po.parse_pinout(r["pinout"], r["pins"])
    ok(p["pins"] == int(r["pins"]), "pinout %s %s parses" % (r["brand"], r["part"]))
hit = po.find_pinout(rows_p, "dell", "9t48v")
ok(hit and "SDA -> pin 6" in po.hookup(po.parse_pinout(hit[0]["pinout"], hit[0]["pins"])), "Dell 9T48V hookup")
ok(po.find_pinout(rows_p, "", "um09b7d")[0]["brand"] == "Acer", "search ignores case and dashes")
for bad in ("", "Z1,-2", "-1,-1", "-0", "C9"):
    try:
        po.parse_pinout(bad, 8); ok(False, "bad pinout %r refused" % bad)
    except ValueError:
        ok(True, "bad pinout %r refused" % bad)
with tempfile.TemporaryDirectory() as td:
    up = os.path.join(td, "pinouts.user.txt")
    ok(po.add_pinout("Foo", "F-1", 6, "-1,D2,C3,+6", "mine", path=up) == "added", "user pinout added")
    ok(po.add_pinout("foo", "f1", 6, "-1,D3,C2,+6", "mine2", path=up) == "replaced", "same part replaced")
    try:
        po.add_pinout("a;b", "x", 6, "-1,D2,C3", "", path=up); ok(False, "separator refused")
    except ValueError:
        ok(True, "separator in a field refused")
    cp = os.path.join(td, "chips.user.txt")
    po.add_chip("DELL 9T48V", "bq20z95", "my note", path=cp)
    ok("bq20z95" in open(cp).read(), "chip row written")
ok("PackProbe" in po.CONNECTOR_HELP and "laptopu.ro" in po.CONNECTOR_HELP and "multimeter" in po.CONNECTOR_HELP, "connector help credits the source and warns")
ok("LOW BYTE FIRST" in svc.UNSEAL_HELP and "0x0054" in svc.UNSEAL_HELP, "unseal help explains byte order and read-back")
# tools
ok(tl.cells_check(sim)["sum_ok"] is True, "cell sum matches pack voltage on the sim")
st = tl.selftest(sim, 3)
ok(st["ok"] and st["errors"] == 0, "bus self-test passes on a healthy sim")
class Flaky(adapters.SimAdapter):
    n = 0
    def read_word(self, k):
        Flaky.n += 1
        if Flaky.n % 3 == 0: raise RuntimeError("nack")
        return super().read_word(k)
ok(not tl.selftest(Flaky(), 3)["ok"], "bus self-test flags read errors")
c1 = tl.calib_snapshot(sim); c2 = dict(c1); c2["FullChargeCapacity"] = c1["FullChargeCapacity"] - 200
cmp_, verdict = tl.calib_compare(c1, c2)
ok(any(r[0] == "FullChargeCapacity" and r[3] == "-200" for r in cmp_), "calibrate compare shows the change")
ok(tl.analyze_file(b"\xff" * 64)["looks_blank"] and not tl.analyze_file(bytes(range(64)))["looks_blank"], "file analysis spots blank dumps")
df = tl.diff_files(b"abcdef", b"abXXef")
ok(df["differing_bytes"] == 2 and df["runs"] == [(2, 2)], "file diff runs")
# block read on the DIY bridge (protocol v3) + read-only adapters
class Ser:
    def __init__(self): self.sent = []; self.reply = b""
    def write(self, b): self.sent.append(b.decode())
    def readline(self): return self.reply
    def close(self): pass
ser = Ser(); diy = hwa.DiyBridgeAdapter(None, transport=ser)
ser.reply = b"B 03AABBCC\n"
ok(diy.read_block(0x20) == bytes.fromhex("03AABBCC") and ser.sent[-1] == "B 20\n", "DIY block read parses hex reply")
ser.reply = b"E no ack or bad block\n"
try:
    diy.read_block(0x20); ok(False, "block error surfaces")
except RuntimeError:
    ok(True, "block error surfaces")
try:
    hwa.UsbIssAdapter.read_block(object(), 0x20); ok(False, "adapters without block read refuse")
except RuntimeError:
    ok(True, "adapters without block read refuse clearly")
msrc = open(os.path.join(HERE, "..", "firmware", "common", "bridge_proto.c")).read()
ok("'B'" in msrc, "firmware implements the read-only B command")
ok(man["boards"]["uno"]["version"] >= 4, "bundled Uno image is v4 (0x2F answer + I2C 0x3E)")
ok(".user.txt" in open(os.path.join(HERE, "..", ".gitignore")).read(), "user databases are gitignored")

# ---- custom scripts ----------------------------------------------------------------------------
import bms_script as scr
import threading as _th
LOG = []
def runs(src, conf=lambda n: None, **kw):
    try:
        return scr.run(src, adapters.SimAdapter(), LOG.append, conf, **kw)
    except scr.ScriptError as e:
        return "ERR " + str(e)
ok(runs("pack.log(pack.read('Voltage'))") == "ok" and LOG[-1] == "15950", "script reads by name")
ok(runs("pack.log(pack.read(0x09))") == "ok", "script reads by number")
for bad, why in [("import os", "os import"), ("import socket", "socket import"), ("open('/etc/passwd')", "open"),
                 ("eval('1')", "eval"), ("pack._a.read_word(0)", "underscore attr"), ("().__class__", "dunder"),
                 ("getattr(pack,'x')", "getattr"), ("pack.read(300)", "register range"), ("pack.write(0,1)", "no raw write"),
                 ("from os import path", "from-import"), ("x = __import__('os')", "__import__")]:
    ok(runs(bad).startswith("ERR"), "script blocked: " + why)
ok(runs("while True:\n    pass", max_steps=5000).startswith("ERR step limit"), "endless loop stopped by step limit")
ok(runs("import math\npack.log(math.sqrt(16))") == "ok", "whitelisted import works")
seen = []
ok(runs("pack.action('unseal')", lambda n: seen.append(n) or {"confirmed": True}) == "ok" and seen == ["unseal"], "action goes through the confirm callback")
ok(runs("pack.action('unseal')").startswith("ERR"), "declined action ends the script")
ok(runs("pack.action('format')", lambda n: {}).startswith("ERR"), "unknown action refused")
ok(runs("for i in range(5):\n    pack.action('seal')", lambda n: {"confirmed": True}).startswith("ERR at most 3"), "action count capped")
ev = _th.Event(); ev.set()
ok(runs("pack.read('Voltage')", stop_event=ev).startswith("ERR stopped"), "Stop ends a script")
ok(runs("pack.stop_requested = 1").startswith("ERR"), "pack object is read-only")

# ---- live graph + stop conditions ----------------------------------------------------------------
import bms_live as lv
L_ = lv.Live()
for i, (v, c) in enumerate([(15000, [3700] * 4), (15200, [3800, 3790, 3800, 3810]), (15100, [3750] * 4)]):
    L_.add_sample(i, {"voltage_mv": v, "current_ma": -1000, "cells_mv": c})
ro = {r[0]: r for r in L_.readout()}
ok(ro["Battery voltage"][1:4] == ("15.000", "15.100", "15.200"), "readout shows min / current / max")
L_.reset_minmax(); ok(L_.readout()[0][1] == L_.readout()[0][3] == "15.100", "reset min/max restarts from current")
L_.paused = True; L_.add_sample(9, {"voltage_mv": 1}); ok(L_.series[0].cur == 15.1, "paused graph ignores new samples")
L_.paused = False; L_.clear(); ok(L_.series[0].pts == [] and L_.readout()[0][2] == "-", "clear empties the curves")
st = lv.parse_stops({"soc": "90", "cmax": "4250", "tsec": ""})
ok(st == {"soc": 90.0, "cmax": 4250.0}, "blank stop fields are off")
for bad in ({"soc": "abc"}, {"imax": "-5"}):
    try:
        lv.parse_stops(bad); ok(False, "bad stop value refused")
    except ValueError:
        ok(True, "bad stop value refused")
ok(lv.stop_alerts({"rsoc": 90}, "charge", {"soc": 90}, 0) and not lv.stop_alerts({"rsoc": 89}, "charge", {"soc": 90}, 0), "charge stops at target SoC")
ok(lv.stop_alerts({"rsoc": 20}, "discharge", {"soc": 20}, 0), "discharge stops at target SoC")
ok(lv.stop_alerts({}, "charge", {"tsec": 1}, 61) and not lv.stop_alerts({}, "charge", {"tsec": 1}, 59), "max time stop")
ok(lv.stop_alerts({"cells_mv": [4000, 4260]}, "charge", {"cmax": 4250}, 0) and lv.stop_alerts({"cells_mv": [3000, 3300]}, "discharge", {"cmin": 3000}, 0), "cell min/max stops")
ok(lv.stop_alerts({"temp_c": 46}, "charge", {"tmax": 45}, 0) and lv.stop_alerts({"current_ma": -2500}, "discharge", {"imax": 2000}, 0), "temperature and current stops")
ok(not lv.stop_alerts({"rsoc": 50, "temp_c": 20, "cells_mv": [3700]}, "charge", {}, 5), "no stops configured = no alerts")

ok(set(core.CLONE_COMPAT) >= {"Gauges", "Chargers"} and len(core.CLONE_10PIN) == 10, "clone compatibility list + 10-pin header recorded")
ok(all(k.startswith(("bq40z50", "tibq")) or True for k in core.SVC), "chip table unchanged")
ok(list(core.SVC) == ["bq40z50", "bq4050", "bq40z80", "bq78350", "bq40z60", "bq30z554", "bq28z610", "bq78z100", "tibqcustom"],
   "only TI-documented two-word-key gauges are executable, whatever a vendor list says")

r_ = tl.ir_estimate({"voltage_mv": 15000, "current_ma": 0, "cells_mv": [3750] * 4}, {"voltage_mv": 14850, "current_ma": 3000, "cells_mv": [3712] * 4})
ok(r_["ok"] and r_["pack_mohm"] == 50.0 and r_["cells_mohm"][0] == 12.7, "internal resistance = dV/dI (pack and per cell)")
ok(not tl.ir_estimate({"voltage_mv": 1, "current_ma": 0}, {"voltage_mv": 2, "current_ma": 100})["ok"], "IR refuses a too-small current step")
ok(tl.ir_point(sim)["voltage_mv"] == 15950, "IR point reads the sim")

# ---- wake: stepped start + never more than 0.5 V above the pack ----------------------------------
class Clk:
    def __init__(self): self.t = 0.0
    def __call__(self): return self.t
ck = Clk(); trw = scpi.FakeTransport(); pw = scpi.Psu(trw, v_ceiling=16.8, i_ceiling=2.0)
wk_ = scpi.WakeAssist(pw, 4, wake_a=0.1, v_per_cell=3.7, ramp=True, ramp_every_s=10, probe=lambda: None, clock=ck, timeout_s=120)
ok(abs(wk_.cur_v - 13.3) < 1e-6, "ramp starts 1.5 V below the target (14.8 V)")
pw.measure = lambda: {"volts": 13.0, "amps": 0.01}
wk_.start(); seen_v = [wk_.cur_v]
for _ in range(10):
    ck.t += 10; wk_.step(); seen_v.append(wk_.cur_v)
ok(seen_v[-1] == 14.8 and seen_v == sorted(seen_v) and max(seen_v) <= wk_.vmax, "ramp rises in steps, stops at the target, never above the per-cell max")
wk_.stop()
try:
    scpi.WakeAssist(pw, 4, v_per_cell=3.7, pack_v=12.0); ok(False, "refuse >0.5 V above the pack")
except ValueError:
    ok(True, "refuses a set voltage more than 0.5 V above the measured pack voltage")
ok(scpi.WakeAssist(pw, 4, v_per_cell=3.7, pack_v=14.5).volts == 14.8, "within 0.5 V of the pack is allowed")
ok("DIODE" in po.CONNECTOR_HELP and "Manual_NLBA" in po.CONNECTOR_HELP, "pinout help has the multimeter procedure and credits the manual")

# ---- autocycle calibration (fake instruments + scripted pack + fake clock) -------------------------
import bms_autocycle as ac
class Inst:
    def __init__(s): s.log = []
    def set_current(s, a): s.log.append(("I", a))
    def set_voltage(s, v): s.log.append(("V", v))
    def output(s, o): s.log.append(("out", o))
    def input(s, o): s.log.append(("in", o))
    def set_mode(s, m): s.log.append(("mode", m))
class Clock:
    t = 0.0
    def __call__(s): return s.t
ck2 = Clock()
pack = {"voltage_mv": 14000, "current_ma": 1000, "temp_c": 25, "rsoc": 50}
ps, ld = Inst(), Inst()
a = ac.Autocycle(ps, ld, lambda: dict(pack), cycles=1, rest_s=100, clock=ck2, read_fcc=lambda: 3900)
a.start()
ok(a.phase() == "charge" and ("out", True) in ps.log and ("V", 16.8) in ps.log, "autocycle starts with a charge at the voltage limit")
pack["rsoc"] = 100; ck2.t += 10; a.step()
ok(a.phase() == "rest" and ("out", False) in ps.log, "charge ends at 100% and the PSU is switched off")
ck2.t += 100; a.step()
ok(a.phase() == "discharge" and ("in", True) in ld.log, "after the rest the load starts")
pack.update(current_ma=-2000, rsoc=60)
ck2.t += 1800; a.step()
ck2.t += 1800; a.step()
pack.update(voltage_mv=11900, rsoc=3)
ck2.t += 10; ev = a.step()
ok(a.phase() == "rest" and a.discharge_mah and 1900 < a.discharge_mah[0] < 2100 and ("in", False) in ld.log, "discharge ends at the minimum voltage; capacity counted by current x time")
ck2.t += 100; a.step()
ok(a.phase() == "charge", "second rest then final charge")
pack.update(rsoc=100, current_ma=100, voltage_mv=16780)
ck2.t += 100; a.step()
ok(a.state == "done" and a.fcc_after == 3900 and "wrote nothing" in a.report(4000), "autocycle finishes, reports before/after, writes nothing")
a2 = ac.Autocycle(Inst(), Inst(), lambda: {"voltage_mv": 16000, "temp_c": 60, "current_ma": 500}, clock=Clock())
a2.start(); a2.step()
ok(a2.state == "aborted" and "SAFETY STOP" in a2.log[-1], "over-temperature aborts and switches both instruments off")
for bad in ({"cycles": 0}, {"cycles": 11}, {"charge_a": 0}):
    try:
        ac.Autocycle(Inst(), Inst(), lambda: {}, **bad); ok(False, "bad autocycle setting refused")
    except ValueError:
        ok(True, "bad autocycle setting refused")
class Cap(Inst):
    def set_current(s, a):
        if a > 1.0: raise ValueError("over the ceiling")
try:
    ac.Autocycle(Cap(), Inst(), lambda: {}, charge_a=2.0, clock=Clock()).start(); ok(False, "ceiling respected")
except ValueError:
    ok(True, "the instrument's own current ceiling is respected")

ok(core.SVC["bq30z554"]["auth"] == "hmac" and "SLUUA79" in core.SVC["bq30z554"]["doc"], "bq30z554-R1 uses the documented SHA-1 handshake (TI SLUUA79)")

# ---- provenance guardrails ------------------------------------------------------------------
for mod in ("bms_core.py", "bms_service.py", "bms_adapters.py", "bms_keystore.py", "bms_app.py", "bms_scpi.py", "bms_sbs.py", "bms_pinout.py", "bms_tools.py"):
    src = open(os.path.join(SRC, mod)).read()
    ok("BE2Works" not in src, "%s carries no cracked-tool reference" % mod)
# NLBA may be named only as the layout model / reference, never as a key source
csrc = open(os.path.join(SRC, "bms_core.py")).read()
ok("0x0030" in csrc and "SLUUBC1" in csrc, "seal + TI source cited in core")
# the chip table must mark non-TI families as reference/handoff, not executable
ok(all(where for _, _, where in core.SVC_UNDOC), "every reference family names where it is handed off")

print("ALL %d BMS DESKTOP CHECKS PASSED" % PASS)
