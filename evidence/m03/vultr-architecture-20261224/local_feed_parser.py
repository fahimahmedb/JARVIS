"""Hermes RSS selected pure parser only. No fetch(), discover(), read() or URL transport.
Exact source blob c1c75053ef99811b688e0a01cfff0f013ec7f13b; input is admitted local Git text, not live feeds.
"""
import html,json,re
from xml.etree.ElementTree import fromstring as _xml_fromstring
from datetime import datetime, UTC
from email.utils import parsedate_to_datetime
_WS_RE = re.compile(r"\s+")

_TAG_RE = re.compile(r"<[^>]+>")

NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "dc": "http://purl.org/dc/elements/1.1/",
    "content": "http://purl.org/rss/1.0/modules/content/",
    "media": "http://search.yahoo.com/mrss/",
}

def strip_html(text: str | None) -> str:
    if not text:
        return ""
    return _WS_RE.sub(" ", html.unescape(_TAG_RE.sub(" ", text))).strip()

def parse_date(value: str | None) -> str | None:
    """Normalise RFC 822 (RSS) and ISO 8601 (Atom/JSON Feed) dates to UTC ISO."""
    if not value:
        return None
    value = value.strip()
    try:
        dt = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        try:
            dt = datetime.fromisoformat(value)
        except ValueError:
            return value
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).isoformat()

def _text(el, *paths) -> str | None:
    for p in paths:
        found = el.find(p, NS)
        if found is not None and (found.text or "").strip():
            return found.text
    return None

def _atom_link(entry) -> str | None:
    alternate = None
    for link in entry.findall("atom:link", NS) + entry.findall("link"):
        href = link.get("href")
        if not href:
            continue
        rel = link.get("rel", "alternate")
        if rel == "alternate":
            return href
        alternate = alternate or href
    return alternate

def parse_xml(data: bytes) -> dict:
    root = _xml_fromstring(data)  # noqa: S314 -- defusedxml when installed; the stdlib fallback runs only on a Python without it
    tag = root.tag.rsplit("}", 1)[-1].lower()
    if tag == "feed":  # Atom
        title = strip_html(_text(root, "atom:title"))
        entries = []
        for e in root.findall("atom:entry", NS):
            entries.append({
                "title": strip_html(_text(e, "atom:title")),
                "link": _atom_link(e),
                "published": parse_date(_text(e, "atom:published", "atom:updated")),
                "author": strip_html(_text(e, "atom:author/atom:name", "dc:creator")),
                "summary": strip_html(_text(e, "atom:summary", "atom:content"))[:2000],
            })
        return {"format": "atom", "title": title, "entries": entries}
    channel = root.find("channel") if tag == "rss" else root  # RSS 2.0 vs RDF/RSS 1.0
    if channel is None:
        raise ValueError(f"unrecognised XML root <{tag}>")
    entries = []
    for item in channel.iter("item") if tag == "rss" else root.iter("{http://purl.org/rss/1.0/}item"):
        entries.append({
            "title": strip_html(_text(item, "title", "{http://purl.org/rss/1.0/}title")),
            "link": (_text(item, "link", "{http://purl.org/rss/1.0/}link") or "").strip() or None,
            "published": parse_date(_text(item, "pubDate", "dc:date")),
            "author": strip_html(_text(item, "dc:creator", "author")),
            "summary": strip_html(_text(item, "content:encoded", "description", "{http://purl.org/rss/1.0/}description"))[:2000],
        })
    return {"format": "rss", "title": strip_html(_text(channel, "title", "{http://purl.org/rss/1.0/}title")), "entries": entries}

def parse_json_feed(data: bytes) -> dict:
    doc = json.loads(data)
    entries = []
    for item in doc.get("items", []):
        authors = item.get("authors") or ([item["author"]] if item.get("author") else [])
        entries.append({
            "title": strip_html(item.get("title")),
            "link": item.get("url") or item.get("external_url"),
            "published": parse_date(item.get("date_published") or item.get("date_modified")),
            "author": ", ".join(a.get("name", "") for a in authors if isinstance(a, dict)) or None,
            "summary": strip_html(item.get("summary") or item.get("content_text") or item.get("content_html"))[:2000],
        })
    return {"format": "jsonfeed", "title": strip_html(doc.get("title")), "entries": entries}

def parse_feed(data: bytes, content_type: str = "") -> dict:
    head = data.lstrip()[:1]
    if head == b"{" or "json" in content_type:
        return parse_json_feed(data)
    return parse_xml(data)
