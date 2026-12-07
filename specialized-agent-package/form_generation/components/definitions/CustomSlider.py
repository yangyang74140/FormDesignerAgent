"""Local carousel configuration and identity-preserving edits of existing images."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from typing import Any, Mapping
from urllib.parse import parse_qs, unquote, urlsplit

from ..common import COMMON_PROPERTIES, PropertyRule, enum, number
from ..validation import reject, validate_schema
from ._shared import helper

COMMON_PROPERTY_NAMES = helper.COMMON_PROPERTY_NAMES
IMAGE_SELECTION_SCHEMA = {
    "type": "array", "maxItems": 20,
    "items": {"type": "object", "properties": {
        "url": {"type": "string", "minLength": 1}, "name": {"type": "string"},
    }, "required": ["url"], "additionalProperties": False},
}
RAW_CREATE_PROPERTY_NAMES = ("label", "name")
CREATION_CATEGORY = "helper"
PROPERTIES = {
    **helper.PROPERTIES,
    "enableCustomTitle": replace(COMMON_PROPERTIES["enableCustomTitle"], description="面板真实存在的自定义标题开关，关闭保留文字；当前PC和移动轮播内部标题仍直接读取label，不能宣称开启后内部标题已切换"),
    "customTitle": replace(COMMON_PROPERTIES["customTitle"], description="面板自定义标题文字，最多50字且依赖开关；当前轮播Renderer直接读取label，此配置保留但内部标题不消费，Grid标题单元格另由公共标题路径处理"),
    "speed": number(minimum=0.1, default=3, has_default=True, label="切换速度", aliases=("轮播速度",), description="默认3秒，面板min=0.1且无额外最大值或整数精度；有限数字>=0.1。PC同时用作自动播放间隔和切换动画时长，移动水平/垂直仅控制间隔，淡入淡出同时控制动画时长；只在多图时自动播放，无上传服务前提"),
    "effect": enum(["horizontal", "vertical", "fade"], default="horizontal", has_default=True, aliases=('轮播切换效果',), label="轮播效果", options=(("horizontal", "水平滑动"), ("vertical", "垂直滚动"), ("fade", "淡入淡出")), description="默认水平滑动；PC有箭头和指示点，移动水平/垂直用Swiper手势、淡入淡出用透明度叠层，配置不上传图片"),
    "images": PropertyRule(IMAGE_SELECTION_SCHEMA, default=[], has_default=True, handler_required=True, label="图片添加(最多上传20张)", aliases=("轮播图片", "图片列表", "图片添加"), description="默认[]；图集来自props.images，null/undefined才回退运行时value，最多20张。set为完整保留/排序列表[{url,name?}]，url必须引用本节点真实已有图片，name可改名（空串按setter回退文件名）；原setter支持改名、拖序和删除，无静态链接输入，新增选择需uploadFile接口，按约定暂缓。清空/reset写[]；保留已有URL、未知元数据，不写运行时value、不删除远程文件、不允许新URL/ID或跨节点复制"),
}
snapshot = helper.snapshot
property_storage = helper.property_storage


def _url(item: Any) -> str:
    if isinstance(item, str):
        return item
    if isinstance(item, Mapping):
        for key in ("url", "downloadURL", "imgURL", "thumbUrl", "path"):
            if item.get(key):
                value = item[key]
                return value if isinstance(value, str) else ""
    return ""


def _existing(node: Mapping[str, Any]) -> list[Any]:
    raw = node.get("props", {}).get("images")
    if raw is None:
        reject("CAROUSEL_IMAGE_SOURCE_REQUIRED", "当前未存储轮播图集，不能从运行时value猜测图片来源；可整体清空。", True)
    items = raw if isinstance(raw, list) else [raw]
    urls = [_url(item) for item in items]
    if any(not url.strip() for url in urls) or len(urls) != len(set(urls)):
        reject("CAROUSEL_IMAGE_IDENTITY_REQUIRED", "现有轮播图片必须有真实唯一URL才能改名、删除或排序；无效或重名来源可整体清空。", True)
    return items


def _selection(node: Mapping[str, Any], value: Any) -> list[Any]:
    validate_schema(value, IMAGE_SELECTION_SCHEMA)
    if not value:
        return []
    items = _existing(node)
    by_url = {_url(item): item for item in items}
    urls = [item["url"] for item in value]
    if len(urls) != len(set(urls)):
        reject("INVALID_CAROUSEL_IMAGES", "同一轮播图片不能重复保留。")
    if any(url not in by_url for url in urls):
        reject("CAROUSEL_CONFIGURATION_DEFERRED", "新增轮播图片依赖上传接口，不能手填新URL、ID或伪造图片对象。")
    result = []
    for selected in value:
        original = by_url[selected["url"]]
        item = deepcopy(original)
        if "name" in selected:
            item = {**(item if isinstance(item, dict) else {"url": original}), "name": selected["name"]}
        result.append(item)
    return result


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    return {"exists": True, "value": []} if prop == "images" else None


def normalize_set(node: Mapping[str, Any], prop: str, value: Any) -> Any:
    if prop == "images":
        _selection(node, value)
        if value:
            originals = {_url(item): item for item in _existing(node)}
            value = deepcopy(value)
            for selected in value:
                if selected.get("name") == "":
                    original = originals[selected["url"]]
                    record = original if isinstance(original, dict) else {}
                    try:
                        parsed = urlsplit(selected["url"])
                        source = parse_qs(parsed.query).get("filePath", [parsed.path])[0]
                    except ValueError:
                        source = selected["url"].split("?", 1)[0]
                    fallback = unquote(source.rstrip("/").rsplit("/", 1)[-1]) or "image"
                    selected["name"] = record.get("fileName") or record.get("name") or record.get("label") or fallback
    return value


def normalize_copy(prop: str, value: Any) -> Any:
    if prop == "images":
        reject("CAROUSEL_COPY_UNSUPPORTED", "轮播图片仅编辑本节点真实已有图集，跨节点复制需另行核验图片来源与权限。")
    return value


def validate_handler(prop: str, definition: Mapping[str, Any]) -> None:
    if prop == "images":
        handler = definition.get("handlerId", "")
        if not isinstance(handler, str) or not handler.startswith("custom-slider-images"):
            reject("MISSING_COMPOUND_HANDLER", "轮播图集需要专用身份保留处理器，不能复用附件、图片上传、标量或选项处理器。")
        schema = definition.get("valueSchema", definition.get("schema"))
        item = schema.get("items") if isinstance(schema, Mapping) else None
        if not isinstance(schema, Mapping) or schema.get("type") != "array" or not isinstance(item, Mapping) or item.get("type") != "object" or item.get("additionalProperties") is not False or not isinstance(item.get("properties"), Mapping) or set(item["properties"]) - {"url", "name"} or "url" not in item["properties"] or not isinstance(item.get("required"), list) or "url" not in item["required"]:
            reject("MISSING_COMPOUND_HANDLER", "轮播图集schema必须限定已有URL和可选名称，不能是任意图片对象。")


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    if prop == "images":
        _selection(node, value)
        return True
    return False


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    if prop == "images":
        if not after.get("exists"):
            reject("UNSET_UNSUPPORTED", "轮播图片清空需写空列表，不能删除后意外回退运行时value。")
        node.setdefault("props", {})[prop] = _selection(node, after.get("value"))
        return ["按真实已有图片URL保留、改名、排序或删除配置，保留全部未知元数据；不上传图片或删除远程文件"]
    return helper.simulate(node, prop, after)


def matches(prop: str, actual: Mapping[str, Any], after: Mapping[str, Any]) -> bool:
    if prop == "images" and actual.get("exists") and after.get("exists"):
        raw, selected = actual.get("value"), after.get("value")
        if raw == selected == []:
            return True
        items = raw if isinstance(raw, list) else [raw]
        return isinstance(selected, list) and len(items) == len(selected) and all(
            isinstance(selection, dict) and _url(item) == selection.get("url")
            and ("name" not in selection or isinstance(item, dict) and item.get("name") == selection["name"])
            for item, selection in zip(items, selected)
        )
    return actual == after


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    if prop == "images" and len(_existing(node)) > 20:
        reject("INVALID_CAROUSEL_IMAGES", "轮播图集最多20张。")
