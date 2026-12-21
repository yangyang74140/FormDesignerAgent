"""Resolve proposed field titles against the current canvas, never against history or draft nodes."""
from copy import deepcopy

from .creation import requires_name
from .host import node_index
from .proposal import _is_field_node


_OPTIONS = [
    {"id": "keep", "label": "保留已有字段", "description": "不再新增，已有配置不变。"},
    {"id": "update", "label": "更新已有字段", "description": "按本次要求调整已有字段，不另建。"},
    {"id": "add", "label": "新增同名字段", "description": "保留原字段，另建一个数据库字段名称不同的字段。"},
]


async def ask_conflicts(facade, data, host, candidates, key, *, renamed=()):
    nodes = node_index(host["currentSchema"])
    by_title = {}
    for position, node in enumerate(nodes.values(), 1):
        label = node.get("props", {}).get("label")
        if isinstance(label, str) and label.strip() and _is_field_node(node):
            by_title.setdefault(label.strip(), []).append({"id": node["id"], "label": f"{label}（画布第{position}项）"})
    matches, questions = {}, []
    for identity, label, component in candidates:
        if not isinstance(label, str) or not requires_name(component) or label.strip() not in by_title:
            continue
        matches[identity] = by_title[label.strip()]
        questions.append({"id": identity, "question": f"表单中已有“{label}”，这次怎么处理？",
                          "options": deepcopy(_OPTIONS), "options_mode": "flat", "selection_mode": "single",
                          "allow_free_text": True, "input_enabled": True})
    if not questions:
        return {}
    followup = not matches.keys().isdisjoint(renamed)
    if followup:
        from .component_workflow import _check_requirement_budget
        _check_requirement_budget(data)
    answer = await facade.request_group(key=key, questions=questions, max_rounds=128)
    answers = answer.get("answers", {})
    if answer.get("kind") != "group" or set(answers) != set(matches):
        raise ValueError("请逐一回答本轮所有同名字段问题。")
    decisions = {}
    for identity, options in matches.items():
        child = answers[identity]
        if child.get("kind") == "text" and set(child) == {"kind", "text"}:
            text = child["text"]
            if not isinstance(text, str) or not text.strip() or len(text) > 4000:
                raise ValueError("请明确说明如何处理同名字段。")
            decisions[identity] = {"choice": "custom", "text": text.strip(), "targets": options}
            continue
        choice = child.get("selected_option_id")
        if (child.get("kind") != "selected" or set(child) != {"kind", "selected_option_id"}
                or choice not in ("keep", "update", "add")):
            raise ValueError("同名字段回答不属于本轮候选。")
        decision = decisions[identity] = {"choice": choice}
        if choice == "update":
            decision["node_id"] = await choose_target(facade, options, f"{key}:{identity}:target")
    if followup:
        labels = {option["id"]: option["label"] for option in _OPTIONS}
        data.setdefault("clarificationHistory", []).append({
            "question": "\n".join(question["question"] for question in questions),
            "text": "\n".join(decision.get("text") or labels[decision["choice"]] for decision in decisions.values()),
        })
    return decisions


async def choose_target(facade, options, key):
    if len(options) == 1:
        return options[0]["id"]
    from .component_workflow import _answer_value
    answer = await facade.request(key=key, question="有多个同名字段，要更新哪一个？",
                                  options=options, allow_free_text=False, max_rounds=128)
    selected = _answer_value(answer, "selected_option_id")
    if _answer_value(answer, "kind") != "selected" or selected not in {option["id"] for option in options}:
        raise ValueError("只能选择本轮同名的已有字段。")
    return selected


def option_patches(node, requested):
    from .components.definitions._shared.choice import read_options
    _, existing = read_options(node)
    if (not isinstance(requested, list) or len(existing) != len(requested) or not requested
            or any(not isinstance(new, dict) or set(new) - {"label", "value", "disabled", "color"}
                   or not new.get("label") or new.get("value") != old.get("value")
                   for old, new in zip(existing, requested))):
        raise ValueError("同名字段的选项与已有保存值或顺序不一致，不能覆盖，请保留原字段或另增。")
    return [{"primaryKey": old.get("primaryKey"), **{k: v for k, v in new.items() if k != "value"}}
            for old, new in zip(existing, requested)]


def update_existing(item, node, changes=()):
    from .component_workflow import _group_item_properties, _known_values, _normalize_planned_option_default
    if item.get("component_name") not in (None, node["componentName"]):
        raise ValueError(f'“{item["label"]}”的类型与已有字段不同，更新不能替换组件，请明确转换或另增。')
    seed = item.pop("seed", {})
    if seed.get("props"):
        raise ValueError("新增原始配置不能直接覆盖已有字段，请明确要调整的属性。")
    values = {**seed.get("properties", {}), **{k: seed[k] for k in ("required", "placeholder", "options") if k in seed}}
    item["confirmed"].extend({"property": prop, "value": value} for prop, value in values.items())
    known = _known_values(item)
    if any(name and name != node["props"].get("name") for name in
           (item.get("name"), seed.get("name"), known.pop("name", None))):
        raise ValueError("更新同名字段不能更改已有数据库字段名称。")
    if known.pop("label", item["label"]) != item["label"]:
        raise ValueError("新增标题与同名字段澄清的标题不一致。")
    if "options" in known:
        known["options"] = option_patches(node, known["options"])
    item.update(operation="property_changes", component_name=node["componentName"], node_id=node["id"],
                properties=[p for p in item["properties"] if p not in ("name", "label")],
                confirmed=[{"property": prop, "value": value} for prop, value in known.items()])
    item["confirmed"].extend(changes)
    item.pop("name", None)
    item.pop("capability", None)
    item["requirements"] += "；已选择更新同名已有字段，仅修改明确要求的配置，不新增或转换。"
    _normalize_planned_option_default(item, node)
    _group_item_properties(item)
    if not item["properties"]:
        item.update(operation="no_change", status="complete", node_id=None)


async def resolve_creations(facade, data, host, items, key, *, renamed=()):
    candidates = [(item["itemId"], item["label"], item["component_name"]) for item in items
                  if item["operation"] == "create" and not item.get("duplicateDecision")]
    if not candidates:
        return False
    decisions = await ask_conflicts(facade, data, host, candidates, key, renamed=renamed)
    nodes = node_index(host["currentSchema"])
    for item in items:
        decision = decisions.get(item["itemId"])
        if not decision:
            continue
        item["duplicateDecision"] = decision
        if decision["choice"] == "keep":
            item.update(operation="no_change", status="complete")
        elif decision["choice"] == "update":
            update_existing(item, nodes[decision["node_id"]])
    if decisions:
        data["summary"] = "已按同名字段的处理选择整理本次方案。"
    return bool(decisions)


async def advance_custom(context, data, facade, decision, label, key, domain_rule):
    """Persist interpretation before any interrupt so resuming never regenerates it."""
    from .component_workflow import (_CONFIRMED_SCHEMA, _answer_value, _check_current, _check_requirement_budget,
                                     _completed, _envelope, _failed, _shape)
    from .components.validation import Rejected
    from .generation_trace import traced_generate
    resolution = decision.get("resolution")
    if resolution:
        if resolution["choice"] == "clarify":
            _check_requirement_budget(data)
            question = resolution["question"]
            answer = await facade.request(key=f'{key}:clarify:{len(data.get("clarificationHistory", []))}',
                                          question=question, options=[], allow_free_text=True, max_rounds=128)
            text = _answer_value(answer, "text")
            if (_answer_value(answer, "kind") != "text" or not isinstance(text, str)
                    or not text.strip() or len(text) > 4000):
                raise ValueError("请说明希望如何处理同名字段。")
            response = {"question": question, "text": text.strip()}
            data.setdefault("clarificationHistory", []).append(response)
            decision.setdefault("answers", []).append(response)
            decision.pop("resolution")
            return _completed(data, "已收到同名字段的补充说明。")
        if resolution["choice"] == "update" or resolution.get("existing_changes"):
            resolution["node_id"] = await choose_target(facade, decision["targets"], f"{key}:target")
        decision.clear()
        decision.update(resolution)
        return None

    text_schema = {"type": "string", "minLength": 1, "maxLength": 4000}
    schema = {"type": "object", "additionalProperties": False, "required": ["choice"], "properties": {
        "choice": {"enum": ["keep", "update", "add", "clarify"]}, "new_label": text_schema,
        "existing_changes": _CONFIRMED_SCHEMA, "question": text_schema}}

    def compiler(ir, _context):
        try:
            if not isinstance(ir, dict) or set(ir) != {"capability", "slots"} or ir["capability"] != "form.conflict.resolve":
                raise ValueError("同名字段回答只能用于解释当前处理选择。")
            slots = ir["slots"]
            _shape(slots, schema)
            choice = slots["choice"]
            allowed = {"keep": set(), "update": {"existing_changes"}, "add": {"new_label", "existing_changes"},
                       "clarify": {"question"}}
            if (set(slots) - {"choice"} - allowed[choice] or choice == "clarify" and not slots.get("question", "").strip()
                    or not slots.get("new_label", label).strip()):
                raise ValueError("同名字段处理选择与配置不一致。")
            if any(change["property"] in {"name", "sourceFieldId", "id", "componentName", "component_name"}
                   for change in slots.get("existing_changes", [])):
                raise ValueError("同名字段处理不能改写身份、绑定或组件类型。")
            return _completed(slots, "已解释同名字段的处理要求。")
        except (Rejected, ValueError, TypeError, KeyError) as error:
            return _failed(error, "field_conflict_invalid")

    result = _envelope(await traced_generate(context, purpose="field_conflict", output_type="internal",
        include_conversation_context=True, task=domain_rule + "只解释当前同名字段的自定义回答。",
        input_data={"label": label, "answer": decision["text"], "clarifications": decision.get("answers", [])},
        allowed_capabilities=[{"capability": "form.conflict.resolve", "semantics": "同名字段处置", "slots_schema": schema}],
        compiler=compiler, prompt_rules=["keep保留不新增；update把原新增要求用于已有字段；add另增，可用new_label指定新标题。"
            "update和add仅在明确要求时用existing_changes列出对原字段的额外语义属性设置，标题为label。"
            "含义不清或涉及删除、转换、身份或其他字段时用clarify和简短业务question追问，不猜测、不省略要求。"] ))
    _check_current(context, data)
    if result.get("status") != "completed":
        return {**result, "abort_run": True}
    decision["resolution"] = result["output"]
    return _completed(data, "已整理同名字段的处理要求。")


async def resolve_custom(context, data, facade, host, item, domain_rule):
    from .component_workflow import _canonical_item, _unique_targets
    decision = item["duplicateDecision"]
    result = await advance_custom(context, data, facade, decision, item["label"], item["itemId"], domain_rule)
    if result is not None:
        return result
    changes = decision.get("existing_changes", [])
    node = node_index(host["currentSchema"]).get(decision.get("node_id"))
    if decision["choice"] == "keep":
        item.update(operation="no_change", status="complete")
    elif decision["choice"] == "update":
        update_existing(item, node, changes)
    else:
        if changes:
            edit = _canonical_item({"operation": "property_changes", "component_name": node["componentName"],
                "node_id": node["id"], "label": item["label"], "properties": [], "confirmed": changes,
                "requirements": "仅按自定义回答调整同名已有字段。"}, host, len(data["items"]) + 1)
            edit.update(duplicateDecision={"choice": "update"}, beforeItem=item["itemId"])
            data["items"].append(edit)
        label = decision.get("new_label", item["label"]).strip()
        if label != item["label"].strip():
            item["label"] = label
            for entry in item["confirmed"]:
                if entry["property"] == "label":
                    entry["value"] = label
            if "seed" in item:
                item["seed"]["label"] = label
            item.pop("duplicateDecision")
            await resolve_creations(facade, data, host, [item], f'{item["itemId"]}:renamed', renamed={item["itemId"]})
    _unique_targets(data["items"])
    return None


def _revision_candidates(revision, entries, host):
    from .proposal_revision import pending_proposal
    original = pending_proposal(host, revision["proposal_id"])
    actions = {action["actionId"]: action for action in original["actions"]}
    for index, edit in enumerate(revision["updates"]):
        action = actions[edit["action_id"]]
        if action["action"] != "form.add_component":
            continue
        payload = action["payload"]
        props = edit["payload"].get("props", {})
        if "label" in props and props["label"] != payload["props"]["label"]:
            yield f"revision_edit_{index}", edit, props, payload["componentName"]
    for index, entry in enumerate(entries):
        slots = entry["slots"]
        if entry["capability"] == "form.add_component":
            payload = slots["payload"]
            yield f"revision_add_{index}", entry, payload["props"], payload["componentName"]
        elif entry["capability"] == "form.field.define":
            from .components.definitions._shared.choice import default_choice_component
            yield f"revision_add_{index}", entry, slots, slots.get("component_name") or default_choice_component(slots)


def _revision_changes(decision, entry, props, component, host):
    from .component_workflow import _known_values
    changes = decision.get("existing_changes", [])
    if decision["choice"] != "update" and not changes:
        return []
    node = node_index(host["currentSchema"])[decision["node_id"]]
    item = {"operation": "property_changes", "component_name": node["componentName"], "confirmed": changes}
    if decision["choice"] == "update":
        values = {key: value for key, value in props.items() if key not in {"label", "name"}}
        if entry.get("capability") == "form.field.define":
            if props.get("props") or props.get("unset"):
                raise ValueError("新增原始配置不能直接覆盖已有字段。")
            values = {**props.get("properties", {}), **{key: props[key] for key in
                      ("required", "placeholder", "options") if key in props}}
        item.update(operation="create", component_name=component, label=props["label"],
                    properties=[], requirements="更新同名字段", confirmed=[
                        {"property": key, "value": value} for key, value in values.items()])
        update_existing(item, node, changes)
    return set_entries(node["id"], _known_values(item))


def _omit_unchanged_updates(slots, additions, updates, host):
    from .properties import compile_property_request
    from .proposal_revision import revision_items
    if not updates:
        return additions
    begin = {"capability": "proposal.begin", "slots": {"result_kind": "property_changes"}}
    checked = compile_property_request([begin, *updates], host, {})
    if checked["status"] != "no_change" or checked.get("diagnostics"):
        return additions
    # A canvas no-op can still conflict with retained or newly requested writes.
    _, _, work = revision_items(slots, additions, host)
    properties = []
    for item in work:
        if item["capability"] == "form.property.change":
            if item["slots"].get("operation") == "copy":
                return additions
            properties.append(item)
        elif item["capability"] not in {"form.add_component", "form.field.define", "form.move_component", "form.update_form_config"}:
            return additions
    if len(properties) > len(updates):
        combined = compile_property_request([begin, *properties], host, {})
        if combined["status"] != "ready" or combined.get("diagnostics"):
            return additions
    omit = {id(item) for item in updates}
    return [item for item in additions if id(item) not in omit]


async def resolve_revision(context, data, facade, host, domain_rule):
    """Only new or relabelled additions need a fresh decision against the live canvas."""
    from .component_workflow import _completed, _check_current
    _check_current(context, data)
    pending = data["pendingRevisionIR"]
    entries = pending["plan_items"]
    begin = next(entry for entry in entries if entry["capability"] == "proposal.begin")
    revision = begin["slots"]["draft_revision"]
    candidates = list(_revision_candidates(revision, entries, host))
    decisions = data.setdefault("revisionConflictDecisions", {})
    missing = [(key, props.get("label"), component) for key, _, props, component in candidates
               if key not in decisions]
    before = data.setdefault("revisionConflictEdits", {})
    if missing:
        answers = await ask_conflicts(facade, data, host, missing, "component_work:revision:conflicts", renamed=before.keys())
        if answers:
            decisions.update(answers)
            return _completed(data, "已记录草稿续改中的同名字段处理选择。")

    for key, entry, props, component in candidates:
        decision = decisions.get(key)
        if not decision or decision["choice"] != "custom":
            continue
        result = await advance_custom(context, data, facade, decision, props["label"], key, domain_rule)
        if result is not None:
            return result
        label = decision.get("new_label", props["label"]).strip()
        if label != props["label"].strip():
            before.setdefault(key, []).extend(_revision_changes(decision, entry, props, component, host))
            props["label"] = label
            del decisions[key]
            return _completed(data, "已记录自定义标题，继续检查是否与其他字段同名。")

    from .proposal_revision import compact_conflict_positions
    removed_ids = [edit["action_id"] for index, edit in enumerate(revision["updates"])
                   if decisions.get(f"revision_edit_{index}", {}).get("choice") in ("keep", "update")]
    skipped = {index for index in range(len(entries))
               if decisions.get(f"revision_add_{index}", {}).get("choice") in ("keep", "update")}
    compact_conflict_positions(begin["slots"], entries, host, removed_ids, skipped)
    edits, additions, updates = [], [], []
    by_key = {key: (entry, props, component) for key, entry, props, component in candidates}
    for prefix, source, target in (("edit", revision["updates"], edits), ("add", entries, additions)):
        for index, entry in enumerate(source):
            key = f"revision_{prefix}_{index}"
            changes = list(before.get(key, []))
            decision = decisions.get(key)
            if decision:
                changes.extend(_revision_changes(decision, *by_key[key], host))
            updates.extend(changes)
            additions.extend(changes)
            if decision and decision["choice"] != "add":
                if prefix == "edit":
                    revision["remove_action_ids"].append(entry["action_id"])
                continue
            target.append(entry)
    revision["updates"] = edits
    pending["plan_items"] = _omit_unchanged_updates(begin["slots"], additions, updates, host)
    data["revisionIR"] = data.pop("pendingRevisionIR")
    return _completed(data, "已完成草稿续改的同名检查，等待整批重编译。")


def set_entries(node_id, values):
    return [{"capability": "form.property.change", "slots": {"node_id": node_id, "property": prop,
             "operation": "set", "value": deepcopy(value)}} for prop, value in values.items()]
