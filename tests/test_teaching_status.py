"""Teaching groups should follow the date without manual CMS changes."""
from datetime import date
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from build_site import render_teaching_groups, teaching_finished


def course(label, term):
    return {"id": label, "type": "teaching", "term": term}


class TeachingStatusTests(unittest.TestCase):
    def test_upcoming_and_current_courses_appear_above_the_rule(self):
        old = course("old-course", {"en": "Spring 2026"})
        current = course("current-course", {"zh": "2026 秋"})
        upcoming = course("new-course", {"en": "Spring 2027"})
        markup = render_teaching_groups([old, upcoming, current], "en", date(2026, 12, 20), lambda c: c["id"])
        markers = ["new-course", "current-course", "Past courses ↓", "Current &amp; upcoming ↑", "old-course"]
        self.assertEqual([markup.index(m) for m in markers], sorted(markup.index(m) for m in markers))
        self.assertIn("Current and upcoming courses above; past courses below", markup)

    def test_term_rolls_into_past_without_editing_its_record(self):
        fall = course("Fall", {"zh": "2026 秋"})
        self.assertFalse(teaching_finished(fall, date(2027, 1, 31)))
        self.assertTrue(teaching_finished(fall, date(2027, 2, 1)))
        self.assertNotIn("activity-finish-divider", render_teaching_groups([fall], "zh", date(2027, 2, 1), lambda c: c["id"]))

    def test_nthu_courses_move_at_the_start_of_each_break(self):
        group = {"group_id": "national-tsing-hua-university"}
        fall = course("Fall", {"en": "Fall 2026"}) | group
        spring = course("Spring", {"en": "Spring 2027"}) | group
        self.assertFalse(teaching_finished(fall, date(2026, 12, 27)))
        self.assertTrue(teaching_finished(fall, date(2026, 12, 28)))
        self.assertFalse(teaching_finished(spring, date(2027, 6, 6)))
        self.assertTrue(teaching_finished(spring, date(2027, 6, 7)))

    def test_no_past_label_when_only_future_courses_exist(self):
        spring = course("Spring", {"en": "Spring 2027"})
        markup = render_teaching_groups([spring], "zh", date(2026, 12, 20), lambda c: c["id"])
        self.assertIn("本學期與未來課程 ↑", markup)
        self.assertNotIn("歷年課程", markup)
