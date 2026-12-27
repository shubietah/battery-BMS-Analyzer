#!/usr/bin/env python3
"""Offline SWD programmer release checks."""
import hashlib
import os
import sys
import tempfile
import unittest
from unittest.mock import patch
from io import BytesIO

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
import swd_probe as p


class Probe(unittest.TestCase):
    def test_pinned_catalog(self):
        data = p.manifest()
        self.assertIsNone(p.device("cmsis-dap", data)["firmware"])
        for board, name in (("pico", "debugprobe_on_pico.uf2"), ("pico2", "debugprobe_on_pico2.uf2")):
            item = p.device(board, data)["firmware"]
            self.assertEqual(item["name"], name)
            self.assertTrue(item["url"].endswith("/" + name))
            self.assertEqual(len(item["sha256"]), 64)
        with self.assertRaises(ValueError):
            p.verify(b"unknown", "cmsis-dap")
        with self.assertRaises(ValueError):
            p.device("other")

    def test_verify_fetch_and_save(self):
        data = b"test firmware"
        other = b"other firmware"
        def image(payload):
            return {"size": len(payload), "sha256": hashlib.sha256(payload).hexdigest(),
                    "name": "test.uf2", "url": "https://example.invalid/test"}
        catalog = {"devices": [{"id": "pico", "firmware": image(data)},
                               {"id": "pico2", "firmware": image(other)}]}
        with patch.object(p, "manifest", return_value=catalog):
            self.assertEqual(p.download("pico", lambda url, timeout: BytesIO(data)), data)
            with self.assertRaises(ValueError):
                p.download("pico", lambda url, timeout: BytesIO(data + b"garbage"))
            with self.assertRaises(ValueError):
                p.verify(data, "pico2")
            with tempfile.TemporaryDirectory() as tmp:
                path = os.path.join(tmp, "test.uf2")
                p.save_verified(path, "pico", data)
                self.assertEqual(p.verify_file(path, "pico"), "test.uf2")
                with self.assertRaises(FileExistsError):
                    p.save_verified(path, "pico", data)
                with self.assertRaises(ValueError):
                    p.save_verified(os.path.join(tmp, "bad.uf2"), "pico2", data)
                self.assertFalse(os.path.exists(os.path.join(tmp, "bad.uf2")))


if __name__ == "__main__":
    unittest.main()
