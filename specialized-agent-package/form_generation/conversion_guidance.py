"""Frozen business confirmation and property completion for component conversions."""

from copy import deepcopy
from types import SimpleNamespace

from .completion import _digest
from .components import COMPONENT_LABELS, OPTION_COMPONENTS, get_component_rules
from .components.validation import Rejected, validate_schema
from .conversion import CONVERSION_QUESTIONS, conversion_definition
from .creation import property_label
from .host import CapabilityUnavailable, require_component, target_node_id

MAX_QUESTIONS = 120


def _entries(ir):
    items = ir.get("plan_items", [ir])
    return [(index, item["slots"]["payload"]) for index, item in enumerate(items)
            if item.get("capability") == "form.convert_component"]


def _node(host, node_id):
    return next(node for node in host["currentSchema"]["fields"] if node["id"] == node_id)


def _question(host, payload, prop):
    node = _node(host, target_node_id(payload, host))
    component = payload.get("componentName", payload.get("targetComponentName"))
    label = payload.get("props", {}).get("label") or node.get("props", {}).get("label") or "当前字段"
    intro = f'“{label}”将转换为{COMPONENT_LABELS[component]}。'
    if prop == "confirm":
        from .field_questions import describe_options
        options = payload.get("props", {}).get("options")
        if component == "CascaderSelect" and options:
            roots = options["dataSource"]

            def leaves(items):
                return sum(leaves(item["children"]) if item.get("children") else 1 for item in items)

            detail = f"\n目标数据源：{len(roots)}项顶层、{leaves(roots)}项叶节点，保留逐级省市关系。"
        else:
            detail = f"\n目标选项：{describe_options(options)}。" if options else ""
        return intro + detail + "\n将按目标规则迁移同名配置；确认后才生成待应用提案。是否继续？"
    if prop == "rows":
        return intro + "\n输入框显示多少行？"
    if prop == "options":
        if component == "CascaderSelect":
            return intro + "\n请说明需要哪些上级和对应下级选项，或明确允许AI推荐完整层级；不能只提供平面选项。"
        return intro + "\n有哪些真实选项？请填写选项名称，例如“同意、拒绝”；保存值自动使用不重复的数字编码。已有数字编码可按“同意=1”填写。"
    if prop == "label":
        return intro + "\n字段标题是什么？"
    return intro + f"\n请确认{property_label(component, prop)}。"


def _state(ir, host, decisions):
    if decisions is not None:
        state = deepcopy(decisions)
        if state["hostFingerprint"] != _digest(host):
            raise ValueError("画布或转换授权已变化，请基于最新上下文重新发起转换。")
        state["ir"] = deepcopy(ir)
        return state
    state = {"ir": deepcopy(ir), "hostFingerprint": _digest(host),
             "confirmed": [], "deferred": {}, "round": 0}
    state["draftId"] = "conversion-" + _digest(state)[:24]
    return state


def freeze_conversion(ir, host, *, error=None, pending=None, decisions=None, result=None):
    from .proposal import _compile_form_proposal

    state = _state(ir, host, decisions)
    if error is not None:
        matches = [(index, payload) for index, payload in _entries(ir)
                   if target_node_id(payload, host) == error.node_id]
        if len(matches) != 1:
            raise ValueError("待澄清转换不能唯一定位。")
        pending = {"index": matches[0][0], "property": error.property_name}
    index, prop = pending["index"], pending["property"]
    payload = state["ir"].get("plan_items", [state["ir"]])[index]["slots"]["payload"]
    question = _question(host, payload, prop)
    if error and error.code == "CONVERSION_PROPERTY_CONDITION_REQUIRED":
        question += "\n" + str(error)
    if result is None:
        result = _compile_form_proposal({"capability": "proposal.needs_clarification", "slots": {
            "question": question, "summary": "转换配置尚未确认，未生成可执行变更。",
            "clarification_kind": "other", "code": error.code if error else "CONVERSION_CONFIRMATION_REQUIRED",
        }}, host)
    result = deepcopy(result)
    proposal = result["output"]["form_proposal"]
    for key in ("actions", "presentation", "mode", "actionVersion"):
        proposal.pop(key, None)
    state["pending"] = pending
    proposal.update(status="needs_clarification", proposalId=state["draftId"],
                    clarificationKind="component_conversion", conversionGuidance=state,
                    question=question, summary="请确认组件转换及待补充配置。")
    proposal["diagnostics"] = [{"code": error.code if error else "CONVERSION_CONFIRMATION_REQUIRED",
                                "message": question}]
    return result


def require_conversion_guidance(ir, context, result, decisions=None, *, _normalized_context=None):
    proposal = result["output"]["form_proposal"]
    if proposal["status"] != "ready":
        return result
    entries = _entries(ir)
    if not entries:
        return result
    from .proposal import normalize_host_context
    host = normalize_host_context(context) if _normalized_context is None else _normalized_context
    state = _state(ir, host, decisions)
    actions = [action for action in proposal.get("actions", []) if action["action"] == "form.convert_component"]
    for (index, payload), action in zip(entries, actions):
        component = action["payload"]["componentName"]
        source = _node(host, target_node_id(payload, host))
        if (source["componentName"] in OPTION_COMPONENTS or component in OPTION_COMPONENTS) and index not in state["confirmed"]:
            frozen = freeze_conversion(ir, host, pending={"index": index, "property": "confirm"},
                                       decisions=state, result=result)
            frozen["output"]["form_proposal"]["question"] = _question(host, action["payload"], "confirm")
            return frozen
        definitions = require_component(component, host["capabilities"]).get("properties", {})
        for prop in CONVERSION_QUESTIONS.get(component, {}):
            if (prop not in action["payload"]["props"]
                    and prop not in state["deferred"].get(source["id"], [])
                    and isinstance(definitions.get(prop), dict)
                    and definitions[prop].get("supported") is not False
                    and definitions[prop].get("writable") is not False
                    and "set" in definitions[prop].get("operations", [])):
                conversion_definition(component, prop, host)
                return freeze_conversion(ir, host, pending={"index": index, "property": prop},
                                         decisions=state, result=result)
    if state["deferred"]:
        proposal = deepcopy(proposal)
        for action in proposal["actions"]:
            if action["action"] != "form.convert_component":
                continue
            deferred = state["deferred"].get(target_node_id(action["payload"], host), [])
            if deferred:
                labels = "、".join(property_label(action["payload"]["componentName"], prop) for prop in deferred)
                action["display"].setdefault("effects", []).append(f"稍后手动更新：{labels}；本次不写入这些配置。")
        result = {**result, "output": {**result["output"], "form_proposal": proposal}}
    return result


def conversion_answer_context(state):
    pending = state["pending"]
    index, prop = pending["index"], pending["property"]
    payload = state["ir"].get("plan_items", [state["ir"]])[index]["slots"]["payload"]
    component = payload.get("componentName", payload.get("targetComponentName"))
    rules = get_component_rules(component)
    deferred = [prop]
    for prerequisite in deferred:
        deferred.extend(name for name, rule in rules.properties.items()
                        if rule.prerequisite == prerequisite and name not in deferred)
    return index, prop, payload, component, rules, deferred


def conversion_property_values(component, prop, host):
    definition = conversion_definition(component, prop, host)
    schema = definition.get("valueSchema", definition.get("schema"))
    if not isinstance(schema, dict):
        raise ValueError("当前配置缺少真实值约束。")
    values = [(option["value"], option["label"])
              for option in get_component_rules(component).property_metadata(prop).get("options", [])]
    if prop in CONVERSION_QUESTIONS.get(component, {}):
        values = []
        for value in CONVERSION_QUESTIONS[component][prop]:
            try:
                validate_schema(value, schema)
            except Rejected:
                continue
            values.append((value, str(value)))
    return schema, values


def set_conversion_property(payload, rules, prop, value):
    props = payload.setdefault("props", {})
    for key in list(props):
        if rules.canonical_property(key) == prop:
            del props[key]
    props[prop] = value


def defer_conversion_properties(state, payload, rules, properties, host):
    node_id = target_node_id(payload, host)
    deferred = state["deferred"].setdefault(node_id, [])
    deferred.extend(prop for prop in properties if prop not in deferred)
    props = payload.setdefault("props", {})
    for key in list(props):
        if rules.canonical_property(key) in properties:
            del props[key]


class _StopQuestion(Exception):
    def __init__(self, kind):
        self.kind = kind


async def collect_conversion_answer(state, question, host, request, *, prefix,
                                    max_attempts=MAX_QUESTIONS, parse_field=None):
    from .completion import _value
    from .field_clarification import _parse
    from .field_property_questions import _collect

    index, prop, payload, component, rules, deferred = conversion_answer_context(state)
    optional = prop not in {"confirm", "label", "options"}

    async def ask(**kwargs):
        options = list(kwargs.get("options") or [])
        if optional:
            option = {"id": "later", "label": "稍后手动更新"}
            if len(deferred) > 1:
                option["description"] = "同时稍后更新：" + "、".join(
                    property_label(component, name) for name in deferred[1:])
            options.append(option)
        answer = await request(**{**kwargs, "options": options, "max_rounds": 128})
        kind, selected = _value(answer, "kind"), _value(answer, "selected_option_id")
        if kind == "cancelled" or kind == "selected" and selected == "cancel":
            raise _StopQuestion("cancel")
        if kind == "exhausted" or kind == "selected" and selected == "pause":
            raise _StopQuestion("pause")
        if kind == "selected" and selected == "later" and optional:
            raise _StopQuestion("later")
        return answer

    try:
        if prop == "confirm":
            answer = await ask(key=prefix, question=question,
                options=[{"id": "continue", "label": "确认转换"}], allow_free_text=False)
            if _value(answer, "kind") != "selected" or _value(answer, "selected_option_id") != "continue":
                raise ValueError("请使用本题选项确认转换。")
            state["confirmed"].append(index)
        elif component == "CascaderSelect" and prop == "defaultValue":
            answer = await ask(key=prefix, question=question + "数据源变化会清空默认值。",
                options=[{"id": "none", "label": "不设置默认值"}], allow_free_text=False)
            if _value(answer, "kind") != "selected" or _value(answer, "selected_option_id") != "none":
                raise ValueError("请选择不设置默认值，或稍后手动更新。")
            set_conversion_property(payload, rules, prop, None)
        elif prop in {"label", "options"}:
            error = ""
            for attempt in range(max_attempts):
                answer = await ask(key=f"{prefix}:r{attempt + 1}",
                    question=(error + "\n" if error else "") + question, options=[], allow_free_text=True)
                if parse_field is None and _value(answer, "kind") != "text":
                    raise ValueError("请填写本题要求的字段信息。")
                try:
                    value = (parse_field or _parse)(prop, _value(answer, "text"), [], field={
                        "label": payload.get("props", {}).get("label"), "component_name": component,
                        "options": payload.get("props", {}).get("options")})
                    break
                except (ValueError, TypeError, Rejected) as failure:
                    if parse_field is None and not isinstance(failure, ValueError):
                        raise
                    error = str(failure)
            else:
                raise _StopQuestion("budget")
            payload.setdefault("props", {})[prop] = value
        else:
            schema, values = conversion_property_values(component, prop, host)
            answered, value = await _collect(SimpleNamespace(request=ask), prefix, question, schema, values)
            if not answered:
                raise _StopQuestion("cancel")
            set_conversion_property(payload, rules, prop, value)
    except _StopQuestion as stop:
        if stop.kind != "later":
            raise
        defer_conversion_properties(state, payload, rules, deferred, host)
    return state


async def collect_conversion_guidance(context, data):
    from .guidance import _cancelled
    from .proposal import compile_form_proposal, normalize_host_context

    data = deepcopy(data)
    proposal = data["proposal"]
    request = getattr(getattr(context, "clarification", None), "request", None)
    try:
        for _ in range(MAX_QUESTIONS):
            state = proposal["conversionGuidance"]
            host = normalize_host_context(context)
            if state["hostFingerprint"] != _digest(host):
                raise ValueError("画布或转换授权已变化，请基于最新上下文重新发起转换。")
            if not callable(request):
                break
            index, prop = state["pending"]["index"], state["pending"]["property"]

            async def ask(**kwargs):
                state["round"] += 1
                kwargs["key"] = f'{state["draftId"]}:q{index}:{prop}:r{state["round"]}'
                runtime = getattr(context, "_work_checkpoint", None)
                answer = await runtime.ask("request", request, **kwargs) if runtime else await request(**kwargs)
                if _digest(normalize_host_context(context)) != state["hostFingerprint"]:
                    raise ValueError("回答期间画布或转换授权已变化，未生成转换提案。")
                return answer

            try:
                await collect_conversion_answer(state, proposal["question"], host, ask,
                                                prefix=f"conversion:{index}:{prop}")
            except _StopQuestion as stop:
                if stop.kind == "cancel":
                    data["proposal"] = proposal
                    result = _cancelled(data)
                    result["output"]["proposal"].pop("conversionGuidance", None)
                    return result
                break
            result = compile_form_proposal(state["ir"], host, _conversion_decisions=state)
            proposal = result["output"]["form_proposal"]
            if "conversionGuidance" not in proposal:
                break
        data["proposal"] = proposal
        return {"status": "completed", "output": data}
    except (ValueError, KeyError, TypeError, CapabilityUnavailable, Rejected) as error:
        return {"status": "failed", "error_code": "component_conversion_guidance_invalid",
                "summary": str(error), "abort_run": True}
