"""Connection bar helpers. Refresh inventories USB only; Connect is always explicit."""
import os
from tkinter import ttk, messagebox
import tkinter as tk
import bms_profiles as p
import controller_catalog as c
import connection_catalog as cc
import bms_adapters as adapters
import hw_firmware as hw

class ConnectionUI:
    def build_connection(self):
        top=ttk.Frame(self.root,padding=(6,3))
        top.pack(fill='x')
        ttk.Label(top,text='Adapter').pack(side='left')
        self._adapter_cb=ttk.Combobox(top,textvariable=self.adapter_kind,width=38,state='readonly')
        self._adapter_cb.pack(side='left',padx=4)
        self._adapter_cb.bind('<<ComboboxSelected>>',lambda _:self.adapter_changed())
        self.connect_btn=ttk.Button(top,text='Connect',style='Accent.TButton',command=self.connect)
        self.connect_btn.pack(side='left',padx=2)
        self.disconnect_btn=ttk.Button(top,text='Disconnect',command=self.disconnect)
        self.disconnect_btn.pack(side='left',padx=2)
        self.test_btn=ttk.Button(top,text='Test',command=self.test_connection)
        self.test_btn.pack(side='left',padx=2)
        self.status=ttk.Label(top,text='not connected',foreground='#b45309',width=29,anchor='w')
        self.status.pack(side='left',padx=7)
        ttk.Checkbutton(top,variable=self.accepted,text='Authorised for this pack').pack(side='right')
        line=ttk.Frame(self.root,padding=(6,0,6,3))
        line.pack(fill='x')
        ttk.Label(line,text='Device / port').pack(side='left')
        self.connection_port=ttk.Combobox(line,width=25)
        self.connection_port.pack(side='left',padx=4)
        ttk.Button(line,text='Refresh',command=self.refresh_connection_devices).pack(side='left',padx=2)
        ttk.Button(line,text='Wiring / guide',command=self.connection_guide).pack(side='left',padx=2)
        self.connection_note=ttk.Label(line,foreground='#006c67',wraplength=520,justify='left')
        self.connection_note.pack(side='left',fill='x',expand=True,padx=4)

    def update_connection_options(self):
        rows=cc.options(self.profile.get())
        self._adapter_cb.configure(values=[cc.label(r) for r in rows])
        selected=next((row for row in rows if row[0]==self._kind()),rows[0] if rows else None)
        self._adapter_cb.set(cc.label(selected) if selected else '')
        self.adapter_changed()

    def adapter_changed(self):
        if self.adapter is not None:
            return
        self.connection_port.set('')
        self.connection_port.configure(values=())
        kind=self._kind()
        md=cc.mode(self.profile.get(),kind)
        self.status.configure(text='not connected' if md in ('native','simulation') else 'separate workflow',foreground='#b45309')
        self.connection_note.configure(text=cc.capabilities(self.profile.get(),kind)+' • '+cc.firmware(self.profile.get(),kind))
        self.connect_btn.configure(text={'native':'Connect','simulation':'Connect','workflow':'Open setup','external':'Open guide'}.get(md,'Connect'),
                                   state='normal' if md in ('native','simulation','workflow','external') else 'disabled')
        self.disconnect_btn.configure(state='disabled')
        self.test_btn.configure(state='disabled')
        self.connection_port.configure(state='normal' if kind in cc.SERIAL else 'disabled')
        if kind in cc.SERIAL:
            self.refresh_connection_devices()
        if hasattr(self,'reset_actions'):
            self.clear_pack_chips()
        if kind=='cp2112':
            self.refresh_connection_devices()

    def refresh_connection_devices(self):
        if self.adapter is not None:
            return
        kind=self._kind()
        if kind in cc.SERIAL:
            try:
                ports,why=hw.list_ports()
            except OSError as exc:
                ports,why=[],str(exc)
            self.connection_port.configure(values=[r['port']+' — '+r['desc'] for r in ports])
            if why:
                self.status.configure(text='port scan unavailable')
            elif not ports:
                self.status.configure(text='no serial ports detected')
            else:
                self.status.configure(text=f'{len(ports)} serial ports (verify)')
        elif kind=='cp2112':
            try:
                import hid
                found=hid.enumerate(0x10c4,0xea90)
                self.status.configure(text=f'{len(found)} CP2112 detected')
            except Exception:
                self.status.configure(text='HID inventory unavailable')
        elif kind=='ev2400':
            self.status.configure(text='TI runtime checked on connect')

    def session_buttons(self, connected):
        self._adapter_cb.configure(state='disabled' if connected else 'readonly')
        self.connection_port.configure(state='disabled' if connected or self._kind() not in cc.SERIAL else 'normal')
        self.connect_btn.configure(state='disabled' if connected else 'normal')
        self.disconnect_btn.configure(state='normal' if connected else 'disabled')
        self.test_btn.configure(state='normal' if connected else 'disabled')

    def selected_port(self):
        return self.connection_port.get().split(' — ')[0].strip()

    def connection_guide(self):
        kind=self._kind()
        if self.profile.get() in p.OFFLINE:
            return self.chip_guide()
        if kind in ('cp2112','usbiss','diy','obi'):
            self.go(self.wire_page)
            self.match_wire()
        else:
            self.chip_guide()

    def open_connection_workflow(self, kind):
        if kind=='obi':
            self.go(self.profile_frame)
            if self.selected_port():
                self.obi_port.set(self.selected_port())
        elif kind=='os':
            from laptop_battery import open_reader
            open_reader(self.root)
        elif kind=='pickit':
            self.open_wizard()
        elif kind=='m18':
            import webbrowser
            webbrowser.open('https://github.com/mnh-jansson/m18-protocol')
        elif kind in ('uart','rs485','csv'):
            if self.profile.get()==p.CUSTOM:
                self.go(self.profile_frame)
                return
            self.open_smart()
            if self.ev is not None and self.ev.winfo_manager():
                import ev_links
                self.ev.fields[0].set(ev_links.UART if kind=='uart' else 'RS-485' if kind=='rs485' else 'USB serial')
                if kind=='csv':
                    self.ev.fields[1].set(ev_links.CSV)
                elif self.profile.get()=='Generic BMS':
                    self.ev.fields[1].set(ev_links.RTU)
                self.ev.fields[2].set(self.selected_port())
        else:
            self.chip_guide()

    def test_connection(self):
        if not self.adapter or self.controller_busy():
            return
        try:
            detail=self.adapter.probe().get('detail','adapter responds')
            if self.profile.get() in p.OFFLINE:
                result='Adapter responds. I²C service uses its own pre-checks.'
            elif isinstance(self.adapter,adapters.SimAdapter):
                result=f'Simulated voltage {self.adapter.read_word(0x09)} mV'
            elif messagebox.askyesno('Connection test','Confirm the wired pack uses SBS at 0x0B. Read Voltage once?'):
                result=f'SBS Voltage {self.adapter.read_word(0x09)} mV'
            else:
                result='Adapter responds. No pack query sent.'
            messagebox.showinfo('Connection test',detail+'\n'+result+'\nThis does not verify the controller or board revision.')
        except Exception as exc:
            self.status.configure(text='communication error',foreground='#b45309')
            messagebox.showerror('Connection test',str(exc))
