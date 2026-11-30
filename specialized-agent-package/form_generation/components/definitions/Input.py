"""Input properties and single-line format validation."""
from __future__ import annotations

from typing import Any, Mapping

from ..common import PropertyRule, boolean, enum, string
from ..validation import reject, validate_schema
from ._shared import text
from ._shared.text import matches, normalize_copy

INPUT_FORMATS = ["none", "chinese", "number", "letter", "letter_num", "phone", "tel", "postcode", "idcard", "email"]
FORMAT_VALIDATION_SCHEMA = {
    "type": "object",
    "properties": {
        "format": {"type": "string", "enum": INPUT_FORMATS},
        "message": {"type": "string", "maxLength": 200},
    },
    "required": ["format"],
    "additionalProperties": False,
}
PROPERTIES = {
    **text.PROPERTIES,
    "allowClear": boolean(reset=False, has_reset=True),
    "isUnique": boolean(handler_required=True, reset=False, has_reset=True, label="不允许重复值"),
    "uniqueMessage": string(prerequisite="isUnique"),
    "format": enum(INPUT_FORMATS, reset="none", has_reset=True),
    "formatMessage": string(),
    "formatValidation": PropertyRule(handler_required=True),
}


def snapshot(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    if prop == "formatValidation":
        props = node.get("props", {})
        if "format" not in props and "formatMessage" not in props:
            return {"exists": False}
        value = {"format": props.get("format", "none")}
        if "formatMessage" in props:
            value["message"] = props["formatMessage"]
        return {"exists": True, "value": value}
    return text.snapshot(node, prop)


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    if prop == "formatValidation":
        return {"exists": True, "value": {"format": "none"}}
    if prop == "format":
        return {"exists": True, "value": "none"}
    return text.clear(node, prop)


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    if prop == "formatValidation":
        validate_schema(value, FORMAT_VALIDATION_SCHEMA)
        return True
    return text.validate(node, prop, value)


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    if prop == "formatValidation":
        props, value = node["props"], after.get("value")
        props["format"] = value["format"]
        if "message" in value:
            props["formatMessage"] = value["message"]
        else:
            props.pop("formatMessage", None)
        return ["成组更新内置格式校验及提示，不创建任意 rules 数组"]
    return text.simulate(node, prop, after)


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    text.validate_candidate(node, prop)
    props = node.get("props", {})
    if prop == "formatMessage" and props.get("format", "none") == "none":
        reject("PROPERTY_CONDITION_UNMET", "格式提示需要启用非 none 的格式校验。", True)
    if prop in {"format", "formatMessage", "formatValidation"}:
        format_value = props.get("format", "none")
        validation = props.get("validation")
        validation_pattern = validation.get("pattern") if isinstance(validation, Mapping) else None
        if (prop == "formatValidation" or format_value != "none") and (_has_pattern(props.get("pattern")) or _has_pattern(validation_pattern)):
            reject("FORMAT_VALIDATION_SHADOWED", "已有自定义 pattern 优先于内置格式校验；请先处理冲突。", True)


def dependencies(prop: str) -> tuple[str, ...]:
    if prop == "formatMessage":
        return ("format",)
    if prop == "uniqueMessage":
        return ("isUnique",)
    return ()


def _has_pattern(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())
