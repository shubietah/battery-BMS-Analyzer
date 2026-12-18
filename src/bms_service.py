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
    """Run ONE documented action and CONFIRM it by reading the security mode back — never assume success.
    Returns a result dict with the words written (all to MAC 0x00), the read-back mode, and a log."""
    words, labels = core.plan_action(chip, action, keys)   # raises ValueError if keys/action invalid
    c = core.SVC[chip]
    log = []
    before_pf = None
    if action in ("pfclear", "service"):
        before_pf = adapter.read_mac_block(c["pfstatus"])
        log.append("Before: PFStatus 0x%04X" % before_pf)
    for lab, w in zip(labels, words):            # back-to-back, no reads between key words (4 s window)
        adapter.write_mac_word(w)
        log.append("%s: wrote 0x%04X to MAC 0x00 (low byte first)" % (lab, w))
    op = adapter.read_mac_block(c["op"])
    sec, mode = core.decode_sec(op)
    confirmed = core.action_confirmed(action, sec)
    log.append("OperationStatus 0x%04X -> %s (SEC=%d)." % (op, mode, sec))
    result = {"chip": chip, "action": action, "words": ["0x%04X" % w for w in words],
              "sec": sec, "mode": mode, "op": op, "source": c["doc"], "log": log}
    if action in ("pfclear", "service"):
        after_pf = adapter.read_mac_block(c["pfstatus"])
        log.append("After: PFStatus 0x%04X" % after_pf)
        result["pf_before"], result["pf_after"] = before_pf, after_pf
        # chemical fuse (PFStatus bit 10) cannot be cleared in software
        result["fuse_blown"] = bool(after_pf & (1 << 10))
        result["confirmed"] = (confirmed if confirmed is not None else (after_pf != before_pf)) and not result["fuse_blown"]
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
    "Unseal / seal / full-access / reset / PF-clear are for a pack you own or are authorised to service, "
    "typically after replacing its cells. This tool ships with NO keys: the only default keys are the chip "
    "maker's published factory defaults for the TI bq40z50 family. For any other pack you must enter the "
    "pack's own key. All command values come from the maker's public documentation; none are guessed, and "
    "none are taken from any cracked tool.\n\n"
    "Writes go only to ManufacturerAccess. Clearing a protection flag is NOT proof the pack is safe, and a "
    "blown chemical fuse cannot be restored in software. Charge/discharge support only MONITORS and LOGS; it "
    "never forces current and never overrides a protection. Always hardware-test a serviced pack before use."
)
