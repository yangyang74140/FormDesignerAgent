"""Prompt rules for the current existing-property work group."""
from __future__ import annotations

from typing import Any, Mapping

_COMPONENT_GROUP_RULES = [
    "本次仅生成已冻结component_work的当前属性组，写入范围由component_work.requirements、properties及本轮能力菜单共同限定。shared_requirements保留共同约束；未拆分作用域时user_input保留完整原始需求，不是要求本组重新执行整批所有操作；其他组件或组交由各自工作项处理。independently_unsupported明确列出已单独登记的独立未支持需求，由Python最终解释；不得因原文出现这些移动等操作再次否决当前已授权属性，也不先询问是否接受仅改名。未登记的范围冲突、必须同时成立的条件、必要约束、依赖及安全问题仍阻断，不能自行删要求或扩大能力。",
    "只输出{plan_items:[{capability,slots},...]}，仅使用当前菜单；完整属性片段直接使用form.property.change，不要求proposal.*状态，不输出proposal.begin、最终form_proposal、actions、presentation或before/after。只有本组确有业务缺口、能力缺失或无变更时才按菜单返回对应状态，不能把已独立登记的其他需求当作本组缺口。",
    "每个当前语义属性一条form.property.change，固定原node_id，operation与value遵循真实规则；不输出其他组、原始动作或完整Schema。Python回填内部骨架并整批编译唯一待确认草稿，用户仍须确认应用，但不为已明确的独立改名追加生成前确认。",
]

_RULES = [
    "先按真实快照唯一绑定目标node_id；可用node_label/node_name或use_selection=true定位，但不把selection自动当作唯一目标。改标题后仍绑定最初同一node_id，不重新查找。目标不唯一先澄清，不猜身份。复制还要读取真实source_node_id/source_property，不能复制身份或未加载的来源。",
    "property使用本轮capabilities.components中已加载的语义键；operation仅set/clear/unset/reset/copy。set必须有value；clear/unset/reset不带value，不能把null、空对象、清空、删除和重置混同。copy使用真实source_node_id和source_property。用户明确要求selected=true，额外建议selected=false。before和动作依赖由Python从完整快照生成。",
    "host_context仅是按需模型视图，独立完整快照用于编译；requirement_scope不是能力授权。每项均须满足本轮宿主操作授权、节点策略、专用处理器、值Schema、条件和最终候选校验。缺少所需规则、授权、来源或处理器时说明具体组件、配置项和原因，不猜值、不改指纹、不让用户手填内部身份或能力目录。",
    "字段保存状态只依据本轮真实currentSchema字段props.sourceFieldId：有效值表示已入库，缺失或空值表示未入库，不从saved/isSaved/persisted/disabledName/bindingState推断，也不要求补saved=false。属性视图savedLock是合并后的有效保存锁；editableAfterSave=true且savedLock=false的属性不能仅因saved、disabledName或sourceFieldId拒绝。节点显式lockedProperties/readOnlyProperties、操作授权仍有效；savedLock=true才按保存状态处理。不能要求用户先保存、更换目标或绕过节点锁。",
    "语义属性写操作仅PC Flow；只读取canvas.deviceMode和layoutMode，空值默认pc/flow，非法值或布局冲突明确unsupported，不从schema.grid猜布局。除多字段统一设置required时逐字段跳过不合规目标外，范围限制或能力缺失仍按整批拒绝处理；全局协议、动作版本、快照或目录结构错误不得按字段跳过。",
    "使用真实valueSchema、description、options和dependencies确定值类型、范围、枚举、复合结构及依赖；默认值须满足最终约束，同批启用开关与子配置须兼容。四类平面选择组件保留已有唯一数字保存值和真实引用，非数字选项值由编译器按本轮规则确定性改码；级联路径等专有值保留真实类型，不猜编码、默认阈值或动态来源。相关静态配置不以运行时服务接入为前提；已登记组件已有字段的relatedField支持set/clear，两轮原生问题和目标组件真实目录由Python固定，按confirmed/frozenOperations原样保留，不串用其他组件的目录或类型；新增关联、监控及公式等暂缓配置不能用ID、URL或任意对象绕过。",
    "字段标题更新label，已有数据库字段名称name及身份绑定禁止修改。用户要求禁用时，不能自行替换为edit=false、readOnly、禁止手工编辑或其他未授权配置；缺少真实禁用语义时明确说明暂不支持禁用。",
    "歧义只询问影响本次结果的业务信息，使用question及可选choices和clarification_kind=property/target/other；外层保持问题澄清，题目简短，不问新增字段或表单用途，不重复已知要求。面向用户的summary、question和拒绝原因使用面板标准中文名和真实选项名，不展示JSON、槽位键或要求填写代码。",
    "校验失败按具体diagnostics说明，不把INVALID_VALUE猜成宿主缺失、版本过旧或鉴权失败。完整校验后仅生成同一份待确认草稿；等待用户确认应用，暂不保存。配置成功不等于查重、公式计算、远程选择或其他运行效果已经执行。",
]


def property_group_rules(scope: Mapping[str, Any]) -> list[str]:
    properties = {item["property"] for item in scope["properties"]}
    rules = [*_COMPONENT_GROUP_RULES, *_RULES]
    if "descriptionDisplay" in properties:
        rules.append("描述显示方式按授权可设平铺text或问号icon，不因全局extraType、保存或入库拒绝或要求先改全局设置；局部写入与展示优先级分开，不擅自改全局。")
    components = {item.get("component_name") for item in scope["properties"]}
    if components & {"SelectSingle", "SelectMulti", "Radio.Group", "CheckboxGroup"} and properties & {"options", "enableColor", "relatedParentField"}:
        rules.append("四类选择组件的选项value须为字段内唯一ASCII数字字符串；保留已有唯一数字原串（含0、前导零），其他值由编译器按真实nextValueSeed、已有数字最大值和1确定性分配，不由模型猜码。options使用非空补丁数组，每项读取最新options/dataSource的真实primaryKey；option-patches.v1仅允许label/disabled/color，不能改value；仅真实option-patches.v2可原子同步数字编码、静态默认值、activeKey、nextValueSeed及已知静态父子引用。需改码的已入库或状态未知字段、受影响已入库引用及公式或未知引用须明确阻断。默认值使用真实选项值，颜色用enableColor，保留同批依赖，不自动扫写无关字段。")
    if "CascaderSelect" in components and "options" in properties:
        from .components.definitions.CascaderSelect import OPTION_FILL_RULE
        rules.append(OPTION_FILL_RULE)
        rules.append("级联选择的数据源是静态树，不需要接口，不套用四类平面选择组件的数字编码或primaryKey补丁。"
                     "仅用一条options set填写完整entries槽位，由Python构造最终树；"
                     "清空填{entries:[]}，整体重配不先清空再新增。"
                     "数据源实际变化时由同一专用处理器原子清空默认值为null，即使旧路径仍有效；"
                     "不另生成默认值清空动作、不同时设置新的默认路径；内容未变不清空。"
                     "保留未删除且路径和值类型未变的旧节点元数据，但不在新节点生成code或其他未知静态键；"
                     "已有静态元数据不等于接口配置。已入库破坏性修改及受影响引用由编译器和宿主拒绝，不能通过改标签冒充换值。")
    if any(item.get("component_name") == "Radio.Group" for item in scope["properties"]) and properties & {"options", "enableColor"}:
        from .components.definitions.RadioGroup import COLOR_RULE
        rules.append(COLOR_RULE)
    if "numericRange" in properties:
        rules.append("已有数字字段的上下限、开关及提示只用一条numericRange动作，不能因面板叶子未单独授权而拒绝。"
                     "set用{min:{value:数字,message?:提示},max:{value:数字,message?:提示}}表达最终范围。"
                     "仅改部分边界或提示时，从真实快照保留未要求修改的已启用边界和提示，未知必需值才澄清；"
                     "省略一侧会关闭并清理该侧，只请求关闭整组时用clear。")
    if properties & {"selectionLimit", "textLengthLimit"}:
        rules.append("selectionLimit用{count:整数,message:提示}。textLengthLimit开启须真实正整数阈值；"
                     "confirmed中的上限已由Python从用户明确值、当前合法阈值或原生回答确定，不得改写。"
                     "未知时请求业务澄清，默认200字须用户选择后才使用，不把布尔值当数字；关闭用clear。"
                     "不能拆showLimitHint/textMaxLength底层叶子或把缺失、空对象当作关闭。")
    if properties & {"isUnique", "uniqueMessage"}:
        rules.append("不允许重复值isUnique与提示uniqueMessage仅配置属性，不以查重服务为前提；提示依赖最终isUnique=true，不声称已执行查重。")

    return rules
