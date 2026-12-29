"""AssociateForm local display configuration and deferred remote source rules."""
from ..common import PropertyRule
from ._shared import association
from ._shared.association import (
    COMMON_PROPERTY_NAMES, canonical_property, clear, dependencies, matches, normalize_copy,
    normalize_set, simulate, snapshot, validate, validate_candidate, validate_handler,
)

RAW_CREATE_PROPERTY_NAMES = ("label", "name", "required")
RELATED_FIELD_COMPONENT = "AssociateForm"

PROPERTIES = {
    **association.properties(),
    **{key: association.deferred_property(key, "标题栏、显示列、排序和过滤需要真实来源字段目录；更换来源会重置标题、列、过滤、排序及默认值。") for key in (
        "associateForm", "titleBar", "displayColumnConfig", "sortConfig", "dataFilterConfig",
    )},
    "modalProps": PropertyRule(association.FORM_MODAL_SCHEMA, handler_required=True, prerequisite="enableCreate",
        label="新建弹框显示设置", aliases=("新建弹窗显示设置",),
        description="本地有界尺寸对象width/widthUnit/height/heightUnit；单位px或%，像素>=1向下取整，百分比1至100。setter默认1440px/70%，高度含标题和底栏；历史无高度时运行时自适应。面板不支持手填标题或脚本。clear删除局部配置，reset恢复继承需宿主reset.source=inherited；新增开关开启时可配置。需要专用handler，不需要远程表单接口。"),
}
