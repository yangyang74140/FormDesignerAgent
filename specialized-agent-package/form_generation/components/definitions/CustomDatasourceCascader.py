"""Manual datasource cascades, with remote form/field configuration deferred."""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping

from ..common import PropertyRule, boolean, string
from ..validation import Rejected, reject, validate_schema
from .CascaderSelect import PATH_SCHEMA, _key, _same_value, _tree

RAW_PROPERTY_NAMES = ()
RAW_CREATE_PROPERTY_NAMES = ("label", "name", "required")
DEFERRED_EXTENSION_ACTIONS = {
    "form.set_formula": "数据级联函数公式配置依赖接口，当前暂不支持通过 Agent 配置；不能借通用公式动作绕过暂缓。",
    "form.upsert_linkage": "数据级联关联数据来源及字段映射依赖接口，当前暂不支持通过 Agent 配置；不能借通用联动动作配置远程来源。",
}
COMMON_PROPERTY_NAMES = (
    "label", "enableCustomTitle", "customTitle", "description", "descriptionDisplay",
    "required", "requiredMessage", "edit", "display", "disableManualEdit", "titleHidden",
    "readOnlyDisplay", "titleAlign", "titlePosition", "size",
)
DEFERRED_LABELS = {
    "associateForm": "关联表单", "parentId": "父级ID", "selectLabel": "数据标题（label）",
    "selectValue": "数据内容（value）", "isCustom": "自定义标识", "condition": "条件配置",
    "functionFormula": "functionFormula",
}
DEFAULT_SCHEMA = {"type": "object", "properties": {"value": PATH_SCHEMA}, "required": ["value"], "additionalProperties": False}


def _tree_schema(depth: int) -> dict[str, Any]:
    return {"type": "array", "maxItems": 1000, "items": {
        "type": "object", "additionalProperties": False, "required": ["label", "value"],
        "properties": {"label": {"type": ["string", "number"]}, "value": {"type": ["string", "number"]},
            "disabled": {"type": "boolean"}, "children": _tree_schema(depth - 1) if depth > 1 else {"type": "array", "items": {"type": "null"}, "maxItems": 0}},
    }}


TREE_SCHEMA = {"type": "object", "properties": {"dataSource": _tree_schema(16)}, "required": ["dataSource"], "additionalProperties": False}
PROPERTIES = {
    "placeholder": string(default="请选择", has_default=True, label="占位提示", aliases=("占位符",),
        description="模板隐藏配置，PC和移动Renderer消费，默认请选择；仅影响空值提示，不改变级联树或字段值"),
    "showSearch": boolean(default=True, has_default=True, aliases=('搜索开关',), label="显示搜索",
        description="模板true；PC只有显式true才搜索，移动端缺键也默认搜索；reset写true，clear写false"),
    "hasClear": boolean(default=False, has_default=True, label="清除按钮", aliases=("允许清除",),
        description="默认false；PC/移动运行时合并hasClear或历史allowClear。只控制清除入口，不清空配置或当前值；历史allowClear=true时不能声称关闭，需先宿主迁移"),
    "enableAdd": boolean(default=False, has_default=True, aliases=('允许新增',), label="开启新增",
        description="默认false；仅允许运行态按既有路径权限新增二/三级自定义节点，写回value/dataSource/valueSeq；开关配置本身不依赖远程服务。关闭不删除已有节点或重置序号，不代表Agent创建运行时数据"),
    "customOption": PropertyRule(TREE_SCHEMA, handler_required=True, default={"dataSource": []}, has_default=True, label="数据源", aliases=("手动数据源",),
        description="CustomDataSourceSetter本地JSON树，可独立于远程接口配置。受控输入仅{dataSource:[{label,value,children?,disabled?}]}，Agent总计1000节点、深16层、同级value字符串唯一；保留真实value类型及已有未知元数据，不删除/移动/改绑既有节点。原子设置dataSourceOrigin=manual并保留容器其他元数据，手动空树也阻止远程请求；clear/reset写手动空树且仍保护已有引用，非空树删除需专门引用检查。需专用树handler和有界schema，不能复用平面options或任意JSON"),
    "defaultValue": PropertyRule(DEFAULT_SCHEMA, reset={"value": []}, has_reset=True, handler_required=True,
        label="默认值", aliases=("默认路径",), description="无本组件直接面板setter；仅配置静态默认选中路径{value:[真实字符串或有限数字]}，非空路径必须来自最终本地手动数据源且选完整启用叶子；不从远程表单猜ID或写运行时valueSeq。专用handler保留既有默认对象元数据及序号，原子写入路径和真实手动树快照；before保留原始完整对象。clear/reset清空默认路径并保留树；复制只取来源路径并在目标树复验，不复制来源树/序号。不修改运行时当前值。默认值依赖本批数据源，当前仅PC Flow"),
    **{key: PropertyRule(handler_required=True, reset=None, has_reset=True, label=label,
        description=("共享运行时读取的隐藏公式配置，无专有面板setter；" if key == "functionFormula" else "真实面板配置；") +
        "配置需关联表单/字段/函数目录接口，按当前约定暂缓；set/clear/unset/reset/copy均明确拒绝，不接受手填ID、公式或任意JSON；当前值读取须单独授权。关联表单切换本应原子清空parentId/selectLabel/selectValue/isCustom/condition，不用标量替代")
       for key, label in DEFERRED_LABELS.items()},
}


def _deferred(prop: str) -> None:
    if prop in DEFERRED_LABELS:
        reject("INTERFACE_CONFIGURATION_DEFERRED", f"{DEFERRED_LABELS[prop]}配置依赖接口，当前暂不支持通过 Agent 配置。")


def _new_tree(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, dict) or set(value) != {"dataSource"}:
        reject("INVALID_DATASOURCE_TREE", "手动数据源仅接受有界dataSource树，不接受来源表单、远程配置或任意JSON。")
    nodes = _tree(value["dataSource"])
    for item in nodes.values():
        if set(item) - {"label", "value", "children", "disabled"}:
            reject("INVALID_DATASOURCE_TREE", "树输入仅接受label/value/children/disabled，已有运行时元数据由处理器保留。")
    return value["dataSource"]


def _stored_tree(node: Mapping[str, Any]) -> list[dict[str, Any]]:
    raw = node.get("props", {}).get("customOption")
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict) and isinstance(raw.get("dataSource"), list):
        return raw["dataSource"]
    return []


def _manual(node: Mapping[str, Any]) -> bool:
    raw = node.get("props", {}).get("customOption")
    if isinstance(raw, list):
        return bool(raw)
    if not isinstance(raw, dict):
        return False
    if raw.get("dataSourceOrigin") == "manual":
        return True
    if raw.get("dataSourceOrigin") == "remote":
        return False
    return isinstance(raw.get("dataSource"), list) and bool(raw["dataSource"])


def _path(node: Mapping[str, Any], value: Any) -> None:
    validate_schema(value, DEFAULT_SCHEMA)
    if not value["value"]:
        return
    if not _manual(node):
        reject("INTERFACE_CONFIGURATION_DEFERRED", "非空默认路径需要真实本地手动数据源；远程数据源资料配置按约定暂缓。")
    level = _stored_tree(node)
    _tree(level)
    for segment in value["value"]:
        match = next((item for item in level if _same_value(item.get("value"), segment)), None)
        if match is None or match.get("disabled") is True:
            reject("INVALID_DATASOURCE_DEFAULT", "默认路径须逐级引用目标手动树中的真实启用节点，不能猜ID或改变value类型。")
        level = match.get("children", [])
    if level:
        reject("INVALID_DATASOURCE_DEFAULT", "默认路径必须为完整叶子路径。")


def _protect_formula(node: Mapping[str, Any]) -> None:
    if node.get("props", {}).get("defaultValueConfig") == "formula":
        reject("INTERFACE_CONFIGURATION_DEFERRED", "当前默认值为公式，不能通过手动树或静态默认路径改写公式。")


def normalize_set(node: Mapping[str, Any], prop: str, value: Any) -> Any:
    _deferred(prop)
    return value


def normalize_copy(prop: str, value: Any) -> Any:
    _deferred(prop)
    if prop == "customOption":
        reject("DATASOURCE_COPY_UNSUPPORTED", "数据源含路径身份与运行时元数据，不允许跨节点整体复制；请明确静态树配置。")
    if prop == "defaultValue":
        if not isinstance(value, dict) or "value" not in value:
            reject("INVALID_DATASOURCE_DEFAULT", "默认值来源不是含真实路径的静态对象。")
        if "formulaContent" in value or value.get("mode") == "formula":
            reject("INTERFACE_CONFIGURATION_DEFERRED", "公式默认值来源依赖接口，不能复制为静态路径绕过。")
        return {"value": deepcopy(value["value"])}
    return deepcopy(value)


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    _deferred(prop)
    if prop == "customOption":
        return {"exists": True, "value": {"dataSource": []}}
    if prop == "defaultValue":
        return {"exists": True, "value": {"value": []}}
    return None


def validate_handler(prop: str, definition: Mapping[str, Any]) -> None:
    _deferred(prop)
    if prop in {"customOption", "defaultValue"} and definition.get("handlerId") in {
        "scalar.v1", "access.v1", "option-patches.v1", "select-default.v1", "modeled-default.v1",
        "temporal-format.v1", "temporal-bound.v1", "numeric-range.v1", "weekdays.v1",
    }:
        reject("MISSING_COMPOUND_HANDLER", "数据级联手动树及默认路径需要专用处理器，不能复用标量、平面选项或其他组件处理器。")


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    _deferred(prop)
    if prop == "customOption":
        _new_tree(value)
        return True
    if prop == "defaultValue":
        _path(node, value)
        return True
    return False


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    _deferred(prop)
    if prop not in {"customOption", "defaultValue"}:
        return None
    _protect_formula(node)
    if not after.get("exists"):
        reject("UNSET_UNSUPPORTED", "数据源与默认路径必须用专用clear/reset，不能通用删键。")
    props = node.setdefault("props", {})
    value = after.get("value")
    if prop == "customOption":
        tree = _new_tree(value)
        old_nodes, new_nodes = _tree(_stored_tree(node)), _tree(tree)
        for path, item in old_nodes.items():
            updated = new_nodes.get(path)
            if updated is None or not _same_value(item["value"], updated["value"]):
                reject("DATASOURCE_REFERENCE_CHECK_REQUIRED", "删除、移动或改绑已有数据节点需引用检查，当前不允许；请保留既有路径和值。")
        def preserve(items: list[dict[str, Any]], prefix: tuple[str, ...] = ()) -> list[dict[str, Any]]:
            result = []
            for item in items:
                path = (*prefix, _key(item["value"]))
                metadata = {key: deepcopy(child) for key, child in old_nodes.get(path, {}).items()
                    if key not in {"label", "value", "children", "disabled"}}
                updated = {**metadata, **deepcopy(item)}
                if "children" in item:
                    updated["children"] = preserve(item["children"], path)
                result.append(updated)
            return result
        raw = props.get("customOption")
        props["customOption"] = {**(deepcopy(raw) if isinstance(raw, dict) else {}), "dataSource": preserve(tree), "dataSourceOrigin": "manual"}
        return ["原子更新本地树并标记manual，保留已有路径与元数据；手动空树也阻止远程拉数，不修改关联表单映射或运行时值"]
    validate_schema(value, DEFAULT_SCHEMA)
    raw = props.get("defaultValue")
    if raw is not None and not isinstance(raw, dict):
        reject("INVALID_SNAPSHOT", "历史默认值不是结构化对象，须由宿主先规范化。")
    props["defaultValue"] = {**deepcopy(raw or {}), "value": deepcopy(value["value"])}
    return ["仅更新静态默认路径并保留已有树/序号元数据；最终候选按本地手动树校验，不改当前运行时值"]


def validate_compound(node: dict[str, Any], prop: str, value: Any, original: list[dict[str, Any]], candidate: list[dict[str, Any]]) -> None:
    if prop == "customOption":
        before = next(item for item in original if item["id"] == node["id"])
        previous = before.get("props", {}).get("defaultValue")
        if isinstance(previous, dict) and previous.get("value"):
            try:
                _path(node, {"value": previous["value"]})
            except Rejected:
                reject("DATASOURCE_DEFAULT_CLEAR_REQUIRED", "数据源修改会使已有默认路径失效，请先单独清空默认值，避免勾选子集失效。", True)
    if prop == "defaultValue" and value.get("value"):
        raw = node.get("props", {}).get("defaultValue", {})
        node["props"]["defaultValue"] = {**deepcopy(raw), "dataSource": deepcopy(_stored_tree(node))}


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    _deferred(prop)
    props = node.get("props", {})
    if prop == "hasClear" and props.get("hasClear") is False and props.get("allowClear") is True:
        reject("DATASOURCE_CLEAR_SHADOWED", "历史allowClear仍开启清除按钮，需由宿主先迁移，当前不能宣称已关闭。", True)
    if prop in {"customOption", "defaultValue"}:
        _protect_formula(node)
        raw = props.get("defaultValue")
        if raw is not None:
            if not isinstance(raw, dict):
                reject("INVALID_SNAPSHOT", "默认值快照必须为结构化对象。")
            _path(node, {"value": raw.get("value", [])})


def dependencies(prop: str) -> tuple[str, ...]:
    return ("customOption",) if prop == "defaultValue" else ()


def matches(prop: str, actual: Mapping[str, Any], after: Mapping[str, Any]) -> bool:
    raw, value = actual.get("value"), after.get("value")
    if actual.get("exists") and after.get("exists") and isinstance(raw, dict) and isinstance(value, dict):
        if prop == "customOption":
            def projection(items: Any) -> Any:
                return [{key: projection(child) if key == "children" else child for key, child in item.items()
                    if key in {"label", "value", "children", "disabled"} and (key != "children" or child)} for item in items]
            return raw.get("dataSourceOrigin") == "manual" and projection(raw.get("dataSource", [])) == projection(value.get("dataSource", []))
        if prop == "defaultValue":
            return raw.get("value") == value.get("value")
    return actual == after
