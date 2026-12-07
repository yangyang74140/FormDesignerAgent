"""Static text and bounded editor HTML from CustomText helper metadata."""
from __future__ import annotations

from dataclasses import replace
from html.parser import HTMLParser
import re
from typing import Any, Mapping
from urllib.parse import urlsplit

from ..common import COMMON_PROPERTIES, PropertyRule, enum
from ..validation import reject, validate_schema
from ._shared import helper

COMMON_PROPERTY_NAMES = helper.COMMON_PROPERTY_NAMES
RAW_CREATE_PROPERTY_NAMES = ("label", "name")
CREATION_CATEGORY = "helper"
PROPERTIES = {
    **helper.PROPERTIES,
    "label": replace(COMMON_PROPERTIES["label"], default="文本", has_default=True, description="字段标题非空白且最多50字，reset恢复文本。共享运行时可能读取隐藏defaultValueConfig/formula、functionFormula、monitoredFields/monitoredType，但本组件无对应面板，接口依赖的公式/监控配置按约定暂缓，不新增可写规则"),
    "enableCustomTitle": replace(COMMON_PROPERTIES["enableCustomTitle"], description="真实面板自定义标题开关，关闭保留文字；当前PC文本内绘标题直接读取label，移动端使用resolveFieldTitle消费自定义标题，Grid标题另走单元格路径，不把保存配置说成PC标题已切换"),
    "customTitle": replace(COMMON_PROPERTIES["customTitle"], description="最多50字，依赖最终自定义标题开启；PC文本内绘标题直接读label，移动文本通过resolveFieldTitle读取开启后的自定义标题；Grid标题单元格由公共路径消费"),
    "content": PropertyRule({"type": "string"}, default="文本", has_default=True, aliases=('显示文字',), label="内容", description="普通文本或CustomRichTextSetter产生的受控富文本HTML，不是函数公式或任意JavaScript。保留换行；clear为空串，reset为文本，允许授权unset恢复缺省文本。富文本只允许静态格式、列表、表格、代码文字和安全http/https或mailto链接，拒绝脚本、事件、嵌入媒体、资源URL和未登记属性，不静默剥除用户内容"),
    "textAlign": enum(["left", "center", "right"], default="left", has_default=True, label="文字对齐方式", aliases=("内容对齐", "正文对齐"), options=(("left", "左对齐"), ("center", "居中"), ("right", "右对齐")), description="控制正文，不是字段标题对齐；默认left且不继承表单标题对齐。reset恢复left；授权unset删除局部值后仍回退left；Grid保留面板项"),
}

_TAGS = {"p", "div", "span", "br", "strong", "b", "em", "i", "u", "s", "strike", "del", "sub", "sup", "blockquote", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "table", "thead", "tbody", "tfoot", "tr", "th", "td", "colgroup", "col", "pre", "code", "hr", "a"}
_VOID = {"br", "hr", "col"}
_STYLE_ENUMS = {"text-align": {"left", "center", "right", "justify"}, "font-weight": {"normal", "bold", "400", "500", "600", "700"}, "font-style": {"normal", "italic"}, "text-decoration": {"none", "underline", "line-through"}, "vertical-align": {"baseline", "sub", "super", "top", "middle", "bottom"}}


def _invalid() -> None:
    reject("UNSAFE_RICH_TEXT", "内容包含未支持或不安全的富文本结构，请使用普通文本或受控静态格式，不传脚本、事件、媒体或资源URL。")


def _style(value: str) -> None:
    for part in value.split(";"):
        if not part.strip():
            continue
        if ":" not in part:
            _invalid()
        key, raw = (item.strip().lower() for item in part.split(":", 1))
        if key in _STYLE_ENUMS and raw in _STYLE_ENUMS[key]:
            continue
        if key in {"color", "background-color"}:
            if re.fullmatch(helper.COLOR_PATTERN, raw) or re.fullmatch(r"rgba?\([0-9.,%\s]+\)", raw) or raw in {"transparent", "black", "white", "red", "green", "blue"}:
                continue
        if key in {"font-size", "line-height", "text-indent", "width"} and re.fullmatch(r"(?:0|[0-9]+(?:\.[0-9]+)?(?:px|em|rem|%|pt)?)", raw):
            continue
        if key == "font-family" and re.fullmatch(r"[\w\s,'\"-]+", raw, re.UNICODE):
            continue
        _invalid()


class _StaticHTML(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in _TAGS or len({name for name, _ in attrs}) != len(attrs):
            _invalid()
        for name, value in attrs:
            if value is None:
                _invalid()
            if name == "style":
                _style(value)
            elif name == "href" and tag == "a":
                if any(ord(char) < 33 or ord(char) == 127 for char in value):
                    _invalid()
                try:
                    parsed = urlsplit(value)
                except ValueError:
                    _invalid()
                if parsed.scheme not in {"http", "https", "mailto"} or parsed.scheme in {"http", "https"} and (not parsed.hostname or parsed.username or parsed.password) or parsed.scheme == "mailto" and not parsed.path:
                    _invalid()
            elif name == "target" and tag == "a" and value in {"_blank", "_self"}:
                pass
            elif name == "rel" and tag == "a" and set(value.split()) <= {"noopener", "noreferrer", "nofollow"}:
                pass
            elif name == "title":
                pass
            elif name in {"colspan", "rowspan", "span", "start", "width"} and tag in {"td", "th", "col", "ol"} and re.fullmatch(r"[1-9][0-9]*", value):
                pass
            elif name == "class" and tag == "code" and re.fullmatch(r"language-[a-zA-Z0-9_+-]+", value):
                pass
            else:
                _invalid()
        if tag not in _VOID:
            self.stack.append(tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in _VOID:
            self.stack.pop()

    def handle_endtag(self, tag: str) -> None:
        if tag in _VOID or not self.stack or self.stack.pop() != tag:
            _invalid()

    def handle_comment(self, data: str) -> None:
        _invalid()

    def handle_decl(self, decl: str) -> None:
        _invalid()

    def handle_pi(self, data: str) -> None:
        _invalid()

    def unknown_decl(self, data: str) -> None:
        _invalid()


def canonical_property(prop: str) -> str | None:
    return "textAlign" if prop in {"textAlign", "文字对齐方式", "内容对齐", "正文对齐"} else None


def property_storage(prop: str) -> str | None:
    return "textAlign" if prop == "textAlign" else helper.property_storage(prop)


snapshot = helper.snapshot
simulate = helper.simulate


def clear(node: Mapping[str, Any], prop: str) -> None:
    return None


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    if prop != "content":
        return False
    validate_schema(value, {"type": "string"})
    if re.search(r"<[a-z!/\?]", value, re.I):
        if re.search(r"<[^>]*$", value):
            _invalid()
        parser = _StaticHTML()
        try:
            parser.feed(value)
            parser.close()
        except (ValueError, AssertionError):
            _invalid()
        if parser.stack:
            _invalid()
    return False


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    props = node.get("props", {})
    if prop == "display" and props.get("access", {}).get("visible") is True and props.get("display") is False:
        reject("HELPER_DISPLAY_SHADOWED", "历史props.display=false仍隐藏文本，请先由宿主处理兼容配置；不能宣称显示开关已使文本可见。", True)
