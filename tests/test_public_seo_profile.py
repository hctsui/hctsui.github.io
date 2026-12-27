"""Guards for published bilingual metadata and the static homepage bio."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class SeoProfileTests(unittest.TestCase):
    def test_home_bio_is_static_and_matches_existing_interactive_copy(self):
        js = (ROOT / "assets/site-design.js").read_text(encoding="utf-8")
        originals = re.search(r'text.innerHTML = zh\s*\? "([^"]+)"\s*:\s*"([^"]+)";', js)
        self.assertIsNotNone(originals)
        for path, original in (("index.html", originals.group(2)), ("zh/index.html", originals.group(1))):
            with self.subTest(path=path):
                page = (ROOT / path).read_text(encoding="utf-8")
                self.assertEqual(page.count('id="about"'), 1)
                self.assertIn(f"<p>{original}</p></section>", page)
                person = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page).group(1))["mainEntity"]
                self.assertEqual(person["description"], re.sub(r"<[^>]+>", "", original))
                self.assertNotIn("email", person)

    def test_each_public_page_has_one_canonical_and_og_image(self):
        for prefix in ("", "zh/"):
            for name in ("index", "cv", "publications", "activities", "teaching", "contact"):
                path = ROOT / f"{prefix}{name}.html"
                page = path.read_text(encoding="utf-8")
                with self.subTest(path=path.name, prefix=prefix):
                    self.assertEqual(len(re.findall(r'<link rel="canonical"', page)), 1)
                    self.assertEqual(len(re.findall(r'<meta name="description"', page)), 1)
                    self.assertEqual(len(re.findall(r'<meta property="og:image"', page)), 1)
