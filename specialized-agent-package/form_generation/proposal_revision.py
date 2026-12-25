"""Continue a pending proposal without treating it as the live canvas."""
from copy import deepcopy
import hashlib
import json
from collections.abc import Mapping

from .contracts import CHANGE_KIND, CREATE_KIND
from .modes import CapabilityUnavailable


REVISION_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["proposal_id", "updates", "remove_action_ids"],
    "properties": {
        "proposal_id": {"type": "string", "minLength": 1},
        "updates": {"type": "array", "maxItems": 64, "items": {
            "type": "object", "additionalProperties": False, "required": ["action_id", "payload"],
            "properties": {"action_id": {"type": "string"},
                           "payload": {"type": "object", "description":
                               "form.add_component使用局部补丁，其他动作使用完整payload"}}}},
        "remove_action_ids": {"type": "array", "maxItems": 64, "uniqueItems": True,
                              "items": {"type": "string"}},
    },
}
REVISION_RULE = (
    "proposalDraft是宿主显式携带的未应用完整草稿，不是当前画布。用户明确要求修改该草稿时，"
    "proposal.begin.slots.draft_revision填写proposal_id、updates和remove_action_ids；"
    "updates按原actionId提交修改。修改form.add_component时，payload只写本次明确改变的顶层项或props项，"
    "Python会合并到原动作载荷并保留未提及配置；props内每个配置值整体替换，复合配置须保留未改子项，"
    "用户明确要求修改未应用新增字段的组件类型时，可在同一form.add_component局部补丁中更新componentName；"
    "actionId、clientRef及其他身份保持不变，不生成form.convert_component。类型变化后按目标组件的本地创建规则、"
    "本轮真实创建授权及整批候选校验重新编译；目标不支持或配置不兼容时照常澄清或拒绝，不静默丢弃配置。"
    "明确调整尚未应用新增字段的位置时可只提交target补丁，仍是待确认新增，不生成移动真实画布节点动作。其他动作仍提交完整payload。"
    "未修改动作由Python保留，不重新生成或遗漏；续改沿用原草稿的模式和确认卡，空画布也可续改append草稿。"
    "删除草稿建议只填写remove_action_ids，不能生成删除画布节点的动作。"
    "新增建议只使用已授权form.add_component及明确target附在同一plan_items，不使用form.field.define，"
    "label、required、options等配置平铺在payload.props，不嵌套字段IR的properties或选项存储对象。"
    "新增选择组件的props.options为非空数组，每项仅含非空字符串label和value，保留明确选项及编码。"
    "不要复制已有选项补丁的primaryKey、内部身份或其他配置。"
    "每个create工作项必须有实际新增动作，不能只在summary声称已追加；只改原草稿字段配置应规划property_changes而非create。"
    "仅追加时updates和remove_action_ids均为空，不能把草稿clientRef当作当前画布node_id。"
    "component_work.itemId是本轮任务标识，不是可复用的旧草稿节点身份。新增clientRef避开完整原草稿及当前画布；"
    "Python仅为无其他引用的冲突新增标识稳定分配新值，不改旧建议身份；存在歧义引用时拒绝，不猜测改写。"
    "本轮新增字段未指定数据库字段名称时可省略props.name，由Python按字段标题及宿主规则生成，"
    "避免当前画布、保留草稿及本批显式名称冲突；不提交空name，不重新命名旧建议。"
    "当前真实画布为空且有有效pending的replace_empty_form草稿时，用户以field_change继续向该表单新增字段，应选用该草稿并追加；"
    "明确要求form_creation创建另一张表单时不消费这份无关草稿。"
    "保留本轮真实授权、完整快照及最终确认；只讨论规则或另起新需求时不填写draft_revision。"
    "仅讨论选定提案内容时用proposal.no_change.slots.summary回答，不填写draft_revision或baseProposalId，"
    "不生成动作、不清除或替换原草稿；当前画布值仍走真实属性查询。"
    "明确引用的历史提案若没有完整可读内容，说明缺口或澄清目标，不猜测旧字段和动作。"
)


def revision_capabilities(context, *, components, properties, discussion=False):
    from .action_rules import ACTION_KINDS, CLIENT_REF_PATTERN
    from .creation import creation_options_schema
    from .proposal import proposal_capabilities
    from .reference import DESCRIPTION_CAPABILITY

    names = {"proposal.no_change", "proposal.unsupported", "proposal.needs_clarification"}
    if not discussion:
        names |= {"proposal.begin", *ACTION_KINDS, "form.property.change", "form.property.query",
                  "form.property.undo", DESCRIPTION_CAPABILITY}
    menu = proposal_capabilities(context, components=components, properties=properties, only=names)
    for entry in menu:
        if entry["capability"] != "form.add_component":
            continue
        schema = entry["slots_schema"]
        schema["additionalProperties"] = False
        schema["properties"]["payload"] = {
            "type": "object", "additionalProperties": False,
            "required": ["clientRef", "componentName", "props", "target"],
            "properties": {
                "clientRef": {"type": "string", "pattern": CLIENT_REF_PATTERN.pattern},
                "componentName": {"type": "string", "minLength": 1,
                                  "description": "仅在用户明确修改未应用新增字段类型时更新；须为真实组件类型，并通过目标创建规则及本轮宿主新增授权。"},
                "props": {"type": "object", "properties": {"options": creation_options_schema()}, "description":
                    "保留真实配置；未指定的数据库字段名称可省略，由Python补齐。全部属性仍须通过创建授权和整批语义校验。"},
                "target": {"oneOf": [
                    {"type": "object", "additionalProperties": False, "required": ["kind"],
                     "properties": {"kind": {"const": "root"}, "index": {"type": "integer", "minimum": 0}},
                     "description": "明确根级下标，或省略index表示整个物理画布末尾；下标按保留草稿与本轮新增的执行顺序计算。"},
                    {"type": "object", "additionalProperties": False,
                     "required": ["kind", "anchorNodeId", "position"],
                     "properties": {"kind": {"const": "relative"}, "anchorNodeId": {"type": "string", "minLength": 1},
                                    "position": {"enum": ["before", "after"]}}},
                ]},
            },
        }
    return menu


def snapshot_fingerprint(context):
    keys = ("snapshotScope", "schemaVersion", "target", "currentSchema", "canvas", "capabilities",
            "nodePolicies", "resolvedProperties", "fieldNameRules", "optionRules",
            "supportedActionVersions", "supportedProposalVersions")
    value = {key: context.get(key) for key in keys}
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":")).encode()).hexdigest()


def pending_proposal(context, proposal_id):
    proposal = context.get("proposalDraft")
    if not isinstance(proposal, Mapping) or proposal.get("proposalId") != proposal_id:
        raise CapabilityUnavailable("DRAFT_NOT_AVAILABLE", "未取得所引用提案的完整待确认草稿，请同步该版本后再继续。")
    if (proposal.get("protocol") != "form-agent.v1" or proposal.get("status") != "ready"
            or proposal.get("mode") not in ("append", "replace_empty_form")
            or proposal.get("contractVersion") not in ("form_agent_proposal.v1", "form_change_proposal.v1")):
        raise CapabilityUnavailable("INVALID_PROPOSAL_DRAFT", "当前材料不是可续改的完整待确认表单提案。")
    expected_contract = ("form_agent_proposal.v1" if proposal["mode"] == "replace_empty_form" else "form_change_proposal.v1")
    if proposal["contractVersion"] != expected_contract:
        raise CapabilityUnavailable("INVALID_PROPOSAL_DRAFT", "草稿模式与提案契约不一致。")
    presentation = proposal.get("presentation")
    kinds = (CREATE_KIND,) if proposal["mode"] == "replace_empty_form" else (CREATE_KIND, CHANGE_KIND)
    if not isinstance(presentation, Mapping) or presentation.get("kind") not in kinds:
        raise CapabilityUnavailable("INVALID_PROPOSAL_DRAFT", "草稿模式与确认组件不一致。")
    if context.get("proposalId") == proposal_id:
        raise CapabilityUnavailable("DRAFT_ALREADY_APPLIED", "该提案已应用，请依据最新画布继续修改。")
    if proposal.get("snapshotFingerprint") != snapshot_fingerprint(context):
        raise CapabilityUnavailable("DRAFT_SNAPSHOT_CHANGED", "画布、修订或授权已变化，不能直接续改旧草稿，请基于最新画布重新生成。")
    from .proposal import _proposal_target
    expected = _proposal_target(context)
    if not isinstance(proposal.get("target"), Mapping) or any(
            proposal["target"].get(key) != value for key, value in expected.items()):
        raise CapabilityUnavailable("DRAFT_TARGET_CHANGED", "草稿的目标或基础修订与当前画布不一致。")
    actions = proposal.get("actions")
    if not isinstance(actions, list) or not actions or len(actions) > 64:
        raise CapabilityUnavailable("INVALID_PROPOSAL_DRAFT", "待确认草稿缺少完整动作或超出批次限制。")
    from .drafts import set_action_draft
    try:
        copy = deepcopy(proposal)
        set_action_draft(copy, copy["actions"], mode=proposal["mode"], action_version=proposal["actionVersion"],
                         kind=proposal["presentation"]["kind"], title=proposal["presentation"]["title"])
        for action in actions:
            if not isinstance(action.get("display"), Mapping) or type(action["display"].get("selectedByDefault")) is not bool:
                raise ValueError("草稿动作缺少明确选择状态")
            action_item(action)
    except (KeyError, TypeError, ValueError) as error:
        raise CapabilityUnavailable("INVALID_PROPOSAL_DRAFT", "待确认草稿动作、依赖或展示结构不完整。") from error
    return deepcopy(proposal)


def action_item(action):
    from .action_rules import ACTION_KINDS
    payload = action["payload"]
    if not isinstance(payload, Mapping):
        raise ValueError("草稿动作payload必须为对象")
    if action["action"] == "form.apply_property_change":
        if set(payload) - {"nodeId", "componentName", "property", "operation", "value", "sourceNodeId", "sourceProperty"}:
            raise ValueError("属性草稿包含未支持的执行参数")
        operation = payload["operation"]
        slots = {"node_id": payload["nodeId"], "property": payload["property"], "operation": operation}
        if operation == "copy":
            slots.update(source_node_id=payload["sourceNodeId"], source_property=payload["sourceProperty"])
        elif "value" in payload:
            slots["value"] = deepcopy(payload["value"])
        return {"capability": "form.property.change", "slots": slots}
    if action["action"] not in ACTION_KINDS:
        raise ValueError("此草稿动作尚不支持续改")
    if action["action"] == "form.add_component":
        from .creation import requires_name
        props = payload.get("props")
        if (not isinstance(props, Mapping) or any(
                not isinstance(props.get(key), str) or not props[key].strip()
                for key in (("label", "name") if requires_name(payload.get("componentName")) else ("label",)))):
            raise CapabilityUnavailable("DRAFT_FIELD_INCOMPLETE", "草稿新增字段必须保留字段标题和适用的数据库字段名称。")
    return {"capability": action["action"],
            "slots": {"action_id": action["actionId"], "payload": deepcopy(payload)}}


def _merge_add_component_payload(original, patch):
    if not patch or (set(patch) == {"props"} and not patch["props"]):
        raise CapabilityUnavailable("INVALID_DRAFT_EDIT", "新增字段续改必须提供非空的局部修改。")
    merged = deepcopy(original)
    for key, value in patch.items():
        if key == "props":
            if not isinstance(value, Mapping) or not isinstance(merged.get("props"), Mapping):
                raise CapabilityUnavailable("INVALID_DRAFT_EDIT", "新增字段的属性修改必须是对象。")
            props = deepcopy(merged["props"])
            props.update(deepcopy(value))
            merged["props"] = props
        else:
            merged[key] = deepcopy(value)
    for key in ("nodeId", "fieldId", "clientRef"):
        if merged.get(key) != original.get(key):
            raise CapabilityUnavailable("INVALID_DRAFT_EDIT", "续改不能改写新增字段的身份。")
    component = merged.get("componentName")
    if not isinstance(component, str) or not component.strip():
        raise CapabilityUnavailable("INVALID_DRAFT_EDIT", "新增字段的目标组件类型必须是非空真实组件名称。")
    return merged


def _continuous_root_start(payloads):
    targets = [payload.get("target") for payload in payloads]
    if any(not isinstance(target, Mapping) or set(target) != {"kind", "index"}
           or target["kind"] != "root" or type(target["index"]) is not int or target["index"] < 0
           or target["index"] != targets[0]["index"] + offset for offset, target in enumerate(targets)):
        raise CapabilityUnavailable("DRAFT_POSITION_UNSAFE", "只能对连续的根级新增建议重排位置。")
    return targets[0]["index"]


def compact_conflict_positions(slots, entries, context, removed_ids, skipped):
    """Rebase only new slots; revision_items already compacts the retained draft."""
    if not (removed_ids or skipped):
        return
    from .proposal import _action_references
    remaining = [index for index, entry in enumerate(entries) if index not in skipped
                 and entry["capability"] == "form.add_component"]
    if not remaining or not removed_ids and remaining[-1] < min(skipped):
        return
    _, retained, work = revision_items(slots, entries, context)
    if any(item["capability"] != "form.add_component" for item in work) or any(action["dependsOn"] for action in retained):
        raise CapabilityUnavailable("DRAFT_POSITION_UNSAFE", "混合或有依赖的草稿不能在跳过同名新增后重排位置。")
    payloads = [item["slots"]["payload"] for item in work]
    prior_refs = set()
    for payload in payloads:
        if prior_refs.intersection(_action_references(payload)):
            raise CapabilityUnavailable("DRAFT_POSITION_UNSAFE", "新增建议之间存在引用，不能自动重排位置。")
        prior_refs.add(payload.get("clientRef"))
    start = _continuous_root_start(payloads)
    for index, offset in enumerate(remaining, start + len(retained) - len(removed_ids)):
        entries[offset]["slots"]["payload"]["target"]["index"] = index


def _allocate_addition_refs(original, actions, additions, context):
    from .action_rules.component import CLIENT_REF_PATTERN
    from .host import node_index
    from .proposal import _action_references

    nodes = node_index(context["currentSchema"])
    reserved = set(nodes)
    reserved.update(node.get("clientRef") for node in nodes.values() if isinstance(node.get("clientRef"), str))
    reserved.update(action["payload"]["clientRef"] for action in original["actions"]
                    if action["action"] == "form.add_component" and isinstance(action["payload"].get("clientRef"), str))
    references = set()
    used = set(reserved)
    entries = [(action["action"], action["payload"]) for action in actions]
    entries.extend((entry.get("capability"), entry.get("slots", {}).get("payload", {})) for entry in additions)
    for capability, payload in entries:
        payload = deepcopy(payload)
        if capability == "form.add_component" and isinstance(payload, Mapping):
            ref = payload.pop("clientRef", None)
            if isinstance(ref, str):
                used.add(ref)
        references.update(_action_references(payload))
    seen = set(reserved)
    for index, entry in enumerate(additions, 1):
        if entry.get("capability") != "form.add_component":
            continue
        payload = entry.get("slots", {}).get("payload")
        if not isinstance(payload, Mapping):
            continue
        ref = payload.get("clientRef")
        if not isinstance(ref, str) or not CLIENT_REF_PATTERN.fullmatch(ref):
            continue
        if ref in seen:
            if ref in references:
                raise CapabilityUnavailable("DRAFT_CLIENT_REF_AMBIGUOUS",
                    "本轮新增建议与原草稿、画布或其他新增项的标识冲突，且存在相关引用，不能确定引用目标。")
            candidate = f"revision_new_{index:03d}"
            while candidate in used:
                candidate += "_new"
            payload["clientRef"] = candidate
            used.add(candidate)
        seen.add(ref)


def revision_items(slots, items, context):
    revision = slots["draft_revision"]
    if (not isinstance(revision, Mapping) or set(revision) != {"proposal_id", "updates", "remove_action_ids"}
            or not isinstance(revision["proposal_id"], str) or not revision["proposal_id"].strip()
            or not isinstance(revision["updates"], list) or len(revision["updates"]) > 64
            or not isinstance(revision["remove_action_ids"], list) or len(revision["remove_action_ids"]) > 64
            or any(not isinstance(value, str) or not value for value in revision["remove_action_ids"])
            or len(set(revision["remove_action_ids"])) != len(revision["remove_action_ids"])
            or any(not isinstance(edit, Mapping) or set(edit) != {"action_id", "payload"}
                   or not isinstance(edit["action_id"], str) or not isinstance(edit["payload"], Mapping)
                   for edit in revision["updates"])):
        raise CapabilityUnavailable("INVALID_DRAFT_EDIT", "草稿修改必须提供真实提案标识、完整修改项和待移除动作列表。")
    original = pending_proposal(context, revision["proposal_id"])
    by_id = {action["actionId"]: action for action in original["actions"]}
    removed = set(revision["remove_action_ids"])
    updates = {}
    for edit in revision["updates"]:
        action_id = edit["action_id"]
        if (action_id in updates or action_id in removed or action_id not in by_id
                or not isinstance(edit["payload"], Mapping)):
            raise CapabilityUnavailable("INVALID_DRAFT_EDIT", "草稿修改目标重复、不存在或同时被删除。")
        updates[action_id] = edit["payload"]
    if removed - by_id.keys():
        raise CapabilityUnavailable("INVALID_DRAFT_EDIT", "要移除的建议不属于本次待确认草稿。")
    actions = []
    for original_action in original["actions"]:
        if original_action["actionId"] in removed:
            continue
        action = deepcopy(original_action)
        if set(action.get("dependsOn", [])) & removed:
            raise CapabilityUnavailable("DRAFT_DEPENDENCY_REQUIRED", "其他建议仍依赖被移除的动作，请先处理依赖。")
        if action["actionId"] in updates:
            payload = updates[action["actionId"]]
            if action["action"] == "form.add_component":
                if "target" in payload:
                    target = payload["target"]
                    fields = context["currentSchema"]["fields"]
                    allowed = {"kind", "index"} if isinstance(target, Mapping) and target.get("kind") == "root" else {"kind", "anchorNodeId", "position"}
                    if (not isinstance(target, Mapping) or set(target) - allowed
                            or target.get("kind") not in {"root", "relative"}
                            or target.get("kind") == "root" and "index" in target and (
                                type(target["index"]) is not int or not 0 <= target["index"] <= len(fields) + len(actions))
                            or target.get("kind") == "relative" and (
                                target.get("position") not in {"before", "after"}
                                or target.get("anchorNodeId") not in {node.get("id") for node in fields})):
                        raise CapabilityUnavailable("INVALID_DRAFT_EDIT", "新增建议的位置必须引用当前画布真实锚点或合法根级下标。")
                payload = _merge_add_component_payload(action["payload"], payload)
            for key in ("nodeId", "fieldId", "clientRef", *(() if action["action"] == "form.add_component" else ("target",))):
                if payload.get(key) != action["payload"].get(key):
                    raise CapabilityUnavailable("INVALID_DRAFT_EDIT", "续改不能改写动作的节点身份或位置；请另行明确新增或移动需求。")
            if action["action"] == "form.apply_property_change" and any(
                    payload.get(key) != action["payload"].get(key) for key in ("componentName", "property")):
                raise CapabilityUnavailable("INVALID_DRAFT_EDIT", "单项属性建议不能替换为另一字段或配置项。")
            action["payload"] = deepcopy(payload)
        actions.append(action)
    if removed and actions:
        if (not all(action["action"] == "form.add_component" for action in original["actions"])
                or any("target" in patch and patch["target"] != by_id[key]["payload"].get("target")
                       for key, patch in updates.items())):
            raise CapabilityUnavailable("DRAFT_POSITION_UNSAFE", "该混合或复杂位置草稿不能安全移除部分建议，请重新生成整批方案。")
        start = _continuous_root_start([action["payload"] for action in original["actions"]])
        for index, action in enumerate(actions, start):
            action["payload"]["target"]["index"] = index
    additions = [deepcopy(item) for item in items if item.get("capability") != "proposal.begin"]
    if any(item.get("capability") == "form.field.define" for item in additions):
        raise CapabilityUnavailable("DRAFT_ADDITION_ENTRY_UNSUPPORTED",
            "未应用草稿新增建议统一使用带明确target的form.add_component，不接受字段定义入口。")
    _allocate_addition_refs(original, actions, additions, context)
    from .components import CREATION_COMPONENTS
    from .creation import requires_name
    from .field_names import generate_field_name
    from .proposal import _existing_field_names

    payloads = [action["payload"] for action in actions if action["action"] == "form.add_component"]
    payloads.extend(item.get("slots", {}).get("payload") for item in additions
                    if item.get("capability") == "form.add_component")
    names = _existing_field_names(context)
    names.update(payload["props"]["name"] for payload in payloads
                 if isinstance(payload, Mapping) and isinstance(payload.get("props"), Mapping)
                 and isinstance(payload["props"].get("name"), str))
    for index, item in enumerate(additions):
        if item.get("capability") != "form.add_component":
            continue
        payload = item.get("slots", {}).get("payload")
        if not isinstance(payload, Mapping):
            continue
        component, props = payload.get("componentName"), payload.get("props")
        if (isinstance(component, str) and component in CREATION_COMPONENTS and requires_name(component)
                and isinstance(props, Mapping)
                and "name" not in props and isinstance(props.get("label"), str) and props["label"].strip()):
            payload["props"] = {**props, "name": generate_field_name(
                props["label"], component, context, names,
                answer_key=(original["proposalId"], "revision", index, payload.get("clientRef")))}
    return original, actions, [*(action_item(action) for action in actions), *additions]


def compile_revision(base, slots, items, context):
    from . import proposal as compiler
    from .drafts import set_action_draft
    original, retained, work = revision_items(slots, items, context)
    if not work:
        base.update(status="no_change", summary="已移除全部待确认建议，画布未改变。",
                    baseProposalId=original["proposalId"])
        return compiler._completed(base)
    if original["mode"] == "replace_empty_form":
        if not compiler._is_blank_canvas(context) or any(item["capability"] != "form.add_component" for item in work):
            raise CapabilityUnavailable("DRAFT_MODE_CONFLICT", "新建草稿只能在真实空白画布上续改纯新增建议。")
    base["status"] = "ready"
    kind = original["presentation"]["kind"]
    intent = "form_creation" if kind == CREATE_KIND else "field_change"
    result = compiler._compile_changes(base, {**slots, "mode": "append", "result_kind": "form_changes",
                                              "request_intent": intent}, work, context)
    if result.get("status") != "ready":
        return compiler._completed(result)
    actions = result["actions"]
    if len(actions) != len(work):
        raise CapabilityUnavailable("DRAFT_BATCH_INCOMPLETE", "续改未能保留完整批次，未生成可应用提案。")
    names = compiler._existing_field_names(context)
    nodes = compiler.node_index(context["currentSchema"])
    count = sum(compiler._is_field_node(node) for node in context["currentSchema"]["fields"])
    maximum = compiler._positive_int(compiler._field_name_rules(context).get("maxFields"), 32)
    from .creation import requires_name
    for action in actions:
        payload = action["payload"]
        if action["action"] == "form.remove_component":
            node = nodes.get(payload.get("nodeId") or payload.get("fieldId"))
            if node:
                count -= compiler._is_field_node(node)
                names.discard(node.get("props", {}).get("name"))
        if action["action"] == "form.add_component":
            props = payload["props"]
            if requires_name(payload["componentName"]):
                compiler._validate_field_name(props.get("name"), context, names)
                names.add(props["name"])
            if compiler._is_field_node(payload):
                count += 1
                if count > maximum:
                    raise CapabilityUnavailable("DRAFT_FIELD_LIMIT", "续改后的字段总数超过宿主限制。")
    final_ids = [action["actionId"] for action in retained]
    for index in range(len(retained), len(actions)):
        action_id = f"revision-new-{index + 1:03d}"
        while action_id in final_ids:
            action_id += "-new"
        final_ids.append(action_id)
    id_map = {action["actionId"]: action_id for action, action_id in zip(actions, final_ids)}
    for index, action in enumerate(actions):
        action["actionId"] = final_ids[index]
    for index, action in enumerate(actions):
        dependencies = [id_map.get(value, value) for value in action.get("dependsOn", [])]
        if index < len(retained):
            before = retained[index].get("preconditions")
            if before != action.get("preconditions"):
                raise CapabilityUnavailable("DRAFT_BEFORE_MISMATCH", "草稿原状态与当前字段不一致，不能继续应用旧建议。")
            dependencies.extend(retained[index].get("dependsOn", []))
            action["display"]["selectedByDefault"] = retained[index]["display"]["selectedByDefault"]
        action["dependsOn"] = list(dict.fromkeys(dependencies))
    version, mode = result["actionVersion"], original["mode"]
    if mode == "replace_empty_form":
        version = ("1.0" if version == compiler.CHANGE_VERSION
                   else compiler.creation_version(context, mode))
        caps = context["capabilities"]
        if "propertyEditing" in caps and not compiler.declared(context.get("supportedProposalVersions"), compiler.FORM_PROPOSAL_CONTRACT):
            raise CapabilityUnavailable("CREATE_CONTRACT_UNSUPPORTED", "宿主未授权新建提案协议。")
        compiler._require_profile_action_version(context, "form.add_component", version)
        result["contractVersion"] = compiler.FORM_PROPOSAL_CONTRACT
    compiler._validate_action_sequence(actions, context)
    set_action_draft(result, actions, mode=mode, action_version=version, kind=kind,
                     title=slots.get("title") or original["presentation"]["title"])
    result["baseProposalId"] = original["proposalId"]
    if (not slots["draft_revision"]["updates"] and not slots["draft_revision"]["remove_action_ids"]
            and len(actions) > len(retained) and all(action["action"] == "form.add_component" for action in actions)):
        from .components import COMPONENT_LABELS
        added = "、".join(
            f"“{action['payload']['props']['label']}”（{COMPONENT_LABELS.get(action['payload']['componentName'], action['payload']['componentName'])}）"
            for action in actions[len(retained):])
        unit = "字段" if all(compiler._is_field_node(action["payload"]) for action in actions) else "组件"
        result["summary"] = (
            f"已在“{result['presentation']['title']}”的待确认方案中追加：{added}。"
            f"原有{len(retained)}个{unit}保持不变，当前方案共{len(actions)}个{unit}；尚未应用到画布，也未保存。")
    return compiler._completed(result)
