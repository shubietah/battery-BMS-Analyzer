"""Desktop-only local library. Public links are limited to bundled catalog entries."""
import sqlite3
import queue
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText
from pathlib import Path
import webbrowser
import zipfile

import firmware_library as fw
from chip_guide_ui import show as show_chip_guide


class LibraryPage(ttk.Frame):
    def __init__(self,nb):
        super().__init__(nb,padding=7)
        nb.add(self,text="Firmware library")
        self.store=None
        self.target={}
        self.query=tk.StringVar(self)
        self.scope=tk.StringVar(self,value='All')
        self.summary=tk.StringVar(self)
        ttk.Label(self,text='Firmware Library & Recovery',font=('TkDefaultFont',14,'bold')).pack(anchor='w')
        ttk.Label(self,text='Local archive + global catalogue • no firmware is written to hardware.',foreground='#006c67').pack(anchor='w')
        line=ttk.Frame(self)
        line.pack(fill='x',pady=6)
        ttk.Label(line,text='Search').pack(side='left')
        ttk.Entry(line,textvariable=self.query).pack(side='left',fill='x',expand=True,padx=5)
        ttk.Combobox(line,textvariable=self.scope,state='readonly',width=15,values=('All','Local files','Sources','Original backup','Donor','Community image','OEM package','Controller image','Data flash / EEPROM')).pack(side='left')
        self.actions(line,[('Global library',self.global_library),('Visual Help & Pinouts',self.visual_help),('Target…',self.choose_target),('Clear',self.clear)])
        ttk.Label(self,textvariable=self.summary,wraplength=780).pack(anchor='w')
        pane=ttk.Panedwindow(self,orient='vertical')
        pane.pack(fill='both',expand=True,pady=4)
        upper=ttk.Frame(pane)
        pane.add(upper,weight=1)
        self.list=ttk.Treeview(upper,show='headings',columns=('location','model','chip','version','status'),height=6,selectmode='browse')
        for key,title,width in zip(self.list['columns'],('Location','Battery / source','Controller','Version','Review'),(85,192,140,104,174)):
            self.list.heading(key,text=title)
            self.list.column(key,width=width,minwidth=45)
        sb=ttk.Scrollbar(upper,command=self.list.yview)
        sb.pack(side='right',fill='y')
        self.list.configure(yscrollcommand=sb.set)
        self.list.pack(fill='both',expand=True)
        self.list.bind('<<TreeviewSelect>>',lambda e:self.run(self.details))
        self.info=ScrolledText(pane,height=7,width=50,wrap='word',state='disabled',padx=8,pady=6)
        pane.add(self.info,weight=1)
        for items in (
            [('Download selected',self.download_selected),('Import file',self.add),('Import folder',self.add_folder),('Import starter ZIP',self.starter),('Verify',self.verify),('Compare file',self.compare),('Open source',self.link)],
            [('Recovery review',self.review),('Log result',self.log),('Export copy',self.export),('Back up library',self.backup),('Fetch starter',self.fetch_starter)]):
            row=ttk.Frame(self)
            row.pack(fill='x',pady=1)
            self.actions(row,items)
        for var in (self.query,self.scope):
            var.trace_add('write',lambda *_:self.refresh())
        self.bind('<Map>',lambda e:self.run(self.open_store) if self.store is None else None)
        self.bind('<Destroy>',self.close_db)
        self.refresh()

    def global_library(self):
        from urllib.request import urlopen
        from urllib.parse import urlencode
        import json
        if getattr(self, 'global_busy', False):
            return
        self.global_busy = True
        result = queue.Queue()
        url = 'https://bms-firmware-api.shubietah.workers.dev/v1/catalog?' + urlencode({'q': self.query.get()})
        def fetch():
            try:
                with urlopen(url, timeout=15) as response:
                    raw = response.read(1024*1024+1)
                if len(raw)>1024*1024:
                    raise ValueError('Catalogue response too large')
                result.put(json.loads(raw)['entries'])
            except Exception as exc:
                result.put(exc)
        def poll():
            if result.empty():
                self.after(150,poll)
                return
            self.global_busy = False
            rows = result.get()
            if isinstance(rows, Exception):
                self.display('Global catalogue unavailable. Local library remains available. '+str(rows))
                return
            lines = ['Global verified catalogue • metadata only • no repair authorization']
            for row in rows:
                lines.append(' | '.join(str(row.get(k,'')) for k in
                    ('manufacturer','battery_model','controller','hardware_revision','firmware_version','kind','status','sha256')))
            self.display('\n\n'.join(lines) if rows else lines[0]+'\nNo verified entries found.')
        self.display('Searching global catalogue…')
        threading.Thread(target=fetch,daemon=True).start()
        self.after(150,poll)

    def visual_help(self):
        show_chip_guide(self.winfo_toplevel())

    def actions(self,row,items):
        for label,fn in items:
            ttk.Button(row,text=label,command=lambda f=fn:self.run(f)).pack(side='left',padx=2)

    def run(self,fn):
        try:
            if self.store is None and fn not in (self.open_store,self.details,self.link,self.clear,self.choose_target):
                self.open_store()
            fn()
        except (ValueError,OSError,sqlite3.Error,zipfile.BadZipFile,RuntimeError,EOFError) as exc:
            messagebox.showerror('Firmware library',str(exc),parent=self.winfo_toplevel())

    def open_store(self):
        self.store=fw.Library()
        self.refresh()

    def close_db(self,event):
        if event.widget is self and self.store:
            self.store.db.close()

    def clear(self):
        self.target={}
        self.query.set('')
        self.scope.set('All')

    def refresh(self,focus=None):
        local=self.store.rows() if self.store else []
        scope=self.scope.get()
        self.rows={}
        self.list.delete(*self.list.get_children())
        for i,r in enumerate(local+fw.CATALOG):
            saved='id' in r
            if scope not in ('All',('Local files' if saved else 'Sources'),r['kind']):
                continue
            hay=' '.join(map(str,r.values())).casefold()
            if not all(q in hay for q in self.query.get().casefold().split()):
                continue
            key=str(i)
            self.rows[key]=r
            label=fw.assess(r,self.target) if self.target else r['kind']
            self.list.insert('','end',iid=key,values=(f"Local #{r['id']}" if saved else 'Link',r['model'],r['chip'],r['version'],label))
        target=' · '.join(v for v in self.target.values() if v) or 'No target selected'
        self.summary.set(f'{len(local)} local records   /   {len(fw.CATALOG)} sources   /   {len(self.rows)} showing     •     {target}')
        if self.rows and self.target:
            self.rank()
            self.details()
        elif self.rows:
            key=next((k for k,r in self.rows.items() if focus and r.get('id')==focus),next(iter(self.rows)))
            self.list.selection_set(key)
            self.list.see(key)
            self.details()
        else:
            self.display('No matches. Clear the filters or import a file.')

    def current(self,local=False):
        ids=self.list.selection()
        if not ids or ids[0] not in self.rows:
            raise ValueError('Select a record first.')
        record=self.rows[ids[0]]
        if local and 'id' not in record:
            raise ValueError('This is a source link. Import the file to use local operations.')
        return record

    def display(self,value):
        self.info.configure(state='normal')
        self.info.delete('1.0','end')
        self.info.insert('1.0',value)
        self.info.configure(state='disabled')

    def details(self):
        if not self.list.selection():
            return
        r=self.current()
        lines=[r['kind']+'   /   '+r['model']+'   /   '+r['chip']+'   /   '+r['version']]
        if self.target:
            lines.append(fw.assess(r,self.target))
        if 'id' in r:
            lines.extend([f"PCB {r['board'] or '—'} · {r['chemistry'] or '—'} · Series {r['series'] or '—'} · {r['stamp']}",
                          r['checks']+(' • two files matched' if r['paired'] else ' • single import'),
                          'Source / job • '+r['source']])
            for hit in fw.identify(r['sha256']):
                lines.append('Catalog SHA-256 match • '+hit['model']+' • '+hit['note'])
            for hit in fw.recognise(r['sha256']):
                lines.append('Known file • '+hit['name']+' • '+hit['note'])
        else:
            lines.extend([('Direct publisher download available.' if r.get('download_url') else 'Publisher page only • vendor download may require sign-in or acceptance of terms.'),r['note'],r['url']])
        if r.get('file'):
            lines.append(f"{r['file']} • {r['size']:,} bytes")
        if r.get('sha256'):
            lines.append('SHA-256  '+r['sha256'])
        if 'id' in r and r.get('publisher_sha256_verified'):
            lines.append('Publisher SHA-256 verified before local import.')
        elif 'id' in r and r['kind']=='Community image':
            lines.append('Local SHA-256 recorded; publisher supplied no digest, so upstream checksum is unverified.')
        if 'id' in r:
            lines.extend(['','Local history • technician reports'])
            lines.extend('   '.join(e) for e in self.store.history(r['id']))
            lines.extend(['',str(self.store.path)])
        self.display('\n'.join(lines))

    def form(self,title,fields,submit,defaults=None):
        win=tk.Toplevel(self)
        win.title(title)
        win.transient(self.winfo_toplevel())
        box=ttk.Frame(win,padding=14)
        box.pack(fill='both',expand=True)
        box.columnconfigure(1,weight=1)
        values={}
        for n,(key,label) in enumerate(fields):
            ttk.Label(box,text=label).grid(row=n,column=0,sticky='w',padx=4,pady=4)
            options={'kind':fw.KINDS,'outcome':fw.OUTCOMES}.get(key)
            if options:
                w=ttk.Combobox(box,width=43,state='readonly',values=options)
                w.current(options.index((defaults or {}).get(key,options[0])))
            else:
                w=ttk.Entry(box,width=46)
                w.insert(0,(defaults or {}).get(key,''))
            w.grid(row=n,column=1,sticky='ew',pady=3)
            values[key]=w
        def save():
            data={k:w.get().strip() for k,w in values.items()}
            if submit(data,win) is not False:
                win.destroy()
        ttk.Button(box,text='Continue',command=lambda:self.run(save)).grid(row=len(fields),column=1,sticky='e',pady=6)
        win.grab_set()

    def choose_target(self):
        def apply(data,win):
            if not data['model'] and not data['chip']:
                raise ValueError('Enter at least a battery part or controller.')
            self.target=data
            self.refresh()

        self.form('Match target • enter known values only',list(zip(fw.FIELDS,fw.LABELS)),apply,self.target)

    def rank(self):
        keys=sorted(self.rows,key=lambda k:fw.assess(self.rows[k],self.target).startswith('Conflict')*2+
                    fw.assess(self.rows[k],self.target).startswith('Incomplete'))
        for i,key in enumerate(keys):
            self.list.move(key,'',i)
        if keys:
            self.list.selection_set(keys[0])
            self.list.see(keys[0])

    def add(self,defaults=None):
        path=filedialog.askopenfilename(parent=self,title='Import local file • up to 32 MiB')
        if not path:
            return
        data=fw.read(path)
        result=fw.inspect(path,data)
        hits=fw.identify(fw.digest(data))
        known=fw.recognise(fw.digest(data))
        guess=fw.suggest(path,data)
        defaults=dict(defaults or {},**guess) if (hits or known) else dict(guess,**(defaults or {}))
        def save(meta,win):
            second=None
            if meta['kind'] in ('Original backup','Donor') and messagebox.askyesno('Confirm second read','Compare an independent second file now?',parent=win):
                second=filedialog.askopenfilename(parent=win,title='Independent second read')
                if not second:
                    return False
            i=self.store.add(path,meta,second,meta['expected'],fw.digest(data))
            self.clear()
            self.refresh(i)
        label='Known community image' if hits else ('Known file • '+known[0]['name']) if known else result
        self.form(label+' • '+Path(path).name,
                  [('kind','Category'),*zip(fw.FIELDS,fw.LABELS),('source','Source / job (required)'),('expected','Expected SHA-256 (optional)')],save,defaults)

    def save_capture(self,name,data,defaults=None,twice=False):
        """Save bytes another page captured. Same form and checks as Import file."""
        if self.store is None:
            self.open_store()
        result=fw.inspect(name,data)
        guess=fw.suggest(name,data)
        defaults=dict(defaults or {},**guess) if 'model' in guess else dict(guess,**(defaults or {}))
        def save(meta,win):
            i=self.store.add_data(name,data,meta,twice)
            self.clear()
            self.refresh(i)
            messagebox.showinfo('Firmware library',f'Saved as local record #{i}. Open Files → Firmware library to review it.',parent=win)
        self.form(('Two matching reads • ' if twice else '')+result+' • '+name,
                  [('kind','Category'),*zip(fw.FIELDS,fw.LABELS),('source','Source / job (required)')],save,defaults)

    def add_folder(self):
        folder=filedialog.askdirectory(parent=self,title='Folder with firmware or EEPROM files (subfolders are skipped)')
        if not folder:
            return
        added,known,unknown=self.store.import_folder(folder)
        self.clear()
        lines=[f'{added} new records from {folder}',f'{known} already in the library']
        if unknown:
            lines+=['',f'{len(unknown)} not recognised. Use Import file and enter their details:',*unknown]
        self.display('\n'.join(lines))


    def download_selected(self):
        """Fetch selected pinned community firmware into the private local archive."""
        r=self.current()
        if 'id' in r:
            raise ValueError('Already stored locally. Use Export copy to save another file.')
        if not r.get('download_url'):
            if messagebox.askyesno('Publisher download required',
                    'This entry is on a vendor page and cannot be fetched as a raw firmware asset here. Open the official page, complete any required sign-in/terms, then use Import file.',
                    parent=self):
                webbrowser.open(r['url'])
            return
        if getattr(self,'downloading',False):
            return
        if not messagebox.askyesno('Download community firmware',
                f"Download {r['model']} {r['version']} ({r['size']:,} bytes) from its pinned publisher asset and store it locally?\n\nExperimental/community firmware, not stock recovery. Verify exact MCU, AFE and PCB revision. The app will not flash it.",
                parent=self):
            return
        self.downloading=True
        result=queue.Queue()
        def fetch():
            try:
                result.put(fw.download_source(r))
            except Exception as exc:
                result.put(exc)
        def poll():
            if result.empty():
                self.after(150,poll)
                return
            self.downloading=False
            outcome=result.get()
            if isinstance(outcome,Exception):
                self.display('Download failed. No local record was created.\n'+str(outcome))
                return
            payload,publisher_verified=outcome
            meta={'kind':'Community image','model':r['model'],'chip':r['chip'],'version':r['version'],
                  'source':r['url'],'publisher_sha256_verified':publisher_verified}
            try:
                record_id=self.store.add_data(r['file'],payload,meta)
                self.refresh(record_id)
                self.display(f"Downloaded and stored as local record #{record_id}.\n{r['file']} • {len(payload):,} bytes\nLocal SHA-256: {fw.digest(payload)}\n"+
                    ('Publisher SHA-256 verified.' if publisher_verified else 'Publisher supplied no SHA-256; file size was verified only.')+
                    '\nNo firmware was executed or written to hardware.')
            except Exception as exc:
                self.display('Downloaded bytes were not added to the library.\n'+str(exc))
        self.display('Downloading from the pinned publisher asset. The file is stored only after size and available publisher checksum checks pass.')
        threading.Thread(target=fetch,daemon=True).start()
        self.after(150,poll)


    def fetch_starter(self):
        if getattr(self,'downloading',False):
            return
        if not messagebox.askyesno('Fetch starter','Download four VESC BMS images from the pinned upstream GitHub revision? About 330 KiB. No local files or device details will be sent. These are untested community images for specific VESC targets only.',parent=self):
            return
        self.downloading=True
        result=queue.Queue()
        def fetch():
            try:
                result.put(fw.download_starter())
            except Exception as e:
                result.put(str(e))
        def poll():
            if result.empty():
                self.after(150,poll)
                return
            self.downloading=False
            item=result.get()
            if isinstance(item,str):
                self.display('Download failed. Import the separate starter ZIP instead.\n'+item)
                return
            def finish():
                added=self.store.starter(item)
                self.clear()
                messagebox.showinfo('Firmware library',f'Checked four hashes. {added} new local VESC images.',parent=self)
            self.run(finish)
        self.display('Downloading the four pinned VESC builds. The library will change only after all four digests match.')
        threading.Thread(target=fetch,daemon=True).start()
        self.after(150,poll)

    def starter(self):
        path=filedialog.askopenfilename(parent=self,title='Select BMS_Starter_1.5.0.zip',filetypes=[('Starter collection','*.zip')])
        if path:
            added=self.store.starter(path)
            self.clear()
            messagebox.showinfo('Starter collection',f'{added} new VESC records. Existing hashes retained.',parent=self)

    def verify(self):
        r=self.current(True)
        data=self.store.fetch(r['sha256'])
        self.display('Stored SHA-256 verified • '+fw.inspect(r['file'],data)+'\n'+r['sha256']+'\nNo device compatibility test performed.')

    def compare(self):
        r=self.current(True)
        path=filedialog.askopenfilename(parent=self,title='Compare stored bytes with a local file')
        if path:
            data=fw.read(path)
            self.display(r['file']+'   /   '+Path(path).name+'\n'+fw.compare(self.store.fetch(r['sha256']),data)+
                         '\nStored SHA-256  '+r['sha256']+'\nOther SHA-256  '+fw.digest(data)+'\nRaw file comparison including headers and text formatting.')

    def link(self):
        r=self.current()
        if 'id' in r:
            hits=fw.identify(r['sha256'])
            if not hits:
                raise ValueError('Select a published source link. Local notes are never opened as URLs.')
            r=hits[0]
        webbrowser.open(r['url'])

    def review(self):
        r=self.current(True)
        data=self.store.fetch(r['sha256'])
        assessment=fw.assess(r,self.target)
        guidance='Stop. Resolve missing or conflicting identifiers before considering recovery.'
        if assessment.startswith('Metadata agrees'):
            guidance='Check the original backup, board revision, OEM procedure and independent validation before any external service.'
        if r['kind']=='OEM package':
            guidance='Review manufacturer applicability and signature. This package is not a raw backup.'
        if r['kind']=='Data flash / EEPROM':
            guidance='Configuration data only. Preserve the original calibration and unit-specific information.'
        if not r['paired'] and r['kind'] in ('Donor','Original backup'):
            guidance+=' A second matching read is missing.'
        if 'Warning' in r['checks']:
            guidance='Stop. Uniform data may indicate a failed read.'
        self.display('\n'.join(['1   Preserve the original • '+r['model']+' / '+r['file'],
             '2   SHA-256 verified • '+fw.inspect(r['file'],data),'3   '+assessment,'4   '+guidance,
             '5   Log external results and compare post-service measurements against the baseline.',
             'File review only. No write, PF clear, identity cloning or automatic approval.']))

    def log(self):
        r=self.current(True)
        def save(data,win):
            self.store.log(r['id'],data['outcome'],data['note'])
            self.details()
        self.form('Local history • '+r['model'],[('outcome','Outcome'),('note','Job / evidence')],save)

    def export(self):
        r=self.current(True)
        path=filedialog.asksaveasfilename(parent=self,title='Export to a new file',initialfile=r['file'])
        if path:
            self.store.export(r['sha256'],path)

    def backup(self):
        path=filedialog.asksaveasfilename(parent=self,title='Private database copy • select a new name',defaultextension='.sqlite3',initialfile='BMS-library-backup.sqlite3')
        if path:
            self.store.backup(path)
