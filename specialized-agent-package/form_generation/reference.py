"""Render component rule explanations without querying or authorizing canvas values."""
from __future__ import annotations

from copy import deepcopy
import json
from typing import Any, Mapping

from .components import COMPONENT_ALIASES, COMPONENT_LABELS, FIELD_COMPONENTS, PROPERTY_COMPONENTS, get_component_rules
from .components.validation import Rejected, reject, validate_schema
from .host import node_index

DESCRIPTION_KIND = "component_description"
DESCRIPTION_CAPABILITY = "form.component.describe"


def reference_capabilities() -> list[dict[str, Any]]:
    return [{
        "capability": DESCRIPTION_CAPABILITY,
        "semantics": "介绍已登记组件、组件全部属性或单项属性规则。省略组件列出组件；property 省略列出全部属性。不是当前值查询，不读取 resolvedProperties，不生成动作。",
        "slots_schema": {
            "type": "object", "additionalProperties": False,
            "properties": {
                "component_name": {"type": "string", "minLength": 1},
                "property": {"type": "string", "minLength": 1},
                "use_selection": {"type": "boolean"},
                "node_id": {"type": "string", "minLength": 1},
            },
        },
    }]


def component_reference_index() -> list[dict[str, Any]]:
    return [{"componentName": name, "label": COMPONENT_LABELS[name],
             "aliases": [alias for alias, component in COMPONENT_ALIASES.items() if component == name and alias not in (name, COMPONENT_LABELS[name])],
             "fieldGenerationRegistered": name in FIELD_COMPONENTS,
             "componentCategory": get_component_rules(name).creation_category if name in PROPERTY_COMPONENTS else "field",
             "propertyRulesRegistered": name in PROPERTY_COMPONENTS,
             "creationRegistered": name in FIELD_COMPONENTS} for name in COMPONENT_LABELS]


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _property_description(component: str, prop: str) -> str:
    rules = get_component_rules(component)
    rule = rules.properties[prop]
    details = []
    storage = rules.property_storage(prop)
    if storage:
        details.append(f"存储映射 {storage}")
    if rule.schema:
        details.append(f"类型与约束 {_json(rule.schema)}")
    else:
        details.append("按组件专用结构校验，不是任意 JSON")
    if rule.options:
        details.append("选项：" + "、".join(f"{label}={_json(value)}" for value, label in rule.options))
    if rule.has_default:
        details.append(f"规则默认值 {_json(rule.default)}")
    if rule.has_reset:
        details.append(f"规则重置值 {_json(rule.reset)}")
    if rule.prerequisite:
        details.append(f"配置依赖 {rule.prerequisite} 开启")
    for dependency in rules.dependencies(prop):
        if dependency != rule.prerequisite:
            details.append(f"依赖 {dependency} 的最终配置")
    if rule.saved_lock:
        details.append("已保存字段受保存锁限制")
    if rule.handler_required:
        details.append("写入需宿主专用处理器及有界值结构")
    if rule.description:
        details.append(rule.description)
    return f"- {rule.label or prop}（`{prop}`）：" + "；".join(details) + "。"


def _component(slots: Mapping[str, Any], context: Mapping[str, Any]) -> str | None:
    name = slots.get("component_name")
    if name is not None:
        name = COMPONENT_ALIASES.get(name, name)
        matches = [key for key, label in COMPONENT_LABELS.items() if name in (key, label)]
        if len(matches) != 1:
            reject("UNSUPPORTED_COMPONENT", f"Agent 尚未登记组件 {name}，不能推测其属性。")
        name = matches[0]
    targets = []
    if "node_id" in slots:
        targets.append(slots["node_id"])
    if slots.get("use_selection"):
        targets.append(context.get("selection", {}).get("nodeId"))
    if targets:
        nodes = node_index(context.get("currentSchema", {}))
        if any(target not in nodes for target in targets) or len(set(targets)) != 1:
            reject("TARGET_REQUIRED", "请明确需要介绍的组件类型或选择一个组件。", True)
        selected_name = nodes[targets[0]].get("componentName")
        if name is not None and name != selected_name:
            reject("TARGET_REQUIRED", "指定组件类型与目标组件不一致，请明确需要介绍哪一种组件。", True)
        if selected_name not in COMPONENT_LABELS:
            reject("UNSUPPORTED_COMPONENT", "目标组件尚未登记说明规则，不能推测其属性。")
        name = selected_name
    return name


def compile_component_description(items: list, context: Mapping[str, Any], base: Mapping[str, Any]) -> dict[str, Any]:
    proposal = deepcopy(dict(base))
    try:
        work = [item for item in items if item.get("capability") != "proposal.begin"]
        if len(work) != 1 or work[0].get("capability") != DESCRIPTION_CAPABILITY:
            reject("INVALID_COMPONENT_DESCRIPTION", "组件说明必须独立查询，不能混入当前值查询、修改或其他动作。")
        slots = work[0].get("slots")
        validate_schema(slots, reference_capabilities()[0]["slots_schema"])
        component = _component(slots, context)
        if component is None:
            if "property" in slots:
                reject("TARGET_REQUIRED", "请明确要了解哪一种组件的属性。", True)
            lines = [f"Agent 已登记以下 {len(COMPONENT_LABELS)} 种组件；其中 {len(FIELD_COMPONENTS)} 种支持基础字段生成，{len(PROPERTY_COMPONENTS)} 类有属性规则："]
            lines.extend(f"- {label}（`{name}`）：" + ("已登记属性规则" if name in PROPERTY_COMPONENTS else "仅基础字段生成")
                         + ("；当前未登记基础字段生成" if name not in FIELD_COMPONENTS else "") for name, label in COMPONENT_LABELS.items())
        elif component not in PROPERTY_COMPONENTS:
            if "property" in slots:
                reject("UNSUPPORTED_PROPERTY", f"{COMPONENT_LABELS[component]}尚未登记属性规则，不能推测可配置项。")
            lines = [f"{COMPONENT_LABELS[component]}（`{component}`）已登记基础字段生成；尚未登记属性规则，不能提供完整可配置项。"]
        else:
            rules = get_component_rules(component)
            properties = list(rules.properties)
            if "property" in slots:
                prop = rules.canonical_property(slots["property"])
                if prop in {"name", "id", "identifiers"}:
                    properties = []
                elif prop not in properties:
                    reject("UNSUPPORTED_PROPERTY", f"{COMPONENT_LABELS[component]}尚未登记属性 {slots['property']} 的说明规则。")
                else:
                    properties = [prop]
            lines = [f"{COMPONENT_LABELS[component]}（`{component}`）的 Agent 已登记属性规则如下："]
            lines.extend(_property_description(component, prop) for prop in properties)
            if component not in FIELD_COMPONENTS:
                lines.append("此组件当前仅登记属性规则，未登记基础字段生成；不能通过 form.field.define 新增。")
            lines.append("数据库字段名称 `name`、`id` 和 `identifiers` 是身份信息：新增 name 受命名规则约束，已有字段身份不能通过普通属性修改。")
        lines.append("以上是 Agent 已登记规则，不保证覆盖设计器全部组件或面板项，也不表示宿主本轮已授权。新增、修改、当前值读取仍分别检查真实 capabilities、节点策略、端、布局及处理器；属性操作目前仅支持 PC Flow。此回答不读取当前属性值，不修改或保存表单。")
        proposal.update(status="no_change", summary="\n\n".join(lines), diagnostics=[])
    except Rejected as error:
        proposal.update(status="needs_clarification" if error.clarify else "unsupported", summary=error.message,
                        diagnostics=[{"code": error.code, "message": error.message}])
        if error.clarify:
            proposal.update(question=error.message, clarificationKind="target")
    return proposal
