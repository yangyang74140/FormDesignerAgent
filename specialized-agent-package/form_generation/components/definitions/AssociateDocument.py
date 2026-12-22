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
