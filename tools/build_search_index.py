
#!/usr/bin/env python3
"""Build the bilingual client-side search index for the public website."""
from __future__ import annotations

import json
import html
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import cms_extensions
cms_extensions.install()
import process_request as core
from build_site import contact_system_page
from category_config import categories_for_page, migrate_category_data, normalized_pages
from markup_config import static_math_html

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "content" / "site.json"
OUTPUT = ROOT / "content" / "search-index.json"


class _VisibleAnchors(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: set[str] = set()
        self.entries: set[str] = set()
        self.headings: list[tuple[str, str]] = []
        self.main = False
        self.elements: list[tuple[str, str]] = []
        self.heading: tuple[str, str, list[str]] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "main":
            self.main = True
        if self.main and tag not in {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}:
            self.elements.append((tag, values.get("id") or ""))
        if self.main and tag in ("h1", "h2"):
            anchor = "" if tag == "h1" else next((anchor for _, anchor in reversed(self.elements) if anchor and anchor != "main"), "")
            if tag == "h1" or anchor:
                self.heading = (tag, anchor, [])
        if values.get("id"):
            self.ids.add(values["id"])
        if values.get("data-entry-id"):
            self.entries.add(values["data-entry-id"])

    def handle_data(self, data: str) -> None:
        if self.heading:
            self.heading[2].append(data)

    def handle_endtag(self, tag: str) -> None:
        if self.heading and tag == self.heading[0]:
            _, anchor, parts = self.heading
            self.headings.append((anchor, " ".join(parts).strip()))
            self.heading = None
        if self.main:
            for i in range(len(self.elements) - 1, -1, -1):
                if self.elements[i][0] == tag:
                    del self.elements[i:]
                    break
        if tag == "main":
            self.main = False
            self.elements.clear()



def valid_search_location(url: str, anchors: dict[str, _VisibleAnchors]) -> str:
    """Resolve each result to an anchor that exists in the generated pages."""
    path, fragment = urlsplit(url).path.lstrip("/"), urlsplit(url).fragment
    current = anchors.get(path)
    if current and (not fragment or fragment in current.ids):
        return url
    if not fragment:
        return ""
    home = "zh/index.html" if path.startswith("zh/") else "index.html"
    homepage = anchors.get(home)
    if homepage and fragment in homepage.ids:
        return f"/{home}#{fragment}"
    if homepage and (fragment == "home-contact" or fragment in homepage.entries):
        if "contact" in homepage.ids:
            return f"/{home}#contact"
    return ""

def plain(value: Any, lang: str = "en") -> str:
    if isinstance(value, dict):
        value = value.get(lang) or value.get("en") or value.get("zh") or ""
    text = re.sub(
        r"\$([^$\n]+)\$|\\\(([^\n]+?)\\\)",
        lambda match: html.unescape(re.sub(r"<[^>]+>", "", static_math_html(match.group(1) or match.group(2)))),
        str(value or ""),
    )
    # CMS rich-text emphasis markers must not leak into search results.
    text = re.sub(r"\[/?(?:b|i|u)\]", "", text, flags=re.I)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text)).strip()

def entry_title(item: dict[str, Any], lang: str) -> str:
    for field in ("title", "course_title", "course", "name", "label"):
        value = plain(item.get(field), lang)
        if value:
            return value
    return str(item.get("id") or "")

def description(item: dict[str, Any], lang: str) -> str:
    if str(item.get("type") or "") == "visit":
        fields = ("city", "country", "visit_description")
    else:
        fields = ("authors", "venue", "event", "organization", "description", "city", "country", "term")
    parts = []
    for field in fields:
        value = plain(item.get(field), lang)
        if value and value not in parts:
            parts.append(value)
    return " · ".join(parts)[:320]

def all_records(data: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for key in ("activities", "honors", "publications", "teaching", "profile_items"):
        rows.extend(item for item in data.get(key, []) if isinstance(item, dict))
    return rows

def build_index() -> dict[str, Any]:
    data = migrate_category_data(core.migrate_data(json.loads(SITE.read_text(encoding="utf-8"))))
    pages = [page for page in normalized_pages(data) if page["id"] != "dossier"]
    if not any(page["id"] == "contact" for page in pages):
        pages.append(contact_system_page())
    page_by_id = {str(page.get("id") or ""): page for page in pages}
    category_by_id = {
        str(category.get("id") or ""): category
        for page in pages
        for category in categories_for_page(data, str(page.get("id") or ""))
    }
    rows: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()

    def add(lang: str, title: str, desc: str, url: str, kind: str, search_text: str = "") -> None:
        title = re.sub(r"\s+", " ", title).strip()
        desc = re.sub(r"\s+", " ", desc).strip()
        if not title or not url:
            return
        key = (lang, title.casefold(), url)
        if key in seen:
            return
        seen.add(key)
        row = {"language": lang, "title": title, "description": desc, "url": "/" + url.lstrip("/"), "kind": kind}
        if search_text:
            row["search_text"] = search_text
        rows.append(row)

    for page in pages:
        for lang in ("en", "zh"):
            path = str((page.get("path") or {}).get(lang) or "")
            if not path:
                continue
            header = page.get("header") if isinstance(page.get("header"), dict) else {}
            # Show only the concise CMS page introduction. Keep the nav label
            # and header label searchable without printing them a second time.
            intro = plain(header.get("intro"), lang)
            page_title = plain(header.get("title") or page.get("name"), lang)
            context = " · ".join(x for x in (plain(page.get("name"), lang), plain(header.get("label"), lang), intro) if x)
            add(lang, page_title, intro, path, "page", search_text=context)
            for category in categories_for_page(data, str(page.get("id") or "")):
                add(lang, plain(category.get("title"), lang), " · ".join(x for x in (plain(category.get("label"), lang), plain(category.get("intro"), lang)) if x), f"{path}#{category.get('id')}", "section")

    for item in all_records(data):
        # Managed contact records live in Personal Profile but are shown in the
        # homepage contact panel, whose public anchor is the stable #contact.
        if item.get("type") == "contact" and any(
            str((placement or {}).get("category_id") or "") == "home-contact"
            for placement in item.get("display_placements", [])
        ):
            for lang in ("en", "zh"):
                path = "zh/index.html" if lang == "zh" else "index.html"
                add(lang, entry_title(item, lang), description(item, lang), f"{path}#contact", "contact")
            continue
        category = category_by_id.get(str(item.get("category_id") or ""))
        anchor_id = str(item.get("id") or "")
        if not category or category.get("show_on_web") is False:
            for placement in item.get("display_placements", []):
                placement_id = str((placement or {}).get("category_id") or "")
                candidate = category_by_id.get(placement_id)
                if candidate and candidate.get("show_on_web", True):
                    category = candidate
                    anchor_id = f"{anchor_id}--at--{placement_id}"
                    break
        page_id = str((category or {}).get("page_id") or "")
        if not page_id:
            item_type = str(item.get("type") or "")
            page_id = "publications" if item_type == "publication" else "teaching" if item_type == "teaching" else "activities" if item_type in {"conference", "talk", "visit", "organization"} else "cv"
        page = page_by_id.get(page_id)
        if not page:
            continue
        for lang in ("en", "zh"):
            path = str((page.get("path") or {}).get(lang) or "")
            if path:
                add(lang, entry_title(item, lang), description(item, lang), f"{path}#{anchor_id}", str(item.get("type") or "item"))

    anchors: dict[str, _VisibleAnchors] = {}
    for page in pages:
        for path in (page.get("path") or {}).values():
            if path and path not in anchors and (ROOT / path).is_file():
                parser = _VisibleAnchors()
                parser.feed((ROOT / path).read_text(encoding="utf-8"))
                anchors[path] = parser
        for lang in ("en", "zh"):
            path = (page.get("path") or {}).get(lang)
            if path in anchors:
                for fragment, title in anchors[path].headings:
                    url = f"{path}#{fragment}" if fragment else path
                    add(lang, title, plain(page.get("name"), lang), url, "section" if fragment else "page")

    resolved = []
    resolved_keys: set[tuple[str, str, str]] = set()
    for row in rows:
        location = valid_search_location(row["url"], anchors)
        if not location:
            continue
        row["url"] = location
        key = (row["language"], row["title"].casefold(), location)
        if key not in resolved_keys:
            resolved.append(row)
            resolved_keys.add(key)
    # One result per logical page; visible H1 text (including the bilingual
    # name on Home) stays searchable as an alias rather than a second card.
    def merge_alias(target: dict[str, Any], other: dict[str, Any]) -> None:
        aliases = target.setdefault("aliases", [])
        for title in [other["title"], *other.get("aliases", [])]:
            if title.casefold() != target["title"].casefold() and title.casefold() not in {a.casefold() for a in aliases}:
                aliases.append(title)
        extras = [target.get("search_text", ""), other.get("search_text", ""), other.get("description", "")]
        target["search_text"] = " · ".join(dict.fromkeys(x for x in extras if x))
        if not aliases:
            target.pop("aliases", None)

    unique: list[dict[str, Any]] = []
    page_targets: dict[tuple[str, str], dict[str, Any]] = {}
    for row in resolved:
        key = (row["language"], row["url"])
        if row["kind"] == "page":
            if key in page_targets:
                merge_alias(page_targets[key], row)
                continue
            page_targets[key] = row
        unique.append(row)

    # The homepage and Contact both display the same contact details.
    # Prefer the dedicated Contact page's actual heading and retain the
    # homepage heading as a search alias. Leave all other sections and
    # separately managed records (including identical paper/course names) alone.
    for lang in ("en", "zh"):
        prefix = "/zh/" if lang == "zh" else "/"
        detail = next((row for row in unique if row["language"] == lang and row["kind"] == "section" and row["url"] == prefix + "contact.html#contact-details"), None)
        if detail is None:
            continue
        redundant = [row for row in unique if row["language"] == lang and row["kind"] == "section" and row["url"] == prefix + "index.html#contact"]
        for row in redundant:
            merge_alias(detail, row)
            unique.remove(row)
    unique.sort(key=lambda row: (row["language"], row["kind"], row["title"].casefold()))
    return {"schema_version": 1, "items": unique}

def main() -> None:
    OUTPUT.write_text(json.dumps(build_index(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(OUTPUT.relative_to(ROOT))

if __name__ == "__main__":
    main()
