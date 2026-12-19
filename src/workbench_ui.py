from pathlib import Path
from usb_guide import USBHelp
from tkinter import ttk, simpledialog, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText
import bench_extra as extra
import bms_profiles as profiles
from bms_adapters import SimAdapter


class Workbench(USBHelp):
    def _tab_measure(self, nb):
        f = ttk.Frame(nb,padding=8)
        nb.add(f,text="Bench")
        ttk.Label(f,text="Choose the controller above the tabs. "
                  "File edits always create an offline copy. Measurement errors are gauge minus reference.",
                  wraplength=765).pack(anchor="w")
        for group in [(("Calibration",self.measure), ("Chemistry IDs",self.chemistry), ("USB-to-GPIO",extra.gpio_inventory)),
                      (("Read design",self.design_read), ("Edit DFI / BIN copy",self.edit_dump), ("Open SMB reads",self.smb_read))]:
            row=ttk.Frame(f)
            row.pack(fill="x",pady=3)
            for name,fn in group:
                ttk.Button(row,text=name,command=lambda call=fn:self.bench_call(call)).pack(side="left",padx=3)
        self.bench_text=ScrolledText(f,wrap="word",height=15)
        self.bench_text.pack(fill="both", expand=True)

    def bench_call(self,fn):
        self.bench_text.delete("1.0","end")
        try:
            self.bench_text.insert("end",fn() or "Cancelled")
        except Exception as exc:
            self.bench_text.insert("end","Unavailable. " + str(exc))

    def measure(self):
        text=simpledialog.askstring("Calibration check","Enter gauge mV, meter mV, gauge mA, meter mA, zero-load gauge mA.\nUse signed currents with matching polarity.")
        if text:
            return extra.calibration(text)

    def chemistry(self):
        query=simpledialog.askstring("TI chemistry examples","Enter manufacturer, model or ID. Leave empty for all examples.")
        if query is not None:
            return extra.chemistry(query)

    def design_read(self):
        model=self.profile.get()
        if model not in extra.DESIGN:
            raise ValueError("Select BQ4050 or BQ78350-R1 above the tabs.")
        if not self.profile_ready():
            return
        if not hasattr(self.adapter,"design_block"):
            raise ValueError("Requires a CP2112 with a compatible pack.")
        if not messagebox.askyesno(model,"Confirm exact gauge and documented firmware. Read the three design fields with a fixed block selector?"):
            return
        if extra.state(self.adapter,model) not in ("UNSEALED","FULL ACCESS"):
            raise ValueError("Requires an authorized session. Consult the manufacturer.")
        raw=self.adapter.design_block(model)
        if raw!=self.adapter.design_block(model):
            raise ValueError("The two reads disagree")
        return model+"\n"+"\n".join("%s   %s"%pair for pair in zip(extra.LABELS,extra.design(model,raw)))

    def edit_dump(self):
        model=self.profile.get()
        if model not in extra.DESIGN:
            raise ValueError("Choose BQ4050 or BQ78350-R1. For generic comparisons use Data flash files.")
        name=filedialog.askopenfilename(filetypes=[("Raw image","*.dfi *.DFI *.bin *.BIN")])
        if not name:
            return
        data=extra.load_dump(name)
        offset=simpledialog.askstring(model,"Confirm the FILE offset of the six consecutive design bytes for this exact export. "
                                     "Use 0x for hex. Device address 0x%04X is not a file offset." % extra.DESIGN[model])
        if not offset:
            return
        start=int(offset,0)
        if not 0<=start<=len(data)-6:
            raise ValueError("Offset outside image")
        old=extra.design(model,data[start:start+6])
        new=simpledialog.askstring("Offline copy",", ".join(extra.LABELS),initialvalue=",".join(map(str,old)))
        if not new:
            return
        values=tuple(int(x) for x in new.split(","))
        updated=extra.patch(model,data,start,values)
        if not messagebox.askyesno("Save offline draft","%s → %s at file offset 0x%X. No checksum or compatibility guarantee. Never flash this draft directly."%(old,values,start)):
            return
        dest=filedialog.asksaveasfilename(initialfile=Path(name).stem+"-draft.bin",defaultextension=".bin")
        if dest:
            return "Saved draft only. SHA-256 "+extra.export_copy(dest,updated)

    def smb_read(self):
        name=filedialog.askopenfilename(filetypes=[("Text read list","*.smb *.SMB *.txt")])
        if not name:
            return
        if Path(name).stat().st_size>16384:
            raise ValueError("File too large")
        text=Path(name).read_text(encoding="utf-8-sig")
        seq=extra.commands(text)
        if self.profile.get() in (profiles.MAKITA,profiles.CUSTOM,*profiles.OFFLINE):
            raise ValueError("Only for confirmed SBS packs")
        if self.profile_ready() and messagebox.askyesno("SBS read list","Run %d standard reads on %s?"%(len(seq),self.adapter.name)):
            return self.adapter.name+"\n"+extra.run_commands(text,self.adapter)

    def security_check(self, close=False):
        model=self.profile.get()
        if not self.profile_ready():
            return
        if isinstance(self.adapter,SimAdapter):
            return self.profile_output("SIMULATED • use Demo for example status. No live session.")
        if close and not self.accepted.get():
            return messagebox.showinfo(model,"Confirm authorized servicing first.")
        task="Reseal this controller and check the mode?" if close else "Read security status from this exact controller?"
        if not messagebox.askyesno(model,task,default="no"):
            return
        try:
            result = extra.reseal(self.adapter,model,True) if close else extra.state(self.adapter,model)
            self.profile_output(result+"\nFor authentication use the authorized manufacturer tool for this exact gauge.")
        except Exception as exc:
            self.profile_output("Security state unconfirmed. "+str(exc))
