"""Host OS battery telemetry. No connection to pack service operations."""
import json
import os
from pathlib import Path
import queue
import laptop_service as service
import host_battery as hb
import read_until
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import ttk


def number(v):
    try:
        n = int(v)
        return n if n not in (4294967295, 2147483648, -2147483648) else None
    except (ValueError, TypeError):
        return None


def describe(name, model, serial, state, soc, design, full, remaining, unit,
             mv, cycles, power=None, temp=None, current=None):
    def fmt(x, scale, suffix):
        return '—' if x is None else f'{x/scale:,.2f}'.rstrip('0').rstrip('.') + ' ' + suffix

    design = design if design and design > 0 else None
    full = full if full and full > 0 else None
    if soc is None and full and remaining is not None:
        soc = 100 * remaining / full
    health = 100 * full / design if design and full else None
    return {'Battery': name, 'Model': model or '—', 'Serial': serial or '—',
            'State': state or '—', 'Charge': fmt(soc if soc is not None and 0 <= soc <= 100 else None, 1, '%'),
            'Capacity health': fmt(health, 1, '%'), 'Design': fmt(design, 1000, unit),
            'Capacity loss': fmt(max(0,100-health) if health is not None else None, 1, '%'),
            'Full charge': fmt(full, 1000, unit), 'Remaining': fmt(remaining, 1000, unit),
            'Voltage': fmt(mv or None, 1000, 'V'), 'Cycles': str(cycles) if cycles is not None else '—',
            'Power': fmt(power, 1000, 'W'), 'Current': fmt(current, 1000, 'A'),
            'Temperature': fmt(temp, 10, '°C')}


def linux_rows(root=Path('/sys/class/power_supply')):
    vendor,model=service.linux_model()
    for path in sorted(root.glob('*')):
        def get(key):
            try:
                return (path / key).read_text(errors='replace').strip()
            except OSError:
                return None

        if get('type') != 'Battery' or get('scope') == 'Device' or get('present') == '0':
            continue
        def val(key, divisor=1):
            n = number(get(key))
            return None if n is None else n/divisor

        choices = [(val(k+'_full_design',1000), val(k+'_full',1000), val(k+'_now',1000), u)
                   for k, u in [('energy', 'Wh'), ('charge', 'Ah')]]
        d, f, r, unit = max(choices, key=lambda x: (bool(x[0] and x[1]), sum(v is not None for v in x[:3])))
        row = describe(path.name, get('model_name'), get('serial_number'), get('status'),
                       val('capacity'), d, f, r, unit, val('voltage_now',1000),
                       number(get('cycle_count')), val('power_now',1000), val('temp'), val('current_now',1000))


        try:
            device = (path/'device').resolve(strict=True)
            driver = (device/'driver').resolve(strict=True).name if (device/'driver').exists() else 'unknown driver'
            node = next((part for part in reversed(device.parts) if part.startswith('i2c-') and part[4:].isdigit()), None)
            route = f"{driver} / {node or device.name}"
        except (OSError, RuntimeError):
            route = 'Driver path unavailable'
        row['Laptop']=' '.join((vendor,model)).strip() or 'Unknown'
        row['OS interface'] = 'Linux power_supply • '+route
        yield row


SCRIPT = r"""
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$data = @{}
$data['system'] = Get-CimInstance Win32_ComputerSystem -ErrorAction SilentlyContinue | Select-Object Manufacturer,Model,SystemSKUNumber
foreach ($class in 'BatteryStatus','BatteryStaticData','BatteryFullChargedCapacity','BatteryCycleCount') {
    $data[$class] = @(Get-CimInstance -Namespace root/wmi -ClassName $class -ErrorAction SilentlyContinue |
      Select-Object InstanceName,Active,DeviceName,SerialNumber,DesignedCapacity,FullChargedCapacity,CycleCount,RemainingCapacity,Voltage,Charging,Discharging,PowerOnline,ChargeRate,DischargeRate,Capabilities)
}
$data['basic'] = @(Get-CimInstance Win32_Battery -ErrorAction Stop |
    Select-Object Name,PNPDeviceID,EstimatedChargeRemaining,DesignCapacity,FullChargeCapacity,BatteryStatus)
$data | ConvertTo-Json -Depth 4 -Compress
"""

# Windows 7 ships PowerShell 2.0, which has no Get-CimInstance, ConvertTo-Json or ::new().
# Same classes and fields through Get-WmiObject, one "@group" line per object then "name=value" lines.
LEGACY_SCRIPT = r"""
function Emit($group, $items, $props) {
    foreach ($o in @($items)) {
        if ($o -eq $null) { continue }
        Write-Output ('@' + $group)
        foreach ($p in $props) {
            $v = $o.$p
            if ($v -ne $null) { Write-Output ($p + '=' + (([string]$v) -replace '[\r\n]', ' ')) }
        }
    }
}
Emit 'system' (Get-WmiObject Win32_ComputerSystem -ErrorAction SilentlyContinue) @('Manufacturer','Model','SystemSKUNumber')
foreach ($class in 'BatteryStatus','BatteryStaticData','BatteryFullChargedCapacity','BatteryCycleCount') {
    Emit $class (Get-WmiObject -Namespace root\wmi -Class $class -ErrorAction SilentlyContinue) @('InstanceName','Active','DeviceName','SerialNumber','DesignedCapacity','FullChargedCapacity','CycleCount','RemainingCapacity','Voltage','Charging','Discharging','PowerOnline','ChargeRate','DischargeRate','Capabilities')
}
Emit 'basic' (Get-WmiObject Win32_Battery -ErrorAction SilentlyContinue) @('Name','PNPDeviceID','EstimatedChargeRemaining','DesignCapacity','FullChargeCapacity','BatteryStatus')
"""


def legacy_windows7():
    """True on Windows 7 / Server 2008 R2 and older, where PowerShell may be 2.0."""
    return sys.platform == 'win32' and tuple(sys.getwindowsversion()[:2]) <= (6, 1)


def parse_legacy(text):
    """Turn LEGACY_SCRIPT output into the same structure that SCRIPT's JSON gives."""
    data, item = {}, None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith('@'):
            group = line[1:]
            item = {}
            if group == 'system':
                data['system'] = item
            else:
                data.setdefault(group, []).append(item)
        elif item is not None and '=' in line:
            key, value = line.split('=', 1)
            if value in ('True', 'False'):
                value = value == 'True'
            elif value.lstrip('-').isdigit():
                value = int(value)
            item[key] = value
    return data


def windows_rows(data, interface='Windows CIM'):
    groups = {}
    for key, rows in data.items():
        if key in ('basic','system'):
            continue
        for item in rows:
            if item.get('Active') is False or not item.get('InstanceName'):
                continue
            row = groups.setdefault(item['InstanceName'], {})
            row.update({k:v for k,v in item.items() if v is not None})
    basic = data.get('basic', [])
    if not groups:
        for i, row in enumerate(basic, 1):
            groups[f'Battery {i}'] = row
    for i, row in enumerate(groups.values(), 1):
        base = basic[0] if len(groups) == len(basic) == 1 else row if 'Name' in row else {}
        def n(k):
            return number(row.get(k))
        state = ('Charging' if row.get('Charging') else 'Discharging' if row.get('Discharging')
                 else 'AC connected' if row.get('PowerOnline') else
                 {3:'Full',6:'Charging',7:'Charging',8:'Charging',9:'Charging'}.get(base.get('BatteryStatus')))
        relative = (n('Capabilities') or 0) & 0x40000000
        rate = n('ChargeRate') if row.get('Charging') else n('DischargeRate')
        result = describe(f'Battery {i}', row.get('DeviceName') or base.get('Name'), row.get('SerialNumber'),
                       state, number(base.get('EstimatedChargeRemaining')),
                       None if relative else n('DesignedCapacity') or number(base.get('DesignCapacity')),
                       None if relative else n('FullChargedCapacity') or number(base.get('FullChargeCapacity')),
                       None if relative else n('RemainingCapacity'), 'Wh', n('Voltage'), n('CycleCount'),
                       None if relative else rate)
        identity = str(row.get('InstanceName') or base.get('PNPDeviceID') or '')
        # Keep only the bus and device components. The instance may contain a serial.
        route = '/'.join(identity.split(chr(92))[:2]) if chr(92) in identity else 'Device path unavailable'
        system=data.get('system') or {}
        result['Laptop']=' '.join(str(system[k]) for k in ('Manufacturer','Model','SystemSKUNumber') if system.get(k)) or 'Unknown'
        result['OS interface'] = interface+' • '+route
        yield result


def read():
    if sys.platform.startswith('linux'):
        return list(linux_rows())
    if sys.platform == 'win32':
        shell = Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
        try:
            out = subprocess.check_output([str(shell), '-NoProfile','-NonInteractive','-Command',SCRIPT],
                                          timeout=15, stderr=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
            return list(windows_rows(json.loads(out.decode('utf-8-sig'))))
        except (subprocess.CalledProcessError, ValueError):
            if not legacy_windows7():
                raise
        out = subprocess.check_output([str(shell), '-NoProfile','-NonInteractive','-Command',LEGACY_SCRIPT],
                                      timeout=15, stderr=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
        return list(windows_rows(parse_legacy(out.decode('mbcs', 'replace')), 'Windows WMI'))
    raise OSError('Requires Windows or Linux')


def _num(x, suffix):
    return f'{x:,.2f}'.rstrip('0').rstrip('.') + ' ' + suffix


def host_row(b):
    """A row in this window's format from the battery-driver / sysfs reading (host_battery)."""
    unit = {'mWh': 'Wh', 'mAh': 'Ah'}.get(b.get('cap_unit'))
    cap = (lambda k: b.get(k)) if unit else (lambda k: None)
    row = describe(b['name'], b.get('model'), b.get('serial'), b.get('state'), b.get('percent'),
                   cap('design_capacity'), cap('full_capacity'), cap('remaining'), unit or 'Wh',
                   b.get('voltage_mv'), b.get('cycles'), b.get('rate_mw'),
                   None if b.get('temperature_c') is None else b['temperature_c'] * 10, b.get('current_ma'))
    if sys.platform.startswith('linux'):
        row['Laptop'] = ' '.join(service.linux_model()).strip() or 'Unknown'
    else:
        row['Laptop'] = 'Unknown'
    row['OS interface'] = b.get('source') or 'Unknown'
    return row


def enrich(rows, host):
    """Add maker, chemistry and manufacture date from the battery driver, and fill dashes it can answer.
    Matched by serial number, else by position. New fields go last so the table keeps its order."""
    host = [b for b in host if hb.has_data(b)]
    by_serial = {str(b.get('serial')).strip(): b for b in host if b.get('serial')}
    for i, row in enumerate(rows):
        b = by_serial.get(str(row.get('Serial', '')).strip()) or (host[i] if i < len(host) else None)
        fill = {}
        if b:
            fill = {'Voltage': b.get('voltage_mv') and _num(b['voltage_mv'] / 1000, 'V'),
                    'Cycles': None if b.get('cycles') is None else str(b['cycles']),
                    'Temperature': None if b.get('temperature_c') is None else _num(b['temperature_c'], '°C'),
                    'Model': b.get('model'), 'Serial': b.get('serial')}
        for key, value in fill.items():
            if value and row.get(key, '—') == '—':
                row[key] = value
        row['Manufacturer'] = (b or {}).get('manufacturer') or '—'
        row['Chemistry'] = (b or {}).get('chemistry') or '—'
        row['Manufactured'] = (b or {}).get('manufacture_date') or '—'
    return rows


def read_full(read_os=None, read_host=None):
    """This window's OS read plus the battery driver read. Either source alone is enough for a row."""
    read_os, read_host = read_os or read, read_host or hb.read_all
    rows, error = [], None
    try:
        rows = read_os()
    except Exception as exc:  # noqa: BLE001
        error = exc
    try:
        host = read_host()
    except Exception:  # noqa: BLE001
        host = []
    if not rows and any(hb.has_data(b) for b in host):
        rows = [host_row(b) for b in host if hb.has_data(b)]
    elif error is not None and not rows:
        raise error
    return enrich(rows, host)


VALUE_KEYS = ('Charge', 'Capacity health', 'Design', 'Full charge', 'Remaining', 'Voltage', 'Cycles')


def usable(rows):
    """A reading has arrived once any battery shows a charge, capacity, voltage or cycle count."""
    return any(row.get(k, '—') != '—' for row in rows for k in VALUE_KEYS)


def save_snapshot(path, rows, timestamp):
    Path(path).write_text(json.dumps({'source':'OS battery telemetry', 'captured':timestamp,
                                     'firmware_included':False, 'batteries':rows}, indent=2,
                                    ensure_ascii=False), encoding='utf-8')


def open_reader(root, reader=None, notify=None, interval=1.0):
    """Read rule: keep trying until a reading arrives, beep once (notify), stop and show it."""
    from datetime import datetime
    from tkinter import filedialog, messagebox
    import host_firmware as firmware
    reader = reader or read_full
    win = tk.Toplevel(root)
    win.title('Laptop battery • BMS Analyzer')
    win.configure(bg='#eef3f6')
    head = tk.Frame(win, bg='#173449', padx=18, pady=14)
    head.pack(fill='x')
    tk.Label(head, text='Laptop battery', font=('Helvetica',16,'bold'), fg='white', bg='#173449').pack(side='left')
    tk.Label(head, text='OS TELEMETRY   /   READ ONLY', fg='#71e1cb', bg='#173449').pack(side='right')
    table = tk.Frame(win, bg='white')
    table.pack(fill='both', expand=True, padx=16, pady=12)
    footer = tk.Frame(win, bg='#eef3f6')
    footer.pack(side='bottom', fill='x', padx=16, pady=12)
    status = tk.StringVar(win)
    tk.Label(footer, textvariable=status, bg='#eef3f6', fg='#20435a').pack(side='left')
    tk.Label(win, text='Capacity health = full charge ÷ design.   — means unavailable.\nOS path only. Direct SMBus access is untested. JSON saves telemetry, not firmware.\n'
                       'Extract firmware data saves the laptop\'s ACPI battery tables, not the pack\'s gauge firmware.',
             bg='#eef3f6', fg='#40566b', justify='left').pack(anchor='w', padx=18)
    results = queue.Queue()
    rows = []
    timestamp = ''
    search = {'id': 0}
    closed = threading.Event()
    win.bind('<Destroy>', lambda e: closed.set() if e.widget is win else None)
    ec = tk.BooleanVar(win, value=False)

    def beep():
        if notify:
            return notify()
        try:
            win.bell()
        except tk.TclError:
            pass

    def export():
        path = filedialog.asksaveasfilename(parent=win, defaultextension='.json',
                  initialfile='laptop-battery.json', filetypes=[('Battery readings','*.json')])
        if path:
            try:
                save_snapshot(path, rows, timestamp)
            except OSError as exc:
                messagebox.showerror('Save failed',str(exc),parent=win)

    def extract(dest=None):
        if dest is None:
            folder = filedialog.askdirectory(parent=win, title='Folder for the extracted battery data')
            if not folder:
                return None
            dest = Path(folder) / ('laptop-battery-extract-' + datetime.now().strftime('%Y%m%d-%H%M%S'))
        try:
            host = hb.read_all()
        except Exception:  # noqa: BLE001
            host = []
        try:
            firmware.extract(dest, host, include_ec=ec.get())
        except OSError as exc:
            messagebox.showerror('Extract failed', str(exc), parent=win)
            return None
        status.set('Extraction saved in ' + str(dest))
        return dest

    def collect(token):
        def attempt():
            try:
                found = reader()
            except Exception as exc:  # noqa: BLE001
                raise read_until.Retry(type(exc).__name__ + ': ' + str(exc)[:80])
            if not usable(found):
                raise read_until.Retry('battery listed, no values yet' if found else 'no battery answered yet')
            return found
        try:
            found, tries = read_until.until_found(
                attempt, lambda: closed.is_set() or token != search['id'],
                on_wait=lambda n, why: results.put((token, 'wait', n, why)), interval=interval)
            results.put((token, 'done', found, tries))
        except read_until.Cancelled:
            pass

    def poll(token):
        nonlocal rows, timestamp
        if token != search['id'] or closed.is_set():
            return
        try:
            while True:
                owner, kind, data, extra = results.get_nowait()
                if owner != token:
                    continue
                if kind == 'wait':
                    status.set('Looking for the battery… attempt %d (%s)' % (data, extra))
                    continue
                rows = data
                break
        except queue.Empty:
            win.after(100, poll, token)
            return
        search['id'] += 1          # stop: one reading per press
        refresh.config(state='normal')
        stop.config(state='disabled')
        check.config(state='normal')
        timestamp = datetime.now().astimezone().isoformat(timespec='seconds')
        status.set('Read at %s after %d attempt%s' % (timestamp[11:19], extra, '' if extra == 1 else 's'))
        beep()
        save.config(state='normal')
        for i, key in enumerate(rows[0]):
            for j, value in enumerate([key]+[row.get(key, '—') for row in rows]):
                tk.Label(table, text=value, anchor='w', padx=14, pady=3,
                         bg='#f4f8fa' if i%2 else 'white', fg='#00786e' if j and i in (4,5) else '#173449',
                         font=('Helvetica',10,'bold' if j and i in (0,4,5) else 'normal')
                         ).grid(row=i,column=j,sticky='ew')
        table.columnconfigure(1,weight=1)

    def start():
        for widget in table.winfo_children():
            widget.destroy()
        search['id'] += 1
        token = search['id']
        status.set('Looking for the battery…')
        refresh.config(state='disabled')
        stop.config(state='normal')
        check.config(state='disabled')
        save.config(state='disabled')
        threading.Thread(target=collect, args=(token,), daemon=True).start()
        win.after(100, poll, token)

    def halt():
        search['id'] += 1
        refresh.config(state='normal')
        stop.config(state='disabled')
        check.config(state='normal')
        status.set('Stopped. Press Read again to keep looking.')

    check = ttk.Button(footer,text='Firmware check',command=lambda:service.show(win,rows))
    check.pack(side='right',padx=4)
    ttk.Button(footer, text='Extract firmware data…', command=extract).pack(side='right', padx=4)
    if sys.platform.startswith('linux'):
        ttk.Checkbutton(footer, text='Include EC RAM (root)', variable=ec).pack(side='right', padx=4)
    save = ttk.Button(footer, text='Save readings', command=export)
    save.pack(side='right')
    stop = ttk.Button(footer, text='Stop', command=halt)
    stop.pack(side='right', padx=4)
    refresh = ttk.Button(footer, text='Read again', command=start)
    refresh.pack(side='right', padx=6)
    win.start, win.halt, win.extract, win.status = start, halt, extract, status
    start()
    return win
