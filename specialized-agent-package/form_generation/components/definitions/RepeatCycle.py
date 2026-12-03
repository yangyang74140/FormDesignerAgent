"""RepeatCycle static defaults from the shared runtime's bounded rule value."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from datetime import date
from typing import Any, Mapping

from ..common import COMMON_PROPERTIES, PropertyRule
from ..validation import reject, validate_schema

RAW_PROPERTY_NAMES = ()
RAW_CREATE_PROPERTY_NAMES = ("label", "name", "required")
DEFERRED_EXTENSION_ACTIONS = {
    "form.set_formula": "重复周期函数公式配置依赖接口，当前暂不支持通过 Agent 配置；不能借通用公式动作绕过暂缓。",
}
COMMON_PROPERTY_NAMES = (
    "label", "enableCustomTitle", "customTitle", "description", "descriptionDisplay",
    "required", "requiredMessage", "edit", "display", "disableManualEdit", "titleHidden",
    "readOnlyDisplay", "titleAlign", "titlePosition", "size",
)
CYCLE_OPTIONS = (("none", "不重复"), ("daily", "每天"), ("weekly", "每周"),
                 ("monthly", "每月"), ("yearly", "每年"), ("weekdays", "每工作日"))
DEFAULT = {"type": "none"}


def _object(properties: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def _branches() -> list[dict[str, Any]]:
    branches = [_object({"type": {"const": "none"}})]
    for kind, _ in CYCLE_OPTIONS[1:]:
        fields: dict[str, Any] = {"type": {"const": kind}}
        if kind != "weekdays":
            fields["interval"] = {"type": "integer", "minimum": 1, "maximum": 99}
        if kind == "weekly":
            fields["weekdays"] = {"type": "array", "items": {"type": "integer", "minimum": 0, "maximum": 6}, "minItems": 1, "maxItems": 7, "uniqueItems": True}
        if kind in {"monthly", "yearly"}:
            fields["monthDay"] = {"type": "integer", "minimum": 1, "maximum": 31}
        if kind == "yearly":
            fields["month"] = {"type": "integer", "minimum": 1, "maximum": 12}
        branches.extend([
            _object({**fields, "endType": {"const": "count"}, "count": {"type": "integer", "minimum": 1, "maximum": 999}}),
            _object({**fields, "endType": {"const": "until"}, "until": {"type": "string", "pattern": r"[0-9]{4}-[0-9]{2}-[0-9]{2}"}}),
        ])
    return branches


DEFAULT_SCHEMA = {"oneOf": _branches()}
PROPERTIES = {
    "readOnlyDisplay": replace(COMMON_PROPERTIES["readOnlyDisplay"], default=True,
        description="模板默认 true；PC 只读态可选显示输入框或显示文本，移动端只读/查看始终显示摘要，忽略此显示形式开关；不改变权限"),
    "defaultValue": PropertyRule(DEFAULT_SCHEMA, default=DEFAULT, has_default=True, handler_required=True,
        label="默认值", aliases=("默认重复周期",), description="隐藏 Schema 默认值，无专有属性面板 setter；整体原子配置有界规则。type：none不重复/daily每天/weekly每周/monthly每月/yearly每年/weekdays每工作日；频率1至99，周日0至周六6且不重复，月日1至31、月份1至12；结束方式count限定次数1至999，或until有效YYYY-MM-DD截止日期。每工作日只跳过周末，不处理节假日；年周期允许2月29日、拒绝永不存在月日。clear/reset写{type:'none'}；不猜开始字段、不改当前业务值、不创建排程实例；配置不依赖排程服务。需专用处理器及有界schema，当前仅PC Flow"),
    "functionFormula": PropertyRule(handler_required=True, reset=None, has_reset=True, label="functionFormula",
        description="共享运行时扫描的隐藏函数公式来源，无本组件面板 setter；配置需要函数资料接口，按约定暂缓，所有写操作均拒绝；不属于静态周期规则"),
}


def _deferred(prop: str) -> None:
    if prop == "functionFormula":
        reject("INTERFACE_CONFIGURATION_DEFERRED", "函数公式配置依赖接口，当前暂不支持通过 Agent 配置。")


def _value(value: Any) -> None:
    validate_schema(value, DEFAULT_SCHEMA)
    if value["type"] == "weekly" and len(set(value["weekdays"])) != len(value["weekdays"]):
        reject("INVALID_REPEAT_CYCLE", "重复星期不能包含重复日期。")
    if value["type"] == "yearly":
        days = (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
        if value["monthDay"] > days[int(value["month"]) - 1]:
            reject("INVALID_REPEAT_CYCLE", "年重复日期不能是永不存在的月日，允许2月29日。")
    if value.get("endType") == "until":
        try:
            date.fromisoformat(value["until"])
        except ValueError:
            reject("INVALID_REPEAT_CYCLE", "重复周期截止日期必须为真实YYYY-MM-DD日期。")


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    _deferred(prop)
    return {"exists": True, "value": deepcopy(DEFAULT)} if prop == "defaultValue" else None


def normalize_set(node: Mapping[str, Any], prop: str, value: Any) -> Any:
    _deferred(prop)
    return value


def normalize_copy(prop: str, value: Any) -> Any:
    _deferred(prop)
    if prop == "defaultValue":
        _value(value)
    return deepcopy(value)


def validate_handler(prop: str, definition: Mapping[str, Any]) -> None:
    _deferred(prop)
    if prop == "defaultValue" and definition.get("handlerId") in {
        "scalar.v1", "access.v1", "modeled-default.v1", "select-default.v1", "option-patches.v1",
        "temporal-format.v1", "temporal-bound.v1", "numeric-range.v1", "weekdays.v1",
    }:
        reject("MISSING_COMPOUND_HANDLER", "重复周期需要专用整体规则处理器，不能复用标量或其他组件处理器。")


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    _deferred(prop)
    if prop == "defaultValue":
        _value(value)
        return True
    return False


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    _deferred(prop)
    if prop != "defaultValue":
        return None
    props = node.setdefault("props", {})
    if props.get("defaultValueConfig") == "formula":
        reject("INTERFACE_CONFIGURATION_DEFERRED", "当前默认值为公式，公式配置依赖接口，暂不支持改写或清空公式。")
    if not after.get("exists"):
        reject("UNSET_UNSUPPORTED", "重复周期不支持通用删键，请clear/reset为不重复。")
    _value(after.get("value"))
    props["defaultValue"] = deepcopy(after["value"])
    return ["整体更新静态默认周期，保留其他字段及运行时当前值；不创建、取消或执行业务排程"]


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    if prop == "defaultValue":
        _value(node.get("props", {}).get("defaultValue"))
