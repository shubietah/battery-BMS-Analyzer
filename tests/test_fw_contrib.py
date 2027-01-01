"""Global library: consent, eligibility, queue, uploader, signed catalogue, automatic lookup (no network)."""
import base64
import builtins
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
_TMP = tempfile.TemporaryDirectory()
os.environ["APPDATA"] = _TMP.name          # isolate settings, queue and client token from the real profile
import fw_contrib as fc  # noqa: E402
import ed25519_verify  # noqa: E402

DYSON = (HERE.parent / "firmware" / "dyson" / "tinfever-FU-Dyson-BMS" / "FW-Dyson-BMS_V1.hex").read_bytes()
FIX = json.loads((HERE / "data" / "signed_catalog_fixture.json").read_text(encoding="utf-8"))
OPEN_META = {"kind": "community_image", "manufacturer": "Example", "battery_model": "Open BMS 4S",
             "licence": "MIT", "source_url": "https://example.org/openbms"}


class Resp(io.BytesIO):
    def __init__(self, status, body, headers=None):
        super().__init__(body if isinstance(body, bytes) else json.dumps(body).encode())
        self.status, self.headers = status, headers or {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeServer:
    """Answers like the Worker (status codes only), records requests."""

    def __init__(self, upload=(201, {"status": "accepted", "review": "pending"}), register=201):
        self.calls, self.upload, self.register = [], upload, register

    def __call__(self, req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else req
        self.calls.append((getattr(req, "method", "GET"), url, dict(getattr(req, "headers", {})), getattr(req, "data", None)))
        if url.endswith("/v1/clients"):
            if self.register != 201:
                raise urllib.error.HTTPError(url, self.register, "x", {}, io.BytesIO(b'{"error":"off"}'))
            return Resp(201, {"client_id": "a" * 32, "token": "b" * 64})
        status, body = self.upload
        if status == 0:
            raise urllib.error.URLError("offline")
        if status >= 400:
            raise urllib.error.HTTPError(url, status, "x", {"Retry-After": "120"}, io.BytesIO(json.dumps(body).encode()))
        return Resp(status, body)


def fresh(opt_in=True):
    tmp = tempfile.mkdtemp(dir=_TMP.name)
    os.environ["APPDATA"] = tmp
    fc.set_consent(opt_in)
    return fc.Queue(Path(tmp) / "q")


class Consent(unittest.TestCase):
    def test_undecided_by_default_and_not_prechecked(self):
        os.environ["APPDATA"] = tempfile.mkdtemp(dir=_TMP.name)
        c = fc.consent()
        self.assertFalse(c["decided"])
        self.assertFalse(c["opted_in"])

    def test_opt_in_and_withdraw(self):
        q = fresh(True)
        self.assertTrue(fc.consent()["opted_in"])
        q.record(DYSON, {"library_kind": "Community image"})
        fc.set_consent(False, queue=q)
        c = fc.consent()
        self.assertTrue(c["decided"])
        self.assertFalse(c["opted_in"])
        self.assertEqual(q.entries()[0]["state"], "withdrawn")
        self.assertFalse((q.folder / "blobs" / q.entries()[0]["sha256"]).exists())

    def test_only_true_opts_in(self):
        fresh(True)
        fc.set_consent("yes")
        self.assertFalse(fc.consent()["opted_in"])

    def test_notice_covers_required_points(self):
        for phrase in ("automatically", "indefinitely", "SHA-256", "cannot be deleted", "withdraw", "local library",
                       "licence", "personal", "never authorizes programming"):
            self.assertIn(phrase.lower(), fc.NOTICE.lower(), phrase)


class Eligibility(unittest.TestCase):
    def test_granted_dyson_replacement_is_eligible(self):
        a = fc.assess(DYSON, {"library_kind": "Community image"})
        self.assertTrue(a["eligible"], a["reasons"])
        self.assertEqual(a["metadata"]["licence"].split()[0], "GPL-3.0-only")
        self.assertTrue(a["metadata"]["source_url"].startswith("https://github.com/tinfever"))

    def test_never_eligible_kinds(self):
        for kind in ("Data flash / EEPROM", "Original backup", "Donor", "OEM package"):
            a = fc.assess(b"\x01\x02" * 100, dict(OPEN_META, kind=None, library_kind=kind))
            self.assertFalse(a["eligible"], kind)
        for kind in ("acpi_reference", "eeprom", "data_flash"):
            self.assertFalse(fc.assess(b"x" * 10, dict(OPEN_META, kind=kind))["eligible"])

    def test_vendor_or_unlicensed_firmware_blocked(self):
        for meta in ({"kind": "gauge_firmware", "manufacturer": "TI", "battery_model": "bq40z50"},
                     dict(OPEN_META, licence="Proprietary"), dict(OPEN_META, source_url="http://x.org"),
                     dict(OPEN_META, licence="")):
            self.assertFalse(fc.assess(b"firmware", meta)["eligible"], meta)
        self.assertTrue(fc.assess(b"firmware", OPEN_META)["eligible"])

    def test_secrets_and_personal_paths_blocked(self):
        for data in (b"-----BEGIN PRIVATE KEY-----", b"password = hunter22", b"C:\\Users\\raed\\Desktop",
                     b"/home/raed/", b'{"unseal_key":"1234"}'):
            a = fc.assess(data, OPEN_META)
            self.assertFalse(a["eligible"], data)
        self.assertFalse(fc.assess(b"contact me@example.com", dict(OPEN_META, kind="gauge_firmware"))["eligible"])

    def test_size_limit(self):
        self.assertFalse(fc.assess(b"", OPEN_META)["eligible"])
        self.assertFalse(fc.assess(b"x" * (fc.MAX_BYTES + 1), OPEN_META)["eligible"])

    def test_local_only_when_not_opted_in(self):
        self.assertEqual(fc.assess(DYSON, {"library_kind": "Community image"}, opted_in=False)["state"], "local_only")


class QueueAndUpload(unittest.TestCase):
    def test_local_save_independent_of_cloud(self):
        q = fresh(False)
        e = q.record(DYSON, {"library_kind": "Community image"}, local_saved=True)
        self.assertEqual((e["local"], e["state"]), ("saved", "local_only"))
        self.assertEqual(q.due(), [])

    def test_queue_dedup_and_accept(self):
        q = fresh(True)
        e1 = q.record(DYSON, {"library_kind": "Community image"})
        e2 = q.record(DYSON, {"library_kind": "Community image"})
        self.assertEqual(e1["sha256"], e2["sha256"])
        self.assertEqual(len(q.entries()), 1)
        srv = FakeServer()
        up = fc.Uploader(q, opener=srv, client_path=q.folder / "c.json", app_version="1.9.0")
        r = up.run()[0]
        self.assertEqual(r["state"], "accepted")
        post = [c for c in srv.calls if c[1].endswith("/v1/contributions")][0]
        hdr = {k.lower(): v for k, v in post[2].items()}
        self.assertEqual(hdr["x-content-sha256"], hashlib.sha256(DYSON).hexdigest())
        meta = json.loads(base64.urlsafe_b64decode(hdr["x-contribution"]))
        self.assertNotIn("label", meta)
        self.assertEqual(meta["app_version"], "1.9.0")
        self.assertEqual(post[3], DYSON)
        self.assertEqual(q.due(), [])
        self.assertEqual(q.record(DYSON, {"library_kind": "Community image"})["state"], "accepted")

    def test_blocked_is_never_sent(self):
        q = fresh(True)
        q.record(b"\x00" * 64, {"library_kind": "Data flash / EEPROM"})
        srv = FakeServer()
        fc.Uploader(q, opener=srv, client_path=q.folder / "c.json").run()
        self.assertEqual(srv.calls, [])
        self.assertEqual(q.entries()[0]["state"], "blocked")

    def test_offline_retry_with_backoff(self):
        q = fresh(True)
        q.record(DYSON, {"library_kind": "Community image"})
        t = [1000.0]
        up = fc.Uploader(q, opener=FakeServer(upload=(0, {})), client_path=q.folder / "c.json", clock=lambda: t[0])
        r = up.run()[0]
        self.assertEqual(r["state"], "failed")
        self.assertGreater(r["next_try"], 1000)
        self.assertEqual(up.run(), [])               # not due yet
        t[0] = r["next_try"] + 1
        up.opener = FakeServer()
        self.assertEqual(up.run()[0]["state"], "accepted")

    def test_service_refusal_and_disabled(self):
        q = fresh(True)
        q.record(DYSON, {"library_kind": "Community image"})
        r = fc.Uploader(q, opener=FakeServer(upload=(422, {"error": "Refused", "reasons": ["licence"]})),
                        client_path=q.folder / "c.json").run()[0]
        self.assertEqual(r["state"], "blocked")
        q2 = fresh(True)
        q2.record(DYSON, {"library_kind": "Community image"})
        r2 = fc.Uploader(q2, opener=FakeServer(register=403), client_path=q2.folder / "c.json").run()[0]
        self.assertEqual(r2["state"], "failed")
        self.assertIn("off", r2["reasons"][0])

    def test_rate_limited(self):
        q = fresh(True)
        q.record(DYSON, {"library_kind": "Community image"})
        t = [0.0]
        r = fc.Uploader(q, opener=FakeServer(upload=(429, {"error": "Too many uploads"})),
                        client_path=q.folder / "c.json", clock=lambda: t[0]).run()[0]
        self.assertEqual((r["state"], r["next_try"]), ("failed", 120))

    def test_withdraw_before_upload_sends_nothing(self):
        q = fresh(True)
        q.record(DYSON, {"library_kind": "Community image"})
        fc.set_consent(False, queue=q)
        srv = FakeServer()
        fc.Uploader(q, opener=srv, client_path=q.folder / "c.json").run()
        self.assertEqual(srv.calls, [])

    def test_tampered_queue_copy_is_not_sent(self):
        q = fresh(True)
        e = q.record(DYSON, {"library_kind": "Community image"})
        (q.folder / "blobs" / e["sha256"]).write_bytes(b"changed")
        srv = FakeServer()
        r = fc.Uploader(q, opener=srv, client_path=q.folder / "c.json").run()[0]
        self.assertEqual(r["state"], "blocked")
        self.assertFalse([c for c in srv.calls if c[1].endswith("/v1/contributions")])

    def test_redirects_are_refused(self):
        import http.client
        h = fc._NoRedirect()
        req = urllib.request.Request(fc.API_BASE + "/v1/contributions", data=b"x", method="POST")
        with self.assertRaises(urllib.error.HTTPError):
            h.redirect_request(req, io.BytesIO(b""), 302, "Found", http.client.HTTPMessage(), "https://evil.example/")
        self.assertIs(fc.Uploader(fresh(True)).opener, fc.OPEN_URL)

    def test_https_only(self):
        with self.assertRaises(ValueError):
            fc.Uploader(fresh(True), api="http://example.org")

    def test_migration_candidates_are_bundled_open_files(self):
        rows = fc.migrate_candidates()
        kinds = {g["kind"] for g, how, _ in rows}
        self.assertTrue(rows)
        self.assertTrue(kinds <= {"community_image", "adapter_firmware"})
        for g, how, path in rows:
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), g["sha256"], path)
            self.assertTrue(fc.licence_open(g["licence"]))


class SignedCatalog(unittest.TestCase):
    def keys(self):
        return {FIX["key_id"]: FIX["public_key"]}

    def test_pure_python_ed25519_rfc8032_vector(self):
        pub = bytes.fromhex("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a")
        sig = bytes.fromhex("e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b")
        self.assertTrue(ed25519_verify._pure_verify(pub, b"", sig))
        self.assertFalse(ed25519_verify._pure_verify(pub, b"x", sig))

    def test_worker_signature_verifies_in_python_both_paths(self):
        body = FIX["signed"]
        self.assertEqual(fc.check_signature(body, self.keys()), "signed")
        real_import = builtins.__import__

        def no_crypto(name, *a, **k):
            if name.startswith("cryptography"):
                raise ImportError(name)
            return real_import(name, *a, **k)
        with mock.patch("builtins.__import__", no_crypto):
            self.assertEqual(fc.check_signature(body, self.keys()), "signed")

    def test_tampered_or_unsigned_rejected_when_key_pinned(self):
        body = json.loads(json.dumps(FIX["signed"]))
        body["entries"][0]["battery_model"] = "V10"
        with self.assertRaises(fc.CatalogError):
            fc.check_signature(body, self.keys())
        unsigned = {k: v for k, v in FIX["signed"].items() if k != "signature"}
        with self.assertRaises(fc.CatalogError):
            fc.check_signature(unsigned, self.keys())
        self.assertEqual(fc.check_signature(unsigned, {}), "unsigned")

    def test_search_caches_for_offline_and_downloads_verify(self):
        cache = Path(tempfile.mkdtemp(dir=_TMP.name)) / "cache.json"
        cat = fc.Catalog(opener=lambda url, timeout=None: Resp(200, FIX["signed"]), cache=cache, keys=self.keys())
        r = cat.search("dyson")
        self.assertEqual((r["trust"], r["source"], len(r["entries"])), ("signed", "online", 1))

        def offline(url, timeout=None):
            raise urllib.error.URLError("no network")
        cat.opener = offline
        r2 = cat.search("dyson")
        self.assertEqual(r2["source"], "offline cache")
        with self.assertRaises(fc.CatalogError):
            cat.search("makita")
        entry = r["entries"][0]
        folder = Path(tempfile.mkdtemp(dir=_TMP.name))
        cat.opener = lambda url, timeout=None: Resp(200, DYSON)
        self.assertEqual(cat.download(entry, folder).read_bytes(), DYSON)
        cat.opener = lambda url, timeout=None: Resp(200, DYSON[:-1] + b"X")
        with self.assertRaises(fc.CatalogError):
            cat.download(entry, folder)

    def test_unreviewed_rows_dropped(self):
        rows = fc.validate_entries([dict(FIX["signed"]["entries"][0], status="pending"),
                                    dict(FIX["signed"]["entries"][0], sha256="zz"), "junk"])
        self.assertEqual(rows, [])


class Lookup(unittest.TestCase):
    def test_incomplete_identity_sends_no_query(self):
        calls = []
        r = fc.lookup({"manufacturer": "Dyson", "battery_model": "V6"}, opener=lambda *a, **k: calls.append(a))
        self.assertEqual(r["state"], "incomplete")
        self.assertIn("controller", r["missing"])
        self.assertEqual(calls, [])
        self.assertFalse(r["repair_authorized"])

    def test_complete_identity_ranks_and_never_authorizes(self):
        e = FIX["signed"]["entries"][0]
        observed = {k: e[k] for k in ("manufacturer", "battery_model", "controller", "hardware_revision",
                                      "firmware_version", "kind", "chemistry", "series")}
        observed["memory_layout"] = "PIC16 EEPROM 256 B"
        body = {"schema": 2, "candidates": [e], "repair_authorized": False}
        r = fc.lookup(observed, opener=lambda *a, **k: Resp(200, body), keys={})
        self.assertEqual(r["state"], "checked")
        self.assertEqual(r["candidates"][0]["state"], "incomplete")   # memory layout unknown in the record
        self.assertFalse(any(c["repair_authorized"] for c in r["candidates"]))
        r2 = fc.lookup(observed, opener=lambda *a, **k: (_ for _ in ()).throw(urllib.error.URLError("x")), keys={})
        self.assertEqual(r2["state"], "offline")


class Windows(unittest.TestCase):
    """Consent dialog, status window and catalogue window (needs Tk and a display)."""

    @classmethod
    def setUpClass(cls):
        try:
            import tkinter as tk
            cls.root = tk.Tk()
        except Exception as exc:
            raise unittest.SkipTest(str(exc))
        os.environ.setdefault("FWSTUDIO_BMS_FAKE", "1")
        os.environ["APPDATA"] = tempfile.mkdtemp(dir=_TMP.name)
        import bms_app
        cls.app = bms_app.App(cls.root)
        cls.root.update()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def test_consent_dialog_requires_tick(self):
        import contrib_ui
        d = contrib_ui.ConsentDialog(self.root)
        self.root.update()
        self.assertFalse(d.agree.get())                      # not pre-ticked
        self.assertIn("disabled", d.share.state())
        d._done(True)                                        # Share without the tick does nothing
        self.assertIsNone(d.result)
        d.agree.set(True)
        d._toggle()
        self.assertNotIn("disabled", d.share.state())
        d._done(True)
        self.assertTrue(d.result)

    def test_library_add_records_and_status_window(self):
        ctl = self.app.contrib
        ctl.queue = fc.Queue(Path(tempfile.mkdtemp(dir=_TMP.name)))
        with mock.patch.object(ctl, "ask_consent") as ask:
            e = ctl.on_library_add(DYSON, {"kind": "Community image", "model": "Dyson V6", "file": "x.hex"})
            self.root.update()
            self.root.after(400)
            for _ in range(50):
                self.root.update()
        self.assertEqual(e["state"], "local_only")            # not opted in yet: local only
        self.assertEqual(e["local"], "saved")
        w = ctl.open_status()
        self.root.update()
        self.assertEqual(len(w.tree.get_children()), 1)
        self.assertIn("not set up", w.summary.cget("text"))
        fc.set_consent(True)
        with mock.patch.object(ctl, "kick"):
            self.assertGreaterEqual(ctl.queue_existing(), 3)   # bundled Dyson, bridge and OBI firmware
        w.refresh()
        states = {w.tree.set(i, "cloud") for i in w.tree.get_children()}
        self.assertIn("Queued", states)
        w.destroy()
        fc.set_consent(False, queue=ctl.queue)

    def test_preferences_has_sharing_card(self):
        self.app.go(self.app.preferences_page)
        self.root.update()
        self.app.refresh_share_status()
        self.assertIn("Sharing", self.app.share_status.cget("text"))

    def test_catalog_window_shows_trust_and_offline(self):
        import contrib_ui
        cache = Path(tempfile.mkdtemp(dir=_TMP.name)) / "c.json"
        cat = fc.Catalog(opener=lambda url, timeout=None: Resp(200, FIX["signed"]), cache=cache,
                         keys={FIX["key_id"]: FIX["public_key"]})
        w = contrib_ui.CatalogWindow(self.root, "dyson", catalog=cat)
        for _ in range(100):
            self.root.update()
            if w.tree.get_children():
                break
            import time
            time.sleep(0.01)
        self.assertEqual(len(w.tree.get_children()), 1)
        self.assertIn("signature verified", w.status.cget("text"))
        w.destroy()

    def test_lookup_label_fails_closed_on_sbs_identity(self):
        self.app.global_lookup({"manufacturer": "SANYO", "battery_model": "AS16B5J", "firmware_version": "2.2"})
        self.assertIn("identity incomplete", self.app.firmware_lookup_text)
        self.assertIn("hardware_revision", self.app.firmware_lookup_text)


if __name__ == "__main__":
    unittest.main()
