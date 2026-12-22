"""Shubietah BMS Workbench — orchestration (adapter + core + key store).

Thin layer the GUI and the tests share. It runs documented actions, reads health/balance, runs the
multi-read Recover vote, and builds reports. Every write still goes through the adapter's write_mac_word,
which writes ONLY to ManufacturerAccess (SMBus command 0x00).
"""
import time
import bms_core as core
from bms_gauges import gauge_for

# Owner gate. PF clear and the full cell-replacement service run on REAL packs only when this is True.
# Owner approved real writes for the documented chips on 19 Dec 2026.
REAL_SERVICE_WRITES = True


def read_health(adapter):
    rows = []
    for cmd, label, unit, scale, signed in core.SBS_WORDS:
        try:
            info = core.interpret(cmd, adapter.read_word(cmd))
            info["ok"] = True
        except Exception as e:  # noqa: BLE001
            info = {"label": label, "value": None, "unit": unit, "raw": None, "ok": False, "err": str(e)}
        rows.append(info)
    return rows


def read_balance(adapter):
    from bms_adapters import read_cells
    cells = read_cells(adapter)                 # raises NotImplementedError on word-only drivers
    return core.balance(cells)


def run_action(adapter, chip, action, keys=None):
    """Keep credentials out of logs and never treat a reserved SEC as success."""
    from bms_adapters import SimAdapter
    words, _ = core.plan_action(chip, action, keys)
    if not isinstance(adapter, SimAdapter):
        if action in ("pfclear", "service") and not REAL_SERVICE_WRITES:
            raise ValueError("PF clear on a real pack is switched off in this build (simulator only).")
        mode = read_security_mode(adapter, chip)
        if mode["sec"] == 0:
            raise ValueError("Invalid security mode. No service action sent.")
    adapter = gauge_for(adapter, core.SVC[chip])
    c = core.SVC[chip]
    log = []
    before_pf = None
    if action in ("pfclear", "service"):
        before_pf = adapter.read_mac_block(c["pfstatus"])
        log.append("Before: PFStatus 0x%08X" % before_pf)
    for w in words:            # back-to-back, no reads between key words (4 s window)
        adapter.write_mac_word(w)
        log.append("Service word sent (value hidden)")
    op = adapter.read_mac_block(c["op"])
    sec, mode = core.decode_sec(op, chip)
    confirmed = core.action_confirmed(action, sec)
    log.append("OperationStatus 0x%08X -> %s (SEC=%d)." % (op, mode, sec))
    result = {"chip": chip, "action": action, "word_count": len(words),
              "sec": sec, "mode": mode, "op": op, "source": c["doc"], "log": log}
    if action in ("pfclear", "service"):
        after_pf = adapter.read_mac_block(c["pfstatus"])
        log.append("After: PFStatus 0x%08X" % after_pf)
        result["pf_before"], result["pf_after"] = before_pf, after_pf
        result["confirmed"] = bool(before_pf and after_pf == 0 and sec != 0 and confirmed is not False)
    else:
        result["confirmed"] = bool(confirmed)
    return result


def run_recover(reads):
    """reads: list of {'name','data','err'?}. Returns {vote, verdict, report}."""
    v = core.vote(reads)
    vd = core.verdict(v)
    return {"vote": v, "verdict": vd, "report": recover_report(v, vd, reads)}


def recover_report(v, vd, reads):
    L = []
    L.append("SHUBIETAH BMS — FIRMWARE RECOVER REPORT")
    L.append("Reads loaded: %d" % len(reads))
    for r in v["reads"]:
        state = "USED" if r["used"] else ("dropped: " + r["why"])
        sz = len(r["data"]) if r.get("data") else 0
        L.append("  %-28s %7d bytes  %s" % (r["name"][:28], sz, state))
    if v["out"]:
        L.append("")
        L.append("MAJORITY VOTE  (%d bytes)" % v["L"])
        L.append("  Same in every read : %d" % v["agreeN"])
        L.append("  Settled by majority: %d" % v["votedN"])
        L.append("  Uncertain (no majority): %d" % v["uncN"])
        if v["unc"]:
            L.append("  Uncertain areas (re-read these):")
            for a in v["unc"][:40]:
                L.append("    0x%06X-0x%06X  %d byte(s)" % (a["from"], a["to"] - 1, a["bytes"]))
    L.append("")
    L.append("FLASH-READY: %s" % ("candidate (reads agree — not proof)" if vd["ok"] else "No (diagnostic only)"))
    for w in vd["why"]:
        L.append("  - " + w)
    L.append("")
    L.append("Agreement between reads is not proof the firmware is correct, complete or safe. "
             "Compare against a trusted matching reference before flashing.")
    return "\n".join(L)


def maybe_autosave(store, chip, keys_text, pack_id="", label="", note="autosaved after a successful unseal"):
    """Called only after an unseal is CONFIRMED and only if the user has turned auto-save on. Stores the
    user's own working key locally. No network, no distribution."""
    unseal = keys_text.get("unseal", "")
    full = keys_text.get("full", "")
    if not unseal:
        return False
    store.add(chip, unseal, full, pack_id=pack_id, label=label, note=note)
    return True


DISCLAIMER = (
    "Shubietah BMS Workbench — authorised servicing only.\n\n"
    "PF reset and the cell-replacement service run on real packs only when this build allows it. Service only a pack you own or are authorised to service, "
    "typically after replacing its cells. This tool ships with NO keys: the only default keys are the chip "
    "maker's published factory defaults for the TI bq40z50 family. For any other pack you must enter the "
    "pack's own key. All command values come from the maker's public documentation; none are guessed, and "
    "none are taken from any cracked tool.\n\n"
    "Writes go only to ManufacturerAccess. Clearing a protection flag is NOT proof the pack is safe, and a "
    "blown chemical fuse cannot be restored in software. Charge/discharge support only MONITORS and LOGS; it "
    "never forces current and never overrides a protection. Always hardware-test a serviced pack before use."
)


def read_security_mode(adapter, chip="bq40z50"):
    """TI bq40z50 family ONLY: write the documented OperationStatus subcommand (0x0054) to ManufacturerAccess (0x00)
    and read the status block from ManufacturerData; decode SEC. A read-type subcommand, not an unseal. Other gauges: do not use."""
    c = core.SVC.get(chip)
    if not c:
        raise ValueError("no documented security read for this chip")
    adapter = gauge_for(adapter, c)
    op = adapter.read_mac_block(c["op"])
    sec, mode = core.decode_sec(op, chip)
    return {"op": op, "sec": sec, "mode": mode, "locked": sec == 3,
            "text": {"SEALED": "Locked (sealed)", "UNSEALED": "Unlocked (unsealed)", "FULL ACCESS": "Unlocked (full access)"}.get(mode, "unknown")}


def read_ti_device(adapter):
    """TI documented read subcommands DeviceType (0x0001) and FirmwareVersion (0x0002) via ManufacturerAccess, shown as
    RAW hex (the meaning of the numbers is not interpreted here). TI-family only: a non-TI gauge may treat these words
    differently, so the app asks before running it."""
    out = {}
    for sub, name in ((0x0001, "DeviceType"), (0x0002, "FirmwareVersion")):
        if hasattr(adapter, "read_identity_block"):
            out[name] = adapter.read_identity_block(sub).hex().upper()
        else:
            out[name] = "%04X" % adapter.read_mac_block(sub)
    return out


UNSEAL_HELP = (
    "UNSEAL TROUBLESHOOTING (TI bq40z50 family)\n\n"
    "How this app unseals: it writes the two 16-bit key words to ManufacturerAccess (SMBus command 0x00), each as an "
    "SMBus word LOW BYTE FIRST (key 0x0414 goes on the wire as 14 04), back to back, with no other bus traffic between "
    "them, inside the gauge's 4-second window. It then reads OperationStatus (write 0x0054 to command 0x00, read the "
    "answer) and decodes the SEC bits (3 = SEALED, 2 = UNSEALED, 1 = FULL ACCESS) to CONFIRM. Success is never assumed.\n\n"
    "If the pack still reads SEALED:\n"
    "  - Byte order. Writing the key as two separate bytes high-byte first, or as a block write, does not unseal. Use word writes.\n"
    "  - Delay or traffic between the two key words (a read, a long USB round trip, a retry). Both must arrive inside the window.\n"
    "  - Wrong key. Production packs often carry a changed key; the published defaults only work on packs still at factory defaults.\n"
    "  - Reading the status wrongly. OperationStatus is read by writing its subcommand (0x0054) to command 0x00 and then "
    "reading the four-byte ManufacturerData block. A single word is insufficient.\n"
    "  - Different layout. Other gauge families use other sequences or other bit layouts - check your gauge's reference manual.\n"
    "  - Full access is a second step (two more words) and is not needed just to read.\n\n"
    "A forum case: a user on the TI E2E forum (bq40z50-R1) wrote the keys {0x0414, 0x3672} with write_i2c_word(0x0, key) "
    "and still read SEALED after reading 0x0054 over 0x44. The usual suspects are exactly the ones above (byte order, "
    "delay between the two writes, or how the status was read). This is a hint list, not a diagnosis of that post.")


def hmac_access(adapter, c, key, cmd, want, status, sleep, settle, prefer=None, retry=True):
    """TI SLUUA79 9.5: write 0x0031/0x0032 to ManufacturerAccess, read the 160-bit message M from 0x2F,
    answer H[KD || H(KD || M)] on 0x2F, wait 250 ms, read OperationStatus. The TRM does not say in which byte
    order a typed key enters the hash, so the key is tried as typed and then reversed. A wrong answer leaves the
    gauge in SEC 0,0, so before the second try the gauge is reset (back to SEALED). Returns (ok, order)."""
    for adapter_needs in ("read_input_block", "write_input_block"):
        if not hasattr(adapter, adapter_needs):
            raise ValueError("This adapter cannot write ManufacturerInput 0x2F. Use the DIY bridge (firmware v4) or CP2112.")
    orders = [("as typed", bytes(key)), ("byte-reversed", bytes(key)[::-1])]
    if prefer == "byte-reversed":
        orders.reverse()
    if not retry:
        orders = orders[:1]
    for i, (name, k) in enumerate(orders):
        adapter.write_mac_word(cmd)
        sleep(0.25)
        m = adapter.read_input_block()
        adapter.write_input_block(core.hmac_bq30z(k, m))
        sleep(0.3)
        if status()[1][0] in want:
            return True, name
        if not retry:
            return False, None
        if i == 0 and cmd == c["unseal_cmd"]:
            adapter.write_mac_word(c["reset"])          # leave SEC 0,0 and come back SEALED
            sleep(settle)
        elif i == 0:
            return False, None                           # full access: do not reset away the unseal
    return False, None


def run_cell_service(adapter, chip, keys=None, settle=1.0, sleep=time.sleep):
    """After replacing cells: unseal -> full access -> PF Data Reset -> Device Reset -> reseal -> test.
    Every step is read back; the run stops at the first step that does not confirm. Returns a report dict."""
    from bms_adapters import SimAdapter
    simulated = isinstance(adapter, SimAdapter)
    if not simulated and not REAL_SERVICE_WRITES:
        raise ValueError("The cell-replacement service on a real pack is switched off in this build (simulator only).")
    c = core.SVC.get(chip)
    if not c:
        raise ValueError("no documented service for this chip (reference only): %s" % chip)
    hmac = c.get("auth") == "hmac"
    if hmac:
        keys = keys or {}
        if len(keys.get("unseal_key") or b"") != 16 or len(keys.get("full_key") or b"") != 16:
            raise ValueError("enter the pack's 128-bit unseal key and full-access key (32 hex digits each)")
        un = fa = None
    else:
        un, _ = core.plan_action(chip, "unseal", keys)
        fa, _ = core.plan_action(chip, "fullaccess", keys)
    adapter = gauge_for(adapter, c)
    log, steps = [], []

    def step(name, ok, text):
        steps.append({"step": name, "ok": bool(ok), "text": text})
        log.append(("OK   " if ok else "STOP ") + name + ": " + text)
        return ok

    def status():
        op = adapter.read_mac_block(c["op"])
        return op, core.decode_sec(op, chip)

    op, (sec, mode) = status()
    pf0, sf0 = adapter.read_mac_block(c["pfstatus"]), adapter.read_mac_block(c["safety"])
    report = {"chip": chip, "source": c["doc"], "simulated": simulated, "log": log, "steps": steps,
              "pf_before": pf0, "safety_before": sf0, "done": False}
    if not step("check", sec != 0, "%s, PFStatus 0x%08X, SafetyStatus 0x%08X" % (mode, pf0, sf0)):
        return report
    if sec == 3:
        if hmac:
            ok_, how = hmac_access(adapter, c, keys["unseal_key"], c["unseal_cmd"], (1, 2), status, sleep, settle)
            op, (sec, mode) = status()
            report["key_order"] = how
            if not step("unseal", ok_, "now %s (SHA-1 handshake, key %s)" % (mode, how or "rejected in both byte orders")):
                return report
        else:
            for w in un:
                adapter.write_mac_word(w)
            op, (sec, mode) = status()
            if not step("unseal", sec in (1, 2), "now %s (key words hidden)" % mode):
                return report
    if sec != 1:
        if hmac:
            ok_, how = hmac_access(adapter, c, keys["full_key"], c["full_cmd"], (1,), status, sleep, settle,
                                   prefer=report.get("key_order"))
            op, (sec, mode) = status()
            if not step("fullaccess", ok_, "now %s (SHA-1 handshake)" % mode):
                return report
        else:
            for w in fa:
                adapter.write_mac_word(w)
            op, (sec, mode) = status()
            if not step("fullaccess", sec == 1, "now %s" % mode):
                return report
    adapter.write_mac_word(c["pf"])
    pf1 = adapter.read_mac_block(c["pfstatus"])
    if not step("pfclear", pf1 == 0, "PFStatus 0x%08X -> 0x%08X" % (pf0, pf1)):
        return report
    adapter.write_mac_word(c["reset"])
    sleep(settle)
    op, (sec, mode) = status()
    step("reset", sec != 0, "gauge answered after reset: %s" % mode)
    if sec != 3:
        adapter.write_mac_word(c["seal"])
        sleep(settle)
        op, (sec, mode) = status()
        if not step("reseal", sec == 3, "now %s" % mode):
            return report
    else:
        step("reseal", True, "came back SEALED after reset")
    pf2, sf2 = adapter.read_mac_block(c["pfstatus"]), adapter.read_mac_block(c["safety"])
    verdict = core.judge_after_service(op, pf2, sf2, chip)
    text = "OperationStatus 0x%08X, PFStatus 0x%08X, SafetyStatus 0x%08X" % (op, pf2, sf2)
    try:
        bal = read_balance(adapter)
        report["balance"] = bal
        text += ", cells %s mV (%s)" % (bal["cells"], bal["verdict"])
    except Exception as e:  # noqa: BLE001
        text += ", cells not read (%s)" % e
    step("test", verdict["ok"], text + ("" if verdict["ok"] else ". " + "; ".join(verdict["problems"])))
    report.update(done=verdict["ok"], verdict=verdict, op_after=op, pf_after=pf2, safety_after=sf2)
    log.append("Gauge reports clean. Now bench-test: charge, discharge under load, check the pack temperature."
               if verdict["ok"] else "Not finished. Fix the reported problem and run the service again.")
    return report
