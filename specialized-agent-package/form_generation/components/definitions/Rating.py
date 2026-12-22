"""Rating stores panel numbers; renderer rounding is not a Schema rewrite."""
from __future__ import annotations

from dataclasses import replace
from typing import Any, Mapping

from ..common import COMMON_PROPERTIES, PropertyRule, boolean, enum, number
from ..validation import reject

CHARACTERS = (("star", "星星"), ("like", "喜欢"), ("thumbsUp", "点赞"), ("trophy", "奖杯"), ("lotus", "莲花"))
RAW_CREATE_PROPERTY_NAMES = ("label", "name", "required")
PROPERTIES = {
    "required": replace(COMMON_PROPERTIES["required"], description="权限默认false；开启同时开启显示和编辑。真实共享校验把评分0或字符串0视为未打分，必填时不通过；不把0视为已填"),
    "character": enum([value for value, _ in CHARACTERS], default="star", has_default=True, aliases=('评分图标样式',), label="外观显示", options=CHARACTERS, description="默认星星；PC图标与移动独立图标映射不同，均使用真实枚举，不接受任意图标名或HTML"),
    "allowHalf": boolean(default=False, has_default=True, aliases=('允许打半分',), label="支持半分", description="默认false；运行时将分值夹紧后按整数四舍五入，开启后按0.5步长四舍五入；保留存储的默认分数，不偷偷取整或截断配置"),
    "defaultValue": number(0, 10, default=0, has_default=True, reset=0, has_reset=True, label="默认分数", aliases=("默认值",), description="直接有限数值0–10，新建模板默认0；历史缺失不据模板推断当前有效值，查询／复制需宿主真实resolvedProperties；面板未声明整数精度；允许小数，不使用mode/value。运行时根据最大分数夹紧并按支持半分取整，不改写存储值；clear/reset写0，unset不支持。隐藏公式/函数配置依赖接口，当前暂缓；monitoredFields/monitoredType仅适用于计算组件，不给评分新增监控配置；不得传公式对象或脚本"),
    "count": number(1, 10, default=5, has_default=True, label="最大分数",
                    aliases=("评分数量", "评分量表", "星数", "星级数", "星级数量", "最大星级", "星级上限", "maxStars", "starCount"),
                    description="面板有限数值1–10，默认5，未声明整数精度；运行时向下取整，再限制1–10。可保存小数，不重写默认分数，不给当前业务值制造修改动作；默认分数超过此值由运行时夹紧显示"),
    "size": enum(["small", "medium", "large"], default="medium", has_default=True, label="图标大小", aliases=("组件尺寸",), options=(("small", "小"), ("medium", "中"), ("large", "大")), description="覆盖公共组件尺寸：小/中/大；PC图标分别16/20/24，移动Renderer不消费size，保留配置但不承诺移动图标缩放"),
    "relatedField": PropertyRule(handler_required=True, label="选择关联表单字段", description="依赖接口提供表单和字段资料，当前暂缓Agent配置；不能通过手填ID、任意JSON或默认分数公式绕过；知识说明不要求读取授权"),
}


def _deferred(prop: str) -> None:
    if prop == "relatedField":
        reject("RATING_CONFIGURATION_DEFERRED", "选择关联表单字段配置依赖接口，当前暂不支持通过Agent配置。")


def resolve(node: Mapping[str, Any], prop: str, context: Mapping[str, Any]) -> dict[str, Any] | None:
    if prop == "defaultValue" and "defaultValue" not in node.get("props", {}):
        reject("MISSING_RESOLVED_PROPERTY", "历史评分未配置默认分数；模板默认0不能代替当前有效来源，请由宿主提供真实resolvedProperties。")
    return None


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    _deferred(prop)
    return {"exists": True, "value": 0} if prop == "defaultValue" else None


def normalize_set(node: Mapping[str, Any], prop: str, value: Any) -> Any:
    _deferred(prop)
    return value


def normalize_copy(prop: str, value: Any) -> Any:
    _deferred(prop)
    return value


def validate_handler(prop: str, definition: Mapping[str, Any]) -> None:
    _deferred(prop)
    if prop in {"defaultValue", "count", "allowHalf"} and definition.get("handlerId") in {"modeled-default.v1", "select-default.v1", "option-patches.v1", "temporal-bound.v1", "text-default.v1"}:
        reject("MISSING_COMPOUND_HANDLER", "评分配置是独立标量，不能复用模式默认值或选项处理器。")


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    _deferred(prop)
    return False


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    return None


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    if prop != "defaultValue":
        return
    props = node.get("props", {})
    if props.get("defaultValueConfig") in ("undefined", "formula") or props.get("enableDefaultValue") is False:
        reject("RATING_DEFAULT_SHADOWED", "历史默认值模式会移除或覆盖默认分数，请先由宿主处理兼容配置。", True)
