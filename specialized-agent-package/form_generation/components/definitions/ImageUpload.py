"""ImageUpload configuration from its own metadata, setter and renderers."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
import math
from typing import Any, Mapping

from ..common import COMMON_PROPERTIES, PropertyRule, boolean, enum, number
from ..validation import reject, validate_schema

DEFAULT_SELECTION_SCHEMA = {
    "type": "array",
    "items": {"type": "object", "properties": {"uid": {"type": "string", "minLength": 1}},
              "required": ["uid"], "additionalProperties": False},
}
RAW_CREATE_PROPERTY_NAMES = ("label", "name", "required")
PROPERTIES = {
    "relatedField": replace(COMMON_PROPERTIES["relatedField"], description="选择关联表单字段需要接口提供真实来源及图片值映射，当前按约定暂缓，图片模块明确拒绝配置；不影响普通静态属性"),
    "uploadType": enum(["click", "card", "drag"], default="click", has_default=True, aliases=('图片上传方式',), label="上传类型", options=(("click", "点击"), ("card", "卡片"), ("drag", "拖拽")), description="默认点击；PC三种上传入口，查看保留卡片或列表；移动均适配为图片网格及拍照/相册菜单，历史button/dragger只作渲染兼容，不作为新配置枚举"),
    "singleImageUpload": boolean(default=False, has_default=True, label="单图片上传", aliases=("单图上传",), description="默认false；true隐藏数量限制、上传最大1张，后续值为单个对象，清空null；false提交数组。切换只改变配置，保留数量与既有默认/运行时图片，不迁移文件，无源码保存锁"),
    "uploadQuantityLimit": number(minimum=1, default=5, has_default=True, label="上传数量限制", aliases=("图片数量限制",), description="默认5，面板min=1且未声明整数精度或最大值；有限数值>=1，运行时slice截断，单图片时隐藏并忽略但保留；不能把0当作不限，不删除既有图片"),
    "hideImageTitle": boolean(default=False, has_default=True, aliases=('图片标题显隐',), label="隐藏图片标题", description="默认false；隐藏上传图片文件名及大小，不隐藏字段标题，与隐藏标题hideTitle不同；PC编辑/查看与移动端均消费"),
    "uploadDirectory": PropertyRule(handler_required=True, label="上传目录", description="必选上传目录由getMoveTreeList接口提供真实目录ID，当前按约定暂缓；不接受手填ID或目录对象。缺目录阻止上传，不阻止静态入口、单图、数量、标题和既有默认图删除"),
    "enableDefaultValue": boolean(default=False, has_default=True, handler_required=True, label="默认图片", aliases=("启用默认图片",), description="默认false；只启停已有默认图，关闭/clear/reset原子写false并清空defaultValue=[]，开启保留图集不上传。Renderer仅value===undefined且开关true且列表非空时回填；显式[]/null不回填。共享runtime仍收集显式defaultValue，保存时关闭或空列表会删除默认值"),
    "defaultValue": PropertyRule(DEFAULT_SELECTION_SCHEMA, default=[], has_default=True, handler_required=True, label="默认图片列表（默认图片）", aliases=("默认值", "默认图片列表"), description="原面板label同为默认图片且title为空，按父级消歧为默认图片列表（默认图片）；默认[]。set仅提交已有真实uid的保留列表[{uid}]，只允许删除且保持原顺序，保留图片URL及全部元数据；clear/reset清空列表并保留开关。新增/选择上传需目录及uploadFileToDirectory接口，按约定暂缓；不允许手填URL/ID、改名、重排或跨节点复制"),
}


def canonical_property(prop: str) -> str | None:
    return "enableDefaultValue" if prop == "默认图片" else None


def _deferred(prop: str) -> None:
    if prop in {"relatedField", "uploadDirectory"}:
        reject("IMAGE_CONFIGURATION_DEFERRED", f"{PROPERTIES[prop].label}配置依赖接口，当前暂不支持通过 Agent 配置。")


def _select_existing(node: Mapping[str, Any], value: Any) -> list[dict[str, Any]]:
    validate_schema(value, DEFAULT_SELECTION_SCHEMA)
    if not value:
        return []
    original = node.get("props", {}).get("defaultValue")
    if not isinstance(original, list) or any(not isinstance(item, dict) or not isinstance(item.get("uid"), str) or not item["uid"] for item in original):
        reject("IMAGE_IDENTITY_REQUIRED", "删除默认图片需要含真实唯一uid的原始图集；历史字符串或缺身份图集只能整体清空。", True)
    ids = [item["uid"] for item in original]
    wanted = [item["uid"] for item in value]
    if len(ids) != len(set(ids)) or len(wanted) != len(set(wanted)):
        reject("INVALID_IMAGE_IDENTITY", "默认图片uid必须唯一，不能重复保留同一图片。")
    if any(uid not in ids for uid in wanted):
        reject("IMAGE_CONFIGURATION_DEFERRED", "新增默认图片依赖上传接口，不能手填URL、ID或伪造图片uid。")
    if wanted != [uid for uid in ids if uid in wanted]:
        reject("IMAGE_ORDER_UNSUPPORTED", "默认图片setter仅支持删除，当前不支持重排默认图片。")
    return [deepcopy(item) for item in original if item["uid"] in wanted]


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    _deferred(prop)
    return {"exists": True, "value": []} if prop == "defaultValue" else None


def normalize_set(node: Mapping[str, Any], prop: str, value: Any) -> Any:
    _deferred(prop)
    if prop == "defaultValue":
        _select_existing(node, value)
    return value


def normalize_copy(prop: str, value: Any) -> Any:
    _deferred(prop)
    if prop == "defaultValue":
        reject("IMAGE_COPY_UNSUPPORTED", "默认图片身份属于原图集，当前不支持跨节点复制或新增图片。")
    return value


def validate_handler(prop: str, definition: Mapping[str, Any]) -> None:
    _deferred(prop)
    if prop in {"enableDefaultValue", "defaultValue"}:
        handler = definition.get("handlerId", "")
        prefix = "image-upload-default-list" if prop == "defaultValue" else "image-upload-default-toggle"
        if not isinstance(handler, str) or not handler.startswith(prefix):
            reject("MISSING_COMPOUND_HANDLER", "默认图片需要对应的图片上传列表或开关原子处理器，不能混用两者或使用附件、轮播、标量或选项处理器。")
        schema = definition.get("valueSchema", definition.get("schema"))
        if not isinstance(schema, Mapping) or schema.get("type") != ("array" if prop == "defaultValue" else "boolean"):
            reject("MISSING_COMPOUND_HANDLER", "默认图片处理器必须声明对应布尔或有界身份列表schema。")
        if prop == "defaultValue":
            item = schema.get("items")
            if not isinstance(item, Mapping) or item.get("type") != "object" or item.get("additionalProperties") is not False or not isinstance(item.get("properties"), Mapping) or set(item["properties"]) != {"uid"} or not isinstance(item.get("required"), list) or "uid" not in item["required"]:
                reject("MISSING_COMPOUND_HANDLER", "默认图片列表schema必须限定真实uid，不允许任意文件对象。")


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    _deferred(prop)
    if prop == "defaultValue":
        _select_existing(node, value)
        return True
    return False


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    _deferred(prop)
    props = node.setdefault("props", {})
    if prop == "enableDefaultValue":
        if not after.get("exists") or type(after.get("value")) is not bool:
            reject("INVALID_VALUE", "默认图片开关必须为布尔值，不能删除开关键。")
        props[prop] = after["value"]
        if not after["value"]:
            props["defaultValue"] = []
            return ["原子关闭默认图片并清空默认图片列表；不删除远程文件或运行时图片"]
        return ["启用已有默认图片，保留图集；不调用上传接口"]
    if prop == "defaultValue":
        if not after.get("exists"):
            reject("UNSET_UNSUPPORTED", "默认图片列表使用专用清空，不能通用删除。")
        props[prop] = _select_existing(node, after.get("value"))
        return ["仅删除未保留的默认图片配置，保留顺序、URL、元数据和默认图片开关；不删除远程文件"]
    return None


def matches(prop: str, actual: Mapping[str, Any], after: Mapping[str, Any]) -> bool:
    if prop == "defaultValue" and actual.get("exists") and after.get("exists"):
        raw, wanted = actual.get("value"), after.get("value")
        if raw == wanted == []:
            return True
        return isinstance(raw, list) and isinstance(wanted, list) and all(isinstance(item, dict) and "uid" in item for item in raw + wanted) and [item["uid"] for item in raw] == [item["uid"] for item in wanted]
    return actual == after


def dependencies(prop: str) -> tuple[str, ...]:
    if prop == "defaultValue":
        return ("singleImageUpload", "uploadQuantityLimit")
    return ("defaultValue",) if prop == "enableDefaultValue" else ()


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    props = node.get("props", {})
    if prop in {"enableDefaultValue", "defaultValue"} and props.get("defaultValueConfig") in ("formula", "undefined"):
        reject("IMAGE_DEFAULT_SHADOWED", "历史默认值模式会覆盖默认图片配置，需先由宿主处理，不能宣称本次默认图片已生效。", True)
    if prop == "defaultValue" and props.get("defaultValue"):
        limit = 1.0 if props.get("singleImageUpload") is True else props.get("uploadQuantityLimit")
        try:
            limit = float(limit) if type(limit) in (int, float, str) else None
        except ValueError:
            limit = None
        if limit is not None and math.isfinite(limit) and limit > 0 and len(props["defaultValue"]) > math.floor(limit):
            reject("IMAGE_DEFAULT_LIMIT", "保留默认图片不能超过最终单图或数量限制，请明确保留哪些图片；不能静默截断。", True)
