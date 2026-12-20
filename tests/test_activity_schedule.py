"""Public activity visibility is independent of homepage selection and dates."""
from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from build_site import render_activity, render_category  # noqa: E402
from homepage_config import homepage_activities  # noqa: E402
from category_config import categories_for_page  # noqa: E402


class ActivityScheduleTests(unittest.TestCase):
    def setUp(self) -> None:
        kinds = {"organization": "activity-organization", "talk": "activity-presentations",
                 "visit": "activity-visits", "conference": "activity-conferences"}
        self.items = [
            {"id": kind, "type": kind, "category_id": category_id,
             "start_date": "2027-01-11", "end_date": "2027-01-14",
             "title": {"en": kind, "zh": kind}}
            for kind, category_id in kinds.items()
        ]
        self.data = {"activities": self.items, "settings": {
            "homepage": {"activities": {"mode": "soonest", "limit": 4, "selected_ids": []}},
            "categories": [
                {"id": category_id, "page_id": "activities", "kind": kind,
                 "title": {"en": kind, "zh": kind}, "show_on_web": True}
                for kind, category_id in kinds.items()
            ],
        }}

    def activity_markup(self, today: date, lang: str) -> str:
        return "".join(
            render_category(self.data, category, lang, today, index)
            for index, category in enumerate(categories_for_page(self.data, "activities"))
        )

    def test_all_public_activity_types_show_in_both_languages_before_the_start(self):
        for today in (date(2026, 12, 1), date(2027, 1, 9), date(2027, 1, 11),
                      date(2027, 1, 14), date(2027, 1, 15)):
            for lang in ("en", "zh"):
                with self.subTest(today=today, lang=lang):
                    html = self.activity_markup(today, lang)
                    for item in self.items:
                        self.assertEqual(html.count(f'data-entry-id="{item["id"]}"'), 1)
                    self.assertIn("organization-item", html)

    def test_homepage_limit_and_retirement_do_not_remove_activities(self):
        before = date(2027, 1, 8)
        after = date(2027, 1, 15)
        later = dict(self.items[-1], id="later-conference", start_date="2027-02-01", end_date="2027-02-03")
        self.items.append(later)
        self.data["settings"]["homepage"]["activities"] = {
            "mode": "manual", "limit": 1, "selected_ids": ["conference"]
        }
        self.assertEqual([item["id"] for item in homepage_activities(self.data, before)], ["conference"])
        self.assertEqual(homepage_activities(self.data, after), [])
        for today in (before, after):
            html = self.activity_markup(today, "en")
            self.assertIn('data-entry-id="conference"', html)
            self.assertIn('data-entry-id="later-conference"', html)

    def test_hidden_category_stays_out_of_public_activity_list_and_home(self):
        conference = next(item for item in self.items if item["type"] == "conference")
        category = next(row for row in self.data["settings"]["categories"] if row["id"] == conference["category_id"])
        category["show_on_web"] = False
        for day in (date(2027, 1, 8), date(2027, 1, 11), date(2027, 1, 15)):
            self.assertNotIn('data-entry-id="conference"', self.activity_markup(day, "en"))
            self.assertNotIn(conference, homepage_activities(self.data, day))

    def test_unfinished_group_precedes_separator_and_preserves_order(self):
        past = dict(self.items[-1], id="past", order=0, start_date="2026-12-10", end_date="2026-12-11")
        ongoing = dict(self.items[-1], id="ongoing", order=2, start_date="2027-01-06", end_date="2027-01-11")
        undated = dict(self.items[-1], id="undated", order=3, start_date="", end_date="")
        self.items[-1]["order"] = 1
        self.items.extend([past, ongoing, undated])
        category = next(c for c in categories_for_page(self.data, "activities") if c["kind"] == "conference")
        for lang in ("en", "zh"):
            today = date(2027, 1, 11)
            rendered = render_category(self.data, category, lang, today, 0)
            marks = ['data-entry-id="conference"', 'data-entry-id="ongoing"', 'activity-finish-divider',
                     'data-entry-id="past"', 'data-entry-id="undated"']
            self.assertEqual([rendered.index(m) for m in marks], sorted(rendered.index(m) for m in marks))
            self.assertEqual(rendered.count('activity-finish-divider'), 1)
            self.assertNotIn('activity-finish-divider',
                             render_category(self.data, category, lang, date(2027, 1, 15), 0))

    def test_visit_badge_is_localized_and_expires_after_end_date(self) -> None:
        visit = self.items[2]
        for today in (date(2027, 1, 11), date(2027, 1, 14)):
            self.assertIn('<span class="role-note">Current</span>', render_activity(visit, "en", today))
            self.assertIn('<span class="role-note">進行中</span>', render_activity(visit, "zh", today))
        for today in (date(2027, 1, 10), date(2027, 1, 15)):
            self.assertNotIn('class="role-note"', render_activity(visit, "en", today))


if __name__ == "__main__":
    unittest.main()
