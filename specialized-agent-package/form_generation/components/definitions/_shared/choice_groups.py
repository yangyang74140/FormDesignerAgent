"""Shared inline choice-group hooks, keeping component-specific legacy directions."""
from __future__ import annotations

from typing import Any, Mapping

from ...validation import reject
from . import choice


def normalize_set(node: Mapping[str, Any], prop: str, value: Any) -> Any:
    if prop == "relatedField":
        reject("RELATED_FIELD_DEFERRED", "选择关联表单字段依赖接口，当前暂不支持通过 Agent 配置。")
    return value


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    normalize_set(node, prop, after.get("value"))
    return choice.simulate(node, prop, after)


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    normalize_set(node, prop, value)
    if prop == "direction" and value == "horizontal":
        props = node.get("props", {})
        legacy_key = "radioGroupItemDirection" if node["componentName"] == "Radio.Group" else "checkboxGroupItemDirection"
        if props.get(legacy_key) == "ver" or props.get("itemDirection") == "ver":
            reject("DIRECTION_SHADOWED", "历史排列方向仍强制纵向，当前横向配置无法生效，请先由宿主确认并清理历史配置。", True)
    return choice.validate(node, prop, value)


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    choice.validate_candidate(node, prop)
    normalize_set(node, prop, None)
    if prop == "direction":
        validate(node, prop, node.get("props", {}).get("direction"))
