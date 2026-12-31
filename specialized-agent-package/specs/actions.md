# 表单动作规范

这是本次实施的单一动作契约。这些是表单动作，不复用页面动作的 payload 或执行器。2026-11-23 用户指定的本地设计器已接入 PC Flow 既有属性处理器的解析、复验和原子应用；不能以 Agent ready 推断其他动作可执行，也不能据此宣称已部署。

## 未应用提案续改（1.3.11）

2026-12-15 合并后，实际注册的逐组件流水线在 `form.work.plan.slots.base_proposal_id` 冻结本轮选定完整草稿，规划项只声明相关要求与需要读取的规则；原草稿动作所需范围由Python补齐。续改在共享工作步骤中生成 `draft_revision` 内部IR，每步最多一次模型调用并先保存检查点；整批汇总复用下述确定性续改编译器，不回退旧注册链或丢弃未修改动作。原草稿模式固定，草稿节点不进入已有节点选择，不重复新建确认；业务问题、暂停恢复和10轮预算仍在原Run推进。运行绑定另保留完整 `proposalDraft` 及应用标记，卡片编辑或应用后不能继续交付旧基准。普通新需求不自动消费无关草稿，附件入口与最终Apply协议保持独立。

此为项目业务上下文和内部IR，不扩展平台invoke、SDK或最终Apply协议。宿主仍每轮提供完整真实画布、target/revision和form_context.v2；上下文可选 `proposalDraft` 为选定版本的完整可编辑ready提案。它必须保留生成时 `snapshotFingerprint`、target、contractVersion、mode、actions及依赖、before与展示信息。不能把提案候选Schema覆盖currentSchema，不能只传proposalId、摘要或选择ID列表；用户编辑与勾选必须先按现有唯一草稿规则处理。

`context.proposalId`（兼容 `proposal_id`）只记录最近成功应用提案；两个非空标记冲突拒绝，不把“生成成功”当作“应用成功”。需求分析 `base_proposal_id` 必须匹配本轮完整pending草稿；读规则或另起新需求不选择基准。没有可用完整草稿时不靠模型记忆补造可执行内容。平台是否将完整历史JSON注入模型须另行验证；本实现不虚构产物补读工具。

纯提案问答也通过同一注册流水线：规划选择当前完整草稿的 `base_proposal_id`，工作项仅 `operation=no_change`、`request_intent=other`，保留用户问题。后续只读步骤仅允许 `proposal.no_change`、`proposal.needs_clarification`、`proposal.unsupported`，意图固定 `other`，槽位拒绝额外键。回答放 `proposal.no_change.slots.summary`，不生成动作或 `draft_revision`，最终不携带 `baseProposalId`，因此不会触发旧卡停用／草稿清除。未勾选建议仍在完整草稿中，讨论须区分其选择状态及尚未应用事实；真正的草稿修改仍按下述续改规则。通用组件说明与当前画布查询分别保留 `component_description`／`property_query` 路径及授权。

需求索引和生成模型视图共享内部 `contextState={canvasSource:"currentSchema",draftStatus,...}`，状态为 `pending/applied/absent/unavailable`。仅 `pending` 暴露完整草稿；与成功应用标记匹配的残留草稿为 `applied`，校验不通过的材料为 `unavailable` 并携明确 `code/message`，没有材料为 `absent`。成功标记冲突同样不可用。原始宿主快照不改写，编译仍检查真实草稿、完整画布和全部约束；不能从失败／取消回执推断已应用。成功应用后以本轮最新 `currentSchema` 为事实来源，不用残留草稿或普通历史替代，也不绕过读取授权。本状态不新增宿主入参、最终输出格式或Apply协议。

当真实画布为空且携带有效pending的 `replace_empty_form` 草稿时，若本轮规划明确为 `field_change` 且所有工作项都是新增字段，Python自动冻结该草稿为 `base_proposal_id`，续改后保留原动作并追加新字段。明确另建表单的 `form_creation`、删除／修改等非纯新增操作不会触发自动关联；普通非空画布需求也不消费无关草稿。最终仍校验快照指纹、目标、宿主能力和完整批次。

内部 `proposal.begin.slots.draft_revision` 固定包含 `proposal_id`、`updates` 和 `remove_action_ids`。每个update是 `{action_id,payload}`。续改 `form.add_component` 时，payload 是局部补丁，只提交本次改变的顶层项或 `props` 项；Python将其合并到原载荷，未提及的字段标题、数据库字段名称及其他配置保持原值。`nodeId`、`fieldId`、`clientRef` 等身份不可修改。用户明确要求改变未应用新增字段的组件类型时，可更新原动作的 `componentName`，动作仍为同一条 `form.add_component`，保留 `actionId`、`clientRef` 和位置，不生成 `form.convert_component`。目标类型必须通过本地创建规则及本轮真实宿主创建授权；原有及本次修改的配置按目标组件重新校验，缺少真实选项或其他可补齐值时走原生澄清，未知、越权或不兼容配置阻断，不静默丢弃。单选／多选相关转换仍须先确认目标类型与真实选项；最终提案仍待用户应用。真实画布节点继续使用独立 `form.convert_component` 路径。用户明确调整尚未应用新增字段的位置时，可局部修改原 `target`，仅允许合法 root 下标／物理末尾或当前真实画布 relative 锚点；整批复验后仍须点击应用，不生成移动草稿clientRef的动作。其他动作仍提交完整payload；属性建议也不换目标语义。未修改动作由Python保留。本轮新增建议统一使用 `form.add_component`，续改菜单及整批编译均不接受 `form.field.define`；首次逐组件生成不受影响。新增结构为 `slots.payload={clientRef,componentName,props,target}`，`target` 必须存在：`{kind:"root",index?}` 或 `{kind:"relative",anchorNodeId,position}`（before/after）。root省略index表示整个物理画布末尾；相对位置只引用本轮真实已读取的画布锚点。此规则对全部组件通用，不据字段标题、选项或数量设分支，合法缺省name由既有命名器补齐。字段缺核心信息仍经原补齐与整批校验，不返回部分ready。

本轮新增 `SelectSingle`、`SelectMulti`、`Radio.Group` 或 `CheckboxGroup` 时，`payload.props.options` 复用首次新增的非空数组规则，每项只能有非空字符串 `label` 和 `value`。已有选项补丁引用的 `primaryKey` 不属于新增配置。若首次续改仅误带字符串或整数身份，Agent 在独立副本中去掉该键建立比对模板，不直接交付；模型须一次返回与模板一致的完整 `plan_items`，包括 `updates`、`remove_action_ids`、顺序、位置、身份、选项和其他配置。此纠正与新增缺口修正共用一次机会。若还存在新增规划不匹配、其他未知选项键、再次夹带身份或改动模板，整批拒绝，不单独交付删除或新增。通过后仍按原数字编码、授权与整批编译规则生成确认草稿。

例如只把姓名改为名字，内部更新为 `{action_id:原动作ID,payload:{props:{label:"名字"}}}`。合并只到 `props` 项这一层，数组和复合配置值整体替换并复验，不递归补全子配置、不把 `null` 当作省略或删除；显式非法值、空补丁、未知属性和本来就不完整的原草稿仍拒绝。该调整仅影响Agent内部IR，最终提案仍输出完整actions，ai-chat与宿主Apply协议不变。

2026-12-22 续改新增标识：本轮工作项 `itemId` 不是跨轮可复用的节点身份。对本轮新增 `form.add_component` 中格式合法、但与完整原草稿、真实画布节点／clientRef或本批其他新增相撞的 `clientRef`，Python仅在该标识没有被其他动作或配置引用时，在副本中稳定分配无冲突新值。完整原草稿包含未勾选及本轮移除项；本批无冲突的显式标识预留并保持。只调整尚未交付的本轮新建议，不改原动作身份、配置、依赖及勾选，不改数据库名称、位置、类型或业务值。相撞标识另有引用时返回 `DRAFT_CLIENT_REF_AMBIGUOUS`，不猜测其指向旧建议、新建议或真实节点；格式非法和原草稿自身重复不通过此入口修复。随后照常命名、整批编译并复验依赖与宿主授权，最终提案的clientRef仍必须唯一且由消费端原样保留。

续改中本轮追加的 `form.add_component` 若需要数据库字段名称且未提交 `props.name`，在副本中复用现有字段命名器补齐后再整批编译，用户不必先应用旧方案或填写内部名称。生成名避开当前画布、所有保留动作（含未勾选项）及本批显式名称，绑定原提案与稳定新增项以保持重放一致。只补未提交的名称；显式空串、null或非法名称不改写，保留旧动作缺少名称仍拒绝，辅助组件不自动生成名称。不扩展创建授权、动作／字段数量、位置或Apply协议；下一轮继续以最新完整待确认草稿为唯一基准。

2026-12-21 追加覆盖门禁：注册链将每个 `operation=create` 工作项与本轮实际新增动作按序一一核对，数量、已明确标题、类型和数据库字段名称须一致；仅修改原草稿字段配置使用 `property_changes`，不是 `create`。仅追加的IR不得携原动作更新、移除或其他操作。缺少新增动作（包括空 `draft_revision` 或 `no_change`）报 `DRAFT_ADDITIONS_INCOMPLETE`；多余动作、字段不匹配或改写原建议报 `DRAFT_ADDITIONS_MISMATCH`。首次错误保存缺口及候选IR，下一真实工作单元仅定向修正一次；再次失败不交付旧草稿或部分ready，不发业务成功事件，也不让用户先应用。整批汇总重放同一门禁。整份草稿仍为纯新增且本轮仅追加时，最终摘要由编译后的 `actions` 确定新增名称、组件类型及方案总数；包含辅助项时使用“组件”计数。摘要不承载第二份执行数据，不是宿主成功回执，应用与保存仍独立。

2026-12-23 串行失败边界：处理阶段先检查步骤结果状态，仅成功结果才读取输出、推导下一阶段并保存检查点。失败信封允许 `output=null`，原错误码、摘要、诊断和中止标记透传，不得因读取内部 `revisionIR`／`plan_answer` 覆盖真实失败；成功结果缺少检查点对象则以 `component_serial_work_invalid` 中止。此类运行时失败不按独立问题组件跳过、不交付旧草稿或部分ready，不重跑已完成生成，不修改、清除或应用原待确认草稿。平台步骤失败与子编排失败事件不是两次业务执行；父Run文字完成也不能作为生成或Apply成功证据。最终唯一actions、宿主复验、确认和保存契约不变。

Python复验快照指纹、目标、revision、pending状态和动作结构后，整批走现有新增/语义属性/统一变更校验，重新计算展示与真实before；原before与现值不一致拒绝。原依赖保留；移除被依赖动作拒绝；仅整批纯新增、root index连续且独立时重算移除后的下标，复杂位置或混合删除子集拒绝。移除所有建议返回带baseProposalId的no_change，消费端据此停用对应旧卡并清除该草稿，不生成form.remove_component；普通无关联no_change不清除其他待确认草稿。指纹不授权、不替代宿主Apply复验，历史身份也不成为当前节点。

续改继承原模式和确认卡：`replace_empty_form` 仅限空表纯新增，`append` 保留原整表或局部确认卡。本轮真实双确认、原子/动作版本、目录及语义新增授权保持，mode不随模型自行切换。输出仍为 `{form_proposal:proposal}`，可选 `snapshotFingerprint` 与 `baseProposalId` 仅为基准关联元数据，唯一actions不变。copy操作重新读取真实来源；事务undo草稿不进入此续改路径。组件转换仍受既有转换澄清与绑定/引用校验，不视为草稿编辑自动授权。

明确错误包括：DRAFT_NOT_AVAILABLE、INVALID_PROPOSAL_DRAFT、DRAFT_ALREADY_APPLIED、DRAFT_SNAPSHOT_CHANGED、DRAFT_TARGET_CHANGED、INVALID_DRAFT_EDIT、DRAFT_DEPENDENCY_REQUIRED、DRAFT_POSITION_UNSAFE、DRAFT_MODE_CONFLICT、DRAFT_BEFORE_MISMATCH、DRAFT_FIELD_INCOMPLETE、DRAFT_FIELD_LIMIT、DRAFT_CLIENT_REF_AMBIGUOUS、DRAFT_ADDITION_ENTRY_UNSUPPORTED和PROPOSAL_MARKER_CONFLICT。错误不携带可应用动作；其他语义或结构错误沿用既有编译失败路径。旧提案缺少指纹时阻断确定性续改，不伪造历史来源。

受控IR形状错误以 `FORM_COMPONENT_IR_STRUCTURE_INVALID`／`validationRevision="ir-structure.v1"` 记录本地安全 `path` 与 `reason`，失败结果补 `source`；注册续改中的已登记能力另补 `capability` 和从0起的 `planItemIndex`，必需项缺失仅列固定结构键 `missingSlots`。原因区分缺项、类型／格式／范围、冻结／授权候选、成员／数组数量、重复项、联合无匹配／多匹配及未登记入口，不记录业务值、自由键或整份IR。未知入口名称不回显；已有未知槽位沿用 `FORM_COMPONENT_IR_SLOTS_INVALID`。联合失败仅允许按唯一已匹配冻结判别项报告该分支的具体错误，不改变 `oneOf` 恰好匹配一个或 `anyOf` 至少一个的校验，不strip配置或放宽整批复验。该诊断是Agent内部失败信息，不是新增动作、Apply授权或平台事件接口。

## 1.4.0 按需静态串行生成与整批交付（当前实现）

内部效率优化：规划项可选 `configuration_complete`，仅全部设置已在身份槽位和 `confirmed` 完整表达且无需再做语义判断时使用。当前组值齐备、没有来源引用的新增／已有属性赋值／容器配置由Python构造同一受控IR，不再请求模型重写；读取说明与明确节点的属性查询也直达原专用IR。缺项、复制、清空／重置、选项补丁或复合子项整理仍走原生成与原生澄清，不补值、不删要求；下述Python已明确的计数器关闭可直构获授权的clear。无论片段来自模型还是Python，都须通过原菜单／结构／必要配置与真实宿主校验，最后整批编译始终执行，不改变唯一actions。

文本计数器执行规划（2026-12-24）：已有Input／Input.TextArea的显示计数器仅使用 `textLengthLimit`；底层 `showLimitHint/textMaxLength` 在组件共享规则中归入复合语义，不成为独立组任务。开启时明确上限优先，其次真实字段显式合法上限，没有则原生澄清“使用默认200字／自定义上限”，并提示同时限制输入长度；未选择默认不得猜200。内部布尔仅是开启／关闭意图，不是最终阈值，关闭用clear。Python已确定的复合片段可在生成遗漏时补入，仍经过菜单、授权、值、冻结和最终整批校验；冲突值不覆盖。已有属性生成阶段的普通登记漏项只允许一次当前组定向修复，保留已校验片段及顺序；再次漏项或改写、安全／授权错误仍终止，不交部分提案。修复诊断保留登记属性及稳定结构信息，不记录业务值，不重跑已完成工作，不扩展最终动作或平台SDK；详见[包README](../README.md#显示计数器的规划补值与片段修复)。

默认值在内部 `confirmed`、生成片段和回答解释中先按本组件规则无损归一，再冻结比较；明确赋值直构复用该结果。仅本地声明原始内容类型的模式型组件可将内容整理为对应 custom 对象，直接选项值、布尔、列表和专用业务对象不统一套壳，显式模式及清空／重置／删除覆盖互不替代。新增和转换仍以本次菜单及独立目标授权为准，外部执行IR的值Schema不放宽，最终payload不改变。详见[默认值规则](./properties.md#组件默认值模式与内部需求归一)。

规划可选 `shared_requirements` 只在每项完整requirements与共同约束无损覆盖原文及回答时开启逐项投影：组件模型仅接收当前完整任务和相关回答，不重复提供整轮原文、平台历史及无关草稿；省略时保留完整上下文路径。原文、全部历史、来源与完整编译快照仍独立保留，续改及草稿讨论仍使用当前选定完整草稿。两个标记的语义判断来自规划模型，不授予能力，也不证明已经完整理解业务。四阶段、串行策略、等待恢复与宿主复验不变；测量方法及边界见[包README](../README.md#结构化配置直构与按需上下文)。

新增能力识别补充（2026-12-18）：规划的 `components[].create` 与 `form.field.define` 复用同一基础新增检查，返回 `supported` 和失败时的真实 `code/reason`，不替代属性、值及最终动作授权。新增内部 scope 使用 `creation_only=true`，只投影独立创建授权与具体新增属性缺口，不把已有属性不可用报告为新增失败；能力引用或完整快照解析错误保留原始诊断。本地组件说明仍不要求写入授权。新增片段用 `UNSUPPORTED_COMPONENT/MISSING_COMPONENT_CATALOG/MISSING_WRITABLE_PROPS/MISSING_CREATION_CORE_PROPS` 拒绝时，Python复核基础创建状态；确有缺口使用真实原因，无缺口则仅对当前组纠正一次，原要求、明确值、菜单和完整快照不变，再次矛盾以 `FORM_CREATION_REFUSAL_CONTRADICTION` 中止，不返回部分动作。具体属性或值拒绝不因此放宽，不解析自由正文反推权限。该按需内部调用不新增平台接口或最终协议，仍需真实模型和部署验收。

骨架能力识别补充：本轮 `host_index.capabilityIndex` 仅投影已登记的宿主动作和原子转换协商，节点的 `bindingState` 由 Python 只读真实 `props.sourceFieldId` 计算，操作策略另列；该索引不授予最终写入。未加载属性索引、源组件缺少目标配置、可补齐业务值及原生转换确认不构成能力拒绝依据。原请求和累计回答仍完整保留，明确未支持项按现有独立需求规则处理，不通过删要求或猜值换取 ready。

新增规划属性对齐（2026-12-18）：

普通新增骨架未登记的键先以 `unresolvedPlanProperties` 保存在内部非执行检查点，不能进入字段片段编译。处理当前组件时仅加载其本地属性名称／别名／说明及真实新增值Schema，内部 `form.work.resolve_properties.slots.mappings=[{source,property,path?}]` 对每个未知键恰好一条映射，目标为当前组件已登记语义或null。按用户进一步确认，允许同义同值来源映射到同一正式属性；复合成员可用本轮真实Schema枚举的 `path` 数组，Python原样嵌入来源值，不接收新值、身份、顺序、动作或需求文本。已有同值配置及互不冲突的复合成员可合并，数组须完全一致；缺项、重复来源、重叠值冲突、未声明成员及null仍阻断，不通过静默省略恢复。成功后严格重分组、保存检查点，再走原创建授权及整批校验；后续新增片段仅在当前菜单范围内复用已核验映射，同值重复入口可归一。只有需要对齐的真实任务才新增一次内部模型调用，不改变四阶段注册或平台SDK。草稿续改不因该入口扩展范围，跨类型澄清中不兼容的已知配置仍拒绝。完整说明及验收边界见包README“新增规划属性与片段结构对齐”。

转换工作项可带 `target_component_name`：`component_name/node_id` 始终定位真实源节点，`operation=form_actions`、`capability=form.convert_component`，`properties/confirmed` 按目标组件归一。显式转换中误填为目标的 `component_name` 可依据真实节点归位，冲突目标仍拒绝；其他操作不能利用此入口切换类型。后续仅加载目标相关语义及依赖，转换与目标配置合为一条动作，明确配置缺失时从本轮已确认值补回，遗漏未确认的必要配置仍阻断。未定多行行数与选择类转换确认保留现有原生澄清路径。相同真实组件类型使用普通属性修改，不删除重建。源身份、入库／非法绑定、引用、显式授权、原子性及整批复验不放宽，不改变最终动作 payload、Apply 或部署状态。

2026-12-15 澄清执行补充：`form.work.plan.slots.clarification_required` 必填；为true必须提供非空question，为false不带question或候选。普通业务候选使用choices，场景推荐沿用scenario_options，二者互斥且均依附明确问题。标记缺失或不一致拒绝，不从summary／requirements／平台计划正文猜测是否已确认。前置原生澄清及回答解释完成前，不得继续生成或终态交付；含unsupported工作项也先处理已结构化的业务歧义。组件／续改内部unsupported或no_change携question时先归一为needs_clarification，按原题而非通用属性补值题收集答案；只有候选没有问题拒绝。原需求、明确配置、基准和累计问答保留，原Run重入、暂停／取消、10轮预算及全部授权校验不变。能力缺失且无业务歧义时不询问，业务确认不能扩大选项增删／排序能力，最终应用确认仍独立。此为内部IR及路由调整，不扩展最终提案或平台协议，模型识别准确性与线上等待展示另验收。

2026-12-21 组件规划隔离（1.3.41）：可独立不生成的问题组件不阻塞其余字段，也不再先询问是否接受局部生成。`form.work.plan.slots.component_issues=[{component_index,reason,independent}]`使用从1开始的原始完整组件序号；普通需求对应items，附件对应完整提取的字段，多表保序。问题项和全部明确值、原文仍须保留，文档局部问题不放入全局`unsupported_requirements`，也不以全局问题阻塞其他独立项。Python核验序号及原因，只把独立新增组件转成`unsupported/independent=true`，冻结原要求并跳过该项生成，复用既有最终summary/diagnostics逐项解释名称与原因，不增加最终输出格式或动作。全部不可生成时仍为无动作unsupported；保留字段仍须完整整批编译并等待确认。现行入口仅将XLSX／JSON来源组件类型的规划缺口延后为逐项问题；未知配置、非法材料与其他提取失败不因此放宽。`require_all_components=true`或问题`independent=false`时整批拒绝；已有节点、引用、转换和草稿不能通过该入口免检。运行时失败不回退删字段，真实材料完整性、授权、安全与最终宿主复验保持。旧“任一规划组件不确定即整批拒绝”表述按此例外理解；其他业务澄清规则仍有效。

内部生成保持四个阶段：规划骨架、按真实需求逐项处理、整批校验、唯一最终交付；不改变宿主动作名称、最终单一actions、确认和Apply协议。2026-12-22移除未注册旧链，澄清菜单不再接受旧field_draft；草稿续改只开放其实际消费的question/choices，不提供不被消费的场景推荐槽位。1.3.40起，XLSX、JSON、文档／图片统一按需使用证据规划与 `document_evidence.read(question=...)`；附件路径先以一次受控模型决定已有材料是否足够，必要时生成非空且不超过4000字符的具体问题，再以一次模型转换并规划字段。普通请求和显式冻结来源不增加读取或证据规划调用。只使用question，不指定读取模式、附件ID或解析器；按实际证据选择唯一 `excel_source/json_source/document_source`，不混用转换器或续改待确认草稿。原生证据状态、coverage与messages冻结到内部检查点，文档字段须附原文片段；最终新增仍经本地规则、宿主真实创建授权、字段补齐和整批候选校验。

证据规划的 `use_inline` 使用内部 `inline_text` 引用当前用户粘贴材料；Python在当前用户文本中逐字核对，不遍历附件元数据、历史或内部计划。引文缺失或不匹配时在字段规划前最多纠正一次，菜单只允许 `read_attachment`；必须生成合法具体问题再读取，仍不合法则停止，不回退普通生成。纠正不重跑字段规划，同一连续段仍最多一次授权读取，并复验上下文指纹。引文匹配不证明语义完整，普通 `items` 仍须原有完整性和编译校验；不得据此开放无平台证据的 `document_source`。真实冻结来源和合法当前粘贴材料沿原路径，不重复读取，不改变最终输出或宿主协议。

按用户上传demo核验的覆盖标记判断：`table_read_complete=false`、`source_parse_truncated=true`、`table_structure_truncated=true`、读取超限或其他已识别明确缺口优先阻断；缺少可确认的完整覆盖标记也不交付。`table_sample_only=true`仅可供普通数据表的完整表头及类型样本，不能作为完整字段说明表。JSON来源须与证据文本中的完整JSON对象逐字一致，不接受内容改写或从包装对象／数组中截取字段；之后仍校验原有字段子集及展平授权。平台工作表选择或来源歧义使用原生范围问答，回答后必须重新生成问题、读取当前Run授权证据，不以旧歧义结果恢复；字段业务配置问答仍复用冻结材料，不在同一连续段重复读取。失败或空证据不回退模型猜测；Native Capability校验、修复与compiler保持。图片消息的真实模型装配和缓存证据恢复后的授权须另行平台验收，本包不伪造消息注入或绑定API。

材料指代表述如“解析当前表单中的字段数据，生成表单”或“提取这张表格中的字段，创建表单”属于同一文档证据入口，不依赖消息重复文件名，空格／换行不影响识别；明确 XLSX／主表来源优先使用专用转换。普通生成、当前画布分析及内部计划不授权文档读取。未取得本轮证据时不在规划菜单开放 `document_source` 或其提取规则；模型自行提交该来源仍由编译校验拒绝。接口缺失或空证据沿既有 `DOCUMENT_EVIDENCE_UNAVAILABLE` 无动作结果说明材料缺口，不升级为模型字段已获授权、不猜测内容。

图片／文档已解析正文及业务JSON先由同次规划转换成 `document_source.fields` 中的受控 `field` 和原文来源，不直接作为最终 actions，也不因正文包含JSON改走 `json_source`。空填写值不映射为必填或默认值；真实选项与重复填写项保留，表单标题、版式及水印与填写字段分离。明确的业务歧义必须有具体问题；文档 `needs_clarification` 漏填内部question时，仅复用本轮 `clarification_required=true` 已声明的顶层原题，不生成替代问题或绕过歧义。没有真实问题、非法字段、材料缺失或授权失败仍阻断。已解析材料明确不完整时，同题问题与候选一并移除，不要求用户以确认代替完整材料。后续澄清复用冻结证据、原始字段和累计回答，最终仍仅交付完整且通过编译的提案。

范围回答解释输入包含 `previous_plan` 中此前完整工作项，避免只按原文重新推断并丢失明确配置。待新增且没有真实节点身份的字段，允许按当前业务回答调整规划的 `component_name`，如确认保留原表文本时从日期／数字改为文本；未涉及的配置继续保留，省略的已知类型回填原值。`name` 仍原样保留，已有节点类型与身份仍由真实快照约束，不能借此转换或删除重建。文档字段种子同步最终规划身份，重用冻结证据，未涉及字段、选项及顺序保留；类型相关配置不兼容、创建未授权或整批校验失败仍阻断，不静默删除配置换取 ready。此为内部澄清合并修复，不更改最终动作或宿主协议。

文档复合项拆分在重新规划阶段完成，不在单组件配置组追加其他字段。各子项在 `document_source.fields` 使用内部 `split_from={label,clarification_answer}`，引用此前唯一未排除的父项及本Run真实回答；至少两个不同且明确的子项名称，父项原文和位置保持。父项的明确配置不能丢失，`name`保留一次、`required`保留到各子项，其他配置至少完整落到一个子项；后续仍须每字段通过真实创建授权和整批编译，不兼容配置先澄清归属。来源完整性接受经核验的父项替代，工作项合并不重新插入该父项；后续重规划继承拆分来源，未涉及字段与顺序不省略。拆分判断的业务含义由模型理解，来源及回答匹配不是独立语义授权。

同一新增字段同一组可返回多个兼容 `form.field.define` 配置片段，由Python先按现有无损规则合为一个字段再校验；不是多字段创建授权。身份冲突、值冲突、未知键、跨组及越权仍拒绝；数组不拼接，不丢弃片段换取成功。回答解释先归并本次片段再合并已有候选；其他字段必须有独立冻结骨架。最终每个新增仍为一条原 `form.add_component`，唯一确认草稿、Apply及保存契约不变。

文档范围澄清保留完整 `document_source`，重新规划通过 `previous_plan.document_source` 读取。用户明确选择仅导入部分字段时，模型在内部 `excluded_requirements` 记录 `{requirement,clarification_answer}`：前者精确引用此前字段标题或完整未支持条目，后者精确引用本Run中真正排除此项的已收集回答。Python校验已冻结来源与回答，继承此前排除记录，并拒绝未声明的字段遗漏、未知排除项、无真实回答或重加排除字段；重规划合并不自动恢复已排除的待新增项。保留范围须完整且整批通过原有编译，最终摘要逐项列出暂不导入内容。模型负责问题／回答的语义判断，排除记录不授权丢弃必要约束、复合配置或引用依赖，也不能消除材料不完整、非法值或宿主权限错误。

文档拒绝结果的 `summary` 和既有诊断 `message` 直接包含逐条未支持要求及具体原因，不只保留计数；不新增最终输出字段或诊断恢复接口。失败原因追问属于表单只读解释，使用实际可见的历史诊断生成 `no_change`，最终保留工作项具体回答，不生成动作、`baseProposalId` 或草稿清除指令，不重读附件、不要求用户重新描述已知文档。旧结果没有具体条目时必须说明无法确定，不补造失败明细、跨Run检查点或当前画布事实。平台是否真正提供完整历史及模型解释效果须线上单独验收。

1. 规划按用户需求完整列出组件、顺序、稳定引用和要求；不设旧20个组件上限，不截断、合并或遗漏独立要求。每表64行／64列、属性依赖组8组、普通业务澄清10轮等仍是各自材料或业务规则预算，不是组件总数限制。
2. `form_work_process` 是一个静态串行工作阶段，内部按冻结顺序处理当前真实组件和属性依赖组；不动态注册步骤、不预留195个空槽。没有对应任务就没有模型调用、原生提问或空步骤。每个真实工作单元完成后保存检查点，只有真实业务缺口才等待，不增加逐组件继续问题。
3. 等待恢复通过公开 `checkpoint_store.save/load` 绑定当前 Run、阶段、问题参数、回答和内部状态；恢复时复用已完成片段并重放已答问题，缺少引用、损坏、跨 Run、候选变化或完整快照变化均拒绝，不重跑已完成模型。每个真实任务使用独立状态，内部子调用不重复完整草稿的 JSON 往返；保存仍检查包含问题及回答的完整4 MiB信封并生成独立副本，等待前基准与平台输入不被任务中间修改。当前内部版本为 `component-work.v3`，不兼容旧 v1/v2 数据。
4. 所有组件完成后才整批编译；草稿续改与纯提案讨论也只在注册的 `form_work_assemble` 汇总，不在处理阶段提前重复汇总。同一已验证宿主快照下，精确 IR 与转换决策均未变的已完成组件不再重复单项编译；缺少校验标记或输入变化仍走原单项补齐，最终整批编译始终保留。只有最终 `form.proposal.generate` 交付确认草稿。内部检查点保存不是 `pipeline.step.*` 进度事件，不冒充平台逐组件进度；需求量增大只增加真实串行工作量。

本地注册工作流、25组件、附件25字段、等待重放和整批唯一交付已有 Mock 回归。`clarification_key` 承接方式、平台重启／取消／容量和输出计时仍需线上 Run 验收；本地测试不等于平台部署证明。下列 1.3.x 段落为历史实现记录。

## 1.3.0—1.3.14 逐组件生成与整批交付（历史实现）
3. 同一任务的场景和组件普通业务追问共享最多10轮，全部问题与回答随原始需求保存在检查点，解释回答和后续组件生成都读取累计记录；等待重入不重跑已完成模型。规划、组件生成及回答解释均开启平台会话历史，但不以历史替代当前快照或授权。第10轮后仍缺业务信息明确以 `form_guidance_round_limit` 中止，不发布第11题；显式暂停恢复不清零预算，字段结构逐题补齐仍按独立既有预算。逐步产物只填内部骨架，不写宿主、不发布可应用中间草稿。步骤真实完成后由平台发布进度；不得用模型输出、定时器、`plan_step.mapped` 或 `pipeline.step.output.completed` 冒充执行完成。

逐组件工作流的 `confirmed` 用于保护用户明确配置：已有字段仅在宿主完整快照证明目标字段已入库时，后续步骤才拒绝改写其中的属性值；目标字段尚未保存时，允许后续生成或澄清步骤更新确认值，并同步内部 `confirmed`。选择组件的既有选项仍必须满足完整确认状态与真实受控补丁的匹配规则，不因字段未保存而开放选项新增／删除。入库状态由共享 `binding_state` 仅根据本轮真实字段 `props.sourceFieldId` 判定；缺失或空值即未入库，非法绑定值不视为已保存且仍由存储操作校验拒绝。此规则不授权宿主写入，属性操作仍受本轮能力、节点策略、处理器、整批候选校验约束；字段创建和表单容器配置没有已有字段状态，不使用这项冻结。
已有字段属性工作项的明确值及后续 `set` 片段先使用本地同组件属性 `options` 元数据归一面板选项：真实值优先，中文标签仅唯一精确匹配才转为登记值，如描述显示方式“平铺”与 `text` 等价、“问号”与 `icon` 等价。同义表示不触发冻结冲突，不把描述文字或真实业务选项当作面板枚举，不猜测未知／歧义标签、空白、大小写或复合结构。实际值不同仍按既有保存状态执行冻结保护，操作、节点锁、宿主授权和整批校验不因归一放宽。
4. 所有组件完成后按骨架顺序合成单份 IR，使用独立完整宿主快照整批编译。结构、授权、身份、before、引用、依赖、选项数字编码与最终候选校验均保留，校验失败不删除要求后交付部分结果。
5. 仅最终 `form.proposal.generate` 交付唯一 `{form_proposal: proposal}`，普通 ready 才进入确认卡；用户确认后仍由宿主复验和原子应用，撤销与保存独立。后续增量只生成相关组件必要动作，不重建整个表单。

新增规划中的 `component_name` 是独立组件身份，不是属性语义键。分组前将属性列表中的该键归回身份槽位，`confirmed` 中的明确类型也仅回填同一槽位，冲突、空值或非法类型拒绝；类型尚未明确仍走原生类型澄清，不创建类型属性工作组。未知规划键按前述规则在当前新增类型确定后对齐，仍无法对应时以 `FORM_COMPONENT_PLAN_PROPERTIES_INVALID`（`validationRevision=plan-properties.v3`）阻断；诊断含稳定项、组件类型、操作、未知键数量及受控失败原因，已知冲突目标可列正式属性，不含未知键原文及业务值。对齐阶段使用 `component_creation_property_alignment_invalid` 区分骨架规划失败。登记检查不替代真实新增授权，不扩展已有组件的类型写入或转换能力。

新增片段先在副本中依据当前真实菜单为登记配置归位：基础槽位与扩展 `properties/props` 的目标必须唯一，当前菜单未声明的目标不建立映射，不改原值、不猜字段身份、不跨组件或属性组。归位后基础与扩展仍各走唯一规范入口，重复语义即使同值也拒绝，随后执行原有结构、完整性、冻结及整批编译。未知槽位使用 `FORM_COMPONENT_IR_SLOTS_INVALID`（`validationRevision=ir-slots.v1`），以 `source` 区分规划、片段及其他校验来源，`path` 统一相对当前槽位对象（`$` 根，例如 `$.items[0]`），记录已声明键及未知数量；错误摘要可保留内部阶段前缀及安全路径，片段另含稳定组件项、类型与组序号，不输出未知键或业务值。旧“片段包含当前能力未声明的槽位”文案曾被多阶段共用，仅凭该文案不能判定具体阶段或断言哪个键非法。

内部检查点不兼容旧数据，不新增第二套宿主动作或中间 Apply 入口。前序完成步骤的原 Run 恢复由平台检查点负责，当前澄清 handler 从开头重入，不能在等待前重做已完成的模型工作。显式暂停／历史工作轮耗尽后的新请求可仅提交 `resume_component_workflow`，其值是对应历史非执行提案中完整的 `componentWork`，版本固定为 `component-work.v2`；1.4.0 当前运行时改用 `checkpoint_store` 和 `component-work.v3`，不兼容旧 v1/v2 检查点或旧 Run；不同时接受新需求。宿主另供完整最新 context，除顶层 requestId 外必须与冻结绑定一致，重编译后绑定新请求；已取消、未知版本、删减状态和明确值冲突拒绝恢复。快照、修订、能力或动态节点策略变化须阻断旧草稿，不以历史上下文替代完整最新画布。当前消费端未完整接入跨需求排队／切换及中文返回／重新推荐流程，不能据内部恢复入口宣称这些交互已上线。平台真实行为仍以第三方开发指南为准。

## 2026-11-25 PC 双确认与统一变更

本节规定当前唯一可写契约；动作本体语义保持不变。

| 场景 | contractVersion | actionVersion | mode | presentation.kind |
| --- | --- | --- | --- | --- |
| 空表整表推荐，纯字段新增 | form_agent_proposal.v1 | 1.0；语义新增 1.1 | replace_empty_form | shared.form-create-confirm |
| 整表推荐增量（含非空画布、混合或仅已有属性） | form_change_proposal.v1 | form_change_actions.v1／v2／v3 | append | shared.form-create-confirm |
| 局部字段或属性操作（包括空表新增） | form_change_proposal.v1 | form_change_actions.v1／v2／v3 | append | shared.form-change-confirm |
| 未协商 | unsupported，无可执行动作和确认卡 | — | — | — |

只有 `replace_empty_form` 限定纯 form.add_component；以下能力条件均指由本轮 form_context.v2 profileRef 及仅收窄 restrictions 解析出的授权：空表替换需 capabilities.supportedPresentationKinds 声明确认组件 kind，新增动作实际授权 1.0。统一变更需 capabilities.supportedProposalContracts 包含 form_change_proposal.v1、capabilities.supportedPresentationKinds 包含 shared.form-change-confirm、capabilities.supportedActionVersions 包含 form_change_actions.v1。整表 append 还必须授权 shared.form-create-confirm，不能以展示授权替代执行授权。含语义新增时另核验创建授权及对应 1.1／v2；含表单容器动作时使用 v3。网络顶层不传动作版本或协议表；内部声明被显式收窄为空时不回退其他版本。统一版本不借用其他动作的旧版本，字段动作仍需在宿主动作目录授权。缺少新能力时所有变更路径均返回 unsupported/CHANGE_CONTRACT_UNSUPPORTED；整表推荐缺少 kind 时返回 CREATE_CONTRACT_UNSUPPORTED，缺少 1.0 时返回 ACTION_VERSION_UNSUPPORTED。

需求分析与方案生成的子编排调用设置 `include_conversation_context=true`，将会话历史加入该模型请求；模型须忽略与当前请求无关的历史。模型上下文可包含宿主提供的 `proposalId`，用于判断页面最近应用提案与当前请求的关系；它不是模型可控需求或授权。历史产物和身份不能替代本轮完整 Schema、target、revision、profileRef 与能力校验。`requestId` 和目标并发上下文仍按模型视图白名单投影。

`proposal.begin.slots.result_kind=form_changes` 可按原顺序交错字段定义 IR、通用动作注册表全集以及 form.property.change。纯字段 append、纯通用动作、纯属性 change 均要求新能力并输出统一变更。query 和 undo 维持专用路径；form.property.rule/linkage 尚无已约定的新可写协议，返回 PROPERTY_PROTOCOL_UNSUPPORTED，不输出动作。修改协议要求固定 target.schemaId/baseRevision；formId/appId/layoutId 适用时保留。含语义属性、组件转换、语义新增或表单容器配置时，最终提案顶层必须保留本轮真实 catalogVersion；含组件转换的 form_changes 在澄清确认后整批重编译时也不能丢失该版本。属性修改另需节点策略与真实属性处理器。新节点属性仅通过已支持新增 props 表达，属性 change 不接受本批 clientRef。

同一节点多个属性操作复用完整属性候选校验，重复语义属性整批拒绝。删除与修改、转换与修改、原始 update 与属性操作等同节点重叠保守返回 CHANGE_OVERLAP；表单级或无法定位目标的跨字段动作和其他动作同批也保守拒绝。各类动作独立使用仍可通过授权。未指定 target 的字段 IR 可与删除已有节点同批，按动作顺序基于候选列表计算默认追加下标，保留尾部非字段节点及新增顺序。每条这样的新增依赖其前序新增、删除动作。字段 IR 的其他结构混合（包括显式 target 与删除同批，或与原始 add/move/convert 同批）仍返回 CHANGE_POSITION_OVERLAP，可改用明确位置的原始新增动作。不能分别应用两批代替原子提交。

单一 actions、actionId、dependsOn、属性 preconditions.before 和 payload 保持原结构；display.property 仅按属性展示契约提供同源中文元数据，不复制执行值。UI 同字段聚合和按需分组仅是投影，不能重排 actions；依赖缺选、复杂位置子集仍按下文规则阻止。编辑后真实宿主必须复验整批最终候选。真实编译样例见 [统一变更](../../doc/form-change-proposal.example.json) 与 [新建](../../doc/form-create-proposal.example.json)，对应输入见同目录 form-change-context.example.json / form-change-ir.example.json。

## 层次与共同前置条件

模型输入保持 `plan_items[].capability/slots`。每批只有一个 `proposal.*` 状态；`form.field.define` 是字段定义 IR，由编译器生成新增动作，本身不是宿主执行动作。最终 output 固定为 `{form_proposal: proposal}`，保留既有 protocol/contractVersion；修改提案的 `mode/actionVersion/actions` 均在 proposal 顶层，不含 result、validation 或重复字段/变更清单。`schemaVersion` 仅是可选画布元数据，不作能力门禁。

普通修改确认的 presentation 仅为 `{kind,title}`，整表推荐使用 `shared.form-create-confirm`，局部操作使用 `shared.form-change-confirm`。只读查询保留 `component_property_query/readOnly/items` 且无 actions；撤销保留 `component_property_undo` 专用展示及顶层动作，不进入普通确认卡。

每条动作必须包含：

| 字段 | 语义 |
| --- | --- |
| `actionId` | 本提案内唯一、稳定的动作标识，也是 UI 勾选标识 |
| `action`、`payload` | 既有受控名称与其载荷；新字段配置和属性目标新值只有这一份 |
| `dependsOn` | 本批其他动作的 actionId 数组，无依赖用 `[]`；无重复、自依赖、环或悬空引用；新节点引用必须依赖在前创建动作 |
| `display` | `selectedByDefault` 为布尔值；可选 `effects` 为派生说明；属性动作的 `property` 为 Agent 同源中文元数据（version/label/options/valueFormat），新增及普通字段修改的 `properties` 按唯一 payload.props/changes/options 中的配置键复用同结构描述，均不承载执行指令或另一份新值，详见[属性展示契约](./properties.md#确认卡展示元数据) |
| `preconditions.before` | 属性变更的原语义状态 `{exists,value?}`；exists=false 不带 value，见[属性规则](./properties.md) |

只有 ready 修改或专用撤销交付执行动作。宿主须声明相应动作、动作版本，提供真实组件目录、当前 Schema、固定目标和 revision；字段生成额外要求单层 Flow、命名和选项约束。基础新建使用 1.0、变更使用 form_change_actions.v1；包含新增语义属性时使用下节独立协商的 1.1／v2。撤销专用动作仍需 form_property_actions.v1 授权，不借用修改版本。

通用动作名称以 `form_generation/action_rules/` 注册表为准；共享字段与属性语义校验器继续复用。不协商旧字段动作版本交集。字段动作仍需逐项授权，宿主仍须复验。

## XLSX 需求材料转换（1.2.70）

JSON 材料的当前范围见 [JSON 字段材料](../README.md#json-字段材料初步支持)。它复用既有字段 IR 和本节提案、整批校验及确认流程，不新增组件树输出协议或绕过宿主权限。非完整材料、不可转换的配置及不支持的格式均不得返回部分 ready。

附件仍通过平台现有上传、解析 ready 与 invoke attachments 入口传入；原生解析优先，不新增文件读取 SDK 或最终动作。当前逐组件工作流可选择性使用 `excel_source` 或 `json_source`，二者互斥；这两个是本地规划输入字段，并非平台返回合同。XLSX材料及其范围约束见下文。JSON `json_source` 要求 `status` 与 `request_intent`；ready 时还要求 `.json` 文件名、完整原文 `content` 与 `complete=true`，可选 `flatten_nested`、`target`。仅支持完整 JSON 对象的顶层 `fields` 数组及登记的节点／字段键；字段数量由完整材料和本地字节安全预算决定，不再受旧20项工作槽位限制。重复键、无法解析、未知节点／配置及不支持布局不能静默删除后返回部分 ready。平台或模型规划不能省略、改写冻结来源；唯一允许的来源变化是问题澄清明确同意后将 `flatten_nested` 从 false 设为 true，文件内容与其余元数据必须完全保留。材料来源、字段键白名单及限制详见 [JSON 字段材料](../README.md#json-字段材料初步支持)。后续 Python 提取、编译不信任附件中的能力、节点身份或指令。

2026-12-17 规划入口修复：明确根据 XLSX／Excel／主表字段材料生成表单时，规划 Schema 与回调均要求 `excel_source`，仅凭通用“文件／附件”表述不转文档／图片路径。允许来源转录时 `items=[]`，由既有提取器构造完整骨架；不可读或不完整仍通过来源状态说明，不省略来源后生成猜测字段。仅有真实业务问题的空组件规划可构造内部 `no_change` 占位并原生澄清，不是最终无变更提案；无来源、无问题的空骨架仍拒绝。上传组件的允许文件格式和内部旧规划均不是附件读取授权。字段来源保真、完整范围、创建授权、最终整批校验及确认协议保持。

1.2.87 明确：原生解析文本保留真实来源、行列对应及完整选定范围即可使用，不能要求模型必须拿到 XLSX 二进制。预览字符数／上限本身不能证明截断或完整；按实际范围覆盖判断。已知范围但 `complete=false` 时返回材料状态 `unavailable`，最终 `unsupported/EXCEL_CONTENT_INCOMPLETE`、无动作，不再作为范围不明的业务澄清。多表任一不完整阻断整批。未知范围仍使用 `needs_clarification`；来源位置缺失、仅摘要或解析失败须具体说明，不虚构补读能力或已读事实。该门禁校验模型声明的材料完整性，不能证明模型转录无遗漏；附件装配及实际补读仍由平台实现。意图及 Plan 明确引用解析材料生成字段提案，不用普通文本计划代替唯一 `form_proposal`。

1.3.5 补充行保真：完整选定范围内每一条非空行都保留并按顺序编译，不能根据“示例：”前缀、字段名或看似模板内容自行剔除。仅原生解析的明确非数据标记或用户明确排除可跳过。字段长度按来源列处理，不要求补充也不写入配置。

1.2.84 明确来源边界：excel_source 仅用于本次确实引用 Excel 资料或已有冻结材料的需求。普通自然语言创建／追加表单无需上传文件，省略整个槽位；缺少文件不是不可读状态的证据。用户仅说“生成一个审批表”时走用途澄清，“全部”沿用当前业务问题的候选范围，不能擅自解释为全部工作表；含义不明继续业务澄清。引用的文件缺失、只有摘要或不可读时仍阻断，不忽略已冻结材料。最终交付的 display_summary 位于平台结果信封，与 summary 同源于最终提案，仍待澄清时附原 question，机器 output 仍仅为 `{form_proposal: proposal}`，不改变确认或 Apply 合同。

该槽位的状态为 ready／needs_clarification／unsupported／unavailable，均保留原业务意图 form_creation／field_change。ready 要求 file_name、sheet_name、table_kind（field_spec／vertical_field_spec／data_table）、header_row（1起始）、complete、完整 columns 与原始 rows；start_column 可选，1起始，缺省为A列。单元格仅接受字符串、有限数值、布尔或 null，行宽必须与表头一致。纵向字段说明表每行一个字段名，columns按顺序列出实际Excel列字母，header_row为所选范围首行，field_column_index可选且0起始、默认0；范围须排除标题及说明行，字段名列以外的任何非空值均拒绝，不能猜义或静默丢弃。字段说明表读取全部选定定义，数据表完整表头加最多5条样本；未读完整不得 ready。材料最多64行／64列；字段数量由完整选定材料和Agent本地4 MiB完整草稿安全预算决定，超出预算明确阻断，不能截断或输出部分字段。

明确选定多个表格时，ready 改用 file_name、complete、tables，顶层不混用 sheet_name／table_kind／header_row／start_column／columns／rows／type_hints。tables 数量由完整选定材料和Agent本地4 MiB完整草稿安全预算决定，各项包含上述单表完整来源和独立 complete；每表最多64行／64列，数据样本仍最多5条，任一表缺口或不支持均阻断整批。按数组顺序及表内行顺序提取，重复来源范围拒绝，任一表缺口或不支持均阻断整批 ready。子表单容器仍未支持；仅用户明确排除容器或接受平级提取时设置顶层 flatten_subforms=true，“子表单-XXX”工作表内字段才转成平级组件，否则先澄清。该开关不授予任何宿主容器、端／布局或组件操作能力。

字段说明表识别字段名称／字段标题／字段名、类型／字段类型／组件类型、必填／是否必填、选项、说明／描述、占位提示、数据库字段名称／数据库字段名等已登记表头；具体别名以提取模块为准。名称与顺序原样保留，类型映射只用已登记组件，歧义留空。数据库字段名称映射新增 name，仍校验命名及唯一性；数据库表名和序号只作来源，字段长度明确不生成配置，也不作公式配置解析；未读取这些列不等于可以丢弃原始来源。辅助按钮经用户确认仅保留来源数据库字段名称，不写入 CustomButton.name，摘要明确说明；其他辅助组件权限不扩展。未指定必填不补 false；显式非法必填先澄清。选项支持 `显示名=保存值`／`显示名＝保存值`、`保存值:显示名`／`保存值：显示名`，以换行、分号、顿号或逗号分项；有等号的分项按原有显示名在前规则解析，否则按冒号保存值在前解析，不根据是否数字反转。编码始终保留字符串及前导零，显示名或保存值缺失先澄清；仅“性别：男、女”适用已有同名值约定，其他仅有显示名时询问真实保存值。描述通过新增语义规则编译，缺授权整批拒绝。未知有内容的列、未知类型和有效配置列中的公式表达不静默省略。真实表头前的注意事项及原生展示 index／Unnamed 不冒充工作表字段；“示例：”内容不自行改写。

数据表逐列表头生成候选字段，type_hints 仅允许列下标、已登记字段组件和建议理由，不接受必填、选项、默认值或范围等样本派生配置；无建议则原生补问类型。模型负责根据实际含义及样本推荐，代码不以正则猜字段类型，不能声称已证明推荐准确。

提取就绪后代码构造现有字段 IR，使用 preserve_unspecified_properties 保留未知必填，自动分配的技术 name／client_ref 仍经命名与唯一性校验。按业务意图选择确认卡并保留显式相对位置；空表无需创建引导。字段缺口经 completion 冻结完整 IR 并逐题复验，材料范围／编码等问题先按非执行 other 澄清，材料补齐前不交付确认卡。不可读、未知结构或不支持配置返回无动作状态。最终输出、确认卡、宿主复验、原子应用和独立保存保持原约定。模型可能遗漏原文或未输出 excel_source 的边界仍须真实附件及模型联调验证，不能仅靠编译测试宣称完成端到端支持。

## 组件与属性说明（非执行）

`proposal.begin.slots.result_kind=component_description` 后接单项 `form.component.describe`，是 Agent 内部知识说明 IR，不是新增宿主动作。输出沿用 `form_agent_proposal.v1` 的 `no_change/summary`，无 actions、presentation、mode 或 actionVersion，不改变表单，不需要宿主新增卡片、Apply 协议或事件。只使用已登记规则，不把说明能力当作可写授权；当前值查询仍保留独立授权。slots、前置条件、未知项和范围见[说明查询契约](./properties.md#组件与属性知识说明2026-11-30)。

## 受控创建扩展（2026-12-02）

创建规则扩至37类已登记组件（原四类Input、Input.TextArea、NumberPicker、TimePicker保留原创建收口，另33类按指定宿主 `component-creation-catalog.ts` 对齐）。`form.field.define` 保留基础槽位，增加可选 `props`：必须是该组件显式静态创建键组成的有界对象，与真实 `create.writableProps` 取交集。字段IR与原始 `form.add_component` 共用创建校验，不开放任意JSON、身份、公式或远程资料。组件逐类键见[创建矩阵](./components/README.md#2026-12-02-受控创建矩阵)。

- label仍为非空标题；普通字段name依宿主命名规则校验。CustomText、CustomButton、Divider、CustomParagraph、CustomSlider、PowerPoint不要求数据库name；ProjectId为宿主系统值字段的命名例外，同样不由模型构造name。无name不等于可以改系统身份或跳过clientRef。
- 基础槽位和props表达同一键时明确拒绝，即使值相同也不隐式覆盖；未知静态键整批拒绝。字段核心信息和选项完整性检查同样适用于raw add。`options`仅四种平面选项组件允许，1–1000项，每项只含非空字符串label/value，业务值唯一；节点id、activeKey、颜色、来源对象及其他选项键不能夹带。宿主分配选项身份和默认模板。
- 复杂默认、树、图集、公式、远程来源不由模型通过创建props补丁生成，未传键由真实meta初始化；这不表示模板业务资料已经有效或静态创建键能表达全部已有属性。新节点不使用property.change补改绕过。
- 生成仍单层Flow；原始修改及类型转换保持原10类独立范围，不随创建目录扩大。属性操作仍PC Flow，已有专用语义校验与保存锁保持。

## 组件动作

| action | payload 与含义 | 能力与校验边界 |
| --- | --- | --- |
| `form.add_component` | `clientRef`、`componentName`、`props`、`target` | 37类受控创建范围；各组件静态键、宿主create目录、完整性及位置分别校验 |
| `form.update_component` | 目标身份；非空 `changes` | 目标存在；禁止修改 name/identifiers；宿主可写属性；Input.TextArea 原始更新仅 label/required/placeholder，高级配置走语义属性；[组件目录](./components/README.md)中所有仅属性登记组件须用语义属性路径，禁止原始 props 绕行 |
| `form.update_component_options` | 目标身份；`options` | 仅 Radio.Group/CheckboxGroup/SelectSingle/SelectMulti；宿主 options 可写声明及真实选项身份；该原始动作不等同于语义属性补丁处理器 |
| `form.move_component` | 固定真实 `nodeId`；`target` | 仅 PC Flow 顶层普通字段，动态 `canMove:true`；严格位置、整批顺序及宿主最终复验，见下节 |
| `form.remove_component` | 目标身份 | 删除已有画布节点；引用检查和事务由宿主执行 |
| `form.convert_component` | 固定目标身份；`componentName`；受控语义 `props`，编译后只输出规范名称 | 仅单层 PC Flow 未入库节点；目标取 FIELD_COMPONENTS 与真实 create 的交集，仍须独立协商原子替换和节点授权；见下节 |

目标身份的既有输入接受 nodeId/fieldId/useSelection；编译器须将选择解析并固定到真实节点，应用不能改绑到当前 selection。读取 containerId 的既有辅助逻辑不表示开放容器操作。`changes` 是既有 update 动作 payload 内的属性映射，不是第二份执行动作数组。

逐组件工作流中，明确为 `form_actions` / `form.remove_component` 且无属性、无引用的工作项，在前置目标解析后直接以冻结的字符串 `node_id` 构造 `slots.payload.nodeId`，不再调用片段模型。节点不存在或规划提供的原始字段标题与节点不符时阻断，不回退到当前选中项。此路径复用片段范围检查、检查点和整批编译；同批其他工作项照常处理。删除未应用建议仍走草稿续改。

新增不分配持久化 ID。clientRef 以小写字母开头，后续只允许小写字母、数字、下划线或连字符，必须唯一并原样保留；它是新节点身份，不是复选框 ID。字段定义路径进一步校验 label、业务 name、唯一 name/clientRef、选项 label/value、数量和总字段数；通用原始新增路径的既有校验深度不同，不能据此宣称已完成全部语义检查。

字段生成、原始新增和转换要求组件在本轮已解析能力目录中。网络仅接受 `form_context.v2` 的 `profileRef` 与可选稀疏restrictions，不再传components、处理器或动作版本表；编译器按当前canvas选择包内真实设计器profile并应用仅收窄限制，未知引用或扩权拒绝。详见属性规范；普通规则登记不等于已核验profile授权。生成、原始新增、属性/选项更新要求profile中明确且非空writableProps，不接受editableProps别名。新增独立读取create及create.writableProps，缺失／本轮删除不回退根目录；属性/选项更新只读取原始writableProps。每轮必须完整最新画布及未保存改动，profile不缓存画布事实。

字段定义接受基础 client_ref、component_name、label、name、required、placeholder、options，以及可选受控 properties／props；原四类创建收口不因 props 扩大，未知槽位不得静默丢弃。组件生命周期动作仅接受已定义 payload，转换 props 是单独协商的目标语义配置，不能用未定义原始补丁绕行。宿主声明额外属性不会自动扩展本地创建 schema 或模型 IR。

“人员类型／人员选择”对应 PersonSelect；辅助组件按真实类别处理，不强加必填或业务名称。CascaderSelect 不得采用模板示例树或平面 options 代替真实静态树。详见[受控创建矩阵](./components/README.md#2026-12-02-受控创建矩阵)。

组件目录约束本轮新增、转换或属性写入，不是完整 `currentSchema` 中全部既有节点的白名单。单层 Flow 中未被修改的既有 `DepartmentSelect` 等节点即使不在目录内或被标为 `supported:false`，也原样保留，不阻止追加已授权的 `Input` 姓名字段；既有节点仍需有非空组件名和唯一非空 ID，字段重名、引用、位置、数量和非空画布禁止覆盖等检查不变。保留既有节点不授予其新增或修改能力；请求操作这些组件时仍按对应动作能力拒绝。用户明确列出字段时只生成所列字段，不按表名补充其他字段。

### 字段位置移动

非续改的 `field_change` / `append` 仅有一个明确的 `form_actions` / `form.move_component` 工作项、无属性及确认配置、无锚点以外的引用，且规划 `target` 仅含 `kind:relative`、指定的 `anchorNodeId` 和 `position:before|after` 时，直接用固定 `node_id` 作 `payload.nodeId`，复制规划位置至 `payload.target`，仍经原片段及整批编译。源标题与真实节点冲突则拒绝。此路径不修补模型返回的越界动作，不把缺省位置解释为末尾，也不替代业务澄清。

复用 `form.move_component`，不新增协议、动作或第二份执行列表。源字段和锚点均固定为本轮完整 `currentSchema` 中真实顶层节点ID；仅源为普通field、PC Flow且动态 `nodePolicies[nodeId].canMove===true` 才允许，显式 `canModify:false` 时Agent保守拒绝。宿主以同源移动资格函数投影canMove并最终复验；属性保存锁不等同移动权限。只调整根列表顺序，不改props、ID、数据库字段名称、绑定及引用，不因保存／入库限制移动。容器、系统、辅助源、嵌套树、移动端和Grid均不开放。

| 用户位置 | 唯一动作payload | 顺序含义 |
| --- | --- | --- |
| 表单最后 | `{nodeId:"name-id",target:{kind:"root"}}` | 移除源后追加到整个根列表末尾，包含按钮／说明之后 |
| 某字段之前 | `{nodeId:"name-id",target:{kind:"relative",anchorNodeId:"anchor-id",position:"before"}}` | 移除源后紧邻真实锚点之前 |
| 某字段之后 | 同上，`position:"after"` | 移除源后紧邻真实锚点之后 |

root若显式带index，使用**先移除源后的列表**下标，范围0至原长度减1；省略才是物理末尾，不接受null、负值、越界或其他位置键。业务IR可用anchorLabel／anchorName／useSelection定位唯一真实锚点，编译后仅留anchorNodeId。源重名须原生选择，不靠猜类型缩小为一个；源缺失先原生询问是否准备新增，拒绝则no_change；同意后按新增授权及结构补齐，保留原位置。锚点缺失或歧义为target业务澄清，不能默默追加。

新增并定位只生成一条位于目标位置的add，不先add再move不存在节点。字段IR的明确末尾用 `proposal.begin.slots.target={kind:"root"}`，最终add的index为整个根列表长度；未指定位置仍是旧“最后field之后、尾部辅助之前”默认。未应用新增草稿可明确续改原add.target；用户明确要求改类型时，也可修订原add.componentName。两者均保留动作身份及其他配置，类型修改按目标新增授权与规则整批复验，仍须点击应用。

逐组件移动模型视图须保留本轮完整根节点顺序，包括末尾辅助节点；源与已声明引用使用受控详情，其他节点仅保留轻量身份摘要，不因此授予额外节点操作权限。普通属性工作项不扩大读取范围。明确移动需求输出原 `form.move_component`，是否无需移动由独立完整快照编译器判断，不以模型 `proposal.no_change` 代替动作校验。

内部骨架 `form.work.plan` 对同一已有字段只列一个可执行工作项：`operation=form_actions`、`capability=form.move_component`，`node_id`、`label` 和 `component_name` 取当前真实字段，`requirements` 保留具体位置和全部修改。统一位置写在顶层 `slots.target`，不在 `items[]` 中增加 `target`，也不把位置当成属性。纯移动的 `properties`、`confirmed` 均为空数组；同时改名为“学生姓名”时分别填 `["label"]` 和 `[{"property":"label","value":"学生姓名"}]`。骨架不接收执行载荷、`result_kind` 或草稿补丁。

组件片段才在 `form.move_component` 的 `slots.payload` 中提供 `nodeId` 和 `target`，另用 `form.property.change` 表达互不冲突的语义属性修改。每个 `form_actions` 工作项既须覆盖已明确的生命周期动作，也须覆盖当前组列出的全部属性；原始修改以实际 `payload.changes` 的规范属性计入覆盖。任一遗漏均阻断，不把移动加改名等混合需求降为纯移动或部分修改交付；纯移动的空属性组不受影响。Python 推导混合类型 `form_changes` 并整批编译；重复move、同属性重复写、删除锚点、其他生命周期重叠或无法证明位置安全的混合结构均整批拒绝。move和属性混合不得抽出move提前执行。

**消费端执行例外**：当前实时invocation完整成功后，若提案是完整纯move、diagnostics空、默认全选且未取消选择、非baseProposalId续改，所有身份真实唯一，并且宿主本地 `formDraftCapabilities.autoApplyMoves=true`，ai-chat沿现有Apply回调提交唯一整份proposal一次，无需再次点击，也不调用`shared.form-change-confirm`提案渲染器。流式阶段不闪现确认卡，执行中与回执后直接展示同一会话模型的状态／真实结果，不改Agent的presentation、唯一actions或Apply协议。该标记缺省false，不是Agent网络静态授权。历史／刷新／旧Run／重复事件／失败／不明完成状态／同轮多份提案均不自动执行；新增、混合或实质未纳入诊断仍确认应用。自动与手动均使用原revision／权限／引用／依赖／候选复验、幂等、原子提交及一步撤销，保存独立。

Agent 的纯移动 `summary` 根据整批校验后的候选根列表说明预期位置，不预报成功，也不要求再次点击确认。按节点身份匹配，仅合并目标相同且最终相邻的字段；按最终顺序列名，不改写 `actions` 的执行顺序。例：依次把姓名、电话插到同一个“部门”之后，第二次插入更靠近锚点，摘要为 `将“电话”、“姓名”依次移动到“部门”之后。` 不同去向分别说明，例如 `将“姓名”移动到“班级”之前，“电话”移动到表单最后。` 相对位置须与整组紧邻，末尾须在物理根列表末端；若后续动作改变了位置关系，或目标是显式下标，按最终位置或范围说明。

符合自动执行门禁的移动成功后，聊天以真实宿主回执为准，只显示一次实际结果，不再并列展示提案、等待确认或保存提醒。纯移动最终顺序已满足时返回无 actions 的 `no_change`；宿主竞态复验发现无变化返回 `rejected`、`code=NO_CHANGE` 且不写事务，聊天中性展示无需移动。失败保持真实原因，不能用模型 summary 覆盖失败回执。具体三端接入与证据见[接入说明](../../doc/ai-chat-property-edit-integration.md#字段位置移动接入与验收)。

### 新增组件语义属性（2026-12-03）

字段 IR 的 `properties` 为组件语义键到值的对象，与当前组件工作状态中冻结的字段种子及新增片段保持同一形状；基础五键 `label/name/required/placeholder/options` 不在 properties 重复，包括中文／存储别名。身份、绑定、任意点路径和未登记键拒绝。最终编译将规范语义键平铺到唯一 `form.add_component.payload.props`；不复制第二份配置、不为新节点生成 `form.apply_property_change`。

逐组件新增菜单也必须遵守该单一入口：基础五键只在同名槽位，扩展 `properties` 只取当前组与真实创建语义 Schema 的交集，保留类型／枚举等约束，不能为缺失键补 `{}`。首组原始 `props` 排除基础五键以及已提供语义入口的同项；后续组仅提供当前扩展语义片段。模型片段若仍在扩展属性写基础键或重复入口，生成校验拒绝，不靠后续补齐、同值去重或覆盖消除冲突；最终编译的重复声明及宿主授权校验保持不变。

宿主必须独立声明：

```json
{
  "componentCreation": {
    "contractVersion": "component_creation_properties.v1",
    "atomic": true,
    "actionVersions": {"append": "form_change_actions.v2", "replace_empty_form": "1.1"}
  }
}
```

本声明位于 capabilities；每组件 `create.properties` 是独立的语义目录，叶子含 `operations:["set"]`、`valueSchema`（或 schema）、真实 `handlerId` 及可选 label／aliases／条件说明。它不是已有节点的 `properties`。旧 `create.writableProps` 保持基础／旧 raw 范围，不授权语义扩展。实际可写项取本地规则、独立创建目录、set、schema、已登记匹配处理器及 PC Flow 的交集。中文 conditions 数组只是说明，逻辑前置条件由本地组件规则及已有受控条件映射核验，不能执行说明文本。

仅批次含语义新增时升级新建到 `1.1`、追加／混合到 `form_change_actions.v2`；同时要求 supportedActionVersions 的真实声明、显式逐动作版本及非空 `catalogVersion`，输出当前目录版本。动作名称、其他动作的 payload／before／依赖／权限以及 presentation 不变。旧版本继续旧 raw 行为，新版本基础五键之外全部按创建语义目录解释，不回退 raw 白名单。旧宿主必须拒绝未知动作版本，不能只靠一个可忽略的标记防止同名键被错误执行。缺能力整批 unsupported，无部分 ready。

最终勾选子集也须满足该版本前提。若1.1／v2草稿取消全部扩展语义新增后，仅剩基础新增或已有属性修改，ai-chat在提交前明确阻止，宿主也整批拒绝；提示重新选择扩展新增字段或重新生成提案，不自动降版本、重绑身份或删除原草稿。重新勾回合法扩展新增后可按原提案继续复验提交。

同字段属性在候选副本中复用组件的值验证、复合验证、依赖、派生模拟、引用和最终状态比较。例如默认数字须落在最终 numericRange 内，customTitle 依赖自定义标题开启；Date format 改写占位提示、edit/display 改写必填时，全部显式基础意图也必须仍成立，不能通过后写掩盖冲突。基础结构、名称／身份、真实 options 和整批位置检查照常执行。接口资料依赖、公式、多行文本24项范围及数字复合 numericRange 边界不放宽。

澄清组 `slot:"properties"` 可带 `property:"rows"` 等规范语义名，此时 patch 只能是 `{"properties":{"rows":5}}`；不带 property 的历史基础组仍仅控制 placeholder。同字段不同属性可以分组，按语义键逐项合并；别名重复、跨组重叠或类型切换后的不适用配置拒绝，不能丢弃原要求。用户看业务问题和中文摘要；枚举／布尔／数字与有明确业务名称的复合子项使用原生问答，JSON 仅为内部传输。基线、候选、回答后及最终编辑草稿均需复验。

错误 message 采用“字段‘申请说明’的‘行数’未通过：原因”等定位文本；可执行阶段诊断保留 `actionId/code/message/path`，path 为 `actions.<actionId>.payload.props.<key>`。Agent 可另附 fieldIndex／fieldLabel／componentName／property／propertyLabel；这些为诊断元数据，不是第二份执行草稿。缺名称／类型／真实选项仍走既有业务补齐，不升级为能力失败。宿主应用时按真实工厂创建候选、语义处理器、全部显式意图复验，整批一次提交、一步撤销、保存独立。

### 组件原子替换与入库硬校验（2026-12-03）

2026-12-17 用户确认：字段是否已保存／入库仅由本轮真实 Schema 字段 `props.sourceFieldId` 判定，不新增平台工具或 SDK 接口。非空白字符串或有限非零数值表示已入库；缺失、null、空白字符串或数值0表示未入库，不要求额外 saved=false。布尔值、数组、对象及非有限数等非法绑定值仍返回未知并拒绝转换／存储操作。不读取节点、meta、策略中的同名值，不再以 isSaved/saved/persisted/disabledName/bindingState 或保存基线作为独立证据；旧标记无论 true/false 都不影响此判定。宿主每次发送 context 和 Apply 都从真实完整画布重新读取，草稿不能修改绑定值。独立节点和属性权限锁、能力及并发复验不变。

替换额外要求 `capabilities.componentConversion={contractVersion:"component_replacement.v1",atomic:true}`、对应动作、`catalogVersion`、唯一顶层节点及 `nodePolicies[nodeId].canConvert=true`。缺少声明返回 unsupported，不回退为多条普通删除／新增。原节点系统／容器或目标不在本地基础新增范围、真实 create、端／布局中均拒绝；同类型请求应走普通属性修改。输入 `targetComponentName` 仍可归一，但不能与 componentName 冲突。

每次替换仅一条动作，输入／输出的 `payload.props` 使用目标组件语义键。四类平面选择组件的 `options` 是真实 `[{label,value}]`；`CascaderSelect` 的 `options` 则为非空 `{dataSource:[{label,value,children?,disabled?}]}`，保留真实value类型与层级，不是已有选项补丁或工厂示例。基础 label/required/placeholder 及平面 options 按创建授权校验；级联 options 和其余高级配置使用真实目标 properties、schema、operations、handler 与既有语义规则在副本中整批验证。级联转换仍要求目标基础创建资格，不把语义属性授权扩成普通新增复杂树。新树按structured-options.v2原子清默认，显式默认只能为null；旧非null平面默认项不可自动迁为路径，原生澄清不设置或稍后更新。显式属性锁及派生defaultValue独立授权不得因合成候选丢失。不接受 name/id/identifiers/sourceFieldId、任意点路径或未支持配置。缺真实选项／标题返回无动作的业务澄清，未知属性或配置暂缓整批拒绝；基本属性与高级语义的派生效果不能相互覆盖。确认 effects 必须说明删除重建、身份改变、同名配置迁移、目标不支持的专有配置不迁移及未保存。

逐组件模型输入与公开执行载荷分层：模型只需生成 `slots.payload.props`；CascaderSelect的options仅填 `{entries:[{label,value,parent,disabled?}]}`，由Python固定模板构造正式dataSource／children树，不由模型输出完整树，详见[填空规则](./components/cascader.md#模型固定填空与程序构树)。已确认节点与目标由Python统一补入；显式身份／目标必须匹配冻结计划。生成和回答解释共用唯一转换边界：`node_id`、`target_component_name`、`properties` 可无损映射为 `nodeId`、目标 `componentName`、`props`，重复同值合并，冲突拒绝；`componentName/targetComponentName` 均为目标，不接受源类型冒充目标。计划式 `component_name` 只有伴随明确目标且与真实源类型一致时才能作源类型断言，单独出现不猜测。只转换动作参数，不递归替换业务树键。正式输出仍只含标准键，宿主不增加下划线入口。当前组生成声明从同一目标值契约投影；结构错误返回原输入的精确 `$.plan_items[n].slots.payload...`、actual、expected与reason，缺已确认计划、显式冲突及非法层级分别诊断，校验失败不生成部分动作、不改画布。

#### 转换属性迁移与问题澄清

用户明确目标值优先；否则从完整最新快照读取双方已登记的同名语义属性，除数据库字段名称 `name` 及受保护身份、绑定外，按目标规则迁移，包括兼容的静态默认值。语义快照处理 description／extra、权限 access、复合计数器等存储差异，不整包复制旧 props。每项仍受目标真实授权、值约束、处理器、条件及最终候选检查；同名不等于同类型或无条件可写。无写入能力直接拒绝，值不兼容但可补齐时按具体属性澄清，不静默丢失。若自动迁移值与正式宿主默认完全相同，且不能直接 set 或其子配置未启用，可保留等价宿主默认，不额外追问。目标未登记的专有属性不自动迁移，接口依赖与公式暂缓保持。

单选框／下拉单选、复选框／下拉复选双向转换，以及其他涉及这四类选项组件的转换，必须先经原生“问题澄清”确认目标类型和真实选项，再生成待应用提案；模型不能自行声明已确认。保留业务 label/value 和静态默认项；只存于 activeKey 的默认项按已登记单／多选规则读取。旧选项 primaryKey 与分配种子不迁移；停用、颜色、层级、关联或未知选项元数据无法由当前平面合同完整表达时明确阻断，不剥离后继续。

转为多行文本而行数未明确、也未迁移时，在目标有相应授权的前提下询问：“‘申请说明’将转换为多行文本。输入框显示多少行？”提供 `3`、`4`、`6` 和“稍后手动更新”，也可填写满足目标规则的其他整数。行数互斥选择，不伪造 SDK 多选表单。其他属性缺口复用同源业务问答；依赖开关不满足时明确说明需要开启的配置。可选配置允许延期，依赖它的子配置同时延期并提前说明；最终 effects 列明延期项，不写入对应 props，不承诺宿主工厂不初始化默认值。核心标题、真实选项及转换确认不能延期；权限、入库、引用、revision 等失败不能用延期绕过。

`conversionGuidance` 仅是无动作状态中的内部冻结草稿，保留整批原 IR、当前问题、确认与延期决定及完整宿主快照指纹；不进入 ready 提案，不成为第二份可执行清单。暂停保留草稿，取消结束本次转换；缺原生问答接口则保持非执行状态。等待重放不重新调用模型，回答前后核对快照和授权，变化即阻断；回答后重编译整批，全部通过才交付唯一 actions。业务引导确认不代替 ai-chat 的最终应用确认，也不直接改画布或保存。

已入库或入库状态未知字段的删除，不得与新增／转换出现在同批，保守阻止通过拆成普通动作绕过替换保护；普通纯删除仍按既有独立权限、引用、确认和事务处理。原始 update/options 与语义属性路径共同保护存储相关配置，入库证据仅取真实字段 props.sourceFieldId，旧 saved 等标记不参与判定。存储属性按本地 saved_lock 与真实宿主策略逐项判断，不根据名称推断；2026-12-07 起选项组件的自定义选项（options）、颜色（enableColor）和关联父字段（relatedParentField）在保存或入库后可通过受控语义属性路径修改，但节点显式锁、本轮授权、处理器与候选校验仍生效，原始整包 options 更新不能绕过该路径。其他存储属性继续适用保存锁，纯 UI 属性仍须逐项授权。正常删除不是转换授权，也不得由 Agent 自动拆成两次应用实施替换。

宿主通过真实工厂分配新节点身份，在事务副本原 root 槽位创建目标节点；只保留未入库业务 name，不复制持久化绑定。其他组件、布局位置保持；当前不重写外部字段／公式／联动引用，发现引用整批拒绝。最终已编辑草稿再次验证全部属性、绑定、固定目标、revision、引用与目录版本，全部成功后一次写 Store，新增一个可撤销历史帧，更新草稿 ID 及选择并返回真实 actualChanges；失败不提交，幂等仍绑定最终请求。应用不是保存。

当前已在指定本地 `form-refactor/ts-ui-ai-form-frontend-refactor` 宿主和 `ai-chat` 源码接入；安装／构建部署与远程模型自然语言验收分别进行。新建使用独立基础／语义授权，其他布局和接口依赖暂缓边界不随替换扩展。

## 级联静态树原子重配

规划、当前属性生成／回答及草稿续改的数据源值使用内部固定entries填空，由同名组件Python模板构造树；模型不直接生成dataSource／children或元数据。此为模型边界，不改变下述公开动作合同或真实宿主能力。

已有PC Flow级联选择复用 `form.apply_property_change`，payload 为 `{nodeId,componentName:"CascaderSelect",property:"options",operation:"set",value:{dataSource:[...]}}`。空dataSource表示清空，不新增clear动作，不先清空再新增。真实 `structured-options.v2` 把实际树变化与默认值清空null作为同一确认动作；before沿两键raw快照保留options/defaultValue原始存在性和值，effects只说明副作用，不复制新值。完全相同树不清默认、不产生事务。同批非空默认路径与变化树冲突，不能靠动作顺序覆盖。

该动作需真实默认值clear授权及显式锁复验；入库破坏旧typed路径／叶子身份、未知历史来源、公式和受影响引用仍拒绝。宿主按最终已编辑单一actions复验，原子Apply／一步撤销同时维护两键，保存独立；不增加动作版本或扩写其他组件能力。细节及边界见[级联数据源规则](./components/cascader.md#静态数据源重配2026-12-30)和[属性副作用](./properties.md#级联数据源的复合副作用)。

## 位置、顺序与选择子集

1. 按 actions 数组顺序确定性处理，保留未被取消动作的相对顺序；依赖选择和执行条件由宿主复验。支持的引用键中若引用本批 clientRef，必须指向更早的创建动作并在 dependsOn 包含其 actionId，不允许新节点前向引用或未选中的创建动作。
2. `target={kind:"root",index:非负整数}` 表示执行到该动作时的物理根列表下标，不能越界。原始动作省略 index 表示物理根列表末尾。
3. 字段 IR 默认追加表示最后一个字段之后，category 缺省视为字段；末尾非字段节点保留在后方。编译器必须输出明确 root index，因此该默认行为与原始 root 无 index 的物理末尾追加有区别。
4. 字段 IR 的 target 可用 anchorName、anchorLabel、useSelection 唯一解析真实锚点，再为连续新增生成递增 root index，保持字段原顺序。缺失或歧义须澄清。
5. 原始 `target={kind:"relative",anchorNodeId:"真实ID",position:"before"或"after"}` 仅接受已有真实锚点，不开放 clientRef 锚点。部分组件更新仍依赖现有节点类型；引用检查不会自动授予所有动作以 clientRef 为目标的能力。不支持 Grid、容器和槽位位置。

删除已有字段使用同一 `shared.form-change-confirm` 卡片，`form.remove_component` 动作默认 `display.selectedByDefault=true`；展示名称和类型由消费端从宿主真实快照按固定节点身份读取，不在 payload 增加字段配置副本。纯删除卡主按钮为“删除”，用户可取消勾选，点击前不得修改画布；点击后只提交所选 actions，宿主复验并原子删除，成功后提示未保存并保留撤销。

取消或删除一条建议只修改尚未应用的 actions 草稿；删除已有节点须有 `form.remove_component` 及能力授权。移除创建动作后必须处理依赖和引用，不能留下悬空动作或静默补选创建动作。格式、选项、开关等属性依赖也统一引用 actionId。

勾选子集后必须重新验证顺序与位置。例：两条连续新增的 root index 为 2、3，只选择第二条时不能直接使用旧 3。只有整批都是新增动作、显式 root index 连续且可证明独立、无其他位置/引用影响的序列，才可按保留顺序重算为 2；这属于派生位置修正，不是自动增加用户动作。混有移动、删除、相对锚点或其他复杂位置时拒绝该子集并要求重生成。仅验证下标未越界不够；宿主仍要基于最终草稿复验位置含义。

## 表单配置、规则与公式

| action | 既有 payload | 能力与限制 |
| --- | --- | --- |
| `form.update_form_config` | `changes` 中且仅一项已授权表单语义配置 | 1.2.71 起仅 PC Flow、`form_container_properties.v1` 原子能力及 `form_change_actions.v3`；按真实规则校验值、原始 before 和最终引用，不接受任意映射，详见[容器配置](./properties.md#表单容器配置1271) |

`form.set_validation`、`form.upsert_linkage`、`form.set_formula` 在当前四模式真实 profile 中均未开放，已移除预留注册、菜单及专属组件扩展声明，不再提供条件式旧入口。此类请求明确返回未支持，不能静默省略；若未来恢复，须以真实宿主处理器、授权、受控值结构和完整候选／引用规则重新接入。各属性自身的接口暂缓、公式拒绝与安全校验继续保留，不因清理开放远程配置。

表单容器动作无 nodeId，目标由提案固定 schemaId/baseRevision 决定。仅含容器配置或与字段混合时继续使用 `form_actions`／`form_changes + append`、`form_change_proposal.v1`，确认卡按业务意图选择，包含容器动作的批次统一协商 v3；没有容器动作时不升级。v3 不替代组件创建／属性编辑独立授权，混合新增语义仍须通过 v2 对应的真实创建规则。容器属性各项以三列中文差异只读展示，可独立勾选，不提供值编辑控件，复合项不可拆叶子提交；同项重复、未知键、非法值或无效最终范围整批拒绝。`preconditions.before={exists,value?}` 由编译器从完整快照读取，原状态不放进 payload；display 不参与执行。宿主须依据最终草稿重新校验与原子应用，容器卡原值提交不免除复验。

## 属性与撤销动作

保留 `form.apply_property_change` 和独立 `form.undo_property_transaction` 名称及既有语义，放在顶层 actions。属性 rule/linkage 暂不支持，不生成动作。它们不借通用动作路径绕过属性授权。修改动作的新值只在 payload，原状态只在 preconditions.before，不返回 after。set/copy 带 value；clear/unset/reset 不带 value。专用撤销要求见[属性规则](./properties.md)。

### 已有单行文本关联字段

本节保留首期标题与链接；当前已扩展到[关联字段组件清单](./properties.md#选择关联表单字段)中22类真实有该面板项的组件。仅PC Flow已有顶层字段使用 `form.apply_property_change`，property为`relatedField`，operation为set或clear，handler为`related-field.v1`。动作及value中的componentName必须同时为目标真实类型，每个正式执行定义仅允许自身类型，getType.type也使用此原名。以下以Input为例；没有新动作、第二套目录载荷或整包props旁路：

```json
{
  "nodeId": "真实目标节点",
  "componentName": "Input",
  "property": "relatedField",
  "operation": "set",
  "value": {
    "sourceNodeId": "真实来源节点",
    "relatedType": "person",
    "componentName": "Input",
    "relatedFieldId": "真实目录字段",
    "label": "真实字段名称"
  }
}
```

relatedType仅form/document/process/person/department；form来源另携真实`relatedFormId`，其他类型不得夹带。sourceNodeId／relatedFormId／relatedFieldId最多200字符，label最多1000字符，均非空字符串，与正式宿主定义一致；value拒绝额外键。身份不由模型生成，label仅来自真实目录。clear不带value，删除局部绑定和该目标根级relatedFields映射，不写null／空对象；before仍仅在`preconditions.before`保留真实局部存在性和值。

设置先经两轮原生“问题澄清”，分别固定当前画布来源和接口目录字段；普通网络context伪造目录不授予编译权限。来源身份、关联表单、目录、明确要求、节点显式锁、端／布局、动作及操作授权均独立校验。同批删除或改写／重建来源不能沿用旧目录，不按类型重新绑定；纯移动保留来源身份。新增关联、copy/reset/unset和清单外组件仍不开放。私有目录可保留fieldType/dataFormId供原子根映射使用，不能额外放入value；根componentType为目标真实类型，bindFormId按目标AssociateForm配置优先、真实AssociateForm目录项回退，均缺失则不写，不能用来源relatedFormId代替。

宿主Apply须重新读取真实目录、复验before和revision，在候选副本中原子更新局部绑定与根级`schema.props.relatedFields`，改绑清除旧目标映射并保留其他目标，旧来源歧义拒绝。点击确认、一步撤销和保存分离不变。候选失效、目录不可用或不完整、明确冲突返回无动作诊断，不静默交付部分绑定。详见[文本规则](./components/text.md#选择关联表单字段首期接入)及[三端接入](../../doc/ai-chat-property-edit-integration.md#单行文本关联字段两轮澄清接入)。

## 引导确认（非执行产物）

默认使用表单业务域，生成／创建／新增的动词不改变领域，“学生表”等按表单理解。澄清只围绕本次表单的业务用途、表单项、名称／描述、校验、选项、组件、分组、布局或提交后联动等缺失信息，不问 MySQL、SQL 建表、Markdown 表格、Excel/CSV 或输出文件格式，不重复已明确要求。业务方向不是新能力白名单：未支持配置须明确说明限制，不能通过追问暗示可执行。表单专属路由、提示约束和线上验证边界见 [默认表单业务域](../README.md#默认表单业务域1235)；该变更不新增动作、IR 槽位、卡片或平台事件。

`proposal.needs_clarification` 的 IR 保留 summary/question/choices/code，增加可选 `scenario_options`：恰好三个只含非空 label/description 的具体场景，标签不能重复或包含“其他”，不能同时提供非空 choices。编译器追加第四项“其他”，输出 proposal.clarificationOptions，每项为稳定 id/label/description；场景项 ID 为 scenario-1 至 scenario-3，其他为 other。此列表只有询问语义，不是动作草稿或宿主执行能力声明。普通定位/属性澄清仍可只含 question/choices，不为凑四项捏造目标。

前序内部步骤冻结候选，等待步骤调用平台原生 clarification.request；答案用冻结 ID 查回标签与说明，一并传入后续意图分析，避免选项的语义细节丢失；文本必须非空，未知 ID/答案类型失败关闭。其他入口通过第二个稳定问题收集用途。取消为 no_change，缺少平台澄清接口时保留 needs_clarification；两者均无动作和应用卡。最终编译收到原需求和答案，保留原始约束并按宿主能力重新校验。选择推荐不等于应用确认。恢复检查点及平台事件接入见包 README 与三端接入说明。

### 生成结构缺口的前置澄清

1.2.36 增加编译器驱动的结构补齐：`form_fields` 无字段、字段定义缺 label/component_name、选项组件缺少或非法 options 时，输出非执行 `clarificationKind=form_completion` 与 `FORM_INFORMATION_REQUIRED`，保留完整输入 IR 及待补齐槽位到 formCompletion。选项要求数组非空、每项 label/value 为非空文本、业务值唯一并满足宿主数量限制；该检查同时适用于原始新增及 options 更新动作。未知属性、能力缺失、非法身份／引用等继续拒绝，不用空选项或换组件消除错误。

原生逐题收集真实业务信息，只替换冻结 IR 中当前槽位；补齐后整批重编译，其他缺口继续等待。没有经过澄清的生成和已有场景回答后的生成均适用，不以计划／场景确认代替可执行结构校验。只有整批 ready 才提供确认卡，缺口、取消或暂停均无顶层执行动作。不得猜 options.value、默认填一个选项、删掉问题字段或其他动作后生成部分方案。该分支不新增模型 capability、宿主动作、卡片或平台事件；状态字段、暂停与线上验证边界见 [结构完整性](../README.md#提案确认前的结构完整性1236)。

当前缺口定位在组件工作状态和仍可达的 form_completion 中推进，保留完整字段、位置及其他配置，不把缺选项升级为普通编译失败。旧 `field_draft` 基线／候选状态机已移除；业务回答仍不能改写其他字段或替代最终整批校验。

新增性别可在无其他选项范围时采用男、女两项，具体单选组件仍须本轮授权；完整提案直接进入确认。2026-12-09起四类选择组件统一使用唯一数字字符串value（该场景默认1、2），覆盖历史同名中文保存值约定。问题澄清接受真实选项名称或明确数字编码；已有数字编码保留，中文／英文编码确定性映射并同步默认项。已有选项改码仅真实option-patches.v2处理器授权，入库及引用门禁保持，详见[选项规范](./components/choice.md)。

### 空表单与同名字段

进入设计器即已有表单。`currentSchema.fields=[]` 表示空表单，不询问是否创建实例；缺少完整快照不是空表单。`request_intent` 是内部业务意图，不是执行授权。“新建学生表”按 `form_creation` 推荐整组字段；“新增学号”按 `field_change` 操作局部字段。确认卡按意图选，执行模式按真实快照和动作选择，见[双确认矩阵](#2026-11-25-pc-双确认与统一变更)。找不到修改或删除目标不改为新增。

逐组件流程对两类意图的新增普通字段、补齐后的标题、续改中新加或改标题的新增建议，按本轮真实普通字段 `props.label` 去首尾空白后精确匹配。不用历史、草稿虚拟节点或近似名称代替真实目标。同一批冲突用原生普通题组逐项询问“表单中已有‘姓名’，这次怎么处理？”：

- **保留已有字段**（`keep`）：不生成这条新增，不修改原字段。移除的是待确认建议，不是画布节点。
- **更新已有字段**（`update`）：多个目标按画布位置继续选择，绑定唯一真实节点。只按正式语义修改明确配置，不隐式换类型或改数据库字段名。选项更新以真实身份打补丁，不接受伪造身份、不同保存值或顺序。授权、显式锁及整批依赖照常校验。
- **新增同名字段**（`add`）：保留原字段；新增字段须通过数据库字段名称唯一性等创建校验。
- **自由文字**：使用题内输入框，不伪造选项。可说明“原姓名改为家长姓名，新增学生姓名”。含义不清继续问，改名后重新检查真实同名，保留前序已明确的修改。

首次同名选择不消耗普通业务补问次数。自定义说明的补问和改名后实际再次撞名的题组共用原 Run 的 10 轮业务预算，每个答完的补问题组计一次。用完后仍可完成不再撞名的改名；需要再问时停止，不交付部分提案。平台题组 `max_rounds=128` 与此独立。中断按原问题和候选恢复，见[三端接入](../../doc/ai-chat-property-edit-integration.md#空表单与同名字段)。

跳过建议只在影响后续位置且可证明为独立、连续的根级新增时收紧下标，跳过末项不改前面的合法位置。仅正式属性编译证明无变化且与保留写入无冲突时才省略同名更新，不能吞掉相反要求或授权失败。全部保留且没有其他变更时不生成可执行动作；整表推荐即使只剩更新已有属性，仍用整表确认卡。冲突选择、结构补齐和最终点击应用互不替代。

### 逐题字段澄清循环

**当前实现说明（2026-12-22）**：逐题补齐、同题自定义及已完成配置保留由四阶段 `component-work.v3` 统一执行。以下 `fieldClarification/resume_field_clarification` 的独立状态机是已移除的历史记录，不是当前输入或恢复合同；原生等待与显式恢复使用[当前流程](#140-按需静态串行生成与整批交付当前实现)的完整检查点和宿主复验。名称、真实新增候选、选项／属性解析仍共享，不为旧恢复格式保留执行入口。

2026-12-10补充：自然语言生成的选项字段先按[选项建议规则](./components/choice.md#2026-12-10-自然语言生成的选项建议)提供静态候选，未指定具体组件时1～3项用单选框、4项及以上用下拉单选，不例行询问选项或类型。该规则覆盖本节历史“仅保留明确值、不预填类型”的选项字段部分；其他元信息不据此推断。模型在前序步骤给出建议及摘要，Python冻结已有options并在组件缺失时确定性选择；等待重放不重新调用模型造候选，仍保留真实资料缺失澄清和整批校验。

局部新增的逐题收集以部分字段需求为起点，不创建物理实例或写入宿主。`fieldClarification` 只描述非执行需求状态。字段可以仅有标题或尚无任何已知值，保留明确的基础槽位及受控 `properties`；无法表达的要求明确说明字段和配置，不得静默丢弃。自然语言提取依赖模型，结构校验不证明所有用户要求都已识别。

依字段原顺序，每次仅问一题，先 label，再 component_name，再该组件属性。组件候选只来自本地受控创建规则与宿主有效新增授权的交集；不预选，不把普通/随便一个框解释为 Input。已明确值不重复问；同槽位的无效或模糊回答在下一稳定 key 继续。名称／占位提示输入文本，类型接受本题选项或明确组件名称，required 接受明确布尔语义。选项组件必须提供真实 label/value，题面要求逐行“显示名=业务值”，不要求JSON、不猜序号；无业务值继续追问。每个题面只询问当前属性，不把类型、必填、提示一起抛出。

逐题循环只按真实缺口询问基础属性，不把全部可选面板项逐一追问；已明确的扩展 properties 保留到最终组件规则及独立创建授权复验。描述、行数、数字范围等按“新增组件语义属性”约定可表达；不能据已有属性编辑能力推断新字段写入权限。无法表达的要求整批 unsupported，不静默采用其他组件或丢要求。删除、转换不存在节点不能被解释为创建新字段；移动找不到源字段仅在用户原生确认准备新增后才进入字段创建草稿，未确认不得新增。禁用、动态来源和接口暂缓仍按各自边界处理。

固定出口：信息充足则整体编译生成提案；取消则 no_change 并清理 pending；暂停/预算耗尽则非执行 needs_clarification 并保留 pending。用户选“剩下稍后编辑”或明确说“先这样，剩下我后面在设计器改”，只跳过当前及其后可选属性，summary 标注待编辑；缺 label、类型或选项组件真实 options 时只能停止追问并保留草稿，不能违背既有可编译契约猜必需值。新路径编译不补 required=false，保持未指定属性缺省；不改变旧生成路径的默认行为。缺 name/client_ref 时确定性分配 field_N 并经过原有命名规则复验，这不是默认业务元信息。

正在澄清时，新需求不能填入当前槽位；识别到“新增/修改/删除…字段/表单/标题”先问是否完成当前字段。选择继续则暂存新需求、继续原字段；明确“先把上一个字段放一放”或选暂停则保留半成品及 queuedRequests，返回非执行结果。当前实现不自动执行排队的新需求或切换真实表单，消费端需使用最新 context 另发请求。文本控制按明确用语处理，不能声称覆盖任意自然语言的暂停/转题理解。

暂停等非执行输出的 fieldClarification 包含 draftId、hostFingerprint、resumeFingerprint、fields、deferred、pendingIndex（已进入提问时）、round、status、isClarifyingField、originalRequest 和 queuedRequests。业务下一轮输入 `{resume_field_clarification: 上次完整非执行proposal}` 时不重跑模型；复验部分字段和 deferred，按排除 requestId 的规范化快照核对 resumeFingerprint，允许新 requestId，但能力/画布/revision 变化拒绝。恢复按已确认值继续，仍需复验创建授权。

循环题 key 由草稿身份、当前轮次、当前字段与错误/转题状态确定，原生 request 显式 max_rounds=128，最多120题后保留草稿，exhausted 也不生成；可以通过业务恢复继续，不宣称平台支持无限单次 Run。逐题收集依赖前答所以使用单题 request，区别于同名冲突的 request_group，不在等待重入调用模型。宿主快照在收集前、每次回答后和最终编译时复验；取消、旧快照、非法选项均不交付部分动作。局部字段收集只在信息足够时按 `request_intent=field_change` 结构化编译 `form_fields + append`，至少一个字段；最终提案无 fieldClarification 或第二份字段清单。真实平台等待、恢复与消费端需联调，本地 SDK 替身测试不代表部署。

### 字段槽位草稿

**历史说明，已移除（2026-12-22）**：下列 `field_draft`、`fieldGuidance`、`fieldSelection`、候选换页和四轮复核描述不再属于运行时合同。当前澄清能力菜单不提供 `field_draft`，编译器拒绝未登记澄清槽位；新增字段沿当前组件检查点、原生业务补齐及整批编译处理，不回退本节旧链。共享的同题自定义文本与真实类型身份校验仍保留，最终提案／宿主协议不变。

历史字段级歧义使用 `proposal.needs_clarification.slots.field_draft`，不能混入 scenario_options 或 choices。这是非执行引导状态；字段基础结构及受控 properties 与 form.field.define 一致，最终仍是唯一 actions，动作名称不变。结构示例：

```json
{
  "prefill": "在事由后插入联系人，称谓可修改。",
  "begin": {
    "summary": "新增联系人", "result_kind": "form_fields", "mode": "append",
    "target": {"kind": "relative", "anchorNodeId": "reason", "position": "after"}
  },
  "fields": [{"client_ref": "contact", "component_name": "Input", "label": "联系人", "name": "contact"}],
  "groups": [{
    "field": 0, "slot": "semantics", "reason": "联系人称谓尚不明确",
    "options": [
      {"label": "紧急联系人", "patch": {"label": "紧急联系人"}},
      {"label": "日常联系人", "patch": {"label": "日常联系人"}}
    ]
  }]
}
```

begin 支持 `result_kind=form_fields` 或 `form_changes`，`mode` 必须显式为 append；仅允许 summary/title/result_kind/mode/target 及可选 `request_intent=field_change`。Native Capability 为此提供封闭的嵌套 Schema，不再只声明无约束 object；不接受 field_requirements、actions 或已有节点属性修改。fields 仍是完整待插入组合，不含旧字段；form_changes 在此只编译这些新增字段，不扩大引导的动作范围。保留完整位置约束；未指定位置省略 target，沿用最后一个字段后的追加规则。两种输入最终均要求统一变更能力并生成 `form_change_proposal.v1` 与 `shared.form-change-confirm`；含语义新增时 actionVersion 为 v2，否则 v1。

1.2.32 修复前，begin 的统一变更类型或 request_intent 都会触发笼统的“字段引导仅支持已有表单 form_fields + append”，在准备步骤直接失败，尚未调用原生澄清。该日志本身不能区分类型、模式或多余槽位；修复后分别报告 begin 对象、未知槽位、mode、result_kind 和 request_intent 问题，不放宽覆盖非空画布或能力校验，也不通过丢键、默认模式或重试吞掉非法草稿。

展示候选前，预填组合及每个推荐单独替换后的组合都必须可编译；缺选项等可补齐信息先进入上述 form_completion，不能在冻结阶段把业务缺口变成 Run 失败。本轮全部回答合并后再次整体校验，名称冲突、类型不兼容、未知属性、能力缺失等都阻止整批，不删除其他要求“修复”。基线只是候选预填，所有尚未解决的歧义组必须收到有效回答才能生成提案。原文语义与候选业务真实性由模型规则约束，编译器确定性校验结构、能力、身份、引用和最终候选；不能声称已证明自然语言需求完整性。

每组只对应一个字段下标与一个槽位类别；语义属性组再由 property 定位，同字段同属性不得重复：

| slot | patch 允许键 | 当前边界 |
| --- | --- | --- |
| semantics | label、name；完整候选另含 component_name 及有依据的 required、placeholder、options、properties | 语义未定推荐完整字段；仅称谓歧义可单改名称。client_ref、数量与位置固定 |
| control | component_name；可选 unset | 宿主可用组件与本地支持交集，不能隐式删除不兼容选项 |
| validation | required | 仅布尔值；不自动推导长度、正则等校验 |
| data_source | options | 有依据的静态 label/value 数组；不绑定动态来源 |
| properties | 无property时placeholder；有property时仅properties[property] | 按组件创建语义授权及值规则；同字段不同配置逐项合并，不整字典覆盖 |

完整语义补丁一旦设置控件或属性，必须同时包含 label/name/component_name；如 `{"label":"手机号","name":"phone","component_name":"Input"}`，不凭名称推断必填、11位或动态来源。semantics/control 的可选 `unset` 数组显式列出要移除的 required/placeholder/options；其他属性组只能清除自己的键。禁止删除身份、同时设置并删除或重复键。省略属性表示保留，跨控件不自动清理；清理须有用户约束依据，并由用户确认及整体编译复验。完整语义候选与同字段其他分组不可重叠写属性，自定义合并也检查重叠，避免后组覆盖前组。候选属性的自然语言依据仍由模型判断，结构校验不能证明其业务真实性。

前置步骤使用 `clarification_kind`（field_addition/property/scenario/target/other，输出为 clarificationKind）区分字段新增、属性修改、场景、定位及其他澄清，不用关键词路由。字段草稿隐含 field_addition。普通澄清缺分类，或已确认 field_addition 却缺 field_draft 时，检查完整最新 currentSchema、snapshotScope=full 与有效的 form_context.v2 profileRef；静态动作版本从 profile 恢复并受 restrictions 收窄，不要求网络顶层 supportedActionVersions。缺失或无效的宿主能力按实际合同错误拒绝，不向业务用户追问技术参数。上下文有效时仅调用一次相同 Native Capability 生成器，带原请求与修复要求重新分类并生成结构化候选；修复不能把未定需求猜成 ready/no_change。仍缺结构化字段草稿或分类则 form_field_guidance_repair_failed，模型/编译失败保留原失败，不进入空 options 等待。已明确属性/目标澄清、场景三个加其他、ready 需求维持原路径。2026-12-09 属性编译器对自身产生的可澄清错误必须设置分类：TARGET_REQUIRED 为 target，其他属性条件／补值／依赖问题为 property；保留原 question 和 diagnostics，不进入字段候选修复，不把合法的无 choices 属性澄清误报为 form_field_guidance_repair_failed。此分类由实际编译路径决定，不依赖模型猜测，也不放宽整批校验或生成部分动作。修复只在有检查点的前置步骤执行；等待和选择后编译都不调用模型。

每组最多20个冻结候选。新增字段语义题每轮最多显示3个业务推荐，超过3个时按草稿身份稳定抽取，同一等待重放时维持候选与顺序。其他题每轮最多5个推荐，候选不足时如实展示，自定义不算推荐。label 非空、不重复、至多16字且不能以选择/设置/配置开头。相同补丁不重复推荐。开放槽位总有显式“自定义”入口。外层流程大标题固定为“问题澄清”，内部题组说明使用“选择字段／自定义字段”，小标题如“第1个字段选什么？”“字段必填吗？”。用户题面只讲业务，不重复完整建议，不展示模型 prefill/reason、JSON、内部槽位键或字段数组；内部题组说明不替换外层流程标题。

字段名称已明确、只有组件类型待选时，必须使用 control，不用 semantics 重问名称。纯 control 题组的内部标题为“选择字段类型”，每题按字段名显示“采购事项用什么类型？”“采购物品用什么类型？”等；名称与原字段顺序保持。该组 key 为 `field-<24hex>:v<1..4>:types`，每题 ID 为 `<组key>:g<原组下标>`，仍用原生平铺单选和原推荐映射，只写 component_name。混合组保持 `:inline`；无同字段 semantics 歧义的 control 题也带名称，名称仍未定则保留通用短问题。名称是否明确由模型按原需求与已确认信息分类，编译器不从名称关键词推断类型或授权。

2026-12-03 起选择 semantics 题的“自定义”就在当前题内展开“字段标题”输入框和“字段类型”下拉框，不先提交推荐组、不另发第二轮标题／类型表单。每个字段仍只占一条原生题，推荐与自定义可混合后整组一次确定。类型来自本地受控创建规则与本轮宿主实际新增授权、可写属性、端和布局的交集，必须选择当前冻结 ID，不按文字猜类型、不预选组件。仅改标题且组件未变时保持最小名称补丁；修改组件则形成完整语义补丁，保留已有其他配置。完整语义的选项组件仍须补齐真实选项。直接普通文字回答继续按对应受控槽位解析；其余类别只收集本题对应的组件、必填与否、占位提示或静态选项，选项每行填写“选项名称=实际保存的值”，不猜保存值。模糊标题仅补问标题并保留已选类型；其他无法明确解析的内容按需补问，每项最多三次。全组收集后才原子合并和整批复验。更换组件导致原选项不兼容时，单独确认，不隐式清理。control 不能补写 options；缺少选项且未在独立选项组补齐时明确阻断，需通过完整字段自定义确认组件及选项。

已有画布只收到「新增一个字段」时，需求分析可以没有组件范围。基础 `semantics` 草稿可使用本轮宿主授权新增的候选类型，其余操作仍检查原需求范围。提交同题自定义后，需要 `name` 的新增字段按最终标题生成 `拼音首字母_四位随机字符`，无法取得拼音时取规范化组件名。使用随包 Unihan 普通话首选读音逐字转换，后缀使用小写字母或数字，同一问题和答案重放时保持一致。宿主命名规则、保留名、画布及批内重名均须校验。通过整批校验后直接生成待应用提案。需要真实选项或答案有歧义时，只补问缺失内容。

语义未定／混合同题组身份为 `field-<24hex>:v<1..4>:inline`，题 ID 为 `<组key>:g<原组下标>`。选项编码变更使用新的草稿身份。semantics 题使用 SDK 既有 `options_mode=tree`、`selection_mode=single`、`allow_free_text=true`。推荐叶子为 `<题ID>:oN`，可选保留项为 `:keep`，最后一项为 `{id:"<题ID>:custom",label:"自定义",selectable:false,children:[...]}`。children 只包含冻结类型叶子 `{id:"<题ID>:custom:component:<类型标识>",label:"<标准中文名>",selectable:true}`。类型标识使用字母、数字和下划线，由 Agent 查表还原组件键。其他类别仍为普通平铺题。

ai-chat 严格识别上述原生身份及树结构后，把 custom 分支显示为可展开的业务入口，类型只使用该题叶子。确定时该题沿用原生 `kind=text/text`，text 是内部编码的精确三键对象 `{schema:"form_field.custom.v1",title:"邮箱",typeOptionId:"<本题冻结类型ID>"}`；用户无需填写或看到此编码，历史也只显示标题与中文类型。后端只在 semantics 首组识别该结构，校验 schema、字段集合及本题冻结类型 ID；未知键、旧版本、跨题类型或只交 custom／类型 ID 均拒绝。推荐仍用原生 selected；answers 不重不漏覆盖当前组，不提交选项对象或增加 resolve 字段。普通文字仍是受控业务回答。input_enabled=false 或末轮禁文本时不能提交自定义，推荐继续可用。旧 `:custom:form:r` 布局仅用于既有历史展示；当前 Agent 不再生成该标题／类型组。补问使用新确定性 key，最终提案确认和应用独立。

编译器输出非 ready 的 `proposal.fieldGuidance`，包含上述草稿、由内容及宿主快照计算的 draftId、version=1 和 hostFingerprint。平台检查点保存完整候选 patch，不向 SDK options 添加 payload/slot_key。每题及选项 ID 带 draftId、当前版本及组序号，推荐选项映射回冻结 patch；任何未知、旧版 ID 或缺失分组失败关闭。等待步骤产物 fieldSelection 只在内部保存最终字段值与身份版本，最终步骤复验当前宿主指纹并直接结构化编译，不产生第二份最终字段清单。

复核题按字段顺序用中文列出名称、组件标准名、已确认的基础信息和全部扩展配置，询问是否按以上内容生成提案，并提示后续仍需确认应用，不展示原始字段数组。操作独立于槽位推荐：confirm 显示“按以上内容生成提案”；back 显示“返回修改”，恢复本轮回答前的字段和确认状态；regenerate 显示“换一组推荐”，在冻结池中移动一页并保留已确认值，不能调用模型重新解释答案。每次重新展示版本递增，最多四次；原生所有请求显式 max_rounds=128，为分步自定义、模糊回答补问及选项移除确认预留自由文本预算。请求 key 确定性生成，重入从相同前置检查点重放；不使用全局会话状态、随机 key 或自行创建 Run。失败码 form_field_guidance_invalid，最终内部身份错误为 form_field_guidance_stale。缺少原生分组接口保持非执行状态，取消不保留 fieldGuidance。选择推荐不是 Apply 授权。

## 错误与应用

组件、属性、动作或动作版本能力缺失不得静默忽略。规划阶段可将无依赖的未支持需求单列为 `operation=unsupported, independent=true`，与同一节点唯一的可执行工作项并存；例如移动未授权但标题修改已授权，仍生成标题修改的待确认提案，无须先额外确认接受“仅改名”。独立拒绝项不调用生成模型，也不终止其余工作。逐组件属性生成以冻结 `component_work.requirements/properties` 为写入范围，完整原文仅保留共同约束；只读内部 `independently_unsupported` 记录已排除需求，生成、回答解释与续改均保留，不把原文中的这些操作重新视为纯属性范围冲突。属性组只构造当前实际使用的提示，成功直接提交属性片段，不要求 `proposal.begin` 或额外业务确认；不再保留旧纯属性整请求生成入口，当前组级越界拒绝仍保持。最终 `summary` 与 `diagnostics.message` 使用 `UNSUPPORTED_COMPONENT_REQUIREMENT` 明确逐项说明未纳入的需求及原因。全部均不支持时仍为 `unsupported`，无动作或确认卡。用户明确要求同时成立、创建必要约束、复合配置、引用依赖、附件完整性、安全校验失败以及实际动作编译的能力缺失仍整批阻断；不能编译失败后删除动作换取 ready。其余典型码：MISSING_COMPONENT_CATALOG、UNSUPPORTED_COMPONENT、MISSING_WRITABLE_PROPS、UNSUPPORTED_PROPERTY、ACTION_UNSUPPORTED、ACTION_VERSION_UNSUPPORTED。最终动作继续整批校验、确认及宿主复验，不自动应用或保存。例如未声明禁用语义时说明“暂时还不支持禁用”，不猜 disabled/readOnly/edit=false/access 或以禁止手工编辑替代；用户明确要求且授权的权限操作仍使用既有语义。
可补齐的生成业务信息缺口（字段、名称、类型及真实选项）进入上述 form_completion 原生澄清，不再将缺少 option 直接作为 Run 失败。其余非法 payload、引用或值由生产 handler 转为 `form_proposal_validation_failed` 并中止 Run；锚点缺失/歧义为 needs_clarification。其他属性诊断见属性规范。非 ready 状态不携带执行动作。原始新增选项组件先核对宿主新增及 options 写入授权，再识别缺少或无效真实选项并进入补问，保留已确认的完整属性；补齐后的完整候选仍接受组件创建规则与整批校验。候选冻结中的能力不足保留原始诊断并返回 unsupported，不转成普通校验异常。

多字段统一设置必填属于有限逐字段例外：用户明确要求至少两个已有字段统一设置 `required` 时，可跳过本地组件不支持、节点锁定或宿主本轮未授权的目标，并在 `summary` 与 `diagnostics` 中逐项列明原因。其他满足条件的属性仍须完整编译；此例外不绕过授权或编辑锁，也不适用于单字段、其他属性或全局协议／动作版本／快照／目录错误。

逐组件生成与澄清的内部 IR 中，`proposal.needs_clarification` 可与当前组配置片段并存；`proposal.unsupported` 必须单独返回，且仅表示整个当前工作项无法执行；`proposal.no_change` 仅用于无变更工作项并单独返回。已在规划阶段拆出的独立未支持项由 Python 单独汇总，模型不能在组件片段中重复输出拒绝状态。若新增字段的生成回答仍将 `proposal.unsupported` 与 `form.field.define` 混合，Agent 将按该字段整体未生成处理，并继续其他独立字段；仅当没有续改草稿、没有字段引用依赖且用户未要求全字段同时成立时适用。附件来源仅在材料已确认可用且范围明确时允许隔离单个组件失败；文档／图片按既有 `partial` 规则处理已核验字段并提示可能遗漏，XLSX／JSON不完整及任一来源范围歧义仍整批阻断。被跳过字段之前生成的片段一并丢弃，最终摘要和诊断保留具体字段、拒绝原因及诊断码。草稿续改、`require_all_components=true`、已有节点操作及其他结构错误仍按整批拒绝处理，不能静默删除字段配置或动作换取 ready。

受控 IR 的结构、冻结值或授权候选不匹配统一返回 `FORM_COMPONENT_IR_STRUCTURE_INVALID`（`ir-structure.v1`），沿用前述安全路径和原因；已确定的新增工作项另带稳定 `itemId`、登记组件及可安全定位的属性键与中文属性名。不记录字段标题、模型提交的属性值或未知键。草稿续改使用同一诊断，仍不接受旧 `form.field.define` 入口，保留严格结构校验并阻止不完整提案交付。

新增字段片段遗漏当前工作组的明确配置时，Agent 最多对同一组件执行一次定向修正，并向模型提供缺失与已提供的属性键；修正仍须通过原有结构、宿主授权、属性值及整批校验。再次遗漏时返回 `FORM_COMPONENT_FRAGMENT_MISSING` 并阻止交付，不删除要求或接受部分字段。Input 的内置格式及提示按 `formatValidation` 复合语义生成，使用真实授权的 `{format, message?}` 结构。

串行阶段只接受映射类型的步骤结果；标记完成的结果必须带映射类型 `output`。缺失或空结果明确返回失败并终止当前流水线，不再通过 `.get()` 二次异常掩盖原始阶段边界，也不交付成功提案。

生成校验只针对生成时快照；用户可编辑 payload，因此宿主必须再次校验最终草稿的目标、revision、能力/动作版本、before、依赖、引用、确定性顺序、位置与最终候选。类型转换的默认值、迁移、有损决定以及删除引用完整性须由支持处理器验证，不能用 UI 投影伪造。全部成功才原子应用，以独立 Apply 幂等键防重放，形成真实撤销事务；应用只更新画布，保存另行完成。完整请求和回执边界见[三端接入说明](../../doc/ai-chat-property-edit-integration.md)。

## 端与布局模式（2026-11-27）

网络上下文仅使用 `canvas.deviceMode`（`pc` / `mobile`）与 `canvas.layoutMode`（`flow` / `grid`）；宿主将源 `deviceType` 映射到 deviceMode。未提供、null、空字符串或纯空白分别默认 pc、flow；显式非法类型或值返回 unsupported（INVALID_DEVICE_MODE / INVALID_LAYOUT_MODE），不读取旧 device，也不从 schema.grid 是否存在猜测模式。currentSchema.layoutMode 明确声明时必须有效并与规范画布布局一致，否则 LAYOUT_MODE_CONFLICT；canvas 未提供布局时仍默认 flow。

Agent 字段与原始动作当前仅支持单层 Flow，Grid 明确返回 LAYOUT_RESTRICTED。Flow 新增仍需真实组件目录及独立 create 授权；缺少 devices/layouts 不扩充原有能力，显式范围（包括空列表或错误类型）必须符合当前模式。组件根层范围与 create 范围取交集；create.writableProps 独立于既有节点属性目录，显式空列表不得回退。组件 properties 中已核验的 PC Flow 语义范围不授予或限制另一套 create.props 能力；create 自身 properties 如有范围也需校验。

语义属性修改、查询、复制和撤销仍仅支持 PC Flow（其他端返回 DEVICE_RESTRICTED），目录不能扩大处理器实现范围。查询与复制来源同样检查组件/属性 devices/layouts。节点策略、保存锁、复合处理器及动作版本继续独立生效。模型上下文过滤不适用的组件、create 和属性候选，编译器再次硬校验；用户编辑后的草稿仍由宿主按实际模式重新验证，不能复用生成授权。范围缺失或不支持的需求不得静默省略后交付部分 ready。
