"""Host OS battery telemetry. No connection to pack service operations."""
import json
import os
from pathlib import Path
import queue
import laptop_service as service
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


def save_snapshot(path, rows, timestamp):
    Path(path).write_text(json.dumps({'source':'OS battery telemetry', 'captured':timestamp,
                                     'firmware_included':False, 'batteries':rows}, indent=2,
                                    ensure_ascii=False), encoding='utf-8')


def open_reader(root, reader=read):
    from datetime import datetime
    from tkinter import filedialog, messagebox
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
    tk.Label(win, text='Capacity health = full charge ÷ design.   — means unavailable.\nOS path only. Direct SMBus access is untested. JSON saves telemetry, not firmware.',
             bg='#eef3f6', fg='#40566b', justify='left').pack(anchor='w', padx=18)
    results = queue.Queue()
    rows = []
    timestamp = ''

    def export():
        path = filedialog.asksaveasfilename(parent=win, defaultextension='.json',
                  initialfile='laptop-battery.json', filetypes=[('Battery readings','*.json')])
        if path:
            try:
                save_snapshot(path, rows, timestamp)
            except OSError as exc:
                messagebox.showerror('Save failed',str(exc),parent=win)

    def collect():
        try:
            results.put((reader(), None))
        except Exception as exc:
            results.put(([], 'Read failed • '+type(exc).__name__))

    def poll():
        nonlocal rows, timestamp
        try:
            rows, error = results.get_nowait()
        except queue.Empty:
            win.after(100,poll)
            return
        refresh.config(state='normal')
        check.config(state='normal')
        timestamp = datetime.now().astimezone().isoformat(timespec='seconds')
        status.set(error or ('Read at '+timestamp[11:19] if rows else 'No system battery detected'))
        if rows:
            save.config(state='normal')
            for i, key in enumerate(rows[0]):
                for j, value in enumerate([key]+[row[key] for row in rows]):
                    tk.Label(table, text=value, anchor='w', padx=14, pady=3,
                             bg='#f4f8fa' if i%2 else 'white', fg='#00786e' if j and i in (4,5) else '#173449',
                             font=('Helvetica',10,'bold' if j and i in (0,4,5) else 'normal')
                             ).grid(row=i,column=j,sticky='ew')
            table.columnconfigure(1,weight=1)

    def start():
        for widget in table.winfo_children():
            widget.destroy()
        status.set('Reading system batteries…')
        refresh.config(state='disabled')
        check.config(state='disabled')
        save.config(state='disabled')
        threading.Thread(target=collect,daemon=True).start()
        win.after(100,poll)

    check = ttk.Button(footer,text='Firmware check',command=lambda:service.show(win,rows))
    check.pack(side='right',padx=4)
    save = ttk.Button(footer, text='Save readings', command=export)
    save.pack(side='right')
    refresh = ttk.Button(footer, text='Refresh', command=start)
    refresh.pack(side='right', padx=6)
    start()
    return win
