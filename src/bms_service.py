"""Shubietah BMS Workbench — orchestration (adapter + core + key store).

Thin layer the GUI and the tests share. It runs documented actions, reads health/balance, runs the
multi-read Recover vote, and builds reports. Every write still goes through the adapter's write_mac_word,
which writes ONLY to ManufacturerAccess (SMBus command 0x00).
"""
import bms_core as core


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
        if action in ("pfclear", "service"):
            raise ValueError("PF recovery requires the pack manufacturer's service procedure. Use diagnostics first.")
        mode = read_security_mode(adapter, chip)
        if mode["sec"] == 0:
            raise ValueError("Invalid security mode. No service action sent.")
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
    sec, mode = core.decode_sec(op)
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
    "PF reset and combined service are simulation only. Service only a pack you own or are authorised to service, "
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
    op = adapter.read_mac_block(c["op"])
    sec, mode = core.decode_sec(op)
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
