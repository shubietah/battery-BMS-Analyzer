"""Offline workshop records, binary comparisons and pack trends."""
from datetime import datetime
import hashlib
import json
from pathlib import Path
import statistics
import sys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from tkinter.scrolledtext import ScrolledText
import webbrowser

import bms_core
import ev_data

DATA = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[1])) / 'data'
HISTORY = Path.home() / 'Documents' / 'Shubietah BMS jobs' / 'Workshop'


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


def trend(before, after, hours):
    if not 0 < hours <= 87600:
        raise ValueError("Enter elapsed hours between captures.")
    pairs = ev_data.compare(before, after)
    lines = [f'{before[0].pack}   •   {hours:g} h   •   {before[0].step:g} A step',
             'Positive drift below means voltage loss. Compare rested, isolated measurements at similar temperature.',
             'Balancing, connected loads and relaxation can also cause drift. This is a screening estimate.',
             'Group          Rest loss/day     Sag before → after     Estimated mΩ before → after     Δ°C']
    def r(row):
        return '—' if row.resistance is None else f'{row.resistance:.2f}'
    changes = [(a,b,24*(a.rest-b.rest)/hours) for a,b in pairs]
    median = statistics.median(x[2] for x in changes)
    for a,b,d in sorted(changes,key=lambda x:abs(x[2]-median),reverse=True):
        lines.append(f'{a.module}/{a.group}   {d:+.2f} mV/day     {a.sag:g} → {b.sag:g} mV     {r(a)} → {r(b)} mΩ     {b.temp-a.temp:+.1f}')
    return '\n'.join(lines)


def compare_bins(paths):
    if not 1 <= len(paths) <= 12:
        raise ValueError('Select 1–12 files.')
    out = ['First image is the reference. Matching hashes confirm identical bytes only.']
    for i, path in enumerate(map(Path, paths)):
        with path.open('rb') as f:
            data = f.read(4194305)
        if not data or len(data)>4194304:
            raise ValueError('Images must be nonempty and at most 4 MiB.')
        out.extend(['', f'{path.name}    {len(data):,} bytes', 'SHA-256  '+hashlib.sha256(data).hexdigest()])
        if data.count(data[:1]) == len(data):
            out.append(f'Uniform image • {data[0]:02X} repeated. Verify read and layout.')
        if not i:
            base = data
        elif data == base:
            out.append('Identical to reference')
        else:
            count = abs(len(base)-len(data))
            offsets = []
            for j, (a,b) in enumerate(zip(base,data)):
                if a != b:
                    count += 1
                    if len(offsets)<16:
                        offsets.append(f'{j:06X}  {a:02X} → {b:02X}')
            out.append(f'{count:,} differing bytes including length difference. First changed common offsets:')
            out.extend(offsets)
        out.extend(f'{j:06X}  {data[j:j+16].hex(" ")}' for j in range(0,min(len(data),128),16))
    return '\n'.join(out)


def display(view, value):
    view.configure(state='normal')
    view.delete('1.0','end')
    view.insert('1.0',value)
    view.configure(state='disabled')


def browser(parent, items):
    search = tk.StringVar(parent)
    ttk.Label(parent, text='Search family, part number or charger').pack(anchor='w')
    ttk.Entry(parent, textvariable=search).pack(fill='x',pady=6)
    split = ttk.Panedwindow(parent,orient='horizontal')
    split.pack(fill='both',expand=True)
    left,right = ttk.Frame(split),ttk.Frame(split)
    split.add(left,weight=1)
    split.add(right,weight=3)
    scroll = ttk.Scrollbar(left)
    scroll.pack(side='right',fill='y')
    listing = tk.Listbox(left,width=26,highlightthickness=0,bd=0,selectbackground='#007872',
                         exportselection=False,yscrollcommand=scroll.set)
    scroll.configure(command=listing.yview)
    listing.pack(fill='both',expand=True)
    links = ttk.Frame(right)
    links.pack(side='bottom',fill='x')
    info = ScrolledText(right,wrap='word',width=54,height=14,padx=14,pady=12,bd=0,
                        font=('TkDefaultFont',11),fg='#18354a')
    info.pack(fill='both',expand=True)
    visible = []

    def select(*_):
        for w in links.winfo_children():
            w.destroy()
        if not listing.curselection():
            return display(info,'No matching record')
        item = visible[listing.curselection()[0]]
        display(info, item['family']+'    /    '+item['model']+'\n\nINTERFACE\n'+item['connection']+
                '\n\nDIAGNOSIS\n'+item['diagnosis']+'\n\nRESET EVIDENCE   •   REFERENCE ONLY\n'+item['reset']+
                '\n\nNo verified terminal map or service write is supplied by this record. Stop if damaged or overheating.')
        for title,key in [('Source','sources'),('Community','research')]:
            for i,url in enumerate(item[key],1):
                ttk.Button(links,text=f'{title} {i}',command=lambda u=url:webbrowser.open(u)).pack(side='left')
        ttk.Button(links,text='Log test',command=lambda: log_test(item)).pack(side='right')

    def log_test(item):
        result = simpledialog.askstring('Test record', 'Pack ID, board, firmware, method, before/after flags and result', parent=parent)
        if result and result.strip():
            save_log(parent, item['family']+' / '+item['model']+'\n'+item['reset']+'\nTechnician observation\n'+result)

    def update(*_):
        listing.delete(0,'end')
        visible.clear()
        for item in items:
            if all(q in ' '.join(str(v) for v in item.values()).casefold() for q in search.get().casefold().split()):
                visible.append(item)
                listing.insert('end',item['family'])
        if visible:
            listing.selection_set(0)
        select()

    listing.bind('<<ListboxSelect>>',select)
    search.trace_add('write',update)
    update()


def save_log(parent,text):
    try:
        HISTORY.mkdir(parents=True,exist_ok=True)
        path = HISTORY / (datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.txt')
        with path.open('x',encoding='utf-8') as f:
            f.write(text)
        messagebox.showinfo('Saved',str(path),parent=parent)
    except OSError as exc:
        messagebox.showerror('Save failed',str(exc),parent=parent)


def open_workshop(root):
    win = tk.Toplevel(root)
    win.title('Battery workshop')
    win.geometry(f'{min(980,win.winfo_screenwidth()-50)}x{min(600,win.winfo_screenheight()-90)}')
    header=tk.Label(win,text='  BATTERY WORKSHOP     /     Identification and bench records',anchor='w',
                    bg='#173449',fg='#7be2d4',pady=12,font=('TkDefaultFont',12,'bold'))
    header.pack(fill='x')
    tabs=ttk.Notebook(win)
    tabs.pack(fill='both',expand=True,padx=12,pady=12)
    def page(name):
        frame=ttk.Frame(tabs,padding=10)
        tabs.add(frame,text=name)
        return frame
    browser(page('Tool batteries'),catalog())
    browser(page('BMS & reset references'),records())
    bench=page('Advanced diagnostics')
    bar=ttk.Frame(bench)
    bar.pack(fill='x')
    view=ScrolledText(bench,wrap='word',height=12)
    view.pack(fill='both',expand=True,pady=10)
    display(view,'Cell trends • select two comparable CSV captures in order.\n'+','.join(ev_data.HEADER)+
            '\nMatch pack, group IDs, SOC and discharge step. See EV BMS Analyzer for load and capacity analysis.\n\n'
            'Compare BIN • select up to 12 backups for byte comparison, hash and hex preview.\n'
            'To capture an EEPROM use Files → EEPROM & recover with a supported adapter.\n\n'
            'History • open a saved comparison or technician test log. These records do not enable commands.')

    def analyze(mode):
        try:
            if mode=='History':
                HISTORY.mkdir(parents=True,exist_ok=True)
                f=filedialog.askopenfilename(parent=win,initialdir=HISTORY,filetypes=[('Report','*.txt')])
                if not f:
                    return
                with open(f,encoding='utf-8') as stream:
                    result=stream.read(1048576)
            elif mode=='Compare BIN':
                paths=filedialog.askopenfilenames(parent=win,title='Choose reference and additional reads')
                if not paths:
                    return
                result=compare_bins(paths)
            else:
                captures=[]
                for t in ['Baseline CSV','Follow-up CSV']:
                    f=filedialog.askopenfilename(parent=win,title=t,filetypes=[('CSV','*.csv')])
                    if not f:
                        return
                    captures.append(ev_data.read_file(f))
                hours=simpledialog.askfloat('Time interval','Hours between readings',parent=win)
                if hours is None:
                    return
                result=trend(*captures,hours)
            display(view,result)
        except (OSError,ValueError) as exc:
            messagebox.showerror('Review input',str(exc),parent=win)
    for mode in ('Cell trends','Compare BIN','History'):
        ttk.Button(bar,text=mode,command=lambda m=mode:analyze(m)).pack(side='left',padx=3)
    ttk.Button(bar,text='Save record',command=lambda:save_log(win,view.get('1.0','end-1c'))).pack(side='right')
    import adapter_inspect
    adapter_inspect.controls(bar,lambda text:display(view,text))
    return win
