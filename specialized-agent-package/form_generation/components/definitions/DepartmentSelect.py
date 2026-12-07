"""DepartmentSelect keeps default-setting metadata separate from runtime IDs."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from typing import Any, Mapping

from ..common import PropertyRule, string
from ._shared import organization
from ._shared.organization import (
    COMMON_PROPERTY_NAMES, RAW_CREATE_PROPERTY_NAMES, clear, dependencies, normalize_copy, normalize_set, resolve, simulate,
    validate, validate_candidate, validate_compound, validate_handler,
)

DEFERRED_EXTENSION_ACTIONS = {
    "form.set_formula": "部门选择的函数公式配置依赖函数和字段资料接口，当前暂缓，不能通过通用公式动作绕过。",
    "form.upsert_linkage": "部门选择的关联表单字段和部门选择范围配置依赖真实表单、字段或部门目录接口，当前暂缓，不能通过通用联动动作手填来源或部门对象。",
}

PROPERTIES = {
    **organization.PROPERTIES,
    "placeholder": string(default="请选择部门", has_default=True, description='保存用户指定的未填写时提示文字。它不会成为字段的默认值。', label="占位提示", aliases=("占位符",)),
    "multipleContentDisplay": replace(organization.PROPERTIES["multipleContentDisplay"], aliases=('多选结果排版',), label="多选显示方式",
        description="换行显示=wrap、空格分隔显示=space，默认space；PC部门编辑/查看及移动独立标签均消费，历史缺键也回退space。仅最终multiple=true配置；clear/unset拒绝、reset恢复space，不改部门ID数组或名称"),
    "defaultValue": PropertyRule(handler_required=True, aliases=('预选项',), label="默认值",
        description="面板存defaultValueSetting={type,operatorType,list}，同时defaultValue只存objectId数组；当前操作者子项本部门=2、上级部门=3，MY_DEPT/SUPERIOR_DEPARTMENT在运行时解析。配置真实部门需远程目录；当前整个默认配置set/clear/unset/reset/copy按约定暂缓，不能把配置对象写成业务值或手填部门ID。知识说明不要求读取当前值权限"),
    "departmentSelectRange": PropertyRule(handler_required=True, label="部门选择范围",
        description="真实scope=2部门对象数组，可含includeChildren子部门范围标记；排除组织branch，不展开保存全部子ID。选择和校验需组织目录，全部写入按约定暂缓，不手填ID或JSON；不与人员范围混用"),
}


def canonical_property(prop: str) -> str | None:
    return "defaultValue" if prop == "defaultValueSetting" else None


def property_storage(prop: str) -> str | None:
    return "defaultValueSetting + defaultValue" if prop == "defaultValue" else None


def snapshot(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    if prop != "defaultValue":
        return None
    props = node.get("props", {})
    value = {key: deepcopy(props[key]) for key in ("defaultValueSetting", "defaultValue") if key in props}
    return {"exists": bool(value), **({"value": value} if value else {})}
