"""Desktop windows for the global firmware library: consent notice, contribution status, catalogue browser.

Rules live in fw_contrib. This module only asks, shows and schedules background work.
"""
import queue as _queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import fw_contrib as fc

KIND_LABELS = {"community_image": "Open firmware", "adapter_firmware": "Adapter firmware",
               "controller_profile": "Controller profile", "gauge_firmware": "Gauge firmware",
               "ec_firmware": "EC firmware", "data_flash": "Data flash", "eeprom": "EEPROM",
               "acpi_reference": "ACPI tables", "original_backup": "Original backup", "oem_package": "OEM package"}


def app_version():
    try:
        import firmware_library as fwlib
        return (fwlib.ROOT / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return ""


class ConsentDialog(tk.Toplevel):
    """Affirmative opt-in: the box starts unticked and Share stays disabled until it is ticked."""

    def __init__(self, parent):
        super().__init__(parent)
        self.title("Global firmware library")
        self.result = None
        self.transient(parent)
        body = ttk.Frame(self, padding=14)
        body.pack(fill="both", expand=True)
        txt = tk.Text(body, width=92, height=21, wrap="word", relief="flat")
        txt.insert("1.0", fc.NOTICE)
        txt.configure(state="disabled")
        txt.pack(fill="both", expand=True)
        self.agree = tk.BooleanVar(value=False)
        ttk.Checkbutton(body, variable=self.agree, command=self._toggle, text=(
            "I have read this and want eligible firmware uploaded automatically.")).pack(anchor="w", pady=(8, 4))
        row = ttk.Frame(body)
        row.pack(fill="x")
        self.share = ttk.Button(row, text="Share eligible firmware", command=lambda: self._done(True))
        self.share.state(["disabled"])
        self.share.pack(side="right")
        ttk.Button(row, text="Keep everything local", command=lambda: self._done(False)).pack(side="right", padx=6)
        self.protocol("WM_DELETE_WINDOW", lambda: self._done(None))

    def _toggle(self):
        self.share.state(["!disabled"] if self.agree.get() else ["disabled"])

    def _done(self, value):
        if value is True and not self.agree.get():
            return
        self.result = value
        self.destroy()

    @classmethod
    def ask(cls, parent):
        d = cls(parent)
        d.grab_set()
        parent.wait_window(d)
        return d.result


class Contributions:
    """App-wide controller: records library additions, asks once, uploads in the background."""

    def __init__(self, app, queue=None, uploader=None, interval_ms=60000):
        self.app, self.root = app, app.root
        self.queue = queue or fc.Queue()
        self.uploader = uploader or fc.Uploader(self.queue, app_version=app_version())
        self.interval_ms = interval_ms
        self.busy = False
        self.asked = False
        self.window = None
        self.listeners = []
        import firmware_library as fwlib
        fwlib.LISTENERS.append(self.on_library_add)
        import service_tools
        service_tools.EXTRACTION_LISTENERS.append(self.on_extraction)
        self.root.after(5000, self.tick)

    def state_text(self):
        c = fc.consent()
        s = self.queue.summary()
        share = ("Sharing ON since %s" % (c["at"] or "")[:10]) if c["opted_in"] else \
            ("Sharing OFF (local only)" if c["decided"] else "Sharing not set up (local only)")
        return "%s • queued %d • failed %d • accepted %d • duplicate %d • blocked %d" % (
            share, s["queued"] + s["uploading"], s["failed"], s["accepted"], s["duplicate"], s["blocked"])

    def on_library_add(self, data, info):
        if str(info.get("source", "")).startswith(fc.API_BASE):
            return None          # downloaded from the global library; nothing to contribute back
        meta = {"library_kind": info.get("kind", ""), "battery_model": info.get("model", ""),
                "controller": info.get("chip", ""), "hardware_revision": info.get("board", ""),
                "firmware_version": info.get("version", ""), "chemistry": info.get("chemistry", ""),
                "series": info.get("series", ""), "label": info.get("file", "")}
        entry = self.queue.record(data, meta, local_saved=True)
        self._notify()
        if entry["state"] == "queued":
            self.root.after(200, self.kick)
        elif not fc.consent()["decided"] and not self.asked and fc.assess(data, meta)["eligible"]:
            self.asked = True
            self.root.after(300, self.ask_consent)
        return entry

    def on_extraction(self, data, meta):
        entry = self.queue.record(data, meta, local_saved=True)
        self._notify()
        return entry

    def ask_consent(self):
        choice = ConsentDialog.ask(self.root)
        if choice is None:
            return None
        fc.set_consent(choice, queue=self.queue)
        self._notify()
        if choice:
            self.queue_existing()
        return choice

    def queue_existing(self):
        """Queue eligible files already on this computer (bundled open firmware, granted library files)."""
        rows, store = [], getattr(getattr(self.app, "fw_library", None), "store", None)
        try:
            rows = store.rows() if store else []
        except Exception:
            rows = []
        added = 0
        for grant, how, path in fc.migrate_candidates(rows):
            try:
                data = path.read_bytes() if path else store.fetch(grant["sha256"])
            except Exception:
                continue
            if data and self.queue.record(data, {"kind": grant["kind"], "label": grant.get("battery_model", "")})["state"] == "queued":
                added += 1
        self._notify()
        self.kick()
        return added

    def kick(self):
        if self.busy or not fc.consent()["opted_in"] or not self.queue.due():
            return False
        self.busy = True

        def work():
            try:
                self.uploader.run()
            finally:
                self.busy = False
                try:
                    self.root.after(0, self._notify)
                except RuntimeError:
                    pass
        threading.Thread(target=work, daemon=True).start()
        return True

    def tick(self):
        try:
            self.kick()
        finally:
            try:
                self.root.after(self.interval_ms, self.tick)
            except tk.TclError:
                pass

    def _notify(self):
        for fn in list(self.listeners):
            try:
                fn()
            except tk.TclError:
                self.listeners.remove(fn)
        if self.window is not None and self.window.winfo_exists():
            self.window.refresh()

    def open_status(self):
        if self.window is not None and self.window.winfo_exists():
            self.window.lift()
            return self.window
        self.window = StatusWindow(self.root, self)
        return self.window


class StatusWindow(tk.Toplevel):
    COLS = (("label", "File", 220), ("kind", "Category", 120), ("local", "Local", 70), ("cloud", "Cloud", 170),
            ("why", "Details", 380))

    def __init__(self, parent, ctl):
        super().__init__(parent)
        self.ctl = ctl
        self.title("Firmware sharing & uploads")
        self.geometry("980x420")
        top = ttk.Frame(self, padding=8)
        top.pack(fill="x")
        self.summary = ttk.Label(top, wraplength=940)
        self.summary.pack(fill="x", anchor="w")
        bar = ttk.Frame(top)
        bar.pack(fill="x", pady=4)
        ttk.Button(bar, text="Sharing settings…", command=self.settings).pack(side="left")
        ttk.Button(bar, text="Upload now", command=lambda: (ctl.kick(), self.refresh())).pack(side="left", padx=4)
        ttk.Button(bar, text="Queue eligible files on this computer", command=self.existing).pack(side="left")
        self.tree = ttk.Treeview(self, columns=[c[0] for c in self.COLS], show="headings")
        for key, title, width in self.COLS:
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, anchor="w")
        self.tree.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.refresh()

    def refresh(self):
        self.summary.configure(text=self.ctl.state_text() + ".  Local saves never depend on uploads.")
        self.tree.delete(*self.tree.get_children())
        for e in self.ctl.queue.entries():
            self.tree.insert("", "end", values=(e.get("label") or e["sha256"][:16],
                                                KIND_LABELS.get(e.get("kind", ""), e.get("kind", "")),
                                                e.get("local", ""), fc.STATE_LABELS.get(e["state"], e["state"]),
                                                " ".join(e.get("reasons") or []) or e["sha256"]))

    def settings(self):
        c = fc.consent()
        if c["opted_in"]:
            if messagebox.askyesno("Stop sharing", "Stop automatic uploads? Files not yet sent are withdrawn. Files "
                                   "already accepted stay in the global library.", parent=self):
                fc.set_consent(False, queue=self.ctl.queue)
        else:
            self.ctl.ask_consent()
        self.refresh()

    def existing(self):
        if not fc.consent()["opted_in"]:
            return messagebox.showinfo("Firmware sharing", "Turn sharing on first (Sharing settings…).", parent=self)
        n = self.ctl.queue_existing()
        messagebox.showinfo("Firmware sharing", "%d eligible file(s) queued." % n, parent=self)
        self.refresh()


class CatalogWindow(tk.Toplevel):
    """Global verified catalogue: search, trust state, offline cache, download with SHA-256 check."""

    def __init__(self, parent, query="", library=None, catalog=None):
        super().__init__(parent)
        self.title("Global firmware library")
        self.geometry("1020x460")
        self.library, self.catalog = library, catalog or fc.Catalog()
        self.rows, self.results = [], _queue.Queue()
        top = ttk.Frame(self, padding=8)
        top.pack(fill="x")
        self.q = tk.StringVar(value=query)
        ttk.Label(top, text="Search").pack(side="left")
        e = ttk.Entry(top, textvariable=self.q, width=40)
        e.pack(side="left", padx=4)
        e.bind("<Return>", lambda ev: self.search())
        ttk.Button(top, text="Search", command=self.search).pack(side="left")
        ttk.Button(top, text="Download & verify", command=self.download).pack(side="left", padx=6)
        self.status = ttk.Label(self, padding=(8, 0), wraplength=980,
                                text="Reviewed entries only • metadata from the shared library • no entry authorizes programming.")
        self.status.pack(fill="x", anchor="w")
        cols = (("model", "Battery", 200), ("manufacturer", "Maker", 110), ("controller", "Controller", 150),
                ("hw", "Board / rev", 90), ("version", "Firmware", 130), ("kind", "Category", 120),
                ("review", "Review", 90), ("licence", "Licence", 120))
        self.tree = ttk.Treeview(self, columns=[c[0] for c in cols], show="headings", selectmode="browse")
        for key, title, width in cols:
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, anchor="w")
        self.tree.pack(fill="both", expand=True, padx=8, pady=8)
        self.search()

    def search(self):
        q = self.q.get()
        self.status.configure(text="Searching…")

        def work():
            try:
                self.results.put(self.catalog.search(q))
            except Exception as exc:
                self.results.put(exc)
        threading.Thread(target=work, daemon=True).start()
        self.after(100, self._poll)

    def _poll(self):
        if self.results.empty():
            self.after(100, self._poll)
            return
        r = self.results.get()
        self.tree.delete(*self.tree.get_children())
        if isinstance(r, Exception):
            self.rows = []
            self.status.configure(text="Global catalogue unavailable: %s Local library remains available." % r)
            return
        self.rows = r["entries"]
        for i, e in enumerate(self.rows):
            self.tree.insert("", "end", iid=str(i), values=(e.get("battery_model"), e.get("manufacturer"),
                             e.get("controller"), e.get("hardware_revision"), e.get("firmware_version"),
                             KIND_LABELS.get(e.get("kind"), e.get("kind")), e.get("status"), e.get("licence")))
        trust = {"signed": "signature verified", "unsigned": "UNSIGNED catalogue (no signing key published yet)"}[r["trust"]]
        self.status.configure(text="%d reviewed entr%s • %s • %s%s • no entry authorizes programming." % (
            len(self.rows), "y" if len(self.rows) == 1 else "ies", trust, r["source"],
            (" (" + r["when"][:16] + ")") if r["source"] != "online" else ""))

    def download(self):
        sel = self.tree.selection()
        if not sel:
            return messagebox.showinfo("Global firmware library", "Select an entry first.", parent=self)
        entry = self.rows[int(sel[0])]
        folder = filedialog.askdirectory(parent=self, title="Folder for the downloaded file")
        if not folder:
            return
        try:
            path = self.catalog.download(entry, folder)
        except Exception as exc:
            return messagebox.showerror("Global firmware library", str(exc), parent=self)
        messagebox.showinfo("Global firmware library", "Saved and SHA-256 verified:\n%s\n\nCheck the exact controller, "
                            "board revision and programming path before any use. Nothing is programmed by the app."
                            % path, parent=self)
