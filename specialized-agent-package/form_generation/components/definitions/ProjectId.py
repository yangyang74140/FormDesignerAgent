"""System project-context field: only its actual title, display and layout panel."""
from dataclasses import replace

from ..common import COMMON_PROPERTIES, boolean

COMMON_PROPERTY_NAMES = (
    "label", "enableCustomTitle", "customTitle", "display", "titleHidden", "titlePosition", "size",
)
RAW_CREATE_PROPERTY_NAMES = ("label", "name")
PROPERTIES = {
    "titleAlign": replace(COMMON_PROPERTIES["titleAlign"], description="面板文字对齐方式；ProjectIdField同时将textAlign用于系统ID正文，left左对齐/right右对齐；缺省左，unset/reset恢复继承；与普通字段只控制标题的语义不同。"),
    "isAuditGroup": boolean(default=False, has_default=True, label="审计组ID", aliases=("审计组 ID",),
        description="默认false；PC运行态空值从当前项目上下文取项目ID，true选择审计组ID。此布尔配置不需接口资料，实际取值由宿主运行时发起；不生成或修改业务ID、不清空已有值。设计态不请求，查看态展示已有值；移动实现当前只取项目ID、未消费此开关。"),
}


def clear(node, prop):
    return None


def validate(node, prop, value):
    return False


def simulate(node, prop, after):
    if prop == "isAuditGroup":
        from ..validation import reject
        if not after.get("exists") or type(after.get("value")) is not bool:
            reject("INVALID_VALUE", "审计组ID必须为布尔值，不能删除局部键。")
        node.setdefault("props", {})[prop] = after["value"]
        return ["仅设置系统值来源开关，不获取或清空项目ID／审计组ID；已有非空值保留"]
    return None


DEFERRED_EXTENSION_ACTIONS = {
    "form.set_formula": "函数公式配置依赖接口资料，当前暂不支持通过 Agent 配置；不能借通用公式动作改写关联组件或系统项目ID。",
    "form.upsert_linkage": "关联来源与数据联动配置需要真实资料、原子绑定及专用协议，当前暂不支持通过通用联动动作配置；静态属性请使用已登记语义。",
}
