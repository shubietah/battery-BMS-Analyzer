"""Shubietah BMS Workbench — local, user-managed key store.

WHAT THIS IS (and is NOT):
  * A place for the technician to keep THEIR OWN pack keys between sessions, on THEIR OWN computer.
  * It starts EMPTY. It is never pre-populated from any source. This tool ships with NO keys.
  * It holds only keys the user typed in (or a key that successfully unsealed a pack, if the user turns
    auto-save on). These are the user's own, authorised keys, stored locally, NOT distributed with the app.
  * The file lives under the user's config dir (e.g. %APPDATA%\\ShubietahBMS on Windows). It is optionally
    protected with a master password: when set, the file is encrypted and useless without the password.

CRYPTO (stdlib only — no third-party dependency so the packaged .exe needs nothing extra):
  master password -> PBKDF2-HMAC-SHA256 (200k iters) -> 32-byte encryption key + 32-byte MAC key.
  Encrypt-then-MAC: a HMAC-SHA256 counter-mode keystream XORs the plaintext; a separate HMAC-SHA256 over
  nonce+ciphertext authenticates it (verified in constant time on load). Keys are tiny, so cost is nil.
  With NO master password the store is plaintext JSON and the app warns the user that the file is readable.
"""
import hashlib
import hmac
import json
import os
import struct
import time

VERSION = 1
KDF_ITERS = 200_000
MAGIC = "shubietah-bms-keystore"


# ---- crypto helpers (stdlib) ----------------------------------------------------------------------
def _derive(password, salt, iters=KDF_ITERS):
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iters, dklen=64)
    return dk[:32], dk[32:]          # enc key, mac key


def _keystream(enc_key, nonce, n):
    out = bytearray()
    counter = 0
    while len(out) < n:
        block = hmac.new(enc_key, nonce + struct.pack(">Q", counter), hashlib.sha256).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:n])


def _encrypt(plaintext, password):
    salt = os.urandom(16)
    nonce = os.urandom(16)
    enc_key, mac_key = _derive(password, salt)
    ks = _keystream(enc_key, nonce, len(plaintext))
    ct = bytes(a ^ b for a, b in zip(plaintext, ks))
    tag = hmac.new(mac_key, nonce + ct, hashlib.sha256).digest()
    return {"salt": salt.hex(), "iters": KDF_ITERS, "nonce": nonce.hex(),
            "ct": ct.hex(), "mac": tag.hex()}


def _decrypt(blob, password):
    salt = bytes.fromhex(blob["salt"])
    nonce = bytes.fromhex(blob["nonce"])
    ct = bytes.fromhex(blob["ct"])
    tag = bytes.fromhex(blob["mac"])
    enc_key, mac_key = _derive(password, salt, blob.get("iters", KDF_ITERS))
    expect = hmac.new(mac_key, nonce + ct, hashlib.sha256).digest()
    if not hmac.compare_digest(expect, tag):
        raise ValueError("wrong master password, or the key-store file is corrupt")
    ks = _keystream(enc_key, nonce, len(ct))
    return bytes(a ^ b for a, b in zip(ct, ks))


# ---- key store ------------------------------------------------------------------------------------
class KeyStore:
    """A local list of {chip, pack_id, label, unseal, full, note, added} entries. Starts empty."""

    def __init__(self):
        self.entries = []
        self.encrypted = False      # whether the on-disk file is password-protected

    # -- entry management --
    def add(self, chip, unseal, full=None, pack_id="", label="", note=""):
        """unseal / full: the key as the user typed it, e.g. '0414 3672'. Stored verbatim (user's own key)."""
        if not chip or not unseal:
            raise ValueError("a saved key needs at least a chip and an unseal key")
        # de-dup on (chip, pack_id): replace an existing entry for the same pack
        self.entries = [e for e in self.entries if not (e["chip"] == chip and e.get("pack_id", "") == pack_id)]
        self.entries.append({
            "chip": chip, "pack_id": pack_id, "label": label,
            "unseal": unseal.strip(), "full": (full or "").strip(), "note": note,
            "added": time.strftime("%Y-%m-%dT%H:%M:%S"),
        })

    def find(self, chip, pack_id=""):
        for e in self.entries:
            if e["chip"] == chip and e.get("pack_id", "") == pack_id:
                return e
        # fall back to a chip match with no specific pack id
        for e in self.entries:
            if e["chip"] == chip:
                return e
        return None

    def remove(self, index):
        if 0 <= index < len(self.entries):
            self.entries.pop(index)

    def clear(self):
        self.entries = []

    # -- persistence --
    def save(self, path, password=None):
        """Encrypt with password if given, else write plaintext (caller should warn the user)."""
        body = {"magic": MAGIC, "entries": self.entries}
        raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        if password:
            doc = {"version": VERSION, "encrypted": True, "enc": _encrypt(raw, password)}
            self.encrypted = True
        else:
            doc = {"version": VERSION, "encrypted": False, "body": body}
            self.encrypted = False
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)        # atomic replace
        try:
            os.chmod(path, 0o600)    # best-effort: owner-only on POSIX
        except OSError:
            pass

    @classmethod
    def load(cls, path, password=None):
        """Load a store. Raises if the file is encrypted and the password is missing/wrong."""
        ks = cls()
        if not os.path.exists(path):
            return ks                # a missing file is simply an empty store
        with open(path, "r", encoding="utf-8") as f:
            doc = json.load(f)
        if doc.get("encrypted"):
            if not password:
                raise PermissionError("this key store is password-protected")
            raw = _decrypt(doc["enc"], password)
            body = json.loads(raw.decode("utf-8"))
            ks.encrypted = True
        else:
            body = doc.get("body", {})
            ks.encrypted = False
        if body.get("magic") != MAGIC:
            raise ValueError("not a Shubietah BMS key-store file")
        ks.entries = body.get("entries", [])
        return ks

    @staticmethod
    def is_encrypted_file(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return bool(json.load(f).get("encrypted"))
        except (OSError, ValueError):
            return False


def default_path():
    """Per-user config location. Windows: %APPDATA%\\ShubietahBMS; else ~/.config/shubietah-bms."""
    appdata = os.environ.get("APPDATA")
    base = os.path.join(appdata, "ShubietahBMS") if appdata else \
        os.path.join(os.path.expanduser("~"), ".config", "shubietah-bms")
    return os.path.join(base, "keys.json")
