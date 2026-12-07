"""PersonSelect static panel configuration and directory-dependent boundaries."""
from __future__ import annotations

from ..common import PropertyRule, boolean, string
from ._shared import organization
from ._shared.organization import (
    COMMON_PROPERTY_NAMES, RAW_CREATE_PROPERTY_NAMES, clear, dependencies, normalize_copy, normalize_set, resolve, simulate,
    validate, validate_candidate, validate_compound, validate_handler,
)

DEFERRED_EXTENSION_ACTIONS = {
    "form.set_formula": "人员选择的函数公式配置依赖函数和字段资料接口，当前暂缓，不能通过通用公式动作绕过。",
    "form.upsert_linkage": "人员选择的关联表单字段和人员指定范围配置按当前约定暂缓，来源选择依赖真实表单、字段或人员目录接口，不能通过通用联动动作手填来源或对象。",
}

PROPERTIES = {
    **organization.PROPERTIES,
    "placeholder": string(default="请选择人员", has_default=True, description='保存用户指定的未填写时提示文字。它不会成为字段的默认值。', label="占位提示", aliases=("占位符",)),
    "enableAuditGroupOrigin": boolean(default=False, has_default=True, aliases=('审计来源开关',), label="审计数据源",
        description="静态布尔开关，clear/reset关闭；切换平台与审计组人员选择路径，保留personScope和defaultValue但审计模式不消费它们。运行时从审计组接口取候选，不代表Agent已获取成员或配置真实范围；PC不会自动将全部审计成员回填为默认值，移动历史实现可能初始化审计成员；不更改当前业务值"),
    "defaultValue": PropertyRule(handler_required=True, aliases=('预选项',), label="默认值",
        description="人员自定义或当前操作者配置；{type,operatorType,list}及保存后的真实ID数组，与运行时value分开。子选项自定义=1、当前操作者=2，本人=1、直属上级=2；历史operatorType=3并非当前面板选项；MYSELF/DIRECT_SUPERVISOR等为运行时标记，不能当真实ID手填。配置需人员目录/反显/操作者资料接口，全部写操作按约定暂缓；不借clear/reset/unset/copy改变真实默认对象"),
    "personScope": PropertyRule(handler_required=True, label="人员指定范围",
        description="指定人员=specified或根据部门字段联动=departmentField；指定对象含scope/objectId/objectName等真实目录身份，部门联动含当前Schema部门nodeId/name。当前整项按人员范围配置暂缓，含本地字段分支；不手填ID/JSON，不移除历史范围；审计数据源开启时面板隐藏并不消费此项"),
    "readOnlyDisplay": PropertyRule({"type": "boolean"}, default=False, has_default=True, aliases=('只读展示方式',), label="只读显示",
        options=((False, "显示输入框"), (True, "显示文本")),
        description="默认false；PC公共FormRenderer/FieldNode壳层根据此键选择锁定Field输入框或独立文本View，平台/审计组件不直接消费也仍有效。true显示文本、false输入框；查看仍走专用View。移动面板隐藏，不改变access或只读权限；clear/reset为false"),
}
