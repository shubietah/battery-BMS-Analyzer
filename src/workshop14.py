"""Offline workshop records, binary comparisons and pack trends."""
from datetime import datetime
import hashlib
from pathlib import Path
import statistics
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from tkinter.scrolledtext import ScrolledText
import webbrowser

from controller_catalog import catalog, records, controller_name, adapter
import ev_data

HISTORY = Path.home() / 'Documents' / 'Shubietah BMS jobs' / 'Workshop'

# Bundled board pictures (docs/visual-help, see its README for sources and licences), by workshop family.
V11_HEADER = ('docs/visual-help/dyson-v11-swd-header-pinout.png',
              'SWD programming header of the V11/V15 board used by the V11_Dyson_BMS project. Matches only boards with the '
              'same MCU and BMS chip: check the board and the square pad before connecting.')
PHOTOS = {
    'Dyson V11 click-in': [V11_HEADER],
    'Dyson V11 screw-in': [V11_HEADER],
    'Dyson V15 Detect': [V11_HEADER],
    'Dyson V6 / V7 / V8': [
        ('docs/visual-help/dyson-v8-sv25-pcb.jpg', 'Dyson V8 SV25 board, PCB 233725. V6 and V7 boards may differ.'),
        ('docs/visual-help/dyson-pickit-wiring.jpg', 'PICkit wiring for the PIC16LF1847 board project. Check the board revision first.')],
}


def enlarge(parent, path, caption, refs):
    from PIL import Image, ImageTk
    top = tk.Toplevel(parent)
    top.title(Path(path).name)
    with Image.open(path) as source:
        source = source.convert('RGB')
        source.thumbnail((min(1100, top.winfo_screenwidth()-80), min(760, top.winfo_screenheight()-160)))
        photo = ImageTk.PhotoImage(source.copy())
    refs.append(photo)
    tk.Label(top, image=photo, bd=0).pack()
    ttk.Label(top, text=caption, wraplength=900, justify='left', padding=8).pack(anchor='w')


def photo_panel(parent, family, refs):
    """Show the bundled pictures for a family, or say that none is bundled yet."""
    for w in parent.winfo_children():
        w.destroy()
    refs.clear()
    assets = PHOTOS.get(family, [])
    if not assets:
        ttk.Label(parent, text='No board photo is bundled for this pack yet.', foreground='#64748b').pack(anchor='w', pady=(4, 2))
        return 0
    import sys
    try:
        from PIL import Image, ImageTk
    except ImportError:
        ttk.Label(parent, text='Board photos need the optional Pillow package.').pack(anchor='w')
        return 0
    root = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[1]))
    row = ttk.Frame(parent)
    row.pack(fill='x', pady=(4, 2))
    shown = 0
    for rel, caption in assets:
        path = root / rel
        if not path.is_file():
            continue
        with Image.open(path) as source:
            source = source.convert('RGB')
            source.thumbnail((300, 170))
            photo = ImageTk.PhotoImage(source.copy())
        refs.append(photo)
        cell = ttk.Frame(row)
        cell.pack(side='left', anchor='n', padx=(0, 14))
        pic = tk.Label(cell, image=photo, bd=0, cursor='hand2')
        pic.pack(side='left', anchor='n')
        pic.bind('<Button-1>', lambda _e, p=path, c=caption: enlarge(parent, p, c, refs))
        ttk.Label(cell, text=caption + '\nClick the picture to enlarge.', wraplength=260 if len(assets) > 1 else 420,
                  justify='left').pack(side='left', anchor='n', padx=(8, 0))
        shown += 1
    return shown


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


def browser(parent, items, selected=None, choose=None):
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
    actions = ttk.Frame(right)
    actions.pack(side='bottom',fill='x',pady=3)
    links = ttk.Frame(right)
    links.pack(side='bottom',fill='x')
    photos = ttk.Frame(right)
    photos.pack(side='bottom',fill='x')
    photo_refs = []
    parent.photo_panel = photos
    info = ScrolledText(right,wrap='word',width=54,height=14,padx=14,pady=12,bd=0,
                        font=('TkDefaultFont',11),fg='#18354a')
    info.pack(fill='both',expand=True)
    visible = []

    def current_action(callback):
        index = listing.curselection()
        if index:
            callback(visible[index[0]])

    def select(*_):
        for w in links.winfo_children()+actions.winfo_children():
            w.destroy()
        if not listing.curselection():
            photo_panel(photos, '', photo_refs)
            return display(info,'No matching record')
        item = visible[listing.curselection()[0]]
        display(info, item['family']+'    /    '+item['model']+'\n\nADAPTER\n'+adapter(controller_name(item))+'\n\nINTERFACE\n'+item['connection']+
                '\n\nDIAGNOSIS\n'+item['diagnosis']+'\n\nRESET EVIDENCE   •   REFERENCE ONLY\n'+item['reset']+
                '\n\nNo verified terminal map or service write is supplied by this record. Stop if damaged or overheating.')
        photo_panel(photos, item['family'], photo_refs)
        for title,key in [('Source','sources'),('Community','research')]:
            for i,url in enumerate(item[key],1):
                ttk.Button(links,text=f'{title} {i}',command=lambda u=url:webbrowser.open(u)).pack(side='left')
        from chip_guide_ui import show
        ttk.Button(actions,text='Chip guide',command=lambda:current_action(lambda r:show(parent,controller_name(r)))).pack(side='left')
        ttk.Button(actions,text='Log test',command=lambda: current_action(log_test)).pack(side='right')

        if choose:
            ttk.Button(actions, text='Open Reset', command=lambda:current_action(lambda row: choose(controller_name(row)))).pack(side='right')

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
            index = next((i for i,x in enumerate(visible) if controller_name(x)==selected),0)
            listing.selection_set(index)
            listing.see(index)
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


def open_workshop(root, selected=None, choose=None):
    win = tk.Toplevel(root)
    win.title('Battery workshop')
    win.geometry(f'{min(980,win.winfo_screenwidth()-50)}x{min(740,win.winfo_screenheight()-90)}')
    header=tk.Label(win,text='  BATTERY WORKSHOP     /     Identification and bench records',anchor='w',
                    bg='#173449',fg='#7be2d4',pady=12,font=('TkDefaultFont',12,'bold'))
    header.pack(fill='x')
    tabs=ttk.Notebook(win)
    tabs.pack(fill='both',expand=True,padx=12,pady=12)
    def page(name):
        frame=ttk.Frame(tabs,padding=10)
        tabs.add(frame,text=name)
        return frame
    def route(name):
        if choose(name):
            win.destroy()
    for title,items in [('Tool batteries',catalog()),('BMS & reset references',records())]:
        tab=page(title)
        browser(tab,items,selected,route if choose else None)
        if any(controller_name(x)==selected for x in items):
            tabs.select(tab)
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
