"""Presentation of existing SBS samples and local pack references."""
import time
import tkinter as tk
from tkinter import ttk, messagebox
from tkinter.scrolledtext import ScrolledText
import bms_sbs as sbs
import bms_pinout as pins
import bms_profiles as profiles
from bms_adapters import SimAdapter

INK, TEAL, BLUE, SLATE = "#16334a", "#00756a", "#215eaa", "#476078"
EMPTY = "—"
GROUPS = [
    ("Pack identity", [("ManufacturerName","Maker"),("DeviceName","Device"),("DeviceChemistry","Chemistry"),
        ("SerialNumber","Serial"),("ManufactureDate","Built"),("SpecificationInfo","SBS spec raw"),("gauge_hint","Gauge ID"),("gauge_confidence","ID confidence"),("device_type","TI device ID"),("gauge_firmware","Gauge firmware")]),
    ("Capacity", [("DesignCapacity","Design"),("FullChargeCapacity","Full charge"),("RemainingCapacity","Remaining"),
        ("DesignVoltage","Rated voltage"),("CycleCount","Cycle count"),("capacity_mode","Capacity mode"),("RemainingCapacityAlarm","Capacity alarm")]),
    ("Cell readings",[(f"Cell{i}Voltage",f"Cell {i}") for i in range(1,5)]+[("spread","Spread"),("cell_check","Cell mapping")])
]
LIVE = [("Voltage","Voltage"),("Current","Current"),("AverageCurrent","Avg. current"),
        ("Temperature","Temp."),("AbsoluteStateOfCharge","Absolute SOC")]
CHARGE = [("ChargingVoltage","Requested V"),("ChargingCurrent","Requested I"),
          ("RunTimeToEmpty","Runtime"),("AverageTimeToFull","Time to full"),("AverageTimeToEmpty","Avg. time empty"),("MaxError","Max error")]


def values(rows):
    good = {r["name"]:r for r in rows if r["ok"] and
            (r["raw"] != 65535 or r["kind"] == "sword")}
    def number(k):
        return good.get(k,{}).get("value")
    result = {}
    mode = number("BatteryMode")
    cells, cell_note = sbs.cell_check(rows)
    valid_cells = {i for i, _ in cells}
    for name,row in good.items():
        v = row["value"]
        if v is None or v == "" or (row["kind"]=="cell" and name not in {"Cell%dVoltage" % i for i in valid_cells}):
            continue
        if name == "RelativeStateOfCharge" and not 0 <= v <= 100:
            continue
        if name == "AbsoluteStateOfCharge" and v > 100:
            continue
        unit = row["unit"]
        if unit == "minutes":
            unit = "min"
        if unit == "mAh":
            unit = "raw" if mode is None else ("×10 mWh" if mode & 0x8000 else "mAh")
        if unit in ("number","count","d-m-y"):
            unit = ""
        result[name] = (row["text"]+" "+unit).strip()
    if "Voltage" in result:
        result["Voltage"] = "%.3f V" % (number("Voltage")/1000)
    if "Temperature" in result:
        result["Temperature"] = "%.1f °C" % number("Temperature")
    if good:
        result["cell_check"] = cell_note
    if cells:
        mv = [v for _, v in cells]
        result["spread"] = "%d mV" % (max(mv)-min(mv))
    if mode is not None:
        result["capacity_mode"] = "10 mWh" if mode & 0x8000 else "mAh"
    if result.get("DeviceName"):
        result["gauge_hint"], result["gauge_confidence"] = controller_hint(result["DeviceName"])
    health = sbs.health_estimate(number("FullChargeCapacity"),number("DesignCapacity"))["pct"]
    if health is not None:
        result["health"] = "%.1f %%" % health
    status = number("BatteryStatus")
    if status is not None:
        flags = sbs.set_flags(status,sbs.STATUS_BITS)
        result["flags"] = "0x%04X   %s   •   SBS %s" % (status,", ".join(flags) or "No flags",sbs.SBS_ERRORS.get(status&15,"unknown"))
    return result


def controller_hint(device, chip_rows=None):
    """A standard SBS DeviceName is a hint, never verified silicon identity."""
    try:
        if chip_rows is None:
            chip_rows = pins.load_chips()
        rec = pins.find_chip(chip_rows, device)
    except (OSError, ValueError):
        rec = None
    if rec:
        return rec["chip"], "Database hint only"
    name = profiles.suggest(device)
    if name and name not in profiles.GENERIC:
        return name, "DeviceName hint only"
    return "Unknown", "Chip not confirmed"


class PackView:
    def _tab_read(self,nb):
        page = self.summary_page = ttk.Frame(nb,padding=6)
        nb.add(page,text="Summary")
        tools = ttk.Frame(page)
        tools.pack(fill="x",pady=(0,4))
        self.live_btn = ttk.Button(tools,text="Find battery",style="Accent.TButton",command=self.toggle_live)
        self.live_btn.pack(side="left")
        self.single_btn = ttk.Button(tools,text="Read all",style="Accent.TButton",command=self.do_read)
        self.single_btn.pack(side="left",padx=4)
        self.sound = tk.BooleanVar(value=True)
        ttk.Checkbutton(tools,text="Beep",variable=self.sound).pack(side="left",padx=5)

        self.sample = ttk.Label(page,foreground=SLATE)
        self.sample.pack(fill="x",padx=4)
        self.firmware_identity_label = ttk.Label(page, text="Firmware identity: waiting for battery reading", wraplength=700)
        self.firmware_identity_label.pack(fill="x",padx=4)
        self.firmware_lookup_label = ttk.Label(page, text="Global library: waiting for a physical battery reading", wraplength=700, foreground=SLATE)
        self.firmware_lookup_label.pack(fill="x",padx=4)
        actions = ttk.Frame(page)
        actions.pack(fill="x",pady=(0,3))
        ttk.Button(actions,text="Identify chip…",command=self.reg_chip).pack(side="left")
        ttk.Button(actions,text="Read lock…",command=self.overview_read_lock).pack(side="left",padx=4)
        ttk.Button(actions,text="Laptop pinout",command=self.open_laptop).pack(side="left",padx=4)
        ttk.Button(actions,text="Pinout finder",command=lambda: __import__("pinout_finder_ui").open_finder(self)).pack(side="left",padx=4)
        self.fields,self.bars = {},{}
        bottom = tk.Frame(page,bg="#dceaf2",padx=9,pady=5)
        bottom.pack(side="bottom",fill="x",padx=3,pady=(3,0))
        tk.Label(bottom,text="SBS status",bg="#dceaf2",fg=INK,font=("TkDefaultFont",10,"bold")).pack(side="left")
        self.fields["flags"] = tk.Label(bottom,bg="#dceaf2",fg=INK)
        self.fields["flags"].pack(side="left",fill="x",expand=True,padx=9)
        bottom.bind("<Configure>",lambda e:self.fields["flags"].configure(wraplength=max(100,e.width-110)))
        status_bar = ttk.Frame(page)
        status_bar.pack(side="bottom",fill="x",padx=3,pady=(3,0))
        self.overview_status = {}
        for key, label in (("lock", "Security: unknown"), ("pf", "PF: unknown")):
            self.overview_status[key] = ttk.Label(status_bar, text=label)
            self.overview_status[key].pack(side="left",padx=(0,12))

        viewport = ttk.Frame(page)
        viewport.pack(fill="both",expand=True)
        canvas = tk.Canvas(viewport,highlightthickness=0,bg="#f1f6f9",width=1,height=1)
        scroll = ttk.Scrollbar(viewport,orient="vertical",command=canvas.yview)
        scroll.pack(side="right",fill="y")
        canvas.pack(side="left",fill="both",expand=True)
        canvas.configure(yscrollcommand=scroll.set)
        blocks = ttk.Frame(canvas)
        window = canvas.create_window(0,0,window=blocks,anchor="nw")
        blocks.bind("<Configure>",lambda _:canvas.configure(scrollregion=canvas.bbox("all")))
        panels = []
        def reflow(event):
            canvas.itemconfigure(window,width=event.width)
            columns = 3 if event.width >= 1080 else 2 if event.width >= 620 else 1
            for col in range(3):
                blocks.columnconfigure(col,weight=1 if col < columns else 0,uniform="group" if col < columns else "")
            for i,panel in enumerate(panels):
                panel.grid(row=i//columns,column=i%columns,sticky="nsew",padx=2,pady=2)
        canvas.bind("<Configure>",reflow)

        def group(column,row,title,items,span=1):
            panel = tk.Frame(blocks,bg="white",padx=6,pady=3)
            panels.append(panel)
            panel.columnconfigure(1,weight=1)
            tk.Label(panel,text=title,bg="white",fg=TEAL,font=("TkDefaultFont",10,"bold")).grid(row=0,column=0,columnspan=2,sticky="w",pady=2)
            for j,(key,label) in enumerate(items,1):
                panel.rowconfigure(j,weight=1)
                shade = "#eff5f9" if j%2 else "white"
                tk.Label(panel,text=label,anchor="w",bg=shade,fg=SLATE,padx=3).grid(row=j,column=0,sticky="nsew")
                field = tk.Label(panel,bg=shade,fg=INK,anchor="e",wraplength=150,justify="right",padx=3,font=("TkDefaultFont",10,"bold"))
                field.grid(row=j,column=1,sticky="nsew")
                self.fields[key] = field
        group(0,0,"Live data",LIVE)
        group(1,0,*GROUPS[0])
        group(1,1,*GROUPS[1])
        group(2,0,*GROUPS[2])
        group(0,1,"Charge & runtime",CHARGE)
        self.cells_chart = tk.Canvas(blocks,bg="white",height=95,width=100,highlightthickness=0)
        panels.append(self.cells_chart)
        self.cells_chart.bind("<Configure>",lambda _:self.draw_bars())
        rail = tk.Frame(blocks,bg="white")
        panels.append(rail)
        rail.rowconfigure(2,weight=1)
        for i,(key,title,color,desc) in enumerate((("RelativeStateOfCharge","SOC",TEAL,"Charge"),("health","SOH",BLUE,"Estimate"))):
            rail.columnconfigure(i,weight=1,uniform="bar")
            tk.Label(rail,text=title,bg="white",fg=INK,font=("TkDefaultFont",11,"bold")).grid(row=0,column=i,pady=(9,0))
            self.fields[key] = tk.Label(rail,bg="white",fg=color,font=("TkDefaultFont",11,"bold"))
            self.fields[key].grid(row=1,column=i)
            bar = self.bars[key] = tk.Canvas(rail,bg="white",width=45,height=90,highlightthickness=0)
            bar.grid(row=2,column=i,sticky="nsew",pady=4)
            bar.bind("<Configure>",lambda _:self.draw_bars())
            tk.Label(rail,text=desc,bg="white",fg=SLATE,font=("TkDefaultFont",9)).grid(row=3,column=i,pady=(0,8))
        # Health and charge belong beside the first live readings, not below
        # the technical fields. The panel order applies at all window widths.
        panels.remove(rail)
        panels.insert(1,rail)
        panels.remove(self.cells_chart)
        panels.insert(5,self.cells_chart)
        self.show_sample([])

    def overview_read_lock(self):
        if self.profile.get() != profiles.DEFAULT:
            return messagebox.showinfo("Lock status", "SBS does not report security or permanent failure. Identify the exact gauge and use its documented access-status reader in BMS profiles when supported.")
        if not self.profile_ready():
            return
        if not messagebox.askyesno("Lock status", "Is the controller independently verified as the selected TI BQ40Z50-family gauge? Read its documented security status only; no unlock or reset.", default="no"):
            return
        self.do_lock()

    def open_laptop(self):
        self.go(self.laptop_page)

    def toggle_live(self):
        """Find battery: search until the pack answers, beep once, read every register, stop."""
        if not self.reg_cont.get() and self.offline_profile():
            return self.show_profiles()
        if not self.reg_cont.get():
            self.find_once = True
        self.reg_cont.set(not self.reg_cont.get())
        self.reg_toggle()

    def offline_profile(self):
        return self.profile.get() in (*profiles.NO_SBS,*profiles.OFFLINE)

    def do_read(self):
        if self.offline_profile():
            return self.show_profiles()
        if not self.reg_cont.get():
            self.reg_once()

    def draw_bars(self):
        import theme as _t
        dark = _t.P["name"] == "dark"
        track = _t.P["track"] if dark else "#e3ecf2"
        ink, slate = (_t.P["text"], _t.P["text2"]) if dark else (INK, SLATE)
        for key,bar in self.bars.items():
            if dark and bar.cget("bg") != _t.P["card"]:
                bar.configure(bg=_t.P["card"])
            bar.delete("all")
            text = self.fields[key].cget("text")
            pct = min(100,float(text.split()[0])) if text.endswith("%") else 0
            mid = bar.winfo_width()/2
            w = min(21,mid-6)
            step = max(1,(bar.winfo_height()-8)/20)
            color = TEAL if key!="health" else BLUE
            for i in range(20):
                y = 4+(19-i)*step
                bar.create_rectangle(mid-w,y,mid+w,y+step-1,fill=track,outline="")
                fill = min(1,max(0,pct/5-i))
                if fill:
                    bar.create_rectangle(mid-w,y+(step-1)*(1-fill),mid+w,y+step-1,fill=color,outline="")
        chart = self.cells_chart
        if dark and chart.cget("bg") != _t.P["card"]:
            chart.configure(bg=_t.P["card"])
        chart.delete("all")
        w,h = chart.winfo_width(),chart.winfo_height()
        chart.create_text(9,15,text="Cell voltage  /  mV",anchor="w",fill=TEAL,font=("TkDefaultFont",10,"bold"))
        readings = [self.fields[f"Cell{i}Voltage"].cget("text") for i in range(1,5)]
        levels = [int(r.split()[0]) if r.endswith("mV") else 0 for r in readings]
        scale = max(4500,*levels)
        for i,mv in enumerate(levels):
            y = 28+(h-28)*(i+.5)/4
            chart.create_text(9,y,text=f"C{i+1}",anchor="w",fill=slate)
            chart.create_text(w-8,y,text=str(mv) if mv else EMPTY,anchor="e",fill=ink)
            right = max(35,w-64)
            chart.create_rectangle(35,y-4,right,y+4,fill=track,outline="")
            if mv:
                chart.create_rectangle(35,y-4,35+(right-35)*mv/scale,y+4,fill="#3685ab",outline="")

    def global_lookup(self, observed):
        """Automatic global-library lookup on a physical read. Fails closed: an incomplete identity is not sent."""
        import threading
        import fw_contrib
        key = tuple(sorted(observed.items()))
        if getattr(self, "_lookup_key", None) == key:
            return
        self._lookup_key = key
        observed.setdefault("kind", "gauge_firmware")
        first = fw_contrib.lookup(observed, opener=lambda *a, **k: (_ for _ in ()).throw(OSError("deferred")))
        if first["state"] == "incomplete":
            self._show_lookup("Global library: no lookup; identity incomplete (missing " + ", ".join(first["missing"]) +
                              "). Unknown identity never matches firmware.")
            return

        def work():
            r = fw_contrib.lookup(observed)
            try:
                self.root.after(0, lambda: self._show_lookup(self._lookup_text(r)))
            except RuntimeError:
                pass
        threading.Thread(target=work, daemon=True).start()
        self._show_lookup("Global library: checking reviewed candidates…")

    @staticmethod
    def _lookup_text(r):
        if r["state"] != "checked":
            return "Global library: %s (%s). Local library unaffected." % (r["state"], r.get("error", ""))
        exact = [c for c in r["candidates"] if c["state"] == "metadata_match"]
        return ("Global library: %d reviewed candidate(s), %d with every identity field matching. No candidate "
                "authorizes programming; back up, check electrically and verify readback first." %
                (len(r["candidates"]), len(exact)))

    def _show_lookup(self, text):
        label = getattr(self, "firmware_lookup_label", None)
        if label is not None:
            label.configure(text=text)
        self.firmware_lookup_text = text

    def show_sample(self,rows):
        result = values(rows)
        identity = getattr(self,"pack_identity",{})
        if (result.get("DeviceName") and result.get("SerialNumber") and
                identity.get("model") == result["DeviceName"] and identity.get("serial") == result["SerialNumber"]):
            result["device_type"] = identity.get("device_type") or EMPTY
            result["gauge_firmware"] = identity.get("version") or EMPTY
        # Only report observed identity; SBS device name is not a controller ID.
        self.firmware_observed = {}
        if result and not isinstance(self.adapter,SimAdapter):
            for field,key in (("manufacturer","ManufacturerName"),("battery_model","DeviceName"),("chemistry","DeviceChemistry"),("firmware_version","gauge_firmware")):
                value = result.get(key)
                if value and value != EMPTY:
                    self.firmware_observed[field] = str(value)
            device_type = result.get("device_type")
            if device_type and device_type != EMPTY:
                self.firmware_observed["controller"] = str(device_type)   # from read-only chip identification
        if hasattr(self,"firmware_identity_label"):
            observed = self.firmware_observed
            self.firmware_identity_label.configure(text=(
                "Firmware identity: "+observed.get("battery_model","unknown model")+
                " | version: "+observed.get("firmware_version","unknown")+
                " | controller and compatibility require verification"
                if observed else "Firmware identity: no verified physical battery reading"))
            if observed:
                self.global_lookup(dict(observed))
        for name,field in self.fields.items():
            field.config(text=result.get(name,EMPTY))
        self.draw_bars()
        self.update_cells_chip(result)
        if not result:
            self.set_chip("lock", "Security: —")
            self.set_chip("pf", "PF: —")
        if self.offline_profile():
            msg = "Dedicated reader required • Read all opens BMS profiles"
        elif not rows:
            msg = "SBS  •  Waiting for a reading"
        else:
            source = "SIMULATED" if isinstance(self.adapter,SimAdapter) else "SBS"
            msg = source+"  •  "+time.strftime("%H:%M:%S")+("  •  No data" if not result else "")
        if rows and self.reg_cont.get():
            msg = ("SIMULATED" if isinstance(self.adapter,SimAdapter) else "Battery found") + "  •  Live  •  " + time.strftime("%H:%M:%S")
        self.sample.config(text=msg,foreground=TEAL if rows and self.reg_cont.get() else SLATE)

    def _laptop_tab(self,nb):
        f = self.laptop_page = ttk.Frame(nb,padding=10)
        nb.add(f,text="Laptop connectors")
        bar = ttk.Frame(f)
        bar.pack(fill="x")
        self.filter_part = tk.StringVar()
        ttk.Label(bar,text="Filter").pack(side="left")
        ttk.Entry(bar,textvariable=self.filter_part,width=14).pack(side="left",padx=4)
        self.filter_part.trace_add("write",lambda *_:self.reload_packs())
        self.pack_pick = ttk.Combobox(bar,width=32,state="readonly")
        self.pack_pick.pack(side="left")
        self.pack_pick.bind("<<ComboboxSelected>>",self.draw_connector)
        self.reverse = tk.BooleanVar()
        ttk.Checkbutton(bar,text="Mirror view",variable=self.reverse,command=self.draw_connector).pack(side="left",padx=6)
        ttk.Button(bar,text="Reload",command=self.reload_packs).pack(side="left")
        ttk.Button(bar,text="Search / add",command=lambda:(self.main_nb.select(self.tool_tabs),self.tool_tabs.select(self.pinout_page))).pack(side="left",padx=4)
        self.conn = tk.Canvas(f,height=149,bg="white",highlightthickness=0)
        self.conn.pack(fill="x",pady=8)
        self.conn.bind("<Configure>",self.draw_connector)
        self.details = ScrolledText(f,height=6,wrap="word",padx=8,pady=5,font="TkDefaultFont")
        self.details.pack(fill="both",expand=True)
        self.details.tag_configure("warning",foreground="#913b12")
        self.reload_packs()

    def reload_packs(self):
        needle = pins._norm(self.filter_part.get())
        self.pack_rows = [r for r in pins.load_pinouts() if needle in pins._norm(r["brand"]+r["part"]+r["note"])]
        self.pack_rows.sort(key=lambda r:(r["brand"].casefold(), r["part"].casefold()))
        self.pack_pick["values"] = [f"Select pack   •   {len(self.pack_rows)} records"] + [
            f"{r['brand']}   {r['part']}   ({r['pins']} pin)   {r['source']}" for r in self.pack_rows]
        self.pack_pick.current(0)
        self.draw_connector()

    def draw_connector(self,event=None):
        c = self.conn
        c.delete("all")
        w = max(c.winfo_width(),550)
        info = self.details
        info.config(state="normal")
        info.delete("1.0","end")
        info.insert("end","Unverified reference • Confirm the exact pack, pin 1 and viewing side from its service documentation. Never rely on pin count. Leave pack power, temperature, enable and unknown contacts disconnected from the reader.\n\n","warning")
        idx = self.pack_pick.current()-1
        if idx < 0:
            self.reverse.set(False)
            c.create_text(w/2,24,text="Common laptop SMBus signals   /   No physical order implied",fill=INK,font=("TkDefaultFont",11,"bold"))
            for i,(label,signal,color) in enumerate([("Data","D  /  SDA",TEAL),("Clock","C  /  SCL",BLUE),("Reference","GND  /  VSS",SLATE)]):
                x = (i+.5)*w/3
                c.create_rectangle(x-w*.145,50,x+w*.145,127,fill="#eff5fa",outline="")
                c.create_text(x,73,text=label,fill=SLATE)
                c.create_text(x,101,text=signal,fill=color,font=("TkDefaultFont",13,"bold"))
            info.insert("end","Choose a pack above to review its numbered contacts. Entries come from the community database and your local file. The connector face may be reversed relative to the cable side.")
        else:
            r = self.pack_rows[idx]
            try:
                p = pins.parse_pinout(r["pinout"],r["pins"] or None)
                if not 1 <= p["pins"] <= 20:
                    raise ValueError("Use the text lookup for more than 20 positions.")
                n = p["pins"]
                step = min(84,(w-46)/n)
                c.create_text(w/2,19,text="Pin 1 at "+("right • mirrored" if self.reverse.get() else "left • numbering order")+"   /   Physical orientation unverified",fill=SLATE)
                for pos in range(n):
                    num = n-pos if self.reverse.get() else pos+1
                    sym = p["map"].get(num,"?")
                    x = w/2 + (pos-(n-1)/2)*step
                    color = {"D":TEAL,"C":BLUE,"-":INK,"+":"#a43e28"}.get(sym,SLATE)
                    c.create_rectangle(x-step*.44,42,x+step*.44,105,fill=color,outline="")
                    c.create_text(x,59,text=str(num),fill="white")
                    c.create_text(x,84,text=sym,fill="white",font=("TkDefaultFont",13,"bold"))
                c.create_text(w/2,129,text="− Ground     + Pack voltage     D Data     C Clock     T Temperature     E Enable     X Gap     ? Unknown",fill=INK)
                info.insert("end",r["note"]+"\n")
                if "TC030" in r["part"]:
                    info.insert("end","Conflicting 8 and 9 contact reports for Dell TC030. Do not use without exact revision confirmation.\n","warning")
                if "9T119" in r["part"]:
                    info.insert("end","Conflicting records for Dell 9T119. Confirm the revision before use.\n","warning")
                info.insert("end","\n".join(p["warnings"] or [pins.hookup(p)]))
            except ValueError as exc:
                info.insert("end",str(exc))
        info.config(state="disabled")
