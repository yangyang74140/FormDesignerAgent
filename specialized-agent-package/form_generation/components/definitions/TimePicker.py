"""TimePicker properties and shared time-range behavior."""
from __future__ import annotations

from dataclasses import replace
from typing import Any, Mapping

from ..common import PropertyRule, enum, string
from ..validation import reject
from ._shared import temporal
from ._shared.display_formats import modeled_default, temporal_bound
from ._shared.temporal import clear, dependencies, effects, simulate, snapshot, validate_compound

RELATED_FIELD_COMPONENT = "TimePicker"

PROPERTIES = {
    **temporal.PROPERTIES,
    "minTimeCondition": replace(temporal.PROPERTIES["minTimeCondition"], value_format=temporal_bound("time")),
    "maxTimeCondition": replace(temporal.PROPERTIES["maxTimeCondition"], value_format=temporal_bound("time")),
    "placeholder": string(reset="请选择时间", has_reset=True, label="占位提示", aliases=("占位符",), description="默认请选择时间；空字符串表示主动清空，格式变化不改写占位提示"),
    "defaultValue": replace(temporal.PROPERTIES["defaultValue"], label="默认值", aliases=("初始值",), value_format=modeled_default("time", ("systemTime", "系统时间")), description="默认值模式和值成组：无 undefined、自定义 custom、系统时间 systemTime；custom 为匹配最终格式的真实时间字符串。清空/重置删除静态值；公式编辑器依赖接口，当前暂不支持通过 Agent 配置"),
    "format": enum(["HH:mm:ss", "HH:mm"], reset="HH:mm:ss", has_reset=True, saved_lock=True, label="格式", aliases=("时间格式",), options=(("HH:mm:ss", "时:分:秒"), ("HH:mm", "时:分")), description="默认时:分:秒；已保存或保存状态不明确时不能修改；只影响时间精度，不改写占位提示。历史 timeFormat 优先且不一致时拒绝相关配置，避免写入被遮蔽"),
    "hourStep": PropertyRule({"type": "integer", "minimum": 1, "maximum": 23}, default=1, has_default=True, label="hourStep", description="默认模板和运行时的小时步长，默认1，整数1–23；设计器无对应面板项，当前真实宿主属性目录未开放，登记不授予写入能力"),
    "minuteStep": PropertyRule({"type": "integer", "minimum": 1, "maximum": 59}, default=1, has_default=True, aliases=('分钟间隔',), label="分钟步长", description="默认1，整数1–59；控件选择列表的分钟间隔，不要求静态默认值落在步长网格上"),
    "secondStep": PropertyRule({"type": "integer", "minimum": 1, "maximum": 59}, default=1, has_default=True, aliases=('秒数间隔',), label="秒步长", description="默认1，整数1–59；仅时:分:秒格式显示秒列，切到时:分时保留此配置"),
}


def _validate_format_override(node: Mapping[str, Any], prop: str) -> None:
    if prop not in {"format", "defaultValue", "minTimeCondition", "maxTimeCondition"}:
        return
    props = node.get("props", {})
    legacy = props.get("timeFormat")
    configured = props.get("format")
    configured = configured if isinstance(configured, str) and configured.strip() else "HH:mm:ss"
    if isinstance(legacy, str) and legacy.strip() and legacy != configured:
        reject("TIME_FORMAT_SHADOWED", "历史 timeFormat 优先于格式且与面板配置不一致，需先由宿主处理格式冲突。", True)


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    _validate_format_override(node, prop)
    return temporal.validate(node, prop, value)


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    _validate_format_override(node, prop)
    temporal.validate_candidate(node, prop)
