"""Read-only reference viewer. Selecting an entry never changes an active connection."""
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText
import webbrowser
import sys
from pathlib import Path
from urllib.parse import urlsplit
try:
    from PIL import Image, ImageTk
except ImportError:
    Image = ImageTk = None
from chip_guide import guide, FIELDS, NOTICE


def show(root, selected=''):
    records=guide()
    win=tk.Toplevel(root)
    win.title('Chip & adapter guide')
    win.geometry(f'{min(1010,root.winfo_screenwidth()-45)}x{min(660,root.winfo_screenheight()-85)}')
    tk.Label(win, text='  CHIP & ADAPTER GUIDE     /     Desktop capabilities', bg='#173449', fg='#79e6d0',
             font=('TkDefaultFont',12,'bold'),anchor='w',pady=12).pack(fill='x')
    bar=ttk.Frame(win,padding=10)
    bar.pack(fill='x')
    group=ttk.Combobox(bar,values=['All groups',*dict.fromkeys(x['group'] for x in records)],width=24,state='readonly')
    group.current(0)
    group.pack(side='left')
    ttk.Label(bar,text='Search').pack(side='left',padx=6)
    query=tk.StringVar(win)
    entry=ttk.Entry(bar,textvariable=query)
    entry.pack(side='left',fill='x',expand=True)
    count=ttk.Label(bar)
    count.pack(side='right',padx=8)
    frame=ttk.Frame(win,padding=(10,0,10,10))
    frame.pack(fill='both',expand=True)
    side=ttk.Frame(frame)
    side.pack(side='left',fill='y',padx=(0,10))
    scroll=ttk.Scrollbar(side)
    scroll.pack(side='right',fill='y')
    names=tk.Listbox(side,width=28,exportselection=False,bd=0,highlightthickness=0,
                     selectbackground='#00756a',yscrollcommand=scroll.set)
    scroll.configure(command=names.yview)
    names.pack(fill='both',expand=True)
    text=ScrolledText(frame,wrap='word',bd=0,padx=15,pady=10,width=50,height=14,
                      font=('TkDefaultFont',10),fg='#173449')
    text.pack(fill='both',expand=True)
    text.tag_configure('title',font=('TkDefaultFont',14,'bold'),spacing3=6)
    text.tag_configure('head',font=('TkDefaultFont',10,'bold'),foreground='#00756a',spacing1=9)
    text.tag_configure('link',foreground='#195ea5',underline=True,spacing1=4)
    text.tag_configure('note',foreground='#745022',spacing1=10)
    visible=[]
    image_refs=[]

    def render(*_):
        text.configure(state='normal')
        text.delete('1.0','end')
        image_refs.clear()
        if names.curselection():
            item=visible[names.curselection()[0]]
            text.insert('end',item['name']+'\n','title')
            text.insert('end',item['group']+'   /   '+item['Support']+'\n')
            for key in FIELDS[1:]:
                text.insert('end',key+'\n','head')
                text.insert('end',item[key]+'\n')
            text.insert('end','Sources and wiring references\n','head')
            for i,url in enumerate(item['sources']):
                tag='url'+str(i)
                info=urlsplit(url)
                text.insert('end',f'{info.hostname}   /   {info.path.rstrip("/").split("/")[-1][:58]}\n',('link',tag))
                text.tag_bind(tag,'<Button-1>',lambda event,u=url:webbrowser.open(u))

            photo_map = {
                'Dyson V6 / V7 / V8': [
                    ('docs/visual-help/dyson-v8-sv25-pcb.jpg',
                     'Actual Dyson V8 SV25 PCB 233725 photograph. This is a visual identification reference, not proof that V6/V7 boards share this layout.'),
                    ('docs/visual-help/dyson-pickit-wiring.jpg',
                     'PICkit wiring reference for the PIC16LF1847 project. Verify the exact target board and programmer revision.')
                ],
                'Dyson V11 / V15': [
                    ('docs/visual-help/dyson-v11-swd-header-pinout.png',
                     'V11/V15 SWD header reference. Confirm square-pad orientation and MCU/board compatibility before connecting.')
                ]
            }
            assets = photo_map.get(item['name'], [])
            if assets:
                text.insert('end','Visual references (bundled for offline use)\\n','head')
                if Image is None:
                    text.insert('end','Install the optional Pillow package to display bundled JPEG/PNG photographs.\\n')
                else:
                    root = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[1]))
                    for rel, caption in assets:
                        path = root / rel
                        if not path.is_file():
                            continue
                        try:
                            with Image.open(path) as source:
                                source = source.convert('RGB')
                                source.thumbnail((760, 430))
                                photo = ImageTk.PhotoImage(source.copy())
                            image_refs.append(photo)
                            text.image_create('end', image=photo, align='top')
                            text.insert('end','\\n'+caption+'\\n')
                        except Exception as exc:
                            text.insert('end','Image unavailable: '+path.name+' ('+str(exc)+')\\n')

            text.insert('end',NOTICE,'note')
        else:
            text.insert('end','No matches. Clear the search or choose All groups.')
        text.configure(state='disabled')
        text.yview_moveto(0)

    def refresh(*_):
        visible.clear()
        names.delete(0,'end')
        words=query.get().casefold().split()
        for item in records:
            if group.current()>0 and item['group']!=group.get():
                continue
            hay=' '.join([item['name'],item['group'],*(item[k] for k in FIELDS)]).casefold()
            if all(w in hay for w in words):
                names.insert('end',item['name'])
                visible.append(item)
        count.config(text=f'{len(visible)} / {len(records)}')
        if visible:
            i=next((i for i,r in enumerate(visible) if r['name']==selected),0)
            names.selection_set(i)
            names.see(i)
        render()

    names.bind('<<ListboxSelect>>',render)
    query.trace_add('write',refresh)
    group.bind('<<ComboboxSelected>>',refresh)
    refresh()
    entry.focus_set()
    return win
