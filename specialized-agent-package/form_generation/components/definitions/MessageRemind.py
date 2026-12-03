"""MessageRemind static role/timing defaults, separate from message delivery."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from typing import Any, Mapping

from ..common import COMMON_PROPERTIES, PropertyRule
from ..validation import reject, validate_schema

RAW_PROPERTY_NAMES = ()
RAW_CREATE_PROPERTY_NAMES = ("label", "name", "required")
DEFERRED_EXTENSION_ACTIONS = {
    "form.set_formula": "消息提醒函数公式配置依赖接口，当前暂不支持通过 Agent 配置；不能借通用公式动作绕过暂缓。",
}
COMMON_PROPERTY_NAMES = (
    "label", "enableCustomTitle", "customTitle", "description", "descriptionDisplay",
    "required", "requiredMessage", "edit", "display", "disableManualEdit", "titleHidden",
    "readOnlyDisplay", "titleAlign", "titlePosition", "size",
)
ROLES = (("creator", "创建人"), ("convener", "召集人"), ("participant", "参与人"))
PRESETS = (5, 10, 15, 30, 60, 120)
DEFAULT = {"enabled": False, "roles": [], "beforeStart": {"mode": "none", "minutes": 0}, "beforeEnd": {"mode": "none", "minutes": 0}}


def _object(properties: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


TIMING_SCHEMA = {"oneOf": [
    _object({"mode": {"const": "none"}, "minutes": {"type": "integer", "const": 0}}),
    _object({"mode": {"const": "preset"}, "minutes": {"type": "integer", "enum": list(PRESETS)}}),
    _object({"mode": {"const": "custom"}, "minutes": {"type": "integer", "minimum": 1, "maximum": 59999}}),
]}
DEFAULT_SCHEMA = _object({
    "enabled": {"type": "boolean"},
    "roles": {"type": "array", "items": {"type": "string", "enum": [key for key, _ in ROLES]}, "uniqueItems": True, "maxItems": 3},
    "beforeStart": TIMING_SCHEMA, "beforeEnd": TIMING_SCHEMA,
})
PROPERTIES = {
    "readOnlyDisplay": replace(COMMON_PROPERTIES["readOnlyDisplay"], default=True,
        description="模板默认 true；PC 只读态可选显示输入框或显示文本，移动只读/查看始终显示摘要；不是只读权限开关"),
    "defaultValue": PropertyRule(DEFAULT_SCHEMA, default=DEFAULT, has_default=True, handler_required=True,
        label="默认值", aliases=("默认消息提醒",), description="隐藏 Schema 默认值，无专有属性面板 setter；原子对象enabled/roles/beforeStart/beforeEnd。角色为creator创建人、convener召集人、participant参与人，本地枚举，不是人员ID；开启至少一类角色；关闭必须清空角色并将两项时间设none/0。提醒方式none不提醒、preset预设5/10/15/30/60/120分钟、custom自定义1至59999总分钟，不存hours；允许开启但两项均不提醒。clear/reset写默认关闭对象，复制仍校验完整结构；不选择渠道、解析人员或发送消息，配置不依赖消息服务。需专用处理器和有界schema，当前仅PC Flow"),
    "functionFormula": PropertyRule(handler_required=True, reset=None, has_reset=True, label="functionFormula",
        description="共享运行时扫描的隐藏函数公式来源，无本组件面板 setter；配置需函数资料接口，按约定暂缓，所有写操作明确拒绝；静态角色和时长配置不因此暂停"),
}


def _deferred(prop: str) -> None:
    if prop == "functionFormula":
        reject("INTERFACE_CONFIGURATION_DEFERRED", "函数公式配置依赖接口，当前暂不支持通过 Agent 配置。")


def _value(value: Any) -> None:
    validate_schema(value, DEFAULT_SCHEMA)
    if value["enabled"]:
        if not value["roles"]:
            reject("INVALID_MESSAGE_REMIND", "开启消息提醒必须至少选择一类提醒人员角色。")
    elif value != DEFAULT:
        reject("INVALID_MESSAGE_REMIND", "关闭消息提醒必须原子清空角色与开始前、结束前时长，不能保留失效配置。")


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
        reject("MISSING_COMPOUND_HANDLER", "消息提醒需要专用角色与时长整体处理器，不能复用标量或其他组件处理器。")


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
        reject("UNSET_UNSUPPORTED", "消息提醒不支持通用删键，请clear/reset为默认关闭对象。")
    _value(after.get("value"))
    props["defaultValue"] = deepcopy(after["value"])
    return ["原子更新默认提醒开关、角色和两项时长；不解析人员、不发消息、不改运行时当前值"]


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    if prop == "defaultValue":
        _value(node.get("props", {}).get("defaultValue"))
