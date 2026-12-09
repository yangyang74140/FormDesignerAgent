"""Validate and simulate the cross-field effects of numeric option migration."""

from copy import deepcopy

from ...validation import reject


def _has_formula(value):
    if isinstance(value, dict):
        return any("formula" in key.lower() and bool(child) or _has_formula(child)
                   for key, child in value.items())
    return isinstance(value, list) and any(_has_formula(child) for child in value)


def simulate_transaction(node, prop, after, definition, original, candidate, context):
    if prop != "options" or definition.get("handlerId") != "option-patches.v2":
        return
    from . import choice, choice_relations
    from ....conversion import assert_no_replacement_references
    from ....host import CapabilityUnavailable
    from ....persistence import binding_state
    from ....properties import _definition, _operation_allowed, _policy

    previous = next(item for item in original if item["id"] == node["id"])
    raw, old_items = choice.read_options(previous)
    expected, mapping, _ = choice.numeric_option_values(
        old_items, raw.get("nextValueSeed", 1) if isinstance(raw, dict) else 1)
    if not mapping:
        return
    if binding_state(previous, context) not in ("unbound", "temporary"):
        reject("SAVED_OPTION_VALUE_LOCKED", "已入库或入库状态不明确的选项不能改码，需要先处理真实数据迁移。")
    if previous.get("props", {}).get("defaultValueConfig") == "formula" or _has_formula(previous.get("props", {})):
        reject("OPTION_VALUE_REFERENCE_UNSUPPORTED", "字段包含公式，当前无法安全迁移其选项保存值。")
    reference_context = deepcopy(context)
    for field in reference_context["currentSchema"]["fields"]:
        options = field.get("props", {}).get("options")
        if isinstance(options, dict):
            options.pop("relatedParentField", None)
    try:
        assert_no_replacement_references(previous, reference_context)
    except CapabilityUnavailable as error:
        raise CapabilityUnavailable("OPTION_VALUE_REFERENCE_UNSUPPORTED", "存在尚不能安全迁移的字段、公式或联动引用，不能改写选项保存值。") from error
    if [item["value"] for item in choice.read_options(node)[1]] != [item["value"] for item in expected]:
        reject("OPTION_IDENTITY_CHANGED", "选项改码结果与当前完整快照的确定性编码不一致。")
    for old_child in original:
        options = old_child.get("props", {}).get("options")
        relation = options.get("relatedParentField") if isinstance(options, dict) else None
        if not isinstance(relation, dict):
            continue
        parent_changed = relation.get("parentComponentId") == node["id"]
        child_changed = old_child["id"] == node["id"]
        if not parent_changed and not child_changed:
            continue
        choice_relations.validate_compound(old_child, "relatedParentField", relation, original, original)
        child = next(item for item in candidate if item["id"] == old_child["id"])
        current = child["props"]["options"]["relatedParentField"]
        updated = deepcopy(current)
        for row in updated["relations"]:
            if parent_changed:
                row["parentOptionValue"] = mapping.get(row["parentOptionValue"], row["parentOptionValue"])
            if child_changed:
                row["childOptionValues"] = [mapping.get(value, value) for value in row["childOptionValues"]]
        if updated != current:
            if binding_state(old_child, context) not in ("unbound", "temporary"):
                reject("SAVED_OPTION_VALUE_LOCKED", "关联字段已入库或状态不明确，不能同步改写其选项引用。")
            relation_definition = _definition(old_child, "relatedParentField", context["capabilities"], context)
            _operation_allowed(relation_definition, "set")
            _policy(old_child, "relatedParentField", relation_definition, context)
            child["props"]["options"]["relatedParentField"] = updated
            choice_relations.validate_compound(child, "relatedParentField", updated, original, candidate)
