"""Static choice-parent bindings from the current canvas, without remote metadata."""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping

from ...validation import reject, validate_schema

COMPONENTS = frozenset({"SelectSingle", "SelectMulti", "Radio.Group", "CheckboxGroup"})
RELATION_SCHEMA = {
    "oneOf": [
        {"type": "null"},
        {"type": "object", "properties": {
            "parentFieldName": {"type": "string", "minLength": 1},
            "parentFieldLabel": {"type": "string"},
            "parentComponentId": {"type": "string", "minLength": 1},
            "relations": {"type": "array", "maxItems": 1000, "items": {
                "type": "object", "properties": {
                    "parentOptionValue": {"type": ["string", "number"]},
                    "parentOptionLabel": {"type": "string"},
                    "childOptionValues": {"type": "array", "maxItems": 1000,
                        "items": {"type": ["string", "number"]}, "uniqueItems": True},
                }, "required": ["parentOptionValue", "parentOptionLabel", "childOptionValues"],
                "additionalProperties": False,
            }},
        }, "required": ["parentFieldName", "parentComponentId", "relations"],
            "additionalProperties": False},
    ],
}


def snapshot(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    if prop != "relatedParentField":
        return None
    options = node.get("props", {}).get("options")
    if isinstance(options, dict) and "relatedParentField" in options:
        return {"exists": True, "value": deepcopy(options["relatedParentField"])}
    return {"exists": False}


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    if prop != "relatedParentField":
        return False
    validate_schema(value, RELATION_SCHEMA)
    if value is not None:
        if not value["parentFieldName"].strip() or not value["parentComponentId"].strip():
            reject("RELATION_PARENT_MISMATCH", "关联父字段必须使用真实且非空的节点 ID 和数据库字段名称。")
        values = [str(row["parentOptionValue"]) for row in value["relations"]]
        if len(set(values)) != len(values):
            reject("RELATION_DUPLICATE_ROW", "父字段选项不能重复配置关联行。")
    return True


def _options(node: Mapping[str, Any]) -> tuple[Any, list[dict[str, Any]]]:
    raw = node.get("props", {}).get("options")
    items = raw.get("dataSource") if isinstance(raw, dict) else raw
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        reject("MISSING_OPTIONS", "关联父字段需要真实父子选项快照。")
    for key in ("primaryKey", "value"):
        values = [item.get(key) for item in items]
        if any(not isinstance(value, str) or not value for value in values) or len(set(values)) != len(values):
            reject("INVALID_OPTIONS", "关联父字段需要真实且唯一的选项 primaryKey 和字符串业务 value。")
    return raw, items


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    if prop != "relatedParentField":
        return None
    value = after.get("value") if after.get("exists") else None
    validate(node, prop, value)
    raw, items = _options(node)
    if not isinstance(raw, dict):
        if value is None:
            return []
        reject("MISSING_COMPOUND_HANDLER", "历史数组选项不能直接存储关联父字段，需宿主明确迁移处理。", True)
    if value is None:
        raw.pop("relatedParentField", None)
    else:
        raw["relatedParentField"] = deepcopy(value)
    for item in items:
        if item.get("activeKey") is True:
            item["disabled"] = False
    color = raw.get("isColor", False)
    if type(color) is not bool:
        reject("INVALID_OPTIONS", "关联父字段的选项颜色配置必须为布尔值。")
    node["props"]["enableColor"] = color
    if not color:
        for item in items:
            item["color"] = None
    return ["原子更新或删除 options.relatedParentField，保留选项身份和未知配置；按真实 activeKey 同步默认值、启用默认项并同步既有颜色开关"]


def _nested_ids(nodes: list[dict[str, Any]]) -> set[str]:
    nested: set[str] = set()
    def walk(children: Any) -> None:
        if not isinstance(children, list):
            return
        for child in children:
            if isinstance(child, dict):
                if isinstance(child.get("id"), str):
                    nested.add(child["id"])
                walk(child.get("children"))
    for node in nodes:
        walk(node.get("children"))
    return nested


def _ordinary(node: Mapping[str, Any], nested: set[str]) -> None:
    if node.get("id") in nested:
        reject("RELATION_NESTED_UNSUPPORTED", "关联父字段仅支持当前表单顶层字段，不能跨容器或子表引用。")
    if node.get("componentName") not in COMPONENTS or node.get("componentCategory") in {"system", "container", "layout"} or node.get("isSystem") or node.get("props", {}).get("isSystem") or node.get("children"):
        reject("RELATION_PARENT_UNSUPPORTED", "关联父字段仅适用于顶层下拉单选、下拉复选、单选框和复选框普通字段。")


def _parent(value: Mapping[str, Any], nodes: list[dict[str, Any]], nested: set[str]) -> dict[str, Any]:
    matches = [node for node in nodes if node.get("id") == value.get("parentComponentId")]
    if len(matches) != 1:
        reject("RELATION_PARENT_NOT_FOUND", "关联父字段必须引用本表快照中唯一真实的既有节点。")
    parent = matches[0]
    _ordinary(parent, nested)
    named = [node for node in nodes if node.get("props", {}).get("name") == value.get("parentFieldName")]
    if len(named) != 1 or named[0].get("id") != parent.get("id"):
        reject("RELATION_PARENT_MISMATCH", "父节点 ID 与数据库字段名称必须唯一指向同一真实字段，不能按标签或临时引用猜测。")
    return parent


def validate_compound(node: dict[str, Any], prop: str, value: Any, original: list[dict[str, Any]], candidate: list[dict[str, Any]]) -> None:
    if prop != "relatedParentField":
        return
    validate(node, prop, value)
    if value is None:
        return
    nested = _nested_ids(original) | _nested_ids(candidate)
    _ordinary(node, nested)
    if not any(previous.get("id") == node.get("id") for previous in original):
        reject("RELATION_PARENT_NOT_FOUND", "关联配置仅支持原始快照中已有字段，不能引用本批新节点。")
    _parent(value, original, nested)
    parent = _parent(value, candidate, nested)
    if parent["id"] == node["id"]:
        reject("RELATION_SELF_REFERENCE", "字段不能关联自身作为父字段。")
    raw, items = _options(node)
    if raw.get("isColor") is True and any(not isinstance(item.get("color"), str) or not item["color"].strip() for item in items):
        reject("OPTION_COLORS_REQUIRED", "关联配置不会自动生成随机颜色，请为启用颜色的选项明确色值。", True)
    visited = {node["id"]}
    child, relation = node, value
    while True:
        _parent(relation, original, nested)
        parent = _parent(relation, candidate, nested)
        if parent["id"] in visited:
            reject("RELATION_CYCLE", "关联父字段不能形成循环。")
        _, parent_items = _options(parent)
        _, child_items = _options(child)
        parent_values = {item["value"] for item in parent_items}
        child_values = {item["value"] for item in child_items}
        for row in relation["relations"]:
            if row["parentOptionValue"] not in parent_values or any(selected not in child_values for selected in row["childOptionValues"]):
                reject("RELATION_OPTION_NOT_FOUND", "父子关系必须引用真实父子选项的业务 value，不能使用标签、primaryKey 或猜测值。")
        visited.add(parent["id"])
        raw = parent.get("props", {}).get("options")
        relation = raw.get("relatedParentField") if isinstance(raw, dict) else None
        if relation is None:
            break
        validate(parent, prop, relation)
        child = parent
    # Cross-node action dependencies are not part of the property helper protocol.
    independent = [node if previous.get("id") == node["id"] else previous for previous in original]
    visited = {node["id"]}
    relation = value
    while True:
        parent = _parent(relation, independent, nested)
        if parent["id"] in visited:
            reject("RELATED_PARENT_DEPENDENCY", "此关系依赖同批另一字段先解除旧关系，请先确认并应用解除，再建立新关系。")
        visited.add(parent["id"])
        raw = parent.get("props", {}).get("options")
        relation = raw.get("relatedParentField") if isinstance(raw, dict) else None
        if relation is None:
            break
        validate(parent, prop, relation)


def dependencies(prop: str) -> tuple[str, ...]:
    return ("options",) if prop == "relatedParentField" else ()


def matches(prop: str, actual: Mapping[str, Any], after: Mapping[str, Any]) -> bool:
    if prop == "relatedParentField" and (not after.get("exists") or after.get("value") is None):
        return actual.get("exists") is False
    return actual == after
