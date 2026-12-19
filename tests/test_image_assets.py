"""Logos.dat/icon 이미지 자산(image_assets/logos_icon_ko.png) 규격 검증 테스트."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import image_specs  # noqa: E402


class LogoIconTests(unittest.TestCase):
    def test_by_bundle_registers_logos_icon(self):
        self.assertIs(image_specs.BY_BUNDLE["UI/UISprites/Logos.dat"]["icon"], image_specs._logo_icon)

    def test_logo_icon_asset_spec(self):
        img = image_specs._logo_icon(None)
        self.assertEqual(img.size, (1024, 1024))
        self.assertEqual(img.mode, "RGBA")
        self.assertEqual(img.getchannel("A").getextrema()[0], 255)

    def _assets_with(self, build):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = Path(td.name)
        build(root)
        return mock.patch.object(image_specs, "ASSETS", root)

    def test_rejects_missing_asset(self):
        with self._assets_with(lambda root: None):
            with self.assertRaises(FileNotFoundError):
                image_specs._logo_icon(None)

    def test_rejects_wrong_size(self):
        def build(root):
            Image.new("RGBA", (1024, 512), (0, 0, 0, 255)).save(root / "logos_icon_ko.png")

        with self._assets_with(build):
            with self.assertRaisesRegex(ValueError, "크기"):
                image_specs._logo_icon(None)

    def test_rejects_non_rgba(self):
        def build(root):
            Image.new("RGB", (1024, 1024), (0, 0, 0)).save(root / "logos_icon_ko.png")

        with self._assets_with(build):
            with self.assertRaisesRegex(ValueError, "RGBA"):
                image_specs._logo_icon(None)

    def test_rejects_translucent_pixel(self):
        def build(root):
            img = Image.new("RGBA", (1024, 1024), (0, 0, 0, 255))
            img.putpixel((0, 0), (0, 0, 0, 254))
            img.save(root / "logos_icon_ko.png")

        with self._assets_with(build):
            with self.assertRaisesRegex(ValueError, "불투명"):
                image_specs._logo_icon(None)


if __name__ == "__main__":
    unittest.main()
