"""Guard the boundary between public presentation and CMS-managed content."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
PAGES = ("index", "cv", "publications", "activities", "teaching", "contact", "dossier")


class ApprovedPublicDesignTest(unittest.TestCase):
    def test_design_is_loaded_once_on_each_public_page(self):
        for prefix in ("", "zh/"):
            for name in PAGES:
                with self.subTest(page=prefix + name):
                    text = (ROOT / f"{prefix}{name}.html").read_text()
                    self.assertIn('data-final-site=""', text)
                    self.assertIn('data-foot-style="f06"', text)
                    for path in ("site-design.css", "site-interior.css", "site-design.js"):
                        before = "../" if prefix else ""
                        self.assertEqual(text.count(f'{before}assets/{path}?'), 1)
        error_page = (ROOT / "404.html").read_text()
        for path in ("site-design.css", "site-interior.css", "site-design.js"):
            self.assertRegex(error_page, rf'https://[^"]+/assets/{re.escape(path)}\?')

    def test_generated_contact_loads_its_contact_style_revision(self):
        for prefix in ("", "zh/"):
            with self.subTest(language=prefix or "en"):
                text = (ROOT / f"{prefix}contact.html").read_text()
                self.assertIn("assets/site-interior.css?v=20261220-contact-no-shortcut", text)
                self.assertIn('id="contact-form"', text)
                self.assertNotIn('data-system-entry="contact-form"', text)
                home = (ROOT / f"{prefix}index.html").read_text()
                if '<form class="contact-form"' in text:
                    self.assertIn('data-system-entry="contact-form"', home)

    def test_cms_does_not_load_the_public_design(self):
        text = (ROOT / "admin/index.html").read_text()
        for marker in ("data-final-site", "site-design.css", "site-interior.css", "site-design.js"):
            self.assertNotIn(marker, text)

    def test_home_rebuild_inputs_are_still_present(self):
        for file in ("index.html", "zh/index.html"):
            with self.subTest(page=file):
                source = (ROOT / file).read_text()
                for class_name in ("home-hero-copy", "home-portrait", "home-publications", "home-upcoming", "footer-center"):
                    self.assertIn(class_name, source)
                self.assertNotIn("studio-toolbar", source)
                self.assertNotIn("footerstyle=", source)
