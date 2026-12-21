"""Separate EEPROM fixture, never share an active battery session."""
from pathlib import Path
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from tkinter.scrolledtext import ScrolledText
import eeprom_reader as ee
from hw_adapters import CP2112Adapter


class EEPROMUI:
    def _tab_eeprom(self, nb):
        frame = ttk.Frame(nb, padding=8)
        self.eeprom_page = frame
        nb.add(frame, text="EEPROM")
        self.ee_data = None
        self.ee_busy = False
        self.ee_stop = threading.Event()
        self.ee_model = tk.StringVar(value="24C02")
        self.ee_base = tk.StringVar(value="0x50")
        bar = ttk.Frame(frame)
        bar.pack(fill="x")
        self.ee_controls = []
        for title, var, options in (("Chip",self.ee_model,tuple(ee.ALL)),
                                    ("7-bit base",self.ee_base,tuple(hex(i) for i in range(80,88)))):
            ttk.Label(bar, text=title).pack(side="left")
            box = ttk.Combobox(bar, textvariable=var, values=options, state="readonly", width=12)
            box.pack(side="left", padx=5)
            box.bind("<<ComboboxSelected>>", lambda _: self.ee_clear())
            self.ee_controls.append(box)
        from chip_guide_ui import show
        ttk.Button(bar,text="Chip guide",command=lambda:show(frame,self.ee_model.get())).pack(side="left",padx=5)
        self.ee_info = ttk.Label(frame, wraplength=780, justify="left")
        self.ee_info.pack(anchor="w", pady=6)
        actions = ttk.Frame(frame)
        actions.pack(fill="x")
        for title, call in (("Read twice • CP2112", self.ee_read), ("Open BIN", self.ee_open),
                            ("Save BIN as…", self.ee_save), ("Clear", self.ee_clear), ("Program isolated chip…", self.ee_program),
                            ("Edit hex…", self.ee_edit), ("Save to library…", self.ee_library)):
            b = ttk.Button(actions, text=title, command=call)
            b.pack(side="left", padx=3)
            self.ee_controls.append(b)
        self.ee_cancel = ttk.Button(actions, text="Cancel", command=self.ee_stop.set)
        self.ee_cancel.pack(side="left", padx=3)
        self.ee_progress = ttk.Progressbar(frame, maximum=100)
        self.ee_progress.pack(fill="x", pady=5)
        self.ee_view = ScrolledText(frame, height=14, wrap="none", state="disabled")
        self.ee_view.pack(fill="both", expand=True)
        self.ee_clear()

    def ee_display(self, text):
        self.ee_view.configure(state="normal")
        self.ee_view.delete("1.0", "end")
        self.ee_view.insert("end", text)
        self.ee_view.configure(state="disabled")

    def ee_clear(self):
        self.ee_data = None
        self.ee_progress["value"] = 0
        model = self.ee_model.get()
        supported = model in ee.SIZES
        self.ee_info.config(text=("%d bytes • " % ee.ALL[model]) + (
            "Isolated I²C EEPROM only. Disconnect the battery and top adapter. Confirm exact part, address, "
            "supply, logic levels, pull-ups and hardware write protection using the device datasheet. "
            "Use one CP2112 on USB. The reader opens it directly." if supported else
            "External programmer required. Import a raw BIN in its original byte order."))
        self.ee_controls[1].config(state="readonly" if supported else "disabled")
        self.ee_controls[2].config(state="normal" if supported else "disabled")
        self.ee_controls[4].config(state="disabled")
        self.ee_controls[6].config(state="disabled")
        self.ee_controls[8].config(state="disabled")
        self.ee_origin = ""
        self.ee_cancel.config(state="disabled")
        self.ee_display("")

    def ee_accept(self, model, data, origin):
        text = ee.summary(model, data, origin)
        self.ee_display(text + "\n\n" + ee.preview(data))
        self.ee_data = data
        self.ee_origin = origin
        self.ee_controls[4].configure(state="normal")
        self.ee_controls[8].configure(state="normal")
        if model in ee.SIZES and origin.startswith("Imported"):
            self.ee_controls[6].configure(state="normal")

    def ee_open(self):
        path = filedialog.askopenfilename(filetypes=[("Raw dump", "*.bin *.BIN"),("All files","*")])
        if not path:
            return
        self.ee_clear()
        try:
            model = self.ee_model.get()
            if Path(path).stat().st_size != ee.ALL[model]:
                raise ValueError("File must contain exactly %d bytes" % ee.ALL[model])
            self.ee_accept(model, Path(path).read_bytes(), "Imported only • " + Path(path).name)
        except Exception as exc:
            self.ee_display(str(exc))

    def ee_edit(self):
        """Hex editor on the loaded image. Applying replaces the image in memory only; Save BIN as… or Program
        isolated chip… (backup first) are still separate steps."""
        if self.ee_data is None:
            return messagebox.showinfo("EEPROM", "Read or open a BIN first.")
        from hex_editor_ui import HexEditor
        model = self.ee_model.get()

        def apply(edited, buf):
            self.ee_accept(model, edited, "Imported only • edited in hex editor (%d bytes changed)" % len(buf.changes()))
        HexEditor(self.root, "EEPROM • " + model, self.ee_data, apply,
                  "Edits stay here until Apply. Apply changes the image in the app only; save it or program an isolated "
                  "chip afterwards.")

    def ee_save(self):
        if self.ee_data is None:
            return
        dest = filedialog.asksaveasfilename(initialfile=self.ee_model.get()+"-backup.bin",defaultextension=".bin")
        if dest:
            try:
                with open(dest, "xb") as out:
                    out.write(self.ee_data)
                if Path(dest).read_bytes() != self.ee_data:
                    raise IOError("Saved file mismatch")
                messagebox.showinfo("EEPROM", "Saved and compared with the captured bytes.")
            except FileExistsError:
                messagebox.showerror("EEPROM", "Choose a new name. Existing dumps are protected.")
            except OSError as exc:
                messagebox.showerror("EEPROM", str(exc))

    def ee_library(self):
        """Keep the captured bytes in the private Firmware library. A hardware read here is always two matching reads."""
        if self.ee_data is None:
            return
        model = self.ee_model.get()
        defaults = self.library_defaults(kind="Data flash / EEPROM") if hasattr(self, "library_defaults") else {}
        defaults["chip"] = model  # the EEPROM part read here, not the pack's gauge
        twice = not self.ee_origin.startswith("Imported")
        self.fw_library.run(lambda: self.fw_library.save_capture(model + ("-read.bin" if twice else "-import.bin"),
                                                                self.ee_data, defaults, twice))

    def ee_program(self):
        if self.ee_data is None or not self.accepted.get():
            return messagebox.showinfo("EEPROM","Accept authorized service and import an exact-size BIN first.")
        backup = filedialog.asksaveasfilename(initialfile="original-backup.bin", defaultextension=".bin")
        if backup and not Path(backup).exists():
            self.ee_read(backup)
        elif backup:
            messagebox.showerror("EEPROM","Choose a new backup filename.")

    def ee_read(self, backup=None):
        import os
        if os.environ.get("FWSTUDIO_BMS_FAKE"):
            return messagebox.showinfo("EEPROM","Hardware disabled in simulator mode. Use Open BIN.")
        if self.adapter or self.board_busy or self.sc_running:
            return messagebox.showinfo("EEPROM","Stop scripts and disconnect the adapter at the top first.")
        model, base = self.ee_model.get(), int(self.ee_base.get(),16)
        try:
            ee.layout(model, base)
        except ValueError as exc:
            return messagebox.showwarning("EEPROM", str(exc))
        image = self.ee_data if backup else None
        if backup:
            prompt = ("PROGRAM %s at 0x%02X? Confirm a detached, writable standalone EEPROM on a dedicated fixture, "
                      "correct part, voltage, pinout and image. Never use on a connected battery or protection circuit. "
                      "An interruption can leave a partial write. Original backup: %s" % (model,base,backup))
        else:
            prompt = ("%s at 0x%02X. Confirm isolated chip, correct supply and hardware write protection. "
                      "A wrong address width can cause a write on an unprotected chip." % (model,base))
        if not messagebox.askyesno("Confirm isolated fixture",prompt,default="no"):
            return
        self.ee_clear()
        self.ee_stop.clear()
        self.board_busy = self.ee_busy = True
        for widget in self.ee_controls:
            widget.config(state="disabled")
        self.ee_cancel.config(state="normal")
        self.ee_display("Backup → program changed bytes → verify. Do not unplug." if backup else "Reading two complete passes…")

        def progress(n, total):
            self._post(lambda: self.ee_progress.configure(value=n*100/total))

        def work():
            result = error = None
            try:
                reader = CP2112Adapter()
                try:
                    if backup:
                        result = ee.program(model,base,image,backup,reader,self.ee_stop,progress,True)
                    else:
                        result = ee.capture(model,base,reader,self.ee_stop,progress)
                finally:
                    reader.close()
            except Exception as exc:
                error = str(exc) or "Adapter error"
            def finish():
                self.board_busy = self.ee_busy = False
                for i, widget in enumerate(self.ee_controls):
                    widget.configure(state="readonly" if i < 2 else "normal")
                self.ee_clear()
                if error or self.ee_stop.is_set():
                    self.ee_display((error or "Cancelled") + ("\nWrite unverified. Check backup and device." if backup else ""))
                elif backup:
                    self.ee_progress["value"] = 100
                    self.ee_accept(model,image,"Verified • %d bytes programmed • backup %s" % (result,backup))
                else:
                    self.ee_progress["value"] = 100
                    self.ee_accept(model,result,"CP2112 • 0x%02X • two matching passes" % base)
            self._post(finish)
        threading.Thread(target=work,daemon=True).start()
