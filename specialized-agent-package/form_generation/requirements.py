"""Resolve model-identified requirements before loading component rule details."""
from copy import deepcopy
from typing import Any, Mapping

from .components import PROPERTY_COMPONENTS, get_component_rules
from .components.validation import Rejected, validate_schema
from .host import node_index, target_node_id
from .components.definitions._shared.choice import default_choice_component
_SCOPE_SCHEMA = {"type": "object", "additionalProperties": False,
    "required": ["components", "properties", "node_ids"], "properties": {
        "components": {"type": "array", "maxItems": 64, "uniqueItems": True, "items": {"type": "string", "minLength": 1}},
        "properties": {"type": "array", "maxItems": 128, "items": {
            "type": "object", "additionalProperties": False, "required": ["component_name", "property"],
            "properties": {"component_name": {"type": "string", "minLength": 1}, "property": {"type": "string", "minLength": 1}}}},
        "node_ids": {"type": "array", "maxItems": 128, "uniqueItems": True, "items": {"type": "string", "minLength": 1}},
        "form_properties": {"type": "array", "maxItems": 64, "uniqueItems": True,
                            "items": {"type": "string", "minLength": 1},
                            "description": "表单容器根级配置的语义键或面板中文名，不是字段组件属性。"},
        "proposal_kinds": {"type": "array", "minItems": 1, "maxItems": 7, "uniqueItems": True,
                           "items": {"type": "string", "enum": ["form_fields", "form_actions", "form_changes",
                                     "property_changes", "property_query", "property_undo", "component_description"]},
                           "description": "原始完整需求涉及的提案种类；混合请求须保留全部操作，不确定时省略并使用完整生成路径。"},
        "knowledge_only": {"type": "boolean", "description": "仅询问组件或属性的规则与含义时为true。生成表单提案、修改字段、读取当前值、撤销均为false，即使只生成待确认提案也不是知识说明。"},
        "base_proposal_id": {"type": "string", "minLength": 1,
                             "description": "仅用户承接本轮proposalDraft时填其真实proposalId；新需求或修改已应用画布时省略。"},
    }}


def resolve_scope(value: Any, context: Mapping[str, Any]) -> dict[str, Any]:
    validate_schema(value, _SCOPE_SCHEMA)
    scope = deepcopy(value)
    if scope.get("base_proposal_id"):
        from .proposal_revision import action_item, pending_proposal
        proposal = pending_proposal(context, scope["base_proposal_id"])
        if scope.get("knowledge_only"):
            raise ValueError("草稿续改不能标记为只读知识说明")
        for action in proposal["actions"]:
            item = action_item(action)
            payload = action["payload"]
            if payload.get("componentName") and payload["componentName"] not in scope["components"]:
                scope["components"].append(payload["componentName"])
            node_id = payload.get("nodeId") or payload.get("fieldId")
            if node_id and node_id not in scope["node_ids"]:
                scope["node_ids"].append(node_id)
            source = payload.get("sourceNodeId")
            if payload.get("componentName") == "Input" and payload.get("property") == "relatedField":
                value = payload.get("value")
                source = value.get("sourceNodeId") if isinstance(value, Mapping) else source
            if source and source not in scope["node_ids"]:
                scope["node_ids"].append(source)
            if item["capability"] == "form.property.change":
                scope["properties"].append({"component_name": payload["componentName"], "property": payload["property"]})
            elif item["capability"] == "form.update_form_config":
                scope.setdefault("form_properties", []).extend(payload["changes"])
    nodes = node_index(context.get("currentSchema", {}))
    if set(scope["node_ids"]) - set(nodes):
        raise ValueError("需求分析引用了不存在的节点，不能猜测身份。")
    if "form_properties" in scope:
        from .form_config import canonical_property
        scope["form_properties"] = sorted({canonical_property(prop) for prop in scope["form_properties"]})
        form_props = context.get("currentSchema", {}).get("props", {})
        if isinstance(form_props, Mapping):
            scope_nodes = set(scope["node_ids"])
            for prop in set(scope["form_properties"]) & {"titlePrefix", "titleSuffix"}:
                current = form_props.get(prop)
                ids = current.get("fieldIds", []) if isinstance(current, Mapping) else []
                if isinstance(ids, list):
                    scope_nodes.update(node_id for node_id in ids if isinstance(node_id, str) and node_id in nodes)
            scope["node_ids"] = sorted(scope_nodes)
    names = set(scope["components"])
    names.update(nodes[node_id].get("componentName") for node_id in scope["node_ids"])
    requested = set()
    for item in scope["properties"]:
        component, prop = item["component_name"], item["property"]
        names.add(component)
        if component in PROPERTY_COMPONENTS:
            rules = get_component_rules(component)
            try:
                prop = rules.canonical_property(prop)
            except Rejected as error:
                if not error.clarify:
                    raise
                requested.add((component, prop))
                continue
            pending = [prop]
            while pending:
                candidate = pending.pop()
                if (component, candidate) in requested:
                    continue
                requested.add((component, candidate))
                if candidate in rules.properties:
                    pending.extend(rules.dependencies(candidate))
        else:
            requested.add((component, prop))
    scope["components"] = sorted(name for name in names if isinstance(name, str))
    scope["properties"] = [{"component_name": component, "property": prop} for component, prop in sorted(requested)]
    return scope


def validate_ir_scope(ir_payload: Any, scope: Mapping[str, Any], context: Mapping[str, Any]) -> None:
    """The final model cannot use rule details it did not request."""
    items = ir_payload.get("plan_items", []) if isinstance(ir_payload, dict) else []
    begin = next((item for item in items if isinstance(item, dict) and item.get("capability") == "proposal.begin"), None)
    if begin is not None:
        revision = begin.get("slots", {}).get("draft_revision")
        if revision is not None:
            if not isinstance(revision, Mapping) or revision.get("proposal_id") != scope.get("base_proposal_id"):
                raise ValueError("续改必须使用需求分析已选择并冻结的草稿版本。")
            from .proposal_revision import revision_items
            _, _, work = revision_items(begin["slots"], items, context)
            items = [{"capability": "proposal.begin", "slots": {"result_kind": "form_changes"}}, *work]
        elif scope.get("base_proposal_id"):
            raise ValueError("本轮正在续改待确认草稿，不能遗漏原草稿后另生成部分建议。")
    nodes = node_index(context.get("currentSchema", {}))
    allowed_nodes = set(scope["node_ids"])
    allowed_components = set(scope["components"])
    allowed_properties = {(item["component_name"], item["property"]) for item in scope["properties"]}
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("slots"), dict):
            continue
        capability, slots = item.get("capability", ""), item["slots"]
        def require_component(name):
            if isinstance(name, str) and name and name not in allowed_components:
                raise ValueError("最终请求使用了需求分析未加载的组件规则。")

        def require_node(node_id):
            if isinstance(node_id, str) and node_id in nodes and node_id not in allowed_nodes:
                raise ValueError("最终请求使用了需求分析未读取的真实节点。")

        def references(value):
            if isinstance(value, dict):
                for key, child in value.items():
                    if key in {"nodeId", "fieldId", "containerId", "sourceFieldId", "targetFieldId", "fieldRef", "anchorNodeId", "sourceNodeId", "node_id", "source_node_id"}:
                        if isinstance(child, str):
                            require_node(child)
                    elif key in {"useSelection", "use_selection"} and child is True:
                        require_node(context.get("selection", {}).get("nodeId"))
                    elif key != "value" or capability not in {"form.property.change", "form.property.query"}:
                        references(child)
                if value.get("kind") == "relative":
                    matches = [node for node in nodes.values() if all(
                        value[key] in values for key, values in {
                            "anchorName": {node.get("props", {}).get("name")},
                            "anchorLabel": {node.get("props", {}).get("label"), node.get("fieldTitle")},
                        }.items() if key in value)]
                    if ("anchorName" in value or "anchorLabel" in value) and len(matches) == 1:
                        require_node(matches[0]["id"])
            elif isinstance(value, list):
                for child in value:
                    references(child)

        references(slots)
        if capability == "form.property.change" and slots.get("property") == "relatedField":
            value = slots.get("value")
            if isinstance(value, dict):
                require_node(value.get("sourceNodeId"))
        if capability == "form.update_form_config":
            from .form_config import canonical_property
            changes = slots.get("payload", {}).get("changes", {})
            if isinstance(changes, dict) and any(
                    canonical_property(prop) not in scope.get("form_properties", []) for prop in changes):
                raise ValueError("最终表单配置请求超出需求分析已加载的表单属性规则范围。")
            if isinstance(changes, dict):
                for prop, value in changes.items():
                    if canonical_property(prop) in {"titlePrefix", "titleSuffix"} and isinstance(value, dict):
                        for node_id in value.get("fieldIds", []) if isinstance(value.get("fieldIds"), list) else []:
                            require_node(node_id)
        if capability == "form.field.define":
            require_component(slots.get("component_name") or default_choice_component(slots))
        if capability.startswith("form.") and isinstance(slots.get("payload"), dict):
            payload = slots["payload"]
            require_component(payload.get("componentName") or payload.get("targetComponentName"))
            if capability != "form.update_form_config":
                require_node(target_node_id(payload, context))
        if capability not in {"form.property.change", "form.property.query"}:
            continue
        from .properties import _target
        try:
            node = _target(slots, list(nodes.values()), context)
        except Rejected:
            continue  # The authoritative compiler renders target clarification.
        require_node(node["id"])
        component = node.get("componentName")
        prop = slots.get("property")
        if component in PROPERTY_COMPONENTS and isinstance(prop, str):
            prop = get_component_rules(component).canonical_property(prop)
        if (component, prop) not in allowed_properties:
            raise ValueError("最终属性请求超出需求分析已加载的属性规则范围。")
        if component in PROPERTY_COMPONENTS and get_component_rules(component).uses_canvas_references(prop):
            references(slots.get("value"))
        source = nodes.get(slots.get("source_node_id"))
        if source:
            source_component = source.get("componentName")
            source_prop = slots.get("source_property", prop)
            if source_component in PROPERTY_COMPONENTS and isinstance(source_prop, str):
                source_prop = get_component_rules(source_component).canonical_property(source_prop)
            if (source_component, source_prop) not in allowed_properties:
                raise ValueError("复制来源属性未在本轮需求分析中读取。")
