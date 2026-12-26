"""Individual operations on the existing documented service table; no new command table."""
import time
import bms_core as core
import bms_service as svc
import bms_adapters as adapters
from bms_gauges import gauge_for

def supported(kind, chip, adapter):
    if chip not in core.SVC or adapter is None or kind in ("usbiss", "mcp2221"):
        return False
    if isinstance(adapter, adapters.SimAdapter):
        return True
    c = core.SVC[chip]
    if c.get("transport") == "i2c_altmac":
        return kind in ("cp2112", "diy") and all(hasattr(adapter,x) for x in ("i2c_write_altmac","i2c_read"))
    if c.get("auth") == "hmac":
        return all(hasattr(adapter,x) for x in ("read_input_block","write_input_block"))
    return kind in ("cp2112","diy","ev2400")

def status(adapter, chip):
    c=core.SVC[chip]
    gauge=gauge_for(adapter,c)
    op=gauge.read_mac_block(c["op"])
    sec,mode=core.decode_sec(op,chip)
    return {"op":op,"sec":sec,"mode":mode,"pf":gauge.read_mac_block(c["pfstatus"]),
            "safety":gauge.read_mac_block(c["safety"])}

def individual(adapter, chip, action, keys=None, *, repair_confirmed=False, sleep=time.sleep):
    """Single operation; no automatic reset/retry or fallback after a failed write."""
    c=core.SVC[chip]
    before=status(adapter,chip)
    if action=="status":
        return before
    if before["sec"] == 0:
        raise ValueError("Unknown security mode; no action sent.")
    if action in ("pfclear","reset"):
        if not repair_confirmed or before["safety"]:
            raise ValueError("Confirm repaired, isolated pack and resolve active safety faults first.")
        if action=="pfclear" and not before["pf"]:
            return before
        if action=="pfclear" and before["sec"]!=1:
            raise ValueError("PF clear requires confirmed full access.")
        if action=="reset" and before["pf"]:
            raise ValueError("Active PF; reset alone is not a repair.")
    if action=="fullaccess" and before["sec"]==3:
        raise ValueError("Unseal first and verify access status.")
    if action=="unseal" and before["sec"] in (1,2):
        return before
    if action=="fullaccess" and before["sec"]==1:
        return before
    if action=="seal" and before["sec"]==3:
        return before
    if c.get("auth")=="hmac" and action in ("unseal","fullaccess"):
        key=(keys or {}).get("unseal_key" if action=="unseal" else "full_key")
        if not key or len(key)!=16:
            raise ValueError("Pack's exact 128-bit key required.")
        cmd=c["unseal_cmd" if action=="unseal" else "full_cmd"]
        def read():
            v=adapter.read_mac_block(c["op"])
            return v,core.decode_sec(v,chip)
        ok,_=svc.hmac_access(adapter,c,key,cmd,(1,2) if action=="unseal" else (1,),read,sleep,1,retry=False)
        if not ok:
            raise ValueError("Authentication not confirmed; no retry or reset sent.")
    elif action=="reset":
        # Same documented word, but allow settling before readback.
        gauge=gauge_for(adapter,c)
        words,_=core.plan_action(chip,action,keys)
        for word in words:
            gauge.write_mac_word(word)
        sleep(1)
    else:
        result=svc.run_action(adapter,chip,action,keys)
        if not result["confirmed"]:
            raise ValueError("Operation not confirmed. Read status before continuing.")
    after=status(adapter,chip)
    if after["sec"]==0 or (action=="pfclear" and after["pf"]):
        raise ValueError("Readback not confirmed. Stop and investigate.")
    return after
