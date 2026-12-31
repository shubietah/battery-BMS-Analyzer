"""Firmware library catalogue updates, independent of app releases (issue #71).

* The bundled catalogue (data/firmware_sources.json) is never changed or removed; an installed update only ADDS or
  REVISES public source records, so v1.8.0 entries, private imports and original backups are untouched.
* An update is a JSON manifest: {"schema": 1, "library": "<version>", "catalog": [source rows], "signature": {...}}.
  Every row that names a file must carry its pinned SHA-256 and size; rows from the bundled catalogue keep their hashes.
* Signed manifests (Ed25519) are verified when a trusted key is configured and the optional `cryptography` package is
  present. Without a key the manifest is reported as UNSIGNED (HTTPS source only) and installing it needs a confirm.
* Each installed version gets its own folder; history allows rollback and nothing is overwritten in place.
* Network failures, bad JSON, wrong schema, hash/size mismatches and unknown hosts leave the current library as it was.
* Nothing here flashes a device; downloads only land in the local cache after their hash matched.
"""
import base64
import hashlib
import json
import os
import time
import urllib.request
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

import firmware_library as fwlib

SCHEMA = 1
MAX_MANIFEST = 2 * 1024 * 1024
DEFAULT_URL = "https://raw.githubusercontent.com/shubietah/battery-BMS-Analyzer/main/data/library_manifest.json"
ALLOWED_HOSTS = {"raw.githubusercontent.com", "github.com"}
KEYS_FILE = fwlib.ROOT / "data" / "library_keys.json"
BUNDLED_MANIFEST = fwlib.ROOT / "data" / "library_manifest.json"
REQUIRED = ("kind", "chip")


class UpdateError(Exception):
    """Refused or failed update; the current library is unchanged."""


def cache_dir():
    return fwlib.location().parent / "library-updates"


def row_key(row):
    return (row.get("sha256") or "").lower() or row.get("download_url") or row.get("url") or json.dumps(row, sort_keys=True)


def trusted_keys(path=KEYS_FILE):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in (data.get("ed25519") or {}).items() if isinstance(v, str)}


def _canonical(manifest):
    body = {k: v for k, v in manifest.items() if k != "signature"}
    return json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")


def verify_signature(manifest, keys=None):
    """-> ('signed', key_id) | ('unsigned', reason). Raises UpdateError on a signature that does not verify."""
    sig = manifest.get("signature")
    keys = trusted_keys() if keys is None else keys
    if not sig:
        return "unsigned", "no signature in the manifest"
    key_id = sig.get("key_id", "")
    if key_id not in keys:
        return "unsigned", "signed with key '%s', which is not in the trusted key list" % key_id
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        from cryptography.exceptions import InvalidSignature
    except ImportError:
        return "unsigned", "signature present but the cryptography package is not installed to check it"
    try:
        Ed25519PublicKey.from_public_bytes(base64.b64decode(keys[key_id])).verify(
            base64.b64decode(sig.get("sig", "")), _canonical(manifest))
    except (InvalidSignature, ValueError) as exc:
        raise UpdateError("The manifest signature does not verify; nothing was installed.") from exc
    return "signed", key_id


def parse(blob):
    if len(blob) > MAX_MANIFEST:
        raise UpdateError("Manifest too large.")
    try:
        data = json.loads(blob.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise UpdateError("The manifest is not valid JSON.") from exc
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise UpdateError("Unsupported manifest schema (expected %d)." % SCHEMA)
    version = str(data.get("library") or "")
    if not version or any(ch in version for ch in "/\\:") or version.startswith("."):
        raise UpdateError("The manifest has no usable library version.")
    rows = data.get("catalog")
    if not isinstance(rows, list):
        raise UpdateError("The manifest has no catalogue list.")
    bundled = [json.dumps(r, sort_keys=True) for r in fwlib.CATALOG]
    for i, row in enumerate(rows):
        if isinstance(row, dict) and json.dumps(row, sort_keys=True) in bundled:
            continue                      # an unchanged bundled record (its own pinning rules already apply)
        if not isinstance(row, dict) or any(not row.get(k) for k in REQUIRED):
            raise UpdateError("Catalogue row %d lacks kind or chip." % (i + 1))
        if row.get("download_url"):
            host = urlsplit(row["download_url"]).hostname
            if urlsplit(row["download_url"]).scheme != "https" or host not in ALLOWED_HOSTS:
                raise UpdateError("Catalogue row %d downloads from an unapproved host." % (i + 1))
            sha = str(row.get("sha256", "")).lower()
            if len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
                raise UpdateError("Catalogue row %d has a download but no pinned SHA-256." % (i + 1))
            if not isinstance(row.get("size"), int) or not 0 < row["size"] <= fwlib.CAP:
                raise UpdateError("Catalogue row %d has no safe file size." % (i + 1))
    return data


def fetch(url=DEFAULT_URL, opener=urllib.request.urlopen, timeout=15):
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in ALLOWED_HOSTS:
        raise UpdateError("Update source must be an approved HTTPS host.")
    req = urllib.request.Request(url, headers={"User-Agent": "Shubietah-BMS-Library-Update/1", "Accept": "application/json"})
    try:
        with opener(req, timeout=timeout) as resp:
            blob = resp.read(MAX_MANIFEST + 1)
    except OSError as exc:
        raise UpdateError("Could not reach the update source (offline?): %s. The library is unchanged." % exc) from exc
    return blob


class Updates:
    def __init__(self, folder=None, bundled=None):
        self.folder = Path(folder or cache_dir())
        self.bundled = list(fwlib.CATALOG if bundled is None else bundled)

    # ---- state ----
    def _state_path(self):
        return self.folder / "state.json"

    def state(self):
        try:
            data = json.loads(self._state_path().read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (OSError, ValueError):
            pass
        return {"current": None, "history": []}

    def _save_state(self, data):
        self.folder.mkdir(parents=True, exist_ok=True)
        tmp = self._state_path().with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
        os.replace(tmp, self._state_path())

    def installed(self):
        cur = self.state().get("current")
        if not cur:
            return None
        try:
            return parse((self.folder / cur / "manifest.json").read_bytes())
        except (OSError, UpdateError):
            return None

    def version(self):
        m = self.installed()
        return m["library"] if m else "bundled with the app"

    # ---- catalogue ----
    def catalog(self):
        """Bundled rows first (never dropped), then rows the installed update adds; revised rows replace by key."""
        rows = {row_key(r): dict(r, origin="bundled") for r in self.bundled}
        m = self.installed()
        if m:
            for r in m["catalog"]:
                k = row_key(r)
                if k in rows and rows[k].get("sha256") and r.get("sha256") and rows[k]["sha256"].lower() != r["sha256"].lower():
                    continue          # a bundled file's pinned hash is never replaced by an update
                rows[k] = dict(rows.get(k, {}), **r, origin="update " + m["library"])
        return list(rows.values())

    def preview(self, manifest):
        current = {row_key(r): r for r in self.catalog()}
        incoming = {row_key(r): r for r in manifest["catalog"]}
        added = [r for k, r in incoming.items() if k not in current]
        changed = [r for k, r in incoming.items() if k in current and
                   {x: y for x, y in r.items() if x != "origin"} != {x: y for x, y in current[k].items() if x != "origin"}]
        kept = [r for k, r in current.items() if k not in incoming]
        return {"version": manifest["library"], "added": added, "changed": changed, "kept": kept,
                "same_version": manifest["library"] == self.version()}

    # ---- install / rollback ----
    def install(self, blob, allow_unsigned=False, keys=None):
        manifest = parse(blob)
        trust, why = verify_signature(manifest, keys)
        if trust != "signed" and not allow_unsigned:
            raise UpdateError("Unsigned manifest (%s). Confirm to install it from the HTTPS source." % why)
        target = self.folder / manifest["library"]
        if target.exists():
            old = (target / "manifest.json").read_bytes() if (target / "manifest.json").exists() else b""
            if hashlib.sha256(old).digest() != hashlib.sha256(blob).digest():
                raise UpdateError("Version %s is already installed with different content; nothing was overwritten."
                                  % manifest["library"])
        else:
            tmp = self.folder / (".incoming-%d" % int(time.time() * 1000))
            tmp.mkdir(parents=True)
            (tmp / "manifest.json").write_bytes(blob)
            os.replace(tmp, target)
        st = self.state()
        hist = [h for h in st.get("history", []) if h.get("version") != manifest["library"]]
        hist.append({"version": manifest["library"], "installed": time.strftime("%Y-%m-%d %H:%M:%S"),
                     "trust": trust, "detail": why, "sha256": hashlib.sha256(blob).hexdigest()})
        self._save_state({"current": manifest["library"], "history": hist, "previous": st.get("current")})
        return manifest, trust, why

    def rollback(self):
        """Go back to the previously active version, or to the bundled catalogue. Files stay on disk."""
        st = self.state()
        hist = st.get("history", [])
        cur = st.get("current")
        versions = [h["version"] for h in hist]
        if cur is None:
            raise UpdateError("Already on the catalogue bundled with the app.")
        idx = versions.index(cur) if cur in versions else len(versions)
        prev = versions[idx - 1] if idx > 0 else None
        self._save_state({"current": prev, "history": hist, "previous": cur})
        return prev

    # ---- assets ----
    def download_assets(self, rows=None, fetcher=fwlib.download_source, progress=None):
        """Explicit download of pinned public files into the cache (hash- and size-checked; nothing is flashed)."""
        rows = [r for r in (rows if rows is not None else self.catalog()) if r.get("download_url")]
        out = self.folder / "files"
        out.mkdir(parents=True, exist_ok=True)
        done = []
        for i, r in enumerate(rows, 1):
            dest = out / r["sha256"].lower()
            if not dest.exists():
                payload, _checked = fetcher(r)
                if hashlib.sha256(payload).hexdigest() != r["sha256"].lower():
                    raise UpdateError("SHA-256 mismatch for %s; file discarded." % r.get("file", r["download_url"]))
                tmp = dest.with_suffix(".part")
                tmp.write_bytes(payload)
                os.replace(tmp, dest)
            done.append((r, dest))
            if progress:
                progress(i, len(rows))
        return done

    # ---- export / import ----
    def export(self, path):
        m = self.installed() or {"schema": SCHEMA, "library": "bundled", "catalog": self.bundled}
        blob = json.dumps(m, indent=1, sort_keys=True).encode("utf-8")
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("manifest.json", blob)
            for r in m["catalog"]:
                f = self.folder / "files" / str(r.get("sha256", "")).lower()
                if r.get("sha256") and f.is_file():
                    z.write(f, "files/" + r["sha256"].lower())
        return path

    def import_bundle(self, path, allow_unsigned=False, keys=None):
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            if "manifest.json" not in names:
                raise UpdateError("Not a library bundle (no manifest.json).")
            blob = z.read("manifest.json")
            manifest = parse(blob)
            files = {}
            for n in names:
                if n.startswith("files/"):
                    data = z.read(n)
                    sha = n.split("/", 1)[1]
                    if hashlib.sha256(data).hexdigest() != sha:
                        raise UpdateError("Bundle file %s does not match its SHA-256; nothing was imported." % n)
                    files[sha] = data
        if manifest["library"] == "bundled":
            raise UpdateError("This bundle only holds the app's own catalogue; nothing to import.")
        result = self.install(blob, allow_unsigned=allow_unsigned, keys=keys)
        out = self.folder / "files"
        out.mkdir(parents=True, exist_ok=True)
        for sha, data in files.items():
            if not (out / sha).exists():
                (out / sha).write_bytes(data)
        return result


def bundled_manifest(version):
    """The manifest this app version publishes (written to data/library_manifest.json at release time)."""
    return {"schema": SCHEMA, "library": version, "catalog": [dict(r) for r in fwlib.CATALOG],
            "note": "Public source records only. Private firmware is never listed or published."}
