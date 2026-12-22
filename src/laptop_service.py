"""Local OS power and model evidence. No EC, bus, download or update commands."""
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk
import webbrowser

SUPPORT = {
    'Lenovo': ('https://pcsupport.lenovo.com/us/en/',
               'Check the machine type and battery FRU. DS550872 is a Windows battery updater for selected ThinkPads. Read its supported systems and pack list before considering it.',
               'https://support.lenovo.com/us/en/downloads/ds550872-lenovo-battery-firmware-update-utility-for-windows-10-32-bit-64-bit-thinkpad'),
    'HP': ('https://support.hp.com/us-en/drivers/laptops',
           'Match the product number and battery spare number. HP Battery Check reports battery condition. Calibration and Battery Health Manager do not back up pack firmware.',
           'https://support.hp.com/gb-en/document/ish_2268927-1713329-16'),
    'Dell': ('https://www.dell.com/support/home/en-us?app=drivers',
             'Check the service tag privately on Dell Support and match the battery part number. Review the affected products and release notes. A BIOS package alone does not confirm pack firmware support.', ''),
    'ASUS': ('https://www.asus.com/support/download-center/',
             'Check the complete model suffix and battery part. Use MyASUS battery diagnosis where available. Look for explicit battery firmware coverage in the download notes.',
             'https://www.asus.com/support/faq/1012793/'),
    'Acer': ('https://www.acer.com/us-en/support/drivers-and-manuals',
             'Use the model or enter the SNID privately on Acer Support. Verify the exact battery part. A controller reset or BIOS update does not establish battery firmware access.', ''),
}


def brand(vendor):
    v=vendor.strip().lower()
    for prefix,key in [('lenovo','Lenovo'),('hewlett-packard','HP'),('hp','HP'),
                       ('dell','Dell'),('asus','ASUS'),('acer','Acer')]:
        if v.startswith(prefix):
            return key
    return ''


def pack_updaters(rows):
    """Published OEM battery updaters whose pack list names this battery. Lookup only, nothing is downloaded."""
    import firmware_library as fw
    names=[r.get('Model','') for r in rows]
    found=fw.oem_matches(*names)
    if found:
        return [(f"{row['model']} lists this pack (part {part}). Download it from the manufacturer, then keep the package "
                 "in Files → Firmware library with Import file. The app never runs it.",row['url']) for row,part in found]
    if rows and brand(rows[0].get('Laptop',''))=='Lenovo':
        return [('This battery name is not on the DS550872 pack list. Compare the FRU on the pack label with Lenovo\'s page '
                 'before using any updater.','')]
    return []


def linux_model(root=Path('/sys/class/dmi/id')):
    def value(key):
        try:
            return (root/key).read_text(errors='replace').strip()
        except OSError:
            return ''
    return value('sys_vendor'), ' '.join(dict.fromkeys(filter(None,[value('product_name'),value('product_version')])))


def power(root=Path('/sys/class/power_supply')):
    if sys.platform=='win32' and root==Path('/sys/class/power_supply'):
        import ctypes
        status=(ctypes.c_ubyte*12)()
        if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
            return {0:'Offline',1:'Online'}.get(status[0],'Unknown')
        return 'Unknown'
    mains=[]
    for device in root.glob('*'):
        try:
            if (device/'type').read_text().strip()=='Mains':
                mains.append((device/'online').read_text().strip())
        except OSError:
            continue
    return 'Online' if '1' in mains else 'Offline' if mains and set(mains)=={'0'} else 'Unknown'


def show(parent,rows):
    win=tk.Toplevel(parent)
    win.title('Internal battery • Firmware check')
    pane=ttk.Frame(win,padding=16)
    pane.pack(fill='both',expand=True)
    def line(text,bold=False):
        label=ttk.Label(pane,text=text,wraplength=560,justify='left',font=('TkDefaultFont',10,'bold' if bold else 'normal'))
        label.pack(anchor='w',pady=4)
        return label
    line('Internal battery   /   OEM firmware check',True)
    line(rows[0].get('Laptop','Unknown system') if rows else 'No system battery detected')
    for row in rows:
        line(row.get('Battery','Battery')+' • '+row.get('Model','—')+' • '+row.get('OS interface','—'))
    line('1   Connect the correct charger and check external power.',True)
    status=line('')
    def check():
        state=power()
        status.configure(text='External power • '+state+'   /   '+('Check the OEM charge requirement.' if state=='Online' else 'Stop. External power is unconfirmed.'))
    check()
    ttk.Button(pane,text='Check power again',command=check).pack(anchor='w')
    line('2   Confirm the exact laptop, pack revision and OS in the manufacturer documentation.',True)
    selection=ttk.Combobox(pane,values=list(SUPPORT),state='readonly')
    selection.pack(anchor='w')
    selection.set(brand(rows[0].get('Laptop','')) if rows else '')
    advice=line('')
    links=ttk.Frame(pane)
    links.pack(anchor='w')
    def update(*args):
        for widget in links.winfo_children():
            widget.destroy()
        record=SUPPORT.get(selection.get())
        if not record:
            advice.configure(text='Select your manufacturer to see model lookup guidance.')
            return
        site,note,ref=record
        advice.configure(text=note)
        for label,url in [('Model support',site),('Manufacturer reference',ref)]:
            if url:
                ttk.Button(links,text=label,command=lambda link=url:webbrowser.open(link)).pack(side='left',padx=2)
    selection.bind('<<ComboboxSelected>>',update)
    update()
    for text,url in pack_updaters(rows):
        line(text)
        if url:
            ttk.Button(pane,text='Open updater page',command=lambda link=url:webbrowser.open(link)).pack(anchor='w')
    line('3   Close the reader before using an applicable OEM utility.',True)
    line('This reader takes one snapshot and is idle now. Closing it leaves EC and OS battery management active. Direct SMBus ownership is unverified. No firmware dump, write or lock clear is performed.')
    ttk.Button(pane,text='Close battery reader',command=parent.destroy).pack(anchor='e',pady=8)
    win.transient(parent)
    win.grab_set()
    return win
