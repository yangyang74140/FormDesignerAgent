"""Small generation requests for explicitly classified existing-property changes."""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping

from .model_context import model_host_context
from .proposal import proposal_capabilities
from .requirements import is_existing_property_scope

_PROPERTY_CAPABILITIES = {
    "proposal.begin", "proposal.needs_clarification", "proposal.unsupported",
    "proposal.no_change", "form.property.change",
}

_REQUEST_RULES = [
    "本轮仅准备已有组件的语义属性变更。完整保留user_input中的全部要求、顺序及澄清前已确认配置，不静默省略、替换、拆批或交付部分成功。唯一逐字段部分成功场景是用户明确要求对至少两个已有字段统一设置required：保留每个目标的必填操作，Python只跳过本地不支持、宿主未授权或节点锁定的字段并在结果提示；其他满足条件的操作继续进入同一提案，不绕过授权。若原需求还含新增、删除、移动、转换、查询、撤销、规则或联动等其他操作，明确说明范围冲突并拒绝，不能忽略其他操作后生成ready。",
    "只输出严格JSON，根对象必须且只能是{plan_items:[{capability,slots},...]}，每项含capability字符串和slots对象。必须且只能有一个proposal.*状态项目。不得输出代码围栏、解释文字或最终form_proposal、actions、presentation、before/after；Python负责整批编译和最终草稿。",
    "完整变更使用proposal.begin，slots={summary,result_kind:property_changes,mode:append}；后续每个完整语义操作一条form.property.change，不使用原始form.update_component绕行，不重复已有节点或改写Schema。歧义用proposal.needs_clarification，能力不足用proposal.unsupported，已满足需求可用proposal.no_change。最终提案须协商本轮真实form_change_proposal.v1、form_change_actions.v1及shared.form-change-confirm，不回退旧契约。",
]

_COMPONENT_GROUP_RULES = [
    "本次仅生成已冻结component_work的当前属性组，写入范围由component_work.requirements、properties及本轮能力菜单共同限定。user_input保留原始需求与共同约束，不是要求本组重新执行整批所有操作；其他组件或组交由各自工作项处理。independently_unsupported明确列出已单独登记的独立未支持需求，由Python最终解释；不得因原文出现这些移动等操作再次否决当前已授权属性，也不先询问是否接受仅改名。未登记的范围冲突、必须同时成立的条件、必要约束、依赖及安全问题仍阻断，不能自行删要求或扩大能力。",
    "只输出{plan_items:[{capability,slots},...]}，仅使用当前菜单；完整属性片段直接使用form.property.change，不要求proposal.*状态，不输出proposal.begin、最终form_proposal、actions、presentation或before/after。只有本组确有业务缺口、能力缺失或无变更时才按菜单返回对应状态，不能把已独立登记的其他需求当作本组缺口。",
    "每个当前语义属性一条form.property.change，固定原node_id，operation与value遵循真实规则；不输出其他组、原始动作或完整Schema。Python回填内部骨架并整批编译唯一待确认草稿，用户仍须确认应用，但不为已明确的独立改名追加生成前确认。",
]

_RULES = [
    "先按真实快照唯一绑定目标node_id；可用node_label/node_name或use_selection=true定位，但不把selection自动当作唯一目标。改标题后仍绑定最初同一node_id，不重新查找。目标不唯一先澄清，不猜身份。复制还要读取真实source_node_id/source_property，不能复制身份或未加载的来源。",
    "property使用本轮capabilities.components中已加载的语义键；operation仅set/clear/unset/reset/copy。set必须有value；clear/unset/reset不带value，不能把null、空对象、清空、删除和重置混同。copy使用真实source_node_id和source_property。用户明确要求selected=true，额外建议selected=false。before和动作依赖由Python从完整快照生成。",
    "host_context仅是按需模型视图，独立完整快照用于编译；requirement_scope不是能力授权。每项均须满足本轮宿主操作授权、节点策略、专用处理器、值Schema、条件和最终候选校验。缺少所需规则、授权、来源或处理器时说明具体组件、配置项和原因，不猜值、不改指纹、不让用户手填内部身份或能力目录。",
    "字段保存状态只依据本轮真实currentSchema字段props.sourceFieldId：有效值表示已入库，缺失或空值表示未入库，不从saved/isSaved/persisted/disabledName/bindingState推断，也不要求补saved=false。属性视图savedLock是合并后的有效保存锁；editableAfterSave=true且savedLock=false的属性不能仅因saved、disabledName或sourceFieldId拒绝。节点显式lockedProperties/readOnlyProperties、操作授权仍有效；savedLock=true才按保存状态处理。不能要求用户先保存、更换目标或绕过节点锁。",
    "语义属性写操作仅PC Flow；只读取canvas.deviceMode和layoutMode，空值默认pc/flow，非法值或布局冲突明确unsupported，不从schema.grid猜布局。除多字段统一设置required时逐字段跳过不合规目标外，范围限制或能力缺失仍按整批拒绝处理；全局协议、动作版本、快照或目录结构错误不得按字段跳过。",
    "使用真实valueSchema、description、options和dependencies确定值类型、范围、枚举、复合结构及依赖；默认值须满足最终约束，同批启用开关与子配置须兼容。保留已有唯一数字保存值和真实引用；非数字选项值由编译器按本轮规则确定性改码，不猜编码、默认阈值或动态来源。相关静态配置不以运行时服务接入为前提；接口依赖的关联来源、监控及公式等暂缓配置不能用ID、URL或任意对象绕过。",
    "字段标题更新label，已有数据库字段名称name及身份绑定禁止修改。用户要求禁用时，不能自行替换为edit=false、readOnly、禁止手工编辑或其他未授权配置；缺少真实禁用语义时明确说明暂不支持禁用。",
    "歧义只询问影响本次结果的业务信息，使用question及可选choices和clarification_kind=property/target/other；外层保持问题澄清，题目简短，不问新增字段或表单用途，不重复已知要求。面向用户的summary、question和拒绝原因使用面板标准中文名和真实选项名，不展示JSON、槽位键或要求填写代码。",
    "校验失败按具体diagnostics说明，不把INVALID_VALUE猜成宿主缺失、版本过旧或鉴权失败。完整校验后仅生成同一份待确认草稿；等待用户确认应用，暂不保存。配置成功不等于查重、公式计算、远程选择或其他运行效果已经执行。",
]


def property_generation_request(host: Mapping[str, Any], scope: Mapping[str, Any], user_input: Any,
                                domain_rule: str, *, form_creation_confirmed: bool = False,
                                component_group: bool = False) -> dict | None:
    if not is_existing_property_scope(scope, host):
        return None
    menu = [entry for entry in proposal_capabilities(host, components=[], properties=[])
            if entry["capability"] in _PROPERTY_CAPABILITIES
            and not (component_group and entry["capability"] == "proposal.begin")]
    for entry in menu:
        schema = entry["slots_schema"]
        if entry["capability"] == "proposal.begin":
            schema["properties"]["result_kind"]["enum"] = ["property_changes"]
            schema["properties"]["mode"]["enum"] = ["append"]
            schema["properties"].pop("target", None)
        if entry["capability"] == "proposal.needs_clarification":
            for key in ("field_draft", "scenario_options"):
                schema["properties"].pop(key, None)
            schema["properties"]["clarification_kind"]["enum"] = ["property", "target", "other"]

    visible = model_host_context(host, scope)
    visible.pop("fieldClarificationComponents", None)
    for metadata in visible["capabilities"]["components"].values():
        metadata.pop("create", None)
        metadata.pop("writableProps", None)
    for key in ("componentCreation", "componentConversion"):
        visible["capabilities"].pop(key, None)

    properties = {item["property"] for item in scope["properties"]}
    rules = [domain_rule, *(_COMPONENT_GROUP_RULES if component_group else _REQUEST_RULES), *_RULES]
    if "descriptionDisplay" in properties:
        rules.append("描述显示方式按授权可设平铺text或问号icon，不因全局extraType、保存或入库拒绝或要求先改全局设置；局部写入与展示优先级分开，不擅自改全局。")
    if properties & {"options", "enableColor", "relatedParentField"}:
        rules.append("四类选择组件的选项value须为字段内唯一ASCII数字字符串；保留已有唯一数字原串（含0、前导零），其他值由编译器按真实nextValueSeed、已有数字最大值和1确定性分配，不由模型猜码。options使用非空补丁数组，每项读取最新options/dataSource的真实primaryKey；option-patches.v1仅允许label/disabled/color，不能改value；仅真实option-patches.v2可原子同步数字编码、静态默认值、activeKey、nextValueSeed及已知静态父子引用。需改码的已入库或状态未知字段、受影响已入库引用及公式或未知引用须明确阻断。默认值使用真实选项值，颜色用enableColor，保留同批依赖，不自动扫写无关字段。")
    if "numericRange" in properties:
        rules.append("已有数字字段的上下限、开关及提示只用一条numericRange动作，不能因面板叶子未单独授权而拒绝。"
                     "set用{min:{value:数字,message?:提示},max:{value:数字,message?:提示}}表达最终范围。"
                     "仅改部分边界或提示时，从真实快照保留未要求修改的已启用边界和提示，未知必需值才澄清；"
                     "省略一侧会关闭并清理该侧，只请求关闭整组时用clear。")
    if properties & {"selectionLimit", "textLengthLimit"}:
        rules.append("selectionLimit用{count:整数,message:提示}。textLengthLimit开启须真实正整数阈值，未知则澄清，关闭用clear；不能拆底层叶子或把缺失、空对象当作关闭。")
    if properties & {"isUnique", "uniqueMessage"}:
        rules.append("不允许重复值isUnique与提示uniqueMessage仅配置属性，不以查重服务为前提；提示依赖最终isUnique=true，不声称已执行查重。")

    examples = []
    target = next((node for node in host["currentSchema"]["fields"]
                   if node.get("id") in scope["node_ids"]
                   and {"component_name": node.get("componentName"), "property": "label"} in scope["properties"]), None)
    if target is not None:
        examples.append({"input": "示例：把该已有字段的字段标题改为新标题，其他配置保留。",
                         "output": {"plan_items": [
            {"capability": "proposal.begin", "slots": {
                "summary": "修改字段标题。", "result_kind": "property_changes", "mode": "append"}},
            {"capability": "form.property.change", "slots": {
                "node_id": target["id"], "property": "label", "operation": "set", "value": "新标题", "selected": True}},
        ]}})
    examples.extend([
        {"input": "目标字段标题相同，无法唯一定位。", "output": {"plan_items": [
            {"capability": "proposal.needs_clarification", "slots": {
                "summary": "需要确认目标字段。", "question": "你希望修改哪一个同名字段？", "clarification_kind": "target"}},
        ]}},
        {"input": "某项明确要求未获本轮宿主授权。", "output": {"plan_items": [
            {"capability": "proposal.unsupported", "slots": {
                "summary": "本次配置未获宿主授权，暂未生成变更草稿。", "code": "UNSUPPORTED_PROPERTY"}},
        ]}},
    ])
    if component_group:
        for example in examples:
            example["output"]["plan_items"] = [entry for entry in example["output"]["plan_items"]
                                               if entry["capability"] != "proposal.begin"]
    return {"input_data": {"user_input": deepcopy(user_input), "host_context": visible,
                           "requirement_scope": deepcopy(scope), "form_creation_confirmed": form_creation_confirmed},
            "allowed_capabilities": menu, "prompt_rules": rules, "examples": examples}
