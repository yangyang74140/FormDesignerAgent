"""DatePicker properties, selectable weekdays and format effects."""
from __future__ import annotations

from dataclasses import replace
from typing import Any, Mapping

from ..common import PropertyRule, enum, string
from ..validation import reject, validate_schema
from ._shared import temporal
from ._shared.display_formats import modeled_default, temporal_bound, weekdays
from ._shared.temporal import simulate, snapshot, validate

DATE_FORMATS = (
    ("YYYY", "年"), ("YYYY-MM", "年-月"), ("YYYY-MM-DD", "年-月-日"),
    ("YYYY-MM-DD HH", "年-月-日 时"), ("YYYY-MM-DD HH:mm", "年-月-日 时:分"),
    ("YYYY-MM-DD HH:mm:ss", "年-月-日 时:分:秒"),
)
RELATED_FIELD_COMPONENT = "DatePicker"

PROPERTIES = {
    **temporal.PROPERTIES,
    "placeholder": string(default="年-月-日", has_default=True, reset="年-月-日", has_reset=True, label="占位提示", aliases=("占位符",), description="默认年-月-日；空字符串主动清空；日期格式真正变化时按格式覆盖，包括已有自定义占位"),
    "defaultValue": replace(temporal.PROPERTIES["defaultValue"], default={"mode": "undefined"}, has_default=True, value_format=modeled_default("date", ("systemDate", "系统日期")), label="默认值", aliases=("初始值",), description="模式和值成组：无 undefined、自定义 custom、系统日期 systemDate；custom 为匹配最终日期格式的真实日期字符串；清空/重置删除静态值。公式编辑器依赖接口，当前暂不支持通过 Agent 配置"),
    "format": enum([value for value, _ in DATE_FORMATS], default="YYYY-MM-DD", has_default=True, reset="YYYY-MM-DD", has_reset=True, saved_lock=True, label="日期格式", aliases=("格式",), options=DATE_FORMATS, description="默认年-月-日；保存后锁定。真实变更同步占位提示，年/月粒度清空可选星期；静态默认值和固定边界须匹配最终格式"),
    "disabledDays": PropertyRule(handler_required=True, default=None, has_default=True, reset=None, has_reset=True, value_format=weekdays(), unvalidated_operations=("clear", "reset"), aliases=('允许选择的星期',), label="可选星期", description="限制可选范围下的组合配置 {enabled:布尔,days:唯一0至6字符串数组} 或 null；周一=1、周二=2、周三=3、周四=4、周五=5、周六=6、周日=0；days 表示允许选择，启用时不能为空，年/月格式不支持；null 关闭限制。历史字符串数组只读取，不作为新配置结构"),
    **{prop: replace(temporal.PROPERTIES[prop], default=None, has_default=True, value_format=temporal_bound("date"), description=(
        "限制可选范围下的成组配置；null 停用；启用须 enabled=true。来源为动态值 dynamic、固定值 fixed、字段值 field；"
        "fixedValue 匹配最终日期格式，fieldName 引用当前表单其他唯一顶层同类字段，不依赖远程接口。"
        "动态模式填写时 current 的 dynamicAnchor 为当天 today、当周 currentWeek、当月 currentMonth、下月 nextMonth、当季 currentQuarter、当年 currentYear；"
        "填写前 before／填写后 after 带 offsetValue 整数0–10000和 dynamicUnit 天 day、周 week、月 month、季 quarter、年 year，按1/7/30/90/365天近似偏移。"
        "分支互斥替换，最早不得晚于最晚；同单位偏移或跨零点可静态证明的逆序拒绝，其他周期和当前时钟留给宿主运行时；需真实schema和专用处理器"
    )) for prop in ("minTimeCondition", "maxTimeCondition")},
}


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    if prop == "disabledDays":
        return {"exists": True, "value": None}
    return temporal.clear(node, prop)


def validate_compound(node: dict[str, Any], prop: str, value: Any, original: list[dict[str, Any]], candidate: list[dict[str, Any]]) -> None:
    if prop == "disabledDays" and value is not None:
        if not isinstance(value, dict) or set(value) != {"enabled", "days"} or type(value["enabled"]) is not bool or not isinstance(value["days"], list):
            reject("INVALID_WEEKDAYS", "可选星期必须有 enabled 和 days。")
        if any(day not in [str(i) for i in range(7)] for day in value["days"]) or len(set(value["days"])) != len(value["days"]):
            reject("INVALID_WEEKDAYS", "星期必须是唯一的 0–6 字符串。")
        if value["enabled"] and (not value["days"] or node.get("props", {}).get("format") in ("YYYY", "YYYY-MM")):
            reject("INVALID_WEEKDAYS", "年/月格式不支持可选星期；空数组不能表示禁止全部日期。")
    if prop in {"format", "defaultValue", "minTimeCondition", "maxTimeCondition"}:
        for bound in ("minTimeCondition", "maxTimeCondition"):
            condition = node.get("props", {}).get(bound)
            if not isinstance(condition, dict) or condition.get("enabled") is not True:
                continue
            if condition.get("source") == "dynamic" and condition.get("dynamicMode") in ("before", "after"):
                validate_schema(condition.get("offsetValue"), {"type": "integer", "minimum": 0, "maximum": 10000})
            if prop in {"minTimeCondition", "maxTimeCondition"} and bound != prop:
                temporal.validate_compound(node, bound, condition, original, candidate)
    temporal.validate_compound(node, prop, value, original, candidate)


def _dynamic_offset(value: Any) -> tuple[str, float] | None:
    if not isinstance(value, dict) or value.get("enabled") is not True or value.get("source") != "dynamic":
        return None
    if value.get("dynamicMode") == "current":
        return ("day", 0) if value.get("dynamicAnchor") == "today" else None
    offset = value.get("offsetValue")
    if value.get("dynamicMode") in ("before", "after") and type(offset) in (int, float):
        return (value.get("dynamicUnit"), offset * (-1 if value["dynamicMode"] == "before" else 1))
    return None


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    temporal.validate_candidate(node, prop)
    if prop not in {"format", "defaultValue", "minTimeCondition", "maxTimeCondition"}:
        return
    props = node.get("props", {})
    minimum = _dynamic_offset(props.get("minTimeCondition"))
    maximum = _dynamic_offset(props.get("maxTimeCondition"))
    if minimum and maximum:
        same_unit_reversed = minimum[0] == maximum[0] and minimum[1] > maximum[1]
        across_zero_reversed = minimum[1] > 0 >= maximum[1] or minimum[1] >= 0 > maximum[1]
        if same_unit_reversed or across_zero_reversed:
            reject("INVALID_RANGE", "动态最早时间不能晚于动态最晚时间。")


def effects(node: dict[str, Any], prop: str, value: Any, previous: Any) -> list[str] | None:
    effective_previous = previous if isinstance(previous, str) and previous.strip() else "YYYY-MM-DD"
    if prop == "format" and isinstance(value, str) and value in dict(DATE_FORMATS) and effective_previous != value:
        props = node["props"]
        props["placeholder"] = dict(DATE_FORMATS)[value]
        if value in ("YYYY", "YYYY-MM"):
            props["disabledDays"] = None
        return ["仅真实日期格式变更触发占位提示更新；年/月格式清空可选星期"]
    if prop == "disabledDays":
        return ["days 表示允许选择的星期；null 关闭限制，不用空数组表示全部禁用"]
    return temporal.effects(node, prop, value, previous)


def dependencies(prop: str) -> tuple[str, ...]:
    return ("format",) if prop == "disabledDays" else temporal.dependencies(prop)
