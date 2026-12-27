#!/usr/bin/env python3
"""Normalization and validation for editable site-wide settings."""
from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
ALIGNMENTS = {"left", "center", "right"}
# Keep historical values readable, while the Admin only offers the simplified set.
ICONS = {
    "none",
    "copyright",
    "link",
    "location",
    "book",
    "calendar",
    "other",
    "email",
    "github",
    "orcid",
}
PAGE_IDS = ("home", "cv", "publications", "activities", "teaching", "contact")
HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
CLOUDFLARE_TOKEN = re.compile(r"^[0-9a-fA-F]{32}$")
GOOGLE_MEASUREMENT_ID = re.compile(r"^G-[A-Z0-9]{4,20}$", re.I)
ANALYTICS_TRACKING_MODES = {"off", "cloudflare", "google", "both"}


def _text(value: Any, limit: int = 500, *, collapse: bool = True) -> str:
    raw = str(value or "").strip()
    if collapse:
        raw = re.sub(r"\s+", " ", raw)
    return raw[:limit]


def _pair(value: Any, fallback: dict[str, str] | None = None, limit: int = 500) -> dict[str, str]:
    source = value if isinstance(value, dict) else {}
    fallback = fallback or {"en": "", "zh": ""}
    return {
        "en": _text(source["en"], limit) if "en" in source else _text(fallback.get("en"), limit),
        "zh": _text(source["zh"], limit) if "zh" in source else _text(fallback.get("zh"), limit),
    }


def _safe_http_url(value: Any, *, allow_relative: bool = False, allow_mailto: bool = False) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    if allow_mailto and re.fullmatch(r"mailto:[^\s@]+@[^\s@]+", text, flags=re.I):
        return text
    if allow_relative and not re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", text) and not text.startswith("//"):
        return text if not any(ch.isspace() for ch in text) else ""
    parsed = urlparse(text)
    if parsed.scheme in {"http", "https"} and parsed.netloc and not any(ch.isspace() for ch in text):
        return text
    return ""


LEGACY_IMAGE_PATHS = {
    "photo.jpg": "assets/images/photo.jpg",
    "assets/photo-640.webp": "assets/images/photo-640.webp",
    "assets/photo-960.webp": "assets/images/photo-960.webp",
    "assets/photo-1440.webp": "assets/images/photo-1440.webp",
    "assets/favicon.svg": "assets/images/favicon.svg",
}


def _image_path(value: Any) -> str:
    path = _safe_http_url(value, allow_relative=True)
    return LEGACY_IMAGE_PATHS.get(path, path)


def _color(value: Any, fallback: str) -> str:
    text = str(value or "").strip()
    return text.lower() if HEX_COLOR.fullmatch(text) else fallback.lower()


def default_seo(data: dict[str, Any] | None = None) -> dict[str, Any]:
    page_defaults = {
        "home": {
            "title": {"en": "Hung-Chun Tsui | Mathematics", "zh": "崔鴻竣｜數學"},
            "description": {
                "en": "Academic website of Hung-Chun Tsui, PhD student in mathematics at National Tsing Hua University.",
                "zh": "崔鴻竣的學術個人網站，收錄研究、論文、學術活動與教學經歷。",
            },
        },
        "cv": {
            "title": {"en": "Curriculum Vitae | Hung-Chun Tsui", "zh": "履歷｜崔鴻竣"},
            "description": {"en": "Curriculum vitae of Hung-Chun Tsui.", "zh": "崔鴻竣的學術履歷。"},
        },
        "publications": {
            "title": {"en": "Publications | Hung-Chun Tsui", "zh": "論文｜崔鴻竣"},
            "description": {"en": "Publications and preprints by Hung-Chun Tsui.", "zh": "崔鴻竣的論文與預印本。"},
        },
        "activities": {
            "title": {"en": "Activities | Hung-Chun Tsui", "zh": "學術活動｜崔鴻竣"},
            "description": {"en": "Academic talks, visits, conferences, and workshops of Hung-Chun Tsui.", "zh": "崔鴻竣的學術報告、訪問、會議與工作坊紀錄。"},
        },
        "teaching": {
            "title": {"en": "Teaching | Hung-Chun Tsui", "zh": "教學｜崔鴻竣"},
            "description": {"en": "Teaching experience of Hung-Chun Tsui.", "zh": "崔鴻竣的教學與課程助教經歷。"},
        },
        "contact": {
            "title": {"en": "Contact Form | Hung-Chun Tsui", "zh": "聯絡表單｜崔鴻竣"},
            "description": {
                "en": "Contact Hung-Chun Tsui for academic invitations, research correspondence, or other inquiries.",
                "zh": "透過聯絡表單與崔鴻竣進行學術邀請、研究交流或其他聯繫。",
            },
        },
    }
    if isinstance(data, dict):
        for page in data.get("settings", {}).get("pages", []):
            page_id = str(page.get("id") or "")
            if page_id not in page_defaults or page_id == "home":
                continue
            header = page.get("header") if isinstance(page.get("header"), dict) else {}
            title = header.get("title") if isinstance(header.get("title"), dict) else {}
            intro = header.get("intro") if isinstance(header.get("intro"), dict) else {}
            for lang in ("en", "zh"):
                if title.get(lang):
                    page_defaults[page_id]["title"][lang] = f"{title[lang]} | Hung-Chun Tsui" if lang == "en" else f"{title[lang]}｜崔鴻竣"
                if intro.get(lang):
                    page_defaults[page_id]["description"][lang] = str(intro[lang])
    pages = {}
    for page_id, values in page_defaults.items():
        pages[page_id] = {
            "title": copy.deepcopy(values["title"]),
            "description": copy.deepcopy(values["description"]),
            "og_title": {"en": "", "zh": ""},
            "og_description": {"en": "", "zh": ""},
            "og_image": "",
        }
    return {
        "schema_version": 1,
        "base_url": "https://hctsui.org",
        "site_name": {"en": "Hung-Chun Tsui", "zh": "崔鴻竣"},
        "default_image": "assets/images/photo-1440.webp",
        "pages": pages,
    }



def default_general() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "identity": {
            "brand": {"en": "HC Tsui", "zh": "HC Tsui"},
            "menu_label": {"en": "Menu", "zh": "選單"},
        },
        "cover": {
            "image": "assets/images/photo-960.webp",
            "fallback": "assets/images/photo.jpg",
            "alt": {"en": "Landscape photograph", "zh": "風景照片"},
            "caption": {"en": "Shikanoshima, Fukuoka · September 2025", "zh": "日本福岡志賀島，2025 年 9 月"},
            "object_position": "center center",
            "gallery": [],
        },
        "navigation": {
            "search_enabled": True,
            "search_placeholder": {"en": "Search", "zh": "搜尋"},
            "search_label": {"en": "Search this website", "zh": "搜尋這個網站"},
            "show_contact_shortcut": True,
        },
    }


def normalize_cover_gallery(value: Any) -> list[dict[str, Any]]:
    rows = []
    for source in value if isinstance(value, list) else []:
        if not isinstance(source, dict):
            continue
        position = _text(source.get("object_position"), 40)
        if position not in {"center center", "center top", "center bottom", "left center", "right center"}:
            position = "center center"
        rows.append({
            "image": _image_path(source.get("image")),
            "fallback": _image_path(source.get("fallback")),
            "alt": _pair(source.get("alt"), {"en": "Landscape photograph", "zh": "風景照片"}, 160),
            "caption": _pair(source.get("caption"), {"en": "", "zh": ""}, 240),
            "object_position": position,
        })
    return rows


def normalize_general(value: Any) -> dict[str, Any]:
    defaults = default_general()
    source = value if isinstance(value, dict) else {}
    identity = source.get("identity") if isinstance(source.get("identity"), dict) else {}
    cover = source.get("cover") if isinstance(source.get("cover"), dict) else {}
    navigation = source.get("navigation") if isinstance(source.get("navigation"), dict) else {}
    image = _image_path(cover.get("image")) or defaults["cover"]["image"]
    fallback = _image_path(cover.get("fallback")) or defaults["cover"]["fallback"]
    position = _text(cover.get("object_position") or defaults["cover"]["object_position"], 40)
    if position not in {"center center", "center top", "center bottom", "left center", "right center"}:
        position = defaults["cover"]["object_position"]
    return {
        "schema_version": 1,
        "identity": {
            "brand": _pair(identity.get("brand"), defaults["identity"]["brand"], 80),
            "menu_label": _pair(identity.get("menu_label"), defaults["identity"]["menu_label"], 40),
        },
        "cover": {
            "image": image,
            "fallback": fallback,
            "alt": _pair(cover.get("alt"), defaults["cover"]["alt"], 160),
            "caption": _pair(cover.get("caption"), defaults["cover"]["caption"], 240),
            "object_position": position,
            "gallery": normalize_cover_gallery(cover.get("gallery")),
        },
        "navigation": {
            "search_enabled": bool(navigation.get("search_enabled", defaults["navigation"]["search_enabled"])),
            "search_placeholder": _pair(navigation.get("search_placeholder"), defaults["navigation"]["search_placeholder"], 80),
            "search_label": _pair(navigation.get("search_label"), defaults["navigation"]["search_label"], 120),
            "show_contact_shortcut": bool(navigation.get("show_contact_shortcut", defaults["navigation"]["show_contact_shortcut"])),
        },
    }

def default_footer() -> dict[str, Any]:
    return {
        "schema_version": 2,
        "items": [
            {
                "id": "copyright",
                "text": {"en": "{year} Hung-Chun Tsui", "zh": "{year} Hung-Chun Tsui"},
                "url": "",
                "icon": "copyright",
                "custom_icon": "",
                "alignment": "left",
                "new_tab": False,
            },
            {
                "id": "last-updated",
                "text": {"en": "Last updated: {updated}", "zh": "最後更新：{updated}"},
                "url": "",
                "icon": "none",
                "custom_icon": "",
                "alignment": "right",
                "new_tab": False,
            },
        ],
    }


def default_analytics() -> dict[str, Any]:
    return {
        "schema_version": 3,
        "tracking_mode": "off",
        "cloudflare_token": "",
        "google_measurement_id": "",
    }



def default_contact_form() -> dict[str, Any]:
    return {
        "schema_version": 2,
        "enabled": False,
        "mode": "email_only",
        "web3forms_access_key": "",
        "worker_url": "",
        "turnstile_site_key": "",
        "email_subject": "[hctsui.org] New contact message",
        "title": {"en": "Contact Form", "zh": "聯絡表單"},
        "intro": {
            "en": "For academic invitations or research correspondence, you may use this form.",
            "zh": "如有學術邀請或研究交流，可使用此表單聯絡。",
        },
        "name_label": {"en": "Name", "zh": "姓名"},
        "email_label": {"en": "Email", "zh": "電子郵件"},
        "subject_label": {"en": "Subject", "zh": "主旨"},
        "message_label": {"en": "Message", "zh": "訊息"},
        "submit_label": {"en": "Send message", "zh": "送出訊息"},
        "success_message": {"en": "Thank you. Your message has been sent.", "zh": "謝謝，訊息已送出。"},
        "privacy_note": {"en": "Your message is delivered privately and is not stored in the public website.", "zh": "訊息會私下寄送，不會存入公開網站資料。"},
        "page_design": {
            "eyebrow": {"en": "Contact", "zh": "聯絡"},
            "title": {"en": "Contact", "zh": "聯絡"},
            "description": {
                "en": "Use this form for academic invitations, research correspondence, or other inquiries.",
                "zh": "如有學術邀請、研究交流或其他詢問，可使用此表單聯絡。",
            },
            "show_navigation": True,
            "show_footer": True,
            "colors": {
            "background": "#ffffff",
                "surface": "#ffffff",
            "accent": "#2c4758",
            "text": "#26313d",
            "muted": "#69727a",
            "button": "#2c4758",
                "button_text": "#ffffff",
            },
        },
    }


def normalize_contact_form(value: Any) -> dict[str, Any]:
    defaults = default_contact_form()
    source = value if isinstance(value, dict) else {}
    mode = str(source.get("mode") or defaults["mode"]).strip().lower()
    if mode not in {"email_only", "worker"}:
        mode = defaults["mode"]
    page_source = source.get("page_design") if isinstance(source.get("page_design"), dict) else {}
    page_defaults = defaults["page_design"]
    page_colors = page_source.get("colors") if isinstance(page_source.get("colors"), dict) else {}
    return {
        "schema_version": 2,
        "enabled": bool(source.get("enabled")),
        "mode": mode,
        "web3forms_access_key": _text(source.get("web3forms_access_key"), 80),
        "worker_url": _safe_http_url(source.get("worker_url")),
        "turnstile_site_key": _text(source.get("turnstile_site_key"), 120),
        "email_subject": _text(source.get("email_subject") or defaults["email_subject"], 160),
        "title": _pair(source.get("title"), defaults["title"], 160),
        "intro": _pair(source.get("intro"), defaults["intro"], 500),
        "name_label": _pair(source.get("name_label"), defaults["name_label"], 80),
        "email_label": _pair(source.get("email_label"), defaults["email_label"], 80),
        "subject_label": _pair(source.get("subject_label"), defaults["subject_label"], 80),
        "message_label": _pair(source.get("message_label"), defaults["message_label"], 80),
        "submit_label": _pair(source.get("submit_label"), defaults["submit_label"], 100),
        "success_message": _pair(source.get("success_message"), defaults["success_message"], 300),
        "privacy_note": _pair(source.get("privacy_note"), defaults["privacy_note"], 300),
        "page_design": {
            "eyebrow": _pair(page_source.get("eyebrow"), page_defaults["eyebrow"], 120),
            "title": _pair(page_source.get("title"), page_defaults["title"], 180),
            "description": _pair(page_source.get("description"), page_defaults["description"], 600),
            "show_navigation": page_source.get("show_navigation") is not False,
            "show_footer": page_source.get("show_footer") is not False,
            "colors": {
                key: _color(page_colors.get(key), fallback)
                for key, fallback in page_defaults["colors"].items()
            },
        },
    }

def default_error_page() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "eyebrow": {"en": "Page not found", "zh": "找不到頁面"},
        "title": {"en": "This page does not exist.", "zh": "這個頁面不存在。"},
        "description": {
            "en": "The address may be outdated or mistyped. You can return to the homepage or continue browsing the website.",
            "zh": "網址可能已更新或輸入有誤。你可以返回首頁，或繼續瀏覽網站內容。",
        },
        "home_label": {"en": "Return home", "zh": "返回首頁"},
        "secondary_label": {"en": "View publications", "zh": "查看論文"},
        "secondary_url": {"en": "publications.html", "zh": "zh/publications.html"},
        "show_navigation": True,
        "show_footer": True,
        "auto_redirect": {"enabled": False, "seconds": 8},
        "colors": {
            "background": "#ffffff",
            "surface": "#fafafa",
            "accent": "#151515",
            "text": "#111111",
            "muted": "#454545",
            "button": "#f3f3f1",
            "button_text": "#111111",
        },
    }


def normalize_seo(value: Any, data: dict[str, Any] | None = None) -> dict[str, Any]:
    defaults = default_seo(data)
    source = value if isinstance(value, dict) else {}
    pages_source = source.get("pages") if isinstance(source.get("pages"), dict) else {}
    page_ids = list(dict.fromkeys([*PAGE_IDS, *pages_source.keys()]))
    pages: dict[str, Any] = {}
    for page_id in page_ids:
        fallback = defaults["pages"].get(page_id, {
            "title": {"en": page_id.title(), "zh": page_id},
            "description": {"en": "", "zh": ""},
            "og_title": {"en": "", "zh": ""},
            "og_description": {"en": "", "zh": ""},
            "og_image": "",
        })
        raw = pages_source.get(page_id) if isinstance(pages_source.get(page_id), dict) else {}
        pages[page_id] = {
            "title": _pair(raw.get("title"), fallback["title"], 180),
            "description": _pair(raw.get("description"), fallback["description"], 500),
            "og_title": _pair(raw.get("og_title"), fallback.get("og_title"), 180),
            "og_description": _pair(raw.get("og_description"), fallback.get("og_description"), 500),
            "og_image": _image_path(raw.get("og_image")),
        }
    base_url = _safe_http_url(source.get("base_url")) if "base_url" in source else defaults["base_url"]
    default_image = _image_path(source.get("default_image")) if "default_image" in source else defaults["default_image"]
    return {
        "schema_version": 1,
        "base_url": base_url or defaults["base_url"],
        "site_name": _pair(source.get("site_name"), defaults["site_name"], 120),
        "default_image": default_image or defaults["default_image"],
        "pages": pages,
    }


def _footer_id(value: Any, index: int, used: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", str(value or "").strip().lower()).strip("-") or f"footer-item-{index}"
    candidate = base
    suffix = 2
    while candidate in used:
        candidate = f"{base}-{suffix}"
        suffix += 1
    used.add(candidate)
    return candidate


def normalize_footer(value: Any) -> dict[str, Any]:
    source = value if isinstance(value, dict) else default_footer()
    rows = source.get("items") if isinstance(source.get("items"), list) else default_footer()["items"]
    result = []
    used: set[str] = set()
    for index, raw in enumerate(rows, start=1):
        if not isinstance(raw, dict):
            continue
        alignment = str(raw.get("alignment") or "center")
        icon = str(raw.get("icon") or "none")
        result.append(
            {
                "id": _footer_id(raw.get("id"), index, used),
                "text": _pair(raw.get("text"), {"en": "", "zh": ""}, 300),
                "url": _safe_http_url(raw.get("url"), allow_relative=True, allow_mailto=True),
                "icon": icon if icon in ICONS else "none",
                "custom_icon": _image_path(raw.get("custom_icon")),
                "alignment": alignment if alignment in ALIGNMENTS else "center",
                "new_tab": bool(raw.get("new_tab")),
            }
        )
    return {"schema_version": 2, "items": result}


def normalize_analytics(value: Any) -> dict[str, Any]:
    source = value if isinstance(value, dict) else {}
    mode = str(source.get("tracking_mode") or "").strip().lower()
    if mode not in ANALYTICS_TRACKING_MODES:
        # Backward compatibility: schema v1/v2 stored one enabled provider.
        if not source.get("enabled"):
            mode = "off"
        else:
            provider = str(source.get("provider") or "cloudflare").strip().lower()
            mode = provider if provider in {"cloudflare", "google"} else "cloudflare"
    # Backward compatibility: schema v1 stored Cloudflare's token as ``token``.
    cloudflare_token = source.get("cloudflare_token")
    if cloudflare_token is None:
        cloudflare_token = source.get("token")
    return {
        "schema_version": 3,
        "tracking_mode": mode,
        "cloudflare_token": _text(cloudflare_token, 80),
        "google_measurement_id": _text(source.get("google_measurement_id"), 40).upper(),
    }


def normalize_error_page(value: Any) -> dict[str, Any]:
    defaults = default_error_page()
    source = value if isinstance(value, dict) else {}
    colors_source = source.get("colors") if isinstance(source.get("colors"), dict) else {}
    redirect_source = source.get("auto_redirect") if isinstance(source.get("auto_redirect"), dict) else {}
    secondary_url = source.get("secondary_url") if isinstance(source.get("secondary_url"), dict) else {}
    seconds_raw = redirect_source.get("seconds", defaults["auto_redirect"]["seconds"])
    try:
        seconds = int(seconds_raw)
    except (TypeError, ValueError):
        seconds = defaults["auto_redirect"]["seconds"]
    seconds = min(300, max(1, seconds))
    return {
        "schema_version": 1,
        "eyebrow": _pair(source.get("eyebrow"), defaults["eyebrow"], 120),
        "title": _pair(source.get("title"), defaults["title"], 180),
        "description": _pair(source.get("description"), defaults["description"], 600),
        "home_label": _pair(source.get("home_label"), defaults["home_label"], 100),
        "secondary_label": _pair(source.get("secondary_label"), defaults["secondary_label"], 100),
        "secondary_url": {
            "en": _safe_http_url(secondary_url.get("en"), allow_relative=True) or defaults["secondary_url"]["en"],
            "zh": _safe_http_url(secondary_url.get("zh"), allow_relative=True) or defaults["secondary_url"]["zh"],
        },
        "show_navigation": bool(source.get("show_navigation", defaults["show_navigation"])),
        "show_footer": bool(source.get("show_footer", defaults["show_footer"])),
        "auto_redirect": {
            "enabled": bool(redirect_source.get("enabled")),
            "seconds": seconds,
        },
        "colors": {
            key: _color(colors_source.get(key), fallback)
            for key, fallback in defaults["colors"].items()
        },
    }


def normalized_site_settings(value: Any, data: dict[str, Any] | None = None) -> dict[str, Any]:
    source = value if isinstance(value, dict) else {}
    return {
        "general": normalize_general(source.get("general")),
        "footer": normalize_footer(source.get("footer")),
        "seo": normalize_seo(source.get("seo"), data),
        "analytics": normalize_analytics(source.get("analytics")),
        "contact_form": normalize_contact_form(source.get("contact_form")),
        "error_page": normalize_error_page(source.get("error_page")),
    }


def current_site_settings(data: dict[str, Any]) -> dict[str, Any]:
    settings = data.get("settings") if isinstance(data.get("settings"), dict) else {}
    return normalized_site_settings(
        {
            "general": settings.get("general"),
            "footer": settings.get("footer"),
            "seo": settings.get("seo"),
            "analytics": settings.get("analytics"),
            "contact_form": settings.get("contact_form"),
            "error_page": settings.get("error_page"),
        },
        data,
    )


def validate_site_settings(value: Any, data: dict[str, Any] | None = None) -> None:
    normalized = normalized_site_settings(value, data)
    general = normalized["general"]
    for field in ("image", "fallback"):
        path = general["cover"][field]
        if path and not path.startswith("assets/images/") and not path.startswith(("http://", "https://")):
            raise ValueError(f"Cover {field} must use assets/images/ or a complete web URL.")
    gallery = general["cover"]["gallery"]
    if len(gallery) > 30:
        raise ValueError("Cover gallery supports at most 30 additional photos.")
    seen_images = {general["cover"]["image"]}
    for row in gallery:
        if not row["image"] or row["image"] in seen_images:
            raise ValueError("Each cover gallery image must be nonempty and unique.")
        seen_images.add(row["image"])
        for field in ("image", "fallback"):
            path = row[field]
            if path and not path.startswith(("assets/images/", "http://", "https://")):
                raise ValueError(f"Cover gallery {field} must use assets/images/ or a complete web URL.")
        if not all(row["caption"].get(lang) for lang in ("en", "zh")):
            raise ValueError("Each cover gallery photo needs English and Chinese captions.")
    if not general["identity"]["brand"]["en"] and not general["identity"]["brand"]["zh"]:
        raise ValueError("Navigation brand needs English or Chinese text.")
    seo = normalized["seo"]
    base = urlparse(seo["base_url"])
    if base.scheme not in {"http", "https"} or not base.netloc:
        raise ValueError("SEO base_url must be a complete http or https URL.")
    for page_id, page in seo["pages"].items():
        for lang in ("en", "zh"):
            if not page["title"][lang]:
                raise ValueError(f"SEO title is required for {page_id}/{lang}.")
            if len(page["title"][lang]) > 180:
                raise ValueError(f"SEO title is too long for {page_id}/{lang}.")
            if len(page["description"][lang]) > 500:
                raise ValueError(f"SEO description is too long for {page_id}/{lang}.")
    footer = normalized["footer"]
    if len(footer["items"]) > 30:
        raise ValueError("Footer supports at most 30 items.")
    for item in footer["items"]:
        if not item["text"]["en"] and not item["text"]["zh"]:
            raise ValueError(f"Footer item {item['id']} needs English or Chinese text.")
        if item["icon"] == "other" and not item["custom_icon"]:
            raise ValueError(f"Footer item {item['id']} needs a custom icon path.")
        if item["custom_icon"] and not item["custom_icon"].startswith("assets/images/") and not item["custom_icon"].startswith(("http://", "https://")):
            raise ValueError(f"Footer item {item['id']} custom icon must use assets/images/ or a complete web URL.")
    analytics = normalized["analytics"]
    if analytics["tracking_mode"] in {"cloudflare", "both"}:
        if not CLOUDFLARE_TOKEN.fullmatch(analytics["cloudflare_token"]):
            raise ValueError("Cloudflare Web Analytics token must be 32 hexadecimal characters.")
    if analytics["tracking_mode"] in {"google", "both"}:
        if not GOOGLE_MEASUREMENT_ID.fullmatch(analytics["google_measurement_id"]):
            raise ValueError("Google Analytics measurement ID must look like G-XXXXXXXXXX.")
    contact = normalized["contact_form"]
    if contact["enabled"] and not contact["email_subject"]:
        raise ValueError("A fixed contact-form email subject is required.")
    if contact["enabled"] and contact["mode"] == "email_only":
        if not re.fullmatch(r"[0-9a-fA-F-]{20,80}", contact["web3forms_access_key"]):
            raise ValueError("Contact form is enabled in Web3Forms Email mode, but the Access Key is missing or invalid. Fill the Access Key, switch modes, or disable the contact form.")
    if contact["enabled"] and contact["mode"] == "worker" and not contact["worker_url"]:
        raise ValueError("Contact form is enabled in Cloudflare Worker notification mode, but the Worker URL is missing or invalid. Fill the Worker URL, switch to Web3Forms Email mode, or disable the contact form.")
    for field in ("title", "description"):
        for lang in ("en", "zh"):
            if not contact["page_design"][field][lang]:
                raise ValueError(f"Contact page {field} is required for {lang}.")
    error_page = normalized["error_page"]
    for field in ("title", "description", "home_label"):
        for lang in ("en", "zh"):
            if not error_page[field][lang]:
                raise ValueError(f"404 {field} is required for {lang}.")
    if error_page["auto_redirect"]["enabled"] and not (1 <= error_page["auto_redirect"]["seconds"] <= 300):
        raise ValueError("404 redirect seconds must be between 1 and 300.")


def site_settings_snapshot(value: Any, data: dict[str, Any] | None = None) -> dict[str, Any]:
    return copy.deepcopy(normalized_site_settings(value, data))
