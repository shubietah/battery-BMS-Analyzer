"""Independent protocol page. No use of main adapter, key store or Python editor."""
import json
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText

import chip_guide
import chip_guide_ui
import protocol_studio as ps


def replace(box,value):
    box.delete("1.0","end")
    box.insert("1.0",value)


def contents(box):
    return box.get("1.0","end-1c")


def read_text(path):
    with open(path,"rb") as fh:
        data=fh.read(262145)
    if len(data)>262144:
        raise ValueError("File exceeds 256 KiB")
    return data.decode("utf-8-sig")


class Studio(ttk.Frame):
    def __init__(self,nb,app):
        super().__init__(nb,padding=8)
        nb.add(self,text="Protocol Studio")
        self.app=app
        self.origins=[None,None]
        self.values={k:tk.StringVar(self) for k in ps.EXAMPLE if k not in ("rules","version")}
        ttk.Label(self,text="Custom Controller & Protocol Studio",font=("TkDefaultFont",13,"bold")).pack(anchor="w")
        ttk.Label(self,text="Independent profiles • receive and replay only • no reset, key access, firmware read or raw writes.",
                  foreground="#006c67").pack(anchor="w",pady=4)
        self.tabs=ttk.Notebook(self)
        self.tabs.pack(fill="both",expand=True)
        setup,capture,output=[ttk.Frame(self.tabs,padding=8) for _ in range(3)]
        for pane,label in zip((setup,capture,output),("1   Controller & decoder","2   Capture & replay","3   Comparison report")):
            self.tabs.add(pane,text=label)
        top=ttk.Frame(setup)
        top.pack(fill="x")
        top.columnconfigure((1,3),weight=1)
        self.entries={}
        for i,(key,label) in enumerate((("name","Controller"),("interface","Interface"),("adapter","Adapter"),
                ("rate","Baud / bus Hz or bit/s"),("size","Bytes per frame"),("address","7-bit address / CAN ID (hex)"),
                ("reference","Procedure / source"))):
            row,col=divmod(i,2)
            ttk.Label(top,text=label).grid(row=row,column=col*2,sticky="w",padx=4,pady=3)
            if key in ("interface","adapter"):
                w=ttk.Combobox(top,state="readonly",textvariable=self.values[key],width=18)
            else:
                w=ttk.Entry(top,textvariable=self.values[key],width=16)
            w.grid(row=row,column=col*2+1,sticky="ew",columnspan=3 if key=="reference" else 1)
            self.entries[key]=w
        self.entries["interface"].configure(values=list(ps.INTERFACES))
        self.entries["adapter"].bind("<<ComboboxSelected>>",lambda _:self.interface_changed())
        self.entries["interface"].bind("<<ComboboxSelected>>",self.interface_changed)
        ttk.Label(setup,text="Decoder script   •   Name   byte offset (from 0)   type   multiplier   unit").pack(anchor="w",pady=(9,2))
        ttk.Label(setup,text="Types   "+", ".join(ps.TYPES)+"   •   le = little endian, be = big endian. Use # for comments.").pack(anchor="w")
        self.rules=ScrolledText(setup,height=5,font="TkFixedFont")
        self.rules.pack(fill="both",expand=True,pady=4)
        self.buttons(setup,[("Open profile",self.load),("Save profile",self.save),("Check rules",self.check),
                            ("Load demo",self.demo),("Next →",lambda:self.tabs.select(1))])
        guide=ttk.Frame(setup)
        guide.pack(fill="x",pady=5)
        ttk.Label(guide,text="Existing procedure").pack(side="left")
        self.route=ttk.Combobox(guide,values=[r["name"] for r in chip_guide.guide()],state="readonly",width=30)
        self.route.set(app.profile.get())
        self.route.pack(side="left",padx=5)
        ttk.Button(guide,text="View steps & sources",command=lambda:chip_guide_ui.show(app.root,self.route.get())).pack(side="left")
        ttk.Label(setup,text="Use the original service page for a confirmed matching controller. Viewing a procedure leaves your pack selection unchanged.",
                  wraplength=690).pack(anchor="w")
        self.help=ttk.Label(capture,wraplength=710)
        self.help.pack(anchor="w",pady=4)
        line=ttk.Frame(capture)
        line.pack(fill="x")
        ttk.Label(line,text="Serial port / can0").pack(side="left")
        self.port=ttk.Combobox(line,postcommand=self.ports,width=18)
        self.port.pack(side="left",padx=4)
        self.receive=[]
        for i,label in enumerate(("Receive before","Receive after")):
            b=ttk.Button(line,text=label,command=lambda j=i:self.listen(j))
            b.pack(side="left",padx=3)
            self.receive.append(b)
        ttk.Label(capture,text="One hex payload per line. Confirm frame alignment, checksum and units independently.").pack(anchor="w",pady=6)
        columns=ttk.Frame(capture)
        columns.pack(fill="both",expand=True)
        self.boxes=[]
        for i,title in enumerate(("Before","After (optional)")):
            col=ttk.LabelFrame(columns,text=title,padding=4)
            col.pack(side="left",fill="both",expand=True)
            box=ScrolledText(col,width=24,height=8,font="TkFixedFont")
            box.pack(fill="both",expand=True)
            self.boxes.append(box)
            self.buttons(col,[("Import hex",lambda j=i:self.load_capture(j)),("Clear",lambda j=i:self.fill(j,"","Empty"))])
        self.buttons(capture,[("Replay & compare",self.replay),("Load demo",self.demo)])
        self.result=ScrolledText(output,height=12,font="TkFixedFont",state="disabled",wrap="none")
        scroll=ttk.Scrollbar(output,orient="horizontal",command=self.result.xview)
        self.result.configure(xscrollcommand=scroll.set)
        self.result.pack(fill="both",expand=True)
        scroll.pack(fill="x")
        self.buttons(output,[("Save current report",self.export),("Back to captures",lambda:self.tabs.select(1))])
        self.apply(ps.EXAMPLE)
        self.tabs.bind("<<NotebookTabChanged>>",self.changed)

    def changed(self,event):
        if self.tabs.index("current")==2:
            try:
                self.render(self.generate())
            except ValueError as exc:
                self.render(str(exc))

    def buttons(self,parent,actions):
        row=ttk.Frame(parent)
        row.pack(fill="x",pady=4)
        for label,action in actions:
            ttk.Button(row,text=label,command=lambda a=action:self.run(a)).pack(side="left",padx=2)

    def run(self,fn):
        try:
            fn()
        except (ValueError,OSError,RecursionError) as exc:
            messagebox.showerror("Protocol Studio",str(exc),parent=self)

    def interface_changed(self,event=None):
        interface=self.values["interface"].get()
        options=ps.INTERFACES[interface]
        self.entries["adapter"].configure(values=options)
        if event:
            self.values["adapter"].set(options[0])
            self.values["address"].set("")
            self.values["rate"].set("")
            self.port.set("")
        hint=("Import external analyzer payloads only. Address and bus rate are metadata. Select a single device before exporting."
              if interface in ps.IMPORT_ONLY else
              "Linux SocketCAN, classic 11-bit ID only. Configure listen-only mode and rate externally. Other CAN loggers use file import."
              if interface=="CAN" else
              "Serial 8N1. Use an isolated receive-only monitor matching the documented signal levels. No polling. Do not connect pack power.")
        self.help.configure(text=hint)
        for button in self.receive:
            button.configure(state="disabled" if interface in ps.IMPORT_ONLY or self.values["adapter"].get()=="CAN logger" else "normal")

    def profile(self):
        p=dict(version=1,rules=contents(self.rules),**{k:v.get().strip() for k,v in self.values.items()})
        ps.validate(p)
        return p

    def apply(self,p):
        ps.validate(p)
        for key,var in self.values.items():
            var.set(p[key])
        replace(self.rules,p["rules"])
        self.interface_changed()
        self.port.set("")
        for i in range(2):
            self.fill(i,"","Empty")
        self.render("Replay a capture to create a report.")

    def check(self):
        messagebox.showinfo("Protocol Studio",f"{len(ps.validate(self.profile()))} fields validated. No connection opened.",parent=self)

    def confirm_replace(self):
        return messagebox.askyesno("Replace Studio data","Replace the current Studio profile and both captures? Save any work first.",parent=self)

    def demo(self):
        if self.confirm_replace():
            self.apply(ps.EXAMPLE)
            self.fill(0,"40 1F 9C FF","Simulation")
            self.fill(1,"08 20 32 00","Simulation")
            self.replay()

    def load(self):
        path=filedialog.askopenfilename(parent=self,filetypes=[("Studio profiles","*.json")])
        if path:
            p=json.loads(read_text(path))
            ps.validate(p)
            if self.confirm_replace():
                self.apply(p)

    def save(self):
        p=self.profile()
        path=filedialog.asksaveasfilename(parent=self,defaultextension=".json",filetypes=[("Studio profile","*.json")])
        if path:
            Path(path).write_text(json.dumps(p,indent=2,ensure_ascii=False),encoding="utf-8")

    def fill(self,i,text,origin):
        replace(self.boxes[i],text)
        self.origins[i]=(text,origin,dict(self.profile()) if text else None)

    def load_capture(self,i):
        path=filedialog.askopenfilename(parent=self,filetypes=[("Hex text","*.txt *.hex"),("All","*")])
        if path:
            text=read_text(path)
            ps.decode(self.profile(),text)
            if self.can_replace(i):
                self.fill(i,text,"Imported • "+Path(path).name)

    def can_replace(self,i):
        return not contents(self.boxes[i]).strip() or messagebox.askyesno("Replace capture","Replace existing frames in this column?",parent=self)

    def generate(self):
        p=self.profile()
        raw=[contents(box) for box in self.boxes]
        origins=[]
        for data,(original,source,profile) in zip(raw,self.origins):
            if data!=original:
                source="Manual / edited • "+source
            if profile and profile!=p:
                source+=" • profile changed since capture"
            origins.append(source)
        return ps.report(p,*raw,origins)

    def render(self,text):
        self.result.configure(state="normal")
        replace(self.result,text)
        self.result.configure(state="disabled")

    def replay(self):
        self.render(self.generate())
        self.tabs.select(2)

    def export(self):
        self.replay()
        path=filedialog.asksaveasfilename(parent=self,defaultextension=".txt",filetypes=[("Report","*.txt")])
        if path:
            Path(path).write_text(contents(self.result),encoding="utf-8")

    def ports(self):
        if self.values["interface"].get()=="CAN":
            self.port.configure(values=())
            return
        try:
            from serial.tools import list_ports
            self.port.configure(values=sorted(p.device for p in list_ports.comports() if p.device))
        except (ImportError,OSError):
            self.port.configure(values=())

    def listen(self,i):
        self.run(lambda:self.begin(i))

    def begin(self,i):
        p=self.profile()
        port=self.port.get().strip()
        if self.app.adapter is not None or self.app.controller_busy():
            raise ValueError("Stop active tasks and disconnect the main adapter first.")
        if not port or p["adapter"]=="CAN logger" or p["interface"] in ps.IMPORT_ONLY:
            raise ValueError("Select an available receive interface and port or import a file.")
        if not self.can_replace(i) or not messagebox.askyesno("Receive only",
                f"Listen on {port} for up to 5 seconds? Confirm isolation, levels, rate and receive-only wiring or CAN listen-only mode. Serial drivers may toggle control lines.",parent=self):
            return
        stop=threading.Event()
        result=queue.Queue()
        win=tk.Toplevel(self)
        win.title("Receiving • "+port)
        win.transient(self.app.root)
        ttk.Label(win,text="Listening for up to 512 frames…",padding=16).pack()
        ttk.Button(win,text="Finish",command=stop.set).pack(pady=8)
        win.protocol("WM_DELETE_WINDOW",stop.set)
        win.grab_set()
        def work():
            try:
                frames=ps.listen(p,port,stop)
                result.put(("\n".join(f.hex(" ") for f in frames),None))
            except Exception as exc:
                result.put(("",str(exc)))
        def poll():
            if result.empty():
                win.after(70,poll)
                return
            data,error=result.get()
            win.destroy()
            if not data:
                messagebox.showinfo("Protocol Studio",error or "No matching frames. Existing data retained.",parent=self)
            else:
                self.fill(i,data,"Received • "+port)
        win.after(5000,stop.set)
        threading.Thread(target=work,daemon=True).start()
        win.after(70,poll)
