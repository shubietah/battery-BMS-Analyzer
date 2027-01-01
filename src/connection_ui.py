"""Connection bar helpers. Refresh inventories USB only; Connect is always explicit."""
import os
import threading
import bms_obi as obi
from tkinter import ttk, messagebox
import tkinter as tk
import bms_profiles as p
import controller_catalog as c
import connection_catalog as cc
import bms_adapters as adapters
import hw_firmware as hw

class ConnectionUI:
    def build_connection(self, top_parent=None, line_parent=None, status_parent=None):
        """Top bar (adapter, Connect, Disconnect, Test, status) and the device/port row (Connection setup page)."""
        self.obi_verified = None
        top=ttk.Frame(top_parent or self.root,padding=(0,0,0,0))
        top.pack(side='left',fill='x',expand=True)
        ttk.Label(top,text='Adapter').pack(side='left')
        self._adapter_cb=ttk.Combobox(top,textvariable=self.adapter_kind,width=34,state='readonly')
        self._adapter_cb.pack(side='left',padx=4)
        self._adapter_cb.bind('<<ComboboxSelected>>',lambda _:self.adapter_changed())
        self.connect_btn=ttk.Button(top,text='Connect',style='Accent.TButton',command=self.connect)
        self.connect_btn.pack(side='left',padx=2)
        self.disconnect_btn=ttk.Button(top,text='Disconnect',command=self.disconnect)
        self.disconnect_btn.pack(side='left',padx=2)
        self.test_btn=ttk.Button(top,text='Test',command=self.test_connection)
        self.test_btn.pack(side='left',padx=2)
        where=status_parent or top
        self.status=ttk.Label(where,text='not connected',foreground='#b45309',width=24,anchor='w')
        self.status.pack(side='left',padx=(0 if status_parent else 7,7))
        ttk.Checkbutton(where,variable=self.accepted,text='Authorised').pack(side='left',padx=(6,0))
        line=ttk.Frame(line_parent or self.root,padding=(0,4,0,0))
        line.pack(fill='x')
        ttk.Label(line,text='Device / port').pack(side='left')
        self.connection_port=ttk.Combobox(line,width=30)
        self.connection_port.pack(side='left',padx=4)
        ttk.Button(line,text='Refresh',command=self.refresh_connection_devices).pack(side='left',padx=2)
        ttk.Button(line,text='Detect USB',command=self.detect_usb_adapter).pack(side='left',padx=2)
        ttk.Button(line,text='Wiring / guide',command=self.connection_guide).pack(side='left',padx=2)
        self.connection_note=ttk.Label(line_parent or line,foreground='#006c67',wraplength=680,justify='left')
        self.connection_note.pack(side='top' if line_parent else 'left',fill='x',expand=True,padx=4,pady=(6,0) if line_parent else 0)

    def update_connection_options(self):
        rows=cc.options(self.profile.get())
        import theme
        if not theme.show_simulator():
            rows=[r for r in rows if r[0]!='sim'] or rows
        self._adapter_cb.configure(values=[cc.label(r) for r in rows])
        selected=next((row for row in rows if row[0]==self._kind()),rows[0] if rows else None)
        self._adapter_cb.set(cc.label(selected) if selected else '')
        self.adapter_changed()

    def adapter_changed(self):
        if self.adapter is not None or self.obi_verified:
            return
        self.connection_port.set('')
        self.connection_port.configure(values=())
        kind=self._kind()
        md=cc.mode(self.profile.get(),kind)
        self.status.configure(text='not connected' if md in ('native','simulation') else 'separate workflow',foreground='#b45309')
        self.connection_note.configure(text=cc.capabilities(self.profile.get(),kind)+' • '+cc.firmware(self.profile.get(),kind))
        self.connect_btn.configure(text='Connect' if kind=='obi' else {'native':'Connect','simulation':'Connect','workflow':'Open setup','external':'Open guide'}.get(md,'Connect'),
                                   state='normal' if md in ('native','simulation','workflow','external') else 'disabled')
        self.disconnect_btn.configure(state='disabled')
        self.test_btn.configure(state='disabled')
        self.connection_port.configure(state='normal' if kind in (*cc.SERIAL,'cp2112') else 'disabled')
        if kind in cc.SERIAL:
            self.refresh_connection_devices()
        if hasattr(self,'reset_actions'):
            self.clear_pack_chips()
        if kind in ('cp2112','mcp2221','ev2400'):
            self.refresh_connection_devices()

    def refresh_connection_devices(self):
        if self.adapter is not None or self.obi_verified or self.board_busy:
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
                candidates=[r for r in ports if r.get('board')]
                if kind=='obi' and len(candidates)==1 and not self.selected_port():
                    r=candidates[0]
                    self.connection_port.set(r['port']+' — '+r['desc'])
                    self.status.configure(text='USB candidate (verify)')
                else:
                    self.status.configure(text=f'{len(ports)} serial ports (verify)')
        elif kind=='cp2112':
            try:
                from hw_adapters import enumerate_cp2112
                found=enumerate_cp2112()
                labels = ['%04X:%04X — %s' % (r['vendor_id'],r['product_id'],r.get('product_string') or 'CP2112 candidate') for r in found]
                self.connection_port.configure(values=labels)
                if len(labels)==1 and not self.selected_port():
                    self.connection_port.set(labels[0])
                self.status.configure(text=f'{len(found)} CP2112 candidates' if found else 'Enter adapter VID:PID')
            except Exception:
                self.status.configure(text='HID inventory unavailable')
        elif kind=='mcp2221':
            try:
                from mcp2221a import enumerate_mcp2221
                found=enumerate_mcp2221()
                self.status.configure(text=f'{len(found)} MCP2221(A) candidates')
            except Exception:
                self.status.configure(text='HID inventory unavailable')
        elif kind=='ev2400':
            try:
                from hw_adapters import enumerate_ti_candidates
                found=enumerate_ti_candidates()
                self.status.configure(text=f'{len(found)} TI USB candidates; runtime on connect')
            except Exception:
                self.status.configure(text='TI runtime checked on connect')

    def detect_usb_adapter(self):
        """Inventory only; never connect or send commands automatically."""
        if self.adapter is not None or self.obi_verified or self.board_busy:
            return
        from hw_adapters import enumerate_cp2112, enumerate_ti_candidates
        from mcp2221a import enumerate_mcp2221
        allowed = {r[0]: r for r in cc.options(self.profile.get())}
        candidates=[]
        try:
            for kind, scan in (('cp2112',enumerate_cp2112),('mcp2221',enumerate_mcp2221),
                               ('ev2400',enumerate_ti_candidates)):
                if kind in allowed:
                    for item in scan():
                        # TI makes other devices; only a named EV adapter is auto-selected.
                        if kind=='ev2400' and not any(x in str(item.get('product_string') or '').upper() for x in ('EV2400','EV2300')):
                            continue
                        candidates.append(kind)
        except Exception as exc:
            return messagebox.showinfo('USB inventory',str(exc))
        if len(candidates)==1:
            self._adapter_cb.set(cc.label(allowed[candidates[0]]))
            self.adapter_changed()
        elif candidates:
            messagebox.showinfo('USB inventory','Multiple candidates: '+', '.join(candidates)+'. Select one manually.')
        else:
            messagebox.showinfo('USB inventory','No named supported HID adapter detected. TI runtime and serial adapters can still be selected manually.')

    def session_buttons(self, connected):
        self._adapter_cb.configure(state='disabled' if connected else 'readonly')
        self.connection_port.configure(state='disabled' if connected or self._kind() not in (*cc.SERIAL,'cp2112') else 'normal')
        self.connect_btn.configure(state='disabled' if connected else 'normal')
        self.disconnect_btn.configure(state='normal' if connected else 'disabled')
        self.test_btn.configure(state='normal' if connected else 'disabled')

    def selected_port(self):
        return self.connection_port.get().split(' — ')[0].strip()

    def connection_guide(self):
        kind=self._kind()
        if self.profile.get() in p.OFFLINE:
            return self.chip_guide()
        if kind in ('cp2112','mcp2221','usbiss','diy','obi','ev2400'):
            self.go(self.wire_page)
            self.match_wire()
        else:
            self.chip_guide()

    def open_connection_workflow(self, kind):
        if kind=='obi':
            return self.connect_obi()
        elif kind=='os':
            from laptop_battery import open_reader
            open_reader(self.root, notify=self._notify_found)
        elif kind=='pickit':
            self.open_wizard()
        elif kind=='dyson':
            self.go(self.profile_frame)
            self.run_dyson()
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

    def clear_obi_connection(self):
        """OBI uses transaction-scoped serial handles, never a shared SBS adapter."""
        self.obi_verified = None
        self.clear_pack_chips()
        self.session_buttons(False)
        self.status.configure(text='not connected',foreground='#b45309')
        self.connection_note.configure(text=cc.capabilities(p.MAKITA,'obi')+' • '+cc.firmware(p.MAKITA,'obi'))

    def connect_obi(self, retest=False):
        port=self.selected_port()
        if self.controller_busy() or not port or self.adapter:
            return messagebox.showinfo('Makita','Select the idle ArduinoOBI fixture port first.')
        if retest and self.obi_verified != port:
            return self.clear_obi_connection()
        if not retest and not messagebox.askyesno('Makita','Confirm the dedicated ArduinoOBI LXT fixture on '+port+'? Only the bridge firmware version is requested.'):
            return
        self.clear_pack_chips()
        self.board_busy=True
        self.session_buttons(True)
        self.disconnect_btn.configure(state='disabled')
        self.test_btn.configure(state='disabled')
        self.status.configure(text='checking OBI adapter…',foreground='#b45309')
        def worker():
            try:
                version=obi.read(port,version_only=True)
                error=None
            except Exception as exc:
                version=None
                error=str(exc)
            def finish():
                self.board_busy=False
                if version is None:
                    self.clear_obi_connection()
                    self.status.configure(text='connection error',foreground='#b45309')
                    self.profile_output('No valid ArduinoOBI response. '+error)
                    return
                self.obi_verified=port
                self.session_buttons(True)
                self.status.configure(text='OBI adapter verified',foreground='#15803d')
                self.connection_note.configure(text=port+' • ArduinoOBI '+version+' • port released; Read LXT checks the pack')
                self.wz_reset()
                if self.nav.shown != self.wizard_page:
                    self.go(self.profile_frame)
                self.profile_output('ArduinoOBI firmware '+version+' on '+port+'. Adapter verified; battery not yet read.')
            self._post(finish)
        threading.Thread(target=worker,daemon=True).start()

    def test_connection(self):
        if self._kind()=='obi':
            if self.obi_verified:
                return self.connect_obi(retest=True)
            return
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
