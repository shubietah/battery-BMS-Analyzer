"""Offline USB and fixture reference. No battery commands or privileged actions."""
import os
from pathlib import Path
import sys
import webbrowser
from tkinter import ttk, Canvas, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText
import hw_firmware as fw
from hw_adapters import CP2112_USB_IDS

# Name, role, Windows, Linux, use, manufacturer page.
GUIDE = {
"CP2112": ("SMBus reader", "Uses Windows HID. Do not install a CP210x VCP driver for this chip.",
    "Use usbhid and HIDAPI. If access is denied, export the CP2112 udev rule below.",
    "For confirmed Smart Battery System (SBS) packs at 0x0B. Select cp2112, connect and read Summary. Supports standard CP2112 and the 89C4:001D and 45EB:1451 variants; SBS words, fixed status blocks and experimental two-pass identity strings. If strings fail, use a verified block-capable bridge. For external EEPROM use Tools → EEPROM on an isolated chip only. If missing, check the USB cable and close other HID tools.",
    "https://www.silabs.com/interface/usb-bridges/classic/device.cp2112"),
"MCP2221(A)": ("Experimental SBS reader", "Uses HID for SMBus. Windows 7 SP1 can use the HID interface; the UART interface is not needed.",
    "HIDAPI needs access to the device. Close other I2C tools; the kernel MCP2221 driver can conflict with raw HID.",
    "Use a 3.3 V module or suitable level shifter. Select mcp2221. Read-only SBS words and experimental identity strings; no service writes, no OTP or firmware changes.",
    "https://www.microchip.com/en-us/product/mcp2221a"),
"TI EV2400": ("SMBus reader • Windows", "USB HID plus the separate TI BQ80xRW control for this 32-bit Windows app. See TI SLUC291.",
    "No native TI backend in this app. Use a supported SMBus bridge.",
    "Use Port 1 SMB with a verified SBS pack. Choose ev2400 and close bqStudio before connecting. The legacy TI interface is experimental. If TI control is missing, check the TI runtime and 32-bit registration. Device detection alone does not confirm software compatibility.",
    "https://www.ti.com/tool/EV2400"),
"TI EV2300": ("Legacy SMBus reader • Windows", "Requires matching EV2300 drivers and TI BQ80xRW components. Check TI support for your OS.",
    "No native TI backend in this app.",
    "Select the shared ev2400 option for the legacy TI interface. Use the SMBus connector only. Check the exact EV2300 revision and TI software before connecting. A missing TI control or incompatible legacy driver prevents reads.",
    "https://www.ti.com/tool/EV2300"),
"USB-ISS": ("Serial I²C reader", "Install the Devantech USB-ISS virtual COM driver if Windows does not create a port.",
    "Use the USB CDC ACM serial interface and check access to /dev/ttyACM*.",
    "Devantech USB-ISS in I²C mode for supported SBS reads. Verify the voltage jumper, set FWSTUDIO_USBISS_PORT to the port before starting the app, then select usbiss. If identification fails, check the port, mode and firmware revision. Do not flash Arduino firmware.",
    "https://www.robot-electronics.co.uk/files/usb-iss-documentation.pdf"),
"Arduino Uno R3 / Nano": ("Programmable bridge", "Use the COM driver for the board's actual USB interface. Check Arduino, CH340 or FTDI.",
    "Common modules are cdc_acm, ch341 and ftdi_sio. Check serial permissions.",
    "16 MHz ATmega328P only. In Tools → Hardware firmware select uno and either SMBus bridge for SBS packs or Makita OBI for standard LXT. Disconnect the pack first. Legacy Nano is only for the old 57600 bootloader. Uno R4 is unsupported. Select diy for SMBus. For OBI leave the adapter disconnected and use BMS profiles. If upload fails, check the bootloader and port.",
    "https://support.arduino.cc/hc/en-us/articles/4412955149586-If-your-board-is-not-detected-by-Arduino-IDE"),
"ESP32-C3": ("Programmable bridge", "Native USB Serial/JTAG COM port. Check Windows Update and the Espressif instructions.",
    "Use cdc_acm and check /dev/ttyACM*. For flashing install esptool.",
    "The SMBus image targets ESP32-C3 with 4 MB flash and native USB CDC. Choose esp32c3 in Hardware firmware. Confirm the exact chip and USB connector. Use diy after flashing. Makita OBI is a separate image with different pins. If the port changes after reset, detect it again. A USB-to-UART connector alone cannot carry this native USB bridge.",
    "https://docs.espressif.com/projects/esp-idf/en/stable/esp32c3/api-guides/usb-serial-jtag-console.html"),
"CH340 / CH341": ("USB serial interface", "Use WCH CH341SER for compatible serial-mode boards.",
    "Use the kernel ch341 driver. Check /dev/ttyUSB*.",
    "Often found on Arduino clones. The COM port connects to the microcontroller running the bridge firmware. A standalone CH341A programmer has no direct backend here. If missing, check its hardware ID and USB data cable. Never wire UART RX/TX directly to SMBus.",
    "https://www.wch-ic.com/downloads/CH341SER_EXE.html"),
"FTDI": ("USB serial interface", "Use the FTDI virtual COM port (VCP) driver.",
    "Use ftdi_sio and check /dev/ttyUSB*.",
    "Provides a serial link to a programmed bridge such as a classic Nano. This app does not drive FTDI MPSSE directly. Check that a COM port appears before selecting the adapter. UART pins are not battery data and clock.",
    "https://ftdichip.com/drivers/vcp-drivers/"),
"CP210x": ("USB serial interface", "Use the Silicon Labs CP210x VCP driver.",
    "Use cp210x and check /dev/ttyUSB*.",
    "USB-to-UART for compatible boards. It is different from CP2112 HID. A serial port does not establish BMS support. Check that your firmware uses this UART. For our ESP32-C3 SMBus image choose the native USB connector instead.",
    "https://www.silabs.com/software-and-tools/usb-to-uart-bridge-vcp-drivers"),
"TI USB-to-GPIO2": ("Inventory only", "Check the vendor software and HID requirements.",
    "HID discovery only where permitted.",
    "Tools → Bench → USB-to-GPIO lists possible TI HID devices. Confirm the exact model in the TI utility. This app has no BMS transport or battery wiring for USB-to-GPIO2.",
    "https://www.ti.com/tool/USB-TO-GPIO2"),
"TI bqStudio": ("External software", "Install the official TI tool separately for supported TI gauges.",
    "Check TI host requirements. This app does not launch TI software.",
    "TI configuration and diagnostic software for compatible gauges and TI interfaces. It is not a USB adapter or a substitute for BQ80xRW. Close it before using the same adapter here.",
    "https://www.ti.com/tool/BQSTUDIO"),
}

# Three signal paths per verified interface. No universal pack connector order.
LXT = "Makita LXT"
OBI = "Select Makita OBI firmware and use a matching ArduinoOBI fixture with its enable and pull-up circuit. Verify pad positions for this exact pack. Standard LXT telemetry only."
WIRING = {
"CP2112": ("CP2112", "Verified SBS", ("SDA", "SCL", "GND"), "3.3 V bus", "Confirm the module's logic supply and bus pull-ups. Use the labelled pins, never a guessed header order."),
"MCP2221(A)": ("MCP2221(A)", "Verified SBS", ("SDA", "SCL", "GND"), "3.3 V bus", "Verify the breakout voltage and pull-ups. Leave pack power and adapter VCC disconnected. Use a level shifter if required."),
"TI EV2400": ("Port 1 • SMB", "Verified SBS", ("1.3 SDA", "1.2 SCL", "1.1 VSS"), "SMBus", "Leave 1.4 VOUT open. Port 2 is I²C. These labels apply to TI EV2400 only. Check TI SLUU446."),
"TI EV2300": ("SMBus port", "Verified SBS", ("SMBD", "SMBC", "GND"), "SMBus", "Use the EV2300 SMBus port markings per TI SLUU159. Leave the power output open. Do not copy EV2400 connector positions."),
"USB-ISS": ("USB-ISS", "Verified SBS", ("I/O4 • SDA", "I/O3 • SCL", "GND"), "I²C mode", "Check the USB-ISS mode, jumper and pull-ups before use. Confirm the target accepts the selected logic voltage."),
"Uno R3 / Nano • SMBus": ("ATmega328P", "Verified SBS", ("A4 • SDA", "A5 • SCL", "GND"), "Level shifter", "Use a bidirectional I²C level shifter with HV on the 5 V board side and LV on the verified 3.3 V bus side. Use separate pull-ups on each side and a common reference. Never expose the pack bus to 5 V."),
"ESP32-C3 • SMBus": ("ESP32-C3", "Verified SBS", ("GPIO8", "GPIO9", "GND"), "3.3 V bus", "Native USB CDC bridge. Check the board schematic for boot straps, LEDs and pull-ups on GPIO8/9. Use only a compatible 3.3 V bus. No 5 V pull-ups."),
"Uno R3 / Nano • Makita OBI": ("ATmega328P", LXT, ("D6", "D8", "GND"), "OBI fixture", OBI),
"ESP32-C3 • Makita OBI": ("ESP32-C3", LXT, ("GPIO1", "GPIO0", "GND"), "OBI fixture", OBI + " Use 3.3 V pull-ups only."),
"CP2112 • isolated EEPROM": ("CP2112", "Isolated memory", ("SDA", "SCL", "GND"), "I²C fixture", "Use a disconnected, isolated chip only. Verify supply, pull-ups, level translation, address pins and WP against its datasheet. Power the isolated fixture separately. Pin numbering varies."),
}
RULE = """# Shubietah CP2112 / MCP2221 access for the local active desktop session
SUBSYSTEM=="hidraw", ATTRS{idVendor}=="10c4", ATTRS{idProduct}=="ea90", TAG+="uaccess"
SUBSYSTEM=="usb", ENV{DEVTYPE}=="usb_device", ATTR{idVendor}=="10c4", ATTR{idProduct}=="ea90", TAG+="uaccess"
SUBSYSTEM=="hidraw", ATTRS{idVendor}=="89c4", ATTRS{idProduct}=="001d", TAG+="uaccess"
SUBSYSTEM=="usb", ENV{DEVTYPE}=="usb_device", ATTR{idVendor}=="89c4", ATTR{idProduct}=="001d", TAG+="uaccess"
SUBSYSTEM=="hidraw", ATTRS{idVendor}=="45eb", ATTRS{idProduct}=="1451", TAG+="uaccess"
SUBSYSTEM=="usb", ENV{DEVTYPE}=="usb_device", ATTR{idVendor}=="45eb", ATTR{idProduct}=="1451", TAG+="uaccess"
SUBSYSTEM=="hidraw", ATTRS{idVendor}=="04d8", ATTRS{idProduct}=="00dd", TAG+="uaccess"
SUBSYSTEM=="usb", ENV{DEVTYPE}=="usb_device", ATTR{idVendor}=="04d8", ATTR{idProduct}=="00dd", TAG+="uaccess"
"""
RULEFILE = "70-shubietah-cp2112.rules"
WIN = sys.platform == "win32"


def scan():
    lines = []
    try:
        ports, why = fw.list_ports()
        if why:
            lines.append(why)
        for row in ports:
            ids = (row["vid"], row["pid"])
            identity = "%04X:%04X" % ids if None not in ids else "ID unknown"
            access = "" if WIN or os.access(row["port"], os.R_OK | os.W_OK) else " • check permissions"
            lines.append(f'{row["port"]}   {identity}   {row["desc"]}{access}')
    except Exception as exc:
        lines.append("Serial scan failed • " + str(exc))
    try:
        import hid
        for item in hid.enumerate():
            vid, pid = item.get("vendor_id"), item.get("product_id")
            if (vid,pid) in CP2112_USB_IDS or (vid,pid)==(0x04D8,0x00DD) or vid == 0x0451:
                lines.append("%04X:%04X   %s" % (vid,pid,item.get("product_string") or "HID candidate"))
    except Exception as exc:
        lines.append("HID scan failed • " + str(exc))
    return "\n".join(dict.fromkeys(lines)) or "No serial ports or compatible HID candidates visible."


def draw(canvas, name):
    board, target, pins, link, note = WIRING[name]
    canvas.delete("all")
    w = max(canvas.winfo_width(), 560)
    ends = ("Data", "Enable", "GND") if target == LXT else ("SDA • data", "SCL • clock", "GND / VSS")
    labels = ("Data", "Enable", "Reference") if target == LXT else ("Data", "Clock", "Reference")
    if link == "Level shifter":
        labels = ("HV1   ↔   LV1", "HV2   ↔   LV2", "Common GND")
    for x,title in ((w*.16,board),(w*.5,link),(w*.84,target)):
        canvas.create_rectangle(x-w*.133,14,x+w*.133,191,fill="#f2f7fb",outline="#c8d8e6")
        canvas.create_rectangle(x-w*.133,14,x+w*.133,49,fill="#173650",outline="")
        canvas.create_text(x,31,text=title,fill="white",font=("TkDefaultFont",10,"bold"))
    for i,color in enumerate(("#036b65","#205ba4","#515d70")):
        y = 76 + 44*i
        for a,b in ((.293,.367),(.633,.707)):
            canvas.create_line(w*a,y,w*b,y,fill=color,width=3)
            for x in (w*a,w*b):
                canvas.create_oval(x-4,y-4,x+4,y+4,fill=color,outline="")
        for x,txt in ((.16,pins[i]),(.5,labels[i]),(.84,ends[i])):
            canvas.create_text(w*x,y,text=txt,fill=color,font=("TkDefaultFont",10,"bold"))


# Makita LXT schematic (our own drawing). Pins follow the bundled ArduinoOBI firmware (MIT, Martin Jansson):
# Uno/Nano D8 = enable, D6 = 1-Wire data; ESP32-C3 GPIO0 = enable, GPIO1 = 1-Wire data.
MAKITA_PINS = {"Uno R3 / Nano • Makita OBI": ("Arduino Uno / Nano", "5 V", "D8", "D6"),
               "ESP32-C3 • Makita OBI": ("ESP32-C3", "3.3 V", "GPIO0", "GPIO1")}
MAKITA_NOTES = (
    "Pull-ups: one 4.7 kΩ resistor from each signal to the board's own logic supply ({vcc}). "
    "On an ESP32-C3 that is the 3.3 V pin, never 5 V.\n"
    "Series resistors: a 120 Ω resistor in the enable line and another in the 1-Wire line, at the battery side, "
    "protect the board pins if a pack holds a line high or low. Recommended, not required by the firmware.\n"
    "Wake-up load (optional): a pack in deep sleep may not answer until current flows from its power terminals. "
    "A 1 kΩ resistor rated 0.5 W or more across VBAT+ and VBAT− wakes it, and so does putting it on a Makita charger or tool "
    "for a moment. Remove the load after reading.\n"
    "Ground: connect the board GND to VBAT− only. The board never takes power from the pack.\n\n"
    "AFTER READING\n"
    "Blown fuse: clearing errors doesn't repair hardware. If a tool or charger still gets no power, open the pack and check "
    "the fuse between the cells and the output. Power on the outer terminals with none at the inner + terminal also points to the fuse.\n"
    "Broken balance tab: a normal pack voltage with one cell group reading very low next to one reading very high usually means "
    "a cracked tab between the board and that cell group, often after a drop. Check each tab and resolder it before clearing errors, "
    "or the pack will lock again.")


def draw_makita(canvas, name):
    board, vcc, en, ow = MAKITA_PINS[name]
    canvas.delete("all")
    w = max(canvas.winfo_width(), 620)
    ink, blue, green, grey, amber = "#173650", "#205ba4", "#036b65", "#515d70", "#92400e"
    font, bold = ("TkDefaultFont", 9), ("TkDefaultFont", 10, "bold")

    def res(x, y, label, vertical=False, color=ink, side="left"):
        if vertical:
            canvas.create_rectangle(x-6, y-16, x+6, y+16, outline=color, width=2, fill="white")
            if side == "left":
                canvas.create_text(x-10, y, text=label, anchor="e", fill=color, font=font)
            else:
                canvas.create_text(x+10, y, text=label, anchor="w", fill=color, font=font)
        else:
            canvas.create_rectangle(x-18, y-6, x+18, y+6, outline=color, width=2, fill="white")
            canvas.create_text(x, y-15, text=label, fill=color, font=font)

    def dot(x, y, color):
        canvas.create_oval(x-4, y-4, x+4, y+4, fill=color, outline="")

    left, right = 20, w*.30
    canvas.create_rectangle(left, 16, right, 284, fill="#f2f7fb", outline="#c8d8e6")
    canvas.create_rectangle(left, 16, right, 48, fill=ink, outline="")
    canvas.create_text((left+right)/2, 32, text=board, fill="white", font=bold)
    pack_l, pack_r = w*.78, w-20
    canvas.create_rectangle(pack_l, 16, pack_r, 284, fill="#f2f7fb", outline="#c8d8e6")
    canvas.create_rectangle(pack_l, 16, pack_r, 48, fill=ink, outline="")
    canvas.create_text((pack_l+pack_r)/2, 32, text="Makita LXT pack", fill="white", font=bold)
    y_vcc, y_en, y_ow, y_gnd, y_bp = 70, 130, 180, 256, 222
    for y, pin, color in ((y_vcc, vcc, amber), (y_en, en + "  enable", blue), (y_ow, ow + "  1-Wire", green), (y_gnd, "GND", grey)):
        canvas.create_text(right-8, y, text=pin, anchor="e", fill=color, font=bold)
        dot(right, y, color)
    for y, pin, color in ((y_en, "Enable", blue), (y_ow, "1-Wire data", green), (y_bp, "VBAT+", amber), (y_gnd, "VBAT−", grey)):
        canvas.create_text(pack_l+10, y, text=pin, anchor="w", fill=color, font=bold)
        dot(pack_l, y, color)
    x_pu1, x_pu2, x_sr = w*.38, w*.46, w*.64
    canvas.create_line(right, y_vcc, x_pu2, y_vcc, fill=amber, width=2)
    for x, y, color in ((x_pu1, y_en, blue), (x_pu2, y_ow, green)):
        canvas.create_line(x, y_vcc, x, y, fill=color, width=2)
        mid = (y_vcc+y_en)/2 if y == y_en else (y_en+y_ow)/2
        res(x, mid, "4.7 kΩ", vertical=True, color=color, side="left" if y == y_en else "right")
        dot(x, y_vcc, amber)
        dot(x, y, color)
        canvas.create_line(right, y, pack_l, y, fill=color, width=2)
        res(x_sr, y, "120 Ω", color=color)
    canvas.create_line(right, y_gnd, pack_l, y_gnd, fill=grey, width=2)
    x_ld = w*.72
    canvas.create_line(x_ld, y_bp, pack_l, y_bp, fill=amber, width=2, dash=(4, 3))
    canvas.create_line(x_ld, y_bp, x_ld, y_gnd, fill=amber, width=2, dash=(4, 3))
    res(x_ld, (y_bp+y_gnd)/2, "", vertical=True, color=amber)
    dot(x_ld, y_gnd, grey)
    canvas.create_text(x_ld-14, y_bp-8, text="optional 1 kΩ wake-up load", anchor="e", fill=amber, font=font)
    canvas.create_text(w*.53, 296, text="Signal names only: confirm the pad positions on your own pack before connecting.",
                       fill=grey, font=font)


class USBHelp:
    def _tab_drivers(self, nb):
        self.help_nb = nb
        page = self.driver_page = ttk.Frame(nb,padding=10)
        nb.add(page,text="Hardware drivers")
        rail = ttk.Frame(page)
        rail.pack(side="left",fill="y",padx=(0,12))
        self.usb_buttons = {}
        for name in GUIDE:
            b = ttk.Button(rail,text=name,width=23,command=lambda n=name:self.show_device(n))
            b.pack(fill="x")
            self.usb_buttons[name] = b
        self.usb_title = ttk.Label(page,style="Heading.TLabel")
        self.usb_title.pack(anchor="w",pady=(0,6))
        bar = ttk.Frame(page)
        bar.pack(side="bottom",fill="x",pady=4)
        ttk.Button(bar,text="Scan USB",style="Accent.TButton",command=self.scan_usb).pack(side="left")
        ttk.Button(bar,text="Vendor page",command=lambda:webbrowser.open(GUIDE[self.usb_name][-1])).pack(side="left",padx=3)
        if WIN:
            ttk.Button(bar,text="Windows Update",command=lambda:os.startfile("ms-settings:windowsupdate")).pack(side="left")
            ttk.Button(bar,text="Device Manager",command=lambda:os.startfile("devmgmt.msc")).pack(side="left",padx=3)
        else:
            ttk.Button(bar,text="Save HID access rule",command=self.export_rule).pack(side="left")
        self.usb_text = ScrolledText(page,height=12,width=40,padx=12,pady=8,wrap="word",font="TkDefaultFont",spacing2=3)
        self.usb_text.pack(fill="both",expand=True)
        self.usb_text.tag_configure("head",foreground="#006860",font=("TkDefaultFont",10,"bold"))
        self.show_device("CP2112")
        wire = self.wire_page = ttk.Frame(nb,padding=10)
        nb.add(wire,text="Wiring")
        row = ttk.Frame(wire)
        row.pack(fill="x")
        ttk.Label(row,text="Connection",style="Heading.TLabel").pack(side="left")
        self.wire_pick = ttk.Combobox(row,state="readonly",values=list(WIRING),width=33)
        self.wire_pick.pack(side="left",padx=10)
        self.wire_pick.current(0)
        self.wire_pick.bind("<<ComboboxSelected>>",self.render_wire)
        ttk.Button(row,text="Use selection",command=self.match_wire).pack(side="left")
        ttk.Button(row,text="Laptop pinout",command=self.open_laptop).pack(side="left",padx=4)
        self.canvas_wire = Canvas(wire,height=205,background="white",highlightthickness=0)
        self.canvas_wire.pack(fill="x",pady=8)
        self.canvas_wire.bind("<Configure>",self.render_wire)
        self.wire_note = ScrolledText(wire,wrap="word",height=5,font="TkDefaultFont",padx=10,pady=6)
        self.wire_note.pack(fill="both",expand=True)
        self.wire_note.tag_configure("warn",foreground="#92400e")
        self.render_wire()

    def show_device(self,name):
        self.usb_name = name
        role,windows,linux,use,url = GUIDE[name]
        for key,b in self.usb_buttons.items():
            b.configure(style="Accent.TButton" if key == name else "TButton")
        self.usb_title.configure(text=name + "   /   " + role)
        box = self.usb_text
        box.configure(state="normal")
        box.delete("1.0","end")
        sections = [("HOW TO USE", use),("WINDOWS",windows),("LINUX",linux)]
        if WIN:
            sections.append(("SETUP", "Open Windows Update → Advanced options → Optional updates → Driver updates. Match the device in Device Manager. For vendor-only software use Vendor page. No installer runs automatically."))
        elif name in ("CP2112", "MCP2221(A)"):
            sections.append(("LINUX DESKTOP ACCESS","On a systemd desktop save the rule, review it and run these commands in its folder if you administer this PC. Reconnect USB afterwards.\n\nsudo install -m 0644 " + RULEFILE + " /etc/udev/rules.d/\nsudo udevadm control --reload-rules"))
        elif "serial" in role.lower() or "bridge" in role.lower() or name=="USB-ISS":
            sections.append(("LINUX SERIAL ACCESS",'Check the device group with ls -l on the detected port. On Debian/Ubuntu if the group is dialout, run sudo usermod -aG dialout "$USER" then sign out and in.'))
        for title,body in sections:
            box.insert("end",title+"\n","head")
            box.insert("end",body+"\n\n")
        box.configure(state="disabled")

    def scan_usb(self):
        self.show_device(self.usb_name)
        box = self.usb_text
        box.configure(state="normal")
        box.insert("1.0",scan()+"\n\n")
        box.insert("1.0","USB INVENTORY   /   Port visibility only. Confirm model separately.\n","head")
        box.configure(state="disabled")
        box.yview_moveto(0)

    def export_rule(self):
        folder = filedialog.askdirectory(title="Save CP2112 / MCP2221 desktop access rule")
        if folder:
            try:
                with (Path(folder)/RULEFILE).open("x",encoding="ascii") as out:
                    out.write(RULE)
                self.show_device(self.usb_name)
                self.usb_text.yview_moveto(1)
            except OSError as exc:
                messagebox.showerror("HID access rule",str(exc))

    def match_wire(self):
        kind = self._kind()
        if kind == "obi":
            key = "ESP32-C3 • Makita OBI" if self.fw_board.get()=="esp32c3" else "Uno R3 / Nano • Makita OBI"
        elif kind == "diy":
            key = "ESP32-C3 • SMBus" if self.fw_board.get()=="esp32c3" else "Uno R3 / Nano • SMBus"
        elif kind == "ev2400":
            return messagebox.showinfo("TI adapter","Select EV2300 or EV2400 manually after checking the reference on your hardware.")
        elif kind in ("cp2112","mcp2221","usbiss"):
            key = {"cp2112":"CP2112","mcp2221":"MCP2221(A)","usbiss":"USB-ISS"}[kind]
        else:
            return messagebox.showinfo("Wiring","The simulator needs no cables. Choose a real adapter diagram manually.")
        self.wire_pick.set(key)
        self.render_wire()

    def render_wire(self,event=None):
        name = self.wire_pick.get()
        makita = name in MAKITA_PINS
        height = 310 if makita else 205
        if int(self.canvas_wire.cget("height")) != height:
            self.canvas_wire.configure(height=height)
        (draw_makita if makita else draw)(self.canvas_wire,name)
        box = self.wire_note
        box.configure(state="normal")
        box.delete("1.0","end")
        box.insert("end",WIRING[name][-1]+"\n\n")
        if makita:
            box.insert("end",MAKITA_NOTES.format(vcc=MAKITA_PINS[name][1])+"\n\n")
        box.insert("end","Signal map only. Confirm the exact connector orientation, ground, voltage and circuit before wiring. Leave pack power and adapter power pins disconnected from each other. Disconnect the pack before flashing. USB serial chips alone cannot read a battery.","warn")
        box.configure(state="disabled")
