"""Validate (never rewrite) the shared static RichText HTML subset."""
from __future__ import annotations

import re
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urlsplit

from ...validation import reject

TAGS = frozenset("p div span h1 h2 h3 h4 h5 h6 strong em b i u s strike ul ol li table thead tbody tfoot tr th td caption colgroup col blockquote pre code br hr a img sub sup".split())
VOID = frozenset({"br", "hr", "img", "col"})
ATTRIBUTES = {
    "a": {"href", "target", "rel"}, "img": {"src", "alt", "width", "height"},
    "td": {"colspan", "rowspan"}, "th": {"colspan", "rowspan"},
    "ol": {"start"}, "col": {"span", "width"},
}
ATTRIBUTE = re.compile(r'''\s+([A-Za-z][A-Za-z0-9-]*)\s*=\s*(?:"([^"]*)"|'([^']*)')''')
LENGTH = r"(?:0|[0-9]+(?:\.[0-9]+)?(?:px|pt|em|rem|%))"
COLOR_NAMES = frozenset("black white red green blue gray grey yellow orange purple transparent currentcolor".split())


def invalid() -> None:
    reject("RICHTEXT_UNSAFE_HTML", "富文本默认值包含不支持或不安全的HTML、属性、链接或样式；整批拒绝且不改写原值。")


def color(value: str) -> bool:
    if value in COLOR_NAMES or re.fullmatch(r"#(?:[0-9a-f]{3}|[0-9a-f]{4}|[0-9a-f]{6}|[0-9a-f]{8})", value):
        return True
    match = re.fullmatch(r"(rgb|rgba)\(\s*([0-9]+)\s*,\s*([0-9]+)\s*,\s*([0-9]+)(?:\s*,\s*(0(?:\.[0-9]+)?|1(?:\.0+)?|\.[0-9]+))?\s*\)", value)
    return bool(match and all(int(match[i]) <= 255 for i in (2, 3, 4)) and (match[1] == "rgba") == (match[5] is not None))


def style(value: str) -> None:
    if any(c in value for c in "\\@&<>\"\x7f") or "/*" in value or "*/" in value:
        invalid()
    seen = set()
    for declaration in value.split(";"):
        if not declaration.strip():
            continue
        if declaration.count(":") != 1:
            invalid()
        key, val = (part.strip().lower() for part in declaration.split(":"))
        if key in seen:
            invalid()
        seen.add(key)
        valid = False
        if key in {"color", "background-color"}:
            valid = color(val)
        elif key == "text-align":
            valid = val in {"left", "right", "center", "justify"}
        elif key == "font-weight":
            valid = val in {"normal", "bold", *map(str, range(100, 1000, 100))}
        elif key == "font-style":
            valid = val in {"normal", "italic", "oblique"}
        elif key == "text-decoration":
            words = val.split()
            valid = val == "none" or bool(words) and len(set(words)) == len(words) and set(words) <= {"underline", "line-through", "overline"}
        elif key == "font-family":
            families = {"arial", "verdana", "helvetica", "tahoma", "georgia", "times new roman", "courier new", "simsun", "simhei", "microsoft yahei", "sans-serif", "serif", "monospace"}
            valid = all(part.strip().strip("'") in families for part in val.split(","))
        elif key in {"font-size", "width", "height"}:
            valid = bool(re.fullmatch(LENGTH, val)) or key in {"width", "height"} and val == "auto"
        elif key == "line-height":
            valid = val == "normal" or bool(re.fullmatch(r"[0-9]+(?:\.[0-9]+)?|" + LENGTH, val))
        elif key == "vertical-align":
            valid = val in {"baseline", "sub", "super", "top", "middle", "bottom"}
        elif key == "white-space":
            valid = val in {"normal", "pre", "pre-wrap", "pre-line"}
        elif key in {"margin", "padding", "margin-top", "margin-right", "margin-bottom", "margin-left", "padding-top", "padding-right", "padding-bottom", "padding-left", "border-spacing"}:
            parts = val.split()
            maximum = 4 if key in {"margin", "padding"} else 2 if key == "border-spacing" else 1
            valid = 1 <= len(parts) <= maximum and all(re.fullmatch(LENGTH, part) for part in parts)
        elif key == "border-collapse":
            valid = val in {"collapse", "separate"}
        elif key == "border":
            parts = val.split()
            valid = len(parts) == 3 and bool(re.fullmatch(LENGTH, parts[0])) and parts[1] in {"solid", "dashed", "dotted", "double", "none"} and color(parts[2])
        if not valid:
            invalid()


def url(value: str, image: bool) -> None:
    if not value or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in value) or any(c in value for c in "\\<>&\"'"):
        invalid()
    if re.search(r"%(?:0[0-9a-f]|1[0-9a-f]|7f|25|2f|3a|5c)", value, re.I):
        invalid()
    try:
        parsed = urlsplit(value)
        scheme = parsed.scheme.lower()
        if scheme in {"http", "https"}:
            if not parsed.hostname or parsed.username is not None or parsed.password is not None or not re.match(r"https?://", value, re.I):
                invalid()
            parsed.port
        elif image or scheme not in {"mailto", "tel"} or not parsed.path or parsed.netloc:
            invalid()
    except ValueError:
        invalid()


class _StaticHTML(HTMLParser):
    def __init__(self, source: str) -> None:
        super().__init__(convert_charrefs=False)
        self.stack: list[str] = []
        self.lines = source.split("\n")
        self.source = source

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in TAGS:
            invalid()
        raw = self.get_starttag_text()
        start = re.match(r"<[A-Za-z][A-Za-z0-9]*", raw)
        if not start:
            invalid()
        position = start.end()
        seen = set()
        while raw[position:].strip() not in {">", "/>"}:
            match = ATTRIBUTE.match(raw, position)
            if not match:
                invalid()
            name = match[1].lower()
            value = unescape(match[2] if match[2] is not None else match[3])
            if name in seen or name not in {"style", "title"} | ATTRIBUTES.get(tag, set()):
                invalid()
            seen.add(name)
            if any(ord(c) < 32 and c not in "\t\r\n" or ord(c) == 127 for c in value):
                invalid()
            if name == "style":
                style(value)
            elif name in {"href", "src"}:
                url(value, name == "src")
            elif name == "target" and value not in {"_blank", "_self"}:
                invalid()
            elif name == "rel" and (not value.split() or not set(value.split()) <= {"noopener", "noreferrer", "nofollow"}):
                invalid()
            elif name in {"width", "height", "colspan", "rowspan", "span"} and not re.fullmatch(r"[1-9][0-9]{0,3}", value):
                invalid()
            elif name == "start" and not re.fullmatch(r"-?[0-9]{1,6}", value):
                invalid()
            position = match.end()
        if raw[position:].strip() == "/>" and tag not in VOID:
            invalid()
        if tag not in VOID:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        line, column = self.getpos()
        offset = sum(len(part) + 1 for part in self.lines[:line - 1]) + column
        if not re.match(r"</" + re.escape(tag) + r"\s*>", self.source[offset:], re.I):
            invalid()
        if not self.stack or self.stack.pop() != tag:
            invalid()

    def handle_data(self, data):
        if "<" in data or any(ord(c) < 32 and c not in "\t\r\n" or ord(c) == 127 for c in data):
            invalid()

    def handle_comment(self, data):
        invalid()

    def handle_decl(self, decl):
        invalid()

    def unknown_decl(self, data):
        invalid()

    def handle_pi(self, data):
        invalid()


def validate_static_html(value: str) -> None:
    if "\x00" in value or any(ord(c) < 32 and c not in "\t\r\n" or ord(c) == 127 for c in value):
        invalid()
    parser = _StaticHTML(value)
    try:
        parser.feed(value)
        parser.close()
    except (ValueError, AssertionError, RecursionError):
        invalid()
    if parser.stack:
        invalid()
