"""Passive bench tools. No bus configuration or transmitted CAN frames."""
import os
from pathlib import Path
import queue
import socket
import struct
import subprocess
import sys
import threading
import time
from tkinter import ttk, simpledialog, messagebox
import ev_data


def can_row(frame):
    ident, n, payload = struct.unpack('=IB3x8s', frame)
    if n>8 or ident & 0x60000000:
        return None
    extended = ident & 0x80000000
    return f'{"EXT" if extended else "STD"}  {ident & (0x1fffffff if extended else 0x7ff):X}   {payload[:n].hex(" ")}'


def listen(interface):
    if not interface or not hasattr(socket,'AF_CAN'):
        raise ValueError('Select an existing Linux SocketCAN interface.')
    rows=[]
    with socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as bus:
        bus.bind((interface,))
        bus.settimeout(0.25)
        end=time.monotonic()+5
        while len(rows)<200 and time.monotonic()<end:
            try:
                row=can_row(bus.recv(16))
            except socket.timeout:
                continue
            if row:
                rows.append(row)
    return f'{interface} • {len(rows)} classic CAN data frames\n'+'\n'.join(rows)


def bluetooth():
    if sys.platform=='win32':
        shell=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
        # Get-PnpDevice needs Windows 8 or later; Windows 7 gets the same list through WMI.
        query=('Get-WmiObject Win32_PnPEntity -Filter "DeviceID LIKE \'BTHLE%\'" | ForEach-Object { $_.Name }'
               if sys.getwindowsversion()[:2] <= (6, 1) else
               'Get-PnpDevice -Class Bluetooth -PresentOnly | Where-Object {$_.InstanceId -like "BTHLE*"} | Select-Object -ExpandProperty FriendlyName')
        result=subprocess.check_output([str(shell),'-NoProfile','-NonInteractive','-Command',query],
            timeout=12, creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        result=subprocess.check_output(['bluetoothctl','devices'],timeout=10)
    return 'OS Bluetooth inventory • transport and GATT services unverified\n'+(result.decode(errors='replace') or 'No entries')


def controls(bar, deliver):
    messages=queue.Queue()
    buttons=[]

    def poll():
        try:
            value=messages.get_nowait()
        except queue.Empty:
            bar.after(100,poll)
            return
        for b in buttons:
            b.configure(state='normal')
        deliver(value)

    def start(kind):
        target=None
        if kind=='SocketCAN':
            target=simpledialog.askstring('Listen for 5 seconds','Existing listen-only interface (e.g. can0)',parent=bar)
            if not target:
                return
        def collect():
            try:
                if target:
                    result=listen(target)
                elif kind=='Bluetooth':
                    result=bluetooth()
                else:
                    result='J2534 inventory only\n'+'\n'.join(ev_data.drivers())
            except Exception as exc:
                result=f'{kind} unavailable • {exc}'
            messages.put(result)
        for b in buttons:
            b.configure(state='disabled')
        deliver('Reading '+kind+'…')
        threading.Thread(target=collect,daemon=True).start()
        bar.after(100,poll)

    for kind in ('Bluetooth','J2534','SocketCAN'):
        b=ttk.Button(bar,text=kind,command=lambda k=kind:start(k))
        buttons.append(b)
        b.pack(side='left',padx=2)
