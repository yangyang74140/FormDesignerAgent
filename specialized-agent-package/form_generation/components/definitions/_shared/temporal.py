"""Shared date/time defaults, format validation and range behavior."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Mapping

from ...common import PropertyRule, boolean, default_snapshot, simulate_default, validate_default
from ...validation import reject, validate_schema

PROPERTIES = {
    "defaultValue": PropertyRule(default_content_schema={"type": "string", "minLength": 1}, unvalidated_operations=("clear", "reset"), description="模式和值成组：undefined、custom，日期可用 systemDate、时间可用 systemTime；custom 为匹配最终 format 的真实日期或时间字符串；不支持 formula"),
    "allowClear": boolean(default=True, has_default=True, reset=True, has_reset=True, aliases=('清空按钮',), label="清除按钮", description="默认开启；控制控件清除按钮，不清空字段默认值，也不改变编辑权限"),
    "minTimeCondition": PropertyRule(handler_required=True, reset=None, has_reset=True, unvalidated_operations=("clear", "reset"), aliases=('可选时间下限',), label="最早时间", description="限制可选范围；null 关闭，启用须 enabled=true，source 为固定值 fixed、字段值 field、动态值 dynamic；固定值匹配最终格式，字段值引用当前表单其他唯一同类字段，无需远程目录；最早不得晚于最晚；仍需宿主有界 schema 和专用处理器"),
    "maxTimeCondition": PropertyRule(handler_required=True, reset=None, has_reset=True, unvalidated_operations=("clear", "reset"), aliases=('可选时间上限',), label="最晚时间", description="限制可选范围；null 关闭，固定值、当前表单同类字段值或动态值分支必须互斥且完整；时间仅支持填写时 current（today），日期 before/after 使用非负偏移及 day/week/month/quarter/year 单位；仍需宿主有界 schema 和专用处理器"),
}


def effective_format(node: Mapping[str, Any]) -> str:
    value = node.get("props", {}).get("format")
    if isinstance(value, str) and value.strip():
        return value
    return "YYYY-MM-DD" if node["componentName"] == "DatePicker" else "HH:mm:ss"


def validate_date(value: Any, fmt: str) -> None:
    formats = {"YYYY": "%Y", "YYYY-MM": "%Y-%m", "YYYY-MM-DD": "%Y-%m-%d", "YYYY-MM-DD HH": "%Y-%m-%d %H", "YYYY-MM-DD HH:mm": "%Y-%m-%d %H:%M", "YYYY-MM-DD HH:mm:ss": "%Y-%m-%d %H:%M:%S", "HH:mm": "%H:%M", "HH:mm:ss": "%H:%M:%S"}
    if fmt not in formats or not isinstance(value, str):
        reject("INVALID_DATE", "缺少有效日期/时间格式。")
    try:
        parsed = datetime.strptime(value, formats[fmt])
        if parsed.strftime(formats[fmt]) != value:
            reject("INVALID_DATE", "日期/时间格式不匹配。")
    except ValueError:
        reject("INVALID_DATE", "日期/时间值无效。")


def validate_compound(node: dict[str, Any], prop: str, value: Any, original: list[dict[str, Any]], candidate: list[dict[str, Any]]) -> None:
    component = node["componentName"]
    props = node.get("props", {})
    if prop in ("format", "defaultValue"):
        for bound in ("minTimeCondition", "maxTimeCondition"):
            condition = props.get(bound)
            if isinstance(condition, dict) and condition.get("enabled") is True:
                validate_compound(node, bound, condition, original, candidate)
    if prop in ("minTimeCondition", "maxTimeCondition") and value is not None:
        if not isinstance(value, dict) or value.get("enabled") is not True:
            reject("INVALID_TIME_CONDITION", "时间范围必须启用或显式置 null。")
        source = value.get("source")
        common = {"enabled", "source"}
        if source == "fixed":
            if set(value) != common | {"fixedValue"}:
                reject("INVALID_TIME_CONDITION", "固定时间范围不能残留其他 source 分支。")
            validate_date(value["fixedValue"], effective_format(node))
        elif source == "field":
            if set(value) != common | {"fieldName"}:
                reject("INVALID_TIME_CONDITION", "字段时间范围不能残留其他分支。")
            field_name = value["fieldName"]
            if not isinstance(field_name, str) or not field_name.strip():
                reject("INVALID_REFERENCE", "时间范围必须指定真实字段名称。")
            nested_ids = {child.get("id") for parent in candidate for child in parent.get("children", [])}
            matches = [n for n in candidate if n.get("props", {}).get("name") == field_name and n["id"] not in nested_ids]
            if len(matches) != 1 or matches[0]["id"] == node["id"] or matches[0]["componentName"] != component:
                reject("INVALID_REFERENCE", "时间范围必须引用其他真实同类字段。")
        elif source == "dynamic":
            mode = value.get("dynamicMode")
            if mode == "current":
                allowed = common | {"dynamicMode", "dynamicAnchor"}
                anchors = {"today", "currentWeek", "currentMonth", "nextMonth", "currentQuarter", "currentYear"} if component == "DatePicker" else {"today"}
                if set(value) - allowed or value.get("dynamicAnchor", "today" if component == "TimePicker" else None) not in anchors:
                    reject("INVALID_TIME_CONDITION", "动态当前时间分支参数无效。")
            elif component == "DatePicker" and mode in ("before", "after"):
                if set(value) != common | {"dynamicMode", "dynamicUnit", "offsetValue"} or value["dynamicUnit"] not in ("day", "week", "month", "quarter", "year"):
                    reject("INVALID_TIME_CONDITION", "动态日期偏移分支无效。")
                validate_schema(value["offsetValue"], {"type": "number", "minimum": 0})
            else:
                reject("INVALID_TIME_CONDITION", "时间仅支持 current；日期偏移需要完整参数。")
        else:
            reject("INVALID_TIME_CONDITION", "时间范围 source 未注册。")


def snapshot(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    if prop != "defaultValue":
        return None
    props = node.get("props", {})
    state = default_snapshot(props)
    if "defaultValueConfig" not in props and "defaultValue" in props:
        value = props["defaultValue"]
        if value is None or isinstance(value, str) and not value.strip():
            state["value"] = {"mode": "undefined"}
    return state


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    if prop == "defaultValue":
        return {"exists": True, "value": {"mode": "undefined"}}
    if prop in ("minTimeCondition", "maxTimeCondition"):
        return {"exists": True, "value": None}
    return None


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    if prop != "defaultValue":
        return False
    if isinstance(value, dict) and value.get("mode") == "formula":
        reject("UNSUPPORTED_DEFAULT_MODE", "默认值的公式编辑器依赖接口，当前暂不支持通过 Agent 配置。")
    validate_default(value, "string", "systemDate" if node["componentName"] == "DatePicker" else "systemTime")
    if value["mode"] == "custom":
        validate_date(value["value"], effective_format(node))
    return True


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    return simulate_default(node["props"], after.get("value")) if prop == "defaultValue" else None


def effects(node: dict[str, Any], prop: str, value: Any, previous: Any) -> list[str] | None:
    if prop in ("minTimeCondition", "maxTimeCondition"):
        result = ["按 source 替换范围分支并验证同类字段引用及上下界"]
        if isinstance(value, dict) and value.get("dynamicMode") in ("before", "after"):
            result.append("日期 day/week/month/quarter/year 使用 1/7/30/90/365 天近似偏移")
        return result
    return None


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    props = node.get("props", {})
    if prop not in {"defaultValue", "format", "minTimeCondition", "maxTimeCondition"}:
        return
    fixed_bounds = {}
    for bound in ("minTimeCondition", "maxTimeCondition"):
        condition = props.get(bound)
        if isinstance(condition, dict) and condition.get("enabled") is True and condition.get("source") == "fixed":
            validate_date(condition.get("fixedValue"), effective_format(node))
            fixed_bounds[bound] = condition["fixedValue"]
    if fixed_bounds.get("minTimeCondition", "") > fixed_bounds.get("maxTimeCondition", "\uffff"):
        reject("INVALID_RANGE", "最早时间不能晚于最晚时间。")
    default = props.get("defaultValue")
    if snapshot(node, "defaultValue").get("value", {}).get("mode") == "custom":
        validate_date(default, effective_format(node))
        for bound, fixed in fixed_bounds.items():
            if (default < fixed if bound == "minTimeCondition" else default > fixed):
                reject("INVALID_DEFAULT_RANGE", "默认日期或时间超出固定范围。")


def dependencies(prop: str) -> tuple[str, ...]:
    return ("format",) if prop in ("defaultValue", "minTimeCondition", "maxTimeCondition") else ()
