"""Shared helper properties with the designer's authoritative access semantics."""
from __future__ import annotations

from copy import deepcopy
import re
from typing import Any, Mapping

from ...common import ACCESS_DEFAULTS, boolean
from ...validation import reject

COLOR_PATTERN = r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$"


def validate_color(value: Any) -> None:
    if not isinstance(value, str) or value != "" and not re.fullmatch(COLOR_PATTERN, value):
        reject("INVALID_COLOR", "颜色必须是十六进制色值或用于清除的空字符串，不接受URL、CSS表达式或脚本。")


COMMON_PROPERTY_NAMES = ("label", "enableCustomTitle", "customTitle", "display", "titleHidden")
PROPERTIES = {
    "display": boolean(default=True, has_default=True, aliases=('字段显隐',), label="显示", description="面板通过accessKey=visible读取并更新权威access.visible，缺省true；关闭同步关闭编辑、必填、禁止手工编辑。Renderer可能另读历史props.display=false，显示开关不删除或覆盖该兼容键，不能保证消除旧隐藏门禁"),
}


def property_storage(prop: str) -> str | None:
    return "access.visible" if prop == "display" else None


def snapshot(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    if prop != "display":
        return None
    access = node.get("props", {}).get("access", {})
    if not isinstance(access, dict):
        reject("INVALID_SNAPSHOT", "access快照无效。")
    return {"exists": "visible" in access, **({"value": deepcopy(access["visible"])} if "visible" in access else {})}


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    if prop != "display":
        return None
    if not after.get("exists") or type(after.get("value")) is not bool:
        reject("INVALID_VALUE", "显示通过access helper更新布尔值，不允许通用删键。")
    props = node.setdefault("props", {})
    access = props.setdefault("access", {})
    for key, default in ACCESS_DEFAULTS.items():
        access.setdefault(key, default)
    access["visible"] = after["value"]
    if not after["value"]:
        access.update(editable=False, required=False, forbidManualInput=False)
    props["required"] = access["required"]
    return ["通过access helper更新显示，关闭同步关闭编辑、必填、禁止手工编辑并同步兼容required；保留历史props.display额外门禁"]
