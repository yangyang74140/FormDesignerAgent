"""Construct exact fragments only after semantic planning has finished its work."""
from copy import deepcopy


def structured_entries(item, group, group_index, known, *, host=None):
    operation = item["operation"]
    if operation == "component_description" and len(group) <= 1:
        slots = {key: item[source] for key, source in (
            ("component_name", "component_name"), ("node_id", "node_id")) if item.get(source)}
        if group:
            slots["property"] = group[0]
        return [{"capability": "form.component.describe", "slots": slots}]
    if operation == "property_query" and item.get("node_id") and group:
        return [{"capability": "form.property.query", "slots": {
            "node_id": item["node_id"], "property": prop}} for prop in group]
    frozen = {entry["property"]: entry for entry in item.get("frozenOperations", [])}
    ready = (item.get("configuration_complete") is True
             or set(group) <= set(item.get("resolvedPlanProperties", [])))
    if (not ready or item.get("references")
            or not set(group) <= known.keys() | frozen.keys()):
        return None
    if operation == "create":
        from .components import OPTION_COMPONENTS
        from .creation import BASIC_PROPERTIES
        if not group_index and item["component_name"] in OPTION_COMPONENTS and "options" not in known:
            return None
        slots = {key: deepcopy(item[key]) for key in ("label", "component_name", "name")
                 if not group_index and item.get(key) is not None}
        for prop in group:
            if prop in BASIC_PROPERTIES and not group_index:
                slots[prop] = deepcopy(known[prop])
            else:
                slots.setdefault("properties", {})[prop] = deepcopy(known[prop])
        return [{"capability": "form.field.define", "slots": slots}]
    if operation == "property_changes" and item.get("node_id") and group:
        if "options" in group:
            from .host import node_index
            node = node_index((host or {}).get("currentSchema", {})).get(item["node_id"])
            if (not node or node.get("componentName") != item.get("component_name")
                    or item["component_name"] != "CascaderSelect" or item.get("target_component_name")
                    or "options" not in item.get("resolvedPlanProperties", []) or "options" not in known):
                return None
            slots = {"node_id": item["node_id"], "property": "options", "operation": "set", "value": known["options"]}
            if "options" in frozen and frozen["options"] != slots:
                return None
        return [{"capability": "form.property.change", "slots": deepcopy(frozen[prop])
                 if prop in frozen else {"node_id": item["node_id"], "property": prop,
                                         "operation": "set", "value": deepcopy(known[prop])}}
                for prop in group]
    if operation == "form_config" and group:
        return [{"capability": "form.update_form_config", "slots": {
            "payload": {"changes": {prop: deepcopy(known[prop])}}}} for prop in group]
    return None


def model_requirement_input(data, item=None):
    """An explicit shared scope enables projection; unscoped checkpoints stay lossless."""
    if "shared_requirements" not in data:
        return {"user_input": deepcopy(data["original_input"]),
                "clarification_history": deepcopy(data.get("clarificationHistory", []))}
    history = data.get("clarificationHistory", [])
    if item is not None:
        history = [entry for entry in history if entry.get("component") in (None, item["itemId"])]
    return {"shared_requirements": data["shared_requirements"],
            "clarification_history": deepcopy(history)}
