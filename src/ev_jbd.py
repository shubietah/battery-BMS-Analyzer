"""JBD smart-BMS Protocol V4 *read-only* command 03 basic-info decoder.

Based on General Protocol V4 pp. 2-3 (physical UART/RS485 variant only).
No protocol auto-probing, writes, or implicit hardware identity.
"""
import struct

REQUEST_BASIC = bytes.fromhex("DD A5 03 00 FF FD 77")
PROTECTION_BITS = (
    "cell overvoltage", "cell undervoltage", "pack overvoltage",
    "pack undervoltage", "charging overtemperature", "charging undertemperature",
    "discharging overtemperature", "discharging undertemperature",
    "charging overcurrent", "discharging overcurrent", "short circuit",
    "front-end monitor error", "MOS software lock",
)


def frame(command, payload):
    """Construct a synthetic response frame for fixtures, not a write command."""
    if command not in (3, 4) or len(payload) > 255:
        raise ValueError("Unsupported response")
    header = bytes([command, 0, len(payload)])
    checksum = (-sum(header[1:]+payload)) & 0xffff
    return bytes([0xdd]) + header + payload + struct.pack(">H", checksum) + bytes([0x77])


def decode_basic(raw):
    """Return observed telemetry; none of these fields constitutes OEM pack identity."""
    if (len(raw) < 7 or raw[:3] != bytes([0xdd, 3, 0])
            or raw[-1] != 0x77 or len(raw) != raw[3]+7
            or raw[-3:-1] != struct.pack(">H", (-sum(raw[2:-3])) & 0xffff)):
        raise ValueError("JBD 03 status, frame length or checksum mismatch")
    payload = raw[4:-3]
    if len(payload) < 23:
        raise ValueError("JBD 03 basic info truncated")
    words = struct.unpack_from(">9H", payload)
    version, soc, mos, group_count, sensor_count = payload[18:23]
    if sensor_count > 16 or len(payload) != 23+2*sensor_count or not 1 <= group_count <= 125:
        raise ValueError("Unexpected JBD 03 group/sensor count")
    kelvin10 = struct.unpack_from(">"+str(sensor_count)+"H", payload, 23) if sensor_count else ()
    if any(not 1500 <= v <= 4500 for v in kelvin10) or soc > 100:
        raise ValueError("JBD 03 sentinel, temperature or SOC out of range")
    current_raw = words[1]
    current_signed = current_raw-65536 if current_raw & 0x8000 else current_raw
    protection = words[8]
    return {
        "pack_voltage_v": words[0]*0.01,
        "current_a": current_signed*0.01,
        "remaining_capacity_ah": words[2]*0.01,
        "nominal_capacity_ah": words[3]*0.01,
        "cycle_count": words[4],
        "balance_bits": words[6] | (words[7]<<16),
        "protection_bits": protection,
        "protection_flags": tuple(PROTECTION_BITS[i] for i in range(len(PROTECTION_BITS))
                                  if protection & (1<<i)),
        "unknown_protection_bits": protection & ~((1<<len(PROTECTION_BITS))-1),
        "version_raw": version,
        "soc_pct": soc,
        "mos_status_raw": mos,
        "group_count": group_count,
        "temps_c": tuple((t-2731)/10 for t in kelvin10),
        "raw_hex": raw.hex()
    }
