from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from stage_cms_pages import stage_pages


class StageCmsPagesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.destination = self.root / "_site"
        self.destination.mkdir()

    def write_page(self, relative):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(relative, encoding="utf-8")

    def stage(self, *pages):
        stage_pages(self.root, self.destination, {"settings": {"pages": list(pages)}})

    def test_stages_only_generated_english_custom_pages(self):
        for relative in ("service.html", "teaching/algebra/index.html", "notes.html", "zh/service.html"):
            self.write_page(relative)
        self.stage({"id": "service"}, {"id": "algebra", "page_type": "course"}, {"id": "notes", "languages": ["zh"]})
        expected = ["service.html", "teaching/algebra/index.html"]
        self.assertEqual(sorted(str(path.relative_to(self.destination)) for path in self.destination.rglob("*.html")), expected)
        for relative in expected:
            self.assertEqual((self.destination / relative).read_text(encoding="utf-8"), relative)

    def test_stages_valid_id_truncated_at_a_separator(self):
        long_id = "a" * 63 + "-suffix"
        generated = "a" * 63 + "-.html"
        self.write_page(generated)
        self.stage({"id": long_id})
        self.assertTrue((self.destination / generated).is_file())

    def test_declared_path_cannot_override_cms_generated_path(self):
        self.write_page("service.html")
        self.stage({"id": "service", "path": {"en": "../private.html"}})
        self.assertTrue((self.destination / "service.html").is_file())

    def test_rejects_symlink_on_source_or_destination_side(self):
        (self.root / "replacement").mkdir()
        (self.root / "teaching").symlink_to(self.root / "replacement", target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "Symlink"):
            self.stage({"id": "algebra", "page_type": "course"})
        (self.root / "teaching").unlink()
        self.write_page("teaching/algebra/index.html")
        (self.destination / "teaching").symlink_to(self.root / "replacement", target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "Symlink"):
            self.stage({"id": "algebra", "page_type": "course"})

    def test_rejects_existing_target(self):
        self.write_page("contact.html")
        (self.destination / "contact.html").touch()
        with self.assertRaisesRegex(ValueError, "conflicts"):
            self.stage({"id": "contact"})

    def test_fails_if_generated_page_missing(self):
        with self.assertRaisesRegex(ValueError, "missing"):
            self.stage({"id": "service"})
