#!/usr/bin/env python3
"""Generate all bilingual website sections from managed pages and categories."""
from __future__ import annotations

import argparse
import html
import json
import os
import posixpath
import re
from collections.abc import Callable
from datetime import date, datetime
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from typing import Any
from zoneinfo import ZoneInfo

import process_request as core
from auto_update_ext import activity_finished
from category_config import categories_for_page, items_for_category, migrate_category_data, normalized_pages
from chronological_ids import date_key
from homepage_config import homepage_activities, homepage_publications, render_home_about
from markup_config import rich_html as safe_rich_html, stored_rich_html
from site_settings_config import current_site_settings
from people_config import link_author_html, link_people_html, load_people
from publication_config import journal_label, normalized_journal, publication_state

ROOT = Path(__file__).resolve().parents[1]
DATA_FILE = ROOT / "content" / "site.json"
PAGE_FILES = [ROOT / p for p in ("index.html", "cv.html", "publications.html", "activities.html", "teaching.html", "contact.html", "zh/index.html", "zh/cv.html", "zh/publications.html", "zh/activities.html", "zh/teaching.html", "zh/contact.html")]
PEOPLE = load_people()
SITE_ICON_VERSION = "20261220-bw"
INNER_STYLE_VERSION = "20261220-course-status"
SITE_SCRIPT_VERSION = "20261227-cover"
INDEXABLE_PAGE_IDS = {"home", "cv", "publications", "activities", "teaching", "contact"}


def load_data() -> dict[str, Any]:
    return migrate_category_data(core.migrate_data(json.loads(DATA_FILE.read_text(encoding="utf-8"))))


def esc(value: Any) -> str:
    return html.escape(str(core.strip_invisible_chars(str(value or ""))), quote=True)


def rich_html(value: Any) -> str:
    """Render the site's safe, dependency-free inline markup."""
    return safe_rich_html(core.strip_invisible_chars(str(value or "")))


def plain_value(entry: dict[str, Any], field: str, lang: str) -> str:
    value = entry.get(field)
    if isinstance(value, dict):
        return str(core.strip_invisible_chars(str(value.get(lang) or value.get("en") or value.get("zh") or "")))
    return str(core.strip_invisible_chars(str(value or "")))


def inline_value(entry: dict[str, Any], field: str, lang: str) -> str:
    rich = entry.get(f"{field}_html")
    if isinstance(rich, dict) and rich.get(lang):
        return stored_rich_html(rich[lang])
    return rich_html(plain_value(entry, field, lang))


def display_date(value: str) -> str:
    if not value:
        return ""
    try:
        d = date.fromisoformat(value)
        return f"{d.year}/{d.month}/{d.day}"
    except ValueError:
        return value


def display_range(entry: dict[str, Any]) -> str:
    if entry.get("date_label"):
        return ""
    start = str(entry.get("start_date") or "")
    end = str(entry.get("end_date") or start)
    if not start:
        return str(entry.get("year") or "")
    if not end or end == start:
        return display_date(start)
    return f"{display_date(start)}–{display_date(end)}"


def linked_title(entry: dict[str, Any], lang: str, field: str = "title") -> str:
    title = inline_value(entry, field, lang)
    url = str(entry.get("url") or "").strip()
    if url and title:
        return f'<a href="{esc(url)}" rel="noopener" target="_blank">{title}</a>'
    return title


def role_badge(entry: dict[str, Any], lang: str) -> str:
    role = plain_value(entry, "role", lang).strip()
    if not role or role.casefold() == "participant" or role == "一般參與者":
        return ""
    # A non-breaking space keeps the final title word with its role label,
    # even when a long conference name wraps in the homepage sidebar.
    return f'&#160;<span class="role-note">{rich_html(role)}</span>'


def render_activity(entry: dict[str, Any], lang: str, today: date | None = None) -> str:
    title = linked_title(entry, lang)
    badge = role_badge(entry, lang) if entry.get("type") == "conference" else ""
    if entry.get("type") == "visit":
        today = today or datetime.now(ZoneInfo("Asia/Taipei")).date()
        start = str(entry.get("start_date") or "")
        end = str(entry.get("end_date") or start)
        if start and start <= today.isoformat() <= end:
            badge = f'&#160;<span class="role-note">{"進行中" if lang == "zh" else "Current"}</span>'
    slides = ""
    if entry.get("slides_url"):
        label = "投影片" if lang == "zh" else "Slides"
        slides = (
            f'<div class="item-links"><a class="activity-link" '
            f'href="{esc(entry["slides_url"])}" rel="noopener" target="_blank">{label}</a></div>'
        )
    desc = inline_value(entry, "description", lang)
    return (
        f'<article class="timeline-item" id="{esc(entry.get("id"))}" data-entry-id="{esc(entry.get("id"))}">'
        f'<time>{esc(display_range(entry))}</time><div><h3>{title}{badge}</h3>'
        f'{f"<p>{desc}</p>" if desc else ""}{slides}</div></article>'
    )


def render_organization(entry: dict[str, Any], lang: str) -> str:
    title = linked_title(entry, lang)
    kind = inline_value(entry, "organization_kind", lang)
    role = inline_value(entry, "role", lang)
    meta = "".join(f'<span class="organization-badge">{x}</span>' for x in (kind, role) if x)
    desc = inline_value(entry, "description", lang)
    return (
        f'<article class="timeline-item organization-item" id="{esc(entry.get("id"))}" data-entry-id="{esc(entry.get("id"))}">'
        f'<time>{esc(display_range(entry))}</time><div><div class="organization-meta">{meta}</div>'
        f'<h3>{title}</h3>{f"<p>{desc}</p>" if desc else ""}</div></article>'
    )


def render_honor(entry: dict[str, Any], lang: str) -> str:
    title = linked_title(entry, lang)
    org = inline_value(entry, "organization", lang)
    return f'<article class="timeline-item" id="{esc(entry.get("id"))}" data-entry-id="{esc(entry.get("id"))}"><time>{esc(entry.get("year"))}</time><div><h3>{title}</h3>{f"<p>{org}</p>" if org else ""}</div></article>'



def _split_english_authors(value: str) -> list[str]:
    text = str(value or "").strip()
    if not text:
        return []
    return [
        item.strip()
        for item in re.sub(r"\s*,?\s+and\s+", ", ", text, flags=re.I).split(",")
        if item.strip()
    ]


def _author_surname_initial(author: str) -> str:
    """Return a stable Latin initial for one display-form author name."""
    text = re.sub(r"<[^>]+>", "", str(author or "")).strip()
    if not text:
        return ""
    # Support both ``Hung-Chun Tsui`` and ``Tsui, Hung-Chun``.
    surname = text.split(",", 1)[0].strip() if "," in text else text.split()[-1]
    match = re.search(r"[A-Za-z0-9]", surname)
    return match.group(0).upper() if match else ""


def _citation_key_base(entry: dict[str, Any]) -> str:
    authors = _split_english_authors(plain_value(entry, "authors", "en"))
    initials = "".join(filter(None, (_author_surname_initial(author) for author in authors))) or "T"
    year = re.sub(r"\D+", "", str(entry.get("year") or str(entry.get("date") or "")[:4] or ""))
    year_suffix = year[-2:] if year else "ND"
    return f"{initials}{year_suffix}"


def assign_citation_keys(data: dict[str, Any]) -> None:
    """Assign deterministic in-memory keys, adding a/b/c only for collisions."""
    groups: dict[str, list[dict[str, Any]]] = {}
    for entry in data.get("publications", []):
        groups.setdefault(_citation_key_base(entry), []).append(entry)
    for base, entries in groups.items():
        ordered = sorted(entries, key=lambda item: (str(item.get("date") or ""), str(item.get("id") or "")))
        if len(ordered) == 1:
            ordered[0]["_citation_key"] = base
            continue
        for index, entry in enumerate(ordered):
            # a-z is ample for a single author group/year; continue as a1, a2 if ever exceeded.
            suffix = chr(ord("a") + index) if index < 26 else f"a{index - 25}"
            entry["_citation_key"] = f"{base}{suffix}"


def _bibtex_key(entry: dict[str, Any]) -> str:
    return str(entry.get("_citation_key") or _citation_key_base(entry))


def _bibtex_escape(value: Any, *, preserve_math: bool = False) -> str:
    text = str(value or "").strip()
    if preserve_math:
        return "".join(
            part if index % 2 else part.replace("\\", r"\textbackslash{}")
            for index, part in enumerate(re.split(r"(\$[^$\n]+\$)", text))
        )
    return text.replace("\\", r"\textbackslash{}")


def _arxiv_citation_metadata(entry: dict[str, Any]) -> tuple[str, str]:
    """Use a verified class where present; retain versions and legacy IDs."""
    identifier = str(entry.get("arxiv") or entry.get("arxiv_url") or "").strip()
    identifier = re.sub(r"^(?:arxiv:\s*|https?://(?:www\.)?arxiv\.org/(?:abs|pdf)/)", "", identifier, flags=re.I)
    identifier = re.split(r"[?#]", identifier, maxsplit=1)[0].removesuffix(".pdf")
    if not re.fullmatch(r"(?:\d{4}\.\d{4,5}|[a-zA-Z][\w.-]*/\d{7})(?:v\d+)?", identifier):
        return "", ""
    subject = str(entry.get("primary_category") or entry.get("primary_class") or "").strip()
    return identifier, subject if re.fullmatch(r"[a-zA-Z][a-zA-Z-]*(?:\.[A-Z]{2})?", subject) else ""


def publication_bibtex(entry: dict[str, Any]) -> str:
    manual = str(entry.get("bibtex") or "").strip()
    if manual:
        return manual
    authors = " and ".join(_split_english_authors(plain_value(entry, "authors", "en")))
    title = plain_value(entry, "title", "en")
    year = str(entry.get("year") or str(entry.get("date") or "")[:4] or "")
    arxiv, primary_class = _arxiv_citation_metadata(entry)
    journal = normalized_journal(entry)
    state = publication_state(entry)
    journal_like = bool(journal["journaltitle"] or state in {"forthcoming", "published"})
    entry_type = "article" if journal_like else ("misc" if arxiv else "unpublished")
    fields: list[tuple[str, str]] = [("title", title), ("author", authors)]
    if journal_like:
        fields.extend((
            ("journal", journal["journaltitle"]),
            ("year", journal["date"][:4] or year),
            ("volume", journal["volume"]),
            ("number", journal["number"]),
            ("pages", journal["pages"]),
            ("eid", journal["eid"]),
            ("doi", journal["doi"]),
        ))
        if state == "forthcoming":
            fields.append(("note", "To appear"))
    else:
        fields.append(("year", year))
        if arxiv:
            fields.extend((
                ("eprint", arxiv),
                ("archivePrefix", "arXiv"),
                ("primaryClass", primary_class),
                ("url", f"https://arxiv.org/abs/{arxiv}"),
            ))
        else:
            fields.append(("note", "Preprint"))
    rows = [f"  {name} = {{{_bibtex_escape(value, preserve_math=name == 'title')}}}" for name, value in fields if value]
    return f"@{entry_type}{{{_bibtex_key(entry)},\n" + ",\n".join(rows) + "\n}"


def _latex_citation_escape(value: Any, *, strip: bool = True) -> str:
    text = str(value or "")
    if strip:
        text = text.strip()
    replacements = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    return "".join(replacements.get(char, char) for char in text)


def _publication_title_latex(entry: dict[str, Any]) -> str:
    rich = (entry.get("title_html") or {}).get("en") if isinstance(entry.get("title_html"), dict) else ""
    plain = plain_value(entry, "title", "en")
    raw = str(plain if "data-tex-inline" in str(rich) and "$" in plain else rich or plain)
    result: list[str] = []
    position = 0
    for match in re.finditer(r"<em>(.*?)</em>|\$([^$\n]+)\$", raw, flags=re.I | re.S):
        before = re.sub(r"<[^>]+>", "", raw[position:match.start()])
        result.append(_latex_citation_escape(html.unescape(before), strip=False))
        if match.group(2) is not None:
            result.append(f"${html.unescape(match.group(2))}$")
        else:
            inner = re.sub(r"<[^>]+>", "", match.group(1))
            result.append(f"${_latex_citation_escape(html.unescape(inner), strip=False)}$")
        position = match.end()
    tail = re.sub(r"<[^>]+>", "", raw[position:])
    result.append(_latex_citation_escape(html.unescape(tail), strip=False))
    return "".join(result).strip()


def publication_bibitem(entry: dict[str, Any]) -> str:
    manual = str(entry.get("bibitem") or "").strip()
    if manual:
        return manual
    authors = _latex_citation_escape(plain_value(entry, "authors", "en"))
    title = _publication_title_latex(entry)
    journal = normalized_journal(entry)
    state = publication_state(entry)
    year = str(journal["date"][:4] or entry.get("year") or str(entry.get("date") or "")[:4] or "").strip()
    arxiv, primary_class = _arxiv_citation_metadata(entry)
    doi = _latex_citation_escape(journal["doi"])

    details: list[str] = []
    label = _latex_citation_escape(journal_label(entry))
    if state == "forthcoming":
        if label:
            details.append(rf"\textbf{{{label}}}")
        details.append("to appear")
    elif state == "published" or label:
        journal_parts: list[str] = []
        if label:
            journal_parts.append(rf"\textbf{{{label}}}")
        if journal["volume"]:
            journal_parts.append(_latex_citation_escape(journal["volume"]))
        if year:
            journal_parts.append(f"({year})")
        journal_citation = " ".join(journal_parts)
        if journal["number"]:
            journal_citation += f", no. {_latex_citation_escape(journal['number'])}"
        if journal["pages"] or journal["eid"]:
            journal_citation += f", {_latex_citation_escape(journal['pages'] or journal['eid'])}"
        if journal_citation:
            details.append(journal_citation)
    else:
        if arxiv:
            subject = f" [{_latex_citation_escape(primary_class)}]" if primary_class else ""
            details.append(f"arXiv:{_latex_citation_escape(arxiv)}{subject}")
        else:
            details.append("preprint")
        if year:
            details.append(year)

    if doi:
        details.append(f"doi: {doi}")

    citation = ", ".join(part for part in (authors, rf"\emph{{{title}}}" if title else "", *details) if part)
    if citation and not citation.endswith("."):
        citation += "."
    return rf"\bibitem{{{_bibtex_key(entry)}}} {citation}".rstrip()


def bibtex_controls(entry: dict[str, Any], lang: str) -> str:
    bibtex = publication_bibtex(entry)
    bibitem = publication_bibitem(entry)
    if not bibtex and not bibitem:
        return ""
    identifier = "bibtex-" + re.sub(r"[^A-Za-z0-9_-]+", "-", str(entry.get("id") or "publication"))
    bibtex_id = f"{identifier}-bibtex"
    bibitem_id = f"{identifier}-bibitem"
    copied_label = "已複製" if lang == "zh" else "Copied"
    copy_bibtex = "複製 BibTeX" if lang == "zh" else "Copy BibTeX"
    copy_bibitem = r"複製 \bibitem" if lang == "zh" else r"Copy \bibitem"
    dialog_label = "引用格式" if lang == "zh" else "Citation formats"
    choose_label = "選擇格式後可直接複製" if lang == "zh" else "Choose a format, then copy it."
    close_label = "關閉" if lang == "zh" else "Close"
    bibtex_format_label = "BibTeX"
    bibitem_format_label = r"LaTeX \bibitem"
    return (
        f'<button class="publication-action pub-citation-toggle" type="button" '
        f'data-bibtex-toggle="{esc(identifier)}" data-citation-toggle="{esc(identifier)}" '
        f'aria-controls="{esc(identifier)}" aria-expanded="false">Cite</button>'
        f'<div class="citation-panel" id="{esc(identifier)}" hidden>'
        f'<div class="citation-panel-header"><div><strong>{esc(dialog_label)}</strong>'
        f'<span>{esc(choose_label)}</span></div>'
        f'<button type="button" class="citation-close" data-citation-close="{esc(identifier)}" '
        f'aria-label="{esc(close_label)}">&times;</button></div>'
        f'<div class="citation-format-tabs" role="tablist" aria-label="{esc(dialog_label)}">'
        f'<button type="button" class="citation-format-tab active" role="tab" aria-selected="true" '
        f'aria-controls="{esc(bibtex_id)}" data-citation-panel="{esc(identifier)}" '
        f'data-citation-format="bibtex"><span>BibTeX</span><small>.bib</small></button>'
        f'<button type="button" class="citation-format-tab" role="tab" aria-selected="false" '
        f'aria-controls="{esc(bibitem_id)}" data-citation-panel="{esc(identifier)}" '
        f'data-citation-format="bibitem"><span>LaTeX \\bibitem</span><small>thebibliography</small></button></div>'
        f'<section class="citation-format-view" data-citation-view="bibtex" id="{esc(bibtex_id)}">'
        f'<div class="citation-toolbar"><strong>{esc(bibtex_format_label)}</strong>'
        f'<button type="button" class="citation-copy" data-copy-citation="{esc(bibtex_id)}" '
        f'data-copy-bibtex="{esc(bibtex_id)}" data-copied-label="{esc(copied_label)}">{copy_bibtex}</button></div>'
        f'<pre tabindex="0"><code>{esc(bibtex)}</code></pre></section>'
        f'<section class="citation-format-view" data-citation-view="bibitem" id="{esc(bibitem_id)}" hidden>'
        f'<div class="citation-toolbar"><strong>{esc(bibitem_format_label)}</strong>'
        f'<button type="button" class="citation-copy" data-copy-citation="{esc(bibitem_id)}" '
        f'data-copied-label="{esc(copied_label)}">{copy_bibitem}</button></div>'
        f'<pre tabindex="0"><code>{esc(bibitem)}</code></pre></section></div>'
    )


PUBLICATION_OWNER_NAMES = ("Hung-Chun Tsui", "崔鴻竣")


class _PublicationOwnerEmphasisParser(HTMLParser):
    """Bold the site owner's name without changing stored author markup."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.parts: list[str] = []
        self.strong_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.parts.append(self.get_starttag_text() or "")
        if tag.lower() == "strong":
            self.strong_depth += 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.parts.append(self.get_starttag_text() or "")

    def handle_endtag(self, tag: str) -> None:
        self.parts.append(f"</{tag}>")
        if tag.lower() == "strong" and self.strong_depth:
            self.strong_depth -= 1

    def handle_data(self, data: str) -> None:
        if self.strong_depth:
            self.parts.append(data)
            return
        emphasized = data
        for name in PUBLICATION_OWNER_NAMES:
            pattern = re.compile(rf"(?<![\w-]){re.escape(name)}(?![\w-])")
            emphasized = pattern.sub(lambda match: f"<strong>{match.group(0)}</strong>", emphasized)
        self.parts.append(emphasized)

    def handle_entityref(self, name: str) -> None:
        self.parts.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        self.parts.append(f"&#{name};")

    def handle_comment(self, data: str) -> None:
        self.parts.append(f"<!--{data}-->")


def emphasize_publication_owner(fragment: str) -> str:
    """Apply owner emphasis only to a rendered publication author line."""
    if not fragment:
        return fragment
    parser = _PublicationOwnerEmphasisParser()
    parser.feed(fragment)
    parser.close()
    return "".join(parser.parts)


def render_publication_article(entry: dict[str, Any], lang: str, homepage: bool = False) -> str:
    links_html = "".join(
        f'<a class="publication-action" href="{esc(link.get("url", ""))}" rel="noopener" target="_blank">{esc((link.get("label") or {}).get(lang) or (link.get("label") or {}).get("en") or "Link")}</a>'
        for link in entry.get("links", []) if link.get("url")
    )
    bibtex = bibtex_controls(entry, lang)
    links = f'<div class="pub-links">{links_html}{bibtex}</div>' if links_html or bibtex else ""
    title = (entry.get("homepage_title_html", {}) or {}).get(lang) if homepage else ""
    authors = (entry.get("homepage_authors_html", {}) or {}).get(lang) if homepage else ""
    title = stored_rich_html(title) if title else inline_value(entry, "title", lang)
    authors = stored_rich_html(authors) if authors else inline_value(entry, "authors", lang)
    # Resolve directory links before adding the owner's visual emphasis.
    authors = link_author_html(authors, PEOPLE, lang)
    authors = emphasize_publication_owner(authors)
    venue = inline_value(entry, "venue", lang)
    return (
        f'<article class="publication" id="{esc(entry.get("id"))}" data-entry-id="{esc(entry.get("id"))}"><div class="pub-year">{esc(entry.get("year"))}</div><div>'
        f'<h3>{title}</h3><p class="authors">{authors}</p><p class="venue">{venue}</p>{links}</div></article>'
    )


def _relative_page_href(target: str, current_path: str) -> str:
    current_dir = str(PurePosixPath(current_path).parent)
    return posixpath.relpath(target, "." if current_dir == "." else current_dir)


def page_href(data: dict[str, Any], page_id: str, lang: str, current_path: str = "") -> str:
    page = next((p for p in normalized_pages(data) if p["id"] == page_id), None)
    if not page:
        return ""
    target_lang = lang if page["path"].get(lang) else ("zh" if page["path"].get("zh") else "en")
    path = str(page["path"].get(target_lang) or "")
    if not path:
        return ""
    if current_path:
        return _relative_page_href(path, current_path)
    if lang == "zh":
        return _relative_page_href(path, "zh/current.html") if target_lang == "zh" else f"../{path}"
    return path


def _counterpart_href(page: dict[str, Any], lang: str, current_path: str = "") -> str:
    target_lang = "zh" if lang == "en" else "en"
    path = str((page.get("path") or {}).get(target_lang) or "")
    if not path:
        return ""
    if current_path:
        return _relative_page_href(path, current_path)
    return path if lang == "en" else f"../{path}"


def _navigation_href(data: dict[str, Any], page: dict[str, Any], lang: str, *, absolute: bool = False, current_path: str = "") -> str:
    path = str((page.get("path") or {}).get(lang) or "")
    if not path:
        return ""
    if absolute:
        return _absolute_url(current_site_settings(data)["seo"]["base_url"], path)
    return page_href(data, str(page.get("id") or ""), lang, current_path)


def render_site_navigation(
    data: dict[str, Any],
    current_page_id: str,
    lang: str,
    *,
    absolute: bool = False,
    language_button: bool = False,
    current_path: str = "",
) -> str:
    pages = normalized_pages(data)
    settings = current_site_settings(data)
    general = settings["general"]
    navigation_settings = general["navigation"]
    page_links: list[str] = []
    controls: list[str] = []
    for page in pages:
        if page.get("show_in_navigation", True) is False:
            continue
        href = _navigation_href(data, page, lang, absolute=absolute, current_path=current_path)
        if not href:
            continue
        label = str((page.get("name") or {}).get(lang) or page.get("id") or "")
        active = str(page.get("id") or "") == current_page_id
        attrs = ' class="active" aria-current="page"' if active else ""
        page_links.append(f'<a{attrs} data-nav="{esc(page.get("id"))}" href="{esc(href)}">{esc(label)}</a>')

    home_page = next((page for page in pages if page.get("id") == "home"), None)
    home_href = _navigation_href(data, home_page, lang, absolute=absolute, current_path=current_path) if home_page else ""
    if home_href and navigation_settings.get("show_contact_shortcut", True):
        contact_label = "聯絡" if lang == "zh" else "Contact"
        contact_path = "zh/contact.html" if lang == "zh" else "contact.html"
        contact_href = _absolute_url(settings["seo"]["base_url"], contact_path) if absolute else (_relative_page_href(contact_path, current_path) if current_path else "contact.html")
        attrs = ' class="active" aria-current="page"' if current_page_id == "contact" else ""
        page_links.append(f'<a{attrs} data-nav="contact" href="{esc(contact_href)}">{contact_label}</a>')

    if navigation_settings.get("search_enabled", True):
        placeholder = navigation_settings["search_placeholder"][lang]
        label = navigation_settings["search_label"][lang]
        index_url = _absolute_url(settings["seo"]["base_url"], "content/search-index.json") if absolute else (_relative_page_href("content/search-index.json", current_path) if current_path else ("../content/search-index.json" if lang == "zh" else "content/search-index.json"))
        controls.append(
            '<div class="site-search" data-site-search>'
            f'<label class="sr-only" for="site-search-{lang}-{esc(current_page_id or "page")}">{esc(label)}</label>'
            f'<input id="site-search-{lang}-{esc(current_page_id or "page")}" type="search" autocomplete="off" '
            f'placeholder="{esc(placeholder)}" aria-label="{esc(label)}" data-search-index="{esc(index_url)}" data-search-language="{lang}">'
            '<div class="site-search-results" data-search-results hidden></div></div>'
        )

    if language_button:
        label = "中文" if lang == "en" else "English"
        aria = "切換至中文版" if lang == "en" else "Switch to English"
        controls.append(f'<button aria-label="{aria}" class="language-toggle nav-language-button" type="button" data-switch-language>{label}</button>')
    else:
        if current_page_id == "contact":
            counterpart = "../contact.html" if lang == "zh" else "zh/contact.html"
        else:
            current = next((page for page in pages if page.get("id") == current_page_id), None)
            counterpart = _counterpart_href(current, lang, current_path) if current else ""
        if counterpart:
            label = "中文" if lang == "en" else "English"
            aria = "切換至中文版" if lang == "en" else "Switch to English"
            controls.append(f'<a aria-label="{aria}" class="language-toggle" href="{esc(counterpart)}">{label}</a>')
    tabs = f'<div class="nav-tabs" role="group" aria-label="Pages">{"".join(page_links)}</div>'
    return '<nav aria-label="Primary navigation" class="site-nav" id="site-nav-' + esc(lang) + '">' + tabs + "".join(controls) + "</nav>"


def render_site_header(data: dict[str, Any], current_page_id: str, lang: str, *, absolute: bool = False, language_button: bool = False, current_path: str = "") -> str:
    general = current_site_settings(data)["general"]
    brand = general["identity"]["brand"][lang] or general["identity"]["brand"]["en"] or "HC Tsui"
    menu = general["identity"]["menu_label"][lang]
    home_page = next((page for page in normalized_pages(data) if page.get("id") == "home"), None)
    home_href = _navigation_href(data, home_page, lang, absolute=absolute, current_path=current_path) if home_page else "/"
    nav = render_site_navigation(data, current_page_id, lang, absolute=absolute, language_button=language_button, current_path=current_path)
    return (
        '<header class="site-header"><div class="container nav-wrap">'
        f'<a class="brand" href="{esc(home_href)}">{esc(brand)}</a>'
        f'<button aria-controls="site-nav-{lang}" aria-expanded="false" class="menu-button" type="button">{esc(menu)}</button>'
        f'{nav}</div></header>'
    )

def replace_navigation(text: str, data: dict[str, Any], current_page_id: str, lang: str, current_path: str = "") -> str:
    header = render_site_header(data, current_page_id, lang, current_path=current_path)
    updated, count = re.subn(r'<header\b(?=[^>]*\bclass="[^"]*\bsite-header\b[^"]*")[^>]*>.*?</header>', lambda _: header, text, count=1, flags=re.S)
    if count != 1:
        raise RuntimeError("Could not replace site header/navigation")
    return updated


def render_teaching(data: dict[str, Any], entry: dict[str, Any], lang: str) -> str:
    term = rich_html(plain_value(entry, "term", lang))
    course = rich_html(plain_value(entry, "course", lang))
    role = rich_html(plain_value(entry, "role", lang))
    links: list[str] = []
    external_course_url = str(entry.get("external_course_url") or "").strip()
    course_page = str(entry.get("course_page_id") or "")
    href = external_course_url or (page_href(data, course_page, lang) if course_page else "")
    if href:
        label = "課程資訊" if lang == "zh" else "Course Information"
        external = ' rel="noopener" target="_blank"' if external_course_url else ""
        links.append(f'<a href="{esc(href)}"{external}>{label}</a>')
    notes_url = str(entry.get("lecture_notes_url") or "").strip()
    if notes_url:
        notes_title = plain_value(entry, "lecture_notes_title", lang) or ("講義" if lang == "zh" else "Lecture Notes")
        links.append(f'<a href="{esc(notes_url)}" rel="noopener" target="_blank">{esc(notes_title)}</a>')
    links_html = f'<div class="item-links">{"".join(links)}</div>' if links else ""
    return f'<article class="teaching-card" id="{esc(entry.get("id"))}" data-entry-id="{esc(entry.get("id"))}"><div class="date">{term}</div><div><h3>{course}</h3>{f"<p class=\"venue\">{role}</p>" if role else ""}{links_html}</div></article>'


def render_interest(entry: dict[str, Any], lang: str) -> str:
    title = linked_title(entry, lang)
    desc = rich_html(plain_value(entry, "description", lang))
    return f'<article class="interest-summary-item" id="{esc(entry.get("id"))}" data-entry-id="{esc(entry.get("id"))}"><h3>{title}</h3>{f"<p>{desc}</p>" if desc else ""}</article>'


def render_education(entry: dict[str, Any], lang: str) -> str:
    when = plain_value(entry, "date_label", lang) or display_range(entry)
    title = linked_title(entry, lang)
    org = rich_html(plain_value(entry, "organization", lang))
    desc = rich_html(plain_value(entry, "description", lang))
    detail = " · ".join(x for x in (org, desc) if x)
    return f'<article id="{esc(entry.get("id"))}" data-entry-id="{esc(entry.get("id"))}"><time>{esc(when)}</time><div><h3>{title}</h3>{f"<p>{detail}</p>" if detail else ""}</div></article>'


def render_generic(entry: dict[str, Any], lang: str) -> str:
    title = linked_title(entry, lang)
    desc = rich_html(plain_value(entry, "description", lang))
    when = plain_value(entry, "date_label", lang) or display_range(entry)
    return f'<article class="timeline-item" data-entry-id="{esc(entry.get("id"))}"><time>{esc(when)}</time><div><h3>{title}</h3>{f"<p>{desc}</p>" if desc else ""}</div></article>'


def render_contact(items: list[dict[str, Any]], lang: str, *, extra_card: str = "") -> str:
    canonical_ids = {
        "institutional_email": "contact-institutional-email",
        "personal_email": "contact-personal-email",
        "office": "contact-address-office",
    }
    preferred = {key: next((item for item in items if item.get("id") == canonical_id), None)
                 for key, canonical_id in canonical_ids.items()}
    cards = []
    inserted = False
    seen: set[str] = set()
    for entry in items:
        personal_key = str(entry.get("personal_key") or "")
        if preferred.get(personal_key) is not None and entry is not preferred[personal_key]:
            continue
        identity = (str(entry.get("url") or "").strip() or plain_value(entry, "description", lang).strip()).casefold()
        if identity and identity in seen:
            continue
        if identity:
            seen.add(identity)
        title = rich_html(plain_value(entry, "title", lang))
        value = rich_html(plain_value(entry, "description", lang))
        url = str(entry.get("url") or "").strip()
        if url and not re.match(r"^https?://[^\s]+$", url, flags=re.I) and not re.match(r"^mailto:[^\s@]+@[^\s@]+$", url, flags=re.I):
            url = ""
        body = f'<a href="{esc(url)}" rel="noopener">{value}</a>' if url else f'<p>{value}</p>'
        entry_id = str(entry.get("id") or "")
        row_class = ' class="contact-location"' if entry_id == "contact-address-office" else ""
        cards.append(f'<div{row_class} data-entry-id="{esc(entry_id)}"><span>{title}</span>{body}</div>')
        if extra_card and str(entry.get("id") or "") == "contact-affiliation":
            cards.append(extra_card)
            inserted = True
    if extra_card and not inserted:
        cards.insert(max(0, len(cards) - 1), extra_card)
    return '<div class="contact-grid">' + "".join(cards) + '</div>'


def managed_contact_items(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Prefer current managed contacts when legacy aliases contain the same details."""
    items = [x for x in data.get("profile_items", []) if x.get("type") == "contact" and x.get("category_id") == "personal-profile"]
    items.sort(key=lambda x: int(x.get("order", 0)))
    seen: set[str] = set()
    unique = []
    for item in items:
        key = (str(item.get("url") or "").strip() or plain_value(item, "description", "en").strip()).casefold()
        if key and key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique


def contact_form_home_card(data: dict[str, Any], lang: str, *, href: str = "contact.html") -> str:
    config = current_site_settings(data).get("contact_form", {})
    if not config.get("enabled"):
        return ""
    title = "聯絡表單" if lang == "zh" else "Contact Form"
    label = "填寫" if lang == "zh" else "Fill out"
    return (
        '<div class="contact-form-entry" data-system-entry="contact-form">'
        f'<span>{title}</span><a href="{esc(href)}">{label}<sup aria-hidden="true">↗</sup></a></div>'
    )


def category_items(data: dict[str, Any], category: dict[str, Any], today: date) -> list[dict[str, Any]]:
    kind = category["kind"]
    if kind == "featured_publications":
        return homepage_publications(data)
    if kind == "upcoming":
        return homepage_activities(data, today)
    return items_for_category(data, category["id"])


def render_status_groups(
    items: list[dict[str, Any]], render_item: Callable[[dict[str, Any]], str],
    is_finished: Callable[[dict[str, Any]], bool],
    above: str, below: str, label: str, lang: str,
) -> str:
    """Keep CMS order within both status groups."""
    current, past = [], []
    for item in items:
        (past if is_finished(item) else current).append(render_item(item))
    if not current:
        return "".join(past)
    before = f'<span class="status-divider-past" aria-hidden="true">{esc(below)} ↓</span>' if past else ""
    name = f"{label}；{below}在下方" if past and lang == "zh" else (
        f"{label}; {below.lower()} below" if past else label)
    divider = (
        f'<div class="activity-finish-divider" role="separator" aria-label="{esc(name)}">'
        f'{before}<span class="status-divider-rule" aria-hidden="true"></span>'
        f'<span class="status-divider-current" aria-hidden="true">{esc(above)} ↑</span></div>'
    )
    return "".join(current) + divider + "".join(past)


def render_activity_groups(
    items: list[dict[str, Any]], lang: str, today: date,
    render_item: Callable[[dict[str, Any]], str],
) -> str:
    labels = ("進行中與即將舉行", "已結束", "上方為未結束活動") if lang == "zh" else (
        "Current & upcoming", "Past events", "Current and upcoming events above")
    return render_status_groups(items, render_item, lambda item: activity_finished(item, today), *labels, lang)


# The break starts, not the ends of the administrative semesters, determine
# when teaching moves into the archive. See the NTHU 115 academic calendar:
# https://dgaa.site.nthu.edu.tw/var/file/209/1209/img/275/646100356.pdf
NTHU_BREAK_STARTS = {
    (2026, 9): date(2026, 12, 28),
    (2027, 3): date(2027, 6, 7),
}


def teaching_finished(item: dict[str, Any], today: date) -> bool:
    year, season = (int(part) for part in date_key(item).split("-")[:2])
    if not year or season not in {3, 6, 9, 12}:
        return True
    if item.get("group_id") == "national-tsing-hua-university":
        break_start = NTHU_BREAK_STARTS.get((year, season))
        if break_start is not None:
            return today >= break_start
    # For terms without a published break date, use a conservative boundary.
    boundary = {3: (year, 8), 6: (year, 9), 9: (year + 1, 2), 12: (year + 1, 3)}
    return today >= date(*boundary[season], 1)


def render_teaching_groups(
    items: list[dict[str, Any]], lang: str, today: date,
    render_item: Callable[[dict[str, Any]], str],
) -> str:
    labels = ("本學期與未來課程", "歷年課程", "上方為本學期與未來課程") if lang == "zh" else (
        "Current & upcoming", "Past courses", "Current and upcoming courses above")
    return render_status_groups(items, render_item, lambda item: teaching_finished(item, today), *labels, lang)


def category_body(data: dict[str, Any], category: dict[str, Any], lang: str, today: date) -> tuple[str, int]:
    kind = category["kind"]
    items = category_items(data, category, today)
    if kind == "featured_publications":
        return '<ol class="publication-list">' + "".join(f'<li>{render_publication_article(x, lang, homepage=True)}</li>' for x in items) + '</ol>', len(items)
    if kind == "upcoming":
        return '<div class="timeline">' + "".join(render_activity(x, lang, today) for x in items) + '</div>', len(items)
    if kind == "contact":
        return render_contact(items, lang), len(items)
    if kind == "interest":
        return '<div class="interest-summary">' + "".join(render_interest(x, lang) for x in items) + '</div>', len(items)
    if kind == "education":
        return '<div class="compact-list">' + "".join(render_education(x, lang) for x in items) + '</div>', len(items)
    if kind == "honor":
        return '<div class="timeline compact-timeline">' + "".join(render_honor(x, lang) for x in items) + '</div>', len(items)
    if kind == "publication":
        return '<ol class="publication-list">' + "".join(f'<li>{render_publication_article(x, lang)}</li>' for x in items) + '</ol>', len(items)
    if kind in {"visit", "talk", "conference", "organization"}:
        wrapper = "organization-timeline" if kind == "organization" else "compact-timeline"

        def entry_markup(item: dict[str, Any]) -> str:
            if kind == "organization":
                return render_organization(item, lang)
            return render_activity(item, lang, today)

        body = (render_activity_groups(items, lang, today, entry_markup)
                if category.get("page_id") == "activities"
                else "".join(map(entry_markup, items)))
        return f'<div class="timeline {wrapper}">{body}</div>', len(items)
    if kind == "teaching":
        def course_markup(item: dict[str, Any]) -> str:
            return render_teaching(data, item, lang)

        body = (render_teaching_groups(items, lang, today, course_markup)
                if category.get("page_id") == "teaching"
                else "".join(map(course_markup, items)))
        return f'<div class="teaching-grid">{body}</div>', len(items)
    if kind == "personal":
        return render_contact(items, lang), len(items)
    return '<div class="timeline">' + "".join(render_generic(x, lang) for x in items) + '</div>', len(items)


def render_category(data: dict[str, Any], category: dict[str, Any], lang: str, today: date, index: int) -> str:
    body, count = category_body(data, category, lang, today)
    if count == 0:
        return ""
    title = rich_html(category.get("title", {}).get(lang, ""))
    intro = rich_html(category.get("intro", {}).get(lang, ""))
    cid = esc(category["id"])
    soft = " section-soft" if index % 2 == 0 else ""
    classes = f'section managed-category category-{esc(category["kind"])}{soft}'
    if category["kind"] == "contact":
        classes += " contact-section"
    return (
        f'<section class="{classes}" data-category-id="{cid}" id="{cid}"><div class="container">'
        f'<h2 class="section-title">{title}</h2>{f"<p class=\"section-intro\">{intro}</p>" if intro else ""}{body}</div></section>'
    )


def render_home_overview_panel(
    data: dict[str, Any],
    category: dict[str, Any],
    lang: str,
    today: date,
) -> str:
    """Render the two legacy homepage columns from managed category data."""
    items = category_items(data, category, today)
    title = rich_html(category.get("title", {}).get(lang, ""))
    intro = rich_html(category.get("intro", {}).get(lang, ""))
    cid = esc(category["id"])
    intro_html = f'<p class="section-intro">{intro}</p>' if intro else ""
    if category["kind"] == "featured_publications":
        entries = "".join(f"<li>{render_publication_article(item, lang, homepage=True)}</li>" for item in items)
        link_text = "所有論文 →" if lang == "zh" else "All publications →"
        return (
            f'<div class="home-publications managed-category category-featured_publications" '
            f'data-category-id="{cid}" id="{cid}"><div class="home-section-head"><div>'
            f'<h2>{title}</h2></div>'
            f'<a class="text-link" href="publications.html">{link_text}</a></div>{intro_html}'
            f'<ol class="publication-list" id="latest-publications">\n'
            f'<!-- CMS:HOME_PUBLICATIONS:START -->\n{entries}\n'
            f'<!-- CMS:HOME_PUBLICATIONS:END -->\n</ol></div>'
        )
    entries = "".join(render_activity(item, lang, today) for item in items)
    link_text = "所有活動 →" if lang == "zh" else "All activities →"
    return (
        f'<aside class="home-upcoming managed-category category-upcoming" '
        f'data-category-id="{cid}" id="{cid}">'
        f'<h2>{title}</h2>{intro_html}<div class="timeline">\n'
        f'<!-- CMS:UPCOMING:START -->\n{entries}\n'
        f'<!-- CMS:UPCOMING:END -->\n</div>'
        f'<a class="text-link" href="activities.html">{link_text}</a></aside>'
    )


def render_contact_form(data: dict[str, Any], lang: str) -> str:
    config = current_site_settings(data).get("contact_form", {})
    if not config.get("enabled"):
        return ""
    mode = str(config.get("mode") or "email_only")
    endpoint = "https://api.web3forms.com/submit" if mode == "email_only" else str(config.get("worker_url") or "")
    if not endpoint:
        return ""
    title = esc(config.get("title", {}).get(lang) or "")
    intro = esc(config.get("intro", {}).get(lang) or "")
    labels = {key: esc(config.get(key, {}).get(lang) or "") for key in ("name_label", "email_label", "subject_label", "message_label", "submit_label", "success_message", "privacy_note")}
    hidden = ''
    fixed_subject = str(config.get("email_subject") or "[hctsui.org] New contact message").strip()
    if mode == "email_only":
        hidden += f'<input type="hidden" name="access_key" value="{esc(config.get("web3forms_access_key") or "")}">'
        hidden += f'<input type="hidden" name="subject" value="{esc(fixed_subject)}">'
        hidden += '<input type="hidden" name="from_name" value="hctsui.org contact form">'
    else:
        hidden += f'<input type="hidden" name="email_subject" value="{esc(fixed_subject)}">'
    hidden += '<input type="checkbox" name="botcheck" tabindex="-1" autocomplete="off" class="contact-botcheck" aria-hidden="true">'
    turnstile = ""
    if mode == "worker" and config.get("turnstile_site_key"):
        turnstile = f'<div class="cf-turnstile" data-sitekey="{esc(config["turnstile_site_key"])}" data-size="flexible"></div><script src="https://challenges.cloudflare.com/turnstile/v0/api.js" async defer></script>'
    intro_html = f"<p>{intro}</p>" if intro else ""
    privacy_html = f'<p class="contact-form-privacy">{labels["privacy_note"]}</p>' if labels["privacy_note"] else ""
    return (
        f'<div class="contact-form-shell"><h2>{title}</h2>{intro_html}'
        f'<form class="contact-form" method="post" action="{esc(endpoint)}" data-contact-form data-contact-mode="{esc(mode)}" data-success-message="{labels["success_message"]}">'
        f'{hidden}<div class="contact-form-grid"><label>{labels["name_label"]}<input name="name" required maxlength="160" autocomplete="name"></label>'
        f'<label>{labels["email_label"]}<input type="email" name="email" required maxlength="320" autocomplete="email"></label></div>'
        f'<label>{labels["subject_label"]}<input name="visitor_subject" maxlength="240"></label>'
        f'<label>{labels["message_label"]}<textarea name="message" required maxlength="8000" rows="6"></textarea></label>'
        f'{turnstile}<button class="button primary contact-submit" type="submit">{labels["submit_label"]}</button>'
        f'<p class="contact-form-status" role="status" aria-live="polite"></p>{privacy_html}'
        f'</form></div>'
    )


def contact_system_page() -> dict[str, Any]:
    return {
        "id": "contact",
        "name": {"en": "Contact", "zh": "聯絡"},
        "path": {"en": "contact.html", "zh": "zh/contact.html"},
        "languages": ["en", "zh"],
        "header": None,
        "color": "#8d493d",
        "show_in_navigation": False,
        "order": 999,
    }


def apply_contact_page_design(text: str, design: dict[str, Any]) -> str:
    colors = design.get("colors", {})
    accent = str(colors.get("accent") or "#8d493d")
    style = ";".join(
        [
            page_theme_style(accent),
            f"--contact-bg:{colors.get('background', '#f7f3ed')}",
            f"--contact-surface:{colors.get('surface', '#ffffff')}",
            f"--contact-accent:{accent}",
            f"--contact-text:{colors.get('text', '#2d2926')}",
            f"--contact-muted:{colors.get('muted', '#6c625c')}",
            f"--contact-button:{colors.get('button', accent)}",
            f"--contact-button-text:{colors.get('button_text', '#ffffff')}",
            f"--bg:{colors.get('background', '#f7f3ed')}",
            f"--surface:{colors.get('surface', '#ffffff')}",
            f"--surface-alt:{colors.get('surface', '#ffffff')}",
            f"--ink:{colors.get('text', '#2d2926')}",
            f"--muted:{colors.get('muted', '#6c625c')}",
        ]
    )
    return re.sub(r'(<body\b[^>]*?)(?:\sstyle="[^"]*")?(>)', rf'\1 style="{style}"\2', text, count=1)



def render_math_notebook(lang: str) -> str:
    """A browser-only easter egg beside the contact form; not part of the form."""
    zh = lang == "zh"
    title = "一些數學" if zh else "Some Math"
    change = "一些數學：更換公式" if zh else "Some Math: choose another formula"
    download = "下載證明 PDF" if zh else "Download proof as PDF"
    prove = "試著證明此公式" if zh else "Try to prove this formula"
    canvas_label = "在此書寫證明。點選「一些數學」可更換公式。" if zh else "Draw or write your proof here. Select Some Math to start a different formula."
    undo, pen, eraser, prev, next_page = ("復原", "筆", "橡皮擦", "上頁", "下頁") if zh else ("Undo", "Pen", "Eraser", "Prev", "Next")
    previous_label = "上一頁" if zh else "Previous proof page"
    new_label = "新增空白證明頁" if zh else "Add a new proof page"
    return (
        f'<section id="math-notebook" class="contact-form-shell" aria-label="{esc(title)}">'
        f'<h2><button class="note-title" id="note-title" type="button" aria-label="{esc(change)}">{esc(title)}</button>'
        f'<button class="proof-download" id="proof-download" type="button" aria-label="{esc(download)}" title="{esc(download)}" disabled hidden>'
        '<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v12m-4-4 4 4 4-4M4 16v5h16v-5"/></svg></button></h2>'
        '<div class="note-equation" id="note-arena">'
        f'<button type="button" class="note-equation-target" id="note-equation" aria-label="{esc(prove)}" aria-expanded="false" aria-controls="proof-board" style="--formula-width:165px">'
        '<img id="note-formula" src="assets/math-notebook/euler.svg" alt="ζ(2,1) = ζ(3)" draggable="false"></button>'
        '<svg class="note-launch-guide" id="note-launch-guide" aria-hidden="true" hidden>'
        '<path id="note-launch-tether" class="note-launch-tether"/><path id="note-launch-arrow" class="note-launch-arrow"/>'
        '<circle id="note-launch-anchor" r="3"/></svg></div>'
        f'<div class="proof-board" id="proof-board" hidden><p class="proof-label">Proof.</p><canvas id="proof-canvas" class="proof-canvas" aria-label="{esc(canvas_label)}" tabindex="0"></canvas>'
        f'<div class="proof-tools"><div class="proof-editing"><button type="button" id="proof-undo" disabled>{undo}</button>'
        f'<button type="button" id="proof-pen" aria-pressed="true">{pen}</button><button type="button" id="proof-eraser" aria-pressed="false">{eraser}</button></div>'
        f'<div class="proof-paging"><button type="button" id="proof-prev" aria-label="{esc(previous_label)}" disabled>{prev}</button>'
        f'<span id="proof-page" class="proof-page" aria-live="polite">1 / 1</span><button type="button" id="proof-next" aria-label="{esc(new_label)}">{next_page}</button></div></div></div>'
        '</section>'
    )


def render_contact_page_main(data: dict[str, Any], lang: str) -> str:
    config = current_site_settings(data)["contact_form"]
    design = config["page_design"]
    title = rich_html(design["title"][lang])
    form = render_contact_form(data, lang)
    details = managed_contact_items(data)
    details_title = "聯絡方式" if lang == "zh" else "Get in touch"
    if not form:
        unavailable = "聯絡表單目前尚未開放。" if lang == "zh" else "The contact form is currently unavailable."
        form = f'<div class="contact-form-unavailable">{esc(unavailable)}</div>'
    return (
        f'<section class="contact-page-hero page-hero-quiet" data-title="{esc(design["title"][lang])}"><div class="container">'
        f'<h1>{title}</h1>'
        '</div></section>'
        f'<section class="contact-details-section" id="contact-details"><div class="container"><h2>{details_title}</h2>{render_contact(details, lang)}</div></section>'
        '<section class="contact-page-section" id="contact-form"><div class="container contact-page-container">'
        f'{form}{render_math_notebook(lang)}</div></section>'
    )


def render_home_contact(
    data: dict[str, Any],
    category: dict[str, Any],
    lang: str,
    today: date,
) -> str:
    """Render the managed homepage contacts in a single floating plate."""
    items = category_items(data, category, today)
    if not items:
        items = managed_contact_items(data)
    title = rich_html(category.get("title", {}).get(lang, ""))
    intro = rich_html(category.get("intro", {}).get(lang, ""))
    cid = esc(category["id"])
    intro_html = f'<p class="section-intro">{intro}</p>' if intro else ""
    return (
        f'<section class="section managed-category category-contact contact-section" '
        f'data-category-id="{cid}" id="contact"><div class="container contact-layout"><div class="contact-heading">'
        f'<h2>{title}</h2>{intro_html}</div>'
        f'<div class="contact-plate">{render_contact(items, lang, extra_card=contact_form_home_card(data, lang))}</div></div></section>'
    )


def render_home_sections(
    data: dict[str, Any],
    categories: list[dict[str, Any]],
    lang: str,
    today: date,
) -> str:
    """Restore the legacy homepage composition while retaining managed categories."""
    overview_categories = [
        category
        for category in categories
        if category["kind"] in {"featured_publications", "upcoming"}
    ]
    overview_panels = [
        panel
        for category in sorted(
            overview_categories,
            key=lambda c: 0 if c["kind"] == "featured_publications" else 1,
        )
        if (panel := render_home_overview_panel(data, category, lang, today))
    ]
    overview = ""
    if overview_panels:
        single = " home-overview-single" if len(overview_panels) == 1 else ""
        overview = (
            f'<section class="home-overview"><div class="container home-overview-grid{single}">'
            f'{"".join(overview_panels)}</div></section>'
        )

    first_overview_index = min(
        (index for index, category in enumerate(categories) if category in overview_categories),
        default=0,
    )
    rendered: list[str] = []
    section_index = 0
    for index, category in enumerate(categories):
        if index == first_overview_index and overview:
            rendered.append(overview)
            section_index += 1
        if category in overview_categories:
            continue
        if category["kind"] == "contact":
            rendered.append(render_home_contact(data, category, lang, today))
        else:
            section = render_category(data, category, lang, today, section_index)
            if section:
                rendered.append(section)
        section_index += 1
    if overview and first_overview_index >= len(categories):
        rendered.append(overview)
    return "".join(rendered)


def page_header(data: dict[str, Any], page_id: str, lang: str, visible_categories: list[tuple[dict[str, Any], int]] | None = None) -> str:
    page = next(p for p in normalized_pages(data) if p["id"] == page_id)
    header = page.get("header")
    if not header:
        return ""
    title = rich_html(header["title"][lang])
    intro = rich_html(header["intro"][lang])
    download = ""
    if page_id == "cv":
        href = "https://hctsui.org/files/Hung-Chun-Tsui-CV-zh.pdf" if lang == "zh" else "https://hctsui.org/files/Hung-Chun-Tsui-CV.pdf"
        text = "下載 PDF 履歷" if lang == "zh" else "Download PDF CV"
        download = f'<a class="button primary cv-download" href="{href}" rel="noopener" target="_blank">{text}</a>'
    intro_html = ""
    jumps = ""
    if page_id not in {"home", "cv", "contact"} and visible_categories:
        links = "".join(
            f'<a href="#{esc(category["id"])}">{rich_html(category["title"].get(lang, ""))}'
            f'<span class="jump-count">{count}</span></a>'
            for category, count in visible_categories if count
        )
        if links:
            label = "頁面區段" if lang == "zh" else "Page sections"
            jumps = f'<nav class="section-jumps" aria-label="{label}">{links}</nav>'
    return f'<section class="page-hero page-hero-quiet" data-title="{esc(header["title"][lang])}"><div class="container"><h1 class="page-title">{title}</h1>{intro_html}{download}{jumps}</div></section>'


def _course_pair(row: dict[str, Any], field: str, lang: str) -> str:
    value = row.get(field) if isinstance(row, dict) else {}
    if not isinstance(value, dict):
        return str(value or "")
    return str(value.get(lang) or value.get("en") or value.get("zh") or "")


def render_course_page(data: dict[str, Any], page: dict[str, Any], lang: str) -> str:
    course = page.get("course") if isinstance(page.get("course"), dict) else {}
    details = course.get("details") if isinstance(course.get("details"), list) else []
    schedule = course.get("schedule") if isinstance(course.get("schedule"), list) else []
    detail_rows = []
    for row in details:
        if not isinstance(row, dict):
            continue
        label = rich_html(_course_pair(row, "label", lang))
        value = rich_html(_course_pair(row, "value", lang))
        if label or value:
            detail_rows.append(f'<div class="course-detail"><dt>{label}</dt><dd>{value}</dd></div>')
    details_html = f'<dl class="course-details">{"".join(detail_rows)}</dl>' if detail_rows else ""

    body_rows = []
    for row in schedule:
        if not isinstance(row, dict):
            continue
        date_value = rich_html(_course_pair(row, "date", lang))
        topic = rich_html(_course_pair(row, "topic", lang))
        links = []
        for material in row.get("materials", []) if isinstance(row.get("materials"), list) else []:
            if not isinstance(material, dict):
                continue
            url = str(material.get("url") or "").strip()
            label = _course_pair(material, "label", lang) or url
            if url and label:
                links.append(f'<a href="{esc(url)}" rel="noopener" target="_blank">{rich_html(label)}</a>')
            elif label:
                links.append(f'<span>{rich_html(label)}</span>')
        materials = f'<div class="course-material-links">{"".join(links)}</div>' if links else ""
        body_rows.append(f'<tr><td>{date_value}</td><td>{topic}</td><td>{materials}</td></tr>')
    schedule_html = ""
    if body_rows:
        headings = ("Date", "Topic", "Materials") if lang == "en" else ("日期", "主題", "教材")
        schedule_html = (
            '<div class="course-schedule-wrap"><table class="course-schedule">'
            f'<thead><tr><th>{headings[0]}</th><th>{headings[1]}</th><th>{headings[2]}</th></tr></thead>'
            f'<tbody>{"".join(body_rows)}</tbody></table></div>'
        )
    footer_note = rich_html(_course_pair(course, "footer_note", lang))
    footer_html = f'<p class="course-footer-note">{footer_note}</p>' if footer_note else ""
    content = details_html + schedule_html + footer_html
    if not content:
        empty = "Course information will be posted here." if lang == "en" else "課程資訊將公布於此。"
        content = f'<p class="course-empty">{empty}</p>'
    return page_header(data, str(page.get("id") or ""), lang) + f'<section class="section course-page"><div class="container">{content}</div></section>'


def render_home_cover(data: dict[str, Any], lang: str) -> str:
    cover = current_site_settings(data)["general"]["cover"]
    image = str(cover.get("image") or "assets/images/photo-960.webp")
    fallback = str(cover.get("fallback") or "assets/images/photo.jpg")
    prefix = "../" if lang == "zh" else ""
    def rel(path: str) -> str:
        return path if re.match(r"^https?://", path, flags=re.I) else prefix + path
    image_url = rel(image)
    fallback_url = rel(fallback)
    srcset = ""
    match = re.fullmatch(r"assets/images/(.+?)-(640|960|1440)\.(webp|avif|jpg|jpeg|png)", image, flags=re.I)
    if match:
        stem, _, ext = match.groups()
        candidates = []
        for width in (640, 960, 1440):
            candidate = ROOT / f"assets/images/{stem}-{width}.{ext}"
            if candidate.exists():
                candidates.append(f"{rel(candidate.relative_to(ROOT).as_posix())} {width}w")
        if candidates:
            srcset = f' srcset="{esc(", ".join(candidates))}" sizes="(max-width: 800px) 100vw, 45vw"'
    candidates = "|".join(dict.fromkeys([image_url, fallback_url]))
    gallery_choices = []
    for photo in cover.get("gallery", []):
        if not photo.get("image"):
            continue
        gallery_choices.append({
            "src": rel(photo["image"]),
            "fallback": rel(photo["fallback"]) if photo.get("fallback") else "",
            "alt": photo["alt"][lang], "caption": photo["caption"][lang],
            "position": photo["object_position"],
        })
    gallery_attr = f' data-cover-gallery="{esc(json.dumps(gallery_choices, ensure_ascii=False, separators=(",", ":")))}"' if gallery_choices else ""
    return (
        f'<div class="home-visual"><div class="home-visual-panel"><figure class="home-portrait"{gallery_attr}>'
        f'<img alt="{esc(cover["alt"][lang])}" data-photo-candidates="{esc(candidates)}" decoding="async" '
        f'fetchpriority="high" src="{esc(image_url)}"{srcset} style="object-position:{esc(cover["object_position"])}">'
        f'<figcaption>{esc(cover["caption"][lang])}</figcaption></figure></div></div>'
    )


def apply_home_cover(hero: str, data: dict[str, Any], lang: str) -> str:
    cover = render_home_cover(data, lang)
    updated, count = re.subn(r'<div class="home-visual">.*?</div></div></div></section>', lambda _: cover + '</div></section>', hero, count=1, flags=re.S)
    result = updated if count == 1 else hero
    profile = data.get("settings", {}).get("personal_profile", {})
    affiliation = profile.get("affiliation", {}).get(lang, "")
    if lang == "en":
        affiliation = affiliation.replace(", ", " · ")
    result = re.sub(r'<p class="home-affiliation">.*?</p>', '', result, flags=re.S)
    if affiliation:
        result = re.sub(r'(</p>)(<div class="home-actions">)',
                        lambda match: match.group(1) + f'<p class="home-affiliation">{esc(affiliation)}</p>' + match.group(2),
                        result, count=1)
    return result

def extract_home_hero(text: str) -> str:
    match = re.search(r'(<section class="home-hero".*?</section>)', text, flags=re.S)
    if not match:
        raise RuntimeError("Could not find home hero")
    return match.group(1)


def replace_main(text: str, content: str) -> str:
    replacement = f'<main id="main">{content}</main>'
    updated, count = re.subn(r'<main id="main">.*?</main>', lambda _: replacement, text, count=1, flags=re.S)
    if count != 1:
        raise RuntimeError("Could not replace main element")
    return updated


def update_page_title(text: str, title: str) -> str:
    replacement = f'<title>{esc(title)}</title>'
    updated, count = re.subn(r'<title>.*?</title>', lambda _: replacement, text, count=1, flags=re.S)
    if count != 1:
        raise RuntimeError("Could not update title")
    return updated


def _absolute_url(base_url: str, value: str, page_path: str = "") -> str:
    from urllib.parse import urljoin

    base = base_url.rstrip("/") + "/"
    if not value:
        return urljoin(base, page_path)
    if re.match(r"^https?://", value, flags=re.I):
        return value
    return urljoin(base, value.lstrip("/"))


def _replace_or_insert_head(text: str, pattern: str, replacement: str) -> str:
    if re.search(pattern, text, flags=re.I | re.S):
        return re.sub(pattern, lambda _: replacement, text, count=1, flags=re.I | re.S)
    return text.replace("</head>", replacement + "\n</head>", 1)


def render_robots_txt(data: dict[str, Any]) -> str:
    base_url = current_site_settings(data)["seo"]["base_url"].rstrip("/")
    return "\n".join(
        (
            "User-agent: *",
            "Allow: /",
            "Disallow: /admin/",
            "Disallow: /dossier.html",
            "Disallow: /zh/dossier.html",
            "Disallow: /content/",
            "Disallow: /cv/",
            "Disallow: /integrations/",
            "Disallow: /tests/",
            "Disallow: /tools/",
            f"Sitemap: {base_url}/sitemap.xml",
            "",
        )
    )


def render_sitemap_xml(data: dict[str, Any]) -> str:
    settings = current_site_settings(data)["seo"]
    pages = [*normalized_pages(data), contact_system_page()]
    urls: list[str] = []
    for page in pages:
        if str(page.get("id") or "") not in INDEXABLE_PAGE_IDS:
            continue
        for lang in ("en", "zh"):
            rel_path = str((page.get("path") or {}).get(lang) or "")
            if not rel_path:
                continue
            canonical_path = rel_path[:-10] if rel_path.endswith("index.html") else rel_path
            url = _absolute_url(settings["base_url"], "", canonical_path)
            if url not in urls:
                urls.append(url)
    body = "\n".join(f"  <url><loc>{esc(url)}</loc></url>" for url in urls)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{body}\n</urlset>\n'


def write_search_engine_files(data: dict[str, Any]) -> list[Path]:
    changed: list[Path] = []
    for path, content in (
        (ROOT / "robots.txt", render_robots_txt(data)),
        (ROOT / "sitemap.xml", render_sitemap_xml(data)),
    ):
        old = path.read_text(encoding="utf-8") if path.exists() else ""
        if old != content:
            path.write_text(content, encoding="utf-8")
            changed.append(path)
    return changed


def apply_seo_metadata(text: str, data: dict[str, Any], page: dict[str, Any], lang: str) -> str:
    settings = current_site_settings(data)["seo"]
    page_id = str(page.get("id") or "home")
    page_settings = settings["pages"].get(page_id)
    if page_settings:
        title = page_settings["title"][lang]
        description = page_settings["description"][lang]
        og_title = page_settings["og_title"][lang] or title
        og_description = page_settings["og_description"][lang] or description
        og_image = page_settings.get("og_image")
    else:
        header = page.get("header") if isinstance(page.get("header"), dict) else {}
        raw_title = _course_pair(header or page, "title" if header else "name", lang) or page_id
        site_title = settings["site_name"][lang]
        title = f"{raw_title}{'｜' if lang == 'zh' else ' | '}{site_title}"
        description = _course_pair(header, "intro", lang)
        og_title = title
        og_description = description
        og_image = ""
    rel_path = str((page.get("path") or {}).get(lang) or "")
    canonical_path = rel_path[:-10] if rel_path.endswith("index.html") else rel_path
    canonical = _absolute_url(settings["base_url"], "", canonical_path)
    image = _absolute_url(settings["base_url"], og_image or settings["default_image"])
    site_name = settings["site_name"][lang]
    counterpart_lang = "zh" if lang == "en" else "en"
    counterpart_path = str((page.get("path") or {}).get(counterpart_lang) or "")
    if counterpart_path.endswith("index.html"):
        counterpart_path = counterpart_path[:-10]
    counterpart = _absolute_url(settings["base_url"], "", counterpart_path) if counterpart_path or page_id == "home" else ""

    text = update_page_title(text, title)
    tags = [
        f'<meta name="description" content="{esc(description)}">',
        f'<link rel="canonical" href="{esc(canonical)}">',
        f'<meta property="og:type" content="website">',
        f'<meta property="og:title" content="{esc(og_title)}">',
        f'<meta property="og:description" content="{esc(og_description)}">',
        f'<meta property="og:url" content="{esc(canonical)}">',
        f'<meta property="og:image" content="{esc(image)}">',
        f'<meta property="og:site_name" content="{esc(site_name)}">',
        f'<meta property="og:locale" content="{"zh_TW" if lang == "zh" else "en_US"}">',
        f'<meta property="og:locale:alternate" content="{"en_US" if lang == "zh" else "zh_TW"}">',
        f'<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{esc(og_title)}">',
        f'<meta name="twitter:description" content="{esc(og_description)}">',
        f'<meta name="twitter:image" content="{esc(image)}">',
        f'<link rel="alternate" hreflang="{lang}" href="{esc(canonical)}">',
    ]
    if counterpart:
        tags.append(f'<link rel="alternate" hreflang="{counterpart_lang}" href="{esc(counterpart)}">')
    default_path = str((page.get("path") or {}).get("en") or rel_path)
    if default_path.endswith("index.html"):
        default_path = default_path[:-10]
    tags.append(f'<link rel="alternate" hreflang="x-default" href="{esc(_absolute_url(settings["base_url"], "", default_path))}">')
    block = "\n".join(tags)
    # Remove all metadata managed by this function before inserting the fresh block.
    managed_patterns = [
        r'<meta\b(?=[^>]*\bname=["\']description["\'])[^>]*>\s*',
        r'<link\b(?=[^>]*\brel=["\']canonical["\'])[^>]*>\s*',
        r'<meta\b(?=[^>]*\bproperty=["\']og:[^"\']+["\'])[^>]*>\s*',
        r'<meta\b(?=[^>]*\bname=["\']twitter:[^"\']+["\'])[^>]*>\s*',
        r'<link\b(?=[^>]*\brel=["\']alternate["\'])[^>]*>\s*',
    ]
    for pattern in managed_patterns:
        text = re.sub(pattern, "", text, flags=re.I)
    return text.replace("</head>", block + "\n</head>", 1)


_CLOUDFLARE_ANALYTICS_START = "<!-- managed:cloudflare-web-analytics -->"
_CLOUDFLARE_ANALYTICS_END = "<!-- /managed:cloudflare-web-analytics -->"
_GOOGLE_ANALYTICS_START = "<!-- managed:google-analytics -->"
_GOOGLE_ANALYTICS_END = "<!-- /managed:google-analytics -->"


def _remove_managed_analytics(text: str) -> str:
    for start, end in (
        (_CLOUDFLARE_ANALYTICS_START, _CLOUDFLARE_ANALYTICS_END),
        (_GOOGLE_ANALYTICS_START, _GOOGLE_ANALYTICS_END),
    ):
        pattern = re.escape(start) + r".*?" + re.escape(end) + r"\s*"
        text = re.sub(pattern, "", text, flags=re.S)
    return text


def apply_analytics(text: str, data: dict[str, Any]) -> str:
    """Insert every enabled analytics provider in generated public pages."""
    text = _remove_managed_analytics(text)
    analytics = current_site_settings(data)["analytics"]
    mode = analytics.get("tracking_mode", "off")
    if mode == "off":
        return text
    if mode in {"google", "both"} and analytics.get("google_measurement_id"):
        measurement_id = esc(analytics["google_measurement_id"])
        block = (
            f"{_GOOGLE_ANALYTICS_START}\n"
            f'<script async src="https://www.googletagmanager.com/gtag/js?id={measurement_id}"></script>\n'
            '<script>\n'
            '  window.dataLayer = window.dataLayer || [];\n'
            '  function gtag(){dataLayer.push(arguments); }\n'
            '  gtag("js", new Date());\n'
            f'  gtag("config", "{measurement_id}");\n'
            '</script>\n'
            f"{_GOOGLE_ANALYTICS_END}"
        )
        match = re.search(r"<head\b[^>]*>", text, flags=re.I)
        if match:
            text = text[: match.end()] + "\n" + block + text[match.end() :]
    if mode in {"cloudflare", "both"} and analytics.get("cloudflare_token"):
        payload = json.dumps({"token": analytics["cloudflare_token"]}, separators=(",", ":"))
        block = (
            f"{_CLOUDFLARE_ANALYTICS_START}\n"
            '<script type="module" src="https://static.cloudflareinsights.com/beacon.min.js" '
            f"data-cf-beacon='{esc(payload)}'></script>\n"
            f"{_CLOUDFLARE_ANALYTICS_END}"
        )
        text = text.replace("</body>", block + "\n</body>", 1)
    return text


def apply_cloudflare_analytics(text: str, data: dict[str, Any]) -> str:
    """Backward-compatible alias for the site analytics injector."""
    return apply_analytics(text, data)


_FOOTER_ICONS = {
    "copyright": '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"></circle><path d="M15 9.5a4 4 0 1 0 0 5"></path></svg>',
    "email": '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="5" width="18" height="14" rx="2"></rect><path d="m4 7 8 6 8-6"></path></svg>',
    "link": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 13a5 5 0 0 0 7.1.1l2-2a5 5 0 0 0-7.1-7.1l-1.1 1.1"></path><path d="M14 11a5 5 0 0 0-7.1-.1l-2 2A5 5 0 0 0 12 20l1.1-1.1"></path></svg>',
    "github": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3a9 9 0 0 0-2.8 17.6c.5.1.7-.2.7-.5v-1.8c-2.8.6-3.4-1.2-3.4-1.2-.5-1.2-1.1-1.5-1.1-1.5-.9-.6.1-.6.1-.6 1 0 1.6 1.1 1.6 1.1.9 1.6 2.4 1.1 2.9.8.1-.7.4-1.1.7-1.3-2.2-.3-4.6-1.1-4.6-5A3.9 3.9 0 0 1 7.2 8c-.1-.3-.5-1.3.1-2.7 0 0 .9-.3 2.8 1.1a9.7 9.7 0 0 1 5.1 0c2-1.4 2.8-1.1 2.8-1.1.6 1.4.2 2.4.1 2.7a3.9 3.9 0 0 1 1 2.7c0 3.9-2.4 4.7-4.6 5 .4.3.7.9.7 1.8v2.6c0 .3.2.6.7.5A9 9 0 0 0 12 3Z"></path></svg>',
    "orcid": '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"></circle><circle cx="8.5" cy="8" r="1"></circle><path d="M8.5 11v5M11.5 11v5M11.5 11h2a2.5 2.5 0 0 1 0 5h-2"></path></svg>',
    "location": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 10c0 5-8 11-8 11S4 15 4 10a8 8 0 1 1 16 0Z"></path><circle cx="12" cy="10" r="2.5"></circle></svg>',
    "book": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5.5A3.5 3.5 0 0 1 7.5 2H11v17H7.5A3.5 3.5 0 0 0 4 22Z"></path><path d="M20 5.5A3.5 3.5 0 0 0 16.5 2H13v17h3.5A3.5 3.5 0 0 1 20 22Z"></path></svg>',
    "calendar": '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="2"></rect><path d="M7 3v4M17 3v4M3 10h18"></path></svg>',
}


def _footer_icon(name: str, custom_icon: str = "") -> str:
    if name == "other" and custom_icon:
        return f'<img class="footer-custom-icon" src="{esc(custom_icon)}" alt="">'
    return _FOOTER_ICONS.get(name, "")


def _existing_updated(text: str, lang: str, today: date) -> str:
    pattern = r'最後更新：(\d{4}/\d{1,2}/\d{1,2})' if lang == "zh" else r'Last updated:\s*(\d{4}/\d{1,2}/\d{1,2})'
    match = re.search(pattern, text)
    return match.group(1) if match else f"{today.year}/{today.month}/{today.day}"


def render_footer(data: dict[str, Any], lang: str, today: date, *, updated: str | None = None) -> str:
    settings = current_site_settings(data)
    footer = settings["footer"]
    base_url = settings["seo"]["base_url"]
    values = {"year": str(today.year), "updated": updated or f"{today.year}/{today.month}/{today.day}"}
    zones: dict[str, list[str]] = {"left": [], "center": [], "right": []}
    for item in footer["items"]:
        text = item["text"].get(lang) or item["text"].get("en") or item["text"].get("zh") or ""
        for key, value in values.items():
            text = text.replace("{" + key + "}", value)
        custom_icon = str(item.get("custom_icon") or "").strip()
        if custom_icon and not re.match(r"^https?://", custom_icon, flags=re.I):
            custom_icon = _absolute_url(base_url, custom_icon)
        content = f'{_footer_icon(item["icon"], custom_icon)}<span>{esc(text)}</span>'
        url = str(item.get("url") or "").strip()
        if url and not re.match(r"^(?:https?://|mailto:)", url, flags=re.I):
            url = _absolute_url(base_url, url)
        if url:
            attrs = ' rel="noopener"' + (' target="_blank"' if item.get("new_tab") else "")
            content = f'<a class="footer-item" href="{esc(url)}"{attrs}>{content}</a>'
        else:
            content = f'<span class="footer-item">{content}</span>'
        zones[item["alignment"]].append(content)
    inner = "".join(
        f'<div class="footer-zone footer-{name}">{"".join(zones[name])}</div>'
        for name in ("left", "center", "right")
    )
    return f'<footer class="site-footer"><div class="container footer-inner">{inner}</div></footer>'


def replace_footer(text: str, footer: str) -> str:
    updated, count = re.subn(r'<footer class="site-footer">.*?</footer>', lambda _: footer, text, count=1, flags=re.S)
    if count != 1:
        updated = text.replace("</body>", footer + "\n</body>", 1)
    return updated

def custom_page_shell(page: dict[str, Any], lang: str) -> str:
    template = ROOT / ("zh/teaching.html" if lang == "zh" else "teaching.html")
    text = template.read_text(encoding="utf-8")
    text = re.sub(r'class="active"\s+', "", text)
    text = re.sub(r'<body data-page="[^"]+"', f'<body data-page="{esc(page["id"])}"', text, count=1)
    counterpart = page["path"].get("en" if lang == "zh" else "zh")
    if counterpart:
        href = f"../{counterpart}" if lang == "zh" else counterpart
        text = re.sub(r'(<a[^>]+class="language-toggle"[^>]+href=")[^"]+(")', rf'\g<1>{esc(href)}\2', text, count=1)
    else:
        text = re.sub(r'<a[^>]+class="language-toggle"[^>]*>.*?</a>', "", text, count=1, flags=re.S)
    return text


def page_theme_style(color: str) -> str:
    value = color if re.fullmatch(r"#[0-9a-fA-F]{6}", color or "") else "#304858"
    rgb = tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))
    dark = "#" + "".join(f"{round(channel * .68):02x}" for channel in rgb)
    soft_rgb = tuple(round(255 - (255 - channel) * .22) for channel in rgb)
    soft = "#" + "".join(f"{channel:02x}" for channel in soft_rgb)
    return f"--accent:{value};--accent-dark:{dark};--accent-soft:{soft}"


def revision_inner_stylesheet(text: str) -> str:
    return re.sub(
        r'(assets/site-interior\.css)(?:\?[^"]*)?',
        lambda match: f"{match[1]}?v={INNER_STYLE_VERSION}",
        text,
        count=1,
    )


def apply_static_asset_paths(text: str, lang: str, page_path: str = "") -> str:
    prefix = "../" * len(PurePosixPath(page_path).parent.parts) if page_path else ("../" if lang == "zh" else "")
    text = re.sub(r'((?:href|src)=["\'])(?:\.\./)*assets/', rf'\1{prefix}assets/', text)
    patterns = {
        r"(?:\.\./)?assets/favicon\.svg": f"{prefix}assets/images/favicon.svg",
        r"(?:\.\./)?assets/photo-640\.webp": f"{prefix}assets/images/photo-640.webp",
        r"(?:\.\./)?assets/photo-960\.webp": f"{prefix}assets/images/photo-960.webp",
        r"(?:\.\./)?assets/photo-1440\.webp": f"{prefix}assets/images/photo-1440.webp",
        r"(?<!assets/images/)(?:\.\./)?photo\.jpg": f"{prefix}assets/images/photo.jpg",
    }
    for pattern, replacement in patterns.items():
        text = re.sub(pattern, replacement, text)
    text = re.sub(r'(assets/script\.js)(?:\?[^"\']*)?', lambda match: f"{match[1]}?v={SITE_SCRIPT_VERSION}", text)
    # Replace the icon set as a unit on every rebuild, including legacy HTML.
    text = re.sub(r'<link\b[^>]*\brel=["\'](?:shortcut )?icon["\'][^>]*>', '', text, flags=re.I)
    text = re.sub(r'<link\b[^>]*\brel=["\']apple-touch-icon["\'][^>]*>', '', text, flags=re.I)
    icon_links = (
        f'<link rel="icon" href="{prefix}assets/images/favicon.ico?v={SITE_ICON_VERSION}" sizes="any">'
        f'<link rel="icon" href="{prefix}assets/images/carlitz-period-512.png?v={SITE_ICON_VERSION}" type="image/png">'
        f'<link rel="apple-touch-icon" href="{prefix}assets/images/carlitz-period-180.png?v={SITE_ICON_VERSION}" sizes="180x180">'
    )
    text = text.replace('</head>', icon_links + '\n</head>', 1)
    compact = f'<link rel="stylesheet" href="{prefix}assets/compact.css?v=20261116-contact-hc">'
    if 'assets/compact.css' in text:
        text = re.sub(r'<link rel="stylesheet" href="[^"]*assets/compact\.css(?:\?v=[^"]*)?">', compact, text, count=1)
    else:
        text = text.replace('</head>', compact + '\n</head>', 1)
    return text


def apply_page_theme(text: str, page: dict[str, Any]) -> str:
    style = page_theme_style(str(page.get("color") or ""))
    return re.sub(r'(<body\b[^>]*?)(?:\sstyle="[^"]*")?(>)', rf'\1 style="{style}"\2', text, count=1)


def render_404_page(data: dict[str, Any], today: date) -> str:
    settings = current_site_settings(data)
    error = settings["error_page"]
    seo = settings["seo"]
    base = seo["base_url"]
    colors = error["colors"]
    home = {
        "en": _absolute_url(base, "index.html"),
        "zh": _absolute_url(base, "zh/index.html"),
    }
    secondary = {lang: _absolute_url(base, error["secondary_url"][lang]) for lang in ("en", "zh")}
    css_url = _absolute_url(base, "assets/style.css")
    compact_url = _absolute_url(base, "assets/compact.css?v=20261116-contact-hc")
    script_url = _absolute_url(base, "assets/script.js") + f"?v={SITE_SCRIPT_VERSION}"
    favicon_url = _absolute_url(base, f"assets/images/favicon.ico?v={SITE_ICON_VERSION}")
    touch_url = _absolute_url(base, f"assets/images/carlitz-period-180.png?v={SITE_ICON_VERSION}")
    language_payload = json.dumps({"home": home, "redirect": error["auto_redirect"]}, ensure_ascii=False, separators=(",", ":"))

    def language_panel(lang: str) -> str:
        redirect_text = "Returning home in {seconds} seconds." if lang == "en" else "將在 {seconds} 秒後返回首頁。"
        redirect = ""
        if error["auto_redirect"]["enabled"]:
            redirect = (
                f'<p class="not-found-redirect" data-countdown-template="{esc(redirect_text)}" '
                f'data-countdown>{esc(redirect_text.format(seconds=error["auto_redirect"]["seconds"]))}</p>'
            )
        secondary_button = ""
        if error["secondary_label"][lang]:
            secondary_button = f'<a href="{esc(secondary[lang])}">{esc(error["secondary_label"][lang])}</a>'
        footer = render_footer(data, lang, today) if error["show_footer"] else ""
        header = render_site_header(data, "404", lang, absolute=True, language_button=True) if error["show_navigation"] else ""
        return f'''<div class="not-found-language" data-language="{lang}" hidden>
          {header}
          <main class="not-found-main" id="main-{lang}">
            <section class="not-found-card">
              <div class="not-found-kicker"><span class="not-found-code">404</span><span>{esc(error["eyebrow"][lang])}</span></div>
              <h1>{esc(error["title"][lang])}</h1>
              <p class="not-found-description">{esc(error["description"][lang])}</p>
              {redirect}
              <div class="not-found-actions home-actions">
                <a href="{esc(home[lang])}">{esc(error["home_label"][lang])}</a>
                {secondary_button}
              </div>
            </section>
          </main>
          {footer}
        </div>'''

    page = f'''<!doctype html>
<html data-final-site="" data-design="v23" data-mast="h07" data-round="four" data-lab="news" data-splitstyle="t07" data-entry-style="e07" data-e07-edit="t07" data-contact-style="c02" data-foot-style="f06" lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <meta name="robots" content="noindex,nofollow">
  <title>404 | {esc(seo["site_name"]["en"])}</title>
  <link rel="icon" href="{esc(favicon_url)}" sizes="any">
  <link rel="apple-touch-icon" href="{esc(touch_url)}" sizes="180x180">
  <link rel="stylesheet" href="{esc(css_url)}">
  <script defer src="{esc(script_url)}"></script>
  <style>
    html[data-final-site] body[data-page="404"]{{--nf-background:{colors["background"]};--nf-surface:{colors["surface"]};--nf-accent:{colors["accent"]};--nf-text:{colors["text"]};--nf-muted:{colors["muted"]};--nf-button:{colors["button"]};--nf-button-text:{colors["button_text"]}}}
  </style>
  <link rel="stylesheet" href="{esc(compact_url)}">
  <link rel="stylesheet" href="{esc(_absolute_url(base, 'assets/site-design.css'))}?v=20261220">
  <link rel="stylesheet" href="{esc(_absolute_url(base, 'assets/site-interior.css'))}?v=20261220-not-found-mono">
  <script defer src="{esc(_absolute_url(base, 'assets/site-design.js'))}?v=20261220"></script>
</head>
<body data-page="404">
  {language_panel("en")}
  {language_panel("zh")}
  <script>
    (()=>{{
      const config={language_payload};
      let lang=location.pathname.startsWith('/zh/')||(!location.pathname.includes('/en/')&&navigator.language.toLowerCase().startsWith('zh'))?'zh':'en';
      let redirectTimer=null,countdownTimer=null;
      function show(next){{
        lang=next;document.documentElement.lang=lang;
        document.querySelectorAll('[data-language]').forEach(el=>el.hidden=el.dataset.language!==lang);
        if(redirectTimer)clearTimeout(redirectTimer);if(countdownTimer)clearInterval(countdownTimer);
        const counter=document.querySelector(`[data-language="${{lang}}"] [data-countdown]`);
        if(counter){{let remaining=config.redirect.seconds;const update=()=>counter.textContent=counter.dataset.countdownTemplate.replace('{{seconds}}',remaining);update();countdownTimer=setInterval(()=>{{remaining-=1;update();if(remaining<=0)clearInterval(countdownTimer)}},1000)}}
        if(config.redirect.enabled)redirectTimer=setTimeout(()=>location.href=config.home[lang],config.redirect.seconds*1000);
      }}
      document.addEventListener('click',event=>{{if(event.target.closest('[data-switch-language]'))show(lang==='en'?'zh':'en')}});
      show(lang);
    }})();
  </script>
</body>
</html>'''
    return apply_analytics(page, data)


def site_today(data: dict[str, Any], override: str | None = None) -> date:
    value = override or os.environ.get("SITE_TODAY", "")
    if value:
        return date.fromisoformat(value)
    return datetime.now(ZoneInfo(data.get("settings", {}).get("timezone", "Asia/Tokyo"))).date()


def build(today: date, update_date: bool = True) -> list[Path]:
    data = load_data()
    assign_citation_keys(data)
    pages = {p["id"]: p for p in normalized_pages(data)}
    changed: list[Path] = []
    for page_id, page in pages.items():
        for lang in ("en", "zh"):
            rel = page["path"][lang]
            if not rel:
                continue
            path = ROOT / rel
            if path.exists():
                old = path.read_text(encoding="utf-8")
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                old = custom_page_shell(page, lang)
            categories = categories_for_page(data, page_id)
            if page_id == "home":
                sections = render_home_sections(data, categories, lang, today)
                content = apply_home_cover(extract_home_hero(old), data, lang) + render_home_about(lang) + sections
            elif page.get("page_type") == "course":
                content = render_course_page(data, page, lang)
            else:
                rendered = [(c, render_category(data, c, lang, today, i)) for i, c in enumerate(categories)]
                sections = "".join(markup for _, markup in rendered if markup)
                visible = [(c, len(category_items(data, c, today))) for c, markup in rendered if markup]
                content = page_header(data, page_id, lang, visible) + sections
            new = replace_main(old, content)
            new = replace_navigation(new, data, page_id, lang, rel)
            new = apply_static_asset_paths(new, lang, rel)
            if page_id != "home":
                new = revision_inner_stylesheet(new)
            new = apply_page_theme(new, page)
            new = apply_seo_metadata(new, data, page, lang)
            updated_value = f"{today.year}/{today.month}/{today.day}" if update_date else _existing_updated(old, lang, today)
            new = replace_footer(new, render_footer(data, lang, today, updated=updated_value))
            new = link_people_html(new, PEOPLE, lang)
            new = apply_cloudflare_analytics(new, data)
            if new != old:
                path.write_text(new, encoding="utf-8")
                changed.append(path)
    contact_page = contact_system_page()
    contact_settings = current_site_settings(data)["contact_form"]
    contact_design = contact_settings["page_design"]
    for lang in ("en", "zh"):
        rel = contact_page["path"][lang]
        path = ROOT / rel
        old = path.read_text(encoding="utf-8") if path.exists() else ""
        path.parent.mkdir(parents=True, exist_ok=True)
        shell = custom_page_shell(contact_page, lang)
        new = replace_main(shell, render_contact_page_main(data, lang))
        # Contact-only assets are regenerated from this shell, including the Chinese page.
        new = new.replace("</head>", '<link rel="stylesheet" href="assets/math-notebook.css?v=20261225-19">\n<script defer src="assets/math-notebook.js?v=20261225-19"></script>\n</head>', 1)
        new = replace_navigation(new, data, "contact", lang)
        new = apply_static_asset_paths(new, lang)
        if not contact_design.get("show_navigation", True):
            new = re.sub(r'<nav\b(?=[^>]*\bclass="[^"]*\bsite-nav\b[^"]*")[^>]*>.*?</nav>', "", new, count=1, flags=re.S)
            new = re.sub(r'<button\b(?=[^>]*\bclass="[^"]*\bmenu-button\b[^"]*")[^>]*>.*?</button>', "", new, count=1, flags=re.S)
        new = apply_contact_page_design(new, contact_design)
        new = revision_inner_stylesheet(new)
        new = apply_seo_metadata(new, data, contact_page, lang)
        updated_value = f"{today.year}/{today.month}/{today.day}" if update_date else _existing_updated(old, lang, today)
        if contact_design.get("show_footer", True):
            new = replace_footer(new, render_footer(data, lang, today, updated=updated_value))
        else:
            new = re.sub(r'<footer class="site-footer">.*?</footer>', "", new, count=1, flags=re.S)
        new = link_people_html(new, PEOPLE, lang)
        new = apply_analytics(new, data)
        if new != old:
            path.write_text(new, encoding="utf-8")
            changed.append(path)

    error_path = ROOT / "404.html"
    error_old = error_path.read_text(encoding="utf-8") if error_path.exists() else ""
    error_new = render_404_page(data, today)
    if error_new != error_old:
        error_path.write_text(error_new, encoding="utf-8")
        changed.append(error_path)
    changed.extend(write_search_engine_files(data))
    from build_media_manifest import main as build_media_manifest
    from build_search_index import main as build_search_index
    build_media_manifest()
    build_search_index()
    return changed


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--today")
    parser.add_argument("--no-update-date", action="store_true")
    args = parser.parse_args()
    data = load_data()
    changed = build(site_today(data, args.today), update_date=not args.no_update_date)
    for path in changed:
        print(path.relative_to(ROOT))


if __name__ == "__main__":
    main()
