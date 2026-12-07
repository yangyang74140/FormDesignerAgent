"""Divider helper line styles and color from the designer and renderers."""
from __future__ import annotations

from dataclasses import replace
from typing import Any, Mapping

from ..common import COMMON_PROPERTIES, PropertyRule, enum
from ._shared import helper

COMMON_PROPERTY_NAMES = helper.COMMON_PROPERTY_NAMES
DIVIDER_TYPES = (("solid", "实线"), ("dashed", "虚线"), ("dotted", "点线"), ("double", "双实线"), ("double-dashed", "双虚线"), ("solid-2", "实线2"), ("solid-3", "实线3"))
RAW_CREATE_PROPERTY_NAMES = ("label", "name")
CREATION_CATEGORY = "helper"
PROPERTIES = {
    **helper.PROPERTIES,
    "label": replace(COMMON_PROPERTIES["label"], default="分割线", has_default=True, description="字段标题非空白且最多50字，reset恢复分割线。共享运行时可能读取隐藏defaultValueConfig/formula、functionFormula、monitoredFields/monitoredType，但本组件无对应面板，接口依赖的公式/监控配置按约定暂缓，不新增可写规则"),
    "enableCustomTitle": replace(COMMON_PROPERTIES["enableCustomTitle"], description="真实面板自定义标题开关，关闭保留文字；当前PC和移动分割线内绘标题直接读label，Grid标题另走单元格路径，不能宣称此开关切换了组件内标题"),
    "customTitle": replace(COMMON_PROPERTIES["customTitle"], description="最多50字，依赖最终自定义标题开启；当前PC和移动分割线内部标题不消费此键，配置保留供公共标题/单元格路径使用"),
    "dividerType": enum([value for value, _ in DIVIDER_TYPES], default="solid", has_default=True, aliases=('线条样式',), label="分割线类型", options=DIVIDER_TYPES, description="实线1px、虚线1px、点线1px、双实线2px、双虚线2px、实线2为double 4px、实线3为double 6px；名称按面板原文，不能按名称猜线宽；reset为solid，授权unset回退solid"),
    "dividerColor": PropertyRule({"type": "string"}, default="#DFE2E7", has_default=True, aliases=('线条颜色',), label="分割线颜色", description="默认#DFE2E7，受控十六进制色值。clear写空串：PC保留空borderColor、交由CSS层叠回退，不能声称等同默认色；移动Renderer将空串回退#DFE2E7。reset明确写#DFE2E7，授权unset删除键后回退默认；不接受CSS/URL/脚本"),
}

snapshot = helper.snapshot
simulate = helper.simulate
property_storage = helper.property_storage


def clear(node: Mapping[str, Any], prop: str) -> None:
    return None


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    if prop == "dividerColor":
        helper.validate_color(value)
    return False
