"""SelectMulti properties and multiple-option clearing."""
from __future__ import annotations

from typing import Any, Mapping

from ..common import PropertyRule, boolean, number
from ._shared import choice
from ._shared.display_formats import choice_default, selection_limit
from ..validation import reject, validate_schema
from ._shared.choice import matches, prepare_set, read_options, validate_compound
from ._shared.choice_value_migration import simulate_transaction

RELATED_FIELD_COMPONENT = "SelectMulti"

PROPERTIES = {
    **choice.PROPERTIES,
    "defaultValue": PropertyRule(
        {"type": "array", "items": {"type": "string", "maxLength": 100}, "uniqueItems": True, "maxItems": 1000},
        default=[], has_default=True, unvalidated_operations=("clear", "reset"),
        label="默认值", aliases=("默认选项",), value_format=choice_default(multiple=True),
        description="唯一真实业务 value 字符串数组，空数组表示无默认项；clear/reset 写空数组并清空 activeKey；设置同步 activeKey 并启用所选项，已有 defaultValueConfig 同步 custom/undefined；数量不得超过最终最多选择数，不支持公式配置",
    ),
    "selectionLimit": PropertyRule(
        handler_required=True, reset=None, has_reset=True,
        unvalidated_operations=("clear", "reset"), label="最多选择数",
        aliases=("选择数量限制",), value_format=selection_limit(),
        description="对应校验面板的最多选择数开关、数量和提示内容，成组设置 {count:1至1000整数,message?:最多200字字符串}；clear/reset 为 null，关闭并删除数量和提示；最终默认选项数不能超过限制；它是校验上限，不控制输入框标签折叠数量；真实宿主只开放此复合入口",
    ),
    "selectAll": boolean(
        default=False, has_default=True, label="全选功能", aliases=("全选",),
        description="默认 false；可编辑下拉菜单提供全选启用且未被联动禁用的选项；不自动修改配置默认项；全选结果仍由最多选择数校验",
    ),
    "supportReverseSelect": boolean(
        default=True, has_default=True, reset=True, has_reset=True,
        label="支持反选", aliases=("允许取消选择",),
        description="默认 true；允许取消已选项且全选菜单提供清空；false 时普通选择保留已有值；不改变默认项或数量限制；PC 历史缺失值按 false 运行，reset 显式写 true",
    ),
    "maxCountEnable": boolean(
        label="最多选择数开关", aliases=("启用最多选择数",),
        description="面板原名最多选择数（BoolSetter）；缺失表示校验未启用；启用依赖最终已有正数 maxTagCount，不猜阈值；真实目录通过 selectionLimit 成组写入，未授权时不开放独立叶子",
    ),
    "maxTagCount": number(
        1, prerequisite="maxCountEnable", label="最多选择数数值", aliases=("最多选择数量",),
        description="面板原名最多选择数（NumberSetter，父级同名开关），min=1、无面板默认值；底层接受有限数值，真实复合目录收窄为1至1000整数；不是标签显示数量；缺省不猜阈值，reset 要求宿主明确默认值",
    ),
    "maxCountMessage": PropertyRule(
        {"type": "string", "maxLength": 200}, prerequisite="maxCountEnable",
        label="提示内容（最多选择数）", aliases=("超出数量提示内容", "最多选择数提示"),
        description="面板原名提示内容，父级最多选择数；缺失时校验回退最多只能选择 N 项；依赖最终数量限制开关，clear 写空串，reset 需宿主明确默认值；真实目录通过 selectionLimit 成组写入",
    ),
}


def snapshot(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    if prop != "selectionLimit":
        return choice.snapshot(node, prop)
    props = node.get("props", {})
    value = {"count": props["maxTagCount"], **({"message": props["maxCountMessage"]} if "maxCountMessage" in props else {})} if props.get("maxCountEnable") is True and "maxTagCount" in props else None
    return {"exists": True, "value": value} if any(key in props for key in ("maxCountEnable", "maxTagCount")) else {"exists": False}


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    if prop == "defaultValue":
        return {"exists": True, "value": []}
    return {"exists": True, "value": None} if prop == "selectionLimit" else choice.clear(node, prop)


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    if prop == "defaultValue":
        validate_schema(value, PROPERTIES[prop].schema)
    if prop != "selectionLimit":
        return choice.validate(node, prop, value)
    validate_schema(value, {"type": "object", "properties": {"count": {"type": "integer", "minimum": 1, "maximum": 1000}, "message": {"type": "string", "maxLength": 200}}, "required": ["count"], "additionalProperties": False})
    return True


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    if prop != "selectionLimit":
        return choice.simulate(node, prop, after)
    props, value = node["props"], after.get("value")
    props["maxCountEnable"] = value is not None
    if value is None:
        props.pop("maxTagCount", None)
        props.pop("maxCountMessage", None)
    else:
        props["maxTagCount"] = value["count"]
        if "message" in value:
            props["maxCountMessage"] = value["message"]
        else:
            props.pop("maxCountMessage", None)
    return ["成组更新最多选择数和提示，不改变选项身份"]


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    choice.validate_candidate(node, prop)
    props = node.get("props", {})
    if prop not in {"selectionLimit", "defaultValue", "options", "maxCountEnable", "maxTagCount", "maxCountMessage"} or props.get("maxCountEnable") is not True:
        return
    limit = props.get("maxTagCount")
    if type(limit) not in (int, float):
        reject("PROPERTY_CONDITION_UNMET", "开启最多选择数需要明确已有数量，不能猜测阈值。", True)
    validate_schema(limit, {"type": "number", "minimum": 1})
    default = props.get("defaultValue")
    if isinstance(default, list) and len(default) > limit:
        reject("INVALID_DEFAULT_RANGE", "默认选项超过最多选择数量。")
    if "options" in props:
        _, items = read_options(node)
        if sum(item.get("activeKey") is True for item in items) > limit:
            reject("INVALID_DEFAULT_RANGE", "激活的默认选项超过最多选择数量。")


def dependencies(prop: str) -> tuple[str, ...]:
    if prop == "defaultValue":
        return (*choice.dependencies(prop), "selectionLimit", "maxCountEnable", "maxTagCount")
    if prop in {"selectionLimit", "maxCountEnable", "maxTagCount"}:
        return ("options",)
    return choice.dependencies(prop)
