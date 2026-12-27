from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_search_index import build_index

class PublicSearchHeadingsTests(unittest.TestCase):
    def test_contact_and_math_have_bilingual_direct_search_results(self):
        rows = build_index()["items"]
        results = {(r["language"], r["title"], r["url"]) for r in rows}
        for entry in [
            ("en", "Contact", "/contact.html"),
            ("en", "Get in touch", "/contact.html#contact-details"),
            ("en", "Selected Publications", "/index.html#home-publications"),
            ("en", "Upcoming Events", "/index.html#home-upcoming"),
            ("en", "Contact Form", "/contact.html#contact-form"),
            ("en", "Some Math", "/contact.html#math-notebook"),
            ("zh", "聯絡方式", "/zh/contact.html#contact-details"),
            ("zh", "聯絡表單", "/zh/contact.html#contact-form"),
            ("zh", "一些數學", "/zh/contact.html#math-notebook"),
        ]:
            self.assertIn(entry, results)
        self.assertFalse(any("/dossier.html" in r["url"] for r in rows))

    def test_duplicate_contact_heading_uses_the_dedicated_page(self):
        rows = build_index()["items"]
        for lang, path, title in [("en", "/contact.html#contact-details", "Get in touch"),
                                  ("zh", "/zh/contact.html#contact-details", "聯絡方式")]:
            with self.subTest(lang=lang):
                matches = [r for r in rows if r["language"] == lang and r["kind"] == "section" and r["title"] == title]
                self.assertEqual([r["url"] for r in matches], [path])
                self.assertFalse(any(r["kind"] == "section" and r["language"] == lang and r["url"].endswith("index.html#contact") for r in rows))

    def test_page_cards_are_unique_and_only_show_the_intro(self):
        rows = [r for r in build_index()["items"] if r["kind"] == "page"]
        self.assertEqual(len({(r["language"], r["url"]) for r in rows}), len(rows))
        by_url = {r["url"]: r for r in rows}
        import json
        from build_search_index import plain
        from category_config import normalized_pages
        from build_search_index import core, migrate_category_data
        site = migrate_category_data(core.migrate_data(json.loads((ROOT / "content/site.json").read_text(encoding="utf-8"))))
        for page in normalized_pages(site):
            if page["id"] not in {"cv", "activities", "publications", "teaching"}:
                continue
            for lang in ("en", "zh"):
                row = by_url["/" + page["path"][lang]]
                self.assertEqual(row["description"], plain(page["header"].get("intro"), lang))
                label = plain(page["header"].get("label"), lang)
                if label:
                    self.assertIn(label, row["search_text"])
        self.assertTrue(by_url["/index.html"].get("aliases"))

    def test_retired_dossier_cannot_reappear_as_generic_page(self):
        from category_config import normalized_pages
        data = {"settings": {"pages": [{"id": "dossier"}]}}
        self.assertNotIn("dossier", {p["id"] for p in normalized_pages(data)})
