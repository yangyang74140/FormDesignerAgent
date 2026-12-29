"""Input.TextArea properties and shared text behavior."""
from ..common import PropertyRule, boolean
from ._shared import text
from ._shared.text import (EXECUTION_PROPERTIES, clear, complete_property_plan, dependencies,
                           matches, normalize_copy, prepare_property_plan, simulate, snapshot,
                           validate, validate_candidate)

RAW_PROPERTY_NAMES = ("label", "required", "placeholder")
RAW_CREATE_PROPERTY_NAMES = (*RAW_PROPERTY_NAMES, "name")

COMMON_PROPERTY_NAMES = (
    "label", "enableCustomTitle", "customTitle", "description", "descriptionDisplay",
    "required", "requiredMessage", "edit", "display", "disableManualEdit", "titleHidden",
    "readOnlyDisplay", "titleAlign", "titlePosition", "size",
)

RELATED_FIELD_COMPONENT = "Input.TextArea"

PROPERTIES = {
    **{name: text.PROPERTIES[name] for name in (
        "placeholder", "defaultValue", "textLengthLimit", "enableQuickCopy", "enableLinkParser",
    )},
    "rows": PropertyRule({"type": "integer", "minimum": 3, "maximum": 10}, default=3, has_default=True,
                         aliases=('文本框行数',), label="行数", description="默认 3 行；面板范围 3–10，AI 宿主目录要求整数；PC 自动撑高至内容高度，移动端自动高度上限至少 8 行；禁止高度自撑时固定为此行数；clear 无清空语义，reset 恢复 3"),
    "disableAutoHeight": boolean(default=False, has_default=True, label="禁止高度自撑", aliases=("禁止自撑高",),
                                 description="默认 false；true 固定 minRows=maxRows=rows，内容超出时滚动；false 按内容撑高；clear/reset 为 false，不改变字段内容或编辑权限"),
    "showEmptyLines": boolean(default=False, has_default=True, aliases=('空行显隐',), label="显示空行",
                              description="默认 false；false 将连续换行折叠为单个换行，true 保留空行；PC 和移动编辑/只读/查看均消费，显示归一化不直接改写存储值；clear/reset 为 false"),
}
