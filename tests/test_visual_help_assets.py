import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = (
    "docs/visual-help/dyson-v8-sv25-pcb.jpg",
    "docs/visual-help/dyson-v11-swd-header-pinout.png",
    "docs/visual-help/dyson-pickit-wiring.jpg",
    "docs/visual-help/README.md",
    "docs/visual-help/LICENSE-DYSON-V6-V7-V8.txt",
    "docs/visual-help/LICENSE-DYSON-V11-V15.txt",
    "docs/visual-help/xiaomi-g11-battery-connector.png",
    "docs/visual-help/LICENSE-XIAOMI-G11.txt",
)

class VisualHelpAssetsTest(unittest.TestCase):
    def test_offline_visual_help_assets_are_bundled(self):
        for asset in ASSETS:
            path = ROOT / asset
            self.assertTrue(path.is_file(), asset)
            self.assertGreater(path.stat().st_size, 100, asset)

if __name__ == "__main__":
    unittest.main()
