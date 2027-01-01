"""Live pinout finder window (read-only). Logic lives in pinout_finder.py."""
import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from tkinter.scrolledtext import ScrolledText

import bms_pinout as pin
import pinout_finder as pf

SAFETY = ("READ-ONLY. Disconnect the pack from any device. With a multimeter, measure every pad against the pack's "
          "negative terminal and type the voltages below. Only pads that read 2-5.5 V are offered for the SDA and SCL "
          "leads. Never put a bus lead on ground, pack+ or a higher pad: the adapter pulls bus lines low when it talks. "
          "Keep GND connected. Reads pause whenever a lead has to move: move it, then press Continue. "
          "The app only reads; it sends no unseal, reset or other write. Test on a real pack carefully first.")


class PinoutFinderWindow:
    def __init__(self, app):
        self.app = app
        self.stop = threading.Event()
        self.resume = threading.Event()     # cleared = reads paused while the technician moves the leads
        self.resume.set()
        self.running = False
        self.finder = None
        self.pads = {}
        self.pack_v = None
        w = self.win = tk.Toplevel(app.root)
        w.title("Live pinout finder (read-only)")
        w.geometry("760x620")
        ttk.Label(w, text=SAFETY, wraplength=730, foreground="#b45309").pack(anchor="w", padx=8, pady=6)

        row = ttk.Frame(w, padding=(8, 0))
        row.pack(fill="x")
        ttk.Label(row, text="Pack voltage (V):").pack(side="left")
        self.e_pack = ttk.Entry(row, width=8)
        self.e_pack.pack(side="left", padx=4)
        ttk.Label(row, text="Brand / part (optional):").pack(side="left", padx=(12, 0))
        self.e_brand = ttk.Entry(row, width=10)
        self.e_brand.pack(side="left", padx=2)
        self.e_part = ttk.Entry(row, width=14)
        self.e_part.pack(side="left", padx=2)

        row2 = ttk.Frame(w, padding=(8, 4))
        row2.pack(fill="x")
        ttk.Label(row2, text="Pad voltages (pad=volts):").pack(side="left")
        self.e_pads = ttk.Entry(row2, width=60)
        self.e_pads.insert(0, "1=0, 2=0, 3=3.3, 4=3.3, 5=1.2, 6=12.4")
        self.e_pads.pack(side="left", padx=4, fill="x", expand=True)

        btns = ttk.Frame(w, padding=(8, 2))
        btns.pack(fill="x")
        ttk.Button(btns, text="Check pads", command=self.check_pads).pack(side="left")
        self.start_btn = ttk.Button(btns, text="Start live finder", command=self.toggle)
        self.start_btn.pack(side="left", padx=4)
        ttk.Button(btns, text="Next pair", command=self.next_pair).pack(side="left", padx=4)
        self.cont_btn = ttk.Button(btns, text="Leads moved, continue", command=self.cont, state="disabled")
        self.cont_btn.pack(side="left", padx=4)
        self.save_btn = ttk.Button(btns, text="Save to my pinouts", command=self.save, state="disabled")
        self.save_btn.pack(side="left", padx=4)

        self.status = ttk.Label(w, text="Measure the pads, then press Check pads.", font=("TkDefaultFont", 11, "bold"),
                                wraplength=730)
        self.status.pack(anchor="w", padx=8, pady=4)
        self.wire = ttk.Label(w, text="", font=("TkFixedFont", 11), wraplength=730)
        self.wire.pack(anchor="w", padx=8)
        self.log = ScrolledText(w, height=18, wrap="word")
        self.log.pack(fill="both", expand=True, padx=8, pady=6)
        w.protocol("WM_DELETE_WINDOW", self.close)

    # ---- pads and candidates ----
    def _say(self, text):
        self.log.insert("end", text + "\n")
        self.log.see("end")

    def check_pads(self):
        try:
            self.pack_v = float(self.e_pack.get()) if self.e_pack.get().strip() else None
            self.pads = pf.parse_pads(self.e_pads.get())
        except ValueError as e:
            messagebox.showerror("Pinout finder", str(e), parent=self.win)
            return None
        known = []
        if self.e_part.get().strip():
            for r in pin.find_pinout(pin.load_pinouts(), self.e_brand.get().strip(), self.e_part.get().strip()):
                try:
                    known.append(pin.parse_pinout(r["pinout"], r["pins"] or None))
                    self._say("Database: %s %s  %s  (%s, unverified)" % (r["brand"], r["part"], r["pinout"], r["source"]))
                except ValueError:
                    pass
        for p in sorted(self.pads):
            self._say("pad %d  %5.2f V  -> %s" % (p, self.pads[p], pf.classify_pad(self.pads[p], self.pack_v)[1]))
        cands = pf.bus_pairs(self.pads, self.pack_v, known)
        if not cands:
            self.status.config(text="No pad reads 2-5.5 V, so no safe SDA/SCL candidate. Wake the pack or re-measure.")
            return []
        self.candidates = cands
        self.status.config(text="%d SDA/SCL pairs to try%s. Press Start live finder." %
                           (len(cands), " (database match first)" if cands[0]["known"] else ""))
        self._show(cands[0])
        return cands

    def _show(self, c):
        if not c:
            return
        self.wire.config(text="Connect:  adapter GND -> pad %s    SDA -> pad %d    SCL -> pad %d%s" %
                         (c["gnd"] if c["gnd"] else "(no ground pad found!)", c["sda"], c["scl"],
                          "   [database match]" if c["known"] else ""))

    def next_pair(self):
        if self.finder and self.finder.candidates:
            self.finder.idx = (self.finder.idx + 1) % len(self.finder.candidates)
            self.finder.fails = 0
            self._show(self.finder.candidate)
            if self.running:
                self._pause()

    def _pause(self):
        """Stop bus traffic while the leads move. Keep GND connected; move only SDA/SCL between measured pads."""
        self.resume.clear()
        self.cont_btn.config(state="normal")
        self.status.config(text="PAUSED, no reads. Move SDA/SCL to the pads shown (keep GND on), then press "
                                "'Leads moved, continue'.")

    def cont(self):
        self.cont_btn.config(state="disabled")
        self.resume.set()

    # ---- live loop ----
    def toggle(self):
        if self.running:
            self.stop.set()
            return
        if not getattr(self.app, "adapter", None):
            messagebox.showwarning("Pinout finder", "Connect an adapter first. For a demo, turn on the simulated pack in Settings › Preferences.",
                                   parent=self.win)
            return
        cands = self.check_pads()
        if not cands:
            return
        self.finder = pf.Finder(self.app.adapter, cands)
        self.stop.clear()
        self.resume.set()
        self.running = True
        self.save_btn.config(state="disabled")
        self.start_btn.config(text="Stop")
        self.q = queue.Queue()
        threading.Thread(target=self._loop, daemon=True).start()
        self.win.after(100, self._poll)

    def _loop(self):
        # Worker thread: only reads and queues results. All Tk calls happen in _poll on the GUI thread.
        try:
            while not self.stop.is_set():
                r = self.finder.step()
                self.q.put(("step", r))
                if r["state"] == "locked":
                    break
                if r["moved"]:
                    self.resume.clear()
                    self.q.put(("pause", None))
                self.stop.wait(1.0)
                while not self.resume.is_set() and not self.stop.is_set():
                    self.resume.wait(0.2)
        except Exception as e:  # noqa: BLE001
            self.q.put(("say", "Stopped: %s" % e))
        finally:
            self.q.put(("done", None))

    def _poll(self):
        try:
            while True:
                kind, item = self.q.get_nowait()
                if kind == "step":
                    self._update(item)
                elif kind == "pause":
                    self._pause()
                elif kind == "say":
                    self._say(item)
                else:
                    self.running = False
                    self.cont_btn.config(state="disabled")
                    self.start_btn.config(text="Start live finder")
        except queue.Empty:
            pass
        except tk.TclError:
            return                      # window closed
        if self.running or not self.q.empty():
            self.win.after(100, self._poll)

    def _update(self, r):
        c = r["candidate"]
        self.status.config(text="Attempt %d: %s" % (r["attempt"], r["hint"]))
        t = r["tried"]
        self._say("#%d SDA %s SCL %s: %s" % (r["attempt"], t and t["sda"], t and t["scl"], r["state"]))
        if r["moved"]:
            self._say("No good answer on this pair after %d tries: reads paused, move the leads to the next pair."
                      % self.finder.dwell)
            self._show(c)
        if r["state"] == "locked":
            v = r["values"]
            chip = r["locked"]["chip"]
            self.status.config(text="FOUND: SDA pad %d, SCL pad %d, GND pad %s. %.2f V. Device %s %s" %
                               (c["sda"], c["scl"], c["gnd"], v[0x09] / 1000.0, chip.get("manufacturer", ""),
                                chip.get("device", "")))
            if chip.get("profile"):
                self._say("Suggested controller profile: %s (a device name is a hint only)" % chip["profile"])
            self._say("Pinout: " + pf.pinout_text(c, self.pads, self.pack_v))
            self.save_btn.config(state="normal")
            try:
                self.app.root.bell()
            except Exception:  # noqa: BLE001
                pass

    def save(self):
        lk = self.finder and self.finder.locked
        if not lk:
            return
        brand = self.e_brand.get().strip() or "Unknown"
        part = self.e_part.get().strip() or (lk["chip"].get("device") or "unknown pack")
        text = pf.pinout_text(lk["candidate"], self.pads, self.pack_v)
        try:
            how = pin.add_pinout(brand, part, max(self.pads), text, note="found with the live pinout finder")
        except ValueError as e:
            messagebox.showerror("Pinout finder", str(e), parent=self.win)
            return
        self._say("Saved to your pinouts.user.txt (%s): %s %s %s" % (how, brand, part, text))

    def close(self):
        self.stop.set()
        self.win.destroy()


def open_finder(app):
    return PinoutFinderWindow(app)
