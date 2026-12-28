"""Bench functions that work on every pack: capacity test, pack history and the PDF repair report.

Nothing here talks to a pack. The capacity test counts charge from a load or meter log (time, current), the
history keeps readings per pack in a local folder, and the report is a plain PDF written with no extra library.
"""
import csv
import io
import json
import re
import time
from datetime import datetime
from pathlib import Path


# ---- capacity test ----

def parse_current_log(text):
    """CSV or two-column text: time in seconds and current in amperes (discharge positive or negative).
    Returns [(t_s, a)] sorted by time."""
    rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))
    rows = [r for r in rows if r and any(c.strip() for c in r)]
    if not rows:
        raise ValueError("The log is empty")
    t_col, a_col, start = 0, 1, 0
    head = [c.strip().lower() for c in rows[0]]
    if any(re.search(r"[a-z]", c) for c in head):
        t_col = next((i for i, c in enumerate(head) if c.startswith(("time", "elapsed", "sec"))
                      or c in ("t", "t_s", "t [s]", "s")), None)
        a_col = next((i for i, c in enumerate(head) if "current" in c or c.startswith("amp")
                      or c in ("a", "i", "i_a", "i [a]")), None)
        if t_col is None or a_col is None:
            raise ValueError("Name the columns time and current, or give two numbers per line")
        start = 1
    out = []
    for n, row in enumerate(rows[start:], start + 1):
        try:
            out.append((float(row[t_col]), float(row[a_col])))
        except (ValueError, IndexError):
            raise ValueError(f"Line {n} is not two numbers") from None
    out.sort()
    if len(out) < 2:
        raise ValueError("The log needs at least two readings")
    return out


def capacity(log, rated_mah=None):
    """Trapezoid integral of |current| over time. Returns a dict with mAh, hours and health against rated."""
    mah = 0.0
    for (t0, a0), (t1, a1) in zip(log, log[1:]):
        if t1 - t0 > 600:
            raise ValueError(f"Gap of {t1 - t0:.0f} s in the log at {t0:.0f} s: readings are missing")
        mah += (abs(a0) + abs(a1)) / 2 * (t1 - t0) / 3.6
    hours = (log[-1][0] - log[0][0]) / 3600
    out = {"mah": round(mah), "hours": round(hours, 2), "rated_mah": rated_mah, "health_pct": None}
    if rated_mah:
        out["health_pct"] = round(mah * 100 / rated_mah, 1)
    return out


def capacity_text(result):
    line = f"Measured {result['mah']} mAh in {result['hours']} h."
    if result["health_pct"] is not None:
        line += f" Rated {result['rated_mah']} mAh, so {result['health_pct']} % of rated."
    return line


# ---- pack history ----

def history_root():
    return Path.home() / "Documents" / "BMS Analyzer" / "pack-history"


def _safe(pack_id):
    pack_id = (pack_id or "").strip()
    if not pack_id or len(pack_id) > 60 or ".." in pack_id or not re.fullmatch(r"[\w .\-#/]+", pack_id):
        raise ValueError("Pack ID: up to 60 letters, digits, spaces and . - # /")
    return re.sub(r"[ /#]", "_", pack_id)


class History:
    def __init__(self, root=None):
        self.root = Path(root) if root else history_root()

    def _file(self, pack_id):
        return self.root / (_safe(pack_id) + ".json")

    def add(self, pack_id, kind, values, note=""):
        record = {"time": datetime.now().isoformat(timespec="seconds"), "kind": kind, "values": values, "note": note}
        items = self.items(pack_id)
        items.append(record)
        self.root.mkdir(parents=True, exist_ok=True)
        path = self._file(pack_id)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"pack": pack_id, "records": items}, indent=1), encoding="utf-8")
        tmp.replace(path)
        return record

    def items(self, pack_id):
        path = self._file(pack_id)
        if not path.is_file():
            return []
        data = json.loads(path.read_text(encoding="utf-8"))
        return list(data.get("records", []))

    def packs(self):
        if not self.root.is_dir():
            return []
        return sorted(json.loads(p.read_text(encoding="utf-8")).get("pack", p.stem) for p in self.root.glob("*.json"))

    def last(self, pack_id, kind):
        return next((r for r in reversed(self.items(pack_id)) if r["kind"] == kind), None)

    def trend(self, pack_id):
        """Readable lines: each record with the change in capacity and cell spread since the previous one."""
        out, prev = [], {}
        for r in self.items(pack_id):
            v = r["values"]
            parts = [f"{r['time']}  {r['kind']}"]
            for key, unit in (("mah", "mAh"), ("spread_mv", "mV spread"), ("health_pct", "% health")):
                if key in v and v[key] is not None:
                    change = ""
                    if key in prev and prev[key] is not None:
                        change = f" ({v[key] - prev[key]:+g})"
                    parts.append(f"{v[key]:g} {unit}{change}")
                    prev[key] = v[key]
            if r.get("note"):
                parts.append(r["note"])
            out.append("  ".join(parts))
        return out


# ---- PDF report (no extra library) ----

def _pdf_text(s):
    s = s.encode("latin-1", "replace").decode("latin-1")
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap(line, width=92):
    words, out, cur = line.split(" "), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > width and cur:
            out.append(cur)
            cur = "    " + w
        else:
            cur = (cur + " " + w) if cur else w
    out.append(cur)
    return out


def write_pdf(path, title, sections):
    """sections: [(heading, [lines])]. A4, Helvetica, automatic page breaks."""
    lines = [("title", title), ("small", "Battery BMS Analyzer repair report, " + datetime.now().strftime("%Y-%m-%d %H:%M")),
             ("text", "")]
    for heading, rows in sections:
        lines.append(("head", heading))
        for row in rows:
            for part in _wrap(str(row)):
                lines.append(("text", part))
        lines.append(("text", ""))
    pages, cur, y = [], [], 800
    sizes = {"title": (16, 24), "head": (12, 20), "text": (9.5, 13), "small": (8, 12)}
    for kind, text in lines:
        size, step = sizes[kind]
        if y - step < 50:
            pages.append(cur)
            cur, y = [], 800
        y -= step
        font = "/F2" if kind in ("title", "head") else "/F1"
        cur.append(f"BT {font} {size} Tf 50 {y} Td ({_pdf_text(text)}) Tj ET")
    pages.append(cur)
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", None,
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"]
    kids = []
    for number, page in enumerate(pages, 1):
        footer = f"BT /F1 8 Tf 50 30 Td (Page {number} of {len(pages)}) Tj ET"
        stream = "\n".join(page + [footer]).encode("latin-1")
        objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode("latin-1") + stream + b"\nendstream")
        content = len(objects)
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {content} 0 R "
                       "/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> >>")
        kids.append(len(objects))
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in kids)}] /Count {len(kids)} >>"
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(out))
        body = obj if isinstance(obj, bytes) else obj.encode("latin-1")
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    Path(path).write_bytes(bytes(out))
    return len(pages)


def repair_report(pack_id, model, history, validation, technician_note=""):
    """Build report sections from a pack's history records."""
    items = history.items(pack_id) if pack_id else []
    sections = [("Pack", [f"Pack ID: {pack_id or 'not given'}", f"Model / board: {model or 'not given'}"])]
    if items:
        first, last = items[0], items[-1]
        sections.append(("First reading", [f"{first['time']} {first['kind']}"] + _values(first["values"])))
        sections.append(("Latest reading", [f"{last['time']} {last['kind']}"] + _values(last["values"])))
        sections.append(("History", history.trend(pack_id)))
        service = [f"{r['time']}  {r['note'] or r['kind']}" for r in items if r["kind"].startswith("service")]
        if service:
            sections.append(("Service actions (what was written or cleared)", service))
    else:
        sections.append(("Readings", ["No readings saved for this pack yet."]))
    sections.append(("Validation status", [validation]))
    if technician_note:
        sections.append(("Technician note", [technician_note]))
    sections.append(("Notice", ["Readings come from the technician's instruments and the pack's own reports. "
                                "This report does not certify the pack as safe."]))
    return sections


def _values(values):
    out = []
    for k, v in values.items():
        if isinstance(v, (list, tuple)):
            v = ", ".join(str(x) for x in v)
        out.append(f"{k.replace('_', ' ')}: {v}")
    return out
