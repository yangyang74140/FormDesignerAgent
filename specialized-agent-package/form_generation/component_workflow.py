"""Checkpointed component work; only the final step publishes a whole proposal."""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from html import escape
import json
import re

from .components import COMPONENT_ALIASES, COMPONENT_LABELS, OPTION_COMPONENTS, PROPERTY_COMPONENTS, get_component_rules
from .components.definitions._shared.choice import resolve_default_option
from .components.definitions.RadioGroup import COLOR_RULE
from .components.definitions.CascaderSelect import OPTION_FILL_RULE, OPTION_FILL_SCHEMA, assemble_option_fill
from .components.definitions.NumberPicker import (
    RANGE_PANEL_PROPERTIES,
    numeric_range_from_panel_values,
    range_panel_values,
)
from .components.validation import Rejected, validate_schema
from .creation import creation_availability, requires_name
from .conversion import (CONVERSION_FRAGMENT_RULE, ConversionInputError, conversion_fragment_schema,
                         normalize_conversion_fragment)
from .field_conflicts import resolve_creations, resolve_custom, resolve_revision, set_entries
from .generation_trace import traced_generate, traced_step
from .guidance import form_creation_fingerprint, is_empty_canvas
from .host import node_index
from .model_context import CONVERSATION_CONTEXT_RULE, model_host_context, requirement_context
from .modes import CapabilityUnavailable
from .proposal import (FORM_PROPOSAL_CONTRACT, FORM_PROPOSAL_STEP, compile_form_proposal,
                       _TaskHost, normalize_host_context, proposal_capabilities)
from .requirements import resolve_scope, validate_ir_scope
from .proposal_revision import REVISION_RULE, revision_capabilities
from .excel_requirements import EXCEL_MATERIAL_RULE, SOURCE_SCHEMA, has_xlsx_attachment, requests_excel_material
from .json_requirements import JSON_SOURCE_SCHEMA
from .attachment_evidence import (evidence_is_incomplete, evidence_is_scope_limited, evidence_scope_question,
                                  evidence_source_gap, plan_evidence,
                                  requests_json_material,
                                  validate_evidence_json_source)
from .document_requirements import (DOCUMENT_REQUIREMENTS_RULE, document_evidence_packet, document_source_schema,
                                    evidence_has_explicit_gap, evidence_has_messages,
                                    explicitly_references_document_or_image, explicitly_references_image,
                                    requests_document_evidence)
from .component_json_source import freeze_attachment_source, frozen_json_source
from .structured_work import model_requirement_input, structured_entries

MAX_GROUPS = 8
MAX_REQUIREMENT_ROUNDS = 10

_NATIVE_CHILDREN_RULE = OPTION_FILL_RULE + (
    "所有模型输出禁止children或完整数据源树。级联数据源按上述规则填写固定扁平槽位，"
    "由Python组装嵌套JSON；其他默认禁键及安全校验保持，不借填空输出组件树或执行指令。"
)
_CONVERSATION_RULE = (
    "平台会话历史（若有）用于理解承接、修改和引用，忽略无关历史；proposalId只是最近应用标记，不是授权。"
    + CONVERSATION_CONTEXT_RULE +
    "历史产物、节点身份不能替代本轮完整currentSchema、target、revision、profileRef与能力校验。"
    "合并原始需求和累计业务问答，不重复已回答问题，不改写已冻结值；无法对应本轮真实目标时澄清或阻断。"
)
_DEFAULT_VALUE_RULE = (
    "默认值按当前组件defaultValueRule或属性视图的valueSchema、operations及说明记录，不用统一包装替代不同组件规则。"
    "仅声明rawContentSchema的组件允许将明确的静态内容无损整理为{mode:custom,value:原内容}，Python在冻结和比较前同源归一；"
    "字符串、数字、布尔、数组和业务对象不互转，空串、0、false不等于无默认值。"
    "无默认值和系统日期/时间须用该组件已登记的显式模式，系统模式不提前计算当前时间；"
    "明确自定义文字undefined/systemDate不按模式词猜测。清空、重置和删除覆盖不是set，不填带value的替代默认对象，"
    "也不标configuration_complete；公式、远程默认值及未授权操作仍拒绝。未加载目标规则时保留原明确值与业务要求，不能猜测或删减。"
)
_CLARIFICATION_RULE = (
    "业务含义、目标或用户明确要求确认的事项尚未确定时，必须输出结构化问题并调用原生问题澄清，"
    "不能只在summary、requirements、拒绝理由或平台计划中写“请确认”，也不能猜测同音词、错别字。"
    "同批含未支持要求时，已识别的业务歧义仍先澄清，回答后保留全部原要求重新校验；"
    "确认含义不授予选项增删、排序或其他未支持能力，不自动应用或保存。"
    "仅有确定的能力缺失且没有业务歧义时记录unsupported；可独立完成的其他需求继续生成待确认提案，不询问授权、内部标识或无效的执行确认。"
)
_MOVEMENT_RULE = (
    "已有字段移动使用form.move_component，源和锚点必须来自本轮真实画布，且源canMove=true、动作获准；不删除重建，移动本身不修改身份、绑定或其他配置。"
    "表单最后指整个画布所有组件之后（包括按钮、说明），target={kind:root}不带index；前后为relative、anchorNodeId、before/after。"
    "明确移动要求不能自行判为无变更，是否无需移动由完整快照编译器判断。"
    "新增并定位只新增到目标位置，不移动尚不存在的节点；新增名称或类型不全先业务补齐，最终仍须点击应用，未创建。"
    "仅要求移动但画布找不到字段时，先问是否新增及补齐，不改选其他字段、不声称已创建；未应用草稿新增字段改位置仍续改原add.target并待应用。"
    "已有字段纯移动由实时消费端在真实宿主复验后直接执行；混合新增或其他修改仍整批确认。"
    "生成阶段只简洁表达待移动意图，不提前声称已移动；收到真实applied回执后，简洁准确地说明实际完成结果，避免重复解释提案准备、执行过程和无关状态，不能声称已保存。"
    "多字段按最终位置而非动作顺序说明，去向相同且相邻的合并，去向不同的分别说明。"
)
_MOVE_PLAN_RULE = (
    "规划只用本轮host_index的真实节点，示例不提供身份或授权。已有字段移动用operation=form_actions、capability=form.move_component，"
    "node_id取源nodeId，label与component_name保留当前标题与类型。每项requirements写清移动位置和全部其他要求。"
    "新增定位或移动的统一位置仅放在顶层slots.target，不能给items成员添加target；位置不是语义属性。"
    "纯移动properties和confirmed均为空数组。同一字段同时改标题时只规划一个可执行项，properties列label，confirmed用property=label、value为新标题。"
)
_MOVE_FRAGMENT_RULE = (
    "移动工作项的currentSchema.fields保留完整根节点顺序，非当前项只展示轻量身份摘要，不授予其修改权限。"
    "明确移动必须生成form.move_component，slots.payload包含真实nodeId和target，不能自行用proposal.no_change省略动作。"
    "同一字段还要求修改属性时，在同一组另列form.property.change，不把属性写入移动动作。"
)
_MOVE_PLAN_EXAMPLE = {
    "input": "示例画布中姓名是可移动且可改标题的Input，nodeId为example_field。将姓名移动到最后并改名为学生姓名。",
    "output": {"capability": "form.work.plan", "slots": {
        "summary": "将姓名移至表单最后并改为学生姓名。", "request_intent": "field_change", "mode": "append",
        "clarification_required": False, "target": {"kind": "root"}, "items": [{
            "operation": "form_actions", "capability": "form.move_component", "node_id": "example_field",
            "label": "姓名", "component_name": "Input", "requirements": "将姓名移至所有组件之后并改名为学生姓名。",
            "properties": ["label"], "confirmed": [{"property": "label", "value": "学生姓名"}],
        }],
    }},
}
_INDEPENDENT_REQUIREMENTS_RULE = (
    "将可独立完成的需求与未支持需求分别规划并保留，不因同一字段的一个能力缺失否决其他独立修改。"
    "例如“总体满意度移到最后，且标题叫满意度”：若移动未授权，仍为标题生成待确认提案，"
    "另用operation=unsupported、independent=true记录移动及真实原因，不再要求用户先接受只改名。"
    "independent用于可独立排除的能力缺失项及component_issues中的独立组件规划问题；用户明确要求两项必须同时成立、创建字段的必要约束、"
    "复合配置、引用依赖、附件完整性或安全校验失败不能拆开，不得用删除重建绕过移动或身份限制。"
    "未纳入项与原因由Python汇总说明；可交付动作仍整批校验。含未纳入诊断、新增或其他修改时等待最终应用确认；完整纯移动仅由实时宿主复验后执行，Agent不应用或保存。"
)
_COMPONENT_PLANNING_RULE = (
    "组件规划中的局部不确定性不阻塞其他独立字段。无法确定具体组件、无法映射已登记类型或"
    "整个组件暂不能生成时，仍按原序保留完整组件及已知配置，在component_issues逐项填写"
    "{component_index:从1开始的原组件序号,reason:具体无法生成原因,independent:是否可独立不生成}。"
    "普通需求序号对应items；附件序号对应完整提取后的字段（多表按原表顺序），不先删除问题字段。"
    "文档中的问题组件也保留在document_source.fields，可省略未确定的component_name，"
    "局部问题写component_issues，不把它升级成整份文档unsupported或全局问题。"
    "材料完整时document_source仍可ready；unsupported_requirements仅保留不能独立排除的要求。"
    "仅因问题组件选择未定不要求用户先确认只生成其余组件，不猜测替代类型，最终逐项说明未生成项。"
    "用户明确要求全部同时成立时require_all_components=true；引用依赖、复合要求、"
    "安全或全局授权问题不得标记independent，不以此跳过运行时编译失败。"
    "文档解析仅部分覆盖但已有可核验fields时使用document_source.status=partial及coverage_assessment=incomplete，"
    "保留已识别字段继续编译，并在提案说明可能遗漏字段；不能把部分证据说成完整。"
    "既有草稿续改、已有节点修改和转换不通过本入口跳过校验；其余组件仍须完整编译并最终确认应用。"
)
_COMPONENT_IR_STATUS_RULE = (
    "当前组件组的状态项目与配置片段必须符合互斥规则：proposal.needs_clarification可与当前组配置片段一起返回；"
    "proposal.unsupported必须是当前组唯一plan_item，且仅在整个当前工作项无法执行时使用；"
    "proposal.no_change仅用于operation=no_change，且必须是唯一plan_item。"
    "规划阶段已单列在independently_unsupported中的独立未支持要求由Python保留并汇总，不要在这里重复输出proposal.unsupported；"
    "普通新增字段返回proposal.unsupported表示整个该字段不生成；若误与form.field.define混合，Python只在该字段独立、材料满足各自可用性规则且未要求全字段同时成立时记录该字段未纳入并继续其他字段。"
    "不能静默遗漏配置、用局部unsupported否决其余独立需求，或在拒绝/无变更状态中夹带配置片段。"
)
_PLANNING_CAPABILITY_RULE = (
    "骨架负责识别完整需求、真实目标和需要加载的规则，不代替逐组件编译器判断最终可执行性。"
    "host_index.capabilityIndex是本轮真实动作及转换协商摘要，nodes.bindingState来自真实props.sourceFieldId；"
    "unbound表示未入库，persisted表示已入库，unknown表示绑定值非法。不能用表单已保存、saved、disabledName或缺少saved=false否定未入库字段转换。"
    "本地已实现新增、已有属性修改/复制/查询/撤销、组件原子转换、受控删除、容器配置和未应用草稿续改；"
    "只读组件说明与当前值读取授权分开。propertyIndex是识别索引，不是本轮写入白名单；"
    "索引未加载、源组件没有目标属性、可补齐业务值或需要原生转换确认，不等于功能不支持。"
    "对本地已有受控路径且没有明确禁止证据的需求，规划原操作并交后续真实规则与完整快照校验；"
    "只有确定的能力缺失才用unsupported并说明具体要求和依据，不根据历史失败或常识猜测未授权。"
    "components[].create是与新增菜单同源的本轮基础创建状态；supported=true表示可沿受控新增路径继续，"
    "不能因画布没有该组件、已有属性未授权或没有原始form.add_component菜单而声称平台缺少它。"
    "supported=false时保留code/reason，能力版本或完整快照错误不能改说某个组件不存在；属性和值仍逐项校验。"
    "已登记组件的relatedField支持设置/改绑和解除：properties列relatedField，related_field_operation标set或clear；"
    "设置/改绑由Python按两轮原生问题澄清选择真实来源和接口字段，confirmed不猜测来源或字段标识；"
    "解除不提供value。不因缺少第二轮目录就判能力不支持；目标类型取真实组件，各组件目录不可串用；新增、复制及其他接口暂缓仍不开放。"
    "动作未授权、已入库或非法绑定的转换、显式锁、引用、端/布局、接口暂缓及材料完整性仍不能放宽。"
)
_CONVERSION_WORK_RULE = (
    "已有字段改为另一组件使用operation=form_actions、capability=form.convert_component；"
    "component_name保持源节点真实类型，target_component_name记录目标类型，node_id固定源节点。"
    "同类组件之间也走此路径，例如Input转Input.TextArea、Radio.Group转SelectSingle；"
    "目标类型与源类型完全相同则按普通属性修改规划，不删除重建。"
    "转换和目标配置放同一工作项，properties/confirmed按目标组件语义解释，不能按源组件权限否决。"
    "Input.TextArea的显示计数器及最大字数使用同一textLengthLimit，例如最多100字为textLengthLimit=100，"
    "不拆成showLimitHint/textMaxLength。不复制旧props，Python按双方登记规则迁移同名语义属性，"
    "明确目标配置优先，不能迁移name、身份或绑定。目标行数未定及选择类转换确认由现有原生澄清处理，"
    "保留转换与配置要求，不在骨架直接拒绝或改成手工操作建议。"
)
WORK_PLAN_STEP = "form_work_plan"
ASSEMBLE_STEP = "form_work_assemble"
_VERSION = "component-work.v3"
_OPERATIONS = ("create", "property_changes", "form_actions", "property_query", "property_undo",
               "component_description", "form_config", "unsupported", "no_change")
_CONFIRMED_SCHEMA = {"type": "array", "maxItems": 64, "items": {"type": "object", "additionalProperties": False,
    "required": ["property", "value"], "properties": {"property": {"type": "string", "minLength": 1}, "value": {}}}}
_NULL_TEXT = {"type": ["string", "null"], "maxLength": 4000}
_ITEM_SCHEMA = {"type": "object", "additionalProperties": False,
    "required": ["operation", "label", "component_name", "node_id", "requirements", "properties", "confirmed"],
    "properties": {
        "operation": {"type": "string", "enum": list(_OPERATIONS)},
        "label": deepcopy(_NULL_TEXT), "component_name": deepcopy(_NULL_TEXT), "node_id": deepcopy(_NULL_TEXT),
        "requirements": {"type": "string", "minLength": 1, "maxLength": 4000},
        "name": {"type": "string", "minLength": 1},
        "confirmed": deepcopy(_CONFIRMED_SCHEMA),
        "configuration_complete": {"type": "boolean", "description":
            "仅当前工作项全部设置已在身份槽位与confirmed完整表达、均为明确赋值且无需再解释requirements时为true。"
            "仍有语义判断、推荐选项、复制、清空/重置/删除覆盖、选项补丁、未知配置或复合值整理时为false或省略；不授予执行能力。"},
        "properties": {"type": "array", "maxItems": 64, "uniqueItems": True,
                       "items": {"type": "string", "minLength": 1}},
        "capability": {"type": "string", "minLength": 1},
        "related_field_operation": {"enum": ["set", "clear"], "description":
            "仅已登记组件已有字段的relatedField：设置/改绑为set，解除关联为clear。set由Python两轮问题澄清及真实HTTP目录读取填值，不在confirmed猜字段ID。"},
        "target_component_name": {**deepcopy(_NULL_TEXT),
            "description": "仅组件转换使用；component_name仍是源节点真实类型，此处记录目标组件类型。"},
        "independent": {"type": "boolean", "description": "仅unsupported可用；能力缺失或已记录的组件规划问题与其他需求无依赖，可单独说明而不否决其余提案。"},
        "references": {"type": "array", "maxItems": 20, "items": {
            "type": "object", "additionalProperties": False, "required": ["node_id", "property"],
            "properties": {"node_id": {"type": "string", "minLength": 1},
                           "property": {"type": "string", "minLength": 1}}}},
    }}
_PLAN_SCHEMA = {"type": "object", "additionalProperties": False,
    "required": ["summary", "request_intent", "mode", "items", "clarification_required"], "properties": {
        "summary": {"type": "string", "minLength": 1, "maxLength": 4000},
        "title": {"type": "string", "minLength": 1, "maxLength": 4000},
        "shared_requirements": {"type": "string", "maxLength": 4000, "description":
            "与每项requirements合起来无损覆盖原需求及累计回答的跨组件共同约束；无共同约束填空串。"
            "仅确认作用域可完整拆分时提供，否则省略，后续继续使用完整原文。"},
        "request_intent": {"enum": ["form_creation", "field_change", "other"]},
        "mode": {"enum": ["append", "replace_empty_form"]},
        "base_proposal_id": {"type": "string", "minLength": 1,
                             "description": "解释或修改本轮完整proposalDraft时填写其真实proposalId；纯解释用no_change工作项。"},
        "items": {"type": "array", "minItems": 0, "items": _ITEM_SCHEMA,
                  "description": "普通需求逐组件列出；仅附件来源由Python提取骨架或存在真实业务澄清问题时可为空。"},
        "target": deepcopy(SOURCE_SCHEMA["properties"]["target"]),
        "require_all_components": {"type": "boolean",
            "description": "仅用户明确要求所有组件必须同时成立时为true，不能交付局部结果。"},
        "component_issues": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["component_index", "reason", "independent"],
            "properties": {
                "component_index": {"type": "integer", "minimum": 1},
                "reason": {"type": "string", "minLength": 1, "maxLength": 4000},
                "independent": {"type": "boolean"},
            }}},
        "clarification_required": {"type": "boolean", "description":
                                  "保留字段或不可拆分要求有业务歧义则必须提供question，即使items含unsupported；仅独立组件规划问题写component_issues，不全局提问。"},
        "question": {"type": "string", "minLength": 1, "maxLength": 4000},
        "choices": {"type": "array", "maxItems": 20, "uniqueItems": True,
                    "items": {"type": "string", "minLength": 1, "maxLength": 4000}},
        "scenario_options": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "object",
            "additionalProperties": False, "required": ["label", "description"], "properties": {
                "label": {"type": "string", "minLength": 1}, "description": {"type": "string", "minLength": 1}}}},
        "excel_source": deepcopy(SOURCE_SCHEMA),
        "json_source": deepcopy(JSON_SOURCE_SCHEMA),
        "document_source": {"type": "object"},
    }}


def _json(value):
    return json.loads(json.dumps(value, ensure_ascii=False, allow_nan=False))


def _budget(value):
    # A local byte safeguard, not a platform component-count or checkpoint limit.
    serialized = json.dumps(value, ensure_ascii=False, allow_nan=False)
    if len(serialized.encode()) > 4 * 1024 * 1024:
        raise ValueError("本轮完整草稿超过Agent本地4 MiB安全预算；未截断需求或返回部分草稿。")
    return json.loads(serialized)


class _WorkState(dict):
    """Private task-owned state; persistence still validates a detached JSON envelope."""


def _completed(data, summary="已保存内部组件工作检查点。"):
    output = data if isinstance(data, _WorkState) else _budget(data)
    return {"status": "completed", "output": output, "summary": summary}


def _work_summary(previous, updated):
    previous_items = {item["itemId"]: item for item in previous.get("items", [])}
    changed = None
    for item in updated.get("items", []):
        before = previous_items.get(item["itemId"])
        if before is not None and any(item.get(key) != before.get(key)
                                      for key in ("completedGroups", "status", "operation")):
            changed = item
            break
    pending = updated.get("pending")
    if changed is None and isinstance(pending, Mapping):
        index = pending.get("component")
        items = updated.get("items", [])
        changed = items[index] if isinstance(index, int) and 0 <= index < len(items) else None
    label = changed.get("label") if isinstance(changed, Mapping) else None
    operation = changed.get("operation") if isinstance(changed, Mapping) else None
    if operation == "form_config":
        return "已整理表单整体设置；尚未修改画布。"
    if not label:
        return "已整理本次表单变更；尚未修改画布。"
    if operation == "create":
        return f'已整理“{label}”字段配置；尚未创建。'
    if operation == "form_actions" and changed.get("capability") == "form.move_component":
        return f'正在处理“{label}”字段的位置调整。'
    if operation == "form_actions" and changed.get("capability") == "form.remove_component":
        return f'已整理“{label}”字段的删除方案；尚未删除。'
    if operation == "form_actions" and changed.get("capability") == "form.convert_component":
        return f'已整理“{label}”字段的类型调整；尚未修改画布。'
    if operation == "property_undo":
        return f'已整理“{label}”字段的撤销请求；尚未执行。'
    if operation == "no_change":
        return "当前无需修改表单。"
    if operation == "unsupported":
        return f'“{label}”字段的部分要求暂不支持；画布未修改。'
    if operation == "property_query":
        return f'已读取“{label}”字段的当前配置。'
    if operation == "component_description":
        return f'已整理“{label}”组件的配置说明。'
    return f'已整理“{label}”字段的本次配置；尚未修改画布。'


def _proposal_progress_summary(proposal):
    status = proposal.get("status")
    summary = proposal.get("summary") or ""
    actions = proposal.get("actions") if isinstance(proposal.get("actions"), list) else []
    if status == "ready":
        if actions and all(isinstance(action, Mapping) and action.get("action") == "form.move_component"
                           for action in actions):
            return summary.strip()
        if actions:
            return f"方案已通过检查，等待确认应用：{summary}"
        return f"结果已准备：{summary}".strip()
    if status == "needs_clarification":
        question = proposal.get("question")
        detail = question if isinstance(question, str) and question else summary
        return f"还需要补充信息：{detail} 画布未修改。".strip()
    if status == "unsupported":
        return f"{summary} 画布未修改。".strip()
    if status == "no_change":
        return summary or "当前无需修改表单。"
    return "方案检查未完成；尚未修改画布或保存。"


class _RoundLimit(ValueError):
    pass


class _FragmentMissing(ValueError):
    def __init__(self, item, group_index, missing, seen):
        component = item.get("target_component_name") or item["component_name"]
        rules = get_component_rules(component) if component in PROPERTY_COMPONENTS else None
        from .creation import BASIC_PROPERTIES, FIELD_LABELS
        registered = (set(rules.properties) if rules else set()) | (BASIC_PROPERTIES if item["operation"] == "create" else set())
        labels = [(rules.property_metadata(prop).get("label") if rules else None) or FIELD_LABELS.get(prop, prop)
                  for prop in sorted(missing & registered)]
        if missing - registered:
            labels.append("未登记配置")
        super().__init__(f'当前组件工作组遗漏明确要求的配置（{"、".join(labels)}），不能当作部分完成。')
        self.diagnostic = {"code": "FORM_COMPONENT_FRAGMENT_MISSING", "validationRevision": "creation-gaps.v2",
            "itemId": item["itemId"], "componentName": component, "operation": item["operation"],
            "groupIndex": group_index, "missingProperties": sorted(missing & registered),
            "providedProperties": sorted(seen & registered), "unknownPropertyCount": len(missing - registered)}


class _FormConfigValueNeedsClarification(ValueError):
    def __init__(self, prop, value):
        self.property, self.value = prop, deepcopy(value)
        super().__init__("表单容器配置值需要原生澄清。")


class _UnknownPlanProperties(ValueError):
    def __init__(self, item, unknown, *, reason="unmapped", prop=None):
        ordinal = int(item["itemId"].rsplit("_", 1)[1])
        label = COMPONENT_LABELS.get(item["component_name"], "当前组件")
        reasons = {
            "unmapped": "加载组件规则后仍未能识别对应配置",
            "invalid_mapping": "内部属性对齐结果不完整或结构不合法",
            "conflicting_values": "同一配置存在不一致的明确值",
        }
        detail = reasons[reason]
        if prop is not None:
            from .creation import property_label
            detail = f"“{property_label(item['component_name'], prop)}”：{detail}"
        super().__init__(f"第{ordinal}项（{label}）有{len(unknown)}项规划配置无法对应已登记属性；"
                         f"{detail}；未省略要求，也未生成或应用部分表单。")
        self.diagnostic = {"code": "FORM_COMPONENT_PLAN_PROPERTIES_INVALID", "validationRevision": "plan-properties.v3",
            "itemId": item["itemId"], "componentName": item["component_name"], "operation": item["operation"],
            "unknownPropertyCount": len(unknown), "reason": reason,
            **({"property": prop} if prop is not None else {})}


class _UndeclaredSlots(ValueError):
    def __init__(self, path, unknown, allowed):
        summary = (f"生成结果中有{len(unknown)}项配置不符合当前组件的结构要求；"
                   "具体位置已记录诊断，未省略配置或生成部分表单。")
        if isinstance(path, str) and path.startswith("form.work.plan.slots"):
            summary = f"{summary} 位置：{path}。"
            path = "$" + path[len("form.work.plan.slots"):]
        super().__init__(summary)
        self.diagnostic = {"code": "FORM_COMPONENT_IR_SLOTS_INVALID", "validationRevision": "ir-slots.v1",
            "path": path, "unknownSlotCount": len(unknown), "allowedSlots": sorted(allowed)}


class _IRStructureInvalid(ValueError):
    def __init__(self, path, reason, *, missing=()):
        path = _safe_ir_path(path)
        missing = sorted(set(missing) & _PLAN_DIAGNOSTIC_KEYS)
        details = {
            "missing_required": "缺少必填配置槽位" + (f"（{'、'.join(missing)}）" if missing else ""),
            "invalid_value": "配置类型、格式或范围不符合当前声明",
            "frozen_value": "配置偏离本轮冻结值",
            "unauthorized_value": "配置不在本轮授权候选中",
            "object_size": "配置对象成员数量不符合声明",
            "array_size": "配置数组数量不符合声明",
            "duplicate_items": "配置数组含重复项",
            "union_no_match": "未匹配任何已登记结构分支",
            "union_ambiguous": "同时匹配多个互斥结构分支",
            "unsupported_capability": "当前续改未登记此能力入口",
        }
        self.diagnostic = {"code": "FORM_COMPONENT_IR_STRUCTURE_INVALID", "validationRevision": "ir-structure.v1",
                           "path": path, "reason": reason}
        if missing:
            self.diagnostic["missingSlots"] = missing
        super().__init__(f"生成结果的受控IR结构错误，位置：{path}；{details[reason]}。未生成或应用部分方案。")

    def set_context(self, component_name=None, prop=None):
        component_name = component_name if component_name in COMPONENT_LABELS else None
        prop = prop if prop in _PLAN_DIAGNOSTIC_KEYS else None
        component_label = COMPONENT_LABELS.get(component_name, "组件")
        property_label_text = None
        if component_name and prop:
            from .creation import FIELD_LABELS, property_label
            property_label_text = FIELD_LABELS.get(prop) or property_label(component_name, prop)
        self.diagnostic.update({
            **({"componentName": component_name} if component_name else {}),
            "componentLabel": component_label,
            **({"property": prop} if prop else {}),
            **({"propertyLabel": property_label_text} if property_label_text else {}),
        })
        prop_label = property_label_text or ("字段类型" if prop == "component_name" else "组件配置结构")
        reason = {
            "missing_required": "缺少必填配置槽位",
            "invalid_value": "类型、格式或范围不符合当前 schema",
            "frozen_value": "与当前冻结值不一致",
            "unauthorized_value": "不属于当前授权候选",
            "object_size": "配置对象成员数量不符合声明",
            "array_size": "配置数组数量不符合声明",
            "duplicate_items": "配置数组含重复项",
            "union_no_match": "没有匹配的有效结构分支",
            "union_ambiguous": "同时匹配多个互斥结构分支",
        }.get(self.diagnostic["reason"], "不符合当前结构约束")
        self.args = (f'{component_label}的“{prop_label}”配置结构错误：{reason}；未生成或应用部分提案。',)


class _RequiredChangeMissing(ValueError):
    def __init__(self, index, capabilities):
        super().__init__("明确要求的组件配置不能仅凭模型无变更声明省略；应生成原能力片段交编译器校验。")
        self.diagnostic = {"code": "FORM_COMPONENT_REQUIRED_CHANGE_MISSING", "validationStage": "plugin_ir",
            "capability": "proposal.no_change", "path": f"$.plan_items[{index}].capability",
            "actual": "proposal.no_change", "expected": sorted(
                name for name in capabilities if not name.startswith("proposal."))}


class _CreationRefusalMismatch(ValueError):
    def __init__(self, item):
        super().__init__("生成结果声称组件不可新增，但与本轮真实新增授权矛盾；未生成或应用部分表单。")
        self.diagnostic = {"code": "FORM_CREATION_REFUSAL_CONTRADICTION",
                           "itemId": item["itemId"], "componentName": item["component_name"]}


def _failed(error, code="component_workflow_invalid"):
    if isinstance(error, _RoundLimit):
        code = "form_guidance_round_limit"
    result = {"status": "failed", "error_code": code, "summary": str(error), "abort_run": True}
    if isinstance(error, (_FragmentMissing, _UnknownPlanProperties, _UndeclaredSlots,
                          _IRStructureInvalid, _CreationRefusalMismatch, _RequiredChangeMissing)):
        result["diagnostics"] = [deepcopy(error.diagnostic)]
        if isinstance(error, (_UnknownPlanProperties, _IRStructureInvalid)):
            result["diagnostics"][0]["source"] = code
        if isinstance(error, _IRStructureInvalid) and error.diagnostic.get("capability"):
            result["summary"] = f"{error.diagnostic['capability']}：{error}"
        if isinstance(error, _UndeclaredSlots):
            result["diagnostics"][0]["source"] = code
            if error.diagnostic.get("itemId"):
                ordinal = int(error.diagnostic["itemId"].rsplit("_", 1)[1])
                label = COMPONENT_LABELS.get(error.diagnostic.get("componentName"), "当前组件")
                result["summary"] = f"第{ordinal}项（{label}）：{error}"
    elif isinstance(error, ConversionInputError):
        result["diagnostics"] = [{**deepcopy(error.diagnostic), "message": str(error), "source": code}]
    elif isinstance(error, Rejected):
        result["summary"] = error.message
        result["diagnostics"] = [{**deepcopy(getattr(error, "diagnostic", {})),
                                  "code": error.code, "message": error.message, "source": code}]
    elif isinstance(error, CapabilityUnavailable):
        result["diagnostics"] = [{"code": error.code, "message": str(error)}]
    return result


def _check_requirement_budget(data):
    if len(data.get("clarificationHistory", [])) >= MAX_REQUIREMENT_ROUNDS:
        raise _RoundLimit("已达10轮业务澄清上限，仍缺少必要信息；未生成或应用变更。")


def _envelope(result):
    return dict(result) if isinstance(result, Mapping) else {
        key: getattr(result, key) for key in (
            "status", "output", "summary", "diagnostics", "error_code", "abort_run"
        )
        if hasattr(result, key)}


def _validate_step_result(result, stage):
    if not isinstance(result, Mapping):
        raise ValueError(f"{stage}步骤未返回有效结果对象，不能继续处理或交付提案。")
    if result.get("status") != "completed":
        if result.get("status") == "failed" and result.get("abort_run") is not True:
            return {**result, "abort_run": True}
        return result
    if not isinstance(result.get("output"), Mapping):
        raise ValueError(f"{stage}步骤标记完成但未返回有效output，不能继续处理或交付提案。")
    return result


def _original(value):
    if isinstance(value, Mapping) and "user_input" in value and any(key in value for key in (
            "intent_context", "specialized_context", "specialized_slot_state", "task_plan",
            "tool_requirement_summary", "document_evidence")):
        original = deepcopy(value["user_input"])
        sources = {key: deepcopy(value[key]) for key in (
            "excel_source", "json_source", "document_evidence", "attachment_evidence", "evidence_scope_pending")
                   if key in value and value[key] is not None}
        if sources:
            if isinstance(original, Mapping):
                original = {**original, **sources}
            else:
                original = {"original_request": original, **sources}
        return original
    return deepcopy(value)


def _current_request_text(value):
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return " ".join(_current_request_text(item) for item in value)
    if not isinstance(value, Mapping):
        return ""
    if value.get("role") not in (None, "user"):
        return ""
    return " ".join(
        _current_request_text(value[key])
        for key in ("user_input", "original_request", "text", "message", "content")
        if key in value
    )


def _current_attachment_metadata(raw_user_input, user_input):
    metadata = []
    for source in (raw_user_input, user_input):
        if not isinstance(source, Mapping):
            continue
        for key in ("attachments", "attachment", "files", "file", "attachment_scope_context"):
            if key in source:
                metadata.append(source[key])
    return metadata


def _attachment_has_extension(value, extensions):
    from pathlib import PurePath

    if isinstance(value, Mapping):
        for key in ("filename", "file_name", "name", "path"):
            candidate = value.get(key)
            if isinstance(candidate, str) and PurePath(candidate.split("?", 1)[0]).suffix.lower() in extensions:
                return True
        return any(_attachment_has_extension(child, extensions)
                   for key in ("attachments", "attachment", "files", "file", "artifact_identities")
                   if key in value
                   for child in (value[key],))
    if isinstance(value, list):
        return any(_attachment_has_extension(item, extensions) for item in value)
    return False


def _attachment_names(value):
    """Collect user-visible attachment names for evidence target binding."""
    from pathlib import PurePath

    names = []
    if isinstance(value, Mapping):
        for key in ("filename", "file_name", "name", "path"):
            candidate = value.get(key)
            if isinstance(candidate, str) and candidate.strip():
                name = PurePath(candidate.split("?", 1)[0]).name
                if name and name not in names:
                    names.append(name)
        for key in ("attachments", "attachment", "files", "file", "artifact_identities"):
            if key in value:
                for name in _attachment_names(value[key]):
                    if name not in names:
                        names.append(name)
    elif isinstance(value, list):
        for item in value:
            for name in _attachment_names(item):
                if name not in names:
                    names.append(name)
    return names


def _bound_evidence_question(question, attachment_metadata):
    """Make the read query identify the prepared attachment without choosing an ID."""
    question = question.strip()
    names = []
    for metadata in attachment_metadata:
        for name in _attachment_names(metadata):
            if name not in names:
                names.append(name)
    additions = []
    if names:
        listed = "、".join(names)
        if not any(name.casefold() in question.casefold() for name in names):
            additions.append(f"本轮已上传附件：{listed}。请读取该附件。")
    if not re.search(r"(?:完整|全部|表单项|选定范围)", question):
        additions.append("请返回用于生成或追加表单的完整选定字段范围及其原文。")
    if not additions:
        return question[:4000]
    suffix = "\n" + "\n".join(additions)
    if len(question) + len(suffix) <= 4000:
        return question + suffix
    return question[:max(1, 4000 - len(suffix))].rstrip() + suffix


def _without_attachment_material(value):
    if isinstance(value, Mapping):
        return {key: _without_attachment_material(item) for key, item in value.items()
                if key not in {"excel_source", "json_source", "document_evidence", "attachment_evidence"}}
    if isinstance(value, list):
        return [_without_attachment_material(item) for item in value]
    return deepcopy(value)


def _fingerprint(context, *, binding=False):
    from .proposal import _host_context_source
    source = _host_context_source(context)
    source = source if isinstance(source, Mapping) else {}
    snapshot = {key: source[key] for key in (
        "requestId", "snapshotScope", "target", "schemaVersion", "currentSchema", "selection", "canvas",
        "resolvedProperties", "nodePolicies", "fieldNameRules", "optionRules", "history", "rules", "linkages",
        "executionResult", "proposalDraft", "proposalId", "proposal_id") if key in source}
    snapshot["capabilities"] = source.get("capabilities", {})
    config = source.get("service_config")
    if isinstance(config, Mapping) and "base_url" in config:
        snapshot["relatedApiBase"] = config["base_url"]
    if binding:
        snapshot.pop("requestId", None)
    return form_creation_fingerprint(snapshot)


def _validate_checkpoint(context, data):
    if (not isinstance(data, dict) or data.get("version") != _VERSION
            or not isinstance(data.get("items"), list) or not data["items"]
            or "original_input" not in data):
        raise ValueError("缺少当前逐组件工作检查点；不兼容旧内部草稿，不能重跑前序模型。")
    if data.get("hostFingerprint") != _fingerprint(context):
        raise ValueError("画布、未保存配置、修订或授权已变化，请基于最新上下文重新发起。")
    for index, item in enumerate(data["items"], 1):
        if (not isinstance(item, dict) or item.get("itemId") != f"component_{index:02d}"
                or item.get("operation") not in _OPERATIONS):
            raise ValueError("组件骨架的稳定标识或操作非法。")


def _task_host(context):
    from .related_fields import metadata
    host = _TaskHost(normalize_host_context(context))
    host.related_metadata = metadata(getattr(context, "inputs", {}) or {})
    return host


def _checkpoint(context, *, resolve=True):
    data = context.inputs
    if not isinstance(context, _PlanContext) or not isinstance(data, _WorkState):
        data = _budget(data)
    _validate_checkpoint(context, data)
    return data, _task_host(context) if resolve else None


def _groups(component, properties):
    """Keep connected semantic dependencies indivisible; pack independent sets."""
    props = list(dict.fromkeys(properties))
    if not props:
        return [[]]
    rules = get_component_rules(component) if component in PROPERTY_COMPONENTS else None
    linked = {prop: {prop} for prop in props}
    if rules:
        closures = {}
        for prop in props:
            pending, visited = [prop], set()
            while pending:
                current = pending.pop()
                if current in visited:
                    continue
                visited.add(current)
                pending.extend(rules.dependencies(current))
            closures[prop] = visited
        for prop in props:
            for other in props:
                if closures[prop] & closures[other]:
                    linked[prop].add(other)
                    linked[other].add(prop)
    clusters, seen = [], set()
    for prop in props:
        if prop in seen:
            continue
        pending, cluster = [prop], set()
        while pending:
            current = pending.pop()
            if current not in cluster:
                cluster.add(current)
                pending.extend(linked[current] - cluster)
        seen.update(cluster)
        clusters.append([candidate for candidate in props if candidate in cluster])
    groups = []
    for cluster in clusters:
        if groups and len(groups[-1]) + len(cluster) <= 4:
            groups[-1].extend(cluster)
        else:
            groups.append(cluster)
    if len(groups) > MAX_GROUPS:
        raise ValueError("当前组件的独立配置组超过8组，请缩小本次配置范围；未丢弃配置。")
    return groups


def _item_groups(item):
    if item["operation"] not in {"create", "property_changes", "property_query", "form_config"}:
        return [item["properties"]]
    if item["operation"] != "create":
        return _groups(item["component_name"], item["properties"])
    from .creation import BASIC_PROPERTIES
    basic = [prop for prop in item["properties"] if prop in BASIC_PROPERTIES]
    groups = _groups(item["component_name"], [prop for prop in item["properties"] if prop not in BASIC_PROPERTIES])
    groups[0] = basic + groups[0]
    return groups


def _check_current(context, data):
    if data["hostFingerprint"] != _fingerprint(context):
        raise ValueError("模型工作期间画布、修订或授权发生变化。")


def _unique_targets(items):
    targets = [item["node_id"] for item in items if item.get("node_id")
               and not (item["operation"] == "unsupported" and item.get("independent"))]
    if len(targets) != len(set(targets)):
        raise ValueError("同一已有节点不能重复规划为多个组件项，请合并其全部要求。")


def _item_property(item, prop):
    if item["operation"] == "form_config":
        from .form_config import canonical_property
        return canonical_property(prop)
    if (item["operation"] == "create" and item.get("component_name") == "Input"
            and prop in {"format", "formatMessage"}):
        return "formatValidation"
    if item["operation"] == "create" and prop == "title":
        prop = "label"
    component = item.get("target_component_name") or item.get("component_name")
    if component in PROPERTY_COMPONENTS:
        rules = get_component_rules(component)
        return (rules.execution_property(prop) if item["operation"] == "property_changes"
                else rules.canonical_property(prop))
    return prop


def _property_option_value(item, prop, value):
    if (item.get("operation") != "property_changes" or not isinstance(value, str)
            or item.get("component_name") not in PROPERTY_COMPONENTS):
        return value
    options = get_component_rules(item["component_name"]).property_metadata(prop).get("options", [])
    if any(type(option["value"]) is type(value) and option["value"] == value for option in options):
        return value
    matches = [option["value"] for option in options if option["label"] == value]
    return deepcopy(matches[0]) if len(matches) == 1 else value


def _item_requirement_value(item, prop, value):
    value = _property_option_value(item, prop, value)
    component = item.get("target_component_name") or item.get("component_name")
    if component in PROPERTY_COMPONENTS:
        return get_component_rules(component).normalize_requirement_value(prop, value)
    return deepcopy(value)


def _same_requirement_value(left, right):
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(_same_requirement_value(left[key], right[key]) for key in left)
    if isinstance(left, list):
        return len(left) == len(right) and all(_same_requirement_value(a, b) for a, b in zip(left, right))
    return left == right


def _known_values(item):
    values = {}
    numeric_range_values = {}
    for entry in item.get("confirmed", []):
        source_prop = entry["property"]
        prop = _item_property(item, source_prop)
        value = _item_requirement_value(item, prop, entry["value"])
        if item["operation"] == "create" and item.get("component_name") == "Input":
            if source_prop == "format":
                value = _creation_mapped_value(value, ["format"])
            elif source_prop == "formatMessage":
                value = _creation_mapped_value(value, ["message"])
        if item["operation"] == "create" and item.get("component_name") == "NumberPicker":
            if prop in RANGE_PANEL_PROPERTIES or prop == "numericRange":
                numeric_range_values[prop] = (
                    _merge_creation_values(numeric_range_values[prop], value)
                    if prop in numeric_range_values else deepcopy(value)
                )
                continue
        if prop in values:
            if item["operation"] == "create":
                value = _merge_creation_values(values[prop], value)
            elif not _same_requirement_value(values[prop], value):
                raise ValueError("同一配置存在冲突的明确值。")
        values[prop] = deepcopy(value)
    if numeric_range_values:
        values["numericRange"] = numeric_range_from_panel_values(numeric_range_values)
    return values


def _confirmed_values_frozen(item, host):
    if item.get("operation") != "property_changes" or not item.get("node_id") or not isinstance(host, Mapping):
        return False
    node = node_index(host.get("currentSchema", {})).get(item["node_id"])
    if node is None:
        return False
    from .persistence import binding_state
    return binding_state(node, host) == "persisted"


def _freeze_values(item, values, host=None):
    known = _known_values(item)
    frozen = _confirmed_values_frozen(item, host)
    for prop, value in values.items():
        prop = _item_property(item, prop)
        value = _item_requirement_value(item, prop, value)
        if prop in known and not _same_requirement_value(known[prop], value):
            if frozen or prop in item.get("resolvedPlanProperties", []):
                raise ValueError(f"当前回答不能改写已保存字段中冻结的明确配置：{prop}。")
        known[prop] = deepcopy(value)
    item["confirmed"] = [{"property": prop, "value": value} for prop, value in known.items()]


def _form_config_clarification(item, prop, candidate, host):
    from .form_config import definition, display_metadata, model_view

    rule = definition(prop, host)
    metadata = display_metadata(prop, host)
    label = metadata["label"]
    known_values = _known_values(item)
    value = known_values[prop] if prop in known_values else candidate
    if prop == "backgroundColor":
        return (
            "背景颜色需要使用具体色值。你希望设置为哪一个颜色？"
            "请提供#RGB、#RRGGBB、#RRGGBBAA格式（例如#FF0000），或填写transparent。",
            [],
        )

    if prop == "border":
        color = value.get("color") if isinstance(value, Mapping) else value
        color_schema = rule["valueSchema"].get("properties", {}).get("color")
        if isinstance(color, str) and color_schema:
            try:
                validate_schema(color, color_schema)
            except Rejected:
                color = None
        current = model_view(host, [prop])[0].get(prop, {}).get("currentValue")
        fields = metadata.get("valueFormat", {}).get("fields", [])
        complete = isinstance(current, Mapping) and all(field["key"] in current for field in fields)
        color_note = f"你提出的颜色是{color}。" if color else ""
        if complete:
            return (
                f"边框配置需要包含线宽、线型、颜色和圆角。{color_note}"
                "是否只调整边框颜色，其他设置沿用当前值？",
                ["只修改边框颜色，其他设置保持当前值", "同时调整其他边框设置"],
            )
        return (
            f"边框配置需要包含线宽、线型、颜色和圆角。{color_note}"
            "请说明希望设置的边框内容；未提及的项目会沿用已有有效配置。",
            [],
        )

    value_format = metadata.get("valueFormat", {})
    fields = value_format.get("fields", [])
    if fields:
        current = model_view(host, [prop])[0].get(prop, {}).get("currentValue")
        complete = isinstance(current, Mapping) and all(field["key"] in current for field in fields)
        names = "、".join(field["label"] for field in fields)
        detail = "未提及的项目会沿用当前设置。" if complete else "请补充需要的设置内容。"
        return (f"表单的“{label}”需要完整配置，包括{names}。{detail}", [])

    options = metadata.get("options", [])
    if options:
        labels = "、".join(option["label"] for option in options)
        return (f"表单的“{label}”需要从以下设置中选择：{labels}。你希望使用哪一项？", [])

    schema = rule["valueSchema"]
    if schema.get("type") in {"integer", "number"}:
        lower = schema.get("minimum", schema.get("exclusiveMinimum"))
        upper = schema.get("maximum", schema.get("exclusiveMaximum"))
        bounds = ""
        if lower is not None and upper is not None:
            bounds = f"请提供{lower}至{upper}之间的数值。"
        elif lower is not None:
            bounds = f"请提供不小于{lower}的数值。"
        return (f"表单的“{label}”尚未形成有效设置。{bounds or '请说明希望使用的值。'}", [])
    return (f"表单的“{label}”尚未形成有效设置，请说明希望如何配置。", [])


def _normalize_creation_identity(item):
    if item["operation"] != "create":
        return
    confirmed = []
    for entry in item.get("confirmed", []):
        if entry["property"] != "component_name":
            confirmed.append(entry)
            continue
        component = entry["value"]
        if not isinstance(component, str) or not component.strip():
            raise ValueError("新增组件的明确类型必须是非空组件名称。")
        if item.get("component_name") and item["component_name"] != component:
            raise ValueError("新增组件的明确类型与骨架类型冲突。")
        item["component_name"] = component
    item["confirmed"] = confirmed
    item["properties"] = [prop for prop in item["properties"] if prop != "component_name"]


def _number_range_edit(item):
    return item["operation"] == "property_changes" and item.get("component_name") == "NumberPicker"


def _group_item_properties(item, *, defer_unknown=False, host=None):
    component = item.get("target_component_name") or item.get("component_name")
    if component in PROPERTY_COMPONENTS:
        rules = get_component_rules(component)
        item["properties"] = [rules.canonical_property(prop) for prop in item["properties"]]
        item["confirmed"] = [{**entry, "property": rules.canonical_property(entry["property"])}
                             for entry in item.get("confirmed", [])]
        node = node_index(host.get("currentSchema", {})).get(item.get("node_id")) if host else None
        rules.prepare_property_plan(item, node)
    if "related_field_operation" in item:
        from .related_fields import supports_component
        if (item["operation"] != "property_changes" or "relatedField" not in item["properties"]
                or item.get("component_name") is not None and not supports_component(item["component_name"])):
            raise ValueError("关联字段操作仅可用于已登记组件已有字段的关联属性。")
    item["properties"] = list(dict.fromkeys(_item_property(item, prop) for prop in item["properties"]))
    known = _known_values(item)
    item["confirmed"] = [{"property": prop, "value": value} for prop, value in known.items()]
    props = [*item["properties"], *known]
    if component == "NumberPicker":
        props = ["numericRange" if prop in RANGE_PANEL_PROPERTIES else prop for prop in props]
    item["properties"] = list(dict.fromkeys(props))
    if item["operation"] == "create" and item.get("component_name") in PROPERTY_COMPONENTS:
        from .creation import BASIC_PROPERTIES
        registered = set(get_component_rules(item["component_name"]).properties) | BASIC_PROPERTIES
        unknown = set(item["properties"]) - registered
        if unknown:
            if defer_unknown:
                item["unresolvedPlanProperties"] = sorted(unknown)
                item["groups"] = [item["properties"]]
                return
            raise _UnknownPlanProperties(item, unknown)
    item.pop("unresolvedPlanProperties", None)
    item["groups"] = _item_groups(item)


def _uses_snapshot_option_labels(item):
    if item["operation"] != "property_changes" or item["component_name"] not in OPTION_COMPONENTS:
        return False
    # A combined options edit can rename the intended label; do not resolve it against stale labels.
    requested = [*item["properties"], *(entry["property"] for entry in item["confirmed"])]
    return not any(_item_property(item, prop) == "options" for prop in requested)


def _normalize_planned_option_default(item, node):
    if _uses_snapshot_option_labels(item):
        for entry in item["confirmed"]:
            if _item_property(item, entry["property"]) == "defaultValue":
                entry["value"] = resolve_default_option(node, entry["value"])


def _canonical_item(value, host, index, *, defer_unknown=False):
    item = deepcopy(value)
    _normalize_creation_identity(item)
    if item["operation"] == "form_actions" and item.get("capability") == "form.add_component":
        raise ValueError("新增字段必须通过新增组件规划及同名检查。")
    if item.get("independent") and item["operation"] != "unsupported":
        raise ValueError("仅独立的未支持需求可标记independent，不能借此放宽可执行组件校验。")
    nodes = node_index(host.get("currentSchema", {}))
    node_id = item["node_id"]
    target = item.get("target_component_name")
    if target:
        if item["operation"] != "form_actions" or item.get("capability") not in (None, "form.convert_component"):
            raise ValueError("目标组件类型只能用于原子组件转换，不能借属性修改切换类型。")
        item["capability"] = "form.convert_component"
    if node_id:
        if node_id not in nodes:
            raise ValueError("组件骨架引用不存在的节点，不能猜测身份。")
        actual = nodes[node_id]["componentName"]
        if item["operation"] != "create" and item["component_name"] not in (None, actual):
            if item["operation"] != "form_actions" or item.get("capability") != "form.convert_component":
                raise ValueError("组件骨架类型与真实节点不一致。")
            if target not in (None, item["component_name"]):
                raise ValueError("组件骨架的转换目标不一致。")
            item["target_component_name"] = item["component_name"]
        if item["operation"] != "create":
            item["component_name"] = actual
            _normalize_planned_option_default(item, nodes[node_id])
    if item["operation"] == "create" and node_id:
        raise ValueError("新增组件不能复用已有节点身份。")
    for reference in item.get("references", []):
        if reference["node_id"] not in nodes:
            raise ValueError("复制或引用来源必须是真实已有节点。")
    item.update(itemId=f"component_{index:02d}", fragments=[], completedGroups=0, status="pending")
    if item["operation"] == "unsupported" and item.get("independent"):
        item["groups"] = [[]]
    else:
        _group_item_properties(item, defer_unknown=defer_unknown, host=host)
    return item


def _isolate_component_issues(slots, issues):
    reasons = {}
    blocking = []
    for issue in issues:
        index = issue["component_index"] - 1
        if index >= len(slots["items"]) or not issue["reason"].strip():
            raise ValueError("组件规划问题必须对应完整骨架中的真实序号，并说明具体原因。")
        item = slots["items"][index]
        planned_component = (item["operation"] == "create"
                             or item["operation"] == "unsupported" and item.get("independent"))
        if (slots.get("base_proposal_id") or not planned_component or item.get("node_id")
                or item.get("references") or item.get("target_component_name")):
            raise ValueError("组件规划问题只能定位独立新增组件，不能跳过已有节点、引用或草稿校验。")
        label = item.get("label") or f"第{index + 1}项组件"
        reason = f'“{label}”无法生成：{issue["reason"].strip()}'
        if slots.get("require_all_components") or not issue["independent"]:
            blocking.append(reason)
        reasons.setdefault(index, []).append(reason)
    if blocking:
        return _document_terminal_ir("以下组件与本批要求不可拆分，未生成提案：\n" + "\n".join(blocking),
                                     "COMPONENT_PLANNING_DEPENDENCY_REQUIRED")
    for index, details in reasons.items():
        item = slots["items"][index]
        item["operation"] = "unsupported"
        item["independent"] = True
        new_details = [detail for detail in dict.fromkeys(details) if detail not in item["requirements"]]
        if new_details:
            item["requirements"] += "\n" + "\n".join(new_details)
    return None


def _document_terminal_ir(summary, code):
    return {"plan_items": [{"capability": "proposal.unsupported", "slots": {
        "summary": summary, "request_intent": "other", "code": code,
    }}]}


def _can_isolate_component_generation_issue(data, item):
    if not (
        item.get("operation") == "create"
        and not data.get("base_proposal_id")
        and not data.get("require_all_components")
        and not item.get("node_id")
        and not item.get("references")
    ):
        return False
    document_source = data.get("documentSource")
    if data.get("documentEvidence") and (
            not isinstance(document_source, Mapping)
            or document_source.get("status") not in {"ready", "partial"}):
        return False
    for key in ("excel_source", "json_source"):
        if key in data and (
                not isinstance(data[key], Mapping) or data[key].get("status") != "ready"):
            return False
    return True


def _blocked_document_plan(host, user_input, evidence, summary, code):
    data = _freeze_plan({
        "summary": summary, "request_intent": "other", "mode": "append",
        "items": [{"operation": "unsupported", "label": None, "component_name": None, "node_id": None,
                   "requirements": summary, "properties": [], "confirmed": []}],
        "clarification_required": False,
    }, host, user_input)
    data["documentEvidence"] = deepcopy(evidence)
    data["terminalIR"] = _document_terminal_ir(summary, code)
    return data


def _inherit_pending_blank_form(slots, host, source_key, document_evidence):
    if (slots.get("base_proposal_id") or source_key or document_evidence is not None
            or slots.get("request_intent") != "field_change" or not is_empty_canvas(host)):
        return
    items = slots.get("items")
    if not isinstance(items, list) or not items or any(
            not isinstance(item, Mapping) or item.get("operation") != "create" for item in items):
        return
    draft = host.get("proposalDraft")
    proposal_id = draft.get("proposalId") if isinstance(draft, Mapping) else None
    if not isinstance(proposal_id, str) or not proposal_id:
        return
    from .proposal_revision import pending_proposal
    try:
        proposal = pending_proposal(host, proposal_id)
    except (CapabilityUnavailable, ValueError, TypeError, KeyError):
        return
    if proposal["mode"] == "replace_empty_form":
        slots["base_proposal_id"] = proposal_id


def _annotate_pending_draft_targets(data, host):
    """Resolve type edits against pending add actions before create validation."""
    proposal_id = data.get("base_proposal_id")
    if not proposal_id:
        return
    from .proposal_revision import pending_proposal

    proposal = pending_proposal(host, proposal_id)
    draft_actions = []
    by_label = {}
    for action in proposal["actions"]:
        if action.get("action") != "form.add_component":
            continue
        payload = action.get("payload", {})
        props = payload.get("props", {}) if isinstance(payload, Mapping) else {}
        label = props.get("label") if isinstance(props, Mapping) else None
        entry = {
            "action_id": action["actionId"],
            "client_ref": payload.get("clientRef"),
            "component_name": payload.get("componentName"),
            "label": label,
        }
        draft_actions.append(entry)
        if isinstance(label, str) and label.strip():
            by_label.setdefault(label.strip(), []).append(entry)
    data["pendingDraftActions"] = draft_actions
    for item in data.get("items", []):
        if item.get("operation") != "create" or not isinstance(item.get("label"), str):
            continue
        candidates = by_label.get(item["label"].strip(), [])
        if len(candidates) != 1:
            continue
        candidate = candidates[0]
        if item.get("component_name") and item["component_name"] != candidate["component_name"]:
            item["draft_action_id"] = candidate["action_id"]
            item["draft_client_ref"] = candidate["client_ref"]
            item["draft_source_component_name"] = candidate["component_name"]


def _cascader_work(item, host):
    node = node_index(host.get("currentSchema", {})).get(item.get("node_id"))
    if not node or item.get("component_name") not in (None, node.get("componentName")):
        return None
    if (item.get("operation") == "property_changes" and node.get("componentName") == "CascaderSelect"
            and not item.get("target_component_name")):
        return False
    if (item.get("operation") == "form_actions" and item.get("capability") in (None, "form.convert_component")
            and item.get("target_component_name") == "CascaderSelect"):
        return True
    return None


def _assemble_cascader_fill(value, item, host, *, path, baseline=None):
    from .components.definitions.CascaderSelect import native_option_children, preserve_empty_children, protect_option_fill
    conversion = _cascader_work(item, host)
    if conversion is None:
        raise _IRStructureInvalid(path, "unauthorized_value")
    if baseline is not None:
        protect_option_fill(value, baseline, path=path, key=(item["node_id"], conversion))
    tree = assemble_option_fill(value, path=path)
    node = node_index(host["currentSchema"])[item["node_id"]]
    if not conversion:
        preserve_empty_children(tree, node)
    native_option_children(tree, node, host, path=path, conversion=conversion)
    return tree


def _native_plan_schema():
    schema = deepcopy(_PLAN_SCHEMA)
    item_schema = schema["properties"]["items"]["items"]
    item_schema["properties"]["cascader_options"] = {**deepcopy(OPTION_FILL_SCHEMA), "description": OPTION_FILL_RULE}
    return schema


def _assemble_plan_fills(ir, host, *, baseline=None):
    _require_owned_children(_native_children_paths(ir), set())
    slots = ir.get("slots")
    if not isinstance(slots, dict) or not isinstance(slots.get("items"), list):
        return ir
    result = deepcopy(ir)
    rules = get_component_rules("CascaderSelect")
    for index, item in enumerate(result["slots"]["items"]):
        if not isinstance(item, dict):
            continue
        eligible = _cascader_work(item, host) is not None
        node = node_index(host.get("currentSchema", {})).get(item.get("node_id"), {})
        cascader = (item.get("target_component_name") or item.get("component_name") or node.get("componentName")) == "CascaderSelect"
        for position, entry in enumerate(item.get("confirmed", [])):
            if (cascader and isinstance(entry, dict)
                    and rules.canonical_property(entry.get("property", "")) == "options"):
                raise _IRStructureInvalid(f"$.slots.items[{index}].confirmed[{position}].value", "unauthorized_value")
        if "cascader_options" not in item:
            continue
        path = f"$.slots.items[{index}].cascader_options"
        if (not eligible or "options" not in {rules.canonical_property(prop) for prop in item.get("properties", [])}):
            raise _IRStructureInvalid(path, "unauthorized_value")
        tree = _assemble_cascader_fill(item.pop("cascader_options"), item, host, path=path, baseline=baseline)
        item.setdefault("confirmed", []).append({"property": "options", "value": tree})
    return result


def _native_fragment_menu(menu, item, group, host):
    menu = deepcopy(menu)
    if _cascader_work(item, host) is None or "options" not in group:
        return menu
    for entry in menu:
        schema = entry["slots_schema"]
        if entry["capability"] == "form.property.change":
            for branch in schema.get("anyOf", []):
                if branch["properties"]["property"].get("const") == "options":
                    branch["properties"]["value"] = deepcopy(OPTION_FILL_SCHEMA)
        elif entry["capability"] == "form.convert_component":
            schema["properties"]["payload"]["properties"]["props"]["properties"]["options"] = deepcopy(OPTION_FILL_SCHEMA)
    return menu


def _assemble_fragment_fills(ir, item, group, host, *, baseline=None):
    _require_owned_children(_native_children_paths(ir), set())
    result = deepcopy(ir)
    if not isinstance(result, dict) or not isinstance(result.get("plan_items"), list):
        return result
    for index, entry in enumerate(result["plan_items"]):
        if not isinstance(entry, dict) or not isinstance(entry.get("slots"), dict):
            continue
        slots, path = entry["slots"], f"$.plan_items[{index}].slots"
        if (entry.get("capability") == "form.property.change" and slots.get("property") == "options"
                and _cascader_work(item, host) is not None):
            if "options" not in group or slots.get("node_id") != item.get("node_id"):
                raise _IRStructureInvalid(path, "unauthorized_value")
            if "value" in slots:
                slots["value"] = _assemble_cascader_fill(slots["value"], item, host, path=path + ".value", baseline=baseline)
        elif entry.get("capability") == "form.convert_component" and _cascader_work(item, host) is True:
            payload = slots.get("payload")
            if not isinstance(payload, dict):
                continue
            for bucket in ("props", "properties"):
                if not isinstance(payload.get(bucket, {}), dict):
                    raise _IRStructureInvalid(path + f".payload.{bucket}", "invalid_value")
                for prop, value in list(payload.get(bucket, {}).items()):
                    if get_component_rules("CascaderSelect").canonical_property(prop) == "options":
                        if "options" not in group:
                            raise _IRStructureInvalid(path, "unauthorized_value")
                        payload[bucket][prop] = _assemble_cascader_fill(value, item, host,
                            path=path + f".payload.{bucket}.{prop}", baseline=baseline)
    return result


def _native_work_item(item):
    from .components.definitions.CascaderSelect import option_fill
    result = deepcopy(item)
    component = item.get("target_component_name") or item.get("component_name")
    if component == "CascaderSelect":
        for entry in result.get("confirmed", []):
            if entry["property"] == "options":
                entry["value"] = option_fill(entry["value"])
    return result


def _native_revision_menu(menu, host, scope):
    result = deepcopy(menu)
    draft = host.get("proposalDraft")
    nodes = node_index(host.get("currentSchema", {}))
    cascader_options = any(entry["component_name"] == "CascaderSelect" and entry["property"] == "options"
                          for entry in scope["properties"])
    for entry in result:
        schema = entry["slots_schema"]
        if entry["capability"] == "form.property.change" and cascader_options:
            branches = []
            for node_id in scope["node_ids"]:
                component = nodes[node_id].get("componentName")
                props = [prop["property"] for prop in scope["properties"] if prop["component_name"] == component]
                node = nodes[node_id]
                selectors = [{"required": ["node_id"], "properties": {"node_id": {"const": node_id}}}]
                for key, slot in (("label", "node_label"), ("name", "node_name")):
                    values = [node.get("props", {}).get(key)]
                    if key == "label" and node.get("props", {}).get("enableCustomTitle") is True:
                        values.append(node["props"].get("customTitle"))
                    values = [value for value in values if isinstance(value, str) and value.strip()]
                    if values:
                        selectors.append({"required": [slot], "properties": {slot: {"enum": values}}})
                if host.get("selection", {}).get("nodeId") == node_id:
                    selectors.append({"required": ["use_selection"], "properties": {"use_selection": {"const": True}}})
                for prop in props:
                    members = {"property": {"const": prop}}
                    if component == "CascaderSelect" and prop == "options":
                        members["value"] = deepcopy(OPTION_FILL_SCHEMA)
                    branches.append({"properties": members, "anyOf": selectors})
            if branches:
                schema["anyOf"] = branches
        elif entry["capability"] == "form.convert_component" and cascader_options:
            branches = []
            for component in scope["components"]:
                members = {"componentName": {"const": component}, "targetComponentName": {"const": component}}
                if component == "CascaderSelect":
                    members["props"] = {"type": "object", "properties": {"options": deepcopy(OPTION_FILL_SCHEMA)}}
                branches.append({"properties": members, "anyOf": [
                    {"required": ["componentName"]}, {"required": ["targetComponentName"]}]})
            if branches:
                schema["properties"]["payload"]["anyOf"] = branches
        if entry["capability"] != "proposal.begin" or not isinstance(draft, dict):
            continue
        updates = schema["properties"]["draft_revision"]["properties"]["updates"]
        branches = []
        for action in draft.get("actions", []):
            branch = deepcopy(updates["items"])
            branch["properties"]["action_id"] = {"const": action["actionId"]}
            payload = action.get("payload", {})
            node = nodes.get(payload.get("nodeId"), {})
            value = deepcopy(OPTION_FILL_SCHEMA)
            if (action.get("action") == "form.apply_property_change" and node.get("componentName") == "CascaderSelect"
                    and payload.get("property") == "options"):
                branch["properties"]["payload"]["properties"] = {"value": value}
            elif action.get("action") == "form.convert_component" and payload.get("componentName") == "CascaderSelect":
                branch["properties"]["payload"]["properties"] = {"props": {"type": "object", "properties": {"options": value}}}
            branches.append(branch)
        if branches:
            updates["items"] = {"anyOf": branches}
    return result


def _assemble_revision_fills(ir, host, *, baseline=None):
    from .host import target_node_id
    from .properties import _target
    _require_owned_children(_native_children_paths(ir), set())
    result = deepcopy(ir)
    if not isinstance(result, dict) or not isinstance(result.get("plan_items"), list):
        return result
    draft = host.get("proposalDraft")
    actions = {action["actionId"]: action for action in draft.get("actions", [])} if isinstance(draft, dict) else {}
    nodes = node_index(host.get("currentSchema", {}))
    rules = get_component_rules("CascaderSelect")

    def property_fill(slots, node, path):
        if (node and node.get("componentName") == "CascaderSelect"
                and rules.canonical_property(slots.get("property", "")) == "options" and "value" in slots):
            item = {"operation": "property_changes", "node_id": node["id"], "component_name": "CascaderSelect"}
            slots["value"] = _assemble_cascader_fill(slots["value"], item, host,
                path=path + ".value", baseline=baseline)

    def payload_fill(payload, action, path):
        if not isinstance(payload, dict):
            return
        original = action.get("payload", {})
        node_id = target_node_id(original, host)
        node = nodes.get(node_id)
        if action.get("action") == "form.convert_component":
            target = payload.get("componentName", payload.get("targetComponentName",
                original.get("componentName", original.get("targetComponentName"))))
            if not node or COMPONENT_ALIASES.get(target, target) != "CascaderSelect":
                return
            item = {"operation": "form_actions", "capability": "form.convert_component", "node_id": node_id,
                    "component_name": node["componentName"], "target_component_name": "CascaderSelect"}
            if isinstance(payload.get("props"), dict):
                for prop, value in list(payload["props"].items()):
                    if rules.canonical_property(prop) == "options":
                        payload["props"][prop] = _assemble_cascader_fill(value, item, host,
                            path=path + f".props.{prop}", baseline=baseline)
        else:
            property_fill(payload, node, path)

    for index, entry in enumerate(result["plan_items"]):
        if not isinstance(entry, dict) or not isinstance(entry.get("slots"), dict):
            continue
        slots, path = entry["slots"], f"$.plan_items[{index}].slots"
        if entry.get("capability") == "proposal.begin":
            revision = slots.get("draft_revision", {})
            if not isinstance(revision, dict) or not isinstance(revision.get("updates", []), list):
                raise _IRStructureInvalid(path + ".draft_revision", "invalid_value")
            for position, edit in enumerate(revision.get("updates", [])):
                if isinstance(edit, dict) and edit.get("action_id") in actions:
                    payload_fill(edit.get("payload"), actions[edit["action_id"]],
                                 path + f".draft_revision.updates[{position}].payload")
        elif entry.get("capability") == "form.property.change":
            try:
                node = _target(slots, list(nodes.values()), host)
            except Rejected:
                continue
            property_fill(slots, node, path)
        elif entry.get("capability") in {"form.apply_property_change", "form.convert_component"}:
            payload = slots.get("payload")
            payload_fill(payload, {"action": entry["capability"], "payload": payload or {}}, path + ".payload")
    return result


def _native_children_paths(value, path=()):
    paths = set()
    if isinstance(value, dict):
        for key, child in value.items():
            location = (*path, key)
            if key == "children":
                paths.add(location)
            paths.update(_native_children_paths(child, location))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            paths.update(_native_children_paths(child, (*path, index)))
    return paths


def _require_owned_children(paths, owned):
    if paths - owned:
        path = min(paths - owned, key=repr)
        location = "$" + "".join(f"[{key}]" if type(key) is int else f".{key}" for key in path)
        raise _IRStructureInvalid(location, "unauthorized_value")


def _validate_plan_children(ir, host):
    paths = _native_children_paths(ir)
    if not paths:
        return
    _shape(ir["slots"], _PLAN_SCHEMA, path="form.work.plan.slots")
    from .components.definitions.CascaderSelect import native_option_children
    nodes, owned = node_index(host.get("currentSchema", {})), set()
    for index, item in enumerate(ir["slots"]["items"]):
        node = nodes.get(item["node_id"])
        if not node or item["component_name"] not in (None, node.get("componentName")):
            continue
        conversion = (item["operation"] == "form_actions" and item.get("capability") in (None, "form.convert_component")
                      and item.get("target_component_name") == "CascaderSelect")
        existing = (item["operation"] == "property_changes" and node.get("componentName") == "CascaderSelect"
                    and not item.get("target_component_name"))
        if not (existing or conversion):
            continue
        rules = get_component_rules("CascaderSelect")
        if "options" not in {rules.canonical_property(prop) for prop in item["properties"]}:
            continue
        for confirmed_index, entry in enumerate(item["confirmed"]):
            path = f"$.slots.items[{index}].confirmed[{confirmed_index}].value"
            if rules.canonical_property(entry["property"]) == "options" and _native_children_paths(entry["value"]):
                prefix = ("slots", "items", index, "confirmed", confirmed_index, "value")
                owned.update(prefix + child for child in native_option_children(
                    entry["value"], node, host, path=path, conversion=conversion))
    _require_owned_children(paths, owned)


def _validate_fragment_children(ir, item, group, host, menu):
    paths = _native_children_paths(ir)
    if not paths:
        return
    from .components.definitions.CascaderSelect import native_option_children
    nodes, owned = node_index(host.get("currentSchema", {})), set()
    schemas = {entry["capability"]: entry["slots_schema"] for entry in menu}
    for index, entry in enumerate(ir["plan_items"]):
        if set(entry) != {"capability", "slots"} or entry["capability"] not in schemas:
            raise ValueError("片段包含当前工作组未注册的能力或配置。")
        slots, path = entry["slots"], f"$.plan_items[{index}].slots"
        node = nodes.get(item.get("node_id"))
        if (item["operation"] == "property_changes" and node
                and node.get("componentName") == item.get("component_name") == "CascaderSelect"
                and entry["capability"] == "form.property.change" and isinstance(slots, dict)
                and slots.get("node_id") == item["node_id"] and slots.get("property") == "options"
                and "options" in group and slots.get("operation") == "set"):
            prefix = ("plan_items", index, "slots", "value")
            owned.update(prefix + child for child in native_option_children(
                slots.get("value"), node, host, path=path + ".value"))
        elif (item["operation"] == "form_actions" and node
                and item.get("capability") == entry["capability"] == "form.convert_component"
                and item.get("target_component_name") == "CascaderSelect" and "options" in group):
            if not isinstance(slots, dict):
                raise ValueError("组件转换slots必须为对象。")
            normalize_conversion_fragment(slots.get("payload"), item, host, group,
                schemas[entry["capability"]]["properties"]["payload"], path=path + ".payload")
            raw = slots["payload"]
            for bucket in ("props", "properties"):
                for prop, value in raw.get(bucket, {}).items():
                    if get_component_rules("CascaderSelect").canonical_property(prop) == "options":
                        prefix = ("plan_items", index, "slots", "payload", bucket, prop)
                        owned.update(prefix + child for child in native_option_children(value, node, host,
                            path=path + f".payload.{bucket}.{prop}", conversion=True))
    _require_owned_children(paths, owned)


def _freeze_plan(slots, host, user_input, document_evidence=None, *,
                 previous_document_source=None, previous_json_source=None, json_clarification_answer=None,
                 clarification_history=(), attachment_evidence=None, image_attachment=False):
    _shape(slots, _PLAN_SCHEMA, path="form.work.plan.slots")
    slots = deepcopy(slots)
    previous_plan = user_input.get("previous_plan", {}) if isinstance(user_input, Mapping) else {}
    if isinstance(previous_plan, Mapping) and previous_plan.get("require_all_components") is True:
        slots["require_all_components"] = True
    document_source = slots.pop("document_source", None)
    if "excel_source" in slots and "json_source" in slots:
        raise ValueError("一次附件需求只能使用原生解析的 XLSX 或 JSON 来源之一。")
    source_key = "excel_source" if "excel_source" in slots else "json_source" if "json_source" in slots else None
    if document_source is not None and document_evidence is None:
        raise ValueError("文档字段只能来自本轮平台授权读取的解析证据。")
    if document_evidence is not None and (source_key or slots.get("base_proposal_id")):
        raise ValueError("文档解析材料不能与 XLSX／JSON 导入或待确认草稿续改混用。")
    if slots.get("base_proposal_id") and source_key:
        raise ValueError("草稿续改不能同时改走附件字段导入，须保留完整待确认基准。")

    _inherit_pending_blank_form(slots, host, source_key, document_evidence)

    seeds = None
    component_issues = deepcopy(slots.get("component_issues", []))
    requirements = None
    locations = None
    terminal_ir = None
    if document_evidence is not None:
        if not isinstance(document_evidence, Mapping) or not evidence_has_messages(document_evidence):
            raise ValueError("本轮没有可用于字段提取的平台文档解析内容。")
        if document_source is None:
            raise ValueError("文档需求分析不能遗漏本轮冻结的解析证据。")
        from .document_requirements import document_blocked_summary, validate_document_source

        document_source = deepcopy(document_source)
        if (document_source.get("status") == "needs_clarification"
                and "question" not in document_source and slots["clarification_required"]
                and slots.get("question", "").strip()):
            document_source["question"] = slots["question"]
        image_coverage_unverified = (
            image_attachment or explicitly_references_image(user_input)
            and document_source.get("status") == "ready"
            and not evidence_is_incomplete(document_evidence, {"document_source": document_source})
            and not (
                isinstance(document_evidence.get("coverage"), Mapping)
                and any(document_evidence["coverage"].get(key) is True for key in (
                    "complete", "coverage_complete", "source_read_complete",
                    "evidence_scope_complete", "supported_text_coverage_complete",
                ))
            )
        )
        if ((image_coverage_unverified and document_source.get("fields"))
                or (document_source.get("status") in {"ready", "partial", "needs_clarification", "unavailable"}
                    and (evidence_is_incomplete(document_evidence, {"document_source": document_source})
                         or evidence_is_scope_limited(document_evidence)
                         or document_source.get("coverage_assessment") in {
                             "incomplete", "uncertain", "unavailable"}))):
            source_question = document_source.get("question")
            has_verified_fields = bool(document_source.get("fields"))
            document_source["status"] = "partial" if has_verified_fields else "unavailable"
            document_source["coverage_assessment"] = "incomplete"
            if evidence_is_scope_limited(document_evidence):
                document_source["reason"] = (
                    "平台本次只读取了文档中的定位范围；仅为已识别字段生成提案，全文可能还有未识别字段。"
                )
            elif evidence_is_incomplete(document_evidence, {"document_source": document_source}):
                document_source["reason"] = (
                    "平台解析结果明确不完整；仅为已识别字段生成提案，材料中可能还有未识别字段。"
                )
            else:
                document_source["reason"] = (
                    "无法确认文档解析材料完整；仅为已识别字段生成提案，材料中可能还有未识别字段。"
                )
            if not has_verified_fields and source_question and slots.get("question") == source_question:
                slots.pop("question", None)
                slots.pop("choices", None)
                slots.pop("scenario_options", None)
                slots["clarification_required"] = False
        document_source = validate_document_source(document_source, host,
            previous_source=previous_document_source, clarification_history=clarification_history)
        if document_source["status"] in {"ready", "partial"} and document_source["unsupported_requirements"]:
            document_source["status"] = "unsupported"
            document_source.setdefault("reason", "文档范围内仍有未支持的明确要求，本批字段未交付。")
        if document_source.get("form_title") and not slots.get("title"):
            slots["title"] = document_source["form_title"]
        if document_source["status"] in {"ready", "partial"}:
            seeds = [deepcopy(item["field"]) for item in document_source["fields"]]
            locations = [item.get("location", "") for item in document_source["fields"]]
            slots["items"] = []
            for item, seed, location in zip(document_source["fields"], seeds, locations):
                properties = seed.get("properties", {})
                confirmed = [
                    {"property": key, "value": deepcopy(seed[key])}
                    for key in ("required", "placeholder", "options") if key in seed
                ]
                confirmed.extend(
                    {"property": key, "value": deepcopy(value)} for key, value in properties.items()
                )
                source_note = f'附件原文：{item["source_text"]}'
                if location:
                    source_note += f"（来源位置：{location}）"
                slots["items"].append({
                    "operation": "create", "label": seed.get("label"),
                    "component_name": seed.get("component_name"), "node_id": None,
                    "requirements": source_note, "properties": list(properties),
                    "confirmed": confirmed,
                    **({"name": seed["name"]} if seed.get("name") else {}),
                })
            if not slots.get("summary"):
                slots["summary"] = "已从本轮平台解析的文档材料整理字段需求。"
        elif document_source["status"] == "needs_clarification":
            source_question = document_source["question"]
            existing_question = slots.get("question")
            questions = list(dict.fromkeys(
                question for question in (existing_question, source_question) if question
            ))
            slots["question"] = "\n".join(questions)
            slots["clarification_required"] = True
            if existing_question and existing_question != source_question:
                slots.pop("choices", None)
                slots.pop("scenario_options", None)
            slots["items"] = [{
                "operation": "no_change", "label": None, "component_name": None, "node_id": None,
                "requirements": slots["question"], "properties": [], "confirmed": [],
            }]
            slots["summary"] = "文档需求仍有业务信息需要确认。"
        else:
            source_reason = document_blocked_summary(document_source)
            if slots.get("clarification_required"):
                slots["items"] = [{
                    "operation": "no_change", "label": None, "component_name": None, "node_id": None,
                    "requirements": source_reason, "properties": [], "confirmed": [],
                }]
            else:
                slots["items"] = [{
                    "operation": "unsupported", "label": None, "component_name": None, "node_id": None,
                    "requirements": source_reason, "properties": [], "confirmed": [],
                }]
                code = ("DOCUMENT_EVIDENCE_UNAVAILABLE" if document_source["status"] == "unavailable"
                        else "DOCUMENT_REQUIREMENT_UNSUPPORTED")
                terminal_ir = _document_terminal_ir(source_reason, code)
                slots["request_intent"] = "other"
                slots["summary"] = source_reason

    question = slots.get("question")
    if (slots["clarification_required"] != ("question" in slots)
            or question is not None and not question.strip()):
        raise ValueError("规划必须明确业务澄清状态；需要澄清时提供非空question，不需要时不得遗留问题。")
    if ("choices" in slots or "scenario_options" in slots) and not slots["clarification_required"]:
        raise ValueError("澄清候选必须属于本轮明确的业务问题。")
    if "choices" in slots and "scenario_options" in slots:
        raise ValueError("同一问题不能混用业务候选和场景推荐。")
    if source_key == "json_source":
        if frozen_json_source(user_input) is None:
            if attachment_evidence is None:
                raise ValueError("JSON 字段只能来自本轮实际提供并冻结的附件材料。")
            validate_evidence_json_source(slots[source_key], attachment_evidence)
    if source_key and any(item.get("independent") for item in slots["items"]):
        raise ValueError("附件材料须完整处理，不能独立排除其中要求后交付部分草稿。")
    if source_key:
        attachment = freeze_attachment_source("excel" if source_key == "excel_source" else "json",
                                              slots[source_key], host, original_input=user_input,
                                              previous_source=previous_json_source,
                                              clarification_answer=json_clarification_answer,
                                              defer_component_resolution=True)
        requirements, ir = attachment["requirements"], attachment["ir"]
        component_issues.extend(requirements.get("component_issues", []))
        if requirements["status"] != "ready":
            waiting = {"version": _VERSION, "original_input": _without_attachment_material(user_input),
                    "hostFingerprint": form_creation_fingerprint(host),
                    "summary": requirements["question"],
                    "request_intent": requirements.get("source", {}).get("request_intent", "other"),
                    "mode": "append", "question": requirements["question"], source_key: deepcopy(slots[source_key]),
                    **({"require_all_components": slots["require_all_components"]}
                       if "require_all_components" in slots else {}),
                    "items": [_canonical_item({"operation": "create", "label": None,
                        "component_name": None, "node_id": None, "properties": [],
                        "requirements": requirements["question"]}, host, 1)]}
            if requirements["status"] in {"unsupported", "unavailable"}:
                waiting["terminalIR"] = ir
                waiting.pop("question")
            return waiting
        seeds = attachment["seeds"]
        slots.update({key: value for key, value in ir["plan_items"][0]["slots"].items()
                      if key in ("summary", "mode", "request_intent", "target")})
        slots["items"] = [{"operation": "create", "label": field.get("label"),
            "component_name": field.get("component_name"), "node_id": None,
            "requirements": "保留当前附件字段的全部明确配置，不从数据样本猜测必填、选项或默认值。",
            "properties": list(field.get("properties", {}))} for field in seeds]
        locations = requirements["locations"]
    if not slots["items"] and slots["clarification_required"]:
        slots["items"] = [{
            "operation": "no_change", "label": None, "component_name": None, "node_id": None,
            "requirements": slots["question"], "properties": [], "confirmed": [],
        }]
    if not slots["items"]:
        raise ValueError("规划未提供组件、可提取的附件来源或业务澄清问题，不能生成字段提案。")
    if component_issues and terminal_ir is None:
        terminal_ir = _isolate_component_issues(slots, component_issues)
    if component_issues:
        slots["component_issues"] = component_issues
    data = {"version": _VERSION, "original_input": _without_attachment_material(user_input),
            "hostFingerprint": form_creation_fingerprint(host), **slots}
    if document_evidence is not None:
        data["documentEvidence"] = deepcopy(document_evidence)
        data["documentSource"] = deepcopy(document_source)
    if terminal_ir is not None:
        data["terminalIR"] = terminal_ir
    data["items"] = [_canonical_item(item, host, index, defer_unknown=not data.get("base_proposal_id"))
                     for index, item in enumerate(data["items"], 1)]
    _unique_targets(data["items"])
    if data.get("base_proposal_id"):
        from .proposal_revision import pending_proposal
        _annotate_pending_draft_targets(data, host)
        data["mode"] = pending_proposal(host, data["base_proposal_id"])["mode"]
        data["revisionScope"] = resolve_scope({
            "base_proposal_id": data["base_proposal_id"],
            "components": list(dict.fromkeys(name for item in data["items"]
                for name in (item["component_name"], item.get("target_component_name")) if name)),
            "properties": [{"component_name": item.get("target_component_name") or item["component_name"], "property": prop}
                           for item in data["items"] if item["component_name"] and item["operation"] != "form_config"
                           for prop in item["properties"]] + [
                {"component_name": node_index(host["currentSchema"])[ref["node_id"]]["componentName"],
                 "property": ref["property"]} for item in data["items"] for ref in item.get("references", [])],
            "node_ids": list(dict.fromkeys(node_id for item in data["items"]
                for node_id in [item.get("node_id"), *(ref["node_id"] for ref in item.get("references", []))]
                if node_id)),
            "form_properties": [prop for item in data["items"] if item["operation"] == "form_config"
                                for prop in item["properties"]],
        }, host)
    if seeds is not None:
        for item, seed, location in zip(data["items"], seeds, locations):
            item["seed"] = seed
            item["sourceLocation"] = location
    return _budget(data)


async def _plan(context, domain_rule, *, previous_document_source=None, previous_json_source=None,
                json_clarification_answer=None, clarification_history=()):
    raw_user_input = context.inputs
    host, user_input = _task_host(context), _original(raw_user_input)
    if isinstance(user_input, Mapping) and "resume_component_workflow" in user_input:
        try:
            if set(user_input) != {"resume_component_workflow"}:
                raise ValueError("恢复输入不能夹带新需求；新需求请单独发起。")
            data = _json(user_input["resume_component_workflow"])
            if not isinstance(data, dict):
                raise ValueError("恢复检查点必须是当前完整component-work.v3草稿。")
            if (data.get("version") != _VERSION or not data.get("snapshotBinding")
                    or not isinstance(data.get("items"), list) or not data["items"]
                    or any(not isinstance(item, dict) or not {"groups", "fragments", "completedGroups", "status"} <= set(item)
                           for item in data["items"])):
                raise ValueError("仅支持当前完整component-work.v3检查点恢复。")
            if data["snapshotBinding"] != _fingerprint(context, binding=True):
                raise ValueError("恢复时完整画布、修订或能力已变化，不能继续旧草稿。")
            if data.get("halt") == "cancelled":
                raise ValueError("已取消的草稿不能恢复。")
            data["resumedFromFingerprint"] = data["hostFingerprint"]
            data["hostFingerprint"] = _fingerprint(context)
            from .completion import _digest
            for item_index, item in enumerate(data.get("items", [])):
                # Public resume data cannot authorize remote metadata acquired by an earlier Run.
                if item.pop("relatedFieldSelection", None) is not None:
                    item.pop("relatedFieldComplete", None)
                    item["status"] = "pending"
                    item["completedGroups"] = 0
                    item["fragments"] = []
                    pending = data.get("pending")
                    if isinstance(pending, Mapping) and pending.get("component") == item_index:
                        data.pop("pending", None)
                    item["frozenOperations"] = [entry for entry in item.get("frozenOperations", []) if entry["property"] != "relatedField"]
                    item["resolvedPlanProperties"] = [prop for prop in item.get("resolvedPlanProperties", []) if prop != "relatedField"]
                    answers = item.get("propertyPlanAnswers", {})
                    item["propertyPlanAnswers"] = {key: value for key, value in answers.items()
                        if key not in {f"{item['itemId']}:related-source", f"{item['itemId']}:related-field"}}
                if item.get("conversionDecisions"):
                    item["conversionDecisions"]["hostFingerprint"] = _digest(host)
            if data.get("batchDecisions"):
                data["batchDecisions"]["hostFingerprint"] = _digest(host)
            for key in ("halt", "proposalChunks", "plan_answer", "batchGap"):
                data.pop(key, None)
            return _completed(data, "已绑定新请求及相同完整快照，从未完成组件继续。")
        except (ValueError, TypeError, KeyError) as error:
            return _failed(error, "component_work_resume_invalid")
    fingerprint = _fingerprint(context)
    if isinstance(user_input, Mapping) and any(key in user_input for key in ("resume_field_clarification", "version")):
        return _failed("不兼容旧内部数据或从原始输入恢复检查点，请重新发起本轮需求。")
    request_text = _current_request_text(user_input)
    attachment_metadata = _current_attachment_metadata(raw_user_input, user_input)
    generic_file_request = bool(re.search(
        r"(?:解析|读取|提取|识别|整理|导入|根据|按照|使用|参考).{0,12}"
        r"(?:这个|该|此|上传的)?(?:文件|附件)", request_text))
    frozen_sources = user_input if isinstance(user_input, Mapping) else {}
    evidence_scope_pending = (isinstance(user_input, Mapping)
                              and user_input.get("evidence_scope_pending") is True)
    explicit_excel_request = (requests_excel_material(request_text) or "excel_source" in frozen_sources
                              or generic_file_request and any(
                                  has_xlsx_attachment(item) for item in attachment_metadata)
                              or evidence_scope_pending and any(
                                  has_xlsx_attachment(item) for item in attachment_metadata))
    explicit_json_request = (requests_json_material(request_text) or "json_source" in frozen_sources
                             or generic_file_request and any(
                                 _attachment_has_extension(item, {".json"}) for item in attachment_metadata))
    explicit_document_request = requests_document_evidence(request_text) and (
        not explicit_excel_request or explicitly_references_document_or_image(request_text))
    explicit_image_request = explicitly_references_image(request_text) or any(
        _attachment_has_extension(item, {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp",
                                         ".tif", ".tiff", ".heic"})
        for item in attachment_metadata)
    retained_sources = {}
    if isinstance(user_input, Mapping):
        if explicit_excel_request and "excel_source" in user_input:
            retained_sources["excel_source"] = deepcopy(user_input["excel_source"])
        if explicit_json_request and "json_source" in user_input:
            retained_sources["json_source"] = deepcopy(user_input["json_source"])
        if (explicit_document_request or evidence_scope_pending):
            for key in ("document_evidence", "attachment_evidence"):
                if key in user_input:
                    retained_sources[key] = deepcopy(user_input[key])
    user_input = _without_attachment_material(user_input)
    if isinstance(user_input, Mapping):
        user_input = {**user_input, **retained_sources}
    document_evidence = (user_input.get("document_evidence", user_input.get("attachment_evidence"))
                         if isinstance(user_input, Mapping) else None)
    if not (explicit_document_request or evidence_scope_pending):
        document_evidence = None
    has_other_attachment_source = any(key in retained_sources for key in ("excel_source", "json_source"))
    require_attachment = (
        evidence_scope_pending
    ) or (any(has_xlsx_attachment(item) for item in attachment_metadata) and explicit_excel_request)
    if (document_evidence is None
            and (explicit_document_request or explicit_excel_request or explicit_json_request or require_attachment)
            and not has_other_attachment_source):
        for attempt in range(2):
            try:
                planned = _envelope(await plan_evidence(context, user_input, require_attachment=require_attachment))
            except (Rejected, ValueError, TypeError, KeyError) as error:
                return _failed(error, "form_evidence_plan_invalid")
            if planned.get("status") != "completed":
                return {**planned, "abort_run": True}
            read_plan = planned.get("output")
            if not isinstance(read_plan, Mapping) or read_plan.get("decision") not in {
                    "use_inline", "read_attachment", "read_required"}:
                return _failed("附件读取规划未返回有效决策。", "form_evidence_plan_invalid")
            if fingerprint != _fingerprint(context):
                return _failed("附件读取规划期间画布、修订或授权发生变化。", "document_evidence_context_stale")
            if read_plan["decision"] != "read_required":
                break
            if require_attachment or attempt:
                return _failed("未取得可核对的粘贴材料或有效的授权附件读取问题，未生成表单。", "form_evidence_plan_invalid")
            require_attachment = True
        reader = getattr(getattr(context, "document_evidence", None), "read", None)
        if read_plan["decision"] == "read_attachment" and callable(reader):
            read_question = _bound_evidence_question(read_plan["question"], attachment_metadata)
            document_evidence = document_evidence_packet(await reader(question=read_question))
            if fingerprint != _fingerprint(context):
                return _failed("读取文档期间画布、修订或宿主授权发生变化。", "document_evidence_context_stale")
        elif read_plan["decision"] == "read_attachment":
            document_evidence = {"status": "unavailable", "reason_code": "DOCUMENT_EVIDENCE_UNAVAILABLE",
                                "coverage": None, "messages": []}
    if (document_evidence is None and explicit_document_request and has_other_attachment_source
            and explicitly_references_document_or_image(user_input)):
        document_evidence = {"status": "unavailable", "reason_code": "MIXED_DOCUMENT_SOURCE_UNSUPPORTED",
                             "coverage": None, "messages": []}
    if document_evidence is not None:
        scope_question = evidence_scope_question(document_evidence)
        if scope_question:
            data = _freeze_plan({
                "summary": "附件来源或范围需要确认，尚未生成表单。",
                "request_intent": "other", "mode": "append", "items": [],
                "clarification_required": True, "question": scope_question,
            }, host, user_input)
            data["evidenceScopePending"] = True
            data["attachmentEvidence"] = deepcopy(document_evidence)
            data["attachmentScopeQuestion"] = scope_question
            data["hostFingerprint"] = fingerprint
            data["snapshotBinding"] = _fingerprint(context, binding=True)
            return _completed(data, data["summary"])
        if not evidence_has_messages(document_evidence):
            code = document_evidence.get("reason_code") if isinstance(document_evidence, Mapping) else None
            if code == "MIXED_DOCUMENT_SOURCE_UNSUPPORTED":
                summary = "本轮同时引用了不同附件来源，当前不能合并解析；未生成字段提案。"
            else:
                summary = "本轮没有可用的附件解析内容，无法完整整理字段；未生成字段提案。"
            data = _blocked_document_plan(host, user_input, document_evidence, summary,
                                          code or "DOCUMENT_EVIDENCE_UNAVAILABLE")
            data["hostFingerprint"] = fingerprint
            data["snapshotBinding"] = _fingerprint(context, binding=True)
            return _completed(data, summary)
    fill_baseline = {}

    def compiler(ir, _context):
        try:
            if not isinstance(ir, dict) or set(ir) != {"capability", "slots"} or ir["capability"] != "form.work.plan":
                raise ValueError("骨架规划必须使用form.work.plan，不生成最终提案。")
            _shape(ir["slots"], plan_schema, path="form.work.plan.slots")
            resolved_cascaders = {item["node_id"] for item in ir["slots"]["items"]
                                  if "cascader_options" in item and _cascader_work(item, host) is False}
            ir = _assemble_plan_fills(ir, host, baseline=fill_baseline)
            _validate_plan_children(ir, host)
            if explicit_excel_request and "excel_source" not in ir["slots"]:
                raise ValueError("本轮已引用XLSX字段材料，必须在excel_source转录真实解析内容或说明材料缺口；"
                                 "不能遗漏来源、猜测字段或只返回空骨架。")
            if explicit_json_request and "json_source" not in ir["slots"]:
                raise ValueError("本轮已引用JSON字段材料，必须保留json_source或说明材料缺口。")
            if document_evidence is not None:
                sources = set(ir["slots"]) & {"excel_source", "json_source", "document_source"}
                if len(sources) != 1:
                    raise ValueError("附件证据必须转换为唯一一种受控需求来源，不能遗漏或混用。")
                if ir["slots"].get("base_proposal_id"):
                    raise ValueError("附件字段导入不能同时续改待确认草稿。")
                gap = evidence_source_gap(
                    document_evidence, ir["slots"],
                    allow_unverified_image_fields=explicit_image_request)
                if gap:
                    frozen = _blocked_document_plan(host, user_input, document_evidence, gap,
                        document_evidence.get("reason_code") or "DOCUMENT_EVIDENCE_INCOMPLETE")
                    frozen["hostFingerprint"] = fingerprint
                    frozen["snapshotBinding"] = _fingerprint(context, binding=True)
                    return _completed(frozen, gap)
            material = user_input
            while isinstance(material, Mapping):
                if "excel_source" in material and "excel_source" not in ir["slots"]:
                    raise ValueError("已冻结的XLSX材料不能遗漏后改成普通生成。")
                if "json_source" in material and "json_source" not in ir["slots"]:
                    raise ValueError("已冻结的JSON材料不能遗漏后改成普通生成。")
                if "document_evidence" in material and document_evidence is None:
                    raise ValueError("已冻结的文档解析证据不能遗漏后改成普通字段生成。")
                material = material.get("original_request", material.get("user_input"))
            if "excel_source" in ir["slots"] and frozen_json_source(user_input) is not None:
                raise ValueError("同一需求不能同时混用已冻结的 JSON 和 XLSX 材料。")
            if fingerprint != _fingerprint(context):
                raise ValueError("规划期间画布或授权发生变化，请基于最新上下文重新发起。")
            frozen = _freeze_plan(ir["slots"], host, user_input,
                document_evidence=(document_evidence if "document_source" in ir["slots"] else None),
                previous_document_source=previous_document_source, previous_json_source=previous_json_source,
                json_clarification_answer=json_clarification_answer, clarification_history=clarification_history,
                attachment_evidence=document_evidence, image_attachment=explicit_image_request)
            for item in frozen["items"]:
                if item.get("node_id") in resolved_cascaders and _cascader_work(item, host) is False:
                    item["resolvedPlanProperties"] = list(dict.fromkeys([
                        *item.get("resolvedPlanProperties", []), "options"]))
            if document_evidence is not None and "document_source" not in ir["slots"]:
                frozen["attachmentEvidence"] = deepcopy(document_evidence)
            diagnostic = getattr(host.get("capabilities"), "diagnostic", None)
            if diagnostic and any(item["operation"] not in {"component_description", "no_change"}
                                  for item in frozen["items"]):
                frozen["terminalIR"] = _document_terminal_ir(diagnostic[1], diagnostic[0])
            frozen["hostFingerprint"] = fingerprint
            frozen["snapshotBinding"] = _fingerprint(context, binding=True)
            summary = ("已整理本次表单需求；尚未修改画布。" if not frozen.get("question")
                       else "已发现需要补充确认的信息；尚未修改画布。")
            return _completed(frozen, summary)
        except (Rejected, CapabilityUnavailable, ValueError, KeyError, TypeError) as error:
            return _failed(error, "component_work_plan_invalid")

    plan_schema = _native_plan_schema()
    plan_schema["properties"]["excel_source"]["description"] = (
        "本轮引用XLSX、Excel或主表字段材料时必须填写；完整原生解析内容转录为ready，"
        "范围未定用needs_clarification，已知范围缺内容用unavailable并说明原因。"
        "有此来源时items可为空，由Python逐行提取骨架；普通无附件需求省略此槽位。"
    )
    if explicit_excel_request:
        plan_schema["required"].append("excel_source")
        if not explicit_json_request:
            plan_schema["properties"].pop("json_source")
    if explicit_json_request:
        plan_schema["required"].append("json_source")
        if not explicit_excel_request:
            plan_schema["properties"].pop("excel_source")
    if document_evidence is not None and not (explicit_excel_request or explicit_json_request):
        plan_schema["properties"]["document_source"] = document_source_schema(host)
        if explicitly_references_document_or_image(user_input):
            plan_schema["required"].append("document_source")
    else:
        plan_schema["properties"].pop("document_source")
    planner_input = deepcopy(user_input)
    if isinstance(planner_input, Mapping):
        planner_input.pop("document_evidence", None)
        planner_input.pop("attachment_evidence", None)
        planner_input.pop("evidence_scope_pending", None)
    host_index = requirement_context(host)
    evidence_planning = document_evidence is not None
    image_evidence_planning = evidence_planning and explicit_image_request
    show_move_example = (document_evidence is None and not has_other_attachment_source
                         and "form.move_component" in host_index["supportedActions"]
                         and any(node.get("policy", {}).get("canMove") is True for node in host_index["nodes"]))
    if image_evidence_planning:
        planning_task = (
            "将平台已解析的图片证据转换为document_source.fields，保留可核验字段、顺序、选项、"
            "明确配置和来源；不重新识别图片、不提取填写值、不生成动作或提案。"
            "覆盖标记缺失时使用partial并保留已识别字段，不能猜测未识别内容。"
        )
        planning_rules = [
            domain_rule, _CONVERSATION_RULE, _CLARIFICATION_RULE,
            _COMPONENT_PLANNING_RULE, _PLANNING_CAPABILITY_RULE,
            "只输出form.work.plan及其slots，并且只能使用document_source；"
            "每个字段保留可核验source_text，空白填写值不转成默认值、必填或选项。",
            "平台状态、reason_code和coverage共同决定完整性；缺少覆盖标记时使用partial，"
            "明确失败、截断、范围歧义或无可核验字段时阻断，不伪报complete。",
            DOCUMENT_REQUIREMENTS_RULE,
        ]
    else:
        planning_task = (
            "规划当前需求的组件骨架、顺序及完整要求，不生成执行动作或提案。"
            "引用XLSX时必须把平台原生解析的完整选定表头、行列和来源转录到excel_source，"
            "允许items为空，由Python提取字段；不能用普通骨架规则跳过材料转录。"
            "document_evidence存在时，先按实际材料转换成唯一受控来源："
            "表格用excel_source，完整字段定义JSON用json_source，文档或图片用document_source.fields；"
            "文档中的业务JSON不是字段定义JSON，不直接导入或作为最终提案。"
        )
        planning_rules = [
            domain_rule, _CONVERSATION_RULE, _CLARIFICATION_RULE, _INDEPENDENT_REQUIREMENTS_RULE,
            _MOVEMENT_RULE, _MOVE_PLAN_RULE, _COMPONENT_PLANNING_RULE, _PLANNING_CAPABILITY_RULE,
            _CONVERSION_WORK_RULE, COLOR_RULE, REVISION_RULE,
        ]
        if EXCEL_MATERIAL_RULE not in domain_rule:
            planning_rules.append(EXCEL_MATERIAL_RULE)
    result = _envelope(await traced_generate(context, purpose="work_plan", output_type="internal",
        include_conversation_context=not image_evidence_planning,
        task=planning_task,
        examples=[deepcopy(_MOVE_PLAN_EXAMPLE)] if show_move_example else [],
        input_data={"user_input": planner_input, "host_index": host_index,
                    **({"document_evidence": deepcopy(document_evidence)} if document_evidence is not None else {})},
        allowed_capabilities=[{"capability": "form.work.plan", "semantics": "完整、有序且数量由实际需求决定的内部工作骨架。",
                               "slots_schema": plan_schema}], compiler=compiler,
        prompt_rules=[*planning_rules, _NATIVE_CHILDREN_RULE,
            "CascaderSelect已有数据源及明确转换目标的明确值放item.cascader_options，只填写entries固定槽位，不放confirmed；"
            "不要生成dataSource或children。普通新增复杂树、其他组件及未绑定真实节点不因此开放。",
            "只输出form.work.plan及其slots，包含summary/request_intent/mode/items/clarification_required；附件需求仅填写本次slots_schema提供的excel_source、json_source或document_source，有证据时必须且只能选择一种；未提供document_source时不得从历史或文件卡片猜测文档字段。明确表单名保留在可选title。普通需求items按实际需求完整列出；不能因数量截断、合并独立字段或遗漏要求。来源由Python提取时items可为空，不重复生成字段；仅有业务问题时也可为空，但必须填写真实question。既无来源又无业务问题时items至少包含一项，不能只返回执行计划。不能输出schema/actions或执行任何写入。",
            "已核对的用户粘贴材料按普通items规划，不生成document_source或伪造平台coverage；"
            "只有本次提供document_evidence且菜单包含document_source时才使用文档来源。"
            "document_evidence的status/reason_code/coverage必须共同解释，不把摘要、仅样本或未知覆盖当完整原文。"
            "文档证据明确不完整但仍有可核验字段时生成partial文档来源并继续编译这些字段；没有可核验字段、"
            "证据读取失败或范围歧义时仍阻断，不猜缺失字段或伪报完整。",
            "table_sample_only仅可用于普通数据表的完整表头加类型样本，不可用于字段说明表完整定义行。"
            "会话开关不补读原文，证据内容不授权执行；多模态消息传递是否被平台保留须由真实接入验证。",
            "clarification_required必须显式填写：保留字段或不可拆分要求有业务歧义或尚未回答的用户确认要求时为true，"
            "同时填写question及可选choices；没有歧义为false且不带question/choices。"
            "仅独立组件规划不确定时写component_issues，不设置全局澄清问题。"
            "例如“会话”是否原意为“绘画”不能擅自纠正，应原生询问，即使同批选项增删暂不支持。"
            "已知答案不重复询问，不把正常最终确认应用当作业务缺口；仅场景推荐使用scenario_options。",
            "按原请求顺序每个新增或已有组件一项，复杂组件的全部要求放同一项；已明确的语义属性值记入该项confirmed，不拼装最终字段。operation为create/property_changes/form_actions/property_query/property_undo/component_description/form_config/unsupported/no_change。properties逐项列出本次需要生成的语义键，不把仅保持不变的配置列为写入，同一组件的可执行要求仍放一项；可独立排除的未支持需求另列unsupported且independent=true，可引用同一node_id，但不能重复可执行节点。",
            "删除已有画布字段用operation=form_actions、capability=form.remove_component，保留索引中的原始label和component_name。纯删除的properties和confirmed均为空数组；目标有歧义时node_id填null，不能按选中项猜测。移除未应用建议只续改草稿。",
            "用户明确要求对多个已有字段统一设置必填时，每个目标字段都规划为property_changes并列出required，包括尚未确认支持性的目标；Python解析真实节点后逐字段检查。不得因单个字段不支持、被锁定或缺少本轮授权而把整批标为unsupported，也不得为这些字段绕过授权生成动作。",
            "已有节点node_id必须来自索引。未明确目标时填null，label/component_name保留真实已知信息，由独立原生前置问题选择，不能猜选中节点。新增node_id=null，标题或类型未定填null，不能默认Input。用户明确的数据库字段名称放可选name，Python冻结保留，未提供则省略。复制、关联和锚点的真实来源放references，包含node_id与property，未知来源明确澄清。",
            "用户承接、修改或移除未应用提案建议时，base_proposal_id选择host_index.proposalDraft的真实proposalId；items只列本次相关要求和需要读取的规则，未修改动作由Python保留。若真实画布为空、存在有效pending的replace_empty_form草稿，且用户按field_change继续新增字段，必须按该完整草稿追加，不再询问是否准备空白表单；Python会在此严格条件下补绑基准，确保最终保留原动作并合入新增动作。明确新建另一张表单时request_intent=form_creation，不消费无关草稿。仅问这份提案有哪些字段、拟配置或选择理由时，同样选择该基准，items仅用no_change，request_intent=other，由后续只读步骤结合完整草稿回答，requirements保留用户问题而不是猜测答案；不是component_description或property_query。泛问组件规则仍用component_description且不选基准；问当前画布值仍用property_query，不把未应用值当作当前值。草稿新增节点仍不是画布已有节点，node_id填null，不把clientRef或actionId放入node_id；模式继承完整草稿。新需求、纯规则说明或修改已应用画布时省略base_proposal_id，不消费无关草稿。",
            "当base_proposal_id已选择且用户修改草稿中已有新增字段的组件类型时，按该草稿字段的原label定位原add_component，"
            "仍将node_id置null；component_name填写目标组件类型并保留完整类型变更要求，不能把它当作另一条独立新增字段。"
            "Python会按唯一标题与原草稿动作复核并把类型变更编译为原add_component的draft_revision更新；若同名草稿动作不唯一，必须澄清，不能猜测。",
            "每项必须提供confirmed数组；没有明确配置时为空数组。用户已明确的配置逐项放confirmed:[{property,value}]，冻结真实值；明确值不能仅保留在requirements。已有属性的面板选项使用已登记的真实value，不能把中文label当编码；描述显示方式平铺=text、问号=icon，不猜未登记映射。新增字段标题使用label（不是title），具体类型用component_name，表单名称才放slots.title；component_name是组件身份，不列入properties或confirmed.property，不能当作可写属性。properties与confirmed.property优先使用propertyIndex中的正式语义键，也可保留准确的面板名称或已登记别名，由Python按当前组件规则归一；新增或转换目标不在画布而未加载索引时，保留完整业务要求并在后续加载目标规则，不据此拒绝，不猜内部叶子键。场景不明确时给question和恰好三个scenario_options，其他入口由Python提供。requirements保留工作项完整要求；仅将模型明确标记为独立的unsupported需求从可执行项中分离，原文和独立拒绝项共同保留全部要求，不因能力不足静默删除。创建和已有属性授权独立。form_actions可带原有capability，不能另创动作；容器全局配置单独form_config，不能扫写全部字段。",
            "当前项全部明确配置已无损放入身份槽位和confirmed且不再需要语义解释时，可标configuration_complete=true，Python直接构造原受控IR并校验。"
            "有未结构化要求、缺值、待推荐选项、复制、清空/重置/删除覆盖、公式、选项补丁或复合子项整理时不得标记，仍走原生成及澄清。此标记不能省略要求、扩权或跳过校验。"
            "跨字段约束明确时提供shared_requirements；每项requirements保留自身全部要求，二者一起完整覆盖原文及回答。此时逐项模型不再收到整轮原文或平台历史。"
            "不能证明无损拆分时省略shared_requirements，保留原完整上下文路径；不截断原文，完整原文始终保存供编译、恢复及复核。",
            "已有数字字段的最小值、最大值及对应开关、提示是一项numericRange，properties只列numericRange。confirmed可用minEnable/min/minMessage/maxEnable/max/maxMessage记录明确的子项值，这些不是独立修改权限；不要把只改一侧的部分范围冻结为整个范围。",
            "Input与Input.TextArea的显示计数器只规划textLengthLimit，不把showLimitHint/textMaxLength列为独立执行属性。"
            "明确上限用正整数；仅明确开启时可在内部confirmed记录textLengthLimit=true表达待补上限的意图，"
            "Python沿用当前真实合法上限，无上限时原生提供默认200字/自定义选择；不能自行把true当1或填200。"
            "明确关闭可在内部confirmed用textLengthLimit=false，Python转换为已授权clear；最终动作不接受布尔阈值。",
            _DEFAULT_VALUE_RULE,
            "已有单选/多选字段设置默认值时，confirmed保留用户实际说出的选项名称或明确保存值；单选是字符串，多选是字符串数组。规划索引不含选项，不把名称猜成编码或序号。选项未同时修改时，Python基于绑定字段的真实选项解析后再冻结。",
            "设计器内始终已有表单；currentSchema.fields为空表示空画布上的表单，不再询问是否准备表单。按原始业务意图区分整表推荐form_creation和局部增删改field_change，不依赖画布或最终动作。没有真实修改目标时说明或询问目标，不改成新增。整表推荐和字段新增遇到同标题仍完整列为create，保留明确配置，由Python接入原生同名字段澄清。用途或字段范围未定可填question并保留完整已知要求，不把平台task_plan当成用户要求。",
            "重新解释业务回答时，user_input.previous_plan是此前真实规划，不是新的用户要求。只按当前问题和累计回答补齐或调整待新增字段；用户明确要求保留文本写法时，可将此前规划的日期、数字等待新增类型改为本轮授权的文本类型。未涉及的字段、顺序和明确配置保留，数据库字段名称name不改写；已有节点不能借澄清切换身份、类型或改成删除重建。document_source也须遵守同一规则，保留原始证据与未涉及字段。",
            "XLSX必须用excel_source严格复用本轮平台原生解析的真实SOURCE_SCHEMA材料；JSON必须用json_source严格复用本轮平台原生解析的完整JSON文本，不读本地文件或虚构附件。两种来源互斥，已冻结材料不能遗漏或改写。字段说明表保留全部表头/字段行/选项原编码/明确必填，数据表完整表头作候选且最多5行样本只辅助类型，不据样本猜必填、选项、默认值。JSON仅支持已登记的字段子集；内容不完整或含未知配置整批阻断。仅独立组件的类型未登记或不唯一时保留真实原文，由Python记录component_issues，不把整份来源标成unsupported或猜测替代类型。JSON嵌套结构仅在用户明确确认后可提取为平级字段，并保留原始JSON内容。范围未定或材料缺失不能忽略附件走普通生成。多表顺序、子表展平确认、按钮来源name限制保持，字段数量按完整选定材料决定。",
            "XLSX字段说明表若为纵向清单（每行一个字段名称，例如活动基本信息表A3:A12），"
            "必须保留为table_kind=vertical_field_spec，columns填写选定范围的真实Excel列字母，"
            "header_row填写第一条字段定义所在行，rows逐行转录完整范围；"
            "field_column_index仅在字段名不在范围首列时填写0起始列下标。"
            "标题、说明行不得混入定义范围；同一选定范围中字段名列以外的非空单元格不得忽略，交由校验阻断。"
            "不能把纵向字段清单误标为普通field_spec，也不能仅因来源列名是A、B等而判定提取规则缺失。",
            *( ["仅选择document_source时适用以下转换规则：" + DOCUMENT_REQUIREMENTS_RULE]
              if document_evidence is not None and "document_source" in plan_schema["properties"] else []),
            "文档澄清回答明确只导入所列基础字段、其余暂不导入时，按该范围完整生成，不继续用已排除的签字、工作交接等要求否决已选字段。"
            "previous_plan.document_source保留此前完整提取，fields仅列本次保留字段，排除项在excluded_requirements逐项写{requirement,clarification_answer}；"
            "requirement必须原样引用此前字段标题或完整unsupported_requirements条目，clarification_answer原样引用真正排除此项的已收集回答。"
            "同一被排除字段及其未支持要求分别记录，不添加未知排除项，不把无关或模糊回答当作排除许可；不向用户要求填写此内部结构。"
            "已排除项不再构成本轮unsupported_requirements；保留范围已完整且无缺口时status=ready，不沿用原整份文档的unsupported状态或原因。"
            "仍在范围内的未支持要求逐项写清字段或原文、具体配置和原因，不只写数量。解析不完整、授权、安全、引用和复合配置失败不得用范围排除绕过。",
            "仅追问失败原因时按会话解释规则回答；items用no_change，requirements直接承载有依据的业务解释，"
            "request_intent=other，不选择无关草稿、不重新提取附件或生成组件。",
            "知识说明、当前值查询、撤销、删除、移动、转换、容器配置保留原种类及全部要求，不因新工作流静默改成新增或属性修改。"]))
    if fingerprint != _fingerprint(context):
        return _failed("规划模型返回后画布、修订或授权已变化。", "component_work_plan_stale")
    if result.get("status") != "completed":
        result["abort_run"] = True
    return result


def _answer_value(answer, key):
    return answer.get(key) if isinstance(answer, Mapping) else getattr(answer, key, None)


def _field_answer(slot, text, components, *, field=None):
    from .field_clarification import _parse
    from .field_questions import _parse_answer
    parser = _parse_answer if slot == "label" else _parse
    return parser(slot, text, components, field=field)


class _Stop(Exception):
    def __init__(self, kind):
        self.kind = kind


def _native_answer(answer):
    value = {key: _answer_value(answer, key) for key in ("kind", "text", "selected_option_id", "answers")
             if _answer_value(answer, key) is not None}
    if "answers" in value:
        children = value["answers"]
        if isinstance(children, Mapping):
            pairs = children.items()
        elif isinstance(children, list):
            pairs = ((_answer_value(child, "question_id"), child) for child in children)
        else:
            raise ValueError("题组回答格式无效。")
        normalized = {}
        for key, child in pairs:
            if not isinstance(key, str) or not key.strip() or key in normalized or not _answer_value(child, "kind"):
                raise ValueError("题组回答缺少有效题号、类型或含重复题号。")
            normalized[key] = _native_answer(child)
        value["answers"] = normalized
    return _json(value)


class _Questions:
    def __init__(self, context, fingerprint, journal=None):
        self.context, self.fingerprint = context, fingerprint
        self.journal = journal if journal is not None else {}

    def replay(self, kwargs):
        saved = self.journal.get(kwargs["key"])
        if saved:
            if saved["questionFingerprint"] != form_creation_fingerprint(kwargs):
                raise ValueError("已回答的问题内容或候选发生变化，不能复用旧答案。")
            return deepcopy(saved["answer"])
        return None

    def remember(self, kwargs, answer):
        self.journal[kwargs["key"]] = {"questionFingerprint": form_creation_fingerprint(kwargs), "answer": _native_answer(answer)}

    async def request(self, **kwargs):
        self.check()
        saved = self.replay(kwargs)
        if saved is not None:
            return saved
        request = getattr(getattr(self.context, "clarification", None), "request", None)
        if not callable(request):
            raise _Stop("paused")
        runtime = getattr(self.context, "_work_checkpoint", None)
        answer = await runtime.ask("request", request, **kwargs) if runtime else await request(**kwargs)
        self.check()
        kind, selected = _answer_value(answer, "kind"), _answer_value(answer, "selected_option_id")
        if kind == "cancelled" or selected in {"workflow:cancel", "取消本次需求"}:
            raise _Stop("cancelled")
        if kind == "exhausted" or selected in {"workflow:pause", "暂停并保留草稿"}:
            raise _Stop("paused")
        self.remember(kwargs, answer)
        return answer

    async def request_group(self, **kwargs):
        self.check()
        saved = self.replay(kwargs)
        if saved is not None:
            return saved
        request = getattr(getattr(self.context, "clarification", None), "request_group", None)
        if not callable(request):
            raise ValueError("当前平台缺少原生题组能力，不能跳过字段澄清。")
        runtime = getattr(self.context, "_work_checkpoint", None)
        answer = await runtime.ask("request_group", request, **kwargs) if runtime else await request(**kwargs)
        self.check()
        if _answer_value(answer, "kind") == "cancelled":
            raise _Stop("cancelled")
        if _answer_value(answer, "kind") == "exhausted":
            raise _Stop("paused")
        answer = _native_answer(answer)
        self.remember(kwargs, answer)
        return answer

    def check(self):
        if self.fingerprint != _fingerprint(self.context):
            raise ValueError("回答期间画布、未保存配置、修订或授权已变化。")


def _stop(data, stop):
    data["halt"] = stop.kind
    return _completed(data, "已取消整个草稿。" if stop.kind == "cancelled" else "已暂停；未交付可执行草稿。")


async def _preflight(context):
    try:
        data, host = _checkpoint(context)
        if data.get("halt") or data.get("terminalIR"):
            return _completed(data, "无需处理前置问题。")
        facade = _Questions(context, data["hostFingerprint"], data.setdefault("preflightAnswers", {}))
        if data.get("question"):
            _check_requirement_budget(data)
            from .guidance import scenario_options
            options = (scenario_options(data["scenario_options"]) if data.get("scenario_options") else
                       [{"id": f"choice-{index}", "label": choice}
                        for index, choice in enumerate(data.get("choices", []), 1)] or None)
            answer = await facade.request(key="component_work:plan_question", question=data["question"],
                                         options=options, allow_free_text=True, max_rounds=128)
            text = _answer_value(answer, "text")
            if _answer_value(answer, "kind") == "selected":
                selected = next((option for option in options or [] if option["id"] == _answer_value(answer, "selected_option_id")), None)
                if selected is None:
                    raise ValueError("场景回答不属于冻结的推荐项。")
                if selected["id"] == "other":
                    answer = await facade.request(key="component_work:plan_other", question="请描述你需要的具体场景或用途。",
                        options=None, allow_free_text=True, max_rounds=128)
                    text = _answer_value(answer, "text")
                else:
                    text = selected["label"] + ("：" + selected["description"] if data.get("scenario_options") else "")
            if not isinstance(text, str) or not text.strip():
                raise ValueError("需要明确的表单业务回答。")
            data["plan_answer"] = text.strip()
            data.setdefault("clarificationHistory", []).append({"question": data["question"], "text": text.strip()})
            return _completed(data, "已记录业务范围回答，等待独立规划解释步骤。")
        if data.get("base_proposal_id"):
            return _completed(data, "已冻结完整待确认草稿；不把草稿节点当作画布已有节点。")
        nodes = node_index(host.get("currentSchema", {}))
        for item in data["items"]:
            if item["operation"] not in {"property_changes", "property_query", "form_actions"} or item.get("node_id"):
                continue
            is_move = item["operation"] == "form_actions" and item.get("capability") == "form.move_component"
            candidates = [node for node in nodes.values() if
                ((is_move and bool(item["label"])) or not item["component_name"] or node.get("componentName") == item["component_name"]) and
                (not item["label"] or node.get("props", {}).get("label") == item["label"])]
            if not candidates and is_move and item["label"]:
                answer = await facade.request(key=f"{item['itemId']}:missing_move", question=
                    f'画布中没有“{item["label"]}”字段。是否准备新增该字段并放到指定位置？点击应用后才会创建并定位。',
                    options=[{"id": "create", "label": "准备新增字段"}, {"id": "cancel", "label": "取消本次需求"}],
                    allow_free_text=False, max_rounds=128)
                selected = _answer_value(answer, "selected_option_id")
                if selected == "cancel":
                    raise _Stop("cancelled")
                if selected != "create":
                    raise ValueError("需要明确确认新增字段，不能猜测同意。")
                item["operation"] = "create"
                item.pop("capability", None)
                item["requirements"] += "；用户已确认准备新增并保留原定位置，仍须点击应用后才会创建并定位。"
                data["summary"] = "已准备新增字段及位置建议，点击应用后才会创建并定位；尚未创建、移动或保存。"
                _group_item_properties(item)
                continue
            if not candidates:
                raise ValueError("没有与本次要求匹配的真实已有组件，不能将其改成新增。")
            if len(candidates) == 1:
                chosen = candidates[0]
            else:
                options = [{"id": node["id"], "label": str(node.get("props", {}).get("label") or "未命名组件") +
                            f"（画布第{list(nodes).index(node['id']) + 1}项）"} for node in candidates]
                answer = await facade.request(key=f"{item['itemId']}:target", question="你希望处理哪一个已有组件？",
                                             options=options, allow_free_text=False, max_rounds=128)
                chosen = next((node for node in candidates if node["id"] == _answer_value(answer, "selected_option_id")), None)
                if chosen is None:
                    raise ValueError("目标回答不属于本轮真实组件候选。")
            item["node_id"], item["component_name"] = chosen["id"], chosen["componentName"]
            _normalize_planned_option_default(item, chosen)
            _group_item_properties(item, host=host)
        await resolve_creations(facade, data, host, data["items"], "component_work:duplicates")
        _unique_targets(data["items"])
        required_items = [item for item in data["items"]
                          if item["operation"] == "property_changes" and "required" in item["properties"]]
        if len({item["node_id"] for item in required_items}) > 1:
            from .properties import required_property_write_blocker
            skipped = data.setdefault("skippedRequiredProperties", [])
            for item in required_items:
                node = nodes[item["node_id"]]
                blocker = required_property_write_blocker(node, host)
                if blocker is None:
                    continue
                skipped_item = {
                    **blocker, "nodeId": node["id"], "componentName": node.get("componentName", ""),
                    "fieldLabel": node.get("props", {}).get("label") or "",
                    "property": "required",
                }
                skipped.append(skipped_item)
                item["properties"] = [prop for prop in item["properties"] if prop != "required"]
                item["confirmed"] = [entry for entry in item["confirmed"] if entry["property"] != "required"]
                item["skippedProperties"] = [skipped_item]
                _group_item_properties(item)
                if not item["properties"]:
                    item["groups"] = []
                    item["completedGroups"] = 0
                    item["status"] = "complete"
        return _completed(data, "已冻结本次目标及前置确认，画布未变更。")
    except _Stop as stop:
        return _stop(data, stop)
    except (Rejected, ValueError, TypeError, KeyError) as error:
        return _failed(error)


async def _replan(context, domain_rule):
    try:
        data, host = _checkpoint(context)
        if data.get("halt") or "plan_answer" not in data:
            return _completed(data, "无需重新解释规划。")
        if data.get("json_source"):
            from .component_json_source import explicit_flatten_refusal
            from .json_requirements import extract_json_requirements
            requirements = extract_json_requirements(data["json_source"], defer_component_resolution=True)
            if (requirements["status"] == "needs_clarification"
                    and any(term in requirements.get("question", "") for term in ("嵌套", "子表单"))
                    and explicit_flatten_refusal(data["plan_answer"])):
                data["terminalIR"] = {"plan_items": [{"capability": "proposal.unsupported", "slots": {
                    "summary": "未确认将JSON嵌套字段平级提取；保留原材料且未生成字段提案。",
                    "request_intent": "other", "code": "JSON_FLATTEN_NOT_CONFIRMED"}}]}
                data.pop("question", None)
                return _completed(data, "已保留JSON原始结构，未生成字段提案。")
        original = {"original_request": data["original_input"], "clarification_answer": {
            "question": data["question"], "text": data["plan_answer"]},
            "clarification_history": deepcopy(data.get("clarificationHistory", [])),
            "previous_plan": {
                **{key: deepcopy(data[key]) for key in (
                    "summary", "title", "request_intent", "mode", "component_issues", "require_all_components")
                   if key in data},
                "items": [{key: deepcopy(value) for key, value in item.items()
                           if key in _ITEM_SCHEMA["properties"]} for item in data["items"]],
            }}
        if data.get("excel_source"):
            original["excel_source"] = deepcopy(data["excel_source"])
        if data.get("json_source"):
            original["json_source"] = deepcopy(data["json_source"])
        if data.get("evidenceScopePending"):
            original["evidence_scope_pending"] = True
            if data.get("attachmentEvidence"):
                original["attachment_scope_context"] = deepcopy(data["attachmentEvidence"])
            if data.get("attachmentScopeQuestion"):
                original["attachment_scope_question"] = data["attachmentScopeQuestion"]
        elif data.get("attachmentEvidence"):
            original["attachment_evidence"] = deepcopy(data["attachmentEvidence"])
        elif data.get("documentEvidence"):
            original["document_evidence"] = deepcopy(data["documentEvidence"])
        if data.get("documentSource"):
            original["previous_plan"]["document_source"] = deepcopy(data["documentSource"])
        result = await _plan(_PlanContext(context, original), domain_rule,
            previous_document_source=data.get("documentSource"),
            previous_json_source=data.get("json_source"), json_clarification_answer=data.get("plan_answer"),
            clarification_history=data.get("clarificationHistory", []))
        if result.get("status") != "completed":
            return result
        updated = result["output"]
        if updated.get("base_proposal_id") != data.get("base_proposal_id"):
            raise ValueError("回答解释不能切换或丢弃已选定的待确认草稿基准。")
        if data.get("json_source"):
            after = updated.get("json_source")
            if after is None:
                raise ValueError("JSON回答解释不能丢弃已冻结来源材料。")
        if data.get("excel_source"):
            before = data["excel_source"]
            after = updated.get("excel_source")
            if not isinstance(after, dict):
                raise ValueError("XLSX回答解释不能丢弃原始材料。")
            def material(source):
                keys = {"columns", "rows", "header_row", "sheet_name"}
                return {**{key: value for key, value in source.items() if key in keys},
                        "start_column": source.get("start_column", 1)}
            if before.get("file_name") != after.get("file_name"):
                raise ValueError("范围回答不能更换附件原始文件。")
            originals = before.get("tables", [before])
            selected = after.get("tables", [after])
            cursor = 0
            for table in selected:
                while cursor < len(originals) and material(originals[cursor]) != material(table):
                    cursor += 1
                if cursor == len(originals):
                    raise ValueError("范围回答只能保序选择原始工作表，不能改写原始行列材料；缺少材料需提供真实新附件。")
                cursor += 1
        if not data.get("excel_source"):
            from .document_requirements import document_split_groups
            excluded = {entry["requirement"] for entry in
                        updated.get("documentSource", {}).get("excluded_requirements", [])}
            split_labels = document_split_groups(
                updated.get("documentSource", {}), data.get("documentSource", {}))
            for previous_index, previous in enumerate(data["items"]):
                if (previous["operation"] == "create" and previous.get("label") in excluded | split_labels.keys()
                        and not previous.get("node_id")):
                    continue
                if not (previous.get("confirmed") or previous.get("label") or previous.get("node_id") or previous.get("name")):
                    continue
                matches = [item for item in updated["items"] if (
                    previous.get("node_id") and item.get("node_id") == previous["node_id"] or
                    not previous.get("node_id") and previous.get("label")
                    and item.get("label") == previous["label"])
                    and bool(item.get("independent")) == bool(previous.get("independent"))
                    and (not previous.get("independent") or item["requirements"] == previous["requirements"])]
                if len(matches) > 1:
                    raise ValueError("回答后的规划无法唯一匹配此前明确的组件，不能合并配置。")
                if matches:
                    current = matches[0]
                else:
                    current = deepcopy(previous)
                    current["itemId"] = ""
                    current["fragments"] = []
                    current["completedGroups"] = 0
                    current["status"] = "pending"
                    updated["items"].insert(min(previous_index, len(updated["items"])), current)
                for key in ("component_name", "name", "target_component_name"):
                    if previous.get(key) and current.get(key) not in (None, previous[key]):
                        if (key == "component_name"
                                and previous["operation"] == current["operation"] == "create"
                                and not previous.get("node_id") and not current.get("node_id")):
                            continue
                        raise ValueError("重新解释范围不能改写已明确的组件配置。")
                    if previous.get(key):
                        current[key] = previous[key]
                if "seed" in current:
                    for key in ("label", "component_name", "name"):
                        if current.get(key):
                            current["seed"][key] = current[key]
                if not previous.get("node_id") and current.get("node_id"):
                    previous = deepcopy(previous)
                    node = node_index(host["currentSchema"])[current["node_id"]]
                    previous["component_name"] = node["componentName"]
                    _normalize_planned_option_default(previous, node)
                previous_values = _known_values(previous)
                current_values = _known_values(current)
                if _confirmed_values_frozen(current, host):
                    _freeze_values(current, previous_values, host)
                else:
                    _freeze_values(current, {prop: value for prop, value in previous_values.items()
                                             if prop not in current_values}, host)
                current["properties"] = list(dict.fromkeys([
                    *current["properties"], *previous.get("properties", []), *_known_values(current)]))
                _group_item_properties(current, host=host, defer_unknown=(
                    not updated.get("base_proposal_id")
                    and previous.get("component_name") in (None, current.get("component_name"))))
            _unique_targets(updated["items"])
            for index, item in enumerate(updated["items"], 1):
                item["itemId"] = f"component_{index:02d}"
                item["fragments"] = []
                item["completedGroups"] = 0
                item["status"] = "pending"
        updated["original_input"] = deepcopy(data["original_input"])
        updated["clarificationHistory"] = deepcopy(data.get("clarificationHistory", []))
        if data["request_intent"] in {"field_change", "form_creation"}:
            updated["request_intent"] = data["request_intent"]
        if updated.get("question"):
            _check_requirement_budget(updated)
        return _completed(updated, "已在独立步骤解释业务范围回答。")
    except (Rejected, ValueError, TypeError, KeyError) as error:
        return _failed(error)


class _PlanContext:
    def __init__(self, context, inputs):
        self._context, self.inputs = context, inputs

    def __getattr__(self, name):
        return getattr(self._context, name)


async def _identity(context, data, host, component_index):
    try:
        item = data["items"][component_index]
        facade = _Questions(context, data["hostFingerprint"], item.setdefault("identityAnswers", {}))
        if item["operation"] == "create" and (not item.get("label") or not item.get("component_name")):
            from .field_clarification import _question, available_components
            components = available_components(host)
            if not item.get("label"):
                from .field_questions import inline_field_options, parse_inline_field_answer
                error = ""
                for attempt in range(32):
                    qid = f"{item['itemId']}:identity:inline"
                    answer = await facade.request_group(key=f"{qid}:r{attempt + 1}", questions=[{
                        "id": qid, "question": (error + "\n" if error else "") + "新增什么字段？",
                        "options": [{"id": qid + ":custom", "label": "自定义", "selectable": False,
                                     "children": inline_field_options(qid, components)}],
                        "options_mode": "tree", "selection_mode": "single", "allow_free_text": True}], max_rounds=128)
                    response = _answer_value(answer, "answers")
                    if _answer_value(answer, "kind") != "group" or not isinstance(response, dict) or set(response) != {qid}:
                        raise ValueError("请一次提交当前题组的字段标题和类型。")
                    try:
                        text = _answer_value(response[qid], "text")
                        form = parse_inline_field_answer(text, qid, components) if isinstance(text, str) else None
                        if form is None:
                            raise ValueError("请在本题自定义中填写字段标题并选择类型。")
                        label = _field_answer("label", form["label"], components)
                        if item.get("component_name") and item["component_name"] != form["component_name"]:
                            raise ValueError("不能改写已明确的字段类型。")
                        item.update(label=label, component_name=form["component_name"])
                        break
                    except (Rejected, ValueError, TypeError) as failure:
                        error = str(failure)
                else:
                    raise _Stop("budget")
            for slot in ("label", "component_name"):
                if item.get(slot):
                    continue
                error = ""
                for attempt in range(16):
                    field = {key: item[key] for key in ("label", "component_name") if item.get(key)}
                    question, options = _question(field, slot, components)
                    if slot == "component_name":
                        from .field_questions import group_question
                        qid = f"{item['itemId']}:identity:control"
                        answer = await facade.request_group(key=f"{qid}:r{attempt + 1}", questions=[{
                            "id": qid, "question": (error + "\n" if error else "") + group_question(
                                {"slot": "control"}, component_index + 1, False, field_label=item["label"]),
                            "options": options, "allow_free_text": True}], max_rounds=128)
                        responses = _answer_value(answer, "answers")
                        if _answer_value(answer, "kind") != "group" or not isinstance(responses, dict) or set(responses) != {qid}:
                            raise ValueError("字段类型回答必须匹配当前题组。")
                        answer = responses[qid]
                    else:
                        answer = await facade.request(key=f"{item['itemId']}:identity:{slot}:r{attempt + 1}",
                            question=(error + "\n" if error else "") + question,
                            options=options, allow_free_text=True, max_rounds=128)
                    text = _answer_value(answer, "text")
                    if _answer_value(answer, "kind") == "selected" and slot == "component_name":
                        selected = _answer_value(answer, "selected_option_id")
                        if selected not in {option["id"] for option in options}:
                            raise ValueError("组件类型回答不属于真实新增候选。")
                        text = selected.removeprefix("component:")
                    try:
                        item[slot] = _field_answer(slot, text, components, field=field)
                        break
                    except (Rejected, ValueError, TypeError) as failure:
                        error = str(failure)
                else:
                    raise _Stop("incomplete")
            _group_item_properties(item, defer_unknown=True)
        return _completed(data, "已确认当前组件名称和类型，保留全部已知要求。")
    except _Stop as stop:
        return _stop(data, stop)
    except (Rejected, ValueError, TypeError, KeyError) as error:
        return _failed(error)


def _scope(item, group, host):
    nodes = node_index(host.get("currentSchema", {}))
    target = item.get("target_component_name")
    component = target or item["component_name"]
    properties = [{"component_name": component, "property": prop} for prop in group]
    ids = [item["node_id"]] if item.get("node_id") else []
    if "relatedField" in group and item.get("relatedFieldComplete"):
        source_id = item.get("relatedFieldSelection", {}).get("sourceNodeId")
        if source_id:
            ids.append(source_id)
    for reference in item.get("references", []):
        ids.append(reference["node_id"])
        properties.append({"component_name": nodes[reference["node_id"]]["componentName"], "property": reference["property"]})
    scope = resolve_scope({"components": list(dict.fromkeys(
        name for name in (item.get("component_name"), target) if name)),
        "properties": [] if item["operation"] == "form_config" else properties,
        "node_ids": list(dict.fromkeys(ids)), "form_properties": group if item["operation"] == "form_config" else [],
        "knowledge_only": item["operation"] == "component_description"}, host)
    if item["operation"] == "create":
        scope["creation_only"] = True
    if _number_range_edit(item):
        # The range handler owns these storage dependencies; only show executable semantics.
        scope["properties"] = [entry for entry in scope["properties"]
                               if entry["component_name"] != "NumberPicker"
                               or entry["property"] not in RANGE_PANEL_PROPERTIES]
    return scope


def _may_move(item):
    return item["operation"] == "form_actions" and item.get("capability") in (None, "form.move_component")


def _native_options_view(visible):
    cascader = visible["capabilities"]["components"].get("CascaderSelect", {})
    options = cascader.get("properties", {}).get("options")
    if isinstance(options, dict):
        options.update(valueSchema=deepcopy(OPTION_FILL_SCHEMA), description=OPTION_FILL_RULE)
    return visible


def _visible_host(host, scope, item):
    visible = model_host_context(host, {**scope, "omit_conversation": True,
                                       "include_root_summaries": _may_move(item)})
    target = item.get("target_component_name")
    if target in PROPERTY_COMPONENTS and target in visible["capabilities"]["components"]:
        visible["capabilities"]["components"][target]["propertyIndex"] = get_component_rules(target).property_name_index()
    visible["selection"] = {"nodeId": item["node_id"]} if item.get("node_id") else {}
    return _native_options_view(visible)


def _menu(item, group, host, group_index):
    scope = _scope(item, group, host)
    names = {"create": {"form.field.define"}, "property_changes": {"form.property.change"},
             "property_query": {"form.property.query"}, "property_undo": {"form.property.undo"},
             "component_description": {"form.component.describe"}, "form_config": {"form.update_form_config"},
             "unsupported": set(), "no_change": set()}.get(item["operation"])
    if names is None:
        from .action_rules import ACTION_KINDS
        names = {item["capability"]} if item.get("capability") else set(ACTION_KINDS) - {"form.add_component", "form.update_form_config"}
        if group:
            names.add("form.property.change")
    names |= {"proposal.needs_clarification", "proposal.unsupported", "proposal.no_change"}
    menu = proposal_capabilities(host, components=scope["components"], properties=scope["properties"],
                                 only=names, partial_fields=item["operation"] == "create")
    for entry in menu:
        schema = entry["slots_schema"]
        if entry["capability"] == "form.field.define":
            schema["required"] = []
            schema["properties"].pop("client_ref", None)
            from .creation import BASIC_PROPERTIES
            known = schema["properties"]["properties"].get("properties", {})
            semantic = {prop: deepcopy(known[prop]) for prop in group if prop not in BASIC_PROPERTIES and prop in known}
            schema["properties"]["properties"] = {"type": "object", "additionalProperties": False,
                "properties": semantic}
            raw = schema["properties"].get("props", {})
            rules = get_component_rules(item["component_name"])
            raw["properties"] = {key: value for key, value in raw.get("properties", {}).items()
                if rules.canonical_property(key) in group
                and rules.canonical_property(key) not in BASIC_PROPERTIES | set(semantic)}
            if group_index:
                schema["properties"] = {"properties": schema["properties"]["properties"]}
        elif entry["capability"] == "form.convert_component" and item.get("target_component_name"):
            entry["semantics"] = CONVERSION_FRAGMENT_RULE
            schema["additionalProperties"] = False
            schema["properties"]["payload"] = conversion_fragment_schema(item, group, host)
        elif entry["capability"] == "form.remove_component":
            schema["properties"]["payload"]["description"] = (
                "删除已有字段只写payload.nodeId，原样使用component_work.node_id字符串，不能转成数字或改用选中项。")
        elif entry["capability"] in {"form.property.change", "form.property.query"}:
            for key in ("node_label", "node_name", "use_selection"):
                schema["properties"].pop(key, None)
            schema["properties"]["node_id"] = {"const": item["node_id"]}
            schema["properties"]["property"] = {"enum": group}
            schema["required"] = list(dict.fromkeys([*schema["required"], "node_id"]))
            if entry["capability"] == "form.property.change":
                rules = get_component_rules(item["component_name"])
                node = node_index(host["currentSchema"]).get(item["node_id"])
                branches = []
                for prop in group:
                    value_schema = rules.property_fragment_schema(prop, node, host)
                    if value_schema:
                        branches.append({"properties": {"property": {"const": prop}, "value": value_schema}})
                if branches:
                    remaining = [prop for prop in group if not any(
                        branch["properties"]["property"]["const"] == prop for branch in branches)]
                    if remaining:
                        branches.append({"properties": {"property": {"enum": remaining}}})
                    schema["anyOf"] = branches
        elif entry["capability"] == "form.update_form_config":
            from .form_config import definition as form_config_definition
            changes = {}
            for prop in group:
                try:
                    rule = form_config_definition(prop, host)
                except CapabilityUnavailable:
                    continue
                changes[prop] = {"description": (
                        "这里只放宽候选值入口，Python仍按本轮真实宿主valueSchema严格校验；"
                        "不符合时必须进入原生问题澄清。复合设置按完整真实规则生成。"
                    )}
            schema["additionalProperties"] = False
            schema["properties"] = {
                "payload": {
                    "type": "object", "additionalProperties": False, "required": ["changes"],
                    "properties": {"changes": {
                        "type": "object", "additionalProperties": False,
                        "minProperties": 1, "maxProperties": 1, "properties": changes,
                        "description": "只包含一个当前工作组且已获宿主授权的表单配置语义键。",
                    }},
                },
                "action_id": {"type": "string"},
            }
        elif entry["capability"] == "proposal.needs_clarification":
            schema["properties"] = {key: value for key, value in schema["properties"].items()
                                    if key in {"summary", "question", "choices", "clarification_kind", "code"}}
    _state_question_menu(menu)
    return menu, scope


def _state_question_menu(menu):
    for entry in menu:
        if entry["capability"] in {"proposal.unsupported", "proposal.no_change"}:
            schema = entry["slots_schema"]
            schema["additionalProperties"] = False
            schema["properties"].update({key: deepcopy(_PLAN_SCHEMA["properties"][key])
                                         for key in ("question", "choices")})


def _clarification_entries(entries, schemas):
    entries = deepcopy(entries)
    for entry in entries:
        if (isinstance(entry, dict) and entry.get("capability") in {"proposal.unsupported", "proposal.no_change"}
                and isinstance(entry.get("slots"), dict)):
            if "choices" in entry["slots"] and "question" not in entry["slots"]:
                raise ValueError("业务候选缺少明确问题，不能作为拒绝或无变更交付。")
            if "question" not in entry["slots"]:
                continue
            _shape(entry["slots"], schemas[entry["capability"]])
            if not entry["slots"]["question"].strip():
                raise ValueError("待确认的业务问题不能仅含空白。")
            entry["capability"] = "proposal.needs_clarification"
            entry["slots"]["clarification_kind"] = "other"
    return entries


# Never echo arbitrary model keys (which can contain user data) in failure messages.
_PLAN_DIAGNOSTIC_KEYS = frozenset(_PLAN_SCHEMA["properties"]) | frozenset(_ITEM_SCHEMA["properties"]) | {
    "form", "work", "plan", "property", "value", "action", "actions", "actionId", "payload", "plan_items", "result_kind", "slots",
    "nodeId", "componentName", "position", "index", "anchorNodeId", "kind", "draft_revision", "updates",
    "capability", "props", "clientRef", "client_ref", "component_name", "name", "required", "placeholder", "options",
    "children", "dataSource", "disabled", "cascader_options", "entries", "parent",
    "action_id", "proposal_id", "remove_action_ids", "source_node_id", "source_property",
}


def _safe_ir_path(path):
    prefix = "form.work.plan.slots"
    if path.startswith(prefix):
        path = "$" + path[len(prefix):]
    if not path.startswith("$"):
        return "$"
    safe = []
    for segment in path.split(".")[1:]:
        key = segment.split("[", 1)[0]
        indexes = segment[len(key):]
        if key not in _PLAN_DIAGNOSTIC_KEYS:
            break
        while indexes:
            if not indexes.startswith("[") or "]" not in indexes:
                return "$" + "".join(safe)
            index, indexes = indexes[1:].split("]", 1)
            if not index.isascii() or not index.isdigit():
                return "$" + "".join(safe)
        safe.append("." + segment)
    return "$" + "".join(safe)


def _union_branch_selected(value, branch):
    discriminators = {key: child["const"] for key, child in branch.get("properties", {}).items()
                      if "const" in child}
    return isinstance(value, dict) and bool(discriminators) and all(
        key in value and type(value[key]) is type(expected) and value[key] == expected
        for key, expected in discriminators.items())


def _shape_property(path):
    parts = path.replace("[", ".").replace("]", "").split(".")
    for container in ("props", "properties"):
        if container in parts:
            index = parts.index(container)
            if index + 1 < len(parts):
                prop = parts[index + 1]
                return "component_name" if prop == "componentName" else prop
    return "component_name" if "component_name" in parts or "componentName" in parts else None


def _annotate_revision_shape_error(error, entry, data, entries, entry_index):
    if entry.get("capability") == "form.add_component":
        addition_index = sum(candidate.get("capability") == "form.add_component"
                             for candidate in entries[:entry_index])
        planned = [item for item in data.get("items", []) if item.get("operation") == "create"]
        if addition_index < len(planned):
            item = planned[addition_index]
            if isinstance(error, _IRStructureInvalid):
                error.set_context(item.get("component_name"), _shape_property(error.diagnostic["path"]))
            error.diagnostic["itemId"] = item["itemId"]
    error.diagnostic.update(source="component_revision_invalid", planItemIndex=entry_index)


def _shape(value, schema, *, path="$"):
    """Validate declared fragment structure; semantic authorization remains whole-batch."""
    if not schema or not (set(schema) - {"description", "title"}):
        _json(value)
        return
    if "const" in schema and (type(value) is not type(schema["const"]) or value != schema["const"]):
        raise _IRStructureInvalid(path, "frozen_value")
    if "enum" in schema and not any(type(value) is type(option) and value == option for option in schema["enum"]):
        raise _IRStructureInvalid(path, "unauthorized_value")
    if "oneOf" in schema or "anyOf" in schema:
        branches = schema.get("oneOf", schema.get("anyOf"))
        matches, failures = 0, []
        for branch in branches:
            try:
                _shape(value, branch, path=path)
                matches += 1
            except (Rejected, ValueError, TypeError) as error:
                if _union_branch_selected(value, branch):
                    failures.append(error)
        if not matches:
            if len(failures) == 1 and isinstance(failures[0], (_IRStructureInvalid, _UndeclaredSlots)):
                raise failures[0]
            raise _IRStructureInvalid(path, "union_no_match")
        if "oneOf" in schema and matches != 1:
            raise _IRStructureInvalid(path, "union_ambiguous")
        if not set(schema) - {"oneOf", "anyOf", "description", "title"}:
            return
    if isinstance(value, dict):
        if schema.get("type") not in (None, "object"):
            raise _IRStructureInvalid(path, "invalid_value")
        properties = schema.get("properties", {})
        if (("minProperties" in schema and len(value) < schema["minProperties"])
                or ("maxProperties" in schema and len(value) > schema["maxProperties"])):
            raise _IRStructureInvalid(path, "object_size")
        missing = set(schema.get("required", [])) - set(value)
        if missing:
            raise _IRStructureInvalid(path, "missing_required", missing=missing)
        if schema.get("additionalProperties") is False and set(value) - set(properties):
            unknown = set(value) - set(properties)
            key = next(key for key in value if key in unknown)
            location = _safe_ir_path(path)
            if key in _PLAN_DIAGNOSTIC_KEYS:
                location += f".{key}"
            if path.startswith("form.work.plan.slots"):
                location = "form.work.plan.slots" + location[1:]
            raise _UndeclaredSlots(location, unknown, properties)
        for key, child in value.items():
            if key in properties:
                _shape(child, properties[key], path=f"{path}.{key}")
    elif isinstance(value, list):
        if schema.get("type") not in (None, "array"):
            raise _IRStructureInvalid(path, "invalid_value")
        if (("minItems" in schema and len(value) < schema["minItems"])
                or ("maxItems" in schema and len(value) > schema["maxItems"])):
            raise _IRStructureInvalid(path, "array_size")
        if schema.get("uniqueItems") and len({json.dumps(child, sort_keys=True) for child in value}) != len(value):
            raise _IRStructureInvalid(path, "duplicate_items")
        for index, child in enumerate(value):
            _shape(child, schema.get("items", {}), path=f"{path}[{index}]")
    else:
        constraints = {key: child for key, child in schema.items() if key not in {"oneOf", "anyOf"}}
        try:
            validate_schema(value, constraints)
        except Rejected as error:
            if error.code != "INVALID_VALUE":
                raise
            raise _IRStructureInvalid(path, "invalid_value") from error


def _confirmed_option_state_matches(item, patch, expected, host):
    if item.get("operation") != "property_changes" or not isinstance(expected, (list, Mapping)):
        return False
    expected_items = expected.get("dataSource") if isinstance(expected, Mapping) else expected
    if (not isinstance(expected_items, list)
            or not all(isinstance(option, Mapping) and {"primaryKey", "value", "label"} <= set(option)
                       for option in expected_items)):
        return False
    node = node_index(host["currentSchema"])[item["node_id"]]
    rules = get_component_rules(item["component_name"])
    try:
        from .properties import _definition
        definition = _definition(node, "options", host["capabilities"], host)
        after = rules.after(node, "options", "set", {"value": patch}, definition)
        candidate = deepcopy(node)
        rules.simulate(candidate, "options", after)
    except (Rejected, ValueError, TypeError, KeyError):
        return False
    current = candidate.get("props", {}).get("options")
    current_items = current.get("dataSource") if isinstance(current, Mapping) else current
    if not isinstance(current_items, list) or len(current_items) != len(expected_items):
        return False
    current_by_key = {option.get("primaryKey"): option for option in current_items if isinstance(option, Mapping)}
    expected_by_key = {option["primaryKey"]: option for option in expected_items}
    if (len(current_by_key) != len(current_items) or len(expected_by_key) != len(expected_items)
            or set(current_by_key) != set(expected_by_key)):
        return False
    for key, option in expected_by_key.items():
        actual = current_by_key[key]
        for prop in ("value", "label", "disabled", "activeKey", "color"):
            if prop in option and (prop not in actual or type(actual[prop]) is not type(option[prop])
                                   or actual[prop] != option[prop]):
                return False
    return True


def _merge_creation_values(left, right):
    if type(left) is not type(right):
        raise ValueError("同一新增配置存在类型或数值冲突，不能覆盖明确值。")
    if isinstance(left, dict):
        merged = deepcopy(left)
        for key, value in right.items():
            merged[key] = _merge_creation_values(merged[key], value) if key in merged else deepcopy(value)
        return merged
    if isinstance(left, list):
        if json.dumps(left, sort_keys=True, allow_nan=False) == json.dumps(right, sort_keys=True, allow_nan=False):
            return deepcopy(left)
    elif left == right:
        return deepcopy(left)
    raise ValueError("同一新增配置存在冲突的明确值，不能合并或省略要求。")


def _creation_member_paths(schema):
    paths = set()
    for key, child in schema.get("properties", {}).items():
        if key in {"__proto__", "prototype", "constructor"}:
            continue
        paths.add((key,))
        paths.update((key, *path) for path in _creation_member_paths(child))
    for branch in (*schema.get("anyOf", []), *schema.get("oneOf", [])):
        paths.update(_creation_member_paths(branch))
    return sorted(paths)


def _creation_mapped_value(value, path):
    for key in reversed(path):
        value = {key: value}
    return deepcopy(value)


def _normalize_creation_slots(slots, item, schema):
    """Relocate registered semantics only when the current menu declares a unique destination."""
    if not isinstance(slots, dict):
        return
    from .creation import BASIC_PROPERTIES
    declared = schema.get("properties", {})
    semantic = declared.get("properties", {}).get("properties", {})
    raw = declared.get("props", {}).get("properties", {})
    if (item.get("component_name") == "NumberPicker" and "numericRange" in semantic
            and isinstance(slots.get("properties"), dict)):
        properties = slots["properties"]
        range_values = {key: properties[key] for key in ("numericRange", *RANGE_PANEL_PROPERTIES)
                        if key in properties}
        if range_values:
            normalized = numeric_range_from_panel_values(range_values)
            for key in range_values:
                properties.pop(key, None)
            properties["numericRange"] = normalized
    destinations = {prop: ("", prop) for prop in BASIC_PROPERTIES if prop in declared}
    destinations.update({prop: ("properties", prop) for prop in semantic})
    for key in raw:
        destinations.setdefault(_item_property(item, key), ("props", key))
    sources = []
    for key, value in list(slots.items()):
        if key in {"props", "properties"}:
            if isinstance(value, dict):
                sources.extend((key, prop, child) for prop, child in list(value.items()))
        else:
            sources.append(("", key, value))
    aligned = {entry["source"]: entry for entry in item.get("planPropertyAlignment", [])}
    values = {}
    for bucket, key, value in sources:
        prop = _item_property(item, key)
        mapping = aligned.get(prop)
        if mapping:
            prop = mapping["property"]
            value = _creation_mapped_value(value, mapping.get("path", []))
        if (item.get("component_name") == "Input" and "formatValidation" in semantic
                and key in {"format", "formatMessage"}):
            value = _creation_mapped_value(value, ["format" if key == "format" else "message"])
            prop = "formatValidation"
        destination = destinations.get(prop)
        if destination is None:
            continue
        value = _item_requirement_value(item, prop, value)
        values[prop] = _merge_creation_values(values[prop], value) if prop in values else deepcopy(value)
        source = slots if not bucket else slots[bucket]
        del source[key]
        if bucket and not source:
            slots.pop(bucket)
    for prop, value in values.items():
        target_bucket, target_key = destinations[prop]
        target = slots if not target_bucket else slots.setdefault(target_bucket, {})
        if not isinstance(target, dict):
            raise ValueError("新增属性配置必须是对象，不能覆盖非法原值。")
        target[target_key] = value


def _coalesce_creation_fragments(entries, item, schema):
    fields = [entry for entry in entries if entry["capability"] == "form.field.define"]
    if len(fields) < 2:
        return entries
    merged = {}
    for entry in fields:
        if set(entry) != {"capability", "slots"}:
            raise ValueError("新增字段片段只能包含capability和slots。")
        slots = entry["slots"]
        _normalize_creation_slots(slots, item, schema)
        try:
            _shape(slots, schema)
        except _IRStructureInvalid as error:
            error.set_context(item.get("component_name"), _shape_property(error.diagnostic["path"]))
            error.diagnostic.update(itemId=item["itemId"], source="component_fragment_scope_mismatch")
            raise
        for key in ("label", "component_name", "name"):
            if key in slots and item.get(key) is not None and slots[key] != item[key]:
                raise ValueError("当前配置片段包含其他字段；文档复合项须先按澄清回答拆成独立字段骨架，不能在当前组件中夹带新增。")
        merged = _merge_creation_values(merged, slots)
    result = []
    for entry in entries:
        if entry["capability"] != "form.field.define":
            result.append(entry)
        elif not any(child["capability"] == "form.field.define" for child in result):
            result.append({"capability": "form.field.define", "slots": merged})
    return result


def _validate_fragment(ir, item, group, host, group_index, menu, *, repair_baseline=None):
    if not isinstance(ir, dict) or set(ir) != {"plan_items"} or not isinstance(ir["plan_items"], list) or not ir["plan_items"]:
        raise ValueError("当前组件片段必须且只能包含非空plan_items，不输出最终提案。")
    if any(not isinstance(entry, dict) or not isinstance(entry.get("capability"), str)
           for entry in ir["plan_items"]):
        raise ValueError("组件片段的capability必须是已登记能力名称。")
    _validate_fragment_children(ir, item, group, host, menu)
    if repair_baseline is not None and item["operation"] == "property_changes":
        get_component_rules(item["component_name"]).protect_property_repairs(ir, repair_baseline, item, group)
    schemas = {entry["capability"]: entry["slots_schema"] for entry in menu}
    entries = _clarification_entries(ir["plan_items"], schemas)
    states = [entry for entry in entries if isinstance(entry, dict) and str(entry.get("capability", "")).startswith("proposal.")]
    for index, entry in enumerate(entries):
        if isinstance(entry, dict) and entry.get("capability") == "proposal.no_change" and item["operation"] != "no_change":
            raise _RequiredChangeMissing(index, schemas)
    if states:
        if len(states) != 1 or states[0]["capability"] not in schemas:
            raise ValueError("当前组只能有一个明确的未完成状态。")
        if states[0]["capability"] != "proposal.needs_clarification" and len(entries) != 1:
            if states[0]["capability"] == "proposal.unsupported":
                if item["operation"] == "create" and all(
                        entry is states[0] or entry["capability"] == "form.field.define"
                        for entry in entries):
                    entries = [states[0]]
                else:
                    raise ValueError("proposal.unsupported不能与组件配置片段混合；请单独拒绝整个工作项，或在规划阶段分离独立未支持需求。")
            else:
                raise ValueError("proposal.no_change不能夹带组件配置片段。")
    if item["operation"] == "create" and "form.field.define" in schemas:
        entries = _coalesce_creation_fragments(entries, item, schemas["form.field.define"])
    validated_values = {}
    if not states and item["operation"] == "property_changes":
        provided = {entry["slots"]["property"] for entry in entries
                    if isinstance(entry.get("slots"), dict)
                    and isinstance(entry["slots"].get("property"), str)}
        known = _known_values(item)
        frozen = {entry["property"]: entry for entry in item.get("frozenOperations", [])}
        for prop in item.get("resolvedPlanProperties", []):
            if prop in group and prop not in provided:
                slots = frozen[prop] if prop in frozen else {"node_id": item["node_id"],
                    "property": prop, "operation": "set", "value": deepcopy(known[prop])}
                entries.append({"capability": "form.property.change", "slots": deepcopy(slots)})
    if item["operation"] == "property_changes":
        validated_values = get_component_rules(item["component_name"]).prepare_property_fragment(
            entries, item, group, node_index(host["currentSchema"]).get(item.get("node_id")))
    seen = set()
    for entry_index, entry in enumerate(entries):
        if not isinstance(entry, dict) or set(entry) != {"capability", "slots"} or entry["capability"] not in schemas:
            raise ValueError("片段包含其他组件或当前工作组未注册的能力。")
        capability, slots = entry["capability"], entry["slots"]
        if capability == "form.convert_component" and item.get("target_component_name"):
            path = f"$.plan_items[{entry_index}].slots.payload"
            if not isinstance(slots, dict):
                raise ConversionInputError(path.rsplit(".", 1)[0], slots, "object", "slots必须为对象")
            slots["payload"] = normalize_conversion_fragment(slots.get("payload"), item, host, group,
                schemas[capability]["properties"]["payload"], path=path)
        if capability == "form.field.define":
            _normalize_creation_slots(slots, item, schemas[capability])
        try:
            shape_schema, shape_slots = schemas[capability], slots
            if (capability == "form.property.change" and isinstance(slots, dict)
                    and slots.get("property") in validated_values):
                # Metadata is checked against the snapshot; validate editable values without altering the IR.
                shape_slots = {**slots, "value": validated_values[slots["property"]]}
            if capability == "form.convert_component" and item.get("target_component_name"):
                shape_schema = deepcopy(shape_schema)
                shape_schema["properties"]["payload"] = {}  # Validated above against the same value contract.
            _shape(shape_slots, shape_schema)
        except _IRStructureInvalid as error:
            error.set_context(item.get("component_name"), _shape_property(error.diagnostic["path"]))
            error.diagnostic.update(itemId=item["itemId"], groupIndex=group_index,
                                    source="component_fragment_scope_mismatch")
            raise
        if (capability == "proposal.unsupported" and item["operation"] == "create"
                and slots["code"] in {"UNSUPPORTED_COMPONENT", "MISSING_COMPONENT_CATALOG",
                                      "MISSING_WRITABLE_PROPS", "MISSING_CREATION_CORE_PROPS"}):
            availability = creation_availability(item["component_name"], host)
            if availability["supported"]:
                raise _CreationRefusalMismatch(item)
            slots.update(code=availability["code"], summary=availability["reason"])
        if capability == "form.update_form_config":
            from .form_config import definition as form_config_definition
            changes = slots.get("payload", {}).get("changes", {})
            if isinstance(changes, Mapping) and len(changes) == 1:
                prop, value = next(iter(changes.items()))
                rule = form_config_definition(prop, host)
                _json(value)
                try:
                    validate_schema(value, rule["valueSchema"])
                except Rejected as error:
                    if error.code == "INVALID_VALUE":
                        known = _known_values(item)
                        if prop in known:
                            try:
                                validate_schema(known[prop], rule["valueSchema"])
                            except Rejected as known_error:
                                if known_error.code != "INVALID_VALUE":
                                    raise
                            else:
                                changes[prop] = deepcopy(known[prop])
                                continue
                        raise _FormConfigValueNeedsClarification(prop, known.get(prop, value)) from error
                    raise
        if capability == "form.field.define":
            if len(entries) - len(states) != 1:
                raise ValueError("当前新增字段的配置组不能夹带其他组件操作。")
            from .creation import BASIC_PROPERTIES
            rules = get_component_rules(item["component_name"])
            frozen = {key: item[key] for key in ("label", "component_name", "name")
                      if group_index == 0 and item.get(key) is not None}
            frozen.update({prop: value for prop, value in _known_values(item).items() if prop in group})
            present = (set(slots) | set(slots.get("properties", {}))
                       | {rules.canonical_property(key) for key in slots.get("props", {})})
            # Restore only omitted frozen values; supplied values still face conflict and duplicate checks.
            for prop, value in frozen.items():
                if prop not in present:
                    bucket = slots if prop in BASIC_PROPERTIES or prop == "component_name" else slots.setdefault("properties", {})
                    bucket[prop] = deepcopy(value)
            _shape(slots, schemas[capability])
            for key in ("label", "component_name"):
                if key in slots and item.get(key) is not None and slots[key] != item[key]:
                    raise ValueError("当前组件片段改写了骨架已明确的标题或类型。")
            if item.get("name") and slots.get("name", item["name"]) != item["name"]:
                raise ValueError("片段改写了明确的新增数据库字段名称。")
            if "name" in slots and not item.get("name"):
                frozen_name = item.get("field", {}).get("name")
                if slots["name"] != frozen_name:
                    raise ValueError("未明确的数据库字段名称由Python稳定生成，模型不能自行命名。")
            if set(slots.get("properties", {})) - set(group):
                raise ValueError("新增属性越出当前组件工作组。")
            raw_props = slots.get("props", {})
            rules = get_component_rules(item["component_name"])
            for key in raw_props:
                semantic = rules.canonical_property(key)
                if semantic not in group and key not in {"label", "name", "required", "placeholder", "options"}:
                    raise ValueError("原始新增props越出当前组件配置组。")
            seen.update(slots.get("properties", {}))
            seen.update(key for key in ("label", "name", "required", "placeholder", "options") if key in slots and key in group)
            seen.update(rules.canonical_property(key) for key in raw_props if rules.canonical_property(key) in group)
        elif capability in {"form.property.change", "form.property.query"}:
            if slots.get("node_id") != item["node_id"] or slots.get("property") not in group:
                raise ValueError("片段目标或属性越出当前组件工作组。")
            if slots["property"] in seen:
                raise ValueError("当前工作组重复配置同一语义属性。")
            seen.add(slots["property"])
            if slots.get("operation") == "copy" and not any(
                    reference["node_id"] == slots.get("source_node_id") and reference["property"] == slots.get("source_property")
                    for reference in item.get("references", [])):
                raise ValueError("复制来源不属于冻结的真实来源范围。")
        elif capability == "form.update_form_config":
            changes = slots.get("payload", {}).get("changes", {})
            if not isinstance(changes, Mapping) or len(changes) != 1 or set(changes) - set(group):
                raise ValueError("容器配置必须每条一个当前工作组语义键。")
            seen.update(changes)
        elif capability in {"form.component.describe", "form.property.undo"}:
            if len(entries) != 1:
                raise ValueError("专用只读或撤销项目不能夹带其他操作。")
            if capability == "form.component.describe":
                if item.get("component_name") and slots.get("component_name") != item["component_name"]:
                    raise ValueError("说明组件越出骨架范围。")
                if slots.get("node_id") and slots["node_id"] != item.get("node_id"):
                    raise ValueError("说明目标越出骨架范围。")
                if group and slots.get("property") not in group:
                    raise ValueError("说明属性越出骨架范围。")
        elif not capability.startswith("proposal."):
            from .host import target_node_id
            payload = slots.get("payload", {})
            target_id = target_node_id(payload, host)
            if target_id != item.get("node_id"):
                raise ValueError("生命周期动作越出本次固定目标。")
            if item.get("target_component_name"):
                if capability != "form.convert_component":
                    raise ValueError("转换工作项不能改用其他生命周期动作。")
                seen.update(payload["props"])
            elif capability == "form.update_component":
                seen.update(_item_property(item, prop) for prop in slots["payload"].get("changes", {}))
            elif capability == "form.update_component_options" and "options" in slots["payload"]:
                seen.add("options")
    missing = set(group) - seen
    if item["operation"] == "create" and group_index == 0:
        if item["component_name"] in OPTION_COMPONENTS:
            missing.discard("options")  # Native field collection must ask for real missing options.
        if requires_name(item["component_name"]) and not item.get("name") and "name" not in _known_values(item):
            missing.discard("name")  # Python assigns an unnamed field after its business title is complete.
    if not states and missing and item["operation"] == "create":
        from .creation import BASIC_PROPERTIES
        from .host import writable_props
        schema = schemas["form.field.define"]["properties"]
        allowed = set(schema.get("properties", {}).get("properties", {}))
        if group_index == 0:
            allowed.update((BASIC_PROPERTIES - {"name"}) & set(schema) & set(writable_props(
                item["component_name"], host["capabilities"], creation=True, context=host)))
        if missing <= allowed:
            rules = get_component_rules(item["component_name"])
            labels = "、".join(rules.property_metadata(prop).get("label", prop) for prop in group if prop in missing)
            states = [{"capability": "proposal.needs_clarification", "slots": {
                "summary": "当前组件仍缺少业务配置，尚未完成。",
                "question": f'请补充“{item["label"]}”的{labels}。'}}]
            entries = states + entries
    if item.get("target_component_name"):
        from .conversion import CONVERSION_QUESTIONS
        missing.difference_update(CONVERSION_QUESTIONS.get(item["target_component_name"], {}))
    if (not states and item["operation"] == "form_actions" and item.get("capability")
            and not any(entry["capability"] == item["capability"] for entry in entries)):
        raise ValueError("当前组件片段遗漏已明确的生命周期动作，不能仅交付其他配置。")
    if item["operation"] == "form_config":
        known = _known_values(item)
        for entry in entries:
            if entry["capability"] != "form.update_form_config":
                continue
            changes = entry["slots"]["payload"]["changes"]
            for prop in set(changes) & set(group) & set(known):
                from .form_config import definition as form_config_definition
                try:
                    validate_schema(known[prop], form_config_definition(prop, host)["valueSchema"])
                except Rejected as error:
                    if error.code != "INVALID_VALUE":
                        raise
                else:
                    changes[prop] = deepcopy(known[prop])
    known = _known_values(item)
    actual = {}
    for entry in entries:
        slots = entry["slots"]
        if entry["capability"] == "form.field.define":
            actual.update({key: value for key, value in slots.items() if key in {"label", "name", "required", "placeholder", "options"}})
            actual.update(slots.get("properties", {}))
            rules = get_component_rules(item["component_name"])
            actual.update({rules.canonical_property(key): value for key, value in slots.get("props", {}).items()})
        elif entry["capability"] == "form.update_form_config":
            actual.update(slots["payload"]["changes"])
        elif entry["capability"] == "form.convert_component":
            actual.update(slots["payload"].get("props", {}))
        elif entry["capability"] == "form.property.change":
            if slots["property"] in known and slots.get("operation") != "set":
                raise ValueError("片段不能用其他操作替换已冻结的明确值。")
            if slots.get("operation") == "set":
                prop = slots["property"]
                if "value" in slots:
                    slots["value"] = _item_requirement_value(item, prop, slots["value"])
                if prop == "defaultValue" and prop in known and "value" in slots and _uses_snapshot_option_labels(item):
                    node = node_index(host["currentSchema"])[item["node_id"]]
                    slots["value"] = resolve_default_option(node, slots["value"], prefer_value=True)
                actual[prop] = slots.get("value")
            frozen = next((entry for entry in item.get("frozenOperations", [])
                           if entry["property"] == slots["property"]), None)
            if frozen is not None and not _same_requirement_value(frozen, slots):
                if (frozen.get("operation") != "set" or slots.get("operation") != "set"
                        or _confirmed_values_frozen(item, host)):
                    raise ValueError("回答不能改写已保存字段的配置操作或真实来源。")
    if _number_range_edit(item) and RANGE_PANEL_PROPERTIES.intersection(known):
        # Confirmed panel values remain constraints on the generated compound value.
        for entry in entries:
            if entry["capability"] != "form.property.change" or entry["slots"]["property"] != "numericRange":
                continue
            slots = entry["slots"]
            if slots["operation"] == "set" and isinstance(slots.get("value"), Mapping):
                actual.update(range_panel_values(slots["value"]))
            elif slots["operation"] in {"clear", "reset"}:
                actual.update(range_panel_values({}))
            if (slots["operation"] not in {"set", "clear", "reset"}
                    or RANGE_PANEL_PROPERTIES.intersection(known) - actual.keys()):
                raise ValueError("生成片段遗漏已冻结的数值边界或提示。")
    for prop in set(known) & set(actual):
        if not _same_requirement_value(known[prop], actual[prop]):
            if prop == "options" and item["operation"] == "property_changes":
                if _confirmed_option_state_matches(item, actual[prop], known[prop], host):
                    continue
                raise ValueError("生成片段中的选择项与明确的完整选项状态不一致。")
            if _confirmed_values_frozen(item, host):
                raise ValueError(f"生成片段改写已保存字段中冻结的明确值：{prop}。")
            if prop in item.get("resolvedPlanProperties", []):
                raise ValueError(f"生成片段改写当前字段中冻结的明确值：{prop}。")
    if not states and missing and item["operation"] in {
            "create", "property_changes", "property_query", "form_config", "form_actions"}:
        error = _FragmentMissing(item, group_index, missing, seen)
        error.entries = deepcopy(entries)
        raise error
    return _json(sorted(entries, key=lambda entry: not entry["capability"].startswith("proposal.")))


def _make_pending(item, component_index, group_index, entries, host=None):
    states = [entry for entry in entries if entry["capability"].startswith("proposal.")]
    candidates = [entry for entry in entries if not entry["capability"].startswith("proposal.")]
    if candidates:
        values = {}
        for entry in candidates:
            slots = entry["slots"]
            if entry["capability"] == "form.field.define":
                values.update({key: value for key, value in slots.items() if key in {"label", "required", "placeholder"}})
                if slots.get("options"):
                    values["options"] = slots["options"]
                values.update(slots.get("properties", {}))
                rules = get_component_rules(item["component_name"])
                values.update({rules.canonical_property(key): value for key, value in slots.get("props", {}).items()})
            elif entry["capability"] == "form.update_form_config":
                values.update(slots["payload"]["changes"])
            elif entry["capability"] == "form.property.change":
                frozen = item.setdefault("frozenOperations", [])
                if not any(_same_requirement_value(slots, previous) for previous in frozen):
                    previous = next((previous for previous in frozen
                                     if previous["property"] == slots["property"]), None)
                    if previous is not None:
                        if (previous.get("operation") != "set" or slots.get("operation") != "set"
                                or _confirmed_values_frozen(item, host)):
                            raise ValueError("当前回答不能改写已保存字段的配置操作或真实来源。")
                        frozen[frozen.index(previous)] = deepcopy(slots)
                    else:
                        frozen.append(deepcopy(slots))
                if slots.get("operation") == "set":
                    prop = slots["property"]
                    if prop == "options" and host is not None and _confirmed_option_state_matches(
                            item, slots["value"], _known_values(item).get(prop), host):
                        continue
                    values[prop] = slots["value"]
        _freeze_values(item, values, host)
    return {"component": component_index, "group": group_index, "entries": states + candidates,
            **({"needsInterpretation": True} if states and states[0]["slots"].get("clarification_kind") == "other" else {}),
            **({"candidateEntries": deepcopy(candidates)} if states and candidates else {})}


def _independently_unsupported(data):
    return [{key: deepcopy(item.get(key)) for key in ("label", "node_id", "requirements")}
            for item in data["items"] if item["operation"] == "unsupported" and item.get("independent")]


async def _generate_group(context, data, host, component_index, domain_rule):
    try:
        item = data["items"][component_index]
        group_index = item["completedGroups"]
        if not 0 <= group_index < len(item["groups"]):
            raise ValueError("缺少前序已完成组件检查点，不能跳过或重新生成。")
        group = item["groups"][group_index]
        if item["operation"] in {"unsupported", "no_change"}:
            data["pending"] = {"component": component_index, "group": group_index, "entries": [{
                "capability": "proposal." + item["operation"], "slots": {"summary": item["requirements"],
                **({"code": "UNSUPPORTED_COMPONENT_REQUIREMENT"} if item["operation"] == "unsupported" else {})}}]}
            return _completed(data)
        if item.get("duplicateDecision") and item["operation"] == "property_changes":
            known = _known_values(item)
            if group and all(prop in known for prop in group):
                entries = set_entries(item["node_id"], {prop: known[prop] for prop in group})
                menu, _ = _menu(item, group, host, group_index)
                entries = _validate_fragment({"plan_items": entries}, item, group, host, group_index, menu)
                data["pending"] = _make_pending(item, component_index, group_index, entries, host)
                return _completed(data, "已整理同名字段的明确配置，等待校验。")
        if "seed" in item:
            seed = deepcopy(item["seed"])
            seed.pop("client_ref", None)
            seed["properties"] = {key: value for key, value in seed.get("properties", {}).items() if key in group}
            if not seed["properties"]:
                seed.pop("properties")
            if group_index:
                seed = {"properties": seed.get("properties", {})}
            data["pending"] = {"component": component_index, "group": group_index,
                               "entries": [{"capability": "form.field.define", "slots": seed}]}
            return _completed(data, "已从冻结的真实XLSX需求读取当前组件配置。")
        menu, scope = _menu(item, group, host, group_index)
        repair_entries = []
        partial_entries = []
        repair_baseline, fill_baseline = {}, {}

        def compile_fragment(ir, *, direct):
            try:
                if not direct:
                    _check_current(context, data)
                    ir = _assemble_fragment_fills(ir, item, group, host, baseline=fill_baseline)
                if repair_entries and isinstance(ir, dict) and isinstance(ir.get("plan_items"), list):
                    ir = deepcopy(ir)
                    preserved = {entry["slots"]["property"]: entry for entry in repair_entries}
                    additions, seen = [], set()
                    for entry in ir["plan_items"]:
                        if not isinstance(entry, dict) or not isinstance(entry.get("slots"), dict):
                            raise ValueError("定向修复片段结构无效。")
                        prop = entry["slots"].get("property")
                        if isinstance(prop, str):
                            if prop in seen:
                                raise ValueError("当前工作组重复配置同一语义属性。")
                            seen.add(prop)
                            if prop in preserved:
                                if not _same_requirement_value(entry, preserved[prop]):
                                    raise ValueError("定向修复不能改写此前已校验的配置。")
                                continue
                        additions.append(entry)
                    ir["plan_items"] = [*deepcopy(repair_entries), *additions]
                entries = _validate_fragment(ir, item, group, host, group_index, menu,
                    repair_baseline=repair_baseline)
                # Only local construction owns this task's state. Model repairs can call us repeatedly.
                updated = data if direct else deepcopy(data)
                updated["pending"] = _make_pending(updated["items"][component_index], component_index, group_index, entries, host)
                return _completed(updated, f"已生成第{component_index + 1}个组件的当前配置片段，尚未交付确认。")
            except _FormConfigValueNeedsClarification as error:
                updated = data if direct else deepcopy(data)
                current_item = updated["items"][component_index]
                question, choices = _form_config_clarification(current_item, error.property, error.value, host)
                summary = ("背景颜色尚未转换为宿主支持的色值。" if error.property == "backgroundColor"
                           else f"表单的“{error.property}”配置需要进一步确认。")
                slots = {"summary": summary, "question": question, "clarification_kind": "other"}
                if choices:
                    slots["choices"] = choices
                updated["pending"] = _make_pending(current_item, component_index,
                    group_index, [{"capability": "proposal.needs_clarification", "slots": slots}], host)
                if error.property == "backgroundColor":
                    updated["pending"]["formConfigValue"] = error.property
                else:
                    updated["pending"]["unresolvedProposal"] = {
                        "question": question, "summary": slots["summary"], "choices": choices}
                    updated["pending"]["formConfigIssue"] = {"property": error.property}
                return _completed(updated, "表单配置值需要澄清，等待用户补充业务设置。")
            except _FragmentMissing as error:
                partial_entries[:] = error.entries
                return _failed(error, "component_fragment_scope_mismatch")
            except _CreationRefusalMismatch as error:
                return _failed(error, "component_creation_refusal_mismatch")
            except (Rejected, ValueError, TypeError, KeyError) as error:
                if isinstance(error, (_UndeclaredSlots, _IRStructureInvalid)):
                    error.diagnostic.update(itemId=item["itemId"], componentName=item["component_name"],
                                            groupIndex=group_index)
                return _failed(error, "component_fragment_scope_mismatch")

        entries = structured_entries(item, group, group_index, _known_values(item), host=host)
        if entries is not None:
            return compile_fragment({"plan_items": entries}, direct=True)

        target = data.get("target")
        if (item["operation"] == "form_actions" and item.get("capability") == "form.move_component"
                and len(data["items"]) == 1 and data.get("request_intent") == "field_change"
                and data.get("mode") == "append" and not item["properties"] and not item["confirmed"]
                and isinstance(target, dict) and set(target) == {"kind", "anchorNodeId", "position"}
                and target["kind"] == "relative" and target["position"] in ("before", "after")
                and all(ref["node_id"] == target["anchorNodeId"] for ref in item.get("references", []))):
            nodes = node_index(host["currentSchema"])
            node_id = item["node_id"]
            node = nodes.get(node_id)
            if not node or (item["label"] and item["label"] != node.get("props", {}).get("label")):
                raise ValueError("移动源与当前画布字段不一致，不能改移其他字段。")
            # Keep even a stale anchor so the compiler requests clarification instead of silently retargeting.
            return compile_fragment({"plan_items": [{"capability": item["capability"],
                "slots": {"payload": {"nodeId": node_id, "target": deepcopy(target)}}}]}, direct=True)

        if (item["operation"] == "form_actions" and item.get("capability") == "form.remove_component"
                and not group and not item.get("references")):
            node_id = item["node_id"]
            node = node_index(host["currentSchema"]).get(node_id)
            if not node or (item["label"] and item["label"] != node.get("props", {}).get("label")):
                raise ValueError("删除目标与当前画布字段不一致，不能改删其他字段。")
            return compile_fragment({"plan_items": [{"capability": item["capability"],
                "slots": {"payload": {"nodeId": node_id}}}]}, direct=True)

        def compiler(ir, _context):
            return compile_fragment(ir, direct=False)

        visible = _visible_host(host, scope, item)
        from .property_generation import property_group_rules
        property_rules = property_group_rules(scope) if item["operation"] == "property_changes" else []
        requirement_input = model_requirement_input(data, item)
        model_item = _native_work_item(item)
        request = dict(purpose="component_generation", request_profile="existing_properties" if property_rules else "general",
            include_conversation_context="shared_requirements" not in data,
            task="仅生成当前组件当前配置组的内部IR；每次独立处理一个组件，不重新生成整个表单。",
            input_data={**requirement_input, "component_work": {
                "itemId": item["itemId"], "label": item["label"], "component_name": item["component_name"],
                "node_id": item["node_id"], "operation": item["operation"], "requirements": item["requirements"],
                **({"target_component_name": item["target_component_name"]}
                   if item.get("target_component_name") else {}),
                "properties": group, "confirmed": model_item["confirmed"], "completed_fragments": item["fragments"],
                "completed_field": item.get("field"),
                "skipped_properties": deepcopy(item.get("skippedProperties", []))},
                "host_context": visible,
                "independently_unsupported": _independently_unsupported(data)},
            allow_plan_items=True, max_plan_items=max(2, len(group) + 1),
            allowed_capabilities=_native_fragment_menu(menu, item, group, host),
            compiler=compiler, output_type="internal", prompt_rules=[domain_rule, _NATIVE_CHILDREN_RULE, _CONVERSATION_RULE, _CLARIFICATION_RULE, _INDEPENDENT_REQUIREMENTS_RULE, _MOVEMENT_RULE,
                *([_MOVE_FRAGMENT_RULE] if _may_move(item) else []),
                *property_rules,
                *([CONVERSION_FRAGMENT_RULE] if item.get("target_component_name") else []),
                "新增使用当前组件create及form.field.define授权，不使用已有字段properties授权，也不要求画布先有该组件。不能把没有原始form.add_component菜单说成组件不可用；真实不支持的属性或值须给出具体约束原因，不冒充组件缺失。",
                "只输出{plan_items:[{capability,slots}]}。菜单没有proposal.begin；不要输出它、最终form_proposal、actions或其他组件。当前requirements与shared_requirements（如有）共同保留完整任务约束；未提供shared_requirements时另保留原文，不授权处理其他骨架项或无关字段。仅写当前properties，不把依赖读取自动变成额外写入。",
                "新增首组使用一个form.field.define部分字段；同一字段的兼容配置片段由Python合并，不表示可以新增其他字段。文档复合项应在规划澄清后拆为独立骨架，当前只处理itemId对应的一个真实字段，不重复生成拆分后的其他字段。client_ref由Python稳定分配，不输出client_ref。基础label/name/required/placeholder/options只放slots同名槽位，不能放入properties或props；扩展properties只能使用菜单中真实声明的语义键和值约束，不在多个位置重复写同一配置。标题和具体类型已知时必须原样保留，未知留空交原生业务补齐；不能猜required=false、真实options或复杂默认值。name仅明确数据库字段名称时原样提供，否则Python按最终标题生成。后续组仅form.field.define.slots.properties片段，不新增第二个字段、不改已完成值。",
                "已有节点每个当前属性一条form.property.change，固定node_id；copy只使用本轮明确加载的真实source_node_id/source_property。复合语义不能拆底层叶子或任意切组，属性依赖在当前组或前序配置；全部完成后才使用完整最新宿主整批校验。",
                _DEFAULT_VALUE_RULE,
                *(["本批次统一设置必填时，Python已跳过不支持或未获授权的字段；跳过项列在skipped_properties。不得为这些字段生成动作、改写其授权状态或因此拒绝其他可执行配置。"]
                  if item.get("skippedProperties") else []),
                _COMPONENT_IR_STATUS_RULE,
                "保留当前组件requirements中的全部明确配置，不静默遗漏；只询问当前组件真正缺失的业务值，用proposal.needs_clarification.question及可选choices。已明确值不重复问或改写；不问JSON或内部键。",
                "已有选择字段的默认值优先使用confirmed中已解析的真实保存值；不得按选项顺序猜码、更改选项或重编码。新增选择组件使用真实选项名称和唯一数字字符串编码，Python负责最终编码与默认项同步；不迁移生产记录。",
                "描述、查询、撤销、生命周期、容器配置仍用原受控能力与真实授权，不改成新增。" ])
        for attempt in range(2):
            result = _envelope(await traced_generate(context, **request))
            _check_current(context, data)
            missing = next((entry for entry in result.get("diagnostics", [])
                            if entry.get("code") == "FORM_COMPONENT_FRAGMENT_MISSING"), None)
            if (not attempt and result.get("status") != "completed"
                    and result.get("error_code") == "component_fragment_scope_mismatch"
                    and item["operation"] == "property_changes" and missing
                    and missing.get("missingProperties") and not missing.get("unknownPropertyCount")):
                preview = compile_form_proposal(_component_ir(data, item, partial_entries), host,
                    preserve_unspecified_properties=True)["output"]["form_proposal"]
                if preview.get("status") == "unsupported":
                    break
                repair_entries[:] = deepcopy(partial_entries)
                request = {**request, "input_data": {**request["input_data"], "fragment_repair": deepcopy(missing)},
                    "prompt_rules": [*request["prompt_rules"],
                        "上一片段遗漏fragment_repair.missingProperties中的明确配置。仅补当前组遗漏项；"
                        "此前合法片段由Python保留，不得改写其值、操作或目标。缺少真实业务值时返回问题澄清，"
                        "不得猜值、删要求、改用底层存储键或扩大授权；修复结果仍完整校验，仅允许本次定向修复。"]}
                continue
            if result.get("error_code") != "component_creation_refusal_mismatch" or attempt:
                break
            request = {**request, "input_data": {**request["input_data"], "creation_refusal_correction": {
                "componentName": item["component_name"], **creation_availability(item["component_name"], host)}},
                "prompt_rules": [*request["prompt_rules"],
                    "上一结果误称当前组件未提供，Python已按完整宿主核实基础新增授权。保留同一工作项全部要求、已确认值及菜单，"
                    "重新生成当前组；若确有其他不支持的配置，说明具体属性或值约束，不得跳过字段或删要求换取成功。"]}
        if result.get("status") != "completed":
            result["abort_run"] = True
        return result
    except (Rejected, ValueError, TypeError, KeyError) as error:
        return _failed(error)


async def _collect_field(facade, data, item, field, host):
    from .field_clarification import _question, available_components
    from .field_names import generate_field_name
    components = available_components(host)
    from .creation import BASIC_PROPERTIES
    for prop, value in _known_values(item).items():
        if prop not in item["groups"][0]:
            continue
        bucket = field if prop in BASIC_PROPERTIES else field.setdefault("properties", {})
        if prop in bucket and bucket[prop] != value:
            if _confirmed_values_frozen(item, host):
                raise ValueError("字段片段不能改写已保存字段中冻结的明确值。")
            continue
        bucket[prop] = deepcopy(value)
    for key in ("label", "component_name"):
        if item.get(key) is not None:
            if key in field and field[key] != item[key]:
                raise ValueError("生成片段改写已明确的字段名称或类型。")
            field[key] = item[key]
    explicit_name = item.get("name") or item.get("seed", {}).get("name")
    if explicit_name:
        if field.get("name") not in (None, explicit_name):
            raise ValueError("生成片段不能改写用户明确的数据库字段名称。")
        field["name"] = explicit_name
    for slot in ("label", "component_name", "options"):
        if slot != "options" and (slot in field or slot in field.get("props", {}) or slot in field.get("properties", {})):
            continue
        if slot == "options":
            if field.get("component_name") not in OPTION_COMPONENTS:
                continue
            raw = field.get("options", field.get("props", {}).get("options", field.get("properties", {}).get("options")))
            try:
                from .proposal import _normalize_options
                _normalize_options(raw, host)
                continue
            except ValueError:
                pass
        error = ""
        for attempt in range(16):
            question, options = _question(field, slot, components)
            answer = await facade.request(key=f"{item['itemId']}:base:{slot}:r{attempt + 1}",
                question=(error + "\n" if error else "") + question, options=options, allow_free_text=True, max_rounds=128)
            selected = _answer_value(answer, "selected_option_id")
            text = _answer_value(answer, "text")
            if _answer_value(answer, "kind") == "selected":
                if slot == "component_name" and selected in {option["id"] for option in options}:
                    text = selected.removeprefix("component:")
                else:
                    raise ValueError("回答不属于当前字段的问题。")
            try:
                value = _field_answer(slot, text, components, field=field)
                if slot == "options":
                    from .proposal import _normalize_options
                    _normalize_options(value, host)
                if slot == "options" and "options" in field.get("props", {}) and "options" not in field:
                    field["props"]["options"] = value
                else:
                    field[slot] = value
                break
            except (Rejected, ValueError, TypeError) as failure:
                error = str(failure)
        else:
            raise _Stop("incomplete")
    item["label"], item["component_name"] = field["label"], field["component_name"]
    if requires_name(field["component_name"]) and not field.get("name"):
        from .proposal import _existing_field_names
        used = _existing_field_names(host) | {entry["field"]["name"] for entry in data["items"]
                                             if entry.get("field", {}).get("name")}
        field["name"] = generate_field_name(field["label"], field["component_name"], host, used,
                                           answer_key=(data["hostFingerprint"], item["itemId"]))
    field["client_ref"] = item["itemId"]
    _freeze_values(item, {key: value for key, value in field.items() if key in {"required", "placeholder", "options"}}, host)
    _freeze_values(item, field.get("properties", {}), host)
    return field


def _component_ir(data, item, entries):
    if item["operation"] == "create":
        field = deepcopy(item.get("field", {}))
        for entry in entries:
            fragment = deepcopy(entry["slots"])
            properties = fragment.pop("properties", {})
            field.update(fragment)
            if properties:
                field.setdefault("properties", {}).update(properties)
        work = [{"capability": "form.field.define", "slots": field}]
    else:
        work = [*deepcopy(item["fragments"]), *deepcopy(entries)]
    kind = {"create": "form_fields", "property_changes": "property_changes", "property_query": "property_query",
            "property_undo": "property_undo", "component_description": "component_description"}.get(item["operation"], "form_actions")
    if kind == "form_actions" and any(entry["capability"] == "form.property.change" for entry in work):
        kind = "form_changes"
    begin = {"summary": data["summary"], "request_intent": data["request_intent"],
             "mode": data["mode"], "result_kind": kind}
    if kind == "component_description":
        begin.pop("mode")
        begin["request_intent"] = "other"
    if "title" in data:
        begin["title"] = data["title"]
    if "target" in data:
        begin["target"] = data["target"]
    return {"plan_items": [{"capability": "proposal.begin", "slots": begin}, *work]}


def _component_validation(ir, decisions):
    return form_creation_fingerprint({"ir": ir, "conversionDecisions": decisions})


async def _conversion_answer(facade, item, proposal, host):
    from .conversion_guidance import _StopQuestion, collect_conversion_answer

    state = deepcopy(proposal["conversionGuidance"])
    pending = state["pending"]
    prefix = f"{item['itemId']}:conversion:{pending['index']}:{pending['property']}"

    def parse_field(slot, text, components, *, field):
        value = _field_answer(slot, text, components, field=field)
        if slot == "options":
            from .proposal import _normalize_options
            _normalize_options(value, host)
        return value

    try:
        return await collect_conversion_answer(state, proposal["question"], host, facade.request,
                                              prefix=prefix, max_attempts=16, parse_field=parse_field)
    except _StopQuestion as stop:
        raise _Stop({"cancel": "cancelled", "pause": "paused", "budget": "incomplete"}[stop.kind]) from stop


async def _repair_property_conditions(facade, item, pending, host):
    if item["operation"] != "property_changes":
        return False
    from .properties import _definition, _snapshot
    from .field_property_questions import _collect
    from types import SimpleNamespace
    node = node_index(host["currentSchema"])[item["node_id"]]
    rules = get_component_rules(item["component_name"])
    entries = [*item["fragments"], *pending["entries"]]
    current = {entry["slots"]["property"]: entry["slots"].get("value") for entry in entries
               if entry["capability"] == "form.property.change" and entry["slots"].get("operation") == "set"}
    known = _known_values(item)
    changed = False
    for entry in list(pending["entries"]):
        if entry["capability"] != "form.property.change":
            continue
        prop = entry["slots"]["property"]
        definition = _definition(node, prop, host["capabilities"], host)
        requirements = dict(definition.get("conditions", {}))
        prerequisite = rules.properties[prop].prerequisite
        if prerequisite:
            requirements.setdefault(prerequisite, True)
        for dependency, expected in requirements.items():
            dependency = rules.canonical_property(dependency)
            actual = current.get(dependency, _snapshot(node, dependency).get("value"))
            if actual == expected:
                continue
            frozen = _confirmed_values_frozen(item, host)
            if dependency in current or (dependency in known and frozen):
                pending["conflict"] = f"当前明确的{dependency}与{prop}配置要求冲突；需重新明确业务要求。"
                return False
            dep_definition = _definition(node, dependency, host["capabilities"], host)
            from .properties import _policy
            _policy(node, dependency, dep_definition, host)
            answered, value = await _collect(SimpleNamespace(request=facade.request),
                f"{item['itemId']}:dependency:{dependency}",
                f'“{item["label"]}”的{rules.property_metadata(prop).get("label", prop)}需要先配置'
                f'{rules.property_metadata(dependency).get("label", dependency)}，是否确认？',
                {"const": expected}, [(expected, "确认此配置")])
            if not answered:
                raise _Stop("cancelled")
            existing = next((entry for entry in [*item["fragments"], *pending["entries"]]
                             if entry["capability"] == "form.property.change"
                             and entry["slots"].get("property") == dependency
                             and entry["slots"].get("operation") == "set"), None)
            if existing:
                existing["slots"]["value"] = deepcopy(value)
            else:
                pending["entries"].insert(0, {"capability": "form.property.change", "slots": {
                    "node_id": item["node_id"], "property": dependency, "operation": "set", "value": value}})
            _freeze_values(item, {dependency: value}, host)
            current[dependency] = value
            if dependency not in item["groups"][pending["group"]]:
                item["groups"][pending["group"]].insert(0, dependency)
            changed = True
    return changed


async def _complete_field(facade, item, state, question, host, key):
    from .completion import _fill_slot, parse_completion_value

    error = ""
    for attempt in range(32):
        answer = await facade.request(key=key(attempt), question=(error + "\n" if error else "") + question,
            options=[], allow_free_text=True, max_rounds=128)
        try:
            value = parse_completion_value(state, _answer_value(answer, "text"), host, parse_field=_field_answer)
            _freeze_values(item, {state["slot"]: value}, host)
            updated = deepcopy(state["ir"])
            _fill_slot(updated, state, value)
            return updated
        except (Rejected, ValueError, TypeError) as failure:
            error = str(failure)
    raise _Stop("budget")


async def _resolve_component(facade, data, item, pending, ir, host):
    """Compile only this component to collect native gaps; publish no proposal."""

    decisions = item.get("conversionDecisions")
    for attempt in range(120):
        preview = compile_form_proposal(ir, host,
            preserve_unspecified_properties=True, _conversion_decisions=decisions)
        proposal = preview["output"]["form_proposal"]
        if "formCompletion" in proposal:
            state = proposal["formCompletion"]
            slot = state["slot"]
            if slot not in {"label", "component_name", "options", "name"}:
                raise ValueError("当前组件补齐范围不明确，不能生成部分草稿。")
            ir = await _complete_field(facade, item, state, proposal["question"], host,
                lambda answer_index: f"{item['itemId']}:completion:{slot}:r{attempt + 1}:a{answer_index + 1}")
        elif "conversionGuidance" in proposal:
            guidance = proposal["conversionGuidance"]
            if (item.get("target_component_name") == "CascaderSelect"
                    and guidance["pending"]["property"] == "options"):
                pending["unresolvedProposal"] = {"question": proposal["question"], "summary": proposal["summary"]}
                return
            frozen_decisions = deepcopy(guidance)
            frozen_decisions.pop("ir", None)
            frozen_decisions.pop("pending", None)
            item["conversionDecisions"] = frozen_decisions
            decisions = await _conversion_answer(facade, item, proposal, host)
            ir = decisions.pop("ir")
            decisions.pop("pending", None)
            item["conversionDecisions"] = decisions
        else:
            if proposal.get("status") == "unsupported":
                data["terminalDiagnostics"] = deepcopy(proposal.get("diagnostics", []))
                data["terminalIR"] = {"plan_items": [{"capability": "proposal.unsupported", "slots": {
                    "summary": proposal["summary"], "code": next(
                        (entry.get("code") for entry in proposal.get("diagnostics", [])), "COMPONENT_UNSUPPORTED")}}]}
            elif proposal.get("status") == "needs_clarification":
                if await _repair_property_conditions(facade, item, pending, host):
                    ir = _component_ir(data, item, pending["entries"])
                    continue
                pending["unresolvedProposal"] = {key: deepcopy(proposal[key]) for key in
                    ("question", "summary", "diagnostics", "clarificationKind") if key in proposal}
            else:
                pending.pop("unresolvedProposal", None)
                if item.get("duplicateDecision") and proposal.get("status") == "no_change":
                    pending["unchanged"] = True
                pending["validatedComponent"] = _component_validation(ir, decisions)
            return
        work = ir["plan_items"][1:]
        if item["operation"] == "create":
            pending["resolvedField"] = deepcopy(work[0]["slots"])
        else:
            pending["entries"] = work[len(item["fragments"]):]
    raise _Stop("incomplete")


async def _collect_explicit_gap(facade, item, pending, host):
    """Use registered business schemas when the missing property is unambiguous."""
    group = item["groups"][pending["group"]]
    known = _known_values(item)
    if (item["operation"] == "create" and requires_name(item["component_name"])
            and not item.get("name") and "name" not in known):
        group = [prop for prop in group if prop != "name"]
    if item["operation"] not in {"create", "property_changes"} or not group or all(prop in known for prop in group):
        return False
    if (_number_range_edit(item) and "numericRange" in group and "numericRange" not in known
            and RANGE_PANEL_PROPERTIES.intersection(known)):
        # Ask the specific missing detail and validate the interpreted range against its frozen panel values.
        return False
    from .creation import BASIC_PROPERTIES, creation_definitions, validate_creation_definition
    from .field_property_questions import _collect
    from .properties import _definition, _policy
    from .field_clarification import _question, available_components
    from .components import COMPONENT_LABELS
    from types import SimpleNamespace
    entries = deepcopy(pending.get("candidateEntries", []))
    values = dict(known)
    component = item["component_name"]
    rules = get_component_rules(component)
    for prop in group:
        if prop in values:
            continue
        if prop in BASIC_PROPERTIES and item["operation"] == "create":
            field = {"label": item["label"], "component_name": component}
            error = ""
            for attempt in range(32):
                question, options = _question(field, "component_name" if prop == "component_name" else prop, available_components(host))
                answer = await facade.request(key=f"{item['itemId']}:gap:{prop}:r{attempt + 1}",
                    question=(error + "\n" if error else "") + question, options=options, allow_free_text=True, max_rounds=128)
                text = _answer_value(answer, "text")
                selected = _answer_value(answer, "selected_option_id")
                if selected in {"required:yes", "required:no"}:
                    text = "是" if selected == "required:yes" else "否"
                try:
                    values[prop] = _field_answer(prop, text, available_components(host), field=field)
                    break
                except (ValueError, TypeError, Rejected) as failure:
                    error = str(failure)
            else:
                raise _Stop("budget")
        else:
            if item["operation"] == "create":
                definition = creation_definitions(component, host).get(prop)
                schema = validate_creation_definition(component, prop, definition, host)
            else:
                node = node_index(host["currentSchema"])[item["node_id"]]
                definition = _definition(node, prop, host["capabilities"], host)
                _policy(node, prop, definition, host)
                if "set" not in definition.get("operations", []):
                    raise CapabilityUnavailable("OPERATION_UNSUPPORTED", "本轮宿主没有设置此配置的授权。")
                schema = definition.get("valueSchema", definition.get("schema"))
            options = [(option["value"], option["label"]) for option in rules.property_metadata(prop).get("options", [])]
            if prop == "required":
                options = [(True, "必填"), (False, "非必填")]
            for attempt in range(16):
                try:
                    answered, value = await _collect(SimpleNamespace(request=facade.request),
                        f"{item['itemId']}:gap:{prop}:round{attempt}",
                        f'“{item["label"] or COMPONENT_LABELS[component]}”的{rules.property_metadata(prop).get("label", prop)}？',
                        schema, options)
                    if not answered:
                        raise _Stop("cancelled")
                    values[prop] = value
                    break
                except ValueError as failure:
                    if any(message in str(failure) for message in ("尚未接入业务子项问答", "缺少明确的业务子项约束", "超出当前业务问答范围")):
                        pending["needsInterpretation"] = True
                        return False
                    if attempt == 15:
                        raise _Stop("budget")
        _freeze_values(item, {prop: values[prop]}, host)
    if item["operation"] == "create":
        field = deepcopy(entries[0]["slots"]) if entries else {}
        for prop in group:
            if prop in BASIC_PROPERTIES:
                field[prop] = deepcopy(values[prop])
            else:
                field.setdefault("properties", {})[prop] = deepcopy(values[prop])
        entries = [{"capability": "form.field.define", "slots": field}]
    else:
        present = {entry["slots"]["property"] for entry in entries}
        entries.extend({"capability": "form.property.change", "slots": {"node_id": item["node_id"],
            "property": prop, "operation": "set", "value": deepcopy(values[prop])}}
            for prop in group if prop not in present)
    pending["entries"] = entries
    pending.pop("answer", None)
    return True


async def _clarify_group(context, data, host, component_index, group_index):
    try:
        pending = data["pending"]
        item = data["items"][component_index]
        entries = pending["entries"]
        facade = _Questions(context, data["hostFingerprint"], pending.setdefault("nativeAnswers", {}))
        pending.pop("needsNative", None)
        form_config_property = pending.get("formConfigValue")
        if form_config_property:
            from .form_config import definition as form_config_definition
            rule = form_config_definition(form_config_property, host)
            question = entries[0]["slots"]["question"]
            error = ""
            value = None
            for attempt in range(MAX_REQUIREMENT_ROUNDS):
                _check_requirement_budget(data)
                answer = await facade.request(
                    key=f"{item['itemId']}:form-config:{form_config_property}:round-{attempt + 1}",
                    question=(error + "\n" if error else "") + question,
                    options=None, allow_free_text=True, max_rounds=128)
                text = _answer_value(answer, "text")
                if _answer_value(answer, "kind") == "cancelled":
                    raise _Stop("cancelled")
                if not isinstance(text, str):
                    error = "请填写具体色值。"
                    continue
                text = text.strip()
                data.setdefault("clarificationHistory", []).append({"component": item["itemId"],
                    "question": question, "text": text})
                try:
                    validate_schema(text, rule["valueSchema"])
                    value = text
                    break
                except Rejected:
                    error = "格式无效，请输入#RGB、#RRGGBB、#RRGGBBAA格式（例如#FF0000），或填写transparent。"
            if value is None:
                raise _Stop("budget")
            _freeze_values(item, {form_config_property: value}, host)
            pending["entries"] = [{"capability": "form.update_form_config", "slots": {
                "payload": {"changes": {form_config_property: value}}}}]
            pending.pop("formConfigValue", None)
            return _completed(data, "已按用户提供的色值生成表单容器配置。")
        if pending.get("unresolvedProposal") or pending.get("conflict"):
            failure = pending.pop("unresolvedProposal", {})
            conflict = pending.pop("conflict", None)
            question = conflict or failure.get("question") or failure.get("summary")
            if not question:
                raise ValueError("当前组件编译缺口没有可供澄清的问题。")
            pending["candidateEntries"] = [deepcopy(entry) for entry in entries if not entry["capability"].startswith("proposal.")]
            slots = {"summary": "当前组件仍有未解决的业务条件。", "question": question}
            if failure.get("choices"):
                slots["choices"] = deepcopy(failure["choices"])
            entries = [{"capability": "proposal.needs_clarification", "slots": slots}, *pending["candidateEntries"]]
            pending["entries"] = entries
            pending["needsInterpretation"] = True
        if entries[0]["capability"] == "proposal.needs_clarification":
            if pending.get("needsInterpretation") or not await _collect_explicit_gap(facade, item, pending, host):
                slots = entries[0]["slots"]
                options = [{"id": f"choice-{index}", "label": choice} for index, choice in enumerate(slots.get("choices", []), 1)]
                _check_requirement_budget(data)
                answer = await facade.request(key=f"{item['itemId']}:group-{group_index + 1}:round-{pending.get('round', 0)}:question",
                    question=slots["question"], options=options, allow_free_text=True, max_rounds=128)
                text = _answer_value(answer, "text")
                if _answer_value(answer, "kind") == "selected":
                    selected = next((option for option in options if option["id"] == _answer_value(answer, "selected_option_id")), None)
                    text = selected["label"] if selected else None
                if not isinstance(text, str) or not text.strip():
                    raise ValueError("当前组件仍需明确的业务回答。")
                pending["answer"] = {"question": slots["question"], "text": text.strip()}
                data.setdefault("clarificationHistory", []).append({"component": item["itemId"],
                    **deepcopy(pending["answer"])})
            entries = pending["entries"]
        if item["operation"] == "create" and group_index == 0 and not entries[0]["capability"].startswith("proposal."):
            entries[0]["slots"] = await _collect_field(facade, data, item, entries[0]["slots"], host)
        if not entries[0]["capability"].startswith("proposal."):
            ir = _component_ir(data, item, entries)
            if item["operation"] == "create" and pending.get("resolvedField"):
                ir["plan_items"][1]["slots"] = deepcopy(pending["resolvedField"])
            await _resolve_component(facade, data, item, pending, ir, host)
        return _completed(data, "已收集当前组件缺失的业务信息，保留已明确配置。")
    except _Stop as stop:
        return _stop(data, stop)
    except (Rejected, CapabilityUnavailable) as error:
        message = error.message if isinstance(error, Rejected) else str(error)
        diagnostic = {"code": error.code, "message": message}
        if isinstance(error, Rejected) and error.clarify:
            pending["unresolvedProposal"] = {"question": message, "summary": message, "diagnostics": [diagnostic]}
        else:
            data["terminalDiagnostics"] = [diagnostic]
            data["terminalIR"] = {"plan_items": [{"capability": "proposal.unsupported", "slots": {
                "summary": message, "code": error.code}}]}
        return _completed(data, "当前组件未通过真实授权或条件校验，保留原诊断且未标记完成。")
    except (ValueError, TypeError, KeyError) as error:
        return _failed(error)


async def _accept_group(context, data, host, component_index, group_index, domain_rule):
    try:
        pending = data.get("pending")
        if data.get("halt") or pending is None:
            return _completed(data, "本配置组无需接纳。")
        if (pending["component"], pending["group"]) != (component_index, group_index):
            raise ValueError("当前待接纳片段不属于本配置组。")
        item = data["items"][component_index]
        if "answer" in pending:
            from .property_generation import property_group_rules
            model_item = _native_work_item(item)
            menu, scope = _menu(item, item["groups"][group_index], host, group_index)
            repair_baseline, fill_baseline = {}, {}

            def compiler(ir, _context):
                try:
                    _check_current(context, data)
                    candidate = _assemble_fragment_fills(ir, item, item["groups"][group_index], host, baseline=fill_baseline)
                    preserved = pending.get("candidateEntries", [])
                    if isinstance(candidate, dict) and isinstance(candidate.get("plan_items"), list) and preserved:
                        output = candidate["plan_items"]
                        if item["operation"] == "create":
                            schema = next(entry["slots_schema"] for entry in menu
                                          if entry["capability"] == "form.field.define")
                            output = _coalesce_creation_fragments(output, item, schema)
                            candidate["plan_items"] = output
                            generated = next((entry for entry in output if entry.get("capability") == "form.field.define"), None)
                            if generated:
                                base = deepcopy(preserved[0]["slots"])
                                patch = generated["slots"]
                                base.update({key: value for key, value in patch.items() if key not in {"properties", "props"}})
                                for bucket in ("properties", "props"):
                                    if bucket in patch:
                                        base.setdefault(bucket, {}).update(patch[bucket])
                                generated["slots"] = base
                        else:
                            written = {entry.get("slots", {}).get("property") for entry in output}
                            output.extend(deepcopy(entry) for entry in preserved if entry["slots"].get("property") not in written)
                    entries = _validate_fragment(candidate, item, item["groups"][group_index], host, group_index, menu,
                        repair_baseline=repair_baseline)
                    updated = deepcopy(data)
                    updated["pending"].pop("answer")
                    updated["pending"].pop("nativeAnswers", None)
                    updated["pending"].pop("unresolvedProposal", None)
                    updated["pending"].pop("formConfigIssue", None)
                    updated["pending"]["round"] = pending.get("round", 0) + 1
                    updated["pending"] = {**updated["pending"], **_make_pending(
                        updated["items"][component_index], component_index, group_index, entries, host)}
                    if not entries[0]["capability"].startswith("proposal."):
                        updated["pending"]["needsNative"] = True
                    return _completed(updated)
                except _FormConfigValueNeedsClarification as error:
                    updated = deepcopy(data)
                    current_item = updated["items"][component_index]
                    question, choices = _form_config_clarification(
                        current_item, error.property, error.value, host)
                    slots = {"summary": "表单配置仍未满足宿主要求。",
                             "question": question, "clarification_kind": "other"}
                    if choices:
                        slots["choices"] = choices
                    updated_pending = updated["pending"]
                    updated_pending.pop("answer", None)
                    updated_pending.pop("nativeAnswers", None)
                    updated_pending["entries"] = [{"capability": "proposal.needs_clarification", "slots": slots}]
                    updated_pending["candidateEntries"] = []
                    updated_pending["unresolvedProposal"] = {
                        "question": question, "summary": slots["summary"], "choices": choices}
                    updated_pending["formConfigIssue"] = {"property": error.property}
                    updated_pending["round"] = pending.get("round", 0) + 1
                    return _completed(updated, "表单配置仍不明确，继续原生问题澄清。")
                except (Rejected, ValueError, TypeError, KeyError) as error:
                    return _failed(error)
            requirement_input = model_requirement_input(data, item)
            if "user_input" in requirement_input:
                requirement_input["original_request"] = requirement_input.pop("user_input")
            result = _envelope(await traced_generate(context, purpose="component_answer", output_type="internal",
                request_profile="existing_properties" if item["operation"] == "property_changes" else "general",
                include_conversation_context="shared_requirements" not in data,
                task="根据当前组件的冻结业务回答生成当前配置组的可执行能力片段；仍缺业务信息时继续澄清，不重复前序模型或生成其他组件。",
                input_data={**requirement_input, "component_work": {
                                key: deepcopy(model_item[key]) for key in (
                                    "itemId", "label", "component_name", "node_id", "operation", "requirements",
                                    "name", "capability", "target_component_name", "references", "frozenOperations",
                                    "confirmed", "field", "fragments", "skippedProperties")
                                if key in item} | {"properties": item["groups"][group_index]},
                            "independently_unsupported": _independently_unsupported(data),
                            "clarification_answer": pending["answer"],
                            **({"form_config_issue": deepcopy(pending["formConfigIssue"])}
                               if pending.get("formConfigIssue") else {}),
                            "host_context": _visible_host(host, scope, item)},
                allowed_capabilities=_native_fragment_menu(menu, item, item["groups"][group_index], host),
                allow_plan_items=True, max_plan_items=max(2, len(item["groups"][group_index]) + 1),
                compiler=compiler, prompt_rules=[domain_rule, _NATIVE_CHILDREN_RULE, _CONVERSATION_RULE, _CLARIFICATION_RULE, _INDEPENDENT_REQUIREMENTS_RULE, _MOVEMENT_RULE,
                    _DEFAULT_VALUE_RULE,
                    *([CONVERSION_FRAGMENT_RULE] if item.get("target_component_name") else []),
                    *(property_group_rules(scope) if item["operation"] == "property_changes" else []),
                    *([COLOR_RULE] if item["component_name"] == "Radio.Group" and item["operation"] == "property_changes"
                      and set(item["groups"][group_index]) & {"options", "enableColor"} else []),
                    *([_MOVE_FRAGMENT_RULE] if _may_move(item) else []),
                    "回答后的输出必须且只能是{plan_items:[{capability,slots},...]}；只使用本轮菜单中的能力，不输出解释文字、最终提案、actions或其他组件。"
                    "只补充当前题目缺失信息；保留当前组件已明确的值和所有前序片段。只输出当前组IR，不生成proposal.begin或最终提案。回答仍不足时返回needs_clarification，不能标记完成或猜值。",
                    _COMPONENT_IR_STATUS_RULE,
                    *(["当前表单配置候选未通过本轮真实valueSchema。请依据用户原始要求、澄清回答与宿主当前有效配置，生成完整合法的配置值；复合配置只调整用户明确要求的子项，保留其余有效当前值。仍缺少必要信息时继续原生澄清，不猜值。"]
                      if pending.get("formConfigIssue") else []),
                    ("当前工作组是表单容器全局配置。将用户回答映射到当前组的真实表单容器语义键，使用form.update_form_config，payload.changes必须且只能含一个键；"
                     "不得改成字段属性、原始动作或整份配置。仍不明确时继续用needs_clarification。"
                     if item["operation"] == "form_config" else
                     "当前工作组是已有组件属性。固定真实node_id，每个属性使用form.property.change；CascaderSelect.options只填entries固定槽位，由Python组装树；其他复合值按本轮真实规则，不借回答扩大授权。"
                     if item["operation"] == "property_changes" else
                     "当前工作组按已冻结operation及本轮菜单解释回答；动作保留真实源和锚点，新字段保留原定位置，不改成无关属性操作。")]))
            _check_current(context, data)
            if result.get("status") != "completed":
                return {**result, "abort_run": True}
            data = result["output"]
            item, pending = data["items"][component_index], data["pending"]
        entries = pending["entries"]
        if data.get("terminalIR"):
            return _completed(data, "当前组件未通过真实能力校验，整批终止；未标记组件完成。")
        if pending.get("needsNative"):
            return _completed(data, "回答解释已完成，等待下一独立原生补齐步骤。")
        state = entries[0]["capability"]
        if state == "proposal.needs_clarification":
            _check_requirement_budget(data)
            pending["round"] = pending.get("round", 0) + 1
            return _completed(data, "当前组件回答仍不完整，交下一独立工作轮继续问题澄清。")
        if pending.get("unresolvedProposal") or pending.get("conflict"):
            pending["round"] = pending.get("round", 0) + 1
            return _completed(data, "当前组件条件尚未解决，保留明确值并继续当前组件。")
        if state == "proposal.unsupported":
            if _can_isolate_component_generation_issue(data, item):
                issue = entries[0]["slots"]
                reason = f'“{item.get("label") or "当前字段"}”未生成：{issue["summary"].strip()}'
                item["operation"] = "unsupported"
                item["independent"] = True
                item["omissionReason"] = reason
                item["omissionCode"] = issue.get("code", "UNSUPPORTED_COMPONENT_REQUIREMENT")
                item.pop("field", None)
                item["fragments"] = []
                item["completedGroups"] = len(item["groups"])
                item["status"] = "complete"
                data.pop("pending")
                return _completed(data, reason + "；其他独立字段继续处理。")
            data["terminalIR"] = {"plan_items": entries}
            data.pop("pending")
            return _completed(data, "当前组件要求暂不支持，整批终止，不交付部分草稿。")
        if state != "proposal.no_change" and not pending.get("unchanged"):
            if item["operation"] == "create":
                fragment = entries[0]["slots"]
                if group_index == 0:
                    fragment = deepcopy(pending.get("resolvedField", fragment))
                    if "client_ref" not in fragment:
                        # Interpreted answers are intentionally not allowed to ask again here.
                        if not fragment.get("label") or not fragment.get("component_name"):
                            data["halt"] = "incomplete"
                            return _completed(data, "当前组件核心信息仍未完整，未交付确认。")
                        item["label"], item["component_name"] = fragment["label"], fragment["component_name"]
                        from .field_names import generate_field_name
                        from .proposal import _existing_field_names
                        if item.get("name"):
                            fragment["name"] = item["name"]
                        if requires_name(fragment["component_name"]) and not fragment.get("name"):
                            used = _existing_field_names(host) | {other["field"]["name"] for other in data["items"] if other.get("field", {}).get("name")}
                            fragment["name"] = generate_field_name(fragment["label"], fragment["component_name"], host, used,
                                answer_key=(data["hostFingerprint"], item["itemId"]))
                        fragment["client_ref"] = item["itemId"]
                    item["field"] = deepcopy(fragment)
                else:
                    field = item["field"]
                    if pending.get("resolvedField"):
                        field = deepcopy(pending["resolvedField"])
                        item["field"] = field
                        fragment = {"properties": {}}
                    properties = field.setdefault("properties", {})
                    if set(properties) & set(fragment.get("properties", {})):
                        raise ValueError("后续配置组不能重写已明确的新增属性。")
                    properties.update(deepcopy(fragment.get("properties", {})))
            else:
                item["fragments"].extend(entries)
        item["completedGroups"] += 1
        item["status"] = "complete" if item["completedGroups"] == len(item["groups"]) else "pending"
        if pending.get("validatedComponent"):
            item["validatedComponent"] = pending["validatedComponent"]
        data.pop("pending")
        label = item.get("label")
        task = item.get("requirements", "").strip()
        if label and task:
            summary = f'已整理“{label}”的本次配置；尚未修改画布。'
        elif label:
            summary = f'已整理“{label}”字段；尚未修改画布。'
        elif task:
            summary = "已整理本次表单变更；尚未修改画布。"
        else:
            summary = "已完成一项字段配置；尚未修改画布。"
        return _completed(data, summary)
    except (Rejected, ValueError, TypeError, KeyError) as error:
        return _failed(error)


def _validate_revision_additions(ir, data):
    draft_edits = [item for item in data["items"]
                   if item["operation"] == "create" and item.get("draft_action_id")]
    planned = [item for item in data["items"]
               if item["operation"] == "create" and not item.get("draft_action_id")]
    if not planned and not draft_edits:
        return
    state = next(entry for entry in ir["plan_items"] if entry["capability"].startswith("proposal."))
    if state["capability"] not in {"proposal.begin", "proposal.no_change"}:
        return
    revision = state["slots"].get("draft_revision")
    if draft_edits:
        if not isinstance(revision, Mapping):
            raise CapabilityUnavailable("DRAFT_ADDITIONS_MISMATCH",
                "草稿中的组件类型修改必须提交原新增动作的draft_revision更新，不能作为新字段添加。")
        updates = list(revision.get("updates", []))
        update_ids = {update.get("action_id") for update in updates if isinstance(update, Mapping)}
        edit_entries = []
        for item in draft_edits:
            action_id = item["draft_action_id"]
            if action_id in update_ids:
                continue
            matches = []
            for entry in ir["plan_items"]:
                if entry["capability"] != "form.add_component":
                    continue
                payload = entry.get("slots", {}).get("payload", {})
                props = payload.get("props", {}) if isinstance(payload, Mapping) else {}
                if (payload.get("componentName") == item.get("component_name")
                        and isinstance(props, Mapping)
                        and props.get("label") == item.get("label")):
                    matches.append(entry)
            if len(matches) != 1:
                raise CapabilityUnavailable("DRAFT_ADDITIONS_MISMATCH",
                    f"草稿字段“{item.get('label') or '待补充字段'}”的类型修改未对应原新增动作，不能按新字段交付。")
            payload = matches[0]["slots"]["payload"]
            patch = {"componentName": item["component_name"]}
            props = payload.get("props", {})
            if isinstance(props, Mapping):
                changed_props = {key: deepcopy(value) for key, value in props.items() if key != "name"}
                if changed_props:
                    patch["props"] = changed_props
            updates.append({"action_id": action_id, "payload": patch})
            edit_entries.append(matches[0])
        if edit_entries:
            kept = [entry for entry in ir["plan_items"] if entry not in edit_entries]
            ir["plan_items"] = kept
            revision["updates"] = updates
    additions = [entry for entry in ir["plan_items"] if entry["capability"] == "form.add_component"]
    labels = "、".join(item.get("label") or "待补充名称的字段" for item in planned)
    if not planned:
        return
    if len(additions) < len(planned):
        raise CapabilityUnavailable("DRAFT_ADDITIONS_INCOMPLETE",
            f"待确认方案尚未包含本轮要求新增的完整字段（{labels}）；"
            f"应新增{len(planned)}项，实际仅{len(additions)}项，不能仅更新摘要或重复交付旧方案。")
    if len(additions) != len(planned):
        raise CapabilityUnavailable("DRAFT_ADDITIONS_MISMATCH", "新增动作数量与本轮字段要求不一致，不能夹带其他字段。")
    for item, entry in zip(planned, additions):
        payload = entry["slots"]["payload"]
        props = payload.get("props")
        if not isinstance(props, Mapping):
            raise CapabilityUnavailable("DRAFT_ADDITIONS_MISMATCH", "本轮新增字段缺少有效配置，不能交付旧方案。")
        actual = {"label": props.get("label"),
                  "component_name": payload.get("componentName"),
                  "name": props.get("name")}
        if any(item.get(key) is not None and actual.get(key) != item[key]
               for key in ("label", "component_name", "name")):
            raise CapabilityUnavailable("DRAFT_ADDITIONS_MISMATCH",
                f"新增动作未对应本轮要求的“{item.get('label') or '待补充字段'}”及其明确类型，不能用其他字段凑足数量。")
    if not draft_edits and all(item["operation"] == "create" for item in data["items"]):
        revision = state["slots"]["draft_revision"]
        if revision["updates"] or revision["remove_action_ids"] or len(ir["plan_items"]) != len(additions) + 1:
            raise CapabilityUnavailable("DRAFT_ADDITIONS_MISMATCH", "本轮仅追加字段，不能修改或移除原有待确认建议。")


def _choice_repair_template(slots):
    """Build a comparison baseline only; the model must return a valid revision itself."""
    payload = slots.get("payload") if isinstance(slots, dict) else None
    component = payload.get("componentName") if isinstance(payload, dict) else None
    if not isinstance(component, str) or component not in OPTION_COMPONENTS:
        return None
    props = payload.get("props")
    options = props.get("options") if isinstance(props, dict) else None
    if not isinstance(options, list) or not any(isinstance(o, dict) and "primaryKey" in o for o in options):
        return None
    template = deepcopy(slots)
    for option in template["payload"]["props"]["options"]:
        if isinstance(option, dict) and "primaryKey" in option:
            if not isinstance(option["primaryKey"], (str, int)) or isinstance(option["primaryKey"], bool):
                return None
            del option["primaryKey"]
    return template


async def _advance_revision(context, data, host, domain_rule):
    if data.get("revisionIR"):
        return _completed(data, "草稿续改已保存检查点，等待整批重编译。")
    if data.get("pendingRevisionIR"):
        return await resolve_revision(context, data, _Questions(context, data["hostFingerprint"]), host, domain_rule)
    question = data.get("revisionQuestion")
    if question:
        _check_requirement_budget(data)
        options = [{"id": f"choice-{index}", "label": choice}
                   for index, choice in enumerate(question.get("choices", []), 1)]
        facade = _Questions(context, data["hostFingerprint"], data.setdefault("revisionAnswers", {}))
        answer = await facade.request(key=f"component_work:revision:{len(data.get('clarificationHistory', []))}",
            question=question["question"], options=options, allow_free_text=True, max_rounds=128)
        text = _answer_value(answer, "text")
        if _answer_value(answer, "kind") == "selected":
            selected = next((option for option in options if option["id"] == _answer_value(answer, "selected_option_id")), None)
            text = selected["label"] if selected else None
        if not isinstance(text, str) or not text.strip():
            raise ValueError("草稿续改仍需明确的业务回答。")
        data.setdefault("clarificationHistory", []).append({"question": question["question"], "text": text.strip()})
    scope = data["revisionScope"]
    discussion = all(item["operation"] == "no_change" for item in data["items"])
    menu = revision_capabilities(host, components=scope["components"], properties=scope["properties"],
                                 discussion=discussion)
    _state_question_menu(menu)
    for entry in menu:
        if entry["capability"] == "proposal.needs_clarification":
            entry["slots_schema"]["properties"].pop("scenario_options", None)
    if discussion:
        for entry in menu:
            schema = entry["slots_schema"]
            schema["additionalProperties"] = False
            schema["properties"]["request_intent"] = {"const": "other"}
            schema["required"] = list(dict.fromkeys([*schema["required"], "request_intent"]))
    for entry in menu:
        if entry["capability"] == "proposal.begin":
            schema = entry["slots_schema"]
            schema["required"] = list(dict.fromkeys([*schema["required"], "draft_revision"]))
            schema["properties"]["draft_revision"]["properties"]["proposal_id"] = {"const": data["base_proposal_id"]}
    fill_baseline = {}

    def compiler(ir, _context):
        repair = data.get("revisionRepair")
        templates = {}
        try:
            _check_current(context, data)
            ir = _assemble_revision_fills(ir, host, baseline=fill_baseline)
            if not isinstance(ir, dict) or set(ir) != {"plan_items"}:
                raise ValueError("草稿续改必须使用完整受控IR，不直接输出最终提案。")
            _shape(ir["plan_items"], {"type": "array", "minItems": 1, "maxItems": 64}, path="$.plan_items")
            schemas = {entry["capability"]: entry["slots_schema"] for entry in menu}
            for index, entry in enumerate(ir["plan_items"]):
                path = f"$.plan_items[{index}]"
                _shape(entry, {"type": "object", "additionalProperties": False,
                    "required": ["capability", "slots"],
                    "properties": {"capability": {"type": "string"}, "slots": {}}}, path=path)
                capability = entry["capability"]
                if capability not in schemas:
                    raise _IRStructureInvalid(f"{path}.capability", "unsupported_capability")
                if capability == "form.add_component" and not repair:
                    template = _choice_repair_template(entry["slots"])
                    if template is not None:
                        templates[index] = template
                try:
                    _shape(templates.get(index, entry["slots"]), schemas[capability], path=f"{path}.slots")
                except (_IRStructureInvalid, _UndeclaredSlots) as error:
                    _annotate_revision_shape_error(error, entry, data, ir["plan_items"], index)
                    error.diagnostic.update(capability=capability, planItemIndex=index)
                    raise
            ir = {"plan_items": _clarification_entries(ir["plan_items"], schemas)}
            for index, slots in templates.items():
                ir["plan_items"][index]["slots"] = slots
            if repair and repair["code"] == "DRAFT_NEW_OPTION_IDENTITY":
                if json.dumps(ir, sort_keys=True, allow_nan=False) != json.dumps(repair["ir"], sort_keys=True, allow_nan=False):
                    raise CapabilityUnavailable("DRAFT_OPTION_REPAIR_MISMATCH",
                        "纠正新增选项时改变了原方案的其他内容，未生成部分方案。")
            states = [entry for entry in ir["plan_items"] if entry["capability"].startswith("proposal.")]
            if len(states) != 1:
                raise ValueError("草稿续改必须保留唯一提案状态。")
            state = states[0]
            if state["capability"] != "proposal.begin" and len(ir["plan_items"]) != 1:
                raise ValueError("非执行状态不能夹带部分草稿动作。")
            _validate_revision_additions(ir, data)
            validate_ir_scope(ir, scope, host)
            updated = deepcopy(data)
            updated.pop("revisionQuestion", None)
            if templates:
                updated["revisionRepair"] = {"code": "DRAFT_NEW_OPTION_IDENTITY", "ir": ir,
                    "message": "新增选项误带已有选项身份。按此模板原样返回完整plan_items，每项选项只保留label和value，其他内容不得改变。"}
                return _completed(updated, "正在核对新增选项，尚未交付修改方案。")
            if state["capability"] == "proposal.needs_clarification":
                _check_requirement_budget(updated)
                updated["revisionQuestion"] = deepcopy(state["slots"])
            elif state["capability"] == "proposal.begin":
                updated.pop("revisionRepair", None)
                updated["pendingRevisionIR"] = deepcopy(ir)
            else:
                updated.pop("revisionRepair", None)
                updated["revisionIR"] = deepcopy(ir)
            return _completed(updated, "已记录草稿续改要求，未应用或保存。")
        except (Rejected, CapabilityUnavailable, ValueError, TypeError, KeyError) as error:
            if (isinstance(error, CapabilityUnavailable) and error.code in {
                    "DRAFT_ADDITIONS_INCOMPLETE", "DRAFT_ADDITIONS_MISMATCH"} and not repair and not templates):
                updated = deepcopy(data)
                updated.pop("revisionQuestion", None)
                updated["revisionRepair"] = {"ir": deepcopy(ir), "code": error.code, "message": str(error)}
                return _completed(updated, "新增动作未覆盖本轮要求，已保存缺口，等待定向修正；未交付旧草稿。")
            return _failed(error, "component_revision_invalid")

    result = _envelope(await traced_generate(context, purpose="proposal_revision", output_type="internal",
        include_conversation_context=True,
        task=("基于选定的完整未应用提案回答本轮问题，不修改草稿或画布。"
                           if discussion else "仅修改选定的未应用提案，不重新生成未修改动作或将草稿当作画布。"),
        input_data={"user_input": deepcopy(data["original_input"]),
                    "component_work": [_native_work_item(item) for item in data["items"]],
                    "host_context": _native_options_view(model_host_context(host, scope)), "requirement_scope": deepcopy(scope),
                    "independently_unsupported": _independently_unsupported(data),
                    **({"revision_repair": deepcopy(data["revisionRepair"])} if data.get("revisionRepair") else {}),
                    "clarification_history": deepcopy(data.get("clarificationHistory", []))},
        allow_plan_items=True, max_plan_items=64, allowed_capabilities=_native_revision_menu(menu, host, scope), compiler=compiler,
        prompt_rules=[domain_rule, _NATIVE_CHILDREN_RULE, _CONVERSATION_RULE, _CLARIFICATION_RULE, _INDEPENDENT_REQUIREMENTS_RULE, _MOVEMENT_RULE, REVISION_RULE,
            *([OPTION_FILL_RULE] if any(entry.get("component_name") == "CascaderSelect"
                and entry.get("property") == "options" for entry in scope["properties"]) else []),
            *(["本轮仅讨论提案，request_intent填写other，使用proposal.no_change.slots.summary回答字段、拟配置和相关理由，"
               "只依据本轮完整proposalDraft及已加载规则；建议选项不能冒充真实字典。"
               "用户未要求修改时不生成新提案，不宣称已应用或已保存；不携带draft_revision、baseProposalId、actions或清除指令。"
               "缺少支持依据明确说明，业务目标有歧义才needs_clarification。"] if discussion else []),
            "只输出{plan_items:[{capability,slots}]}；仍需业务回答时使用唯一proposal.needs_clarification，"
            "只问缺口，保留原始要求与累计回答，不询问JSON或内部标识。",
            *(["proposal.begin必须填写已冻结版本的draft_revision，"
               "未修改动作由Python保留；新增组件建议只对要求修改的actionId提供payload局部补丁，"
               "例如只改标题用payload={props:{label:新标题}}，不要重写name或未修改配置；其他动作仍提供完整payload。"
               "删除建议不生成画布删除动作。同名新增或改标题仍照实提交，由Python统一询问，不自行跳过或改写已有字段。"
               "新增建议走已授权动作与明确位置，引用及规则不得超出本轮requirement_scope。"
               "component_work中operation=create的每项都必须对应一条实际新增动作，按顺序保留明确标题、类型和数据库字段名称，"
               "不能只写已追加的summary、空draft_revision或no_change。"
               "仅追加时updates和remove_action_ids均为空，不能修改或移除旧建议；未修改动作仍由Python保留。"
               "若有revision_repair，只修正其指出的问题，不重造原草稿、不缩小需求；新增选项身份纠正按所给模板原样返回，保留全部增删及配置。"
               "仅填写本次必要更新，不复制整份旧草稿。"] if not discussion else [])]))
    _check_current(context, data)
    return result if result.get("status") == "completed" else {**result, "abort_run": True}


async def _resolve_plan_properties(context, data, host, component_index, domain_rule):
    item = data["items"][component_index]
    unknown = item["unresolvedPlanProperties"]
    rules = get_component_rules(item["component_name"])
    properties = rules.properties
    from .creation import BASIC_PROPERTIES, FIELD_LABELS, creation_schemas, field_properties_schema
    registered = set(properties) | BASIC_PROPERTIES
    value_schemas = {**creation_schemas(item["component_name"]),
                    **field_properties_schema(host, components=[item["component_name"]])["properties"]}
    member_paths = {prop: [list(path) for path in _creation_member_paths(value_schema)]
                    for prop, value_schema in value_schemas.items()}
    mapping_schema = {"type": "object", "additionalProperties": False, "required": ["source", "property"],
        "properties": {"source": {"enum": unknown}, "property": {"enum": [None, *sorted(registered)]}}}
    branches = [mapping_schema, *[
        {"type": "object", "additionalProperties": False, "required": ["source", "property", "path"],
         "properties": {"source": {"enum": unknown}, "property": {"const": prop}, "path": {"enum": paths}}}
        for prop, paths in member_paths.items() if paths and prop in registered]]
    schema = {"type": "object", "additionalProperties": False, "required": ["mappings"],
        "properties": {"mappings": {"type": "array", "minItems": len(unknown), "maxItems": len(unknown),
            "items": {"oneOf": branches}}}}

    def compiler(ir, _context):
        try:
            _check_current(context, data)
            if not isinstance(ir, dict) or set(ir) != {"capability", "slots"} or ir["capability"] != "form.work.resolve_properties":
                raise _UnknownPlanProperties(item, unknown, reason="invalid_mapping")
            try:
                _shape(ir["slots"], schema)
            except (Rejected, ValueError, TypeError) as error:
                raise _UnknownPlanProperties(item, unknown, reason="invalid_mapping") from error
            mappings = ir["slots"]["mappings"]
            sources = [entry["source"] for entry in mappings]
            targets = [entry["property"] for entry in mappings]
            if len(set(sources)) != len(unknown) or set(sources) != set(unknown):
                raise _UnknownPlanProperties(item, unknown, reason="invalid_mapping")
            if None in targets:
                raise _UnknownPlanProperties(item, unknown)
            names = {entry["source"]: entry for entry in mappings}
            known = _known_values(item)
            values = {prop: value for prop, value in known.items() if prop not in unknown}
            for source, value in known.items():
                if source not in names:
                    continue
                mapping = names[source]
                prop = mapping["property"]
                value = _creation_mapped_value(value, mapping.get("path", []))
                try:
                    values[prop] = _merge_creation_values(values[prop], value) if prop in values else value
                except ValueError as error:
                    raise _UnknownPlanProperties(item, [source], reason="conflicting_values", prop=prop) from error
            updated = deepcopy(data)
            current = updated["items"][component_index]
            current["properties"] = [names[prop]["property"] if prop in names else prop for prop in item["properties"]]
            current["confirmed"] = [{"property": prop, "value": deepcopy(value)} for prop, value in values.items()]
            _group_item_properties(current)
            current["planPropertyAlignment"] = deepcopy(mappings)
            return _completed(updated, "已按当前组件登记规则对齐规划属性，保留原值与全部要求；尚未生成动作。")
        except (Rejected, ValueError, TypeError, KeyError) as error:
            return _failed(error, "component_creation_property_alignment_invalid")

    result = _envelope(await traced_generate(context, purpose="creation_property_alignment", output_type="internal",
        include_conversation_context=True,
        task="仅把当前新增组件的未登记规划键对应到正式语义属性，不生成字段或改写业务配置。",
        input_data={"user_input": deepcopy(data["original_input"]), "component_work": deepcopy(item),
            "clarification_history": deepcopy(data.get("clarificationHistory", [])),
            "property_index": {"componentName": item["component_name"], "properties": {
                prop: {**rules.property_metadata(prop),
                       "label": rules.property_metadata(prop).get("label") or FIELD_LABELS.get(prop, prop),
                       **({"description": properties[prop].description} if prop in properties else {}),
                       **({"valueSchema": deepcopy(value_schemas[prop])} if prop in value_schemas else {}),
                       **({"memberPaths": member_paths[prop]} if member_paths.get(prop) else {})}
                for prop in sorted(registered)}}},
        allowed_capabilities=[{"capability": "form.work.resolve_properties",
            "semantics": "逐一对应规划配置；同义同值可合并，复合成员仅使用真实memberPaths；无法保持原业务含义时property=null。",
            "slots_schema": schema}], compiler=compiler,
        prompt_rules=[domain_rule, _CONVERSATION_RULE,
            "只输出form.work.resolve_properties及slots.mappings，每个source恰好一次，目标仅取当前组件登记键或null。"
            "结合完整业务要求、已知值及本地属性说明，只整理内部命名和真实复合结构，不改写或缩小用户要求。"
            "含义相同且值完全一致的多个来源可对应同一属性，包括已存在的正式属性；值冲突仍阻断。"
            "复合配置可附path数组，但只能取目标memberPaths中的真实位置，Python原样放入来源值后合并，不能提供新值。"
            "没有明确值的配置仍保留后续生成或澄清；不能把不等价要求合并，不能改变组件类型、标题、顺序、配置值或选项，不能补动作或删除要求。"
            "真实未知、依赖接口暂缓或无法无损对应时返回null，不强行找相似属性。"
            "目录只供识别，不授予创建或属性权限；后续仍按真实宿主授权、值约束及整批规则校验。"]))
    _check_current(context, data)
    return result if result.get("status") == "completed" else {**result, "abort_run": True}


async def _advance_work(context, domain_rule):
    """Advance one real configuration task before persisting its result."""
    try:
        data, _ = _checkpoint(context, resolve=False)
        if data.get("question") and not data.get("halt") and not data.get("terminalIR"):
            raise ValueError("规划中的业务问题尚未完成原生澄清与回答解释，不能生成或拒绝本批提案。")
        if data.get("halt") or data.get("terminalIR"):
            return _completed(data, "组件工作已停止，等待整批校验交付。")
        if data.get("base_proposal_id"):
            return await _advance_revision(context, data, _task_host(context), domain_rule)
        component_index = next((index for index, item in enumerate(data["items"])
                                if item["status"] != "complete"), None)
        if component_index is None:
            return _completed(data, "全部组件配置已完成，等待整批校验。")
        item = data["items"][component_index]
        if item.get("duplicateDecision", {}).get("choice") == "custom":
            result = await resolve_custom(context, data, _Questions(context, data["hostFingerprint"]),
                                          _task_host(context), item, domain_rule)
            return result or _completed(data, "已按自定义回答整理同名字段。")
        if item["operation"] == "unsupported" and item.get("independent"):
            item["completedGroups"] = len(item["groups"])
            item["status"] = "complete"
            return _completed(data, "已记录独立未支持需求及原因，继续处理其余需求；未应用或保存。")
        host = _task_host(context)
        if data.get("pending") is None and item["operation"] == "create" and (not item.get("label") or not item.get("component_name")):
            result = await _identity(context, data, host, component_index)
            if result.get("status") != "completed":
                return result
            data = result["output"]
            if data.get("halt") or data.get("terminalIR"):
                return result
            item = data["items"][component_index]
        if item.get("unresolvedPlanProperties"):
            return await _resolve_plan_properties(context, data, host, component_index, domain_rule)
        if data.get("pending") is None and item["operation"] == "property_changes":
            rules = get_component_rules(item["component_name"])
            facade = _Questions(context, data["hostFingerprint"], item.setdefault("propertyPlanAnswers", {}))
            try:
                from .properties import _definition, _operation_allowed, _policy
                from .modes import require_flow
                require_flow(host, properties=True)
                node = node_index(host["currentSchema"])[item["node_id"]]
                for prop in item["properties"]:
                    if prop not in rules.properties:
                        continue
                    definition = _definition(node, prop, host["capabilities"], host)
                    _policy(node, prop, definition, host)
                    rules.validate_handler(prop, definition)
                    if rules.related_field_enabled and prop == "relatedField":
                        from .properties import _version
                        operation = item.get("related_field_operation", "set")
                        editing = host["capabilities"].get("propertyEditing")
                        if isinstance(editing, Mapping):
                            if editing.get("enabled") is not True:
                                raise CapabilityUnavailable("PROPERTY_EDITING_DISABLED", "本轮宿主未启用属性操作。")
                            if operation not in editing.get("operations", []):
                                raise CapabilityUnavailable("OPERATION_UNSUPPORTED", "本轮属性操作范围不包含此操作。")
                        _operation_allowed(definition, operation)
                        _version(host, "form.apply_property_change")
                for operation in item.get("frozenOperations", []):
                    definition = _definition(node, operation["property"], host["capabilities"], host)
                    _operation_allowed(definition, operation["operation"])
                from .related_fields import complete_plan
                if await complete_plan(context, data, host, item, facade):
                    return _completed(data, "已整理关联字段配置，尚未修改画布。")
                if await rules.complete_property_plan(item, host, facade):
                    return _completed(data, "已明确当前字段的业务配置，等待校验。")
            except (Rejected, CapabilityUnavailable) as error:
                message = error.message if isinstance(error, Rejected) else str(error)
                data["terminalDiagnostics"] = [{"code": error.code, "message": message}]
                data["terminalIR"] = {"plan_items": [{"capability": "proposal.unsupported", "slots": {
                    "summary": message, "code": error.code}}]}
                return _completed(data, "当前字段配置未获授权，未生成部分提案。")
        if data.get("pending") is None and item["operation"] == "create":
            facade = _Questions(context, data["hostFingerprint"])
            if await resolve_creations(facade, data, host, [item], f'{item["itemId"]}:duplicate'):
                _unique_targets(data["items"])
                return _completed(data, "已记录同名字段的处理选择。")
        group_index = item["completedGroups"]
        pending = data.get("pending")
        if pending is None:
            return await _generate_group(context, data, host, component_index, domain_rule)
        if (pending["component"], pending["group"]) != (component_index, group_index):
            raise ValueError("待澄清片段不属于当前组件配置组。")
        result = await _clarify_group(context, data, host, component_index, group_index)
        if result.get("status") != "completed":
            return result
        data = result["output"]
        if data.get("halt") or data.get("terminalIR"):
            return result
        return await _accept_group(context, data, host, component_index, group_index, domain_rule)
    except _Stop as stop:
        return _stop(data, stop)
    except (Rejected, CapabilityUnavailable, ValueError, TypeError, KeyError) as error:
        return _failed(error)


def _result_kind(items):
    kinds = {item["operation"] for item in items if item.get("field") or item.get("fragments")}
    if kinds == {"create"}:
        return "form_fields"
    if kinds == {"property_changes"}:
        return "property_changes"
    if kinds == {"property_query"}:
        return "property_query"
    if kinds == {"component_description"}:
        return "component_description"
    if kinds == {"property_undo"}:
        return "property_undo"
    if kinds <= {"form_actions", "form_config"}:
        return ("form_changes" if any(entry["capability"] == "form.property.change"
                for item in items for entry in item.get("fragments", [])) else "form_actions")
    if kinds & {"property_query", "component_description", "property_undo"}:
        raise ValueError("只读查询、说明和撤销不能与写入草稿混合，未省略任何请求。")
    return "form_changes"


def _batch_items(items):
    # Keep checkpoint indices stable while placing custom edits immediately before their additions.
    edits = {}
    for index, item in enumerate(items):
        if item.get("beforeItem"):
            edits.setdefault(item["beforeItem"], []).append((index, item))
    for index, item in enumerate(items):
        if not item.get("beforeItem"):
            yield from edits.get(item["itemId"], ())
            yield index, item


def _batch_conversion_decisions(items):
    state, offset = None, 0
    for _, item in _batch_items(items):
        decisions = item.get("conversionDecisions")
        if decisions:
            if state is None:
                state = {**deepcopy(decisions), "confirmed": [], "deferred": {}}
            state["confirmed"].extend(offset + index for index in decisions.get("confirmed", []))
            for node, properties in decisions.get("deferred", {}).items():
                state["deferred"].setdefault(node, []).extend(
                    prop for prop in properties if prop not in state["deferred"].get(node, []))
        offset += bool(item.get("field")) + len(item.get("fragments", []))
    return state


def _batch_owner(data, index):
    offset = 1
    for component_index, item in _batch_items(data["items"]):
        count = int(bool(item.get("field"))) + len(item["fragments"])
        if offset <= index < offset + count:
            return component_index, item
        offset += count
    raise ValueError("整批补齐信息不能定位到冻结组件，不能猜测目标。")


def _apply_batch_ir(data, ir):
    offset = 1
    for _, item in _batch_items(data["items"]):
        if item.get("field"):
            item["field"] = deepcopy(ir["plan_items"][offset]["slots"])
            offset += 1
        count = len(item["fragments"])
        item["fragments"] = deepcopy(ir["plan_items"][offset:offset + count])
        offset += count


def _reopen_component(data, component_index, question, diagnostics=(), host=None):
    item = data["items"][component_index]
    entries = ([{"capability": "form.field.define", "slots": deepcopy(item["field"])}]
               if item.get("field") else deepcopy(item["fragments"]))
    if item.get("field"):
        entries[0]["slots"].pop("client_ref", None)
    properties = list(dict.fromkeys(prop for group in item["groups"] for prop in group))
    item.update(groups=[properties], completedGroups=0, status="pending", fragments=[])
    pending = _make_pending(item, component_index, 0, entries, host)
    pending["unresolvedProposal"] = {"question": question, "diagnostics": deepcopy(diagnostics)}
    data["pending"] = pending
    data["halt"] = "budget"


async def _collect_batch_gap(context, data, host, proposal):
    facade = _Questions(context, data["hostFingerprint"], data.setdefault("assemblyAnswers", {}))
    if "formCompletion" in proposal:
        state = proposal["formCompletion"]
        index = state["path"][1]
        _, item = _batch_owner(data, index)
        updated = await _complete_field(facade, item, state, proposal["question"], host,
            lambda attempt: f"{item['itemId']}:batch:{state['slot']}:r{attempt}")
        _apply_batch_ir(data, updated)
        return updated
    if "conversionGuidance" in proposal:
        state = proposal["conversionGuidance"]
        _, item = _batch_owner(data, state["pending"]["index"])
        decisions = await _conversion_answer(facade, item, proposal, host)
        updated = decisions.pop("ir")
        decisions.pop("pending", None)
        data["batchDecisions"] = decisions
        _apply_batch_ir(data, updated)
        return updated
    candidates = [(index, item) for index, item in enumerate(data["items"])
                  if item["operation"] in {"create", "property_changes", "form_actions", "form_config"}]
    diagnostic = next((entry for entry in proposal.get("diagnostics", []) if entry.get("nodeId") or entry.get("fieldIndex") is not None), {})
    if diagnostic.get("nodeId"):
        candidates = [(index, item) for index, item in candidates if item.get("node_id") == diagnostic["nodeId"]]
    elif diagnostic.get("fieldIndex") is not None:
        fields = [(index, item) for index, item in candidates if item.get("field")]
        position = diagnostic["fieldIndex"]
        candidates = [fields[position]] if isinstance(position, int) and 0 <= position < len(fields) else []
    if not candidates:
        raise ValueError("整批业务缺口没有可定位的组件；未交付部分草稿。")
    if len(candidates) == 1:
        component_index, _ = candidates[0]
    else:
        answer = await facade.request(key="component_work:batch:owner", question="整批草稿仍有以下问题：" +
            proposal.get("question", proposal["summary"]) + "\n请先选择需要补充说明的组件。",
            options=[{"id": item["itemId"], "label": item.get("label") or "表单容器"} for _, item in candidates],
            allow_free_text=False, max_rounds=128)
        selected = _answer_value(answer, "selected_option_id")
        chosen = [index for index, item in candidates if item["itemId"] == selected]
        if len(chosen) != 1:
            raise ValueError("整批补齐目标不属于冻结组件。")
        component_index = chosen[0]
    _reopen_component(data, component_index, proposal.get("question", proposal["summary"]),
                      proposal.get("diagnostics", []), host)
    return None


async def _assemble(context):
    try:
        data, host = _checkpoint(context)
        if data.get("question") and not data.get("halt") and not data.get("terminalIR"):
            raise ValueError("尚有未完成的规划业务澄清，不能交付或拒绝本批提案。")
        if not data.get("halt") and not data.get("terminalIR") and not data.get("base_proposal_id"):
            if any(item["status"] != "complete" for item in data["items"]):
                data["halt"] = "budget"
            else:
                facade = _Questions(context, data["hostFingerprint"], data.setdefault("assemblyAnswers", {}))
                for index, item in enumerate(data["items"]):
                    if not item.get("field") and not item.get("fragments"):
                        continue
                    ir = _component_ir(data, item, [])
                    # Skip only an identical single-item check; the batch is still compiled below.
                    if item.get("validatedComponent") == _component_validation(ir, item.get("conversionDecisions")):
                        continue
                    temporary = deepcopy(item)
                    entries = ([{"capability": "form.field.define", "slots": deepcopy(item["field"])}]
                               if item.get("field") else deepcopy(item["fragments"]))
                    temporary["fragments"] = []
                    pending = {"component": index, "group": max(0, len(item["groups"]) - 1), "entries": entries}
                    await _resolve_component(facade, data, temporary, pending, _component_ir(data, temporary, entries), host)
                    if data.get("terminalIR"):
                        break
                    if pending.get("unresolvedProposal") or pending.get("conflict"):
                        _reopen_component(data, index, pending.get("conflict") or pending["unresolvedProposal"]["question"],
                                          pending.get("unresolvedProposal", {}).get("diagnostics", []), host)
                        break
                    if pending.get("resolvedField"):
                        item["field"] = pending["resolvedField"]
                    if temporary.get("conversionDecisions"):
                        item["conversionDecisions"] = temporary["conversionDecisions"]
                    if item["operation"] != "create":
                        item["fragments"] = pending["entries"]
        if data.get("halt"):
            state = "proposal.no_change" if data["halt"] == "cancelled" else "proposal.needs_clarification"
            slots = {"summary": "已取消本次需求，未生成或应用变更。" if data["halt"] == "cancelled" else
                     "逐组件草稿尚未完成，未生成可确认提案。", "request_intent": "other"}
            if state.endswith("needs_clarification"):
                slots.update(question="请继续补齐当前组件的信息。", clarification_kind="other", code="COMPONENT_WORK_PENDING")
            ir = {"plan_items": [{"capability": state, "slots": slots}]}
        elif data.get("terminalIR"):
            ir = data["terminalIR"]
        elif data.get("base_proposal_id"):
            if not data.get("revisionIR"):
                raise ValueError("草稿续改尚未完成，不能交付部分提案。")
            ir = data["revisionIR"]
            _validate_revision_additions(ir, data)
        else:
            if any(item["status"] != "complete" for item in data["items"]):
                raise ValueError("骨架尚有未完成组件，不能汇总部分ready提案。")
            work = []
            for _, item in _batch_items(data["items"]):
                if item.get("field"):
                    work.append({"capability": "form.field.define", "slots": item["field"]})
                work.extend(item["fragments"])
            if not work:
                unsupported = next((item for item in data["items"]
                                    if item["operation"] == "unsupported" and item.get("independent")), None)
                state = "proposal.unsupported" if unsupported else "proposal.no_change"
                explanations = "\n".join(dict.fromkeys(
                    item["requirements"] for item in data["items"] if item["operation"] == "no_change"
                ))
                unchanged_summary = ("保留已有字段，无需新增或修改。" if any(
                    item.get("duplicateDecision") for item in data["items"]
                ) else explanations or data["summary"])
                slots = {"summary": (unsupported.get("omissionReason") or unsupported["requirements"])
                         if unsupported else unchanged_summary, "request_intent": "other"}
                if unsupported:
                    slots["code"] = unsupported.get("omissionCode", "UNSUPPORTED_COMPONENT_REQUIREMENT")
                ir = {"plan_items": [{"capability": state, "slots": slots}]}
            else:
                begin = {"summary": data["summary"], "request_intent": data["request_intent"],
                         "result_kind": _result_kind(data["items"]), "mode": data["mode"]}
                if "title" in data:
                    begin["title"] = data["title"]
                if begin["result_kind"] == "component_description":
                    begin.pop("mode")
                    begin["request_intent"] = "other"
                elif "target" in data:
                    begin["target"] = data["target"]
                ir = {"plan_items": [{"capability": "proposal.begin", "slots": begin}, *work]}
        for _ in range(120):
            result = compile_form_proposal(
                ir, host, preserve_unspecified_properties=True,
                _conversion_decisions=data.get("batchDecisions") or _batch_conversion_decisions(data["items"]))
            if result.get("status") != "completed":
                return {**result, "abort_run": True}
            proposal = result["output"]["form_proposal"]
            if proposal.get("status") != "needs_clarification" or data.get("halt"):
                break
            if data.get("base_proposal_id"):
                from .conversion_guidance import collect_conversion_guidance
                from .completion import collect_completion
                for key, collect in (("conversionGuidance", collect_conversion_guidance),
                                     ("formCompletion", collect_completion)):
                    if key in proposal:
                        collected = await collect(context, {"proposal": proposal, "diagnostics": [],
                                                            "original_input": data["original_input"]})
                        if collected.get("status") != "completed":
                            return {**collected, "abort_run": True}
                        _check_current(context, data)
                        proposal = collected["output"]["proposal"]
                break
            updated = await _collect_batch_gap(context, data, host, proposal)
            if updated is None:
                # Exact IR remains in the affected component; unrelated completed items are untouched.
                data["batchGap"] = {"question": proposal.get("question"),
                                    "diagnostics": deepcopy(proposal.get("diagnostics", []))}
                data["halt"] = "budget"
                break
            ir = updated
        else:
            raise _Stop("budget")
        if proposal.get("status") == "unsupported" and data.get("terminalDiagnostics"):
            proposal["diagnostics"] = data["terminalDiagnostics"]
        document_source = data.get("documentSource", {})
        if document_source.get("status") == "partial":
            partial_notice = (
                "本次证据只覆盖文档定位范围，不能确认全文字段均已读取；本提案仅包含已识别且通过校验的字段，"
                "请核对原文并确认是否需要补充遗漏字段。"
                if evidence_is_scope_limited(data.get("documentEvidence", {})) else
                "文档解析材料可能不完整；本提案仅包含已识别且通过校验的字段，"
                "请核对原文并确认是否需要补充遗漏字段。"
            )
            proposal["summary"] += "\n" + partial_notice
            diagnostic = {"code": "DOCUMENT_EVIDENCE_PARTIAL", "message": partial_notice}
            diagnostics = proposal.setdefault("diagnostics", [])
            if diagnostic not in diagnostics:
                diagnostics.append(diagnostic)
        omitted, details = [], []
        for index, item in enumerate(data["items"], 1):
            if item["operation"] == "unsupported" and item.get("independent"):
                omitted.append(item)
                details.append(f'“{item.get("label") or "第" + str(index) + "项组件"}”：'
                               f'{item.get("omissionReason") or item["requirements"]}')
        if omitted:
            if proposal.get("status") == "ready" and proposal.get("actions"):
                proposal["summary"] = "已为可独立完成的需求生成待确认提案，仍需确认应用。\n" + proposal["summary"]
            warning = (
                '<span style="color: #cf222e;">⚠️ 以下独立需求未纳入，未应用或保存任何修改：<br>'
                + "<br>".join(f"• {escape(detail)}" for detail in details)
                + "</span>"
            )
            proposal["summary"] += "\n" + warning
            diagnostics = proposal.setdefault("diagnostics", [])
            for item, detail in zip(omitted, details):
                diagnostic = {"code": item.get("omissionCode", "UNSUPPORTED_COMPONENT_REQUIREMENT"),
                              "message": detail}
                if diagnostic not in diagnostics:
                    diagnostics.append(diagnostic)
        if data.get("skippedRequiredProperties"):
            from .properties import _append_skipped_required
            _append_skipped_required(proposal, data["skippedRequiredProperties"])
        excluded = data.get("documentSource", {}).get("excluded_requirements", [])
        if excluded:
            proposal["summary"] += "\n按本轮已确认范围，以下内容暂不导入：\n" + "\n".join(
                "- " + entry["requirement"] for entry in excluded
            )
        if proposal.get("status") == "needs_clarification":
            # Completion internals are not an alternative public resume protocol.
            for key in ("actions", "presentation", "mode", "actionVersion", "formCompletion", "conversionGuidance", "fieldClarification"):
                proposal.pop(key, None)
            snapshot = {key: value for key, value in data.items() if key != "proposalChunks"}
            snapshot.setdefault("halt", "budget")
            proposal["componentWork"] = _budget(snapshot)
            proposal["question"] = (data.get("revisionQuestion", {}).get("question")
                or data.get("pending", {}).get("conflict")
                or data.get("pending", {}).get("unresolvedProposal", {}).get("question")
                or next((entry["slots"].get("question") for entry in data.get("pending", {}).get("entries", [])
                         if entry["capability"] == "proposal.needs_clarification"), None)
                or data.get("question") or proposal.get("question"))
        serialized = json.dumps(proposal, ensure_ascii=False, allow_nan=False)
        data["proposalChunks"] = [serialized[index:index + 3000] for index in range(0, len(serialized), 3000)]
        if proposal.get("componentWork"):
            data = {"version": _VERSION, "original_input": "内部已完成的可恢复草稿交付", "items": [
                {"itemId": item["itemId"], "operation": item["operation"]} for item in data["items"]],
                "hostFingerprint": data["hostFingerprint"], "proposalChunks": data["proposalChunks"]}
        summary = _proposal_progress_summary(proposal)
        if details:
            summary += "\n仍有未纳入方案的需求，详情见下方说明。"
        return _completed(data, summary)
    except _Stop as stop:
        data["halt"] = stop.kind
        return await _assemble(_PlanContext(context, data))
    except (Rejected, ValueError, TypeError, KeyError) as error:
        return _failed(error, "component_work_assembly_invalid")


PROCESS_STEP = "form_work_process"


async def _serial_tasks(context, domain_rule, *, assemble=False):
    from .work_checkpoint import WorkCheckpoint
    try:
        def validate(data):
            _validate_checkpoint(context, data)

        runtime = WorkCheckpoint(context, ASSEMBLE_STEP if assemble else PROCESS_STEP, validate)
        restored = await runtime.restore()
        if restored:
            data, stage = runtime.state, runtime.stage
        else:
            data, _ = _checkpoint(context, resolve=False)
            stage = "assemble" if assemble else "preflight"
            runtime.begin(stage, data)
            await runtime.save()
        while True:
            current = _PlanContext(context, _WorkState(deepcopy(data)))
            current._work_checkpoint = runtime
            if stage == "preflight":
                result = await _preflight(current)
            elif stage == "replan":
                result = await _replan(current, domain_rule)
            elif stage == "work":
                result = await _advance_work(current, domain_rule)
            elif stage == "assemble":
                result = await _assemble(current)
            else:
                raise ValueError("未知串行工作阶段，不能跳过整批校验。")
            result = _validate_step_result(result, stage)
            if result.get("status") != "completed":
                return result
            updated = result["output"]
            if stage == "preflight":
                next_stage = "replan" if updated.get("plan_answer") else "work"
            elif stage == "replan":
                next_stage = "preflight"
            elif stage == "work":
                next_stage = "work"
            else:
                next_stage = "done"
            runtime.begin(next_stage, updated)
            await runtime.save()
            if (assemble or next_stage == "done" or updated.get("halt") or updated.get("terminalIR")
                    or updated.get("base_proposal_id") and updated.get("revisionIR")
                    or next_stage == "work" and all(item["status"] == "complete" for item in updated["items"])):
                if stage == "work":
                    result = {**result, "summary": _work_summary(data, updated)}
                return {**result, "output": dict(updated)}
            if stage == next_stage and updated == data:
                raise ValueError("当前任务没有推进，不能空转或交付部分草稿。")
            data, stage = runtime.state, next_stage
    except (Rejected, ValueError, TypeError, KeyError) as error:
        return _failed(error, "component_serial_work_invalid")


def register_component_workflow(builder, *, domain_rule, deliver) -> list[str]:
    """Register static serial stages, independent of the number of tasks."""
    keys = []

    stage_copy = {
        WORK_PLAN_STEP: ("正在梳理本次表单需求", "本次表单需求已梳理"),
        PROCESS_STEP: ("正在整理字段配置", "字段配置已整理"),
        ASSEMBLE_STEP: ("正在检查整份方案", "方案检查完成"),
        FORM_PROPOSAL_STEP: ("正在整理方案结果", "方案结果已整理"),
    }

    def register(key, title, handler, *, original=False, final=False):
        running_title, completed_title = stage_copy[key]
        options = {"key": key, "title": title, "running_title": running_title,
                   "completed_title": completed_title, "handler": traced_step(key)(handler),
                   "input_from": "original_input" if original else "previous_step",
                   "output_type": "json" if final else "internal",
                   "output_visibility": "final_artifact" if final else "internal",
                   "reasoning_visibility": "visible" if key in {WORK_PLAN_STEP, PROCESS_STEP} else "trace_only",
                   "timeout_ms": 0 if key in {WORK_PLAN_STEP, PROCESS_STEP, ASSEMBLE_STEP} else 120000}
        if final:
            options["output_contract"] = FORM_PROPOSAL_CONTRACT
        builder.pipeline_step(**options)
        keys.append(key)

    async def plan(context):
        return await _plan(context, domain_rule)

    async def finish(context):
        try:
            data, _ = _checkpoint(context, resolve=False)
            chunks = data.get("proposalChunks")
            proposal = json.loads("".join(chunks)) if isinstance(chunks, list) else None
            if not isinstance(proposal, dict):
                raise ValueError("缺少整批校验结果，不能交付确认。")
            return await deliver(context, proposal, [])
        except (Rejected, ValueError, TypeError, KeyError) as error:
            return _failed(error)

    async def process(context):
        return await _serial_tasks(context, domain_rule)

    async def assemble(context):
        return await _serial_tasks(context, domain_rule, assemble=True)

    register(WORK_PLAN_STEP, "梳理本次表单需求", plan, original=True)
    register(PROCESS_STEP, "整理字段配置", process)
    register(ASSEMBLE_STEP, "检查整份方案", assemble)
    register(FORM_PROPOSAL_STEP, "整理方案结果", finish, final=True)
    return keys
