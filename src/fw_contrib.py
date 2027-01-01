"""Global firmware library: consent, eligibility, offline contribution queue and the signed catalogue client.

Local saving is independent of the cloud: the local library keeps every file whatever happens here, offline or
not. After the user's one informed opt-in (not pre-ticked), every eligible extraction is queued automatically,
uploaded in the background with retries, and deduplicated by SHA-256. Each extraction shows two states:
local (saved / not saved) and cloud (local only, queued, uploading, duplicate, accepted, blocked, failed,
withdrawn). Nothing here claims cloud success without the server's answer.

Eligibility fails closed. A file goes to the cloud only when ALL of these hold:
  * the user opted in (and has not withdrawn);
  * its kind may be shared (EEPROM, data flash, ACPI tables, original backups and OEM packages never are: they can
    hold authentication or unseal keys, serial numbers, or the maker's code);
  * redistribution is permitted: its SHA-256 has a grant in data/contribution_policy.json, or its record carries
    an open licence and the https address of the published source;
  * it is within the size limit and the secret scan finds nothing.
Consent does not create redistribution rights, and no catalogue entry authorizes programming.
"""
import base64
import hashlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

API_BASE = "https://bms-firmware-api.shubietah.workers.dev"
CONSENT_VERSION = 1
MAX_BYTES = 4 * 1024 * 1024
MAX_RESPONSE = 1024 * 1024
UPLOAD_KINDS = ("community_image", "adapter_firmware", "controller_profile", "gauge_firmware", "ec_firmware")
OPEN_LICENCES = ("GPL-2.0-only", "GPL-2.0-or-later", "GPL-3.0-only", "GPL-3.0-or-later", "LGPL-2.1-only",
                 "LGPL-2.1-or-later", "LGPL-3.0-only", "LGPL-3.0-or-later", "MIT", "BSD-2-Clause", "BSD-3-Clause",
                 "Apache-2.0", "MPL-2.0", "CC0-1.0", "CC-BY-4.0", "ISC", "Zlib", "Unlicense")
STATES = ("local_only", "queued", "uploading", "duplicate", "accepted", "blocked", "failed", "withdrawn")
STATE_LABELS = {"local_only": "Local only", "queued": "Queued", "uploading": "Uploading", "duplicate": "Already in library",
                "accepted": "Accepted (pending review)", "blocked": "Blocked", "failed": "Failed, will retry",
                "withdrawn": "Withdrawn (not sent)"}
NOTICE = (
    "Share eligible firmware with the global BMS library\n\n"
    "When you turn this on, firmware the app extracts or imports that is ELIGIBLE is uploaded automatically to a "
    "shared global library, so other technicians can diagnose, recover and repair compatible batteries. You are not "
    "asked again for each file.\n\n"
    "• Eligible means: published under an open licence that allows redistribution, with its source address "
    "(for example GPL replacement firmware for Dyson packs, VESC BMS builds, adapter firmware). Maker firmware, your "
    "pack's data flash or EEPROM, original backups, OEM packages and laptop ACPI tables are never uploaded.\n"
    "• Nothing personal is sent: no name, account, e-mail, pack serial number, keys or passwords. A random "
    "installation code limits abuse.\n"
    "• Files are stored indefinitely and identified by SHA-256; the same file is stored once. Accepted files cannot "
    "be deleted later by you or by the app. New files stay unlisted until they are reviewed.\n"
    "• Saving to your local library is separate and always works, also offline or when an upload fails.\n"
    "• You can withdraw at any time. Withdrawing stops future uploads; files already accepted stay in the library.\n"
    "• Agreeing does not give anyone rights to a file that its licence does not give, does not prove a file is free "
    "of secrets, and never authorizes programming a battery.")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow a redirect: uploads and catalogue reads go to the fixed API host only."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, "redirect refused", headers, fp)


OPEN_URL = urllib.request.build_opener(_NoRedirect).open


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def data_dir():
    import theme
    return Path(theme.settings_path()).parent


def _root():
    import firmware_library as fwlib
    return fwlib.ROOT


# ---------------- consent ----------------

def consent(settings=None):
    import theme
    c = (settings if settings is not None else theme.load_settings()).get("fw_contrib") or {}
    opted = bool(c.get("opted_in")) and c.get("version") == CONSENT_VERSION
    return {"decided": "opted_in" in c and c.get("version") == CONSENT_VERSION, "opted_in": opted,
            "at": c.get("at"), "withdrawn_at": c.get("withdrawn_at")}


def set_consent(opt_in, path=None, queue=None):
    import theme
    opt_in = opt_in is True
    value = {"version": CONSENT_VERSION, "opted_in": opt_in, "at": now_iso()}
    if not opt_in:
        value["withdrawn_at"] = value["at"]
    theme.save_settings({"fw_contrib": value}, path)
    if not opt_in and queue is not None:
        queue.withdraw_pending()
    return value


# ---------------- eligibility ----------------

def load_policy(path=None):
    try:
        data = json.loads(Path(path or _root() / "data" / "contribution_policy.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"grants": [], "max_bytes": MAX_BYTES}
    grants = [g for g in data.get("grants", ()) if isinstance(g, dict) and re.fullmatch(r"[0-9a-f]{64}", g.get("sha256", ""))]
    return {"grants": grants, "max_bytes": min(int(data.get("max_bytes") or MAX_BYTES), MAX_BYTES)}


LIBRARY_KIND = {"Community image": "community_image", "Controller image": "gauge_firmware",
                "Original backup": "original_backup", "Donor": "original_backup", "OEM package": "oem_package",
                "Data flash / EEPROM": "data_flash"}
NEVER = {
    "data_flash": "Data flash and EEPROM can hold authentication and unseal keys, serial numbers and calibration data.",
    "eeprom": "Data flash and EEPROM can hold authentication and unseal keys, serial numbers and calibration data.",
    "original_backup": "An original backup of a pack is that pack's own data (keys, serial, maker's code).",
    "oem_package": "Maker's package; its licence does not allow redistribution.",
    "acpi_reference": "ACPI tables are the computer maker's code; kept locally for analysis only.",
}
PATTERNS = (
    (re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "private key block"),
    (re.compile(rb"\bssh-(rsa|ed25519) AAAA"), "SSH key"),
    (re.compile(rb"(?i)\b(password|passwd|api[_-]?key|secret)\s*[:=]\s*\S{4,}"), "credential assignment"),
    (re.compile(rb"(?i)(unseal|full[ _-]?access|auth(entication)?)[ _-]?key"), "security key field"),
    (re.compile(rb"(?i)[a-z]:\\users\\[^\\\x00]{2,}"), "Windows user folder path"),
    (re.compile(rb"/home/[a-z_][a-z0-9_-]{1,31}/"), "home folder path"),
)
EMAIL = re.compile(rb"[A-Za-z0-9._%+-]{2,}@[A-Za-z0-9-]+\.[A-Za-z]{2,}")


def scan_secrets(data, kind):
    found = [name for rx, name in PATTERNS if rx.search(data)]
    if kind != "community_image" and EMAIL.search(data):
        found.append("e-mail address")
    return found


def licence_open(licence):
    return isinstance(licence, str) and licence.strip().split(" ")[0] in OPEN_LICENCES


def assess(data, meta, policy=None, opted_in=True):
    """-> {"sha256", "kind", "eligible": bool, "state", "reasons": [...], "metadata": {...}} (no network)."""
    policy = policy or load_policy()
    data = bytes(data)
    sha = hashlib.sha256(data).hexdigest()
    kind = meta.get("kind") or LIBRARY_KIND.get(meta.get("library_kind", ""), "")
    out = {"sha256": sha, "kind": kind, "size": len(data), "eligible": False, "reasons": [], "metadata": {}}
    grant = next((g for g in policy["grants"] if g["sha256"] == sha), None)
    if grant:
        kind = out["kind"] = grant["kind"]
    if kind in NEVER:
        out["reasons"].append(NEVER[kind])
    elif kind not in UPLOAD_KINDS:
        out["reasons"].append("Unknown file category; only published open firmware is shared.")
    if not 0 < len(data) <= policy["max_bytes"]:
        out["reasons"].append("Size outside 1 byte to %d MiB." % (policy["max_bytes"] // 1048576))
    if grant:
        md = {k: grant.get(k, "") for k in ("kind", "manufacturer", "battery_model", "controller", "hardware_revision",
                                            "firmware_version", "memory_layout", "chemistry", "series", "category",
                                            "licence", "source_url")}
    else:
        md = {k: str(meta.get(k, "") or "").strip()[:128] for k in (
            "manufacturer", "battery_model", "controller", "hardware_revision", "firmware_version", "memory_layout",
            "chemistry", "series", "category", "licence", "source_url")}
        md["kind"] = kind
        if not licence_open(md["licence"]) or not md["source_url"].startswith("https://"):
            out["reasons"].append("No redistribution permission recorded (open licence and published source "
                                  "address needed).")
        if not md["manufacturer"] or not md["battery_model"]:
            out["reasons"].append("Manufacturer and battery model are needed.")
    md = {k: v for k, v in md.items() if v}
    found = scan_secrets(data, kind)
    if found:
        out["reasons"].append("Possible secrets or personal data: " + ", ".join(found) + ".")
    out["metadata"] = md
    out["eligible"] = not out["reasons"]
    out["state"] = ("blocked" if out["reasons"] else "queued" if opted_in else "local_only")
    return out


# ---------------- queue ----------------

class Queue:
    """Persistent contribution queue: <dir>/queue.json + <dir>/blobs/<sha256>. Thread-safe within one process."""

    def __init__(self, folder=None):
        self.folder = Path(folder) if folder else data_dir() / "contrib-queue"
        self.lock = threading.RLock()

    @property
    def index(self):
        return self.folder / "queue.json"

    def load(self):
        with self.lock:
            try:
                rows = json.loads(self.index.read_text(encoding="utf-8"))
                return rows if isinstance(rows, dict) else {}
            except (OSError, ValueError):
                return {}

    def _save(self, rows):
        self.folder.mkdir(parents=True, exist_ok=True)
        tmp = self.index.with_suffix(".tmp")
        tmp.write_text(json.dumps(rows, indent=1, sort_keys=True), encoding="utf-8")
        tmp.replace(self.index)

    def entries(self):
        return sorted(self.load().values(), key=lambda r: r.get("updated", ""), reverse=True)

    def get(self, sha):
        return self.load().get(sha)

    def record(self, data, meta, local_saved=True, opted_in=None, policy=None):
        """Record one extraction. Returns the entry with separate local and cloud states."""
        if opted_in is None:
            opted_in = consent()["opted_in"]
        a = assess(data, meta, policy, opted_in)
        with self.lock:
            rows = self.load()
            old = rows.get(a["sha256"])
            if old and old["state"] in ("queued", "uploading", "failed", "duplicate", "accepted"):
                old["local"] = "saved" if local_saved or old.get("local") == "saved" else "not saved"
                old["seen"] = old.get("seen", 1) + 1
                old["updated"] = now_iso()
                rows[a["sha256"]] = old
                self._save(rows)
                return dict(old)
            entry = {"sha256": a["sha256"], "kind": a["kind"], "size": a["size"], "state": a["state"],
                     "reasons": a["reasons"], "metadata": a["metadata"], "attempts": 0, "next_try": 0,
                     "local": "saved" if local_saved else "not saved", "label": str(meta.get("label") or
                                                                                  meta.get("file") or "")[:120],
                     "created": now_iso(), "updated": now_iso(), "seen": 1}
            if a["state"] == "queued":
                blob = self.folder / "blobs" / a["sha256"]
                blob.parent.mkdir(parents=True, exist_ok=True)
                if not blob.exists():
                    tmp = blob.with_suffix(".part")
                    tmp.write_bytes(bytes(data))
                    tmp.replace(blob)
            rows[a["sha256"]] = entry
            self._save(rows)
            return dict(entry)

    def update(self, sha, **fields):
        with self.lock:
            rows = self.load()
            if sha not in rows:
                return None
            rows[sha].update(fields, updated=now_iso())
            self._save(rows)
            return dict(rows[sha])

    def blob(self, sha):
        path = self.folder / "blobs" / sha
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != sha:
            raise ValueError("Queued file changed on disk")
        return data

    def drop_blob(self, sha):
        try:
            (self.folder / "blobs" / sha).unlink()
        except OSError:
            pass

    def due(self, now=None):
        now = time.time() if now is None else now
        return [r for r in self.entries() if r["state"] in ("queued", "failed") and r.get("next_try", 0) <= now]

    def withdraw_pending(self):
        with self.lock:
            rows = self.load()
            for sha, r in rows.items():
                if r["state"] in ("queued", "failed", "uploading"):
                    r.update(state="withdrawn", updated=now_iso(), reasons=["Sharing was turned off before upload."])
                    self.drop_blob(sha)
            self._save(rows)

    def summary(self):
        counts = {s: 0 for s in STATES}
        for r in self.load().values():
            counts[r["state"]] = counts.get(r["state"], 0) + 1
        return counts


# ---------------- uploader ----------------

class ServiceError(Exception):
    pass


def _client_file():
    return data_dir() / "contrib-client.json"


class Uploader:
    """Background uploads with bounded retries. Only https to the fixed API host."""

    def __init__(self, queue, api=API_BASE, opener=OPEN_URL, client_path=None, clock=time.time,
                 app_version=""):
        if not api.startswith("https://"):
            raise ValueError("API must be https")
        self.queue, self.api, self.opener, self.clock = queue, api.rstrip("/"), opener, clock
        self.client_path = Path(client_path) if client_path else _client_file()
        self.app_version = app_version

    def _client(self, renew=False):
        if not renew:
            try:
                c = json.loads(self.client_path.read_text(encoding="utf-8"))
                if re.fullmatch(r"[0-9a-f]{32}", c.get("client_id", "")) and re.fullmatch(r"[0-9a-f]{64}", c.get("token", "")):
                    return c
            except (OSError, ValueError, AttributeError):
                pass
        status, body, _ = self._request("POST", "/v1/clients", b"", {})
        if status != 201:
            raise ServiceError(body.get("error") or "registration refused (%d)" % status, status, body)
        c = {"client_id": body["client_id"], "token": body["token"], "created": now_iso()}
        self.client_path.parent.mkdir(parents=True, exist_ok=True)
        self.client_path.write_text(json.dumps(c), encoding="utf-8")
        try:
            os.chmod(self.client_path, 0o600)
        except OSError:
            pass
        return c

    def _request(self, method, path, data, headers):
        req = urllib.request.Request(self.api + path, data=data if method == "POST" else None, method=method,
                                     headers=dict(headers, **{"User-Agent": "BMS-Analyzer/" + (self.app_version or "1.9")}))
        try:
            with self.opener(req, timeout=30) as resp:
                raw = resp.read(MAX_RESPONSE + 1)
                status, hdrs = resp.status, dict(resp.headers)
        except urllib.error.HTTPError as exc:
            raw, status, hdrs = exc.read(MAX_RESPONSE + 1), exc.code, dict(exc.headers or {})
        if len(raw) > MAX_RESPONSE:
            raise ServiceError("response too large")
        try:
            body = json.loads(raw or b"{}")
        except ValueError:
            body = {}
        return status, body if isinstance(body, dict) else {}, hdrs

    def _backoff(self, entry, retry_after=None):
        attempts = entry.get("attempts", 0) + 1
        delay = retry_after if retry_after else min(6 * 3600, 60 * 2 ** min(attempts, 10))
        return {"attempts": attempts, "next_try": self.clock() + delay}

    def upload_one(self, entry):
        sha = entry["sha256"]
        if not consent()["opted_in"]:
            return self.queue.update(sha, state="withdrawn", reasons=["Sharing is turned off."])
        self.queue.update(sha, state="uploading")
        try:
            data = self.queue.blob(sha)
        except (OSError, ValueError) as exc:
            return self.queue.update(sha, state="blocked", reasons=["Queued copy unreadable: %s" % exc])
        meta = dict(entry["metadata"], app_version=self.app_version)
        meta_b64 = base64.urlsafe_b64encode(json.dumps(meta, separators=(",", ":")).encode()).decode()
        for attempt in (0, 1):
            try:
                c = self._client(renew=attempt == 1)
                status, body, hdrs = self._request("POST", "/v1/contributions", data, {
                    "Authorization": "Bearer %s.%s" % (c["client_id"], c["token"]),
                    "Content-Type": "application/octet-stream", "X-Content-SHA256": sha,
                    "X-Contribution": meta_b64})
            except ServiceError as exc:
                status, body, hdrs = (exc.args[1], exc.args[2], {}) if len(exc.args) > 2 else (0, {"error": str(exc)}, {})
            except (OSError, urllib.error.URLError) as exc:
                status, body, hdrs = 0, {"error": "offline or service unreachable (%s)" % getattr(exc, "reason", exc)}, {}
            if status == 401 and attempt == 0:
                continue
            break
        if status in (200, 201) and body.get("status") in ("accepted", "duplicate"):
            self.queue.drop_blob(sha)
            return self.queue.update(sha, state=body["status"], reasons=[], review=body.get("review", "pending"))
        if status in (400, 413, 422):
            self.queue.drop_blob(sha)
            return self.queue.update(sha, state="blocked", reasons=["Service refused: " + "; ".join(
                body.get("reasons") or [body.get("error") or "refused"])])
        retry_after = None
        if status == 429:
            try:
                retry_after = int({k.lower(): v for k, v in hdrs.items()}.get("retry-after", "3600"))
            except ValueError:
                retry_after = 3600
        if status == 403:
            retry_after = 6 * 3600
        why = body.get("error") or ("service answered %d" % status if status else "service unreachable")
        return self.queue.update(sha, state="failed", reasons=[why], **self._backoff(entry, retry_after))

    def run(self, limit=10):
        done = []
        for entry in self.queue.due(self.clock())[:limit]:
            done.append(self.upload_one(entry))
        return done


def migrate_candidates(library_rows=(), policy=None, root=None):
    """Eligible files already on this computer: bundled open firmware and local-library rows with a grant."""
    policy = policy or load_policy()
    root = Path(root or _root())
    present = {r.get("sha256"): r for r in library_rows}
    out = []
    for g in policy["grants"]:
        path = g.get("bundled_path")
        if path and (root / path).is_file():
            out.append((g, "bundled", root / path))
        elif g["sha256"] in present:
            out.append((g, "library", None))
    return out


# ---------------- catalogue client ----------------

class CatalogError(Exception):
    pass


def trusted_catalog_keys(path=None):
    try:
        data = json.loads(Path(path or _root() / "data" / "library_keys.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in (data.get("catalog_ed25519") or {}).items() if isinstance(v, str)}


def canonical(body):
    return json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")


def check_signature(body, keys):
    """-> 'signed' | 'unsigned'. Raises CatalogError when a signature is present but does not verify."""
    sig = body.get("signature")
    rest = {k: v for k, v in body.items() if k != "signature"}
    if not sig:
        if keys:
            raise CatalogError("Catalogue is not signed but a signing key is pinned; not used.")
        return "unsigned"
    key = keys.get(sig.get("key_id", ""))
    if not key:
        if keys:
            raise CatalogError("Catalogue signed with an unknown key; not used.")
        return "unsigned"
    import ed25519_verify
    try:
        ok = ed25519_verify.verify(base64.b64decode(key), canonical(rest), base64.b64decode(sig.get("value", "")))
    except (ValueError, TypeError):
        ok = False
    if not ok:
        raise CatalogError("Catalogue signature does not verify; not used.")
    return "signed"


def validate_entries(entries):
    good = []
    for e in entries if isinstance(entries, list) else []:
        if not isinstance(e, dict) or not re.fullmatch(r"[0-9a-f]{64}", str(e.get("sha256", ""))):
            continue
        if e.get("status") not in ("verified", "bench_tested"):
            continue
        if not isinstance(e.get("byte_size"), int) or not 0 < e["byte_size"] <= 16 * 1048576:
            continue
        good.append({k: (v if isinstance(v, (int, str)) else str(v)) for k, v in e.items()})
    return good


class Catalog:
    def __init__(self, api=API_BASE, opener=OPEN_URL, cache=None, keys=None):
        self.api, self.opener = api.rstrip("/"), opener
        self.cache = Path(cache) if cache else data_dir() / "global-catalog-cache.json"
        self.keys = trusted_catalog_keys() if keys is None else keys

    def _cached(self):
        try:
            data = json.loads(self.cache.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def search(self, q=""):
        """-> {"entries", "trust": signed|unsigned, "source": online|offline cache, "when"}."""
        from urllib.parse import urlencode
        q = (q or "").strip()[:128]
        try:
            with self.opener(self.api + "/v1/catalog?" + urlencode({"q": q}), timeout=15) as resp:
                raw = resp.read(MAX_RESPONSE + 1)
            if len(raw) > MAX_RESPONSE:
                raise CatalogError("Catalogue response too large")
            body = json.loads(raw)
            if not isinstance(body, dict):
                raise CatalogError("Unexpected catalogue response")
            trust = check_signature(body, self.keys)
            entries = validate_entries(body.get("entries"))
            cache = self._cached()
            cache[q] = {"entries": entries, "trust": trust, "when": now_iso()}
            self.cache.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.cache.with_suffix(".tmp")
            tmp.write_text(json.dumps(dict(list(cache.items())[-50:])), encoding="utf-8")
            tmp.replace(self.cache)
            return {"entries": entries, "trust": trust, "source": "online", "when": cache[q]["when"]}
        except CatalogError:
            raise
        except (OSError, ValueError, urllib.error.URLError) as exc:
            hit = self._cached().get(q)
            if hit:
                return dict(hit, source="offline cache", error=str(exc))
            raise CatalogError("Global catalogue unavailable and nothing cached for this search (%s)." % exc)

    def download(self, entry, folder):
        sha, size = entry["sha256"], entry["byte_size"]
        with self.opener(self.api + "/v1/blobs/" + sha, timeout=60) as resp:
            data = resp.read(size + 1)
        if len(data) != size or hashlib.sha256(data).hexdigest() != sha:
            raise CatalogError("Downloaded file does not match the catalogue (size or SHA-256); discarded.")
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / (sha + ".bin")
        path.write_bytes(data)
        return path


# ---------------- automatic candidate lookup ----------------

REQUIRED_FOR_LOOKUP = ("manufacturer", "battery_model", "controller", "hardware_revision", "firmware_version", "kind")


def lookup(observed, api=API_BASE, opener=OPEN_URL, keys=None):
    """Candidate firmware for a connected pack. Fails closed: missing identity -> no query at all."""
    import firmware_detection as fd
    missing = [f for f in REQUIRED_FOR_LOOKUP if fd.normalize(observed.get(f)) in fd.UNKNOWN]
    if missing:
        return {"state": "incomplete", "missing": missing, "candidates": [], "repair_authorized": False}
    from urllib.parse import urlencode
    q = urlencode({k: observed[k] for k in REQUIRED_FOR_LOOKUP})
    try:
        with opener(api.rstrip("/") + "/v1/match?" + q, timeout=15) as resp:
            body = json.loads(resp.read(MAX_RESPONSE))
        trust = check_signature(body, trusted_catalog_keys() if keys is None else keys)
    except CatalogError as exc:
        return {"state": "untrusted", "error": str(exc), "candidates": [], "repair_authorized": False}
    except (OSError, ValueError, urllib.error.URLError) as exc:
        return {"state": "offline", "error": str(exc), "candidates": [], "repair_authorized": False}
    rows = validate_entries(body.get("candidates"))
    ranked = fd.identify(observed, rows)
    return {"state": "checked", "trust": trust, "candidates": ranked, "repair_authorized": False}
