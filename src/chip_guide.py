"""Single, offline list of published adapter and service capabilities. No user files or I/O to hardware."""
import re
from functools import lru_cache
import bms_core as core
import bms_profiles as p
import controller_catalog as cat
import eeprom_reader as ee

REPO = 'https://github.com/shubietah/battery-BMS-Analyzer/blob/main/'
HARDWARE = REPO+'docs/HARDWARE.md'
PROFILE = REPO+'docs/PROFILES.md'
TI = 'https://www.ti.com/tool/BQSTUDIO'
EV = REPO+'docs/EV-Workshop/INTERFACES.md'
CP = 'https://www.silabs.com/interface/usb-bridges/classic/device.cp2112'
FIELDS = ('Support','Adapter','Firmware & software','Interface & wiring','What to check','Reset & recovery','Where to start')
NOTICE = ('Desktop capabilities • confirm the pack, board revision, voltage and connector documentation first. '
          'Stop on damage, swelling or overheating. This guide sends no commands. A cleared flag cannot establish pack safety.')
BRIDGE = ('CP2112 uses its factory firmware. For DIY select Adapter firmware → SMBus bridge v4 with the pack disconnected. '
          'Use the exact Uno or ESP32-C3 image. ArduinoOBI is a separate firmware.')
SMBUS = ('Confirmed SBS at 0x0B only. Match SMBC/SCL, SMBD/SDA and signal reference to the pack manual. '
         'Check logic levels and pull-ups. Never connect pack power to adapter logic. Use one bus master.')
SERVICE = ('Desktop cell replacement workflow with authorization and independent post-service verification. '
           'Confirm the exact firmware, repair the underlying fault and preserve the original status. No automatic reset from this guide.')
SBS_READ = 'Read BatteryStatus, voltage, temperature and cycle count where exposed. Use Uno v4 for variable-length DeviceName.'
NO_RESET = 'No implemented hardware reset for this profile. Retain the original readings for OEM service.'
EXTRA_SERVICE = {'BQ40Z60':'bq40z60', 'BQ78Z100':'bq78z100', 'Other TI BQ40Z50 family • technician key':'tibqcustom'}
SERVICE_IDS = {p.DEFAULT:'bq40z50','BQ4050':'bq4050','BQ40Z80':'bq40z80','BQ78350-R1':'bq78350',
               'BQ30Z554-R1':'bq30z554','BQ28Z610':'bq28z610',**EXTRA_SERVICE}


def row(group,name,support,adapter,firmware,wiring,checks,reset,steps,links):
    return dict(group=group,name=name,**dict(zip(FIELDS,(support,adapter,firmware,wiring,checks,reset,steps))),
                sources=list(dict.fromkeys(links)))


def ti_url(doc):
    kind='er' if doc in ('SLUU264A','SLUU265A','SLUU313A','SLUU276') else 'ug'
    return 'https://www.ti.com/lit/'+kind+'/'+doc.lower()+'/'+doc.lower()+'.pdf'


def xgt(group,name,r):
    project='https://github.com/Belik1982/esp32-makita-xgt-bms-reader'
    return row(group,name,'External project • no native XGT driver',
        'ESP32-S3 Super Mini with a dedicated XGT interface. CP2112, the Uno LXT fixture and our ESP32-C3 bridge are incompatible with this project.',
        'Community Arduino framework project built with PlatformIO. Uses its own Wi-Fi dashboard and WebSocket feed. No XGT image is bundled.',
        'Single-wire half-duplex TR. Use a protected interface designed for the exact board. Never connect pack terminals directly to GPIO.',
        r['model']+'. '+r['diagnosis']+' The external project reports pack and cell voltages, cycles, temperatures, charge and capacity.',
        'The independent project reports a lockout reset. This app only provides offline rehearsal. Board compatibility and reset behavior remain unverified.',
        'Power tools → Makita XGT → Reset → Workshop & log. Check the external hardware documentation before considering a fixture.',
        r['sources']+[project,project+'/blob/HEAD/docs/HARDWARE.md',project+'/blob/HEAD/docs/PROTOCOL.md']+r['research'])


def entry(group,name):
    r=cat.INDEX.get(name)
    where='Controller → '+group+' → '+name
    if name==cat.LAPTOP:
        return row(group,name,'Local system telemetry','No external hardware','Windows PowerShell CIM/WMI or Linux power_supply drivers.',
            'Leave the battery installed. Availability depends on the operating system and laptop firmware.',
            'Refresh charge, capacity health, voltage, cycles and the OS interface. Windows shows a device identifier and Linux reports driver information when available. An embedded controller may manage SMBus internally. An OS path alone cannot confirm direct bus access. Save readings as JSON. Firmware check displays external power and model lookup for Lenovo, HP, Dell, ASUS and Acer.',
            'No cell-level access, firmware extraction or protection reset via this reader.','Laptop battery → Refresh → Firmware check or Save readings.',
            [REPO+'docs/PROTOCOL_STUDIO.md','https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-battery','https://docs.kernel.org/power/power_supply_class.html','https://uefi.org/specs/ACPI/6.6/10_Power_Source_and_Power_Meter_Devices.html'])
    if name==p.MAKITA:
        return row(group,name,'OBI reader and conditional service',cat.adapter(name),
            'Use the bundled Uno ArduinoOBI image. It replaces the SMBus bridge. Select the correct target in Adapter firmware.',
            'LXT fixture and OBI single-wire protocol via a 9600 baud serial port. Check fixture revision and electrical levels. Excludes XGT.',
            'Check model, reported errors, cell readings and estimated charge count. Compare against the physical label.',
            'Existing LXT error-clear workflow requires the supported pack and technician confirmation. F0513 remains read-only.',
            where+' → BMS profiles → Ports → Read LXT. Disconnect the top SBS adapter first.',
            [PROFILE,'https://github.com/mnh-jansson/open-battery-information','https://github.com/OpenBatteryInformation/openbatteryinformation.github.io/tree/v1.1.0/firmware'])
    if name==cat.DYSON:
        return row(group,name,'External read and desktop file service',cat.adapter(name),
            'Use the programmer software with the stock PIC16LF1847 and ISL94208 board. No Uno SMBus or CP2112 firmware.',
            'Board-specific ICSP. Check orientation against the hardware guide. Do not erase program memory.',
            'Verify exact MCU, board and stock firmware. Preserve independent matching EEPROM reads and check the file signature.',
            'Conditional EEPROM file preparation for matching V6/V7/V8 boards. External programmer and read-back required. Never apply to later generations.',
            where+' → PICkit file service → Cell replacement.',[HARDWARE,'https://github.com/kumdzio/PIC16LF1847arduino-programmer'])
    if name==cat.DYSON_LINE:
        return row(group,name,'Live read • listen-only data line',cat.adapter(name),
            'No adapter firmware. Any 3.3 V USB-serial adapter at 115200 8N1; the app never transmits.',
            'Pack data pin through 1 kΩ to adapter RX, pack negative to GND, adapter TX left unconnected. V11 and V15 only.',
            'Pack data reply 0xC1 with CRC-32: charge, runtime, charger present and trigger. Pull the trigger or dock the vacuum while reading.',
            'No reset over the data line. The read stops at the first valid reply.',
            where+' → Device / port → Read Dyson.',[REPO+'docs/DYSON.md','https://github.com/vladislav1983/V11_Dyson_BMS'])
    if name=='Dyson V12 Detect Slim':
        return row(group,name,'Firmware reference • no native V12 hardware read', 'External SWD probe only; no connection from this profile.',
            'Separate GPL-3 v1.0.1 toggle-trigger HEX with publisher SHA-256. Not the V11/V15 momentary build.',
            'Confirm ATSAMD20E15, BQ7693003 at I²C 0x08 and 7S. The V11 PCB photograph is not a V12 pinout.',
            'Match exact PCB, MCU, chemistry and configuration. Exclude LPC804, V10 and motor-controller boards. Record LCD warnings and check filter/air path; compare runtime in the same mode and cleaner head.',
            'No V12 reset or automatic programming. Experimental replacement, not OEM recovery; hardware validation pending.',
            where+' → BMS profiles → Firmware → Upstream releases.',
            [REPO+'docs/DYSON.md','https://github.com/vladislav1983/V11_Dyson_BMS/releases/tag/v1.0.1']+r['sources'])
    if name=='Makita XGT':
        return xgt(group,name,r)
    if group in ('Power tools','Dyson'):
        return row(group,name,'Manual checks • external evidence only' if r['research'] else 'Manual checks',cat.adapter(name),
            'No pack communication firmware in this release. Confirm the model and PCB revision before using any external tool.',
            r['connection']+' No verified signal terminal map in the app.',r['model']+'. '+r['diagnosis'],
            r['reset']+' No hardware reset in this app.',where+' → Reset → Workshop & log → Log test.',
            r['sources']+r['research'])
    if name==p.CUSTOM:
        return row(group,name,'Offline analysis','No adapter','UTF-8 CSV export from an external instrument.',
            'No connection. Use cell,mV as the header and consecutive group numbers from 1.',
            'Check group count, millivolts, extremes and spread against a second capture.',NO_RESET,
            where+' → BMS profiles → Import CSV.',[PROFILE])
    if name in cat.SMART:
        live=name in cat.DIRECT
        msg={'JBD / Xiaoxiang':'JBD 03 status and 04 cell voltages. Check cycles, temperatures, remaining capacity, MOS and alarm fields.',
             'Daly':'Daly A5 host 40. Compare group count, SOC, temperature extrema and alarm levels. Other host variants may fail.',
             'JK PB':'JK PB Modbus. Match unit 1–15 and 2–32 groups. Compare voltages, temperature, balance state and alarms.',
             'Generic BMS':'Use FC04 only with a verified input register map, unit and zero-based offset. One unsigned mV reading per register. Otherwise import CSV.'}
        src={'JBD / Xiaoxiang':'https://wiki.jmehan.com/download/attachments/59114595/JBD%20Protocol%20English%20version.pdf',
             'Daly':'https://github.com/dreadnought/python-daly-bms','JK PB':'https://github.com/syssi/esphome-jk-bms/blob/main/esp32-jk-pb-modbus-example.yaml'}
        serial=live or name=='Generic BMS'
        return row(group,name,'Experimental read-only' if live else 'Snapshot or CSV' if serial else 'Vendor export only',
            cat.adapter(name),'Use the OS serial driver or a compatible transparent TCP bridge. No Uno SMBus firmware.' if serial else 'Convert the vendor export to the Workshop CSV schema first.',
            'Use an isolated transceiver for the documented port. TTL UART, RS-232 and RS-485 are electrically different. Confirm baud and channel count.' if serial else 'Offline only. Preserve module and group IDs and the original vendor file.',
            msg.get(name,'Check pack identity, group order, rest and load voltage, temperature, SOC and current step.'),NO_RESET,
            where+' → Smart BMS setup → 01 → '+('confirm interface → 03 Live data.' if live else 'Import CSV or confirmed FC04 snapshot.' if serial else 'Import CSV.'),
            [EV,src.get(name,REPO+'docs/CONTROLLER_EVIDENCE.md')])
    if name in p.EXTRA:
        return row(group,name,'Reference only',cat.adapter(name),'Check the manufacturer tool and device definition for the exact revision.',
            'Confirm the configured interface with the board maker. Do not assume an SBS address or reuse another revision.',
            r['diagnosis']+' '+r['model'],NO_RESET,where+' → Reset → Show evidence.',r['sources']+[TI])
    chip=SERVICE_IDS.get(name)
    docs=[]
    if chip:
        docs+=re.findall(r'SLUU[A-Z0-9]+',core.SVC[chip]['doc'])
    if name in p.PFS:
        docs.append(p.PROFILES[name].split()[0])
    links=[ti_url(d) for d in docs]+(r['sources'] if r else [])+[PROFILE,HARDWARE,CP]
    steps=where+' → BMS profiles → Read profile.'
    if name in EXTRA_SERVICE and name not in p.CHOICES:
        steps='Controller → BQ40Z50 family → Cell replacement → Exact TI gauge → '+core.SVC[chip]['name']+'. Confirm chip before service.'
    if name in ('BQ28Z610','BQ78Z100'):
        return row(group,name,'I²C service • exact variant only','CP2112 or Uno with SMBus bridge v4',BRIDGE,
            'I²C at 0x55, AltManufacturerAccess. Confirm SDA, SCL, reference and logic levels from the OEM schematic. Separate from SBS at 0x0B.',
            'Match device and firmware independently. Use the offline hex decoder for BQ28Z610 only. This service requires the pack credentials.',
            SERVICE,steps if name in EXTRA_SERVICE and name not in p.CHOICES else where+' → Reset or Cell replacement for service.',links)
    checks=SBS_READ
    reset=NO_RESET
    adapter='CP2112 for word reads and experimental SBS identity strings, or Uno / ESP32-C3 with SMBus bridge v4 for words and blocks.'
    status='Basic SBS • only on confirmed compatible packs'
    if name==p.DEFAULT:
        checks='Confirm revision independently. R4 diagnostics decode safety, permanent failure and operation status. Do not assume R4 bit definitions on other revisions.'
        steps=where+' → Reset → Read R4 faults for confirmed R4 only.'
    if name in p.BLOCK:
        checks='Read fixed manufacturer status blocks. Compare safety, permanent failure and security state before and after authorized service.'
    if name in p.LEGACY:
        status='Legacy diagnostics'
        checks='Read three 16-bit status words. Decode primary PF with the exact profile. Safety status is raw. Verify firmware before interpreting flags.'
    if name in p.DIRECT:
        adapter='Uno or ESP32-C3 with SMBus bridge v4. CP2112 does not implement direct variable block reads here.'
        checks='Check direct four-byte status blocks if accessible. The service path requires a technician-supplied authentication key.'
    if r:
        checks+=' '+r['model']+'.'
    if chip:
        status='Desktop service • exact firmware required'
        reset=SERVICE
        if name in p.CHOICES:
            steps+=' Use Reset or Cell replacement for supported service.'
    if name in EXTRA_SERVICE:
        checks='Verify the exact firmware independently. Use the wizard pre-checks and compare the resulting fault and protection states.'
    return row(group,name,status,adapter,BRIDGE,SMBUS,checks,reset,steps,links)


@lru_cache(maxsize=1)
def guide():
    rows=[entry(group,name) for group,names in p.GROUPS.items() for name in names]
    rows.extend(entry('Additional TI service',name) for name in EXTRA_SERVICE if name not in p.CHOICES)
    for name,size in ee.ALL.items():
        direct=name in ee.SIZES
        rows.append(row('EEPROM',name,'Isolated memory' if direct else 'External BIN only',
            'CP2112 with the pack adapter disconnected' if direct else 'External programmer with explicit support for the device and organization',
            'CP2112 factory firmware and USB HID driver.' if direct else 'Use the programmer vendor software. Import the original byte order.',
            'Isolated I²C EEPROM only. Match supply, base address and memory layout to the exact data sheet.' if direct else 'Confirm package, voltage and word organization against the part data sheet. No direct wiring through this app.',
            f'Expected image size {size} bytes. Compare at least two independent reads, check for uniform data and keep the original hash.',
            'Isolated chip programming requires a verified backup and explicit confirmation. No BMS fault clear.' if direct else 'File inspection only. No programming or BMS reset.',
            'Files → EEPROM & recover → EEPROM → '+name+(' → Read twice.' if direct else ' → Open BIN.'),[PROFILE,REPO+'src/eeprom_reader.py']))
    known={re.sub('[^A-Z0-9]','',r['name'].upper()) for r in rows}
    known.add('BQ40Z50')
    for group,names in core.CLONE_COMPAT.items():
        for name in names:
            if re.sub('[^A-Z0-9]','',name.upper()) in known:
                continue
            rows.append(row('Vendor list • '+group,name,'Unverified adapter listing',
                'No verified app adapter. The name appears in an EV2400-style clone vendor list.',
                'No bundled firmware or driver profile for this exact listing.',
                'Confirm the exact manufacturer part and board interface. No connector assignment can be inferred from the vendor list.',
                'Check the part suffix, package and firmware against manufacturer documentation. No diagnostic coverage is implied.',
                'No reset provided by this listing.','Reference → Chips. Use only the exact supported profile if separately confirmed.',
                [HARDWARE,REPO+'src/bms_core.py']))
    rows.extend(adapter_entries())
    return rows


def adapter_entries():
    def device(*args):
        return row('Adapters',*args)
    return [
        device('USB-UART • TTL','Serial transport • confirmed UART ports only',
            'Use an isolated USB-UART interface with documented logic levels. CP2102N is a USB serial chip. CP2112 is an SMBus bridge.',
            'Install the vendor virtual COM driver if needed. No Uno firmware. Check Device Manager → Ports on Windows or the serial device and permissions on Linux.',
            'Match the board manual and isolation requirements. For confirmed two-line UART, TX goes to RX and RX to TX with the specified signal reference. Leave VCC disconnected. Never substitute RS-232, RS-485, SMBus or the XGT TR line.',
            'Open the port list before and after plugging in USB. Select the new COM or tty device. Set the documented baud rate and group count. The serial reader uses 8N1. On timeout check port ownership, levels, protocol and wiring.',
            'Read only. A COM port does not identify the controller. No generic UART reset.',
            'EV BMS Analyzer → 01 → USB-UART (TTL) → Port / host. Choose the confirmed JBD or Daly protocol for live data on page 03. Workshop CSV requires a streaming gateway.',
            [EV,'https://www.silabs.com/documents/public/data-sheets/cp2102n-datasheet.pdf','https://pyserial.readthedocs.io/en/latest/tools.html']),
        device('RS-485','Serial interface','Isolated USB–RS-485 with automatic direction control.',
            'Install the matching USB serial driver. Use the documented baud rate and 8N1-compatible port.',
            'Verify A/B polarity, reference and termination. A TTL UART cable cannot drive this bus directly.',
            'Confirm unit address, register map, group count and protocol revision. Check CRC errors and missing channels.',
            NO_RESET,'EV BMS Analyzer → 01 → RS-485 → select port. JK PB live readings use page 03. Generic FC04 needs a verified map.',[EV]),
        device('RS-232','Serial interface','Isolated USB–RS-232 adapter with the correct cable.',
            'Vendor serial driver. No SMBus firmware. Use a matching 8N1 baud rate.',
            'Use a true RS-232 transceiver on a documented RS-232 port. Confirm connector orientation and cable type.',
            'Check port enumeration and serial format. Match the protocol to the external device.',
            NO_RESET,'EV BMS Analyzer → 01 → RS-232. Use Workshop CSV for a compatible streaming gateway.',[EV]),
        device('CP2112','USB HID → SMBus','Silicon Labs CP2112. No COM port required.',
            'Factory firmware and HID access. Close other USB tools.',SMBUS,
            'Select a verified profile for word reads and supported fixed blocks. Use the DIY bridge for variable-length identification.',
            'Only supported profiles expose service operations. Isolated EEPROM uses a separate session.',
            'BMS Analyzer → Adapter → cp2112 → Connect → select controller. Use USB setup for permissions.',[CP,HARDWARE]),
        device('Uno / ESP32-C3 • SMBus','USB serial bridge','Uno or supported native-USB ESP32-C3 board.',BRIDGE,SMBUS,
            'Verify firmware and port before reading. Compare DeviceName to the label. USB serial communicates with the bridge firmware.',
            'Service depends on the gauge, credentials and transport. Never use LXT firmware for SBS.',
            'Connect → Adapter firmware, then choose diy in the top adapter list.',[HARDWARE]),
        device('EV2300 / EV2400','Windows vendor adapter','TI adapter and matching interface cable.',
            'Requires the legacy TI BQ80xRW control in this driver. Use the matching TI software for unsupported devices.',
            'Verify the header and voltage with TI and the pack maker. Clone header labels are unverified.',
            'Confirm software recognition and a known SBS read. The profile and driver determine available operations.',
            'The vendor list supplies no reset procedure.','Adapter → ev2400 on Windows. Close other sessions first.',
            ['https://www.ti.com/tool/EV2400',HARDWARE]),
        device('USB-ISS','Basic SBS words','Devantech USB-ISS in supported I²C mode.',
            'Use vendor firmware and a matching virtual serial driver.',SMBUS,
            'Basic SBS word reads only. Manufacturer block and DeviceName reads are unavailable with this driver.',
            NO_RESET,'Adapter → usbiss → Connect. Confirm the profile before reading.',[HARDWARE,REPO+'src/hw_adapters.py']),
        device('J2534 • vehicle pass-through','Windows inventory only','Registered Tactrix, VXDIAG, Mini VCI or Scanmatik driver where available.',
            'Install the correct supplier driver. The app lists registered interfaces without opening the DLL.',
            'No vehicle connection needed. A USB pass-through device is not a UART cable.',
            'Check driver name, library path and registry view. This cannot establish vehicle communication.',
            'No direct vehicle scan, VIN request, coding, fault clear or battery reset via J2534.',
            'EV BMS Analyzer → 01 → J2534 inventory.',[EV]),
        device('Bluetooth / TCP','SPP or transparent serial gateway','Bluetooth Classic virtual serial port or trusted TCP bridge.',
            'Pair SPP through the OS or configure the gateway independently. BLE inventory provides no GATT telemetry.',
            'Use a documented isolated pack-side interface. TCP transports serial payloads without Modbus TCP headers.',
            'Confirm paired port or host and TCP port, exact protocol and expected group count.',
            NO_RESET,'EV BMS Analyzer → 01 → Bluetooth Classic SPP or Wi-Fi / Ethernet TCP.',[EV]),
        device('SocketCAN','Linux receive only','Configured Linux CAN interface with appropriate isolation.',
            'Install the adapter driver and configure listen-only mode independently.',
            'Verify bus type and vehicle manual before connection. The app does not change bus settings.',
            'Capture up to 200 classic CAN data frames in five seconds. Signal decoding requires a matching vehicle definition.',
            NO_RESET,'Workshop → Advanced diagnostics → SocketCAN.',[REPO+'src/adapter_inspect.py'])
    ]


def web_data():
    """Intern repeated text so the member page needs no extra request."""
    pool={}
    def ix(text):
        return pool.setdefault(text,len(pool))
    entries=[[item['name'],ix(item['group']),[ix(item[k]) for k in FIELDS],[ix(url) for url in item['sources']]]
             for item in guide()]
    return dict(fields=FIELDS,notice=NOTICE,entries=entries,text=list(pool))


def markdown():
    sections={}
    for item in guide():
        spec=tuple(item[k] for k in FIELDS)+tuple(item['sources'])
        sections.setdefault(item['group'],{}).setdefault(spec,[]).append(item['name'])
    lines=['# Chip and adapter guide','',NOTICE,'',
           'Open **Reference → Chips → Chip guide** on desktop or **Firmware Studio → Battery BMS → Reference** on the website. Search by part, adapter or protocol. Service entries describe desktop workflows. Web controls have their own limits. Vendor listings establish no driver support.','',
           'Use **USB-UART (TTL)** only with a matching UART. For SMBus see **CP2112** or **Uno / ESP32-C3**. Makita LXT and XGT require different interfaces.','',
           'Generated with python -I tools/export_web.py --guide from the same data used in the application.','']
    for group,sets in sections.items():
        lines+=['## '+group,'']
        for spec,names in sets.items():
            lines+=['### '+', '.join(names),'']
            lines+=['- **'+k+'** — '+v for k,v in zip(FIELDS,spec)]
            lines+=['- **Sources** — '+' · '.join(f'[Reference {j}]({url})' for j,url in enumerate(spec[len(FIELDS):],1)),'']
    return '\n'.join(lines).strip()+'\n'
