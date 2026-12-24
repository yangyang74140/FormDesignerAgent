"""RangePicker rules verified against the date-range metadata, setters and renderers."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from typing import Any, Mapping

from ..common import PropertyRule, enum
from ..validation import reject, validate_schema
from ._shared import temporal

DATE_FORMATS = (
    ("YYYY", "年"), ("YYYY-MM", "年-月"), ("YYYY-MM-DD", "年-月-日"),
    ("YYYY-MM-DD HH", "年-月-日 时"), ("YYYY-MM-DD HH:mm", "年-月-日 时:分"),
    ("YYYY-MM-DD HH:mm:ss", "年-月-日 时:分:秒"),
)
_TEMPORAL_PROPERTIES = frozenset({"dateFormat", "defaultValue", "disabledDays", "minTimeCondition", "maxTimeCondition"})

RAW_CREATE_PROPERTY_NAMES = ("label", "name", "required")
PROPERTIES = {
    "dateFormat": enum([value for value, _ in DATE_FORMATS], default="YYYY-MM-DD", has_default=True,
        reset="YYYY-MM-DD", has_reset=True, saved_lock=True, handler_required=True,
        label="日期格式", aliases=("格式",), options=DATE_FORMATS,
        description="默认年-月-日；实际存储键为 dateFormat，不是 format。已保存或保存状态不明确时禁止修改。年/月格式清空可选星期，不新增或改写占位提示；默认区间与固定边界按最终格式复验，需宿主专用原子处理器"),
    "allowClear": temporal.PROPERTIES["allowClear"],
    "defaultValue": PropertyRule(default_content_schema={"type": "array", "minItems": 2, "maxItems": 2,
        "items": {"type": "string", "minLength": 1}}, handler_required=True, default={"mode": "undefined"}, has_default=True,
        reset={"mode": "undefined"}, has_reset=True, unvalidated_operations=("clear", "reset"),
        label="默认值", aliases=("初始值",),
        description="无 undefined、自定义 custom、系统日期 systemDate；自定义 value 是严格匹配最终日期格式、开始不晚于结束的两个日期字符串数组。同一动作原子更新 defaultValueConfig 与 defaultValue；无/系统日期删除静态值。系统日期由运行时播种 [今天,今天]。公式编辑器依赖接口，当前暂不支持通过 Agent 配置；不接受 start/end 对象或独立起止叶子"),
    "disabledDays": PropertyRule(handler_required=True, default=None, has_default=True, reset=None, has_reset=True,
        unvalidated_operations=("clear", "reset"), aliases=('允许选择的星期',), label="可选星期",
        description="限制可选范围：null 关闭，或 {enabled:布尔,days:唯一0至6字符串数组}；周一=1、周二=2、周三=3、周四=4、周五=5、周六=6、周日=0。days 表示允许选择，启用时不能为空；年/月精度不支持。历史数组可读取，不能作为新配置；需专用处理器"),
    "minTimeCondition": replace(temporal.PROPERTIES["minTimeCondition"], default=None, has_default=True,
        description="限制可选范围下的最早时间；null 关闭，固定值匹配最终 dateFormat，字段值仅引用当前 Schema 中其他唯一顶层 DatePicker 的真实 name（面板默认候选为日期，不是日期区间）；动态值支持填写时/填写前/填写后。分支互斥完整，需宿主有界 schema 和专用处理器，无需远程接口"),
    "maxTimeCondition": replace(temporal.PROPERTIES["maxTimeCondition"], default=None, has_default=True,
        description="限制可选范围下的最晚时间；与最早时间共同校验。source 动态值 dynamic/固定值 fixed/字段值 field；填写时 current 的当天 today/当周 currentWeek/当月 currentMonth/下月 nextMonth/当季 currentQuarter/当年 currentYear，填写前 before/填写后 after 使用非负偏移及天 day/周 week/月 month/季 quarter/年 year，运行时按1/7/30/90/365天近似偏移。边界按年/月/日粒度，带时格式也不限制同日时分秒；不代表提交或后端校验"),
}


def effective_format(node: Mapping[str, Any]) -> str:
    value = node.get("props", {}).get("dateFormat")
    return value if isinstance(value, str) and value.strip() else "YYYY-MM-DD"


def _date_node(node: Mapping[str, Any]) -> dict[str, Any]:
    return {**node, "componentName": "DatePicker", "props": {**node.get("props", {}), "format": effective_format(node)}}


def _formula(value: Any) -> bool:
    if isinstance(value, str):
        return value.startswith("__FORMULA__")
    if isinstance(value, list):
        return bool(value) and _formula(value[0])
    return isinstance(value, dict) and (value.get("mode") == "formula" or any(key in value for key in ("formulaName", "formulaContent", "formulaContentShow")))


def snapshot(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    if prop != "defaultValue":
        return None
    props = node.get("props", {})
    if "defaultValueConfig" not in props and "defaultValue" not in props:
        return {"exists": False}
    raw = props.get("defaultValue")
    mode = props.get("defaultValueConfig")
    if mode not in ("undefined", "custom", "systemDate", "systemTime", "formula"):
        items = raw if isinstance(raw, list) else [raw.get("0"), raw.get("1")] if isinstance(raw, dict) else []
        mode = "formula" if _formula(raw) else "custom" if any(isinstance(item, str) and item.strip() for item in items[:2]) else "undefined"
    value = {"mode": mode}
    if mode in ("custom", "formula") and "defaultValue" in props:
        value["value"] = deepcopy(raw)
    return {"exists": True, "value": value}


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    _deferred(prop)
    if prop == "disabledDays":
        return {"exists": True, "value": None}
    return temporal.clear(node, prop)


def _deferred(prop: str) -> None:
    if prop == "relatedField":
        reject("DEFERRED_REMOTE_PROPERTY", "选择关联表单字段依赖接口，当前暂不支持通过 Agent 配置。")


def validate_handler(prop: str, definition: Mapping[str, Any]) -> None:
    _deferred(prop)
    handler = definition.get("handlerId")
    if prop in _TEMPORAL_PROPERTIES and handler in {
        "scalar.v1", "modeled-default.v1", "temporal-format.v1", "temporal-bound.v1",
        "option-patches.v1", "select-default.v1",
    }:
        reject("INCOMPATIBLE_RANGE_HANDLER", "日期区间需要专用宿主处理器；现有标量、单日期时间或选项处理器不支持其 dateFormat、两端默认值与原子副作用。")


def _default_structure(value: Any) -> None:
    if isinstance(value, dict) and value.get("mode") == "formula":
        reject("UNSUPPORTED_DEFAULT_MODE", "默认值的公式编辑器依赖接口，当前暂不支持通过 Agent 配置。")
    if not isinstance(value, dict) or set(value) - {"mode", "value"}:
        reject("INVALID_DEFAULT", "日期区间默认值必须为受控 mode/value 配置。")
    mode = value.get("mode")
    if mode not in ("undefined", "custom", "systemDate") or (mode == "custom") != ("value" in value):
        reject("UNSUPPORTED_DEFAULT_MODE", "日期区间默认值模式无效；自定义必须同时提供完整起止日期。")
    if mode == "custom" and (not isinstance(value["value"], list) or len(value["value"]) != 2):
        reject("INVALID_DEFAULT", "日期区间必须是恰含开始、结束两个日期字符串的数组。")


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    _deferred(prop)
    if prop != "defaultValue":
        return False
    _default_structure(value)
    if value["mode"] == "custom":
        dates = value["value"]
        for date in dates:
            temporal.validate_date(date, effective_format(node))
        if dates[0] > dates[1]:
            reject("INVALID_RANGE", "默认日期区间的开始时间不能晚于结束时间。")
    return True


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    _deferred(prop)
    if prop == "defaultValue":
        value = after.get("value")
        _default_structure(value)
        props = node.setdefault("props", {})
        props["defaultValueConfig"] = value["mode"]
        if value["mode"] == "custom":
            props["defaultValue"] = deepcopy(value["value"])
        else:
            props.pop("defaultValue", None)
        return ["原子同步 defaultValueConfig 与两端数组 defaultValue；无默认值或系统日期删除静态内容，系统日期由运行时播种"]
    return None


def _validate_weekdays(node: Mapping[str, Any], value: Any) -> None:
    if value is not None:
        if not isinstance(value, dict) or set(value) != {"enabled", "days"} or type(value["enabled"]) is not bool or not isinstance(value["days"], list):
            reject("INVALID_WEEKDAYS", "可选星期必须有 enabled 和 days。")
        if any(type(day) is not str or day not in {str(i) for i in range(7)} for day in value["days"]) or len(set(value["days"])) != len(value["days"]):
            reject("INVALID_WEEKDAYS", "星期必须是唯一的 0–6 字符串。")
        if value["enabled"] and (not value["days"] or effective_format(node) in ("YYYY", "YYYY-MM")):
            reject("INVALID_WEEKDAYS", "年/月格式不支持可选星期；启用时不能为空。")


def validate_compound(node: dict[str, Any], prop: str, value: Any, original: list[dict[str, Any]], candidate: list[dict[str, Any]]) -> None:
    if prop == "disabledDays":
        _validate_weekdays(node, value)
    if prop in _TEMPORAL_PROPERTIES:
        date_node = _date_node(node)
        for bound in ("minTimeCondition", "maxTimeCondition"):
            condition = node.get("props", {}).get(bound)
            if bound == prop or isinstance(condition, dict) and condition.get("enabled") is True:
                temporal.validate_compound(date_node, bound, condition, original, candidate)


def effects(node: dict[str, Any], prop: str, value: Any, previous: Any) -> list[str] | None:
    if prop == "dateFormat" and value in ("YYYY", "YYYY-MM"):
        node["props"]["disabledDays"] = None
        return ["年/月日期格式隐藏并原子清空可选星期；不改写占位提示"]
    if prop == "disabledDays":
        return ["days 表示允许选择的星期；null 关闭，不将空数组解释为禁止所有日期"]
    return temporal.effects(node, prop, value, previous)


def _panel_value(value: str, fmt: str) -> str:
    return value[:4] if fmt == "YYYY" else value[:7] if fmt == "YYYY-MM" else value[:10]


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    if prop not in _TEMPORAL_PROPERTIES:
        return
    props = node.get("props", {})
    fmt = effective_format(node)
    validate_schema(fmt, PROPERTIES["dateFormat"].schema)
    weekdays = props.get("disabledDays")
    if isinstance(weekdays, dict) and weekdays.get("enabled") is True:
        _validate_weekdays(node, weekdays)
    fixed = {}
    for bound in ("minTimeCondition", "maxTimeCondition"):
        condition = props.get(bound)
        if isinstance(condition, dict) and condition.get("enabled") is True and condition.get("source") == "fixed":
            temporal.validate_date(condition.get("fixedValue"), fmt)
            fixed[bound] = _panel_value(condition["fixedValue"], fmt)
    if fixed.get("minTimeCondition", "") > fixed.get("maxTimeCondition", "\uffff"):
        reject("INVALID_RANGE", "最早时间不能晚于最晚时间。")
    default = snapshot(node, "defaultValue").get("value", {"mode": "undefined"})
    if default.get("mode") == "custom":
        validate(node, "defaultValue", default)
        for endpoint in default["value"]:
            date = _panel_value(endpoint, fmt)
            if date < fixed.get("minTimeCondition", "") or date > fixed.get("maxTimeCondition", "\uffff"):
                reject("INVALID_DEFAULT_RANGE", "默认区间的起止日期必须位于固定范围内；范围按年/月/日粒度生效。")


def dependencies(prop: str) -> tuple[str, ...]:
    return ("dateFormat",) if prop in ("defaultValue", "disabledDays", "minTimeCondition", "maxTimeCondition") else ()
