"""Offline, searchable workshop documentation. No hardware commands are executed here."""
from collections import namedtuple
import re
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

import bms_profiles as profiles
import controller_catalog as catalog
import connection_catalog as connections
import bms_core as core
from usb_guide import GUIDE, WIRING

Topic = namedtuple("Topic", "section title body target")
ALL = "All topics"


def build_topics(service_chips, connector_help="", service_help="", dyson_notes="", manifest=None):
    """Use the same controller, transport and firmware catalogs as the working UI."""
    topics = []

    def add(section, title, body, target=""):
        topics.append(Topic(section, title, body.strip(), target))

    add("Getting started", "First battery reading", """
1. To learn the interface without hardware, turn on the simulated pack in Settings › Preferences. Simulator results are not physical measurements.
2. Identify the battery model, controller, board revision and communication protocol from the label, PCB markings or service manual. DeviceName and battery manufacturer are hints, not proof.
3. Choose the controller and adapter supported by that profile. Review Connection → Adapter & wiring and Connectors & pinouts. Confirm levels and connector orientation with the exact pack documentation.
4. Connect the verified interface; use Overview → Find battery or Read all. Dedicated workflows are shown in Diagnostics → BMS profiles. Do not scan unknown pins or connect pack power to the adapter.
5. Record voltage, current, temperature, capacity, cycles, SOC, SOH, cell readings and actual communication status. Unknown values stay unknown.
6. Inspect flags and save a diagnostic report before any authorized service. Disconnect before moving leads or changing the interface.
""", "summary_page")
    add("Getting started", "Reading the Overview", """
Voltage is the measured pack value. Current is signed; charging/discharging conventions depend on the device. SOC is charge remaining, not cell health. SOH is an estimate from reported full and design capacity in the same units; it does not prove safe operation. SBS capacity may be mAh or 10 mWh depending on BatteryMode. Cycle count is the gauge's reported value, not a reset recommendation.
Cell counts and spread must be consistent with the measured pack voltage. A vendor-specific register can contain unrelated data; unknown or implausible cell values are not a zero-volt cell.
Security and permanent failure (PF) are separate from SBS BatteryStatus. The app must identify the exact gauge and read the appropriate status before claiming a lock or PF state.
""", "summary_page")
    add("Getting started", "Troubleshooting: no response or stale data", """
Check the USB data cable, correct port, adapter selection, driver, ground reference, bus levels, and the verified SDA/SCL order. Close competing vendor software; use only the supported protocol. Check whether the pack is awake through its normal OEM operating procedure. A USB connection is not an SBS reply.
For a confirmed SBS pack, read the battery at its documented address. 0x0B is the standard 7-bit SBS address; some utilities display the shifted 0x16/0x17 address bytes. These are not different batteries.
Cancel an outstanding search, disconnect and reconnect through the app rather than repeatedly starting transfers. If some fields fail, save the partial data and the error. Try the verified block-capable DIY bridge for identity strings if the current adapter cannot return them.
No response does not prove that the gauge is locked. No automatic unseal, reset, pin switching or pack power is appropriate during discovery.
""", "selftest_page")
    add("Getting started", "Windows 7, Windows 10/11 and Linux", """
Use the matching official desktop release. On Windows 7 use the x86 legacy build and matching driver/runtime; newer programmer utilities may not support this OS. On Linux verify HID/serial permissions and use a release-compatible adapter. TI BQ80xRW is a Windows backend only here.
Adapter enumeration is not a hardware validation. Check the connection with a known-good pack. Never install a USB-serial driver for a USB-HID chip simply because both have similar names.
""", "driver_page")

    for group, names in profiles.GROUPS.items():
        for model in names:
            lines = ["Family: " + group, "Controller/profile: " + model,
                     "Recommended route: " + catalog.adapter(model), "", "Available connection options:"]
            for kind, label, mode in connections.options(model, "win32"):
                platforms = "Windows only" if kind == "ev2400" else "Windows / Linux (check drivers)"
                lines.extend(("- " + label + " [" + mode + "; " + platforms + "]",
                              "  " + connections.firmware(model, kind)))
            if model in profiles.NO_SBS:
                lines.extend(("", "Use the dedicated BMS profiles workflow. Generic SBS Read All is not this pack's protocol."))
            elif model in profiles.OFFLINE:
                lines.extend(("", "I²C-specific profile: use the documented service pre-check or offline decoder. Do not treat it as SBS at 0x0B."))
            else:
                lines.extend(("", "For confirmed SBS packs, use Overview → Read all, then inspect Diagnostics. Unavailable registers remain unknown."))
            if model in catalog.INDEX:
                lines.extend(("", catalog.status(model), catalog.details(model)))
            chip = service_chips.get(model)
            if chip in core.SVC:
                item = core.SVC[chip]
                refs = ", ".join(dict.fromkeys(re.findall(r"SLUU[A-Z0-9]+", item.get("doc", ""))))
                lines.extend(("", "Documented service route in the application: " + item["name"],
                              "Exact firmware, transport and pack authorization must be verified. Use only the existing guarded service screen after the physical fault has been repaired. No universal key or reset is implied.",
                              "Manufacturer references: " + (refs or "consult exact revision manual")))
            else:
                lines.extend(("", "No general unseal, reseal or PF-reset procedure is provided for this profile. Use the manufacturer's authorized service workflow where required."))
            add("Families · " + group, model, "\n".join(lines), "summary_page" if model not in (*profiles.NO_SBS, *profiles.OFFLINE) else "profile_frame")

    for name, (role, win, linux, use, source) in GUIDE.items():
        add("Adapters & drivers", name, "\n\n".join(("Role: " + role, "Windows: " + win, "Linux: " + linux,
             "Use: " + use, "Manufacturer reference: " + source,
             "A detected USB device does not establish protocol or pack compatibility.")), "driver_page")
    for title, body in (
        ("CP2102 / CH340 / FT232 — USB-UART",
         "Serial adapters are not SMBus interfaces. For the supported Dyson V11/V15 reader use verified 3.3 V logic, RX-only and the existing documented data-line fixture. For Daly or JBD confirm the precise UART protocol, signal level and board variant first. No universal connector order."),
        ("Isolated USB-RS485 — JBD, Daly, JK PB",
         "Use the documented board variant and isolated RS-485 interface. Match the port, protocol, baud and documented terminal polarity. JBD 03/04, Daly A5 and JK PB Modbus are distinct routes. A generic pack needs a verified register map or an imported measurement file. Do not treat any serial response as controller identification."),
        ("PICkit 3 / 4 — PIC ICSP",
         "External programmer for the verified Dyson PIC16LF1847 board workflow. Confirm the ICSP reference and target supply against the exact board. Preserve the original read and inspect it before any separate OEM-approved programming. PICkit is not an SBS adapter."),
        ("Atmel-ICE — SWD programmer",
         "External Microchip programmer for compatible ARM targets. Match the target MCU, probe connector, signal voltage and board documentation. The app does not turn an Arduino Uno into an Atmel-ICE. No universal battery firmware write route."),
        ("CMSIS-DAP / DAPLink — SWD programmer",
         "Use a probe which explicitly supports the exact SWD target and voltage reference. Generic clone firmware cannot be inferred from its enclosure or USB descriptor. Retain its working factory image; do not substitute arbitrary firmware. Consult the matching probe documentation."),
        ("Raspberry Pi Pico / Pico 2 — Debug Probe",
         "RP2040 and RP2350 have different board firmware images. Use the official Raspberry Pi Debug Probe project and the correct board variant. Use Settings → Hardware firmware → SWD programmers for the pinned Pico / Pico 2 Debug Probe downloads and image verification. Confirm target compatibility and use the board-specific documentation before connecting."),
        ("Simulator, CSV and internal laptop reader",
         "The simulator needs no hardware. CSV is an offline measurement workflow; it is not proof of live protocol support. The internal laptop battery reader uses OS information; it does not provide direct chip firmware or security access.")
    ):
        add("Adapters & drivers", title, body, "profile_frame")
    for name, (device, pack, signals, level, note) in WIRING.items():
        add("Pinouts & wiring", name, "\n".join((device + " → " + pack, "Electrical interface: " + level,
            "", "Signal paths (adapter → verified matching pack signal):",
            *("  " + signal for signal in signals), "", note,
            "These are adapter-side labels, not universal battery contact positions. Leave pack power and unknown pins disconnected. Confirm the pack's actual pinout independently.")), "wire_page")
    add("Pinouts & wiring", "Laptop and battery connector database", """
Use Connection → Connectors & pinouts to look up the exact part number, source and connector view. Compare pack revision, pin 1 and mating-side orientation with its service documentation; a mirrored drawing is not a new pinout. Use a verified ground reference and appropriate voltage levels. Do not connect an unknown power, thermistor or enable pin as data.
""" + ("\n\n" + connector_help if connector_help else ""), "laptop_page")
    add("Firmware & programmers", "Adapter firmware versus battery firmware", """
These are different: bridge firmware implements the USB adapter's protocol, while BMS firmware controls battery protection and measurement. Do not load one into the other.
Use Settings → Hardware firmware for supported programmable bridges. Disconnect the battery, verify the exact board, USB interface and firmware purpose, and use the manifest integrity check. Factory HID CP2112/MCP2221A devices and USB-ISS are not Arduino/ESP32 bridge boards.
Never flash unidentified clone silicon or use a random image merely to change a VID/PID. Programmer firmware installation is board-specific.
Use Firmware → Firmware library for battery files and their model, target, provenance and checksum. A file in the library is not permission or proof that the pack can be safely programmed.
""", "hwfw_page")
    for board, item in sorted((manifest or {}).get("boards", {}).items()):
        add("Firmware & programmers", "Bundled bridge: " + board, "\n".join((
            "Board manifest entry: " + board, "Version: " + str(item.get("version", "unknown")),
            "File: " + str(item.get("file", "unknown")), "Programmer: " + str(item.get("tool", "unknown")),
            "SHA-256: " + str(item.get("sha256", "not listed")), "",
            "Match the board and bootloader to the manifest before use. Use the existing firmware page to verify its image. Disconnect battery and bench connections before adapter programming.")), "hwfw_page")
    add("Firmware & programmers", "Dyson PIC, UART and SWD", """
V6/V7/V8: exact PIC16LF1847 + ISL94208 boards use the external PICkit file workflow. A stock EEPROM layout may be unknown; a read is not proof that it is safe to modify.
V11/V15: the supported UART reader is listen-only, with a 3.3 V interface and TX disconnected. Do not transmit the vacuum handshake.
V10/V11/V15 firmware: confirm the SAMD20 revision and exact PCB documentation. An SWD programmer is not an SMBus or UART adapter. Atmel-ICE, CMSIS-DAP/DAPLink and Pico Debug Probe are distinct programmer workflows; use the original project and probe documentation for the correct model. A stock Arduino Uno is not an SWD programmer. Do not erase or write on the basis of the vacuum model alone; code protection may prevent a backup.
Open the Dyson profile → Firmware for upstream V10, V11/V15 and distinct V12 toggle references, verified download/import where a digest is available, and board-specific setup. The V10 file without an independent digest is reference-only. V12 requires ATSAMD20E15, BQ7693003 at 0x08 and 7S; live V12 telemetry and hardware compatibility remain unverified. Extract private ZIP/RAR/7z files locally; only import the matching image. For Pico or CMSIS-DAP, open SWD programmers from Hardware firmware or the Dyson firmware window. No firmware write is started by this Help page.
""" + ("\n\n" + dyson_notes if dyson_notes else ""), "fw_library")
    add("Firmware & programmers", "EEPROM, data flash and recovery", """
Use Firmware → EEPROM & recover or Data flash files only for the verified chip and file format. Preserve an unmodified backup and record chip marking, board version, read length and checksum. Repeat a read and compare before interpreting the content.
For an external memory fixture, confirm voltage, address, package and isolation against the chip datasheet. A raw file is not necessarily a complete image; EEPROM, flash and data flash are not interchangeable. Unknown or protected contents must remain unknown.
Do not flash a donor image if its calibration, chemistry, cell count or safety configuration cannot be verified. Use the manufacturer's authorized recovery process and verify any repair independently.
""", "eeprom_page")
    add("Service & safety", "Unseal, full access and reseal", """
Sealed is a gauge access state; Unsealed and Full access grant different permissions on supported controllers. Security encoding varies by chip and firmware. SBS BatteryStatus alone cannot establish this state.
Use Battery service → Lock & keys for documented compatible controller/transport combinations only, with the pack owner's authorization and OEM-supplied credentials as required. Check the exact profile and current security state first. The technician's own keys remain local; do not guess, brute-force or reuse unrelated packs' keys.
Use the existing verified read-back to confirm any authorized access-state transition and reseal where the OEM requires it. If a transition or read-back fails, stop; do not repeat arbitrary commands. A sealed gauge may still have a fault. A successful unseal does not clear faults or make a battery safe.
""", "service_page")
    add("Service & safety", "PF, safety flags, cycle count and reset", """
Permanent failure, active safety alarms, FET inhibition, cycle count and a device restart are different. A restart is not proof of recovery; neither a reset nor reseal repairs defective cells, a fuse or protection circuitry.
Record the original flags, cell readings and temperature. Quarantine a swollen, damaged, overheating or electrically unsafe pack. Resolve the root cause through the manufacturer's procedure before any authorized service. Only supported exact-match profiles expose guarded service; reference-only profiles are not executable.
Never suppress protections, falsify history or return a pack to use solely because a flag disappears. Verify the repaired pack's protections and operating condition independently before reuse.
""", "reset_page")
    add("Service & safety", "Existing controller service notes", service_help or "Consult the documented controller profile and OEM manual.", "service_page")
    add("Bench & reports", "Charge, discharge, logging and calibration", """
Use Bench testing only with a suitable rated, isolated fixture, current limiting and independent protection. Confirm pack chemistry, nominal cell count, manufacturer's limits and temperature monitoring before connecting powered equipment. Do not charge a suspect or damaged pack or override its charge protection.
The monitor can record battery telemetry; a power supply or electronic load needs the verified adapter, configuration and interlocks. Calibration is not a substitute for protection or cell replacement. Start with a simulator and follow the equipment manual.
Save before/after reports, raw measurements and the actual configuration. Mark missing fields as unknown. A report is not a safety certification.
""", "monitor_page")
    return topics


def filter_topics(topics, section=ALL, query=""):
    words = query.casefold().split()
    return [t for t in topics if (section == ALL or t.section == section)
            and all(word in (t.section + " " + t.title + " " + t.body).casefold() for word in words)]


class WorkshopHelp(ttk.Frame):
    """Self-contained read-only help browser, using native Tk widgets for legacy Windows."""
    def __init__(self, parent, app, topics):
        super().__init__(parent, padding=6)
        self.app, self.topics = app, topics
        self.matches = []
        self.query = tk.StringVar(master=self)
        self.section = tk.StringVar(master=self, value=ALL)
        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x", pady=(0, 5))
        ttk.Label(toolbar, text="Workshop guide", style="Heading.TLabel").pack(side="left")
        ttk.Button(toolbar, text="Clear", command=self.clear).pack(side="right")
        filters = ttk.Frame(self)
        filters.pack(fill="x", pady=(0, 5))
        sections = [ALL] + list(dict.fromkeys(t.section for t in topics))
        ttk.Combobox(filters, textvariable=self.section, values=sections, state="readonly", width=22).pack(side="left")
        ttk.Label(filters, text="Search:").pack(side="left", padx=(6, 2))
        ttk.Entry(filters, textvariable=self.query, width=12).pack(side="left", fill="x", expand=True)
        self.count = ttk.Label(self)
        self.count.pack(anchor="w")
        body = ttk.Panedwindow(self, orient="horizontal")
        body.pack(fill="both", expand=True)
        left, right = ttk.Frame(body), ttk.Frame(body)
        body.add(left, weight=1)
        body.add(right, weight=3)
        scroll = ttk.Scrollbar(left, orient="vertical")
        scroll.pack(side="right", fill="y")
        self.listbox = tk.Listbox(left, width=23, height=10, exportselection=False,
                                  yscrollcommand=scroll.set, activestyle="none")
        self.listbox.pack(fill="both", expand=True)
        scroll.config(command=self.listbox.yview)
        self.listbox.bind("<<ListboxSelect>>", self.show_topic)
        self.text = ScrolledText(right, width=35, height=10, wrap="word", padx=7, pady=5)
        self.text.pack(fill="both", expand=True)
        self.text.tag_configure("title", font=("TkDefaultFont", 12, "bold"), foreground="#006c67")
        self.text.tag_configure("section", foreground="#526478")
        self.open_button = ttk.Button(right, text="Open related screen", command=self.open_related, state="disabled")
        self.open_button.pack(anchor="e", pady=3)
        self.query.trace_add("write", self.refresh)
        self.section.trace_add("write", self.refresh)
        self.refresh()

    def clear(self):
        self.section.set(ALL)
        self.query.set("")

    def refresh(self, *_):
        self.matches = filter_topics(self.topics, self.section.get(), self.query.get())
        self.listbox.delete(0, "end")
        for topic in self.matches:
            self.listbox.insert("end", topic.title)
        self.count.config(text=f"{len(self.matches)} topics")
        if self.matches:
            self.listbox.selection_set(0)
        self.show_topic()

    def current(self):
        selection = self.listbox.curselection()
        return self.matches[selection[0]] if selection else None

    def show_topic(self, _event=None):
        topic = self.current()
        self.text.config(state="normal")
        self.text.delete("1.0", "end")
        if topic:
            self.text.insert("end", topic.section + "\n", "section")
            self.text.insert("end", topic.title + "\n\n", "title")
            self.text.insert("end", topic.body)
        else:
            self.text.insert("end", "No matching topics. Try another model, adapter or keyword.")
        self.text.config(state="disabled")
        target = getattr(self.app, topic.target, None) if topic and topic.target else None
        self.open_button.config(state="normal" if isinstance(target, tk.Widget) else "disabled")

    def open_related(self):
        topic = self.current()
        target = getattr(self.app, topic.target, None) if topic and topic.target else None
        if isinstance(target, tk.Widget):
            self.app.go(target)  # Navigation only, never executes a device operation.
