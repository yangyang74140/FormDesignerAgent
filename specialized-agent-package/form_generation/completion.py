"""Collect missing business values without regenerating the frozen proposal IR."""

from collections.abc import Mapping
from copy import deepcopy
import hashlib
import json

from .host import CapabilityUnavailable

MAX_QUESTIONS = 120


class FormInformationRequired(ValueError):
    def __init__(self, field, slot, reason, *, label=None):
        super().__init__(reason)
        self.field = field
        self.slot = slot
        self.label = label


def normalize_field_options(field, host, *, next_value_seed=1):
    from .proposal import _normalize_options

    try:
        return _normalize_options(field.get("options"), host, next_value_seed=next_value_seed)
    except CapabilityUnavailable:
        raise
    except ValueError as exc:
        raise FormInformationRequired(field, "options", str(exc)) from exc


def _digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _paths(ir, target):
    items = ir.get("plan_items")
    entries = enumerate(items) if isinstance(items, list) else [(None, ir)]
    for index, item in entries:
        prefix = ["plan_items", index] if index is not None else []
        capability = item.get("capability")
        slots = item.get("slots", {})
        if capability in {"proposal.begin", "form.field.define"}:
            if slots == target:
                yield prefix + ["slots"]
            elif capability == "form.field.define" and slots.get("props") == target:
                yield prefix + ["slots", "props"]
        elif capability == "proposal.needs_clarification":
            draft = slots.get("field_draft", {})
            for field_index, field in enumerate(draft.get("fields", [])):
                if field == target:
                    yield prefix + ["slots", "field_draft", "fields", field_index]
            for group_index, group in enumerate(draft.get("groups", [])):
                for option_index, option in enumerate(group.get("options", [])):
                    if option.get("patch") == target:
                        yield prefix + ["slots", "field_draft", "groups", group_index,
                                        "options", option_index, "patch"]
        elif capability in {"form.add_component", "form.update_component", "form.update_component_options"}:
            payload = slots.get("payload", {})
            suffix = {"form.add_component": ["props"], "form.update_component": ["changes"],
                      "form.update_component_options": []}[capability]
            candidate = payload.get(suffix[0], {}) if suffix else payload
            if candidate == target:
                yield prefix + ["slots", "payload", *suffix]


def _at(value, path):
    for key in path:
        value = value.setdefault(key, {}) if isinstance(value, dict) else value[key]
    return value


def _field_at(ir, path):
    field = _at(ir, path)
    if path[2:] == ["slots", "props"]:
        return {**_at(ir, path[:-1]), **field}
    return field


def freeze_completion(ir, host, error, *, form_creation_confirmed, preserve_unspecified_properties):
    from .proposal import _compile_form_proposal, _positive_int

    if not isinstance(ir.get("plan_items"), list):
        ir = {"plan_items": [ir]}
    paths = list(_paths(ir, error.field))
    if len(paths) > 1:
        paths = [path for path in paths if _at(ir, path) is error.field]
    if len(paths) != 1:
        raise ValueError("待补齐字段不能唯一定位，请重新生成结构化需求")
    state = {"ir": deepcopy(ir), "path": paths[0], "slot": error.slot,
             "hostFingerprint": _digest(host), "formCreationConfirmed": form_creation_confirmed,
             "preserveUnspecifiedProperties": preserve_unspecified_properties, "round": 0}
    state["draftId"] = "completion-" + _digest(state)[:24]
    field = _field_at(ir, paths[0])
    label = error.label or field.get("label") or field.get("name") or field.get("client_ref") or "待新增字段"
    if error.slot == "options":
        from .field_clarification import _question
        from .field_questions import describe_option_issue, describe_options
        question, _ = _question(dict(field, label=label), "options", [])
        rules = host.get("optionRules", {})
        limit = _positive_int(rules.get("maxOptions") if isinstance(rules, Mapping) else None, 100)
        question += " " + describe_option_issue(field.get("options"), limit)
        if field.get("options"):
            question += " 当前选项（请保留仍需使用的内容并补齐或纠正）：" + describe_options(field["options"])
    else:
        question = {
            "fields": "表单还没有任何表单项，请先填写一个需要新增的字段名称，例如学号。确认后继续选择组件类型。",
            "label": "这个字段的展示名称是什么？请填写明确的表单项名称。",
            "name": "这个字段的数据库字段名称是什么？请按本表单命名规则填写。",
            "component_name": f'“{label}”使用哪种表单组件？请选择具体类型。',
        }[error.slot]
    result = _compile_form_proposal({"plan_items": [{"capability": "proposal.needs_clarification", "slots": {
        "summary": f'表单信息尚未完整，需要补齐“{label}”后才能生成可确认提案。',
        "question": question, "clarification_kind": "other", "code": "FORM_INFORMATION_REQUIRED",
    }}]}, host)
    proposal = result["output"]["form_proposal"]
    proposal.update(proposalId=state["draftId"], clarificationKind="form_completion", formCompletion=state)
    return result


def _value(answer, key):
    return answer.get(key) if isinstance(answer, Mapping) else getattr(answer, key, None)


def _fill_slot(ir, state, value):
    path, slot = state["path"], state["slot"]
    _at(ir, path)[slot] = value
    if slot != "options" or path[2:5] != ["slots", "field_draft", "fields"]:
        return
    draft = _at(ir, path[:4])
    draft["groups"] = [group for group in draft["groups"]
                       if not (group["field"] == path[5] and group["slot"] == "data_source")]
    if not draft["groups"]:
        ir["plan_items"] = [
            {"capability": "proposal.begin", "slots": draft["begin"]},
            *({"capability": "form.field.define", "slots": field} for field in draft["fields"]),
        ]


async def collect_completion(context, data):
    from .field_clarification import COMPONENT_LABELS, _parse, available_components
    from .guidance import _cancelled
    from .proposal import compile_form_proposal, normalize_host_context

    data = deepcopy(data)
    proposal = data["proposal"]
    request = getattr(getattr(context, "clarification", None), "request", None)
    error = ""
    try:
        for _ in range(MAX_QUESTIONS):
            state = proposal["formCompletion"]
            host = normalize_host_context(context)
            if state["hostFingerprint"] != _digest(host):
                raise ValueError("宿主快照已变化，不能使用旧表单草稿继续补齐")
            if not callable(request):
                break
            slot = state["slot"]
            components = available_components(host)
            options = ([{"id": "component:" + c, "label": COMPONENT_LABELS[c]} for c in components]
                       if slot == "component_name" else [])
            options += [{"id": "pause", "label": "暂停并保留草稿"}, {"id": "cancel", "label": "取消本次需求"}]
            state["round"] += 1
            answer = await request(key=f'{state["draftId"]}:r{state["round"]}',
                                   question=(error + "\n" if error else "") + proposal["question"],
                                   options=options, allow_free_text=True, max_rounds=128)
            if _digest(normalize_host_context(context)) != state["hostFingerprint"]:
                raise ValueError("回答期间宿主快照已变化，不能生成提案")
            kind, selected = _value(answer, "kind"), _value(answer, "selected_option_id")
            if kind == "cancelled" or (kind == "selected" and selected == "cancel"):
                data["proposal"] = proposal
                result = _cancelled(data)
                result["output"]["proposal"].pop("formCompletion", None)
                return result
            if kind == "exhausted" or (kind == "selected" and selected == "pause"):
                break
            if kind == "selected":
                if selected not in {o["id"] for o in options} or not selected.startswith("component:"):
                    raise ValueError("答案不属于当前待补齐字段的问题")
                text = selected.removeprefix("component:")
            elif kind == "text" and isinstance(_value(answer, "text"), str):
                text = _value(answer, "text").strip()
            else:
                raise ValueError("字段补齐答案必须是本题选项或文本")
            try:
                path = state["path"]
                item = state["ir"]["plan_items"][path[1]]
                field = (_field_at(state["ir"], path) if item["capability"] == "form.field.define"
                         or path[2:5] == ["slots", "field_draft", "fields"] else None)
                value = _parse("label" if slot == "fields" else slot, text, components, field=field)
                if slot == "options":
                    from .proposal import _normalize_options
                    _normalize_options(value, host)
            except CapabilityUnavailable as exc:
                proposal = compile_form_proposal({"capability": "proposal.unsupported", "slots": {
                    "summary": str(exc), "code": exc.code}}, host)["output"]["form_proposal"]
                break
            except (ValueError, TypeError) as exc:
                error = str(exc)
                continue
            ir = deepcopy(state["ir"])
            if slot == "fields":
                from .proposal import _existing_field_names, _field_name_rules
                used = _existing_field_names(host) | set(_field_name_rules(host).get("reserved", []))
                used.update(str(f.get("id", "")) for f in host.get("currentSchema", {}).get("fields", []))
                number = 1
                while f"field_{number}" in used:
                    number += 1
                ir["plan_items"].append({"capability": "form.field.define", "slots": {
                    "label": value, "name": f"field_{number}", "client_ref": f"field_{number}"}})
            else:
                _fill_slot(ir, state, value)
            result = compile_form_proposal(ir, host,
                form_creation_confirmed=state["formCreationConfirmed"],
                preserve_unspecified_properties=state["preserveUnspecifiedProperties"])
            proposal = result["output"]["form_proposal"]
            if "formCompletion" not in proposal:
                break
            proposal["formCompletion"]["round"] = state["round"]
            error = ""
        data["proposal"] = proposal
        if "fieldGuidance" in proposal:
            from .field_guidance import collect_field_guidance
            return await collect_field_guidance(context, data)
        return {"status": "completed", "output": data}
    except (ValueError, TypeError, KeyError) as exc:
        return {"status": "failed", "error_code": "form_completion_invalid", "summary": str(exc), "abort_run": True}
