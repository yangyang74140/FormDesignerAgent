"""Resolve model-identified requirements before loading component rule details."""
from copy import deepcopy
from typing import Any, Mapping

from .components import PROPERTY_COMPONENTS, get_component_rules
from .components.validation import Rejected, validate_schema
from .host import node_index, target_node_id
from .model_context import requirement_context

_CAPABILITY = "form.requirements.analyze"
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
        "knowledge_only": {"type": "boolean", "description": "仅询问组件或属性的规则与含义时为true。生成表单提案、修改字段、读取当前值、撤销均为false，即使只生成待确认提案也不是知识说明。"},
    }}


class KnowledgeScopeMismatch(ValueError):
    """The final IR conflicts with the read-only requirement scope."""


def resolve_scope(value: Any, context: Mapping[str, Any]) -> dict[str, Any]:
    validate_schema(value, _SCOPE_SCHEMA)
    scope = deepcopy(value)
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


async def analyze_requirements(step_context: Any, host: Mapping[str, Any], user_input: Any, *,
                               retry_knowledge_scope: bool = False) -> Any:
    def compile_scope(ir_payload: Any, context: Any) -> dict[str, Any]:
        try:
            if (not isinstance(ir_payload, dict) or set(ir_payload) != {"capability", "slots"}
                    or ir_payload.get("capability") != _CAPABILITY):
                raise ValueError("需求分析必须使用已声明的单项能力。")
            return {"status": "completed", "output": {"requirement_scope": resolve_scope(ir_payload.get("slots"), host)}}
        except (Rejected, ValueError, TypeError) as error:
            return {"status": "failed", "error_code": "form_requirement_analysis_failed", "summary": str(error)}

    return await step_context.native_capability.generate(
        task="分析本次表单业务需求涉及的组件、已有节点与语义属性，只选择后续需要读取的本地规则范围，不生成提案或执行动作。",
        input_data={"user_input": deepcopy(user_input), "host_index": requirement_context(host)},
        allowed_capabilities=[{"capability": _CAPABILITY,
            "semantics": "识别原始需求的完整规则范围；选中节点不是默认唯一目标，复制、关联、相对位置和引用来源均须包含。",
            "slots_schema": deepcopy(_SCOPE_SCHEMA)}],
        compiler=compile_scope, output_type="internal",
        prompt_rules=[
            "默认表单业务域，生成学生表指表单，不分析SQL、Excel或输出格式。",
            "只输出{capability,slots}；components使用索引中的组件键，properties使用组件键和用户所指的属性中文名或已知语义键；node_ids只用真实索引身份。",
            "已有字段先从真实节点确定组件类型，再用该组件的 propertyIndex 匹配需求。propertyIndex 的键是语义键，值依次是面板名和识别别名；匹配后在 properties 中填写语义键。索引只用于识别，不代表授权。",
            "表单容器的列数、行高、全局标题设置、背景、边框和布局间距等通过host_index.formPropertyIndex识别，填入form_properties；不放进字段properties，不伪造容器nodeId，不展开改写所有字段。全局与字段局部配置分开识别，明确要求均保留；未知表单配置也原样列入form_properties供后续拒绝。标题前后缀只对指定字段生效时，真实范围节点一并填node_ids。",
            "用户可能只说目标结果，没有说面板名称。也要列出实现该结果所涉及的属性，例如只允许某类文件或指定生效的文件后缀都涉及上传格式。具体值和依赖由后续规则处理。",
            "保留所有明确要求，未知组件或属性也原样列入范围供后续拒绝，不因未支持而省略。不要把规则范围选择当作属性授权或用户确认。",
            "新建选择需求涉及的实际组件；存在组件歧义时包含合理候选，不默认给所有请求加载全部组件。已有修改根据真实节点类型选择，不按标题猜类型。",
            "已有画布上只要求新增字段但未说明标题和类型时，可以留空组件范围。后续仅在字段澄清草稿中使用本轮可新增的基础组件作为候选，不能直接生成新增动作。",
            "现有字段标题/必填/选项等也列入properties。复制源的组件与来源属性也列入properties。复制源、关联父字段、时间/编号引用源、相对位置锚点、待删除/移动/转换节点均列入node_ids；不要只保留当前选中节点。",
            "仅询问有哪些组件或属性的规则、含义时使用 knowledge_only=true；说明范围不授权读取当前值。",
            "生成或新建表单、生成待确认的字段配置方案、增删改字段、读取当前值、撤销，以及这些任务所需的澄清，均使用 knowledge_only=false。只生成提案、不立即应用，不等于知识说明。结合原始需求与澄清回答，不遗漏前面约束。",
            *(["上次按知识说明分析，但生成结果超出了只读范围。请重新阅读原始请求和澄清回答，独立判断知识说明、表单提案或当前值查询，并重新选择完整规则范围；不要照搬上一轮判断。"]
              if retry_knowledge_scope else []),
        ],
        examples=[
            {"input": "生成学生信息表单，字段有学号、姓名、性别、班级、入学日期", "output": {"capability": _CAPABILITY, "slots": {
                "components": ["Input", "Radio.Group", "DatePicker"], "properties": [], "node_ids": [], "knowledge_only": False}}},
            {"input": "把姓名设为必填", "output": {"capability": _CAPABILITY, "slots": {
                "components": ["Input"], "properties": [{"component_name": "Input", "property": "必填"}],
                "node_ids": ["索引中姓名字段的真实nodeId"], "knowledge_only": False}}},
            {"input": "将表单改成三列，所有标题前加★", "output": {"capability": _CAPABILITY, "slots": {
                "components": [], "properties": [], "node_ids": [],
                "form_properties": ["columns", "titlePrefix"], "knowledge_only": False}}},
            {"input": "把合同文件的上传大小上限设为200MB，只允许Word文件，按钮文案改为上传合同",
             "output": {"capability": _CAPABILITY, "slots": {
                 "components": ["Upload"], "properties": [
                     {"component_name": "Upload", "property": "uploadSizeLimit"},
                     {"component_name": "Upload", "property": "uploadFormat"},
                     {"component_name": "Upload", "property": "buttonText"},
                 ], "node_ids": ["索引中合同文件字段的真实nodeId"], "knowledge_only": False}}},
            {"input": "日期组件支持哪些配置", "output": {"capability": _CAPABILITY, "slots": {
                "components": ["DatePicker"], "properties": [], "node_ids": [], "knowledge_only": True}}},
        ],
    )


def validate_ir_scope(ir_payload: Any, scope: Mapping[str, Any], context: Mapping[str, Any]) -> None:
    """The final model cannot use rule details it did not request."""
    items = ir_payload.get("plan_items", []) if isinstance(ir_payload, dict) else []
    if scope.get("knowledge_only"):
        if any(item.get("capability") not in {"proposal.begin", "proposal.unsupported", "proposal.no_change", "proposal.needs_clarification", "form.component.describe"} for item in items if isinstance(item, dict)):
            raise KnowledgeScopeMismatch("知识说明范围不能生成画布操作或当前值查询。")
        if any(item.get("capability") == "proposal.begin" and item.get("slots", {}).get("result_kind") != "component_description" for item in items if isinstance(item, dict)):
            raise KnowledgeScopeMismatch("知识说明范围只能编译component_description。")
        if any(set(item.get("slots", {})) & {"field_draft", "field_requirements"} for item in items if isinstance(item, dict)):
            raise KnowledgeScopeMismatch("知识说明范围不能冻结可写字段草稿。")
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
                    if key in {"nodeId", "fieldId", "containerId", "sourceFieldId", "targetFieldId", "fieldRef", "anchorNodeId", "node_id", "source_node_id"}:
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
            require_component(slots.get("component_name"))
        if capability.startswith("form.") and isinstance(slots.get("payload"), dict):
            payload = slots["payload"]
            require_component(payload.get("componentName") or payload.get("targetComponentName"))
            if capability != "form.update_form_config":
                require_node(target_node_id(payload, context))
        draft = slots.get("field_draft", {})
        if isinstance(draft, dict) and draft:
            fields, groups = draft.get("fields", []), draft.get("groups", [])
            from .field_clarification import available_components

            basic_slots = {"client_ref", "label", "name", "component_name", "required", "placeholder", "options", "unset"}
            semantics = {group.get("field") for group in groups
                         if isinstance(group, dict) and group.get("slot") == "semantics" and type(group.get("field")) is int}
            specialized = {group.get("field") for group in groups
                           if isinstance(group, dict) and group.get("property") and type(group.get("field")) is int}
            specialized.update(index for index, field in enumerate(fields)
                               if isinstance(field, dict) and set(field) - basic_slots)
            basic_candidates = set(available_components(context)) if (
                capability == "proposal.needs_clarification" and slots.get("clarification_kind") in {None, "field_addition"}
            ) else set()

            def require_draft_component(field, index):
                component = field.get("component_name")
                if (index in semantics and index not in specialized and isinstance(component, str)
                        and component in basic_candidates and set(field) <= basic_slots):
                    return
                require_component(component)

            for index, field in enumerate(fields):
                if isinstance(field, dict):
                    require_draft_component(field, index)
            for group in groups:
                for option in group.get("options", []) if isinstance(group, dict) else []:
                    if isinstance(option, dict) and isinstance(option.get("patch"), dict):
                        index = group.get("field")
                        require_draft_component(option["patch"], index if group.get("slot") == "semantics" and type(index) is int else None)
        requirements = slots.get("field_requirements", {})
        if isinstance(requirements, dict):
            for field in requirements.get("fields", []):
                if isinstance(field, dict):
                    require_component(field.get("component_name"))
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
