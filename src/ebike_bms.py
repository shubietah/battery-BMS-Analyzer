"""E-bike smart-BMS support matrix and deterministic offline training sample.

Only JBD, Daly and JK PB read-only protocol paths are implemented in this app.
No firmware, configuration, balancing, unlock or protection-clear commands are exposed.
"""
from dataclasses import dataclass
import ev_links as links
import pack_status

@dataclass(frozen=True)
class Family:
    name: str
    protocol: str
    interface: str
    capabilities: str
    state: str
    limitations: str

FAMILIES = (
    Family("JBD / Xiaoxiang", links.JBD, "USB-UART TTL; RS-485 only on verified matching variants",
           "Pack voltage/current, SOC, temperatures, protection flags and cell-group voltages",
           "Decoder implemented • protocol fixtures tested • hardware validation pending",
           "Confirm protocol generation, baud rate, connector and group count. BLE app protocol is not implemented."),
    Family("Daly Smart BMS", links.DALY, "Isolated UART TTL or RS-485 on a verified host-40 variant",
           "Pack voltage/current, SOC, temperatures, protection flags and cell-group voltages",
           "Host-40 decoder implemented • protocol fixtures tested • hardware validation pending",
           "Targets host 0x40 / command 0x95. Other Daly generations may differ."),
    Family("JK PB", pack_status.JK, "Isolated RS-485 / Modbus RTU",
           "Cell voltages, pack voltage/current, temperatures, SOC, status flags and balancing telemetry",
           "PB Modbus decoder implemented • protocol fixtures tested • hardware validation pending",
           "JK PB register map only. Other JK variants and firmware generations may differ."),
    Family("ANT BMS", "Not implemented", "Vendor-specific UART / RS-485 / BLE",
           "No native live decoder; import vendor CSV or captured logs in Protocol Studio",
           "Not implemented • reference / import only", "Do not select JBD, Daly or JK protocol for an ANT controller."),
    Family("Seplos", "Not implemented", "Vendor-specific RS-485 / CAN / BLE",
           "No native live decoder; import vendor exports or validated captures",
           "Not implemented • reference / import only", "CAN identifiers and register maps require confirmed model and firmware."),
    Family("PACE", "Not implemented", "Vendor-specific RS-485 / CAN",
           "No native live decoder; import vendor exports or validated captures",
           "Not implemented • reference / import only", "No generic PACE frame map is assumed."),
    Family("Generic / OEM e-bike BMS", "Unknown until identified", "UART / RS-485 / CAN / BLE / SMBus vary by board",
           "CSV and offline protocol capture analysis only", "Protocol discovery required",
           "Connector shape and wire colour do not identify electrical level or protocol."),
)

def support_report():
    lines = [
        "E-BIKE BMS SUPPORT • APPLICATION CAPABILITY MATRIX",
        "Read-only telemetry only. No unlock, reset, configuration, balancing, firmware write or protection-clear actions.",
        "Physical validation status: PENDING — no user e-bike BMS hardware is available for bench testing.", "",
    ]
    for item in FAMILIES:
        lines.extend((item.name, "  Protocol: " + item.protocol, "  Interface: " + item.interface,
                      "  Available: " + item.capabilities, "  Status: " + item.state,
                      "  Limits: " + item.limitations, ""))
    lines.extend(("Adapter guidance:",
        "  UART: isolated USB-UART at verified logic level; leave pack power/VCC disconnected.",
        "  RS-485: isolated USB-RS485 with A/B polarity verified from the exact BMS manual.",
        "  CAN: isolated CAN interface plus confirmed bitrate and message database; no generic CAN polling.",
        "  BLE: not implemented as a native transport in this release.", "",
        "A valid checksum or plausible voltage does not prove pack identity, cell order, safety or compatibility."))
    return "\n".join(lines)

def demo_sample():
    """Synthetic 13S sample for UI and report testing; never sourced from a battery."""
    cells = tuple(3680 + ((i * 7) % 19) - 9 for i in range(13))
    return pack_status.Sample(cells=cells, voltage=sum(cells) / 1000.0, amps=2.4, soc=72.0,
        temps=(26.5, 27.0), mask=0, labels=pack_status.JBD_FLAGS,
        detail="SYNTHETIC TRAINING DATA • 13S e-bike example • no physical BMS connected")

def demo_report():
    return ("SYNTHETIC DEMO — NOT A REAL BATTERY READING\n"
            "Pack: training-only 13S lithium-ion example\n"
            "Protocol: none • Adapter: none • Hardware: not connected\n\n"
            + demo_sample().describe()
            + "\n\nUse this sample to inspect the UI only. It cannot be saved as a hardware baseline, "
              "used to assess a real pack, or used to authorize charging or service.")
