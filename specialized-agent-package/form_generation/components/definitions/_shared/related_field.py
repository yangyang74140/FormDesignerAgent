"""Shared existing-field related binding rules; components opt in explicitly."""
from copy import deepcopy

from ...common import PropertyRule
from ...validation import reject, validate_schema
from .... import related_fields


def property_rule(component):
    return PropertyRule(schema=related_fields.value_schema(component), handler_required=True,
        unvalidated_operations=("clear",), editable_after_save=True, label="选择关联表单字段",
        aliases=("关联字段", "关联表单字段"), value_format={"kind": "related-field",
            "labels": {"source": "关联来源", "field": "关联字段", "unresolved": "原有关联来源无法唯一确定"}},
        description="仅PC Flow已有字段：设置或改绑先用两轮原生澄清选择画布真实来源、再读取目标组件真实目录选字段；"
            "解除使用clear，无value。新增/copy/unset/reset暂不支持；来源按sourceNodeId固定，不从类型猜第一个，"
            "节点绑定与表单relatedFields由宿主原子同步。")


def prepare_property_plan(item):
    if item["operation"] != "property_changes" or item.get("related_field_operation") != "clear":
        return
    if any(entry["property"] == "relatedField" for entry in item.get("confirmed", [])):
        reject("RELATED_OPERATION_CONFLICT", "解除关联不应同时指定新的关联字段。")
    operation = {"node_id": item["node_id"], "property": "relatedField", "operation": "clear"}
    frozen = item.setdefault("frozenOperations", [])
    if operation not in frozen:
        frozen.append(operation)


def clear(node, prop):
    return {"exists": False}


def normalize_copy(prop, value):
    reject("OPERATION_UNSUPPORTED", "关联字段仅支持设置、改绑与解除关联，不支持复制。")


def validate(node, prop, value):
    validate_schema(value, related_fields.value_schema(node["componentName"]))
    return True


def simulate(node, prop, after):
    if after["exists"]:
        node.setdefault("props", {})[prop] = deepcopy(after["value"])
    else:
        node.setdefault("props", {}).pop(prop, None)
    return ["由宿主原子同步节点绑定与表单关联映射；不读取业务记录，保存独立"]


def validate_handler(prop, definition):
    if definition.get("handlerId") != "related-field.v1":
        reject("MISSING_COMPOUND_HANDLER", "关联字段缺少本轮真实专用处理器。")


def validate_compound(node, prop, value, original, candidate):
    source_id = value["sourceNodeId"]
    before = next((source for source in original if source["id"] == source_id), None)
    after = next((source for source in candidate if source["id"] == source_id), None)
    if before is None or before != after:
        reject("CHANGE_OVERLAP", "关联来源在同批中被修改或重建，不能沿用原字段目录。")


def simulate_transaction(node, prop, after, definition, original, candidate, context, candidate_schema):
    validate_handler(prop, definition)
    if after["exists"]:
        related_fields.validate_binding(node, after["value"], context["currentSchema"],
            getattr(context, "related_metadata", {}))
    related_fields.simulate_binding(node, after, context, candidate_schema)
