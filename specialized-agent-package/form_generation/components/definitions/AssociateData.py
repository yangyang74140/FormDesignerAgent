"""AssociateData source selection and local meeting/display configuration."""
from dataclasses import replace

from ..common import COMMON_PROPERTIES, PropertyRule, boolean, string
from ..validation import reject
from ._shared import association
from ._shared.association import (
    COMMON_PROPERTY_NAMES, canonical_property, clear, matches, normalize_copy, normalize_set,
    simulate, validate, validate_handler,
)

RAW_CREATE_PROPERTY_NAMES = ("label", "name", "required", "placeholder")
PROPERTIES = {
    **association.properties(add_property="enableAdd", add_default=False),
    "readOnlyDisplay": replace(COMMON_PROPERTIES["readOnlyDisplay"], default=True,
        description="关联数据默认true，PC只读态文本显示；false显示输入框。不改变编辑权限，移动控件不消费此PC配置。"),
    "placeholder": string(default="请输入", has_default=True, aliases=('未填时的提示',), description='保存用户指定的未填写时提示文字。它不会成为字段的默认值。', label="占位提示"),
    "enableDataHyperlink": boolean(default=False, has_default=True, aliases=('关联数据链接',), label="数据超链接",
        description="默认false，仅配置运行态查看入口，不发起请求或改变权限；当前PC仅公文目标路径可用，移动当前未消费。"),
    "dataType": association.deferred_property("dataType", "数据类型接口提供候选；保存后锁定；更换类型清空子类型、默认值并联动新增入口。"),
    "optionType": association.deferred_property("optionType", "类型候选依赖所选数据类型接口；保存后锁定；hasOptionTypes/optionTypeOptions是派生缓存，不开放。"),
    "modalProps": PropertyRule(association.DATA_MODAL_SCHEMA, default=association.DATA_MODAL_DEFAULT,
        has_default=True, handler_required=True, label="浏览弹框显示设置", aliases=("浏览弹窗显示设置",),
        description="本地有界对象title/width/widthUnit/height；弹窗标题字符串，宽度>=1，单位px或%，内容区高度为正整数px，不含标题栏45px和底栏54px。默认空标题/1000px/560px，空标题回退选择关联数据。clear删除局部配置，reset恢复默认对象；与关联表单整体弹框尺寸不同，不接受heightUnit或任意props。"),
    "meetingRoomUsage": boolean(default=False, has_default=True, handler_required=True, aliases=("会议室使用情况开关",), label="会议室使用情况",
        description="仅既有optionType=MEETING_ROOM时可设置；开启要求最终multiple=false（可同批显式关闭多选并经保存锁授权），不读取会议服务。选择器实际可用性查询由运行时执行；不通过隐藏副作用绕过multiple的节点授权或保存锁。"),
    "meetingStartTime": string(handler_required=True, aliases=('开始时间字段',), label="会议开始时间",
        description="仅MEETING_ROOM；引用当前主表DatePicker的真实name，与结束字段互斥，无远程目录。真实setter跨节点开启必填并设YYYY-MM-DD HH:mm及年-月-日 时:分占位；当前只接受已预配置相同状态的字段。需要改动被引用日期时明确拒绝跨节点授权缺口，不能伪装接口暂缓。"),
    "meetingEndTime": string(handler_required=True, aliases=('结束时间字段',), label="会议结束时间",
        description="仅MEETING_ROOM；本地DatePicker真实name，与开始字段互斥；绑定/清除的跨节点必填及格式同步与开始字段相同。当前必须预配置目标；切换或清除已有绑定仍明确拒绝跨节点授权缺口，不修改其他节点或绕过其授权。"),
}


def validate_compound(node, prop, value, original, candidate):
    if prop not in {"meetingStartTime", "meetingEndTime"}:
        return
    before = next(item for item in original if item["id"] == node["id"])
    old = before.get("props", {}).get(prop)
    current = node.get("props", {}).get(prop)
    if old and old != current:
        previous = [item for item in original if item.get("props", {}).get("name") == old]
        if len(previous) != 1 or previous[0].get("props", {}).get("access", {}).get("required", previous[0].get("props", {}).get("required", False)):
            reject("ASSOCIATION_CROSS_NODE_REQUIRED", "解绑会议日期会修改另一节点的必填权限，当前缺少跨节点前置和授权协议；请先由宿主处理旧绑定。")
    if current:
        targets = [item for item in original if item.get("props", {}).get("name") == current]
        if len(targets) != 1 or targets[0].get("componentName") != "DatePicker":
            reject("INVALID_MEETING_FIELD", "会议时间须引用当前主表唯一DatePicker字段名称。")
        final_targets = [item for item in candidate if item.get("id") == targets[0]["id"]]
        if len(final_targets) != 1:
            reject("INVALID_MEETING_FIELD", "会议日期目标必须在最终候选中保留。")
        props = final_targets[0].get("props", {})
        original_props = targets[0].get("props", {})
        if any(props.get(key) != original_props.get(key) for key in ("name", "access", "required", "format", "placeholder")):
            reject("ASSOCIATION_CROSS_NODE_REQUIRED", "会议日期引用不能依赖同批另一节点配置变更，当前缺少跨节点依赖和授权协议。")
        if not props.get("access", {}).get("required", props.get("required", False)) or props.get("format") != "YYYY-MM-DD HH:mm" or props.get("placeholder") != "年-月-日 时:分":
            reject("ASSOCIATION_CROSS_NODE_REQUIRED", "会议时间绑定需跨节点同步必填、日期格式和占位；当前缺少跨节点授权协议，请先配置被引用日期。")


def validate_candidate(node, prop):
    association.validate_candidate(node, prop)
    props = node.get("props", {})
    if prop in {"multiple", "meetingRoomUsage", "meetingStartTime", "meetingEndTime"}:
        if prop != "multiple" and props.get("optionType") != "MEETING_ROOM":
            reject("PROPERTY_CONDITION_UNMET", "会议专用配置仅适用于既有会议室类型。", True)
        if props.get("meetingRoomUsage") is True and props.get("multiple") is not False:
            reject("PROPERTY_CONDITION_UNMET", "开启会议室使用情况要求最终开启单选，请同批显式设置multiple=false。", True)
        start, end = props.get("meetingStartTime"), props.get("meetingEndTime")
        if start and start == end:
            reject("INVALID_MEETING_FIELD", "会议开始与结束时间不能引用同一日期字段。")
    if prop == "enableAdd" and props.get("dataType") != "OFFICIAL_DOCUMENT":
        reject("PROPERTY_CONDITION_UNMET", "当前运行时仅公文数据类型消费开启新增；其他数据类型不能宣称此配置生效。", True)
    if prop in {"enableDefaultValue", "defaultValue"} and props.get("optionType") == "MEETING_ROOM":
        reject("PROPERTY_CONDITION_UNMET", "会议室类型没有默认值配置面板。", True)


def dependencies(prop):
    if prop == "meetingRoomUsage":
        return ("multiple",)
    return association.dependencies(prop)


DEFERRED_EXTENSION_ACTIONS = {
    "form.set_formula": "函数公式配置依赖接口资料，当前暂不支持通过 Agent 配置；不能借通用公式动作改写关联组件或系统项目ID。",
    "form.upsert_linkage": "关联来源与数据联动配置需要真实资料、原子绑定及专用协议，当前暂不支持通过通用联动动作配置；静态属性请使用已登记语义。",
}
