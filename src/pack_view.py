"""Presentation of existing SBS samples and local pack references."""
import time
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText
import bms_sbs as sbs
import bms_pinout as pins
import bms_profiles as profiles
from bms_adapters import SimAdapter

INK, TEAL, BLUE, SLATE = "#16334a", "#00756a", "#215eaa", "#476078"
EMPTY = "—"
GROUPS = [
    ("Pack identity", [("ManufacturerName","Maker"),("DeviceName","Device"),("DeviceChemistry","Chemistry"),
        ("SerialNumber","Serial"),("ManufactureDate","Built")]),
    ("Capacity", [("DesignCapacity","Design"),("FullChargeCapacity","Full charge"),("RemainingCapacity","Remaining"),
        ("DesignVoltage","Rated voltage"),("CycleCount","Cycles")]),
    ("Cell readings",[(f"Cell{i}Voltage",f"Cell {i}") for i in range(1,5)]+[("spread","Spread")])
]
METRICS = [("Voltage","Voltage",BLUE), ("Current","Current",INK), ("Temperature","Temperature","#974814"),
           ("RelativeStateOfCharge","Charge",TEAL), ("health","Health est.",BLUE)]


def values(rows):
    good = {r["name"]:r for r in rows if r["ok"] and
            (r["raw"] != 65535 or r["kind"] == "sword")}
    def number(k):
        return good.get(k,{}).get("value")
    result = {}
    mode = number("BatteryMode")
    for name,row in good.items():
        v = row["value"]
        if v is None or v == "" or (row["kind"]=="cell" and not v):
            continue
        if name == "RelativeStateOfCharge" and not 0 <= v <= 100:
            continue
        unit = row["unit"]
        if unit == "mAh":
            unit = "raw" if mode is None else ("×10 mWh" if mode & 0x8000 else "mAh")
        if unit in ("number","count","d-m-y"):
            unit = ""
        result[name] = (row["text"]+" "+unit).strip()
    if "Voltage" in result:
        result["Voltage"] = "%.3f V" % (number("Voltage")/1000)
    if "Temperature" in result:
        result["Temperature"] = "%.1f °C" % number("Temperature")
    cells = [number(f"Cell{i}Voltage") for i in range(1,5) if number(f"Cell{i}Voltage")]
    if len(cells) >= 2:
        result["spread"] = "%d mV" % (max(cells)-min(cells))
    health = sbs.health_estimate(number("FullChargeCapacity"),number("DesignCapacity"))["pct"]
    if health is not None:
        result["health"] = "%.1f %%" % health
    status = number("BatteryStatus")
    if status is not None:
        flags = sbs.set_flags(status,sbs.STATUS_BITS)
        result["flags"] = "0x%04X   %s   •   SBS %s" % (status,", ".join(flags) or "No flags",sbs.SBS_ERRORS.get(status&15,"unknown"))
    return result


class PackView:
    def _tab_read(self,nb):
        page = ttk.Frame(nb,padding=6)
        nb.add(page,text="Summary")
        tools = ttk.Frame(page)
        tools.pack(fill="x",pady=(0,4))
        ttk.Button(tools,text="Read once",style="Accent.TButton",command=self.do_read).pack(side="left")
        self.live_btn = ttk.Button(tools,text="Start reading",command=self.toggle_live)
        self.live_btn.pack(side="left",padx=4)
        ttk.Button(tools,text="Registers",command=lambda:nb.select(self.register_page)).pack(side="left")
        ttk.Button(tools,text="Laptop pinout",command=self.open_laptop).pack(side="left",padx=4)
        self.sample = ttk.Label(tools,foreground=SLATE)
        self.sample.pack(side="right",padx=4)
        self.fields,self.bars = {},{}
        grid = ttk.Frame(page)
        grid.pack(fill="x")
        for i,(key,title,color) in enumerate(METRICS):
            grid.columnconfigure(i,weight=1,uniform="metric")
            card = tk.Frame(grid,bg="white",padx=10,pady=6)
            card.grid(row=0,column=i,sticky="nsew",padx=3,pady=3)
            tk.Label(card,text=title,bg="white",fg=SLATE).pack(anchor="w")
            field = tk.Label(card,bg="white",fg=color,font=("TkDefaultFont",15,"bold"))
            field.pack(anchor="w")
            self.fields[key] = field
            if key in ("health","RelativeStateOfCharge"):
                bar = tk.Canvas(card,bg="#e6edf4",height=6,width=40,highlightthickness=0)
                bar.pack(fill="x",pady=(3,0))
                self.bars[key] = bar
                bar.bind("<Configure>",lambda e:self.draw_bars())
        bottom = tk.Frame(page,bg="#dceaf2",padx=9,pady=5)
        bottom.pack(side="bottom",fill="x",padx=3,pady=(3,0))
        tk.Label(bottom,text="SBS status",bg="#dceaf2",fg=INK,font=("TkDefaultFont",10,"bold")).pack(side="left")
        self.fields["flags"] = tk.Label(bottom,bg="#dceaf2",fg=INK)
        self.fields["flags"].pack(side="left",padx=9)
        blocks = ttk.Frame(page)
        blocks.pack(fill="both",expand=True)
        blocks.rowconfigure(0,weight=1)
        for i,(title,items) in enumerate(GROUPS):
            blocks.columnconfigure(i,weight=1,uniform="group")
            panel = tk.Frame(blocks,bg="white",padx=10,pady=5)
            panel.grid(row=0,column=i,sticky="nsew",padx=3,pady=3)
            panel.columnconfigure(1,weight=1)
            tk.Label(panel,text=title,bg="white",fg=TEAL,font=("TkDefaultFont",11,"bold")).grid(row=0,column=0,columnspan=2,sticky="w",pady=3)
            for j,(key,label) in enumerate(items,1):
                panel.rowconfigure(j,weight=1)
                shade = "#f1f6fa" if j%2 else "white"
                tk.Label(panel,text=label,anchor="w",bg=shade,fg=SLATE,padx=5).grid(row=j,column=0,sticky="nsew")
                field = tk.Label(panel,bg=shade,fg=INK,anchor="e",width=1,padx=5,font=("TkDefaultFont",10,"bold"))
                field.grid(row=j,column=1,sticky="nsew")
                self.fields[key] = field
        self.show_sample([])

    def open_laptop(self):
        self.main_nb.select(self.help_nb)
        self.help_nb.select(self.laptop_page)

    def toggle_live(self):
        if not self.reg_cont.get() and self.offline_profile():
            return self.show_profiles()
        self.reg_cont.set(not self.reg_cont.get())
        self.reg_toggle()

    def offline_profile(self):
        return self.profile.get() in (profiles.MAKITA,profiles.CUSTOM,*profiles.OFFLINE)

    def do_read(self):
        if self.offline_profile():
            return self.show_profiles()
        if not self.reg_cont.get() and self.profile_ready():
            self.reg_once()

    def draw_bars(self):
        for key,bar in self.bars.items():
            bar.delete("all")
            text = self.fields[key].cget("text")
            if text.endswith("%"):
                length = min(100,float(text.split()[0])) * bar.winfo_width()/100
                bar.create_rectangle(0,0,length,6,fill=TEAL if key!="health" else BLUE,outline="")

    def show_sample(self,rows):
        result = values(rows)
        for name,field in self.fields.items():
            field.config(text=result.get(name,EMPTY))
        self.draw_bars()
        if self.offline_profile():
            msg = "Use BMS profiles for this controller"
        elif not rows:
            msg = "SBS  •  Waiting for a reading"
        else:
            source = "SIMULATED" if isinstance(self.adapter,SimAdapter) else "SBS"
            msg = source+"  •  "+time.strftime("%H:%M:%S")+("  •  No data" if not result else "")
        self.sample.config(text=msg)

    def _laptop_tab(self,nb):
        f = self.laptop_page = ttk.Frame(nb,padding=10)
        nb.add(f,text="Laptop connectors")
        bar = ttk.Frame(f)
        bar.pack(fill="x")
        self.pack_pick = ttk.Combobox(bar,width=38,state="readonly")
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
        self.pack_rows = pins.load_pinouts()
        self.pack_pick["values"] = ["Select an exact pack • no universal pinout"] + [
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
                if "9T119" in r["part"]:
                    info.insert("end","Conflicting records for Dell 9T119. Confirm the revision before use.\n","warning")
                info.insert("end","\n".join(p["warnings"] or [pins.hookup(p)]))
            except ValueError as exc:
                info.insert("end",str(exc))
        info.config(state="disabled")
