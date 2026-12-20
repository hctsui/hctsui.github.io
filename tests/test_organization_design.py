from datetime import date
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_site import render_category


class OrganizationDesignTests(unittest.TestCase):
    def test_later_organization_renders_with_public_card_and_localized_metadata(self):
        category = {
            "id": "activity-organization", "kind": "organization",
            "title": {"en": "Organization", "zh": "學術活動籌辦"},
        }
        organization = {
            "id": "synthetic-workshop", "category_id": category["id"], "type": "organization",
            "title": {"en": "Example workshop", "zh": "測試工作坊"},
            "organization_kind": {"en": "Workshop", "zh": "工作坊"},
            "role": {"en": "Organizer", "zh": "籌辦人"},
            "start_date": "2026-12-01", "end_date": "2026-12-02",
        }
        today = date(2026, 12, 20)
        self.assertEqual(render_category({}, category, "en", today, 0), "")
        data = {"activities": [organization]}
        for lang in ("en", "zh"):
            with self.subTest(language=lang):
                result = render_category(data, category, lang, today, 0)
                self.assertIn('managed-category category-organization', result)
                self.assertIn('class="timeline-item organization-item" id="synthetic-workshop"', result)
                self.assertIn(organization["title"][lang], result)
                for field in ("organization_kind", "role"):
                    self.assertIn(f'class="organization-badge">{organization[field][lang]}</span>', result)
        css = (ROOT / "assets/site-interior.css").read_text(encoding="utf-8")
        self.assertRegex(css, r"(?s)\.organization-item \.organization-badge \{[^}]*background: transparent;")
