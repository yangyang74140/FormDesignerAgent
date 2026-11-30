"""Shared text defaults, length limits and preview behavior."""
from __future__ import annotations

from typing import Any, Mapping

from ...common import PropertyRule, boolean, default_snapshot, number, simulate_default, string, validate_default
from ...validation import reject, validate_schema

_LENGTH_SCHEMA = {"type": "number", "minimum": 1}
PROPERTIES = {
    "placeholder": string(reset="", has_reset=True, label="占位符"),
    "defaultValue": PropertyRule(unvalidated_operations=("clear", "reset"), label="默认值", description='模式和值成组：{mode:"undefined"} 或 {mode:"custom",value:"字符串"}；不接受数字、布尔或 formula 公式模式；clear/reset 成对清理模式和静态值'),
    "textLengthLimit": number(1, reset={"enabled": False, "maxLength": 200}, has_reset=True, unvalidated_operations=("clear", "reset"), label="显示计数器", aliases=("长度限制", "最多字数"), description="计数器和输入长度上限的复合语义；正数 set 开启，宿主可收窄为正整数；clear 关闭并保留阈值，reset 关闭并恢复 200；启用时默认文本不能超长"),
    "showLimitHint": boolean(description="显示计数器的面板开关存储键；宿主可仅授权 textLengthLimit 复合语义，不可据此拆开写入"),
    "textMaxLength": number(1, default=200, has_default=True, prerequisite="showLimitHint", description="计数器与输入长度上限，面板无独立标签；可写范围由宿主决定，不等于独立写入授权"),
    "enableQuickCopy": boolean(label="快捷复制", description="只读或查看路径中的复制功能，不改变输入值；具体入口以宿主实现为准"),
    "enableLinkParser": boolean(label="解析超链接", description="控制相应只读或查看路径的链接解析，不改变编辑输入值"),
}


def snapshot(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    props = node.get("props", {})
    if prop == "defaultValue":
        return default_snapshot(props)
    if prop == "textLengthLimit":
        return {"exists": True, "value": {"enabled": props.get("showLimitHint", False), "maxLength": props.get("textMaxLength", 200)}} if "showLimitHint" in props or "textMaxLength" in props else {"exists": False}
    return None


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    props = node.get("props", {})
    if prop == "defaultValue":
        return {"exists": True, "value": {"mode": "undefined"}}
    if prop == "textLengthLimit":
        return {"exists": True, "value": {"enabled": False, "maxLength": props.get("textMaxLength", 200)}}
    return None


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    if prop == "defaultValue":
        validate_default(value, "string")
    elif prop == "textLengthLimit":
        if isinstance(value, dict):
            validate_schema(value, {"type": "object", "properties": {"enabled": {"const": False}, "maxLength": _LENGTH_SCHEMA}, "required": ["enabled"], "additionalProperties": False})
        else:
            validate_schema(value, _LENGTH_SCHEMA)
    else:
        return False
    return True


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    props, value = node["props"], after.get("value")
    if prop == "defaultValue":
        return simulate_default(props, value)
    if prop == "textLengthLimit":
        enabled = not isinstance(value, dict)
        props["showLimitHint"] = enabled
        if enabled:
            props["textMaxLength"] = value
        elif "maxLength" in value:
            props["textMaxLength"] = value["maxLength"]
        return ["成组更新计数器与输入长度限制；关闭时保留历史阈值"]
    return None


def normalize_copy(prop: str, value: Any) -> Any:
    if prop == "textLengthLimit" and isinstance(value, dict) and value.get("enabled") is True:
        return value.get("maxLength")
    return value


def matches(prop: str, actual: Mapping[str, Any], after: Mapping[str, Any]) -> bool:
    if prop == "textLengthLimit":
        expected = after["value"]
        return actual == after if isinstance(expected, dict) else actual.get("value", {}).get("enabled") is True and actual["value"].get("maxLength") == expected
    return actual == after


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    props = node.get("props", {})
    if prop in {"textLengthLimit", "defaultValue"} and props.get("defaultValueConfig") == "custom" and props.get("showLimitHint") is True:
        default, maximum = props.get("defaultValue"), props.get("textMaxLength", 200)
        if isinstance(default, str) and type(maximum) in (int, float) and len(default) > maximum:
            reject("INVALID_DEFAULT_RANGE", "默认文本超过输入长度限制。")
