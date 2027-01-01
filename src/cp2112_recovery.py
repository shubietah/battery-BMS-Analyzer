"""Read-only CP2112 recovery inspection; no OTP writes."""
from hw_adapters import CP2112Adapter, _vendor_hid

def inventory(hid):
    return [d for d in hid.enumerate(0, 0) if _vendor_hid(d)]

def feature(dev, rid, minimum):
    data = bytes(dev.get_feature_report(rid, 64))
    if len(data) < minimum or data[0] != rid:
        raise IOError("Invalid HID report 0x%02X" % rid)
    return data

def inspect(hid, path):
    dev = hid.device()
    try:
        dev.open_path(path)
        part = feature(dev, 5, 3)
        if part[1] != 12:
            raise IOError("Not a CP2112-compatible part")
        cfg = feature(dev, 6, 14)
        return {"part": part[1], "revision": part[2],
                "clock_hz": int.from_bytes(cfg[1:5], "big"),
                "configuration": cfg[:14].hex(" "),
                "otp_lock_raw": feature(dev, 0x20, 2).hex(" "),
                "usb_configuration_raw": feature(dev, 0x21, 2).hex(" ")}
    finally:
        dev.close()

def voltage_test(usb_id):
    adapter = CP2112Adapter(usb_id=usb_id)
    try:
        mv = adapter.read_word(0x09)
        return {"millivolts": mv, "raw": mv.to_bytes(2, "little").hex(" ")}
    finally:
        adapter.close()
