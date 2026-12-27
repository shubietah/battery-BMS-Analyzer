"""SWD programmer firmware setup, independent of battery firmware."""
import queue
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import webbrowser

import swd_probe as probe


def show(parent):
    data = probe.manifest()
    win = tk.Toplevel(parent)
    win.title("SWD programmer setup")
    win.geometry("680x440")
    frame = ttk.Frame(win, padding=8)
    frame.pack(fill="both", expand=True)
    rows = data["devices"]
    selection = tk.StringVar(value=rows[0]["name"])
    combo = ttk.Combobox(frame, textvariable=selection, state="readonly",
                         values=[r["name"] for r in rows], width=48)
    combo.pack(anchor="w")
    body = tk.Text(frame, wrap="word", height=12)
    body.pack(fill="both", expand=True, pady=6)
    status = tk.StringVar(value="")
    ttk.Label(frame, textvariable=status, wraplength=620).pack(anchor="w")
    results = queue.Queue()

    def selected():
        return next(r for r in rows if r["name"] == selection.get())

    def refresh(*_):
        row = selected()
        body.configure(state="normal")
        body.delete("1.0", "end")
        body.insert("end", probe.guide(row["id"]))
        if row["firmware"]:
            body.insert("end", "\n\nRelease: " + data["version"] + "\nSHA-256: " + row["firmware"]["sha256"])
        body.configure(state="disabled")
        enabled = "normal" if row["firmware"] else "disabled"
        fetch.configure(state=enabled)
        check.configure(state=enabled)
        status.set("Adapter firmware only — do not select a Dyson battery image.")

    def poll():
        try:
            key, path, payload, error = results.get_nowait()
        except queue.Empty:
            win.after(100, poll)
            return
        try:
            if error:
                raise ValueError(error)
            probe.save_verified(path, key, payload)
            status.set("Verified UF2 saved: " + path)
        except (OSError, ValueError) as exc:
            status.set(str(exc) + " — browser download and Verify local file are also available.")
        combo.configure(state="readonly")
        fetch.configure(state="normal")
        check.configure(state="normal")

    def download():
        row = selected()
        if not row["firmware"]:
            return
        path = filedialog.asksaveasfilename(parent=win, title="Save verified UF2 to PC (not to a target)",
                                            initialfile=row["firmware"]["name"], defaultextension=".uf2")
        if not path:
            return
        key = row["id"]
        combo.configure(state="disabled")
        fetch.configure(state="disabled")
        check.configure(state="disabled")
        status.set("Downloading and checking publisher SHA-256…")
        def worker():
            try:
                results.put((key, path, probe.download(key), None))
            except Exception as exc:
                results.put((key, path, None, str(exc)))
        threading.Thread(target=worker, daemon=True).start()
        win.after(100, poll)

    def verify_local():
        path = filedialog.askopenfilename(parent=win, title="Verify official UF2",
                                          filetypes=[("UF2 firmware", "*.uf2")])
        if path:
            try:
                status.set("Verified: " + probe.verify_file(path, selected()["id"]))
            except (OSError, ValueError) as exc:
                messagebox.showerror("Firmware check", str(exc), parent=win)

    buttons = ttk.Frame(frame)
    buttons.pack(fill="x", pady=6)
    fetch = ttk.Button(buttons, text="Download verified UF2…", command=download)
    fetch.pack(side="left", padx=2)
    check = ttk.Button(buttons, text="Verify local UF2…", command=verify_local)
    check.pack(side="left", padx=2)
    ttk.Button(buttons, text="Official release", command=lambda: webbrowser.open(data["source"])).pack(side="left", padx=2)
    ttk.Button(buttons, text="OpenOCD guide", command=lambda: webbrowser.open(
        "https://www.openocd.org/doc/html/Debug-Adapter-Configuration.html")).pack(side="left", padx=2)
    combo.bind("<<ComboboxSelected>>", refresh)
    refresh()
    return win
