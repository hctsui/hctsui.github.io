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

    def test_retired_dossier_cannot_reappear_as_generic_page(self):
        from category_config import normalized_pages
        data = {"settings": {"pages": [{"id": "dossier"}]}}
        self.assertNotIn("dossier", {p["id"] for p in normalized_pages(data)})
