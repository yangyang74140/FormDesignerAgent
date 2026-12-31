"""Radio.Group rules verified against the designer's inline single-choice field."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
import json
import re
from typing import Any, Mapping

from ..common import enum
from ..validation import reject, validate_schema
from ._shared import choice
from ._shared.display_formats import choice_default
from ._shared.choice import dependencies, matches, snapshot, validate_compound
from ._shared.choice_groups import normalize_set, simulate, validate, validate_candidate
from ._shared.choice_value_migration import simulate_transaction

RELATED_FIELD_COMPONENT = "Radio.Group"

COLOR_RULE = (
    "已有单选框Radio.Group选项颜色可开启enableColor；明确给选项配色也应同批开启，不能只写color却保持关闭。"
    "用户明确色值及中文颜色优先，中文基础颜色由Python转成十六进制，例如红色=#FF0000、绿色=#008000、蓝色=#0000FF；不要求用户填写色值或内部标识。"
    "开启时保留已有有效颜色，仅缺色项自动补齐；用户要求重新自动配色时为全部真实选项生成颜色补丁。"
    "自动配色优先完整业务状态：成功/通过/完成为#52C41A，失败/拒绝/不通过/异常为#FF4D4F，待处理/处理中为#FAAD14，"
    "无明确语义按选项原始零基下标循环#1677FF/#52C41A/#FAAD14/#722ED1/#13C2C2/#EB2F96/#FA8C16/#2F54EB，不随机配色。用户给定业务规则优先，不能改选项名称或编码。"
    "配色统一用options的真实primaryKey补丁，再用enableColor=true，Python生成依赖并整批校验；"
    "不使用原始整包更新、不新增或删除选项。只要求关闭时保留原clear/reset/set false语义，不自动补色。"
    "无法明确的颜色修饰词或规则先业务澄清；节点锁、options与enableColor双授权、保存值迁移门禁和最终应用确认不放宽。"
)
_COLOR_NAMES = {
    "红": "#FF0000", "绿": "#008000", "蓝": "#0000FF", "黄": "#FFFF00",
    "橙": "#FFA500", "橘": "#FFA500", "紫": "#800080", "粉": "#FFC0CB",
    "黑": "#000000", "白": "#FFFFFF", "灰": "#808080", "棕": "#A52A2A",
    "褐": "#A52A2A", "青": "#00FFFF", "天蓝": "#87CEEB", "浅蓝": "#ADD8E6",
    "深蓝": "#00008B", "浅绿": "#90EE90", "深绿": "#006400", "深红": "#8B0000",
    "浅灰": "#D3D3D3", "深灰": "#A9A9A9", "金": "#FFD700", "银": "#C0C0C0",
}
_COLOR_PALETTE = ("#1677FF", "#52C41A", "#FAAD14", "#722ED1", "#13C2C2", "#EB2F96", "#FA8C16", "#2F54EB")
_SEMANTIC_COLORS = (
    (frozenset({"失败", "拒绝", "已拒绝", "驳回", "已驳回", "不通过", "未通过", "异常", "错误", "不合格"}), "#FF4D4F"),
    (frozenset({"成功", "通过", "已通过", "完成", "已完成", "合格", "正常", "批准", "已批准", "审批通过", "审核通过"}), "#52C41A"),
    (frozenset({"待处理", "处理中", "待审批", "审批中", "待审核", "审核中", "待办", "进行中", "待完成"}), "#FAAD14"),
)


def _color(value):
    if not isinstance(value, str):
        reject("INVALID_OPTION_COLOR", "选项颜色需要明确的中文颜色或十六进制色值。", True)
    name = value.strip()
    if re.fullmatch(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})", value):
        return value
    key = name[:-1] if name.endswith("色") else name
    if key in _COLOR_NAMES:
        return _COLOR_NAMES[key]
    reject("INVALID_OPTION_COLOR", "无法确定选项颜色，请说明具体颜色，例如红色、蓝色或浅蓝色。", True)


def normalize_requirement_value(prop, value):
    normalized = deepcopy(value)
    if prop == "options" and isinstance(normalized, list):
        for patch in normalized:
            if isinstance(patch, dict) and patch.get("color") is not None:
                patch["color"] = _color(patch["color"])
    return normalized


def prepare_set(node, prop, value, definition):
    return choice.prepare_set(node, prop, normalize_requirement_value(prop, value), definition)


def _automatic_color(label, index):
    for labels, color in _SEMANTIC_COLORS:
        if isinstance(label, str) and label.strip() in labels:
            return color
    return _COLOR_PALETTE[index % len(_COLOR_PALETTE)]


def _complete_colors(node, patches):
    raw, items = choice.read_options(node)
    if not isinstance(raw, dict):
        reject("MISSING_COMPOUND_HANDLER", "历史数组选项的颜色迁移需宿主专用处理器，当前不推测复杂配置。", True)
    validate_schema(patches, {**choice.NUMERIC_PATCH_SCHEMA, "minItems": 0})
    candidate = choice._patch_options(node, patches) if patches else items
    choice._identities(candidate)
    updates = {patch["primaryKey"]: deepcopy(patch) for patch in patches}
    for index, option in enumerate(candidate):
        color = option.get("color")
        if color is None or isinstance(color, str) and not color.strip():
            updates.setdefault(option["primaryKey"], {"primaryKey": option["primaryKey"]})["color"] = _automatic_color(option.get("label", ""), index)
        else:
            normalized = _color(color)
            if normalized != color:
                updates.setdefault(option["primaryKey"], {"primaryKey": option["primaryKey"]})["color"] = normalized
    return [updates[option["primaryKey"]] for option in items if option["primaryKey"] in updates]


def prepare_property_plan(item, node):
    if item["operation"] != "property_changes" or node is None:
        return
    confirmed = {}
    for entry in item.get("confirmed", []):
        prop, value = entry["property"], normalize_requirement_value(entry["property"], entry["value"])
        if prop in confirmed and json.dumps(value, sort_keys=True, allow_nan=False) != json.dumps(confirmed[prop], sort_keys=True, allow_nan=False):
            raise ValueError("同一配置存在冲突的明确值。")
        confirmed[prop] = value
    patches = confirmed.get("options", [])
    if "options" in confirmed and (not isinstance(patches, list) or any(
            not isinstance(patch, dict) or {"primaryKey", "value", "label"} <= patch.keys()
            or set(patch) - choice.NUMERIC_PATCH_SCHEMA["items"]["properties"].keys()
            for patch in patches)):
        return  # Complete option snapshots keep the existing state-to-patch validation path.
    has_colors = isinstance(patches, list) and any(isinstance(patch, dict) and "color" in patch for patch in patches)
    enabled = confirmed.get("enableColor")
    if enabled == "开启":
        enabled = True
    elif enabled == "关闭":
        enabled = False
    if "enableColor" in confirmed:
        validate_schema(enabled, {"type": "boolean"})
    if has_colors and enabled is False:
        raise ValueError("关闭颜色不能同时设置选项颜色。")
    if enabled is not True and not has_colors:
        return
    if "options" in item["properties"] and "options" not in confirmed:
        return  # Unstructured option edits must be generated before filling their missing colors.
    completed = _complete_colors(node, patches)
    if has_colors or completed:
        confirmed["options"] = completed
        item["properties"] = list(dict.fromkeys([*item["properties"], "options"]))
    confirmed["enableColor"] = True
    item["properties"] = list(dict.fromkeys([*item["properties"], "enableColor"]))
    item["confirmed"] = [entry for entry in item.get("confirmed", [])
                         if entry["property"] not in {"options", "enableColor"}]
    item["confirmed"].extend({"property": prop, "value": confirmed[prop]}
                             for prop in ("options", "enableColor") if prop in confirmed)
    item["resolvedPlanProperties"] = list(dict.fromkeys([
        *item.get("resolvedPlanProperties", []), "enableColor",
        *(["options"] if has_colors or completed else [])]))


def prepare_property_fragment(entries, item, group, node):
    if item["operation"] != "property_changes" or node is None:
        return
    changes = [entry for entry in entries if isinstance(entry, dict)
               and entry.get("capability") == "form.property.change" and isinstance(entry.get("slots"), dict)]
    toggles = [entry for entry in changes if entry["slots"].get("property") == "enableColor"]
    patches = [entry for entry in changes if entry["slots"].get("property") == "options"]
    if any(entry["slots"].get("node_id") != item.get("node_id") for entry in toggles + patches):
        return
    if len(toggles) != 1 or len(patches) != 1:
        return
    toggle, options = toggles[0]["slots"], patches[0]["slots"]
    if toggle.get("operation") != "set" or toggle.get("value") is not True or options.get("operation") != "set":
        return
    if "options" not in group or "enableColor" not in group:
        return
    options["value"] = _complete_colors(node, normalize_requirement_value("options", options["value"]))
    if entries.index(patches[0]) > entries.index(toggles[0]):
        entries.remove(patches[0])
        entries.insert(entries.index(toggles[0]), patches[0])


PROPERTIES = {
    "defaultValue": replace(choice.PROPERTIES["defaultValue"], unvalidated_operations=("clear", "reset"), value_format=choice_default(multiple=False), description="自定义选项中的单个真实业务 value；空串表示无默认项，设置时同步 activeKey 并启用该项，clear/reset 删除局部默认值并清空激活项；公式配置按约定暂缓"),
    "options": replace(choice.PROPERTIES["options"], label="自定义选项", aliases=("选项", "选项文字", "选项启用状态")),
    "enableColor": replace(choice.PROPERTIES["enableColor"], description="单选框选项颜色开关；开启保留已有明确颜色，缺色按业务语义及固定调色板生成options补丁后启用；关闭清空颜色；中文颜色先转换为十六进制，仍须双授权、真实身份及最终整批校验"),
    "relatedParentField": choice.PROPERTIES["relatedParentField"],
    "direction": enum(["horizontal", "vertical"], default="horizontal", has_default=True, aliases=('选项排列方式',), label="排列方向", options=(("horizontal", "横向排列"), ("vertical", "纵向排列")), description="仅排列内联单选项，不是卡片样式；PC/移动 Renderer 兼容 radioGroupItemDirection/itemDirection=ver，历史纵向标记遮蔽横向请求时需澄清"),
}


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    return {"exists": False} if prop == "defaultValue" else choice.clear(node, prop)
