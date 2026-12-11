"""Display paragraph themes, plain content and color fallback semantics."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from typing import Any, Mapping

from ..common import COMMON_PROPERTIES, PropertyRule, enum
from ..validation import reject
from ._shared import helper

COMMON_PROPERTY_NAMES = helper.COMMON_PROPERTY_NAMES
THEMES = {
    "blue": ("#e5f7ff", "#00a4ee"), "green": ("#e0f7f0", "#1ab081"),
    "red": ("#fdf4f3", "#f8544b"), "orange": ("#fff1e3", "#fa8c16"),
    "darkBlue": ("#e3ecfb", "#002fa7"), "grey": ("#f6f7f8", "#dfe2e7"),
}
COLORS = ("backgroundColor", "fontColor", "borderColor")
RAW_CREATE_PROPERTY_NAMES = ("label", "name")
CREATION_CATEGORY = "helper"
PROPERTIES = {
    **helper.PROPERTIES,
    "label": replace(COMMON_PROPERTIES["label"], default="描述文字", has_default=True, description="面板字段标题；组件名为描述文本而默认标题为描述文字。PC与移动当前正文Renderer直接读label，自定义标题配置由公共投影保存但不会替代此内绘标题。共享运行时可能读取隐藏defaultValueConfig/formula、functionFormula、monitoredFields/monitoredType，本组件无对应面板，接口依赖公式/监控配置按约定暂缓，不新增可写规则"),
    "enableCustomTitle": replace(COMMON_PROPERTIES["enableCustomTitle"], description="真实面板自定义标题开关，关闭保留文字；当前PC和移动描述文本内绘标题直接读label，Grid标题另走单元格路径，不宣称此开关切换了组件内标题"),
    "customTitle": replace(COMMON_PROPERTIES["customTitle"], description="最多50字，依赖最终自定义标题开启；当前PC和移动描述文本内部标题不消费此键，配置保留供公共标题/单元格路径使用"),
    "content": PropertyRule({"type": "string", "maxLength": 200}, default="描述文字", has_default=True, aliases=('段落文字',), label="段落内容", description="普通文本，最多200个UTF-16代码单元；换行保留，HTML按文字显示，不执行HTML、公式或JavaScript。clear为空串，reset为描述文字；授权unset删除后回退描述文字"),
    "paragraphType": enum(list(THEMES), default="blue", has_default=True, handler_required=True, aliases=('段落风格',), label="段落样式", options=tuple((value, value) for value in THEMES), display_options=(("blue", "蓝色"), ("green", "绿色"), ("red", "红色"), ("orange", "橙色"), ("darkBlue", "深蓝色"), ("grey", "灰色")), description="面板选项原文blue/green/red/orange/darkBlue/grey，确认卡分别显示蓝色/绿色/红色/橙色/深蓝色/灰色，默认blue。每次设置或reset原子清除backgroundColor、fontColor、borderColor三键，恢复新主题；同批重新设颜色必须在样式之后且依赖此动作，缺选依赖拒绝，禁止标量处理器只改样式"),
    "backgroundColor": PropertyRule({"type": "string"}, reset="", has_reset=True, aliases=('段落底色',), label="背景颜色", description="可选十六进制色值；缺失、空串或空白由最终paragraphType主题背景决定，没有固定局部默认色。clear/reset写空串恢复主题，授权unset删除局部键；设置颜色保留主题"),
    "fontColor": PropertyRule({"type": "string"}, reset="", has_reset=True, aliases=('段落字体颜色',), label="文字颜色", description="可选十六进制色值；优先fontColor，再回退非空borderColor，最后主题文字色；缺失与空串不能猜成固定色。clear/reset写空串，可能显露兼容文字颜色而不一定恢复主题；授权unset删除局部键"),
    "borderColor": PropertyRule({"type": "string"}, reset="", has_reset=True, aliases=('旧版文字颜色',), label="兼容文字颜色", description="meta有真实ColorSetter但linkage隐藏；历史兼容文字色而非边框。仅fontColor缺失或空白时消费，fontColor非空会覆盖它；clear/reset写空串，授权unset删除键。当前值有效颜色按fontColor→borderColor→主题解析，复制有效颜色仍保留来源stored快照"),
}

snapshot = helper.snapshot
property_storage = helper.property_storage


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    return {"exists": True, "value": ""} if prop in COLORS else None


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    if prop in COLORS:
        helper.validate_color(value)
    if prop == "content" and isinstance(value, str) and len(value.encode("utf-16-le", errors="surrogatepass")) // 2 > 200:
        reject("INVALID_VALUE", "段落内容最多200个UTF-16代码单元。")
    return False


def validate_handler(prop: str, definition: Mapping[str, Any]) -> None:
    if prop == "paragraphType" and definition.get("handlerId") in {"scalar.v1", "access.v1", "option-patches.v1", "select-default.v1", "modeled-default.v1", "temporal-format.v1", "temporal-bound.v1"}:
        reject("MISSING_COMPOUND_HANDLER", "段落样式需要原子清除三种自定义颜色的专用处理器，不能复用标量或其他组件处理器。")


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    if prop != "paragraphType":
        return helper.simulate(node, prop, after)
    props = node.setdefault("props", {})
    if after["exists"]:
        props[prop] = deepcopy(after["value"])
    else:
        props.pop(prop, None)
    for key in COLORS:
        props.pop(key, None)
    return ["原子更新段落样式并清除背景颜色、文字颜色和兼容文字颜色；有效颜色恢复最终主题，同批颜色覆盖必须依赖此动作"]


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    props = node.get("props", {})
    if prop == "display" and props.get("access", {}).get("visible") is True and props.get("display") is False:
        reject("HELPER_DISPLAY_SHADOWED", "历史props.display=false仍隐藏描述文本，请先由宿主处理兼容配置；不能宣称显示开关已使内容可见。", True)


def dependencies(prop: str) -> tuple[str, ...]:
    return ("paragraphType",) if prop in COLORS else ()


def resolve(node: Mapping[str, Any], prop: str, context: Mapping[str, Any]) -> dict[str, Any] | None:
    if prop not in COLORS:
        return None
    props = node.get("props", {})
    stored = {"exists": prop in props, **({"value": deepcopy(props[prop])} if prop in props else {})}
    paragraph_type = props.get("paragraphType")
    theme = THEMES.get(paragraph_type, THEMES["blue"]) if isinstance(paragraph_type, str) else THEMES["blue"]
    keys = ("backgroundColor",) if prop == "backgroundColor" else ("fontColor", "borderColor")
    for key in keys:
        value = props.get(key)
        if isinstance(value, str) and value.strip():
            return {"stored": stored, "source": "local" if key == prop else "inherited", "resolvedValue": value}
    return {"stored": stored, "source": "default", "resolvedValue": theme[0 if prop == "backgroundColor" else 1]}
