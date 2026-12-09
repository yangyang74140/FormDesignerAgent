"""CheckboxGroup rules for inline multiple choice, independent of dropdown controls."""
from __future__ import annotations

from dataclasses import replace
from typing import Any, Mapping

from ..common import boolean, enum
from ..validation import reject
from ._shared import choice
from ._shared.display_formats import choice_default
from ._shared.choice import dependencies, effects, matches, prepare_set, snapshot, validate_compound
from ._shared.choice_value_migration import simulate_transaction

PROPERTIES = {
    "defaultValue": replace(choice.PROPERTIES["defaultValue"], unvalidated_operations=("clear", "reset"), value_format=choice_default(multiple=True), description="自定义选项中的唯一字符串 value 数组；设置时同步 activeKey 并启用所选项，clear/reset 写空数组并清空激活项；PC 空默认值可回退 activeKey，移动端明确空数组不回退；公式配置按约定暂缓"),
    "options": replace(choice.PROPERTIES["options"], label="自定义选项", aliases=("选项", "选项文字", "选项启用状态")),
    "enableColor": choice.PROPERTIES["enableColor"],
    "relatedParentField": choice.PROPERTIES["relatedParentField"],
    "direction": enum(["horizontal", "vertical"], default="horizontal", has_default=True, aliases=('选项排列方式',), label="排列方向", options=(("horizontal", "横向排列"), ("vertical", "纵向排列")), description="仅排列内联复选项；PC/移动 Renderer 兼容 checkboxGroupItemDirection/itemDirection=ver，历史纵向标记遮蔽横向请求时需澄清"),
    "supportReverseSelect": boolean(default=True, has_default=True, aliases=('反选开关',), label="支持反选", description="默认 true，可勾选和取消；false 时用户交互只能追加已选项，不能取消；不表示全选功能，也不设置选择数量限制"),
}


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    return {"exists": True, "value": []} if prop == "defaultValue" else choice.clear(node, prop)


def normalize_set(node: Mapping[str, Any], prop: str, value: Any) -> Any:
    if prop == "relatedField":
        reject("RELATED_FIELD_DEFERRED", "选择关联表单字段依赖接口，当前暂不支持通过 Agent 配置。")
    return value


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    if prop == "relatedField":
        reject("RELATED_FIELD_DEFERRED", "选择关联表单字段依赖接口，当前暂不支持通过 Agent 配置。")
    return choice.simulate(node, prop, after)


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    if prop == "relatedField":
        reject("RELATED_FIELD_DEFERRED", "选择关联表单字段依赖接口，当前暂不支持通过 Agent 配置。")
    if prop == "direction" and value == "horizontal":
        props = node.get("props", {})
        if props.get("checkboxGroupItemDirection") == "ver" or props.get("itemDirection") == "ver":
            reject("DIRECTION_SHADOWED", "历史排列方向仍强制纵向，当前横向配置无法生效，请先由宿主确认并清理历史配置。", True)
    return choice.validate(node, prop, value)


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    choice.validate_candidate(node, prop)
    if prop == "relatedField":
        reject("RELATED_FIELD_DEFERRED", "选择关联表单字段依赖接口，当前暂不支持通过 Agent 配置。")
    if prop == "direction":
        validate(node, prop, node.get("props", {}).get("direction"))
