"""SelectSingle dropdown metadata and single-selection clearing."""
from __future__ import annotations

from typing import Any, Mapping

from ..common import PropertyRule, boolean
from ..validation import validate_schema
from ._shared import choice
from ._shared.display_formats import choice_default
from ._shared.choice import (
    dependencies, matches, prepare_set, simulate,
    validate_candidate, validate_compound,
)
from ._shared.choice_value_migration import simulate_transaction

RELATED_FIELD_COMPONENT = "SelectSingle"

PROPERTIES = {
    **choice.PROPERTIES,
    "defaultValue": PropertyRule(
        {"type": "string", "maxLength": 100}, default="", has_default=True,
        unvalidated_operations=("clear", "reset"), label="默认值", aliases=("默认选项",), value_format=choice_default(multiple=False),
        description="单个真实选项业务 value 字符串，空串表示无默认项；clear/reset 写空串并清空所有 activeKey；设置默认项同步 activeKey 并启用所选项，已有 defaultValueConfig 同步为 custom/undefined；不生成公式或猜测选项身份",
    ),
    "allowClear": boolean(
        default=True, has_default=True, reset=True, has_reset=True,
        label="清除按钮", aliases=("允许清除",),
        description="默认 true；可编辑且有选中值时显示清除按钮，清除运行时值为 undefined；只读输入框不显示清除按钮；reset 恢复 true，不改变默认选项配置",
    ),
}


def snapshot(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    return choice.snapshot(node, prop)


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    return {"exists": True, "value": ""} if prop == "defaultValue" else choice.clear(node, prop)


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    if prop == "defaultValue":
        validate_schema(value, PROPERTIES[prop].schema)
    return choice.validate(node, prop, value)
