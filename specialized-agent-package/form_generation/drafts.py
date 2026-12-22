"""Canonical editable action drafts shared by field and property proposals."""

from typing import Any, Mapping

from .components import PROPERTY_COMPONENTS, get_component_rules


def component_action_display(action: str, payload: Mapping[str, Any], node: Mapping[str, Any]) -> dict[str, Any]:
    display = {"selectedByDefault": True}
    component = payload.get("componentName") if action == "form.add_component" else node.get("componentName")
    if component not in PROPERTY_COMPONENTS:
        return display
    if action == "form.add_component":
        # 基础字段已在确认表格展示，内部命名不计入额外业务配置。
        keys = [key for key in payload.get("props", {}) if key not in {"name", "label", "required", "options"}]
    elif action == "form.update_component":
        keys = payload.get("changes", {})
    elif action == "form.update_component_options":
        keys = {"options"}
    else:
        return display
    rules = get_component_rules(component)
    metadata = {key: description for key in keys if (description := rules.display_metadata(key))}
    if metadata:
        display["properties"] = metadata
    return display


def set_action_draft(
    proposal: dict[str, Any], actions: list[dict[str, Any]], *,
    mode: str, action_version: str, kind: str, title: str,
) -> None:
    if not actions:
        raise ValueError("可执行草稿至少包含一个动作")
    ids = [action["actionId"] for action in actions]
    if any(not isinstance(action_id, str) or not action_id.strip() for action_id in ids) or len(set(ids)) != len(ids):
        raise ValueError("动作 actionId 必须存在且唯一")
    known = set(ids)
    for action in actions:
        action.setdefault("dependsOn", [])
        action.setdefault("display", {"selectedByDefault": True})
        dependencies = action["dependsOn"]
        if (
            not isinstance(dependencies, list)
            or any(not isinstance(item, str) or item not in known or item == action["actionId"] for item in dependencies)
            or len(set(dependencies)) != len(dependencies)
        ):
            raise ValueError("动作依赖必须引用本批其他唯一 actionId")
    visiting, visited = set(), set()
    by_id = {action["actionId"]: action for action in actions}

    def visit(action_id: str) -> None:
        if action_id in visiting:
            raise ValueError("动作依赖不能循环")
        if action_id in visited:
            return
        visiting.add(action_id)
        for dependency in by_id[action_id]["dependsOn"]:
            visit(dependency)
        visiting.remove(action_id)
        visited.add(action_id)

    for action_id in ids:
        visit(action_id)
    proposal.update(
        mode=mode, actionVersion=action_version, actions=actions,
        presentation={"kind": kind, "title": title},
    )
