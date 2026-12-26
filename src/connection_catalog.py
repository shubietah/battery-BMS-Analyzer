"""Controller-dependent connection options. This describes implemented routes, not board pinouts."""
import sys
import bms_profiles as p
import bms_adapters as a
import controller_catalog as c

NATIVE = dict(a.ADAPTERS)
SPECIAL = {
    p.MAKITA: [('obi','ArduinoOBI • LXT fixture','workflow')],
    c.DYSON: [('pickit','External PICkit • EEPROM files','external')],
    c.DYSON_LINE: [('dyson','USB-serial 3.3 V • RX only, listen','workflow')],
    c.LAPTOP: [('os','Windows / Linux system battery reader','workflow')],
    'Milwaukee M18': [('m18','External USB-UART fixture • M18 diagnostics','external')],
    'Makita XGT': [('xgt','External ESP32-S3 project • reference','external')],
    'JBD / Xiaoxiang': [('uart','USB-UART (TTL) • documented variant','workflow'),('rs485','Isolated USB-RS485 • documented variant','workflow')],
    'Daly': [('uart','USB-UART (TTL) • documented variant','workflow'),('rs485','Isolated USB-RS485 • documented variant','workflow')],
    'JK PB': [('rs485','Isolated USB-RS485 • JK PB','workflow')],
    'Generic BMS': [('rs485','Isolated USB-RS485 • verified FC04 map','workflow')],
}
SERIAL = {'diy','usbiss','obi','uart','rs485','dyson'}

def options(model, platform=None):
    platform = sys.platform if platform is None else platform
    if model not in p.CHOICES:
        return []
    if model in SPECIAL or model in p.SPECIAL or model == p.CUSTOM:
        rows = list(SPECIAL.get(model, []))
        if model in c.SMART or model == p.CUSTOM:
            rows.append(('csv','Import measurements • CSV','workflow'))
        return rows or [('reference','No supported adapter • manual reference','reference')]
    ids = ['sim','cp2112','mcp2221','diy','usbiss']
    if platform == 'win32':
        ids.append('ev2400')
    if model in p.OFFLINE:
        ids = ['sim','cp2112','diy']
    elif model in p.DIRECT:
        ids = [k for k in ids if k in ('sim','diy','ev2400')]
    return [(k,("CP2112 • I²C 0x55 service" if k=="cp2112" and model in p.OFFLINE else "DIY bridge • I²C 0x55 service" if k=="diy" and model in p.OFFLINE else NATIVE[k]),'simulation' if k=='sim' else 'native') for k in ids]

def label(row):
    return row[0]+' — '+row[1]

def mode(model, kind):
    return next((r[2] for r in options(model) if r[0]==kind),None)

def firmware(model, kind):
    if kind == 'diy':
        return ('SMBus bridge v4 required for I²C service.' if model in p.OFFLINE else
                'SMBus bridge v3+ required for variable blocks.' if model in p.DIRECT else
                'Shubietah SMBus bridge. v4 recommended; earlier versions may lack block or I²C functions.')
    if kind=='m18':
        return 'External m18-protocol project; 3.3 V serial adapter and project fixture. No native M18 reset or connection.'
    if kind=='obi':
        return 'ArduinoOBI LXT firmware and matching fixture required.'
    if kind=='dyson':
        return 'Any 3.3 V USB-serial adapter; no firmware. RX through 1 kΩ, TX left unconnected.'
    if kind=='cp2112':
        return 'CP2112 HID factory firmware; word/status reads and experimental SBS identity strings only.'
    if kind=='mcp2221':
        return 'Microchip factory HID firmware; no flash or service writes. Experimental SBS reads.'
    if kind=='usbiss':
        return 'Devantech USB-ISS, configured I²C mode and verified logic level; word access.'
    if kind=='ev2400':
        return 'Windows TI BQ80xRW control and supported adapter revision required.'
    return c.adapter(model)

def capabilities(model, kind):
    md=mode(model,kind)
    if kind=='obi':
        return 'OBI firmware check, LXT read and existing service wizard; per-operation serial connection'
    if kind=='dyson':
        return 'Listen-only Dyson V11 / V15 data line read; Read Dyson opens the port for one read'
    if md=='simulation':
        return 'Simulation only'
    if md=='native':
        if model in p.OFFLINE:
            return 'I²C service pre-checks; offline diagnostic decoder'
        if kind=='mcp2221':
            return 'SBS words and experimental identity strings • read-only; no gauge-specific lock/PF reads'
        service=model in (p.DEFAULT,*p.BLOCK,*p.DIRECT)
        return ('SBS word reads only' if kind=='usbiss' else 'SBS word / fixed status reads; experimental identity strings' if kind=='cp2112' else 'SBS word and supported block reads') + (
            ' • documented service requires compatible transport and pack verification' if service else ' • diagnostic profile')
    return {'workflow':'Separate supported workflow; no shared SBS session',
            'external':'External tool reference; no native connection',
            'reference':'Manual checks; no native connection'}.get(md,'Unavailable')


def export():
    return {model:{'windows': options(model,'win32'),'linux': options(model,'linux'),
                   'notes':c.adapter(model), 'capabilities':{row[0]:capabilities(model,row[0]) if row[0]!='ev2400' else 'Windows SBS read/service • exact variant required' for row in options(model,'win32')}} for model in p.CHOICES}
