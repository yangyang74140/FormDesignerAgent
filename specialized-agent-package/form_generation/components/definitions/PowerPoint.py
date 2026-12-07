"""PowerPoint static presentation and edits limited to its existing image sources."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from typing import Any, Mapping
from urllib.parse import parse_qs, unquote, urlsplit

from ..common import COMMON_PROPERTIES, PropertyRule, boolean, enum, number
from ..validation import reject, validate_schema
from ._shared import helper

DEFERRED_EXTENSION_ACTIONS = {
    "form.set_formula": "幻灯片隐藏公式配置依赖接口资料，当前暂缓，不能通过通用公式动作增加任意图片来源或公式。",
    "form.upsert_linkage": "幻灯片没有已约定的可写联动协议，图片来源必须经过真实上传或素材库选择接口，不能借通用联动对象绕过。",
}

COMMON_PROPERTY_NAMES = helper.COMMON_PROPERTY_NAMES
TRANSITION_OPTIONS = (("fade", "淡入淡出"), ("slideHorizontal", "左右滑动"), ("slideVertical", "上下滑动"), ("cube3d", "方块"), ("flow3d", "3d流"), ("rotate3d", "3d旋转"), ("multi", "多图展示"))
AUTOPLAY_OPTIONS = (("none", "不轮播"), ("3", "3s"), ("5", "5s"), ("7", "7s"), ("custom", "自定义"))
IMAGE_SCHEMA = {"type": "array", "maxItems": 20, "items": {
    "type": "object", "properties": {"url": {"type": "string", "minLength": 1}, "name": {"type": "string"}},
    "required": ["url"], "additionalProperties": False,
}}
RAW_CREATE_PROPERTY_NAMES = ("label", "name")
CREATION_CATEGORY = "helper"
PROPERTIES = {
    **helper.PROPERTIES,
    "enableCustomTitle": replace(COMMON_PROPERTIES["enableCustomTitle"], description="面板保留的真实开关，关闭保留文字；当前PC/移动内部标题直接读label，不宣称开启会改变幻灯片内部标题；Grid标题格另走公共路径"),
    "customTitle": replace(COMMON_PROPERTIES["customTitle"], description="面板真实自定义标题文字，依赖开关、最多50字；PC/移动幻灯片内部标题不消费此键，保留配置但不宣称内部标题已替换"),
    "imageSource": enum(["system", "local"], default="local", has_default=True, aliases=('图片素材来源',), label="图片来源", options=(("system", "系统素材库"), ("local", "本地素材库")), description="默认本地素材库；静态开关只切换设计器setter与空态，不执行上传/选择、不迁移或清空现有images。与图集编辑同批时，按最终来源校验且显式依赖来源动作"),
    "images": PropertyRule(IMAGE_SCHEMA, default=[], has_default=True, handler_required=True, label="图片添加(最多上传20张)", aliases=("图片添加(最多选择20张)", "图片添加", "幻灯片图片"), description="本地模式label为图片添加(最多上传20张)，系统为图片添加(最多选择20张)，默认[]；新图片需要uploadFile/系统素材库接口，配置按约定暂缓，不能手填URL、素材ID或任意文件对象。set只选择本节点真实已有URL[{url,name?}]：本地支持改名、拖序、删除，系统仅删除并保留顺序和名称；保留全部未知元数据。clear/reset写[]，unset/copy拒绝，不删除远程文件、不回退运行时value"),
    "transitionEffect": enum([value for value, _ in TRANSITION_OPTIONS], default="fade", has_default=True, label="切换动画", aliases=("幻灯片动画",), options=TRANSITION_OPTIONS, description="默认淡入淡出；PC支持全部七种，移动3D效果回退淡入淡出，水平/垂直用Swiper，多图显示当前及后两张，不承诺四种模式完全相同动画"),
    "autoplayMode": enum([value for value, _ in AUTOPLAY_OPTIONS], default="none", has_default=True, aliases=('轮播播放方式',), label="轮播设置", options=AUTOPLAY_OPTIONS, description="默认不轮播；3s/5s/7s/custom为秒数，多图且有效间隔才自动推进；custom使用自定义轮播间隔，切换保留间隔"),
    "customInterval": number(minimum=1, default=2, has_default=True, label="自定义轮播间隔", aliases=("轮播间隔",), description="默认2秒；NumberSetter最小1、无整数精度或额外最大值，有限小数合法；只在最终轮播设置custom时生效，不改图片和运行时值；clear无语义，reset恢复2"),
    "lazyLoad": boolean(default=False, has_default=True, label="图片懒加载", aliases=("懒加载",), description="默认false；PC非多图仅挂载活动图片，多图全挂载；移动滑动以loading=lazy保留相邻图供手势，fade仅活动图，多图全挂载"),
    "uploadQuantityLimit": number(minimum=1, default=20, has_default=True, aliases=('系统素材数量上限',), label="uploadQuantityLimit", description="无直接面板项；系统素材setter隐藏数量配置，接受有限数值>=1，系统列表slice按整数截断且幻灯片Renderer最多20张。本地setter固定20，不消费此键；不静默截断已有图集，最终数量矛盾需明确保留列表"),
    "singleImageUpload": boolean(default=False, has_default=True, label="singleImageUpload", description="模板隐藏布尔配置，两个幻灯片setter和Renderer均不消费；仅知识记录，当前不开放写入"),
    "displayMode": enum(["stretch"], default="stretch", has_default=True, label="displayMode", description="模板固定stretch；PC/移动均不消费，无面板入口，仅知识记录，不据此改变拉伸或允许新样式"),
    "functionFormula": PropertyRule(handler_required=True, label="functionFormula", description="无本组件直接面板项；共享隐藏公式扫描可见，配置需要接口资料，当前暂缓，不把辅助展示组件变成计算输入或新增监控字段"),
}
snapshot = helper.snapshot
property_storage = helper.property_storage


def _deferred(prop: str) -> None:
    if prop == "functionFormula":
        reject("POWERPOINT_CONFIGURATION_DEFERRED", "公式配置依赖接口，当前暂不支持通过Agent配置。")
    if prop in {"singleImageUpload", "displayMode"}:
        reject("POWERPOINT_PROPERTY_IGNORED", "该隐藏模板属性未被幻灯片setter或Renderer消费，当前不开放写入。")


def _url(item: Any) -> str:
    if isinstance(item, str):
        return item
    if isinstance(item, Mapping):
        return next((item[key] for key in ("url", "downloadURL", "imgURL", "thumbUrl", "path") if isinstance(item.get(key), str) and item[key]), "")
    return ""


def _existing(node: Mapping[str, Any]) -> list[Any]:
    raw = node.get("props", {}).get("images")
    if raw is None:
        reject("POWERPOINT_IMAGE_SOURCE_REQUIRED", "缺少真实本节点图集，不能从运行时value猜测来源；可整体清空。", True)
    result = raw if isinstance(raw, list) else [raw]
    urls = [_url(item) for item in result]
    if any(not url.strip() for url in urls) or len(set(urls)) != len(urls):
        reject("POWERPOINT_IMAGE_IDENTITY_REQUIRED", "现有图集需有真实唯一URL，历史缺身份或重复来源仅支持整体清空。", True)
    return result


def _name(item: Any) -> str:
    if isinstance(item, Mapping):
        return next((item[key] for key in ("name", "fileName", "label") if isinstance(item.get(key), str) and item[key]), "")
    return ""


def _selection(node: Mapping[str, Any], value: Any, *, final: bool = True) -> list[Any]:
    validate_schema(value, IMAGE_SCHEMA)
    if not value:
        return []
    existing = _existing(node)
    by_url = {_url(item): item for item in existing}
    wanted = [item["url"] for item in value]
    if len(set(wanted)) != len(wanted):
        reject("INVALID_POWERPOINT_IMAGES", "同一图片不能重复保留。")
    if any(url not in by_url for url in wanted):
        reject("POWERPOINT_CONFIGURATION_DEFERRED", "新幻灯片图片需要上传或素材库接口，不能手填新URL、ID或文件对象。")
    system = node.get("props", {}).get("imageSource") == "system"
    if final and system and (wanted != [_url(item) for item in existing if _url(item) in wanted] or any("name" in selected and selected["name"] != _name(by_url[selected["url"]]) for selected in value)):
        reject("POWERPOINT_SYSTEM_EDIT_UNSUPPORTED", "系统素材setter仅支持删除现有项，不支持改名或重排。")
    result = []
    for selected in value:
        original = deepcopy(by_url[selected["url"]])
        if "name" in selected:
            original = {**(original if isinstance(original, dict) else {"url": original}), "name": selected["name"]}
        result.append(original)
    return result


def normalize_set(node: Mapping[str, Any], prop: str, value: Any) -> Any:
    _deferred(prop)
    if prop == "images":
        _selection(node, value, final=False)
        value = deepcopy(value)
        for selected in value:
            if selected.get("name") == "":
                original = next(item for item in _existing(node) if _url(item) == selected["url"])
                try:
                    parsed = urlsplit(selected["url"])
                    path = parse_qs(parsed.query).get("filePath", [parsed.path])[0]
                except ValueError:
                    path = selected["url"].split("?", 1)[0]
                selected["name"] = _name(original) or unquote(path.rstrip("/").rsplit("/", 1)[-1]) or "image"
    return value


def normalize_copy(prop: str, value: Any) -> Any:
    _deferred(prop)
    if prop == "images":
        reject("POWERPOINT_COPY_UNSUPPORTED", "不能跨节点复制幻灯片图片来源；需真实上传或素材库选择及权限核验。")
    return value


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    _deferred(prop)
    return {"exists": True, "value": []} if prop == "images" else None


def validate_handler(prop: str, definition: Mapping[str, Any]) -> None:
    _deferred(prop)
    if prop == "images":
        schema = definition.get("valueSchema", definition.get("schema"))
        item = schema.get("items") if isinstance(schema, Mapping) else None
        properties = item.get("properties") if isinstance(item, Mapping) else None
        bounded = isinstance(schema, Mapping) and schema.get("type") == "array" and type(schema.get("maxItems")) is int and 0 <= schema["maxItems"] <= 20 and isinstance(item, Mapping) and item.get("type") == "object" and item.get("additionalProperties") is False and isinstance(properties, Mapping) and "url" in properties and not set(properties) - {"url", "name"} and all(isinstance(child, Mapping) and child.get("type") == "string" for child in properties.values()) and isinstance(item.get("required"), list) and "url" in item["required"]
        if definition.get("handlerId") != "power-point-images.v1" or not bounded:
            reject("MISSING_COMPOUND_HANDLER", "幻灯片图集需要power-point-images.v1及有界既有URL/name schema；不能复用轮播图、附件或标量处理器。")


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    _deferred(prop)
    if prop == "images":
        _selection(node, value, final=False)
        return True
    return False


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    _deferred(prop)
    if prop == "images":
        if not after.get("exists"):
            reject("UNSET_UNSUPPORTED", "图集清空需写[]，不能删除后回退到运行时value。")
        node.setdefault("props", {})[prop] = _selection(node, after.get("value"), final=False)
        return ["仅维护本节点已有图集，保留URL和未知元数据，不上传、不删除远程文件、不修改运行时value"]
    if prop in {"imageSource", "autoplayMode", "customInterval", "uploadQuantityLimit"} and not after.get("exists"):
        reject("UNSET_UNSUPPORTED", "幻灯片配置使用明确值或reset，不支持通用删除。")
    return helper.simulate(node, prop, after)


def matches(prop: str, actual: Mapping[str, Any], after: Mapping[str, Any]) -> bool:
    if prop == "images" and actual.get("exists") and after.get("exists"):
        raw, wanted = actual.get("value"), after.get("value")
        items = raw if isinstance(raw, list) else [raw]
        return isinstance(wanted, list) and len(items) == len(wanted) and all(_url(item) == selection.get("url") and ("name" not in selection or _name(item) == selection["name"]) for item, selection in zip(items, wanted))
    return actual == after


def validate_compound(node: dict[str, Any], prop: str, value: Any, original: list[dict[str, Any]], candidate: list[dict[str, Any]]) -> None:
    if prop == "images":
        before = next(item for item in original if item["id"] == node["id"])
        _selection({**before, "props": {**before.get("props", {}), "imageSource": node.get("props", {}).get("imageSource", "local")}}, value)
    if prop == "customInterval" and node.get("props", {}).get("autoplayMode", "none") != "custom":
        reject("PROPERTY_CONDITION_UNMET", "自定义轮播间隔需要最终轮播设置为自定义。", True)


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    props = node.get("props", {})
    if prop in {"autoplayMode", "customInterval"} and props.get("autoplayMode") == "custom":
        validate_schema(props.get("customInterval", 2), PROPERTIES["customInterval"].schema)
    if prop in {"images", "uploadQuantityLimit"}:
        validate_schema(props.get("imageSource", "local"), PROPERTIES["imageSource"].schema)
        images = props.get("images", [])
        count = len(images) if isinstance(images, list) else 1 if images else 0
        if count > 20:
            reject("INVALID_POWERPOINT_IMAGES", "幻灯片最多20张，不静默截断。")
        if props.get("imageSource") == "system":
            limit = props.get("uploadQuantityLimit", 20)
            validate_schema(limit, PROPERTIES["uploadQuantityLimit"].schema)
            if count > int(limit):
                reject("POWERPOINT_IMAGE_LIMIT", "既有系统素材超过最终数量限制，请明确保留哪些图片。", True)


def dependencies(prop: str) -> tuple[str, ...]:
    if prop == "customInterval":
        return ("autoplayMode",)
    return ("imageSource", "uploadQuantityLimit") if prop == "images" else ()
