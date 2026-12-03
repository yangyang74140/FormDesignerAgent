"""AssociateDocument uses direct single and does not inherit a saved-mode lock."""
from dataclasses import replace

from ._shared import association
from ._shared.association import (
    COMMON_PROPERTY_NAMES, canonical_property, clear, dependencies, matches, normalize_copy,
    normalize_set, simulate, validate, validate_candidate, validate_handler,
)

RAW_CREATE_PROPERTY_NAMES = ("label", "name", "required")
PROPERTIES = {
    **association.properties(add_property="enableAdd", single_property="single", saved_lock=False),
    "enableDataHyperlink": replace(association.properties()["enableDataHyperlink"], description="默认true；真实面板配置存在，但当前PC编辑/查看及移动关联文档控件未消费该键。仅保留静态配置，不承诺产生链接、跳转或权限变化；外部消费者缺口见组件规范。"),
    "relatedField": association.deferred_property("relatedField"),
    "defaultFolderWhenAdd": association.deferred_property("defaultFolderWhenAdd", "真实CustomAddDefaultFolderSetter读取知识库目录树；只保存文件夹身份，不能手填ID。"),
}


DEFERRED_EXTENSION_ACTIONS = {
    "form.set_formula": "函数公式配置依赖接口资料，当前暂不支持通过 Agent 配置；不能借通用公式动作改写关联组件或系统项目ID。",
    "form.upsert_linkage": "关联来源与数据联动配置需要真实资料、原子绑定及专用协议，当前暂不支持通过通用联动动作配置；静态属性请使用已登记语义。",
}
