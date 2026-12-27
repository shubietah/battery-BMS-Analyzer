"""Common controller records for the selector, workshop and offline rehearsal."""
import json
from pathlib import Path
import sys
import bms_core
import bms_dyson

DATA = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[1])) / 'data'


def catalog():
    return json.loads((DATA/'tool_packs.json').read_text(encoding='utf-8'))


def records():
    records = []
    for family, description, path in bms_core.SVC_UNDOC:
        if family.startswith("TI "):
            import re
            urls = []
            for doc in re.findall(r'SLUU[A-Z0-9]+', description):
                if doc in ('SLUU264A','SLUU265A','SLUU313A','SLUU276'):
                    typ = 'er'
                else:
                    typ = 'ug'
                urls.append(f'https://www.ti.com/lit/{typ}/{doc.lower()}/{doc.lower()}.pdf')
            records.append(dict(family=family, model=description, connection=path,
                diagnosis='Match the controller, firmware, pack ID and OEM permission. Preserve original flags and verify protection independently.',
                reset='Manufacturer reference only • untested on this revision. '+description,
                sources=urls, research=[]))
    for name, route in [('JBD / Xiaoxiang','JBD 03/04'),('Daly','A5 host 40'),('JK PB','Modbus RTU'),
                        ('ANT','Vendor export'),('Seplos','Vendor export'),('PACE','Vendor export'),
                        ('Generic BMS','Workshop CSV or verified FC04 voltage map')]:
        records.append(dict(family=name, model=route, connection='Confirm protocol, adapter level and board revision.',
            diagnosis='Use EV BMS Analyzer → 01 for measured data. Convert vendor exports to the documented CSV format first.',
            reset='No verified pack-specific recovery. A restart, capacity reset and protection clear serve different purposes.',
            sources=[], research=[]))
    return records



def controller_name(item):
    family = item['family']
    if family.startswith('TI '):
        return family[3:].upper().replace(' ', '-')
    return family


TOOLS = catalog()
REFERENCES = records()
INDEX = {controller_name(item):item for item in TOOLS + REFERENCES}
SMART = tuple(r['family'] for r in REFERENCES if not r['family'].startswith('TI '))
DYSON = bms_dyson.PIC          # 'Dyson V6 / V7 / V8 • PICkit'
DYSON_LINE = bms_dyson.LINE    # V11 / V15 listen-only data line read
LAPTOP = 'Internal laptop battery'
DIRECT = ('JBD / Xiaoxiang', 'Daly', 'JK PB')


def status(name):
    if name == DYSON:
        return 'File service • PICkit and stock PIC16LF1847 + ISL94208 only'
    if name == DYSON_LINE:
        return 'Live read • listen-only data line: charge, runtime, charger, trigger. No writes'
    if name == LAPTOP:
        return 'Windows / Linux • read system battery without an adapter'
    if name in DIRECT:
        return 'Experimental live readings • no hardware reset'
    if name in SMART:
        return 'Import measurements • no pack-specific reset'
    if INDEX[name]['research']:
        return 'Community evidence • offline simulation only'
    return 'Reference only • no hardware reset'


def details(name):
    if name == DYSON:
        return 'Use the file wizard with a verified PICkit EEPROM read. Excludes V10 and newer packs.'
    if name == DYSON_LINE:
        return ('Select the USB-serial port above and press Read Dyson. The app only listens on the pack data line '
                '(115200 8N1) and decodes the pack data reply. Fit the pack to the vacuum, then pull the trigger or dock it.')
    if name == LAPTOP:
        return 'Reads OS telemetry and exports JSON. Firmware and reset access are unavailable.'
    item = INDEX[name]
    return ('IDENTIFICATION\n'+item['family']+'  /  '+item['model']+
            '\n\nINTERFACE\n'+item['connection']+
            '\n\nDIAGNOSTIC CHECKS\n'+item['diagnosis']+
            '\n\nRESET EVIDENCE\n'+item['reset']+
            '\n\nNo service command is provided by this reference. Verify the exact pack and board revision.')


def rehearsal(name, fault_present):
    """No adapter argument, protocol frames or live pack state."""
    if name not in INDEX:
        raise ValueError('Select a Workshop record')
    result = ('STOP • simulated protection remains active. Review the underlying fault.'
              if fault_present else
              'HOLD • simulated recheck shows no flag. Independent verification is still required.')
    return ('SIMULATED • offline workflow only • '+name+
            '\n1. Example baseline recorded with a protection indication.'
            '\n2. No reset command is defined or sent by this simulation.'
            '\n3. '+result+'\nNo physical measurements or real service result.\n\n'+details(name))


def adapter(name):
    """The application's implemented interface, distinct from a pack connector."""
    if name == LAPTOP:
        return 'No adapter • Windows CIM / Linux power_supply'
    if name == DYSON:
        return 'PICkit 3/4 • external EEPROM file workflow only'
    if name == 'Dyson V12 Detect Slim':
        return 'External SWD probe • firmware reference only, exact board must match; no verified live telemetry'
    if name == DYSON_LINE:
        return '3.3 V USB-serial adapter • RX through 1 kΩ to the pack data pin, GND to pack negative, TX not connected'
    if name.startswith('Makita LXT'):
        return 'Uno with ArduinoOBI firmware and LXT fixture • use OBI serial port, disconnect top adapter'
    if name == 'Milwaukee M18':
        return 'External m18-protocol • 3.3 V USB-UART and project fixture • diagnostics reference, no native driver'
    if name == 'Makita XGT':
        return 'No native adapter • external ESP32-S3 Super Mini project only. Uno OBI is for LXT.'
    if name == 'Hilti Nuron':
        return 'Manual • built-in health indicator and matching Hilti charger. No CP2112 or Uno connection.'
    if name in DIRECT:
        return {'JBD / Xiaoxiang':'Isolated USB–UART or RS-485 per board • JBD 03/04',
                'Daly':'Isolated USB–UART or RS-485 per board • Daly A5 host 40',
                'JK PB':'Isolated USB–RS-485 • JK PB Modbus RTU'}[name] + ' • confirm levels and pinout'
    if name in SMART or name.startswith('Custom 4S'):
        return 'CSV import • no native vendor driver' if name!='Generic BMS' else 'CSV or isolated RS-485 with a verified Modbus FC04 map'
    if name in ('BQ28Z620-R1','BQ28Z610-R1','BQ76942','BQ76952'):
        return 'External TI tools • no direct driver for this revision in this app'
    if name in INDEX and not INDEX[name]['family'].startswith('TI '):
        return 'Manual checks with the matching charger • no supported CP2112 or Uno driver'
    if name in ('BQ28Z610','BQ78Z100'):
        return 'CP2112 or Uno with SMBus bridge v4 • I²C 0x55 via Cell replacement. Offline decoder uses files.'
    if name.startswith('BQ') or name in (
            'M37512','MAX1781','R2J240','SN8030','RAJ240090','RAJ240100','RAJ240 series','PIC-based BMS','SANYO pack (SBS)','Other SBS'):
        return 'Confirmed SBS only • Uno with SMBus bridge v4 or CP2112 for word reads and experimental DeviceName; use Uno if the string read fails.'
    return 'No supported adapter for this profile'
