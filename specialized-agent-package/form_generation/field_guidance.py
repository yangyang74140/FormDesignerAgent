"""Frozen field-slot drafts transported by the documented clarification facade."""

from copy import deepcopy
import hashlib
import json

from .completion import FormInformationRequired
from .creation import (FieldConfigurationError, creation_definitions, field_value_error,
                       locally_creatable, requires_name, validate_creation_definition, validate_field_shape)
from .components import get_component_rules
from .field_clarification import available_components
from .field_questions import (CLARIFICATION_ROUNDS, collect_custom_values, group_question,
                              inline_field_options, parse_inline_field_answer, review_question)

SLOT_KEYS = {
    "semantics": {"label", "name", "component_name", "required", "placeholder", "options", "properties"},
    "control": {"component_name"},
    "validation": {"required"},
    "data_source": {"options"},
    "properties": {"placeholder"},
}


def _group_keys(group):
    return {"properties"} if group["slot"] == "properties" and group.get("property") else SLOT_KEYS[group["slot"]]


def _written_keys(patch):
    return ((set(patch) - {"unset", "properties"}) | set(patch.get("unset", []))
            | {"properties." + prop for prop in patch.get("properties", {})})


def _digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:24]


def _value(answer, key):
    return answer.get(key) if isinstance(answer, dict) else getattr(answer, key, None)


def _patch(fields, group, patch):
    slot = group["slot"]
    field = fields[group["field"]]
    keys = _group_keys(group)
    if not isinstance(patch, dict) or not patch or set(patch) - keys - {"unset"}:
        raise field_value_error(field, group.get("property", slot), "回答包含当前问题之外的配置，不能省略或覆盖。")
    unset = patch.get("unset", [])
    removable = {"required", "placeholder", "options"} if slot in {"semantics", "control"} else keys - {"properties"}
    if slot == "semantics" and isinstance(patch.get("component_name"), str) and not requires_name(patch["component_name"]):
        removable.add("name")
    if (not isinstance(unset, list) or any(not isinstance(k, str) for k in unset)
            or len(set(unset)) != len(unset) or set(unset) - removable or set(unset) & set(patch)):
        raise ValueError("unset 必须显式列出当前槽位可清除的属性，且不能同时设置")
    values = {k: v for k, v in patch.items() if k != "unset"}
    if not values and not unset:
        raise ValueError("补丁不能为空")
    if slot == "semantics":
        if not set(values) & {"label", "name"}:
            raise ValueError("语义候选必须包含字段名称")
        core = {"label", "component_name"} | ({"name"} if requires_name(values.get("component_name", fields[group["field"]].get("component_name"))) else set())
        if (set(values) - {"label", "name"} or unset) and not core <= set(values):
            raise ValueError("完整语义候选必须同时给出 label/name/component_name")
    for key, value in values.items():
        if key == "required":
            valid = type(value) is bool
        elif key == "options":
            valid = isinstance(value, list) and all(
                isinstance(item, dict) and set(item) == {"label", "value"}
                and all(isinstance(item[k], str) and item[k].strip() for k in item)
                for item in value
            )
        elif key == "properties":
            valid = isinstance(value, dict) and bool(value)
            if valid and group.get("property"):
                valid = set(value) == {group["property"]}
        else:
            valid = isinstance(value, str) and bool(value.strip())
        if not valid:
            raise field_value_error(field, key, "配置值的类型、内容或所属问题不合法。")
    result = deepcopy(fields)
    for key in unset:
        result[group["field"]].pop(key, None)
    for key, value in values.items():
        if key == "properties":
            result[group["field"]].setdefault("properties", {}).update(deepcopy(value))
        else:
            result[group["field"]][key] = deepcopy(value)
    return result


def _validate_fields(fields):
    if not isinstance(fields, list) or not fields or not all(isinstance(field, dict) for field in fields):
        raise ValueError("字段草稿必须为非空对象数组")
    for index, field in enumerate(fields):
        validate_field_shape(field, index=index, complete=True)
        for slot, keys in SLOT_KEYS.items():
            patch = {k: v for k, v in field.items() if k in keys}
            if patch:
                _patch([field], {"field": 0, "slot": slot}, patch)
        if "options" in field:
            from .components import OPTION_COMPONENTS
            if field["component_name"] not in OPTION_COMPONENTS:
                raise ValueError("非选项组件不能携带或丢弃 options")


def compile_draft(draft, fields, host):
    from .proposal import _compile_form_proposal, normalize_host_context

    if draft["hostFingerprint"] != _digest(normalize_host_context(host)):
        raise ValueError("宿主快照已变化，请基于最新画布重新生成字段引导")
    _validate_fields(fields)
    # Preserve capability and completion exceptions for the enclosing compiler.
    result = _compile_form_proposal({"plan_items": [
        {"capability": "proposal.begin", "slots": deepcopy(draft["begin"])},
        *({"capability": "form.field.define", "slots": deepcopy(field)} for field in fields),
    ]}, host)
    proposal = result.get("output", {}).get("form_proposal", {})
    if proposal.get("status") != "ready":
        raise ValueError(proposal.get("summary") or result.get("summary") or "字段组合不能编译")
    return proposal


def freeze_draft(value, host):
    from .proposal import normalize_host_context

    if not isinstance(value, dict) or set(value) != {"prefill", "begin", "fields", "groups"}:
        raise ValueError("字段引导必须包含 prefill/begin/fields/groups")
    if not isinstance(value["prefill"], str) or not value["prefill"].strip():
        raise ValueError("字段引导需要一句话预填")
    begin = value["begin"]
    if not isinstance(begin, dict):
        raise ValueError("字段引导 begin 必须为对象")
    unknown = set(begin) - {"mode", "result_kind", "summary", "title", "target", "request_intent"}
    if unknown:
        raise ValueError("字段引导 begin 包含未支持槽位：" + "、".join(sorted(unknown)))
    if begin.get("mode") != "append":
        raise ValueError("字段引导 begin.mode 必须为 append，不能替换已有表单")
    if begin.get("result_kind") not in ("form_fields", "form_changes"):
        raise ValueError("字段引导 begin.result_kind 必须为 form_fields 或 form_changes")
    if "request_intent" in begin and begin["request_intent"] != "field_change":
        raise ValueError("字段引导 begin.request_intent 仅支持 field_change")
    normalized = normalize_host_context(host)
    if not isinstance(normalized.get("currentSchema", {}).get("fields"), list):
        raise ValueError("字段引导需要真实画布字段列表")
    fields, groups = value["fields"], value["groups"]
    if not isinstance(fields, list) or not fields or not all(isinstance(f, dict) for f in fields):
        raise ValueError("字段草稿不能为空")
    if not isinstance(groups, list) or not 1 <= len(groups) <= 20:
        raise ValueError("仅为歧义槽位提供分组，最多20组")
    draft = deepcopy(value)
    draft.update(hostFingerprint=_digest(normalized), version=1)
    draft["draftId"] = "field-" + _digest(["inline-field-options-v2", draft])
    _validate_fields(fields)
    seen = set()
    claimed = {}
    candidates = []
    for group_index, group in enumerate(groups):
        if (not isinstance(group, dict) or set(group) - {"field", "slot", "reason", "options", "property"}
                or not {"field", "slot", "reason", "options"} <= set(group)
                or type(group["field"]) is not int or not 0 <= group["field"] < len(fields)
                or not isinstance(group["slot"], str) or group["slot"] not in SLOT_KEYS or not isinstance(group["reason"], str)
                or not group["reason"].strip()):
            raise ValueError("槽位组需要有效字段下标、槽位类别及歧义原因")
        if "property" in group:
            if group["slot"] != "properties" or not isinstance(group["property"], str) or not group["property"]:
                raise ValueError("组件属性问题需要明确属性名称。")
            group = {**group, "property": get_component_rules(fields[group["field"]]["component_name"]).canonical_property(group["property"])}
            draft["groups"][group_index] = deepcopy(group)
            field = fields[group["field"]]
            prop = group["property"]
            if not locally_creatable(field["component_name"], prop):
                raise FieldConfigurationError("UNSUPPORTED_PROPERTY", field, prop, "该组件不支持新增时配置此项属性。")
            definition = creation_definitions(field["component_name"], normalized).get(prop)
            validate_creation_definition(field["component_name"], prop, definition, normalized)
        identity = (group["field"], group["slot"], group.get("property"))
        if identity in seen:
            raise ValueError("同一字段同一槽位不得重复分组")
        seen.add(identity)
        options = group["options"]
        if not isinstance(options, list) or len(options) > 20:
            raise ValueError("候选必须为数组，最多20项；不足时不虚构")
        labels, patches = set(), set()
        writes = set() if group["slot"] == "semantics" else (
            {"properties." + group["property"]} if group.get("property") else set(SLOT_KEYS[group["slot"]]))
        for option in options:
            if not isinstance(option, dict) or set(option) != {"label", "patch"}:
                raise ValueError("推荐项必须有 label 和结构化 patch")
            label = option["label"]
            if (not isinstance(label, str) or not label.strip() or label != label.strip() or len(label) > 16
                    or label.startswith(("选择", "设置", "配置")) or label in labels
                    or label in {"自定义", "保留当前值"}):
                raise ValueError("推荐标签应为16字以内的最终结果且不得重复")
            fingerprint = _digest(option["patch"])
            if fingerprint in patches:
                raise ValueError("推荐值不得重复")
            labels.add(label)
            patches.add(fingerprint)
            candidates.append((group, option, _patch(fields, group, option["patch"])))
            writes.update(_written_keys(option["patch"]))
        if writes & claimed.get(group["field"], set()):
            raise ValueError("完整语义候选与属性分组不能同时修改同一槽位")
        claimed.setdefault(group["field"], set()).update(writes)
    compile_draft(draft, fields, host)
    for group, option, candidate in candidates:
        try:
            compile_draft(draft, candidate, host)
        except FormInformationRequired as error:
            if error.slot not in SLOT_KEYS[group["slot"]] or error.slot in option["patch"].get("unset", []):
                raise ValueError("候选缺少必要配置，当前分组无法补齐，请重新生成完整字段候选") from error
            raise FormInformationRequired(option["patch"], error.slot, str(error),
                                          label=error.field.get("label")) from error
    return draft


def _group_key(draft, version):
    kind = "types" if all(group["slot"] == "control" for group in draft["groups"]) else "inline"
    return f'{draft["draftId"]}:v{version}:{kind}'


def _questions(draft, fields, confirmed, version, page, components):
    questions, mappings = [], {}
    prefix = _group_key(draft, version)
    unnamed = {group["field"] for group in draft["groups"] if group["slot"] == "semantics"}
    for index, group in enumerate(draft["groups"]):
        question_id = f"{prefix}:g{index}"
        candidates = group["options"]
        page_size = 3 if group["slot"] == "semantics" else 5
        if group["slot"] == "semantics" and len(candidates) > page_size:
            # Keep a random-looking sample stable when the same wait is replayed.
            candidates = sorted(candidates, key=lambda candidate: _digest([draft["draftId"], index, candidate]))
        offset = page * page_size
        rotated = candidates[offset % len(candidates):] + candidates[:offset % len(candidates)] if candidates else []
        options, mapping = [], {}
        for number, candidate in enumerate(rotated[:page_size]):
            option_id = f"{question_id}:o{number}"
            options.append({"id": option_id, "label": candidate["label"]})
            mapping[option_id] = candidate["patch"]
        if index in confirmed:
            option_id = f"{question_id}:keep"
            options.append({"id": option_id, "label": "保留当前值"})
            keys = _group_keys(group)
            if group["slot"] == "semantics":
                keys = {"label", "name"} | {k for option in candidates for k in option["patch"] if k != "unset"}
            mapping[option_id] = {k: v for k, v in fields[group["field"]].items() if k in keys}
            if group.get("property"):
                prop = group["property"]
                if prop not in fields[group["field"]].get("properties", {}):
                    raise field_value_error(fields[group["field"]], prop, "当前值不存在，不能生成保留选项。")
                mapping[option_id] = {"properties": {prop: deepcopy(fields[group["field"]]["properties"][prop])}}
            missing = keys - fields[group["field"]].keys()
            if missing:
                mapping[option_id]["unset"] = sorted(missing)
        custom = {"id": f"{question_id}:custom", "label": "自定义"}
        question = {"id": question_id, "question": group_question(
            group, group["field"] + 1, len(fields) > 1,
            field_label=fields[group["field"]]["label"] if group["field"] not in unnamed else None,
            component=fields[group["field"]]["component_name"]),
            "options": options, "allow_free_text": True}
        if group["slot"] == "semantics":
            if not components:
                raise ValueError("当前没有可新增的字段类型。")
            custom.update(selectable=False, children=inline_field_options(question_id, components))
            question.update(options_mode="tree", selection_mode="single")
        else:
            mapping[custom["id"]] = None
        options.append(custom)
        questions.append(question)
        mappings[question_id] = (index, group, mapping)
    return questions, mappings


async def collect_field_guidance(context, data):
    draft = data["proposal"]["fieldGuidance"]
    facade = getattr(context, "clarification", None)
    if not callable(getattr(facade, "request_group", None)) or not callable(getattr(facade, "request", None)):
        return {"status": "completed", "output": data}
    try:
        from .proposal import normalize_host_context
        host = normalize_host_context(context)
        components = available_components(host)
        compile_draft(draft, draft["fields"], context)
        fields, confirmed, history = deepcopy(draft["fields"]), set(), []
        page = 0
        for version in range(1, 5):
            questions, mappings = _questions(draft, fields, confirmed, version, page, components)
            prefix = _group_key(draft, version)
            answer = await facade.request_group(key=prefix, questions=questions, max_rounds=CLARIFICATION_ROUNDS)
            if _value(answer, "kind") == "cancelled":
                return _cancel(data)
            answers = _value(answer, "answers")
            if _value(answer, "kind") != "group" or not isinstance(answers, dict) or set(answers) != set(mappings):
                raise ValueError("字段回答必须匹配冻结草稿身份、版本及完整分组")
            pending, custom, form_values = {}, {}, {}
            for question_id, (index, group, mapping) in mappings.items():
                item = answers[question_id]
                kind = _value(item, "kind")
                if kind == "text":
                    text = _value(item, "text")
                    if not isinstance(text, str):
                        raise ValueError("请使用本题选项或填写具体内容。")
                    form = parse_inline_field_answer(text, question_id, components) if group["slot"] == "semantics" else None
                    if form is not None:
                        form_values[index] = form
                        custom[index] = None
                    else:
                        custom[index] = text
                elif kind == "selected" and _value(item, "selected_option_id") in mapping:
                    patch = mapping[_value(item, "selected_option_id")]
                    if patch is None:
                        custom[index] = None
                    else:
                        pending[index] = patch
                else:
                    raise ValueError("候选不属于当前草稿版本，或回答类型不合法")
            if custom:
                current = deepcopy(fields)
                for index, patch in pending.items():
                    current = _patch(current, draft["groups"][index], patch)
                patches = await collect_custom_values(facade, prefix + ":custom", draft["groups"], current,
                                                     custom, host, form_values=form_values)
                if patches is None:
                    return _cancel(data)
                pending.update(patches)
            candidate = deepcopy(fields)
            writes = {}
            for index, patch in pending.items():
                group = draft["groups"][index]
                candidate = _patch(candidate, group, patch)
                keys = _written_keys(patch)
                if keys & writes.get(group["field"], set()):
                    raise ValueError("同一字段的分组回答存在重叠修改，不能覆盖用户约束")
                writes.setdefault(group["field"], set()).update(keys)
            compile_draft(draft, candidate, context)
            if form_values:
                # Submitting the inline form already confirms the whole group.
                data["fieldSelection"] = {"draftId": draft["draftId"], "version": version, "fields": candidate}
                return {"status": "completed", "output": data}
            history.append((deepcopy(fields), set(confirmed)))
            fields, confirmed = candidate, confirmed | set(pending)
            control = await facade.request(
                key=prefix + ":review", question=review_question(fields),
                options=[{"id": prefix + ":confirm", "label": "按以上内容生成提案"},
                         {"id": prefix + ":back", "label": "返回修改"},
                         {"id": prefix + ":regenerate", "label": "换一组推荐"}],
                allow_free_text=False, max_rounds=CLARIFICATION_ROUNDS,
            )
            if _value(control, "kind") == "cancelled":
                return _cancel(data)
            selected = _value(control, "selected_option_id")
            if _value(control, "kind") != "selected":
                raise ValueError("请使用独立操作入口")
            if selected == prefix + ":confirm":
                data["fieldSelection"] = {"draftId": draft["draftId"], "version": version, "fields": fields}
                return {"status": "completed", "output": data}
            if selected == prefix + ":back":
                fields, confirmed = history.pop()
            elif selected == prefix + ":regenerate":
                page += 1
            else:
                raise ValueError("操作不属于当前草稿版本")
        raise ValueError("已达到字段引导修改次数限制，请重新发起需求；未生成或应用变更")
    except (ValueError, TypeError, KeyError) as error:
        return {"status": "failed", "error_code": "form_field_guidance_invalid", "summary": str(error), "abort_run": True}


def _cancel(data):
    from .guidance import _cancelled
    result = _cancelled(data)
    result["output"]["proposal"].pop("fieldGuidance", None)
    return result
