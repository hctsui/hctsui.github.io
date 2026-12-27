import copy
import json
import shutil
import subprocess
import sys
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from site_settings_config import current_site_settings, normalize_general, validate_site_settings
from build_site import render_home_cover


class FigureParser(HTMLParser):
    gallery = []
    def handle_starttag(self, tag, attrs):
        if tag == "figure":
            self.gallery = json.loads(dict(attrs).get("data-cover-gallery") or "[]")


class CoverGalleryTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / "content/site.json").read_text(encoding="utf-8"))
        self.settings = current_site_settings(self.data)
        self.photo = {"image": "assets/images/test-cover.webp",
                      "fallback": "https://files.hctsui.org/images/test-cover.jpg",
                      "alt": {"en": "Landscape", "zh": "風景"},
                      "caption": {"en": 'A & B · "2026"', "zh": "測試，2026 年"},
                      "object_position": "center top"}

    def test_legacy_cover_is_unchanged(self):
        general = copy.deepcopy(self.settings["general"])
        general["cover"].pop("gallery", None)
        self.assertEqual(normalize_general(general)["cover"]["gallery"], [])
        data = copy.deepcopy(self.data)
        data["settings"]["general"] = general
        self.assertNotIn("data-cover-gallery", render_home_cover(data, "en"))

    def test_captions_and_media_follow_the_selected_language(self):
        self.settings["general"]["cover"]["gallery"] = [self.photo]
        validate_site_settings(self.settings, self.data)
        self.data["settings"]["general"] = self.settings["general"]
        for lang, prefix in (("en", ""), ("zh", "../")):
            parser = FigureParser()
            parser.feed(render_home_cover(self.data, lang))
            self.assertEqual(parser.gallery, [{
                "src": prefix + self.photo["image"], "fallback": self.photo["fallback"],
                "alt": self.photo["alt"][lang], "caption": self.photo["caption"][lang],
                "position": "center top",
            }])

    def test_invalid_duplicate_or_missing_caption_is_rejected(self):
        for photo in [dict(self.photo, image=self.settings["general"]["cover"]["image"]),
                      dict(self.photo, caption={"en": "Test", "zh": ""})]:
            self.settings["general"]["cover"]["gallery"] = [photo]
            with self.assertRaises(ValueError):
                validate_site_settings(self.settings, self.data)

    @unittest.skipUnless(shutil.which("node"), "Node.js required")
    def test_actual_browser_selection_and_admin_normalization(self):
        subprocess.run(["node", str(ROOT / "tests" / "cover_gallery_harness.mjs")], cwd=ROOT, check=True, capture_output=True, text=True)
