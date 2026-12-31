# 单一动作草稿：Agent、ai-chat 与设计器宿主接入

## 2026-12-22 新建确认卡冗余信息修复

用户提供的姓名／年龄两字段 SSE 中，实际新增 props 只有 label/name；“姓名：3项配置／年龄：3项配置”来自 ai-chat 将两项 props 与派生字段位置都计入摘要，底部等待提示来自确认模型预置 message，并非流数据附加的两块内容。

- Agent：新增的 display.properties 只为表格以外的已登记配置提供描述，不重复 label/required/options 或内部 name；不删除、改写 payload.props、target、summary、诊断或授权。
- ai-chat（用户后续明确，覆盖中间修复）：按 `shared.form-create-confirm` 类型直接移除逐新增字段配置摘要区与按钮下普通状态／成功段落，空表、append、各阶段及放大预览一致；不因真实额外配置、位置或宿主 message 恢复，不改短或挪到字段行内，也不改组件前正文。字段表格、编辑、勾选、按钮和顶部真实状态保留；顶部状态带 `role=status`，只有真实回执才显示已应用，不代表已保存。创建配置错误以带字段身份的独立 `role=alert` 展示并继续阻断，失败／冲突／未知结果及缺宿主警告不隐藏。完整 props／target、内部差异／回执与校验不删减，混合提案的已有修改和容器主差异表保留。用户后续核对并批准 `shared.form-change-confirm` 同样删除逐新增字段摘要和底部普通文案，全部变更类型／阶段一致，共享预览投影不回归；变更卡原无放大入口、本次不新增。两卡顶部统一 `role=status`，保留已有修改／移动和容器主差异表、编辑／勾选、按钮及独立错误。此决定覆盖先前保留变更卡两区域的边界，独立纯移动输出、唯一载荷和内部回执不改。
- 无新增动作、展示开关或宿主协议。更新 Agent 和 ai-chat 源码不代表已重新发布插件、安装消费包或部署；实际平台与宿主应用须另行验收。

## 字段位置移动接入与验收

本轮按用户确认落地：**已有字段完整纯移动直接执行；涉及新增或其他修改仍点击应用；“表单最后”是整个画布所有组件之后**。沿用唯一actions及原Apply，没有第二套执行清单、平台事件或自动保存。

### 单字段相对移动与失败展示

- 以“将客户姓名移动到评分后面”为例：已有字段单项纯移动已明确源节点、锚点 ID 和前后关系时，Agent 直接用规划中的源和位置构造移动片段，不再让模型重写节点身份。仍走原片段、授权和完整候选校验；位置已满足则无动作，锚点不存在先澄清，不自行改用其他字段。未应用草稿续改、多项或混合变更不套用该路径。
- 本次事件流在 `form_work_process` 中止后没有新正文增量或提案完成事件。ai-chat 收到表单提案步骤 `pipeline.step.aborted` 且 `abort_run=true` 时，立即将对应步骤和“确认方案”标为失败，固定耗时、取消排队的逐字播放，静态保留已收到的内容。后续诊断、Run 失败和归档不重启播放，失败不触发 Apply。不能仅凭一般 `pipeline.failed` 判定父 Run 失败。
- 本地回放使用原事件中的规划和模拟画布，不代表真实画布已移动。Agent 插件与 ai-chat 消费包须分别更新后再联调。

### 应用与回执

- Agent复用 `form.move_component`，payload固定真实 `nodeId` 与 `target`：末尾为 `{kind:"root"}`，前后为 `{kind:"relative",anchorNodeId,position:"before"|"after"}`。动态canMove显式授权，PC Flow顶层普通字段，不因保存／入库限制只改顺序；不删除重建。源或锚点歧义原生澄清，源缺失须确认准备新增后补齐。新增直接一条add到目标位置，未应用草稿明确改位置时续改原add.target，身份、类型和其余配置保持。
- 设计器用同一个移动资格函数投影 `nodePolicies.canMove` 并在Apply最终复验。仅PC Flow提供本地 `formDraftCapabilities.autoApplyMoves=true`；该开关不是Agent静态授权，不写入网络profile。本轮正式四模式profile已导出同步，动态canMove每轮从真实节点提供。
- ai-chat只在**当前实时invocation完整返回成功**后自动提交整份纯move，不能在message.completed的瞬时成功状态触发。要求唯一完整提案、真实唯一源／锚点、diagnostics为空、全动作默认选中且未取消选择、无baseProposalId，并满足本地开关；失败、未终结、旧Run、历史／刷新、重复事件、同轮多份提案、pending续改、混合或新增均不自动。共享提案模型防止多renderer挂载重复Apply；宿主仍有独立幂等兜底。
- 2026-12-21 展示分流修复：自动移动不再挂载 `shared.form-change-confirm`，包括流式提案阶段不闪现卡片；调用原Apply后直接订阅会话模型，以正文显示正在移动、真实成功总结、无需移动或失败原因，不展示差异表及应用按钮。新增与不符合自动移动门禁的提案仍使用原确认卡；新增点击前不创建，点击成功才落在目标位置。Agent的presentation与唯一actions、宿主事务及保存语义不变，需更新ai-chat产物才生效。
- 宿主复验固定target/revision、动作／节点权限、引用、依赖、合法位置及整批候选，副本执行后一次提交，保持全部节点身份／props／绑定。纯移动最终无变化返回rejected、code=NO_CHANGE，不写事务；ai-chat中性提示位置已满足，不伪装applied。新增卡片在点击前说明尚未创建，点击成功后才总结真实创建及位置；保存与一步撤销独立。
- **自动移动的最终回复**：Agent 按整批候选生成预期位置摘要；ai-chat 收到真实 `applied` 后，从宿主 `actualChanges` 中 `operation="set"` 且 `path=["fields"]` 的根列表提取最终节点顺序与标题。按身份匹配，去向相同且连续的合并，不同去向分别说明；原相对关系失效时改用最终位置。不按动作顺序猜测；旧宿主未返回最终顺序时，多字段成功仅显示 `已调整字段位置。` 不把完整 Schema 写入聊天正文。最终结果取代同条消息中的方案和预应用正文，不在结果后拼接宿主保存提醒或重复句号。

2026-12-21 整条消息回归：ai-chat 公开入口与桥接 42 项通过，覆盖不同去向、锚点后移、相同下标及失败分流。全量 form 10 项、chat 1 项失败均在隔离 HEAD 复现。设计器本地 `executes live` 3 项通过（真实 Python 编译器、已构建 ai-chat、设计器 Store，模拟平台 SSE）。注入冗余的等待确认正文后，校验整个 `.conversation-message.assistant-message`，单移仅为 `已将“姓名”移动到表单最后。`，同锚点多移仅为 `已将“电话”、“姓名”依次移动到“部门”之后。`，与实际 Store 顺序一致。两例无确认卡，保存快照不变、一步撤销；新增仍需点击。另核实本地 5556 返回的设计器模块实际导入同级 `ai-chat/dist/lib/index.js` 且包含回执处理逻辑；这不等于已打开的页面已刷新或线上已部署。

2026-12-21 展示分流验证：ai-chat公开会话／桥接／字段位置40项通过，含流式不挂载、异步执行状态、宿主message、NO_CHANGE、冲突与不明回执、未满足门禁和新增手动提交；`typecheck`、`typecheck:form`、`build:all`及改动文件格式检查通过。真实Python编译器→已构建本地SDK→宿主Store的move/add两例通过，断言移动全过程无确认卡、新增点击前不落地且点击后位置正确、savedSchema不变及一步undo。附带确认卡测试共54项中53项通过，既有“修改配置数”中文括号断言在隔离HEAD副本同样失败；全仓`format:check`仅2个未修改文件告警。本地验证未发包、未部署，不证明在线Run已更新。

本轮原移动接入的本地验证（不是线上平台验收）：

| 层次 | 证据 |
| --- | --- |
| Agent | 最终全量1206项通过（含上传包11项），完整组件工作流159项通过；真实profile编译及注册工作流覆盖末尾／前后、入库字段、权限／模式拒绝、重名／缺失源与锚点、纯移动无变化、混合改名及不可遗漏要求、新增目标及pending新增重定位；编译不改快照 |
| 设计器 | 6个核心文件120项通过，含controller移动、原子／幂等、一步撤销、能力及正式导出一致性 |
| ai-chat | 公开FormChatSession/live、bridge、draft聚焦36项与位置／新增3项通过；额外live安全15项通过。typecheck:form、typecheck、build:all通过 |
| 三端接线 | 真实当前getContext→Agent生产Python编译器→本地SDK公开ChatSession（模拟SSE）→controller/Store，移动成功后直接落地并真实总结，新增点击前不变、点击后位于物理末尾，各一步undo还原，savedSchema不变；2项通过 |
| 宿主类型／构建 | 使用已构建本地SDK dist及临时类型paths映射，designer tsc --noEmit与tsc build通过；未改依赖声明 |
| 基线／未验收 | ai-chat完整test:form为203/213，其10项失败已在git archive HEAD逐项复现；format:check仅未修改的component-list-test.json失败。真实模型、在线Run、浏览器操作、发包和部署未验收 |

本地联调使用 `AI_CHAT_LOCAL=true AI_CHAT_LOCAL_PATH=/Users/mac1/company/project/drive-flow-openspec-coding/frontend/ai-chat`，消费该工程稳定dist；未修改发布依赖、未发包。设计器持久化集成测试复用仓库既有 `helpers/property-agent.ts`，通过 `FORM_DESIGNER_AGENT_PATH` 指向本轮Agent源码，直接调用生产编译器生成提案，不依赖会话脚本。可复现命令为 `FORM_DESIGNER_AGENT_PATH=/Users/mac1/company/ai底座/specialized-agent-package AI_CHAT_LOCAL=true AI_CHAT_LOCAL_PATH=/Users/mac1/company/project/drive-flow-openspec-coding/frontend/ai-chat pnpm --filter @ai-form/designer test tests/ai/form-proposal.integration.test.tsx -t 'executes live'`，新增同锚点多移回归后覆盖上述 3 项。正式发布时必须分别构建并安装匹配的Agent、ai-chat和设计器，不能用本地link结果宣称已部署。

## 2026-12-15 业务澄清触发修复

Agent内部规划强制声明是否需要业务澄清，并校验问题与判断一致；含unsupported工作项仍先完成已结构化的业务问题。组件及续改片段的拒绝／无变更状态若带question，则转为原生澄清并按原题询问，不被属性补值问题替换；回答后原Run继续，保留原始要求、草稿基准及真实能力校验。纯能力缺失且没有业务歧义仍直接拒绝。同名澄清、转换确认和最终应用确认相互独立，未新增宿主或ai-chat接口。平台外层计划文字不等同等待事件；本地模拟回归不能证明真实模型识别、interrupt.waiting装配、客户端渲染或部署已验收。既有1.3.17 ZIP未包含本次后续源码修改。

## 2026-12-14 未应用提案续改与验收

Agent 1.3.11新增显式pending基准，不改变平台接口。每轮仍用相同主体和conversation_id发起invoke，并传真实完整最新context；`proposalDraft`可选，值为用户当前编辑后、选定的完整ready提案，含唯一actions及原snapshotFingerprint。Agent不从聊天摘要恢复缺失动作。应用成功才更新`proposalId`/`proposal_id`及executionResult；生成、编辑和勾选不更新应用标记。两个非空标记不一致时Agent拒绝。

2026-12-15 Agent内部续改修复：新增字段建议仅修改标题等局部配置时，由Python将模型给出的局部payload合并到原动作，保留数据库字段名称及未改配置，再整批复验；身份和类型不可借此改写；本轮字段移动接入允许用户明确续改未应用新增字段的target，仍受整批位置校验并等待点击应用。最终仍交付完整actions，消费端仍回传完整proposalDraft，不改ai-chat回调、宿主上下文和Apply协议；该修复的本地回归不能证明真实平台已更新。

2026-12-18 Agent追加命名修复：未应用方案中继续新增字段时，原始新增IR未提交`props.name`由Python按既有规则生成，避开真实画布、保留草稿及本批显式名称，不重新命名旧字段或修补无效旧草稿。注册流水线Mock覆盖混合类型问卷10题→追加单行备注11题→再追加评分12题，始终不应用且每轮完整保留前序动作。宿主仍在每轮回传选定最新完整草稿并消费`baseProposalId`，不新增前端接口；真实模型、Release及在线三轮链路尚未验收。

2026-12-21 Agent追加覆盖修复：模型只返回“已追加备注、共9项”的摘要而缺少实际新增动作时，不能重新交付旧8项草稿；按本轮新增工作项核对数量、标题、类型和明确名称，保存缺口并定向修正一次，仍缺失则失败且保留旧草稿。仅追加不得更改、移除原建议；整批汇总再次核对。纯新增草稿的追加摘要与确认卡都依据最终完整 `actions`，不会因模型自报数量而增项。Mock覆盖请假申请单8→9→10字段、原勾选状态保留及最终事件载荷一致。此修复不改前端协议，不证明截图中“已应用”状态的成因或已修复；消费端仍须依据新 `proposalId/baseProposalId` 展示新完整草稿，仅以真实Apply回执标记应用，平台正文装配与部署另验收。

2026-12-22 Agent续改标识修复：未应用草稿同轮增删时，本轮新增的clientRef不能复用旧草稿节点身份；Python仅为无其他引用的冲突新标识稳定分配新值，避开完整原草稿（含移除／未勾选项）、真实画布和本批显式标识。原动作身份与配置不变，有歧义引用仍拒绝，不绕过最终候选校验。注册链Mock复现客户反馈表五字段→去掉评论并新增三选项回访下拉→五字段待确认，画布不变；命名、位置、旧勾选及baseProposalId保持。不新增ai-chat或宿主接口，仍回传最新完整草稿并复验最终actions。日志中abort_run=true和run.failed表示本次失败；通用“其余任务将继续执行”不是部分成功证据，本仓库未修改平台提示。旧ZIP与线上插件未自动更新，发布和新Run另验收。

2026-12-23 Agent通用续改入口修复：全部组件的本轮新增统一使用带明确target的 `form.add_component`，注册菜单与整批续改编译不接纳 `form.field.define`；首次生成不变，移除旧建议仍按actionId，名称、身份分配及原草稿保留复用既有机制。结构失败可带 `FORM_COMPONENT_IR_STRUCTURE_INVALID` 的source、能力、planItemIndex、安全路径、原因及固定缺项，不含业务原值；不放宽授权、引用或最终整批复验。该变化仅在Agent内部IR，不新增ai-chat或宿主接口；新完整提案仍按baseProposalId关联旧草稿，失败不清除原卡。不同类型、多项新增／移除和根级／真实锚点定位均使用同一机制，不按客户反馈案例写特例。旧ZIP、线上模型和部署须另行验收。

2026-12-23 Agent失败传播修复：串行handler先判断失败状态，再读取阶段输出。Native失败且output为null时保留原错误码、摘要、诊断及当前handler的中止语义，不再触发NoneType次生异常；成功但输出不是有效检查点对象明确中止，不交付旧方案充当新结果，原pending草稿及真实画布不变。真实注册链Mock覆盖生成五字段后不应用并仅追加回访下拉到六字段、同轮增删、SDK字典／对象空失败及实际compiler拒绝后重修仍失败；线上底层Native原始失败原因此前被掩盖，需匹配新包的新Run验收，源码修复不表示已发布。

同一子编排的pipeline.step.failed和pipeline.failed可能携不同事件ID，仅按事件ID去重不足；消费端须关联同Run与同pipeline的失败展示，保留不同步骤／不同Run独立错误和真实诊断，不删除平台事件，也不凭父run.completed推断子编排、提案或画布变更成功。两条通用“局部执行失败，其余任务继续执行”提示不是两次执行或局部字段成功。

本轮用户授权的指定ai-chat当前checkout已单独修复：`src/runtime/runDiagnostics.ts`按同Run、同pipeline及相同公开message/code/reason/requestId/httpStatus，对步骤／子编排失败一对一关联，保留步骤为主卡和完整关联诊断；不同步骤、不同Run／pipeline、不同诊断及缺少关联标识不猜测合并。历史保存与回放先按原事件身份合并，再执行同规则，复制日志保留两层事件ID和诊断。`RunErrorCard.tsx`与复制文案改为“局部执行失败，请核对本次结果”，不承诺后续任务仍执行。消费端runtime/chat测试412项及typecheck通过，本轮6文件格式与diff检查通过；全仓format仅报告未改动package.json的既有格式问题。实际用户日志912个本Run事件只读回放到`createHistoryPresentation`得到1张诊断卡、1个关联事件，plan保持failed而父Run为succeeded，未冒充提案完成。尚未连接真实后端或可视浏览器验收，也未发包／部署；该消费端证据独立于Agent空输出修复。

Agent上下文补充：纯提案讨论在同一注册流水线读取完整、含当前编辑／勾选状态的草稿，只交付不含actions或baseProposalId的no_change说明；消费端应保留原确认卡。只有明确移除全部建议产生的关联no_change才清除匹配旧卡。Agent模型视图内部区分pending、applied、absent及带诊断的unavailable，过滤已应用残留或不完整草稿，不改写宿主快照。成功Apply后的下一轮即使误带匹配的旧草稿，模型也只据最新真实画布处理已应用表单；宿主仍须发送成功标记、真实回执和新快照。失败／取消不能更新成功标记。

`include_conversation_context=True` 已在需要承接对话的各次模型调用开启，只读取平台已装配历史，不代替本轮context、完整草稿或最新画布，也不控制最终正文模型的上下文。继续使用同一conversation_id并在发送前获取完整最新context；无需为本次Agent改动新增平台接口或宿主字段。当前新增证据仅为模型门面模拟下的Agent注册流水线回归，真实模型历史、在线Apply和刷新恢复仍按下表分别验收。

指定本地 ai-chat 与设计器宿主源码已接入下列链路，验收范围见下表；源码和本地构建通过不代表已经发包或部署：

1. 保存该提案生成时的指纹和当前可编辑草稿。续改时同步同一完整草稿，保留全部actions，以display.selectedByDefault反映勾选；全不选也不丢失原动作、before和依赖。不能只传proposal_id或初次生成、尚未包含用户编辑的旧载荷。本轮要操作哪个历史版本须可确定；切换版本时提供对应完整提案，不将多个版本拼接为已应用Schema。
2. 当前草稿指纹绑定生成时真实完整快照。未应用且画布未变可继续；画布含未保存内容、revision或授权变化时阻断旧基准，基于新快照重新生成，不删锁、不自行计算或替换指纹。
3. 新提案通过baseProposalId关联旧卡片；按proposalId去重展示新完整草稿，旧卡不可应用。移除全部建议返回带baseProposalId的no_change，消费端停用对应旧卡并仅清除匹配草稿；普通no_change不清其他草稿。Agent输出元数据由消费端显式处理。
4. Apply成功清除相应pending基准，携真实回执、已应用动作及新revision/节点映射更新上下文。失败或取消不得写成功标记；部分选择按既有依赖与位置规则复验。Apply幂等、撤销及保存仍独立。
5. 原Run等待问题澄清时按interrupt.waiting的run_id/interrupt_id/actions走resolve；已完成提案后的新问题才新建同会话Run。已答澄清的历史展示不等同于模型可恢复的业务状态。

ai-chat 公开 `ChatSessionProps.onFormProposalDraftChange?: (event: FormProposalDraftEvent) => void`。事件为 `{conversationId,runId,proposal:ActionProposal}`，或 `{conversationId,runId,proposal:null,baseProposalId}`；主入口和 `/form` 导出该类型。仅当前实时会话的成功Run发出完整ready草稿或明确关联的清除通知；编辑与勾选变更去重发送，旧Run、历史回放和重复渲染不覆盖当前草稿。Apply仍沿用原有提案与真实回执通道。

`getContext?: (conversationId?: string) => AgentRequestContext` 在发送前接收实际目标会话，尚无会话ID时传undefined，兼容原零参数回调。宿主按会话保存草稿、按controller生命周期隔离表单目标，每轮从Store获取最新真实全量快照。成功回执原样放入executionResult，保留真实appliedActionIds、revision及已有节点映射；不另造已应用动作清单。撤销回传真实undone回执，幂等重放不回退最新成功标记。当前草稿仅保存在会话内存，**刷新恢复尚未实现**。

验收按以下层次记录，不能合并为“全部完成”：

| 层次 | 操作与预期 | 当前证据 |
| --- | --- | --- |
| Agent编译 | 空白和已有画布生成报销类型/备注提案，不应用；续问改标题为类型并必填，返回完整两动作，画布不变，mode保持 | 包含在1.3.11全量991项通过结果中；正式ZIP完成源码、CRC及相对导入校验 |
| Agent生产handler | 真实form_context.v2进入需求分析和方案生成；两个模型调用均请求会话上下文，分析收到应用标记和完整草稿；回调空context不污染冻结基准 | 模拟Native Capability回调的生产handler回归，不是真实模型调用 |
| 属性/多轮 | pending属性续改保留其他动作与真实before；卡片编辑保留；三轮基准关联；删除建议不删除画布节点 | 自动化回归 |
| 拒绝分支 | 缺完整提案/指纹、同revision未保存修改、revision变化、已应用标记、依赖缺失、伪造before、核心字段缺口 | 自动化回归，不得有可应用动作 |
| 平台历史 | 同conversation实际调用两轮，检查选中历史版本的完整产物是否可读及模型实际输入；不能只凭include_conversation_context=true判通过 | 待真实平台验证 |
| ai-chat草稿 | 编辑、勾选/全取消、指纹/before/依赖保留、失败保留、旧卡不可应用、会话/Run隔离、关联清除和去重 | 新增聚焦测试5/5通过；真实Agent编译的initial/revised/cleared三份产物识别通过 |
| 宿主状态 | 完整草稿透传、真实快照、精确清除、会话/目标隔离、真实Apply与撤销回执 | property-host.integration与AgentChatPanel测试20/20通过 |
| SDK三轮链路 | 首轮不应用→同conversation续改→真实宿主Apply→下轮仅发送成功proposalId、回执和新画布，不再发送pending | 真实ChatSession SDK与模拟SSE集成，选定5项通过；28项未选择，不是真实平台服务 |
| 类型与构建 | ai-chat公共类型、主包JS/d.ts及宿主消费一致 | ai-chat两项typecheck、build与build:all通过；designer及designer-app typecheck、designer build通过 |
| 浏览器/部署/刷新 | 真实模型两轮续问、在线Apply、浏览器交互、发布部署、刷新后恢复 | 真实服务与浏览器未验收；未发包或部署；刷新草稿恢复未实现 |

可复现命令：

- Agent：`python3 -B package_agent.py`。
- ai-chat：`node --import ./tests/register.mjs --test tests/form/proposal-draft-notification.test.mjs`；`pnpm typecheck:form`；`pnpm typecheck`；`pnpm build:all`。
- 设计器：`pnpm --filter @ai-form/designer exec vitest run tests/ai/property-host.integration.test.tsx tests/ai/AgentChatPanel.test.tsx`；`pnpm --filter @ai-form/designer exec vitest run tests/ai/form-proposal.integration.test.tsx -t 'continues an unapplied live proposal|applies a streamed property proposal with missing optional identities|shows the real host .* error only after applying|serializes a fresh authoritative context'`；`pnpm --filter @ai-form/designer typecheck`；`pnpm --filter @ai-form/designer-app typecheck`；`pnpm --filter @ai-form/designer build`。

已知基线问题独立保留，不能声称前端全量绿灯：ai-chat `pnpm format:check`仍因未修改的`src/assistants/form/component-list-test.json`失败，改动文件格式检查通过；Node18加载既有UI测试时存在依赖ESM/CJS错误，Node26执行相关三文件为25/27，两项既有断言分别与HEAD中的括号文字及示例身份不符。宿主扩大选跑时，既有new-form用例的Flow动作版本和Grid选项编码断言与当前实现不一致，未修改无关业务。中途ai-chat缺失导入的构建产物已修复并重新build:all，宿主最终SDK集成使用的是修复后的稳定产物。三仓均未提交、推送或切分支。

真实接口参考仅说明context自由透传和conversation_id串联会话，没有承诺完整提案JSON必然进入模型历史。本路径通过显式完整草稿降低该依赖；后续要自动从历史产物补读时，必须以真实已公开且获授权的接口接入。请求体仍受现有网关体积限制，不能靠裁剪真实画布或pending动作规避。

契约更新：2026-11-24；Agent 目标包版本：1.2.19。

**Agent 与 ai-chat 使用单一 actions 草稿；ai-chat 支持真实 context 中的 formDraftCapabilities、属性 bridge.apply({proposal, applyRequestId}) 和 appliedActionIds 回执，不需要 register。2026-11-23 属性回执修复已将用户指定的本地设计器接入这一契约：仅 PC Flow 已支持的属性处理器，应用时复验最终草稿并原子提交；不表示已部署，也不开放未实现的查询卡、撤销卡、规则、联动或复制。** 下列清单是完整接入和验收要求，未勾选项不表示某项目最新代码一定未实现，亦不构成部署证明。

最终 output 只有 `{form_proposal: proposal}`。修改提案的顶层 actions 是唯一业务草稿，普通确认 presentation 只有 kind/title；用户编辑并勾选后提交 `{proposal: 最终提案}`。protocol、动作名称和共同草稿形状保持不变；contractVersion 按当前场景确定，不提供旧输出格式兼容、双格式解析或迁移。12-03 新增语义配置单独协商动作版本以防旧宿主误应用，不是 FormSchema 版本门禁；schemaVersion 是可选画布元数据。

实际输入见 [property-context.example.json](./property-context.example.json)，支持范围见 [Agent README](../specialized-agent-package/README.md)，业务规则见[动作规范](../specialized-agent-package/specs/actions.md)、[属性规则](../specialized-agent-package/specs/properties.md)和[组件目录](../specialized-agent-package/specs/components/README.md)。[属性清单](./component-property-inventory.md)保留宿主源码核验依据和待办，实施时须结合最新源码复核。

组件目录缺失、空可写属性、未知属性或处理器缺失必须明确拒绝，summary/diagnostics 说明原因，不交付部分动作。例如未声明禁用语义时说明“姓名可使用 Input，但暂时还不支持禁用”，不得猜 disabled/readOnly 或用权限配置替代，也不能忽略用户要求后返回 ready。真实模型的语义识别与平台事件透传仍需验收。

## 2026-12-10 逐组件生成检查点接入

历史Agent 1.3.0使用稳定骨架与预注册的逐组件／属性依赖组步骤，且每批最多20个组件；该限制和预留步骤已由Agent 1.4.0静态按需串行工作流替代，当前版本按完整用户需求工作，不设组件数量上限。内部生成与澄清结果均为 `internal`，不含可应用的 `form_proposal`，不触发逐项 Apply；全部完成后由现有编译器整批生成唯一最终确认草稿。内部旧数据不兼容，最终动作、确认组件和 Apply 通道不变。新内部暂停／续跑入口及首版未完全迁入的跨需求交互见[包说明](../specialized-agent-package/README.md#140-静态按需串行工作队列当前实现)；其存在不表示消费端已提供暂停恢复按钮或跨需求工作图。

平台线上将步骤状态折叠为 `status.update`，以 `payload.source_event_type=pipeline.step.started/resumed/completed/failed` 区分；原始历史事件可直接使用对应事件名。真实已留流样例中的 `payload.pipeline_key` 与 `payload.step_key` 共同定位步骤，`title/step_title/status_title` 与 `summary` 提供展示文案。仅 `pipeline_key=form_proposal_generation` 的步骤进入此流程进展；计划映射、模型输出、日志和 `pipeline.step.output.completed` 不作为执行完成。预注册但本轮无需处理的槽位不能标成新增组件数量，也不把流水线完成冒充用户已经确认或宿主已经应用。

最终步骤仍为 `form.proposal.generate`，唯一 `form.proposal.completed` 与最终 `{form_proposal:proposal}` 仍走现有确认卡。ai-chat 对同一 actions 编辑、勾选后提交 `{proposal}` 或 bridge 的 `{proposal,applyRequestId}`；宿主独立复验最新 revision、before、能力、依赖、引用和最终候选，再一次提交和一步撤销，不自动保存。

指定设计器本轮核对无需业务修改：最新请求仍经 `form_context.v2` 携完整画布；中间步骤没有最终提案入口，prepare/preview 不写 Store。其5个聚焦文件129测试、类型检查与设计器构建通过。ai-chat 已接入真实步骤状态及公开状态块的历史恢复，runtime216项、5组定向124项及类型检查通过，10个改动文件格式检查通过；全仓格式检查仍有未修改的 `component-list-test.json` 既有失败。本地组件调试页“确认方案 → 预览逐组件执行”可使用模拟平台事件演示，仅最后一张确认卡且未连宿主时禁用 Apply。源码／事件夹具回归不代表平台模型、检查点持久化与线上三端已经验收或部署；试用时需上传激活匹配 Agent 包并加载更新聊天构建。

## 2026-12-30 级联静态树重配与默认值原子清空

- Agent与指定设计器通过真实导出的 `structured-options.v2`、`storageKeys=["options","defaultValue"]`、`clearsDefaultOnOptionsChange=true` 协商。set直接提交最终树，空树即清空；可编辑树实际变化总在同一动作清默认值null，同树不清。默认值clear也要真实权限／显式锁／公式检查；入库破坏旧路径或叶子身份、受影响引用及两键快照外的历史customOption来源拒绝，不迁移记录。详见[级联规则](../specialized-agent-package/specs/components/cascader.md#静态数据源重配2026-12-30)。
- before沿现有多键raw惯例：`{exists:true,value:{options?:原值,defaultValue?:原值}}`，各键仅真实存在时出现；均不存在则exists=false。宿主必须同时核对原始树和默认值，缺失/null/空数组不可互换。最终候选重新检查引用／默认值／双属性权限，通过才原子Apply；一步Undo恢复原树和原默认存在性，保存独立。
- ai-chat通用 `tree-options` 解析复合before.options；`tree-default`旧路径也使用同节点同组件的冻结树或复合before.options，变更后仍使用本批唯一options payload。字段快照缺失／不合法时不被其他字段或新树冒充。沿原三列表格和已有effects区说明默认值将清空，不新增卡片、样式、逐新增摘要或底部普通状态文案，不拆勾选，不改唯一actions或Apply请求。
- 三端源码已分别接入。真实Agent生产profile输出已用于ai-chat投影／唯一动作原样提交及宿主preview／Apply／幂等／Undo／before过期校验；平台自然语言模型和部署仍需实际验收。设计器当前已安装的 `@react/ai-chat 0.1.40` 不支持复合before，必须后续加载修复后的聊天产物；本轮不发布、不升级依赖，不将本地build等同安装或部署。

## 2026-12-08 级联选择中文差异展示

Agent 将 CascaderSelect 隐藏配置 changeOnSelect 的展示名与真实宿主语义目录统一为“允许选择中间节点”，为 options/defaultValue 分别提供通用 `tree-options`／`tree-default` 格式，不在 ai-chat 建组件翻译字典。数据源按真实 label 显示完整叶子路径、顺序与禁用标记，默认值逐级匹配真实类型的业务 value，显示中文标签路径；不展示 code 等内部元数据，也不擅自翻译已有英文标签。变更前使用同节点同组件的冻结树，无快照才使用 options 动作 before；变更后使用同批唯一 options 动作最终树，随当前草稿重新投影。缺真实树、歧义、禁用、不完整路径或非法结构整体原值回退。

沿用原三列表格样式及勾选单位，展示元数据不携带目标树或新旧摘要副本；业务 value、类型、before、依赖、唯一 actions 和 Apply 提交保持原样。Agent 与 ai-chat 需要分别构建加载更新产物，历史提案不自动补描述；无需改变宿主执行定义、能力指纹或应用协议，本地验证不代表部署。

## 2026-12-08 未改画布仍报属性状态变化

指定设计器的真实请求／提案回放确认：下拉复选已开启 `maxCountEnable=true`、尚未填写 `maxTagCount` 时，内存语义快照曾生成 `{count: undefined}`；请求 JSON 删除此键，Agent 按真实 `resolvedProperties.stored` 回传 `{}`，宿主 Apply 却用内存快照严格比对，误报 `BEFORE_MISMATCH`（“生成时属性状态与当前状态不同，或属性继承状态已变化”）。ai-chat 没有改写 before，用户无需操作画布即可触发。

设计器 `property-engine.ts` 现仅在值实际存在时生成 `selectionLimit.count` 与 `numericRange.min/max.value`，使读取快照在内存和网络一致；不补默认、不把空对象解释为关闭，不清洗原画布或放宽比较器。显式 null／0／false／空串仍保留，非法新值、伪造 before、真实 revision／继承变化继续拒绝。已有不完整状态可以通过合法 set/clear/reset 修正，仍整批原子应用、幂等、一步撤销且不自动保存。

真实原始24动作在旧引擎回放失败、修复后全部应用并撤销通过；持久回归使用去业务化最小场景、JSON 严格相等断言、24项批次及实际 `shared.form-change-confirm` 点击链路。此次仅需更新设计器前端，不需要修改 ai-chat、Agent 编译器、能力profile或重新打 Agent 包；本地验证不代表已部署，重新加载设计器并用最新画布发起请求后复验。

## 2026-12-08 最多选择数三行展示

下拉复选 `selectionLimit` 的执行值仍为 `{count,message?}`，开启隐含在有效对象中；关闭由 clear/reset 的 null 语义表达，不向 payload 添加 enabled 或复制出三个动作。Agent 的同源 `display.property.valueFormat={kind:"selection-limit",labels:{enabledField:"是否开启",count:"最多选择数量",message:"提示内容",enabled:"开启",disabled:"关闭"}}` 只提供有界展示文案。ai-chat 根据描述在现有三列差异表输出三行，不修改样式，不建立组件属性翻译字典。

三行对应原 actionId、一个勾选单位及同一份 actions 草稿；编辑后从唯一 payload 重新投影，Apply 仍提交原始动作、before 和依赖。有效对象表示开启，null 表示关闭且数量／提示未设置；原状态不存在保持未设置，缺失提示与空字符串分别展示。非法空对象、非法或未知字段整体回退原值，不推断为关闭；未知／缺失描述仍走通用回退。clear/reset 可显示关闭及清理后的结果，但 payload 不附加 value；unset 没有因此获得授权。

指定设计器的 `selection-limit.v1` 已原子写入 maxCountEnable/maxTagCount/maxCountMessage；本次不修改设计器、静态能力profile／指纹或任何执行协议。Agent 与 ai-chat 需分别构建并加载更新产物；历史提案不自动补展示元数据，本地源码接入不代表部署或实际运行时数量校验已验收。

## 2026-12-08 表单容器根级配置

Agent 1.2.71 接入 PC Flow 的11项真实容器语义，范围及精确存储见[属性规范](../specialized-agent-package/specs/properties.md#表单容器配置1271)。设计器补简单背景、边框面板及渲染；属性与样式最终写根级 `schema.props`／`props.styles`，不改写字段局部配置或建立虚构容器节点。真实执行定义、默认值及 `formConfig` 原子授权通过正式四模式 profile 导出，只有 PC Flow 开放；不逐轮传全目录或第二份配置快照。

复用 `form.update_form_config`，payload 只含 `changes` 的一项完整语义值，含该动作的提案使用 `form_change_proposal.v1`、`form_change_actions.v3`、真实 catalogVersion 和按业务意图选择的确认卡。与字段／属性混批仍需相应独立授权。同项重复、未知属性、非法值、标题范围缺失／引用本批删除或替换节点时整批拒绝；pure config 可修改空字段的真实 Schema，不创建字段。

ai-chat 将这些动作投影到“表单容器”分组，每项独占一行，按“配置项／变更前／变更后”三列表格展示，只允许按 actionId 勾选，不提供容器值编辑控件。`display.properties` 使用已有 version=1.0 元数据，复合 `valueFormat={kind:"object",fields:[{key,label,valueType,options?,storageKey?}]}`；valueType 为 string／number／boolean／string-array。before 的 flat 样式对象按 storageKey 中文投影，缺项显示未设置；目标值按 key 投影，fieldIds 用真实字段中文名称展示，不让用户填写 JSON 或身份。元数据只用于中文差异，不承担执行校验或复制第二份变更值；容器动作按原值提交，混合批次其它动作保留各自确认规则。

原状态仅在 action.preconditions.before，单值为原始存储，前后缀为完整原对象，边距／边框为已存在样式叶子映射。用户确认提交唯一 `{proposal:最终草稿}`，宿主再次验证固定目标、revision、before、v3、真实规则、字段引用与最终候选，然后一次提交、一步撤销；保存另行处理。三端需使用匹配产物，源码、受控模型回归及宿主测试不代替真实平台模型、浏览器和部署验收。

## 2026-12-07 描述显示方式配置门禁移除

按用户决定，Agent 1.2.66 对已有字段的 descriptionDisplay 修改及新增字段同项配置，不再因表单级 props.extraType、字段保存或入库而拒绝、澄清或要求先改全局。仅在本轮宿主真实授权的组件和操作中写入平铺 text／问号 icon；显式节点只读、合法值、PC Flow已有属性范围、before／revision 和最终草稿复验保持。Agent 提示及知识说明同步去除专属拒绝；不修改已核验能力profile／指纹，不擅自修改表单级属性。查询仍报告真实局部值与有效来源，此修改不宣称宿主显示优先级、实际Apply或部署已经改变；消费端和宿主如另有独立门禁须按各自规约单独核验。

## 2026-12-07 指定设计器与 Agent 保存策略联修

复现确认：指定设计器的 `property-engine-catalog.ts` 仍将四类选项组件的 options、enableColor、relatedParentField 标为 lockAfterSave；`designer-agent-context.ts` 将保存态投影为顶层 nodePolicies 的 lockedProperties，`property-engine.ts` 又在 Apply 独立拒绝。因此前序仅更新 Agent 保存例外不足以解除宿主生成的锁，不能让模型忽略显式锁或只删请求数组。

本次从宿主目录移除上述12条组件／语义绑定的保存锁及旧限制文案，复用原有上下文生成和 Apply，不改 saved／sourceFieldId 真实状态。options 仍仅允许按真实 primaryKey 修改 label／disabled／color；身份、业务 value、顺序和未知配置保持，原始整包 options 更新仍拒绝。默认项、颜色原子联动、父关系循环及引用校验、系统节点、其他保存锁、before／revision 和一步撤销不放宽。描述显示方式的表单级 extraType 条件拒绝同时从宿主移除，修改与语义新增同源；不改全局或实际显示优先级。

真实出口生成执行集合 `sha256:dda16b65de088f158ef26acad0b45419d78677cb16b873c0c3843387a1643fd0` 和四模式 profile `sha256:2ca3c29bf578041fade270a9dc83974def90005c893bd22a400d0f0de1201419`，Agent 1.2.67 通过同步脚本生成并以 `--check` 复验，不手改指纹。旧 profile 不兼容，两端须成对更新，再读取完整最新画布和 revision 重发；不复用旧锁上下文或旧 unsupported 草稿。网络顶层 nodePolicies 的显式锁继续在 Agent 侧生效，本次不新增 props.lockedProperties/readOnlyProperties，不宣称宿主已有独立 ACL 策略源。ai-chat 的 actions 草稿和确认协议不需变更，源码联修不代表已安装或部署。

## 2026-12-03 新增组件属性与定位诊断

本轮移除新增字段配置的固定七项上限：基础信息之外由 `form.field.define.properties` 表达语义配置，冻结草稿／候选／最终编译均保留。独立 `capabilities.componentCreation` 声明 `component_creation_properties.v1`、`atomic:true` 和 `{append:"form_change_actions.v2",replace_empty_form:"1.1"}`；每组件 `create.properties` 提供 set、真实值 schema 和匹配的已实现 handler。既有节点 properties 和旧 create.writableProps 不替代新授权，基础五键不在语义对象重复。完整规则见[新增语义属性](../specialized-agent-package/specs/actions.md#新增组件语义属性2026-12-03)。

Host 的 `AgentChatPanel` 显式透传唯一 `formDraftCapabilities.componentCreation/catalogVersion` 与 `components[].creationProperties`，后者深拷贝同轮 create.properties；不从 defaultProps 猜权限。ai-chat 接受1.1／v2新信封且要求catalogVersion，从唯一 add.payload.props 保留完整中文配置投影；2026-12-22 起，两种确认卡按本文顶部约定均不再重复挂载逐新增字段配置摘要或底部普通文案，已有修改及容器主差异表保留。名称等基础编辑、跨类型切换与最终Apply逐项复验目标创建授权和schema，失败保留原草稿，不删除不兼容属性。缺新授权或无法识别的配置禁用Apply。中文条件说明不作代码执行，真实组件联动、基础意图冲突和最终候选由Host再次复验。

1.1／v2最终勾选子集仍须包含扩展语义新增。只剩基础新增或已有属性修改时，ai-chat提交前明确阻止，提示重新选择扩展新增字段或重新生成；宿主独立复验并拒绝，不自动降版本或改动原提案身份、草稿。重新勾回合法扩展新增即可继续确认。SDK已覆盖两种模式的基础新增子集、append仅属性子集及重新选择后的成功提交。

Host 在既有创建工厂与语义引擎之间加入候选构建：基础适配、语义处理、全部显式基础及语义意图比较，完成后仍走原有新建controller或append property bridge的一次Store提交、一步undo，保存独立。新版本中基础五键之外不回退raw解释；旧动作版本保持原行为。`PropertyProposalReceipt` 可选diagnostics透传 `{actionId,code,message,path}`，定位 `actions.<id>.payload.props.<key>`；错误文本同时说明字段、中文配置和原因。

Agent 真实上下文含16层树schema时，元数据展开可超过30层；仅 capabilities 的组件／属性目录允许有限96层JSON校验，真实字段、值、IR与其他context保持原30层及每容器1000项限制。此差异用于有限schema元数据，不放宽业务树和值规则。日期可选星期的旧weekdays.v1未有真实执行分支，本轮新增目录不发布，缺口保留在待办。

源码联调已完成两模式的同live Store context → 当前Python编译器 → 公共SDK确认卡 → 原controller／bridge原子应用 → 一步撤销。新建含四个扩展字段，append另含既有description修改；确认卡编辑标题后完整props交付，proposalId/requestId/target revision不重绑。把预算金额defaultValue篡改为10001时两模式均整批rejected，诊断保留add-field-002及actions.add-field-002.payload.props.defaultValue，明确提示默认数字超出范围；拒绝不改revision，随后合法草稿可应用，撤销还原原Schema，savedSchema基线不变。真实context/IR/proposal及对应执行回执分别保存在设计器会话的replace_empty_form.json、append.json和同名-execution.json中，不将它们转成固定业务样例。

Agent全量686项、SDK主回归46项及末次版本子集回归31项、设计器新增24项和真实集成两模式均通过，公共UI已验证中文摘要、编辑、取消勾选及完整配置交付。SDK定向类型检查和改动文件格式检查通过；全仓格式检查仍有685个既有失败文件。设计器全源码noEmit及真实SDK能力DTO赋值无诊断；已安装SDK缺./loading出口，源码联测和类型检查显式映射真实SDK源码，不改dist或依赖。设计器旧component-creation测试仍有一项mobile能力基线断言失败，未扩大本轮PC Flow范围。

另对真实创建目录中带默认值的520项逐项编译，424项ready、96项按授权、值约束或组合前提明确拒绝，均带字段与配置定位，无编译异常。该记录为单项默认值检查，组合配置仍按最终候选整批复验。

当前三端仅更新本地源码和必要回归。未升版、发包、替换已安装SDK／Agent或部署，线上自然语言模型仍须消费匹配产物后另行验收。

## 2026-12-03 未入库组件原子替换

三端源码在本机 `FormDesignerAgent`、`form-refactor/ts-ui-ai-form-frontend-refactor` 和 `form-refactor/ai-chat` 接入，完整载荷与边界见[替换契约](../specialized-agent-package/specs/actions.md#组件原子替换与入库硬校验2026-12-03)。没有新增平台事件、远程工具或保存接口；每轮真实 context 提供 canConvert、目录版本及 `componentConversion={contractVersion:"component_replacement.v1",atomic:true}`。2026-12-17 起，宿主和 Agent 仅依据本轮真实字段 props.sourceFieldId 判定入库：有效值为已入库，缺失或空值为未入库，非法绑定值安全拒绝；不再用保存基线或 saved/isSaved/persisted/disabledName/bindingState 判定，也不要求额外 saved=false。原始与语义存储写入共同受保护，独立权限和显式属性锁继续校验。

替换仅一条 `form.convert_component`，受控 props 保留一份目标值；ai-chat 从同一动作投影类型差异、全部属性及删除重建影响，整体勾选与确认，不自动调用 Apply。宿主 `component-conversion.ts` 复用真实工厂、创建和语义处理器，保持 root 位置、新节点身份及未入库业务 name。后续 Agent 迁移规则已扩为同名语义属性与兼容静态默认值，排除 name 和身份绑定；目标未登记的专有配置不自动迁移。字段／公式／联动引用未接入重写时拒绝。缺真实选项先业务澄清，来源与公式等暂缓配置不解除。

Agent 新增 `conversion_guidance.py`：涉及四类单／多选组件时先原生引导确认，转多行文本未定行数时问 3／4／6／稍后手动更新；其他不兼容属性逐项业务补齐，可选配置可延期。无动作的 `conversionGuidance` 保留整批冻结 IR、快照指纹及决定，暂停可恢复，不交给普通确认卡当作可执行动作；全部重编译通过才渲染原有 `shared.form-change-confirm`，仍须用户独立确认应用。消费端使用现有原生问答呈现“问题澄清”，不要求填写 JSON；延期项不在最终 props 中，effects 明确待手动更新，宿主工厂仍可能初始化自身默认值。本轮仅修改 Agent，未重新验证外部设计器／ai-chat 对新增迁移组合和问答的实际消费，不能据历史联调记录宣称已经安装或部署。

`createPropertyProposalController` 的现有 request 快照、revision、目录、最终候选、幂等及 Store 历史事务继续生效；转换节点更新 draftFieldIds 和选中态，失败不提交，应用后未保存，可整体一步撤销。保守禁止已入库／未知字段的删除与新增／转换同批，不把普通删除授权当成替换授权；独立删除仍按已有规则。跨轮正常删除不是后续自动重建授权，Agent 不能拆批规避。

离线回归使用真实 context → 当前 Python 编译器 → live bridge，验证单条替换、预览不改画布、原位置／未涉及节点保留、指定属性、实际身份、幂等和撤销；编辑后非法属性、绑定改变、引用、选项缺失及过期 revision 拒绝且不形成历史帧。真实 ai-chat 源码确认卡同时验证：点击应用前画布不变，点击后完整 props 作为单条转换动作提交，新节点按指定类型与属性生成，一步撤销恢复原 Schema。当前已安装聊天 SDK 缺 loading 类型入口，宿主类型验证使用会话临时映射到本地 loading 构建，不修改项目依赖或已安装产物。更新运行环境仍须安装／构建匹配版本，源码联调不代表线上部署或模型自然语言验收。

## 2026-12-02 基础组件新增与确认卡编辑

2026-12-02 后续基础新增已扩至36类（静态级联树除外），后续受控创建范围以[创建矩阵](../specialized-agent-package/specs/components/README.md#2026-12-02-受控创建矩阵)为准，下面保留12-01属性转换基线。Agent 的模型枚举、中文别名、原生自定义类型列表、字段编译及原始新增共用本地显式创建规则，与本轮真实 create 取交集。PersonSelect 最小新增只需标题与合法name，可选必填／占位提示；不把人员目录或范围配置当作创建前置。

宿主为聊天卡片提供 `formDraftCapabilities.components[].writableProps`，内容来自真实创建目录；已有语义属性目录与创建目录分开。卡片不得整份复制 defaultProps，否则将把 access、默认对象、内部样式等未授权键写入唯一 actions 而被最终复验拒绝。切换类型时只保留授权且适用的已填基础键；有不兼容配置必须明确阻止，不能静默丢弃。缺创建授权不能凭默认模板推断，语义属性草稿不套创建白名单。更新源码后仍需构建／安装匹配的 ai-chat 和宿主产物，不能用本地通过声明线上已支持。

已有节点的基础语义目录按37类真实面板分别接入标题、必填和占位提示，复用真实 scalar/access 处理器，未声明面板项不开放；复杂默认值、来源、树及公式等仍需对应专用处理器，接口暂缓不解除。宿主旧原始 update 仍限原七类，Agent 原始更新／转换也保留各自原范围，不能借扩展 create 绕过语义校验。语义操作仍限 PC Flow 顶层；静态级联新增、移动按钮和移动 Grid 继续拒绝。

源码联调依据：本机 `form-refactor/ts-ui-ai-form-frontend-refactor` 的 `createDesignerProposalContext` 输出实际创建目录，当前 Agent 公共编译器对36类逐个生成均为 ready，模型 enum、自定义类型候选与本地创建目录完全相同。审批人场景把真实 context 交给当前 Python 编译器，再将 raw proposal 交回同一个 live Store／bridge：previewed、applied＋unsaved、已有字段保留、PersonSelect 新增和 undo 恢复原完整 Schema 均通过；requestId、target、revision 没有手工重绑。这验证结构化编译／宿主应用链，不代表平台真实模型、网络 Run 或已安装产物已经更新。

确认卡进一步用 ai-chat 当前源码 `FormConfirmation.tsx` 与真实 UI 控件验证两条路径：直接展示 PersonSelect 后确认，以及 Input 在真实类型下拉切换为 PersonSelect 后确认；未 stub 卡片或控件，最终 payload 仅含 label/name，宿主 Store 补出人员真实模板，单步撤销还原。旧安装 SDK 缺 `@react/ai-chat/loading` 等出口时，源码联测使用显式测试路径映射，不修改 dist；这一验证不能代替更新实际安装包。

## 2026-12-04 静态能力本地化与完整最新画布

问题澄清与一次性修复同样使用此能力引用和完整画布。新建及统一变更所需的提案协议、展示组件与动作版本从 profile 恢复，再受 restrictions 收窄；不能因网络顶层未传 supportedActionVersions 而失败，也不能要求业务用户补填版本。旧版按逐轮 capabilities 三项列表排查的文字仅记录历史协议，线上以本节 v2 合同为准。

网络统一 `capabilities={contextVersion:"form_context.v2",profileRef,restrictions?}`，不再传全components、逐属性operations、handlers、命名或协议目录。包内基线来自真实设计器四模式全builtin导出，以一个profileRef同时绑定静态能力和属性执行集合；模式由canvas选择。restrictions只表达确有变化的禁用／收窄，不能扩权，未提供项继承基线；null删除路径有明确白名单，不能删除校验范围。未知引用或旧v1wire明确拒绝，详情及两份稳定导出命令见[Agent README](../specialized-agent-package/README.md#静态能力本地化与按需规则2026-12-04)。宿主内部完整目录和最终Apply复验不删，卡片本地创建候选直接从宿主能力函数读取，不能为卡片把静态列表塞回网络context。

每轮必须 `snapshotScope=full` 和完整最新currentSchema，保留全部节点、属性、选项、顺序及未保存修改；target/revision/requestId、selection、resolvedProperties、顶层nodePolicies同步保留。不是只发选中字段或已保存Schema，也不从历史对话／上轮提案推断当前内容。Agent先分析需求再读取相关本地规则，内部模型视图可投影，但编译器冻结的完整快照不裁剪。最终输出、确认、Apply、撤销及保存分离不变。

ai-chat生产本来透明透传，本轮仍只更新真实样本、测试和文档，不解析profile、不修改通用请求或确认卡。两种真实invoke入口验证同conversation两轮未保存完整快照：新增／编辑／排序字段和选项、revision、selection、resolved/nodePolicies及动态restrictions原样保留且旧轮不污染。普通JSON网关64KiB上限不变；真实全注册空白context紧凑UTF8由v1的46,779降至532字节（-98.9%），带Input由49,575降至3,380字节（-93.2%）。完整画布较大仍可能触及上限，不以删字段规避，不宣称支持任意大小表单。

本地跨端验证：ai-chat相关62/62、typecheck/build通过；设计器51项真实Python→Apply／单选框／AgentChatPanel、6项profile合同、65项context／模式／宿主提案通过，typecheck/build成功。Agent最终全量767/767通过（128.427秒），含42项真实profile及5项构建同步回归；两份真实v2样本解析完整快照不变，Input属性编译ready，四模式profile与698条执行集合均通过--check重放。临时上传ZIP102文件的源码、完整性和相对导入通过，未覆盖现有ZIP或业务样本。上一轮Agent720/720是历史基线。已确认的外部既有expanded创建断言28失败、ai-chat全form154/155的badge正则和无关JSON格式失败未扩大修改。均不是线上部署或真实模型Run验收。

## 2026-12-09 段落样式确认卡中文标签

`CustomParagraph.paragraphType` 原先直接把面板英文选项作为确认卡标签，导致 ai-chat 的变更前后显示 blue／green。现由该组件同一条 PropertyRule 的 `display_options` 提供蓝色、绿色、红色、橙色、深蓝色、灰色，`display.property.options[].value` 与 payload／before 仍为原始英文枚举。面板知识的原选项和执行定义、能力指纹保持不变，段落主题清色及颜色动作依赖继续校验。

ai-chat 沿用现有通用投影，无需新增运行时翻译或改表格；测试快照由当前 Agent 源码生成，覆盖六种值、三列渲染、依赖及原草稿提交。须加载更新 Agent 并重新生成提案，历史提案不会自动补中文；本地验证不代表已打包、发布或部署。

## Agent 同源中文展示元数据

本轮按用户确认的“Agent 提供展示数据，ai-chat 通用消费”方案实施。Agent、ai-chat、设计器独立打包，不依赖运行时读取彼此源码。公共及专有中文名、枚举继续由 Agent 的 PropertyRule 维护一次，复杂值文案引用 `_shared/display_formats.py`；编译器给本批语义属性动作加 `display.property={version:"1.0",label,options?,valueFormat?}`；新增及普通字段修改的 `display.properties` 按配置键复用同结构规则，仅输出本动作唯一 payload.props/changes/options 中的已知项。字段 IR 和原始新增均使用 payload.componentName 对应规则，不描述 name 等未登记身份键；不新增模型调用、平台事件或执行清单。完整结构和预算见[属性展示契约](../specialized-agent-package/specs/properties.md#确认卡展示元数据)。下文较早“只修改消费端映射／名称仅补模型上下文”的章节保留历史，不再代表当前实现。

- ai-chat 删除按组件属性翻译字典、公共枚举白名单和只读显示特判，统一解释 Agent 元数据。名称按真实面板规则（如“字段标题／必填”），不是旧消费端的“显示名称／是否必填”。普通字段修改同源投影，避免删除旧字典造成合法字段动作退回英文。未知版本、非法描述、未知值或缺失元数据逐项回退原键值，不猜测中文。
- 真实新值仍唯一位于 payload.value，before、动作身份、顺序及依赖保持不变；编辑后重新投影，不传易过期的中文 before/after。单选与复选默认值按同节点同组件的真实唯一业务 value 解析，先前 options 身份补丁只影响变更后文字；不使用其他字段或默认模板猜测。
- 宿主严格解析器允许 display.property 通过 JSON 封装检查，但语义执行完全忽略它。中文“平铺／显示文本／右对齐／左右／大”实际执行 `text / true / right / left / large`，分别映射到 extraType、readOnlyDisplay、textAlign、labelPosition、size；不把中文写 props，不放宽权限、保存锁、revision、before、依赖或最终候选校验。
- 三端需要分别加载更新产物，严格旧宿主需先接受新增展示字段，缺元数据的历史卡片只回退原值。未升级依赖、发布、部署或自动生成 ZIP；应用仍与保存分离，配置不代表执行查重、公式或其他运行时验证。

验证使用真实编译输出与公开入口：Agent 全量682项通过；ai-chat 遍历全部37类782条规则与适用公共属性，并保持文本／数字／时间／选项回归，全表单150项中149通过，仅既有统计标签空格断言失败；全仓格式检查仍仅两份未改JSON不通过。ai-chat typecheck:form、build:all通过；设计器相关6组154项、原Python集成26项、完整确认卡UI集成27项及新增元数据执行2项最终合跑29/29通过，宿主typecheck与build通过。旧创建／删除卡片等待使用15秒有界超时，保持业务断言不变，避免渐进展示超过默认1秒造成假失败。真实请求 context→Python→SSE→独立ai-chat构建的中文确认卡→点击应用→Store→撤销的复选框五项公共属性验证通过，预览不写画布、错误类型/限权/before/revision拒绝、幂等与savedSchema不变均有自动断言。点击测试使用jsdom，HTTP/图标及旧UI包缺少的加载占位被隔离；不宣称浏览器视觉、真实模型或已安装生产依赖验收。

本地五项小批次30次采样：带元数据中位15.981ms，关掉生成的基线15.474ms，紧凑JSON增加658字节（2686 vs 2028，基线仍保留空property对象）；仅说明本地确定性阶段开销，不据此推断服务器网络或模型端到端延迟。打包文件收集及相对导入在内存验证97文件通过，不落盘ZIP。

## 2026-12-02 批量组件双授权接入

用户明确要求一次性处理清单33类组件，并选择“同时打通清单内组件的新增与属性配置”。Agent与指定本地宿主分别实施；本节不把授权意图或代码变更当作联调、安装或部署证明。逐类最新范围与创建边界见[组件目录](../specialized-agent-package/specs/components/README.md)和[动作规范](../specialized-agent-package/specs/actions.md)；下文更早各轮“十种／七槽位／未接入”均保留其历史时点，不再作为永久白名单。

共同验收要求：

- 创建独立协商 `create.writableProps`；已有节点仍通过 `properties`、真实handler、operations和节点策略授权，不互相补权。
- 动作仍为 `form.add_component`，静态配置只在其 `payload.props`；输入 `form.field.define` 可有显式有界props，不新增第二份执行清单或对本批clientRef后补属性动作。
- 基础槽位与props重复表达相同语义明确拒绝；普通字段核心信息、真实非空选项和业务值唯一性不能绕过。辅助类别按真实meta处理，不强造数据库name、required或options；系统节点只读和身份保护不放宽。
- 字段IR与原始新增复用同一创建校验；远程来源、公式、监控、文件对象、节点和选项持久身份不能夹带。已有属性继续校验before、依赖、保存锁、引用和整批最终候选；原始修改／转换范围独立保留。
- 单层Flow生成、PC Flow语义属性、固定target/revision、编辑后宿主复验、原子应用、独立Apply幂等、一步撤销与保存分离保持。接口配置暂缓不解除，静态配置不冒充业务运行时已经执行。

本轮未升级版本、重新打包或覆盖现有ZIP／样例。使用源码更新仍需分别加载Agent、宿主与必要的消费产物，并携最新context重新发起；旧unsupported不会自动转为确认草稿。

用户本轮另确认富文本默认值开放安全静态HTML；两端唯一合同为Agent `definitions/_shared/safe_html.py`，精确标签、属性、CSS、URL、实体／编码、闭合及危险内容拒绝规则见[富文本规范](../specialized-agent-package/specs/components/rich-number-calculation.md#richtext7项面板专有配置与隐藏公式知识)。安全内容保持原值，非法整批拒绝；不退化为纯文本、strip或自动修复。创建不开放默认HTML，公式暂缓独立保留。宿主主会话已明确采用同一合同，73条共享正反例两端全部一致，Agent另独立重验73/73通过；实际存储及操作覆盖按机器报告的component/property/operation、storedBefore/After记录，不以合同确认代替通过证据。本轮不顺带改Renderer。

指定本地宿主当前609条已授权语义，未授权差集不等同未理解；接口暂缓、移动专有、内部配置及SelectMulti数量限制复合替代叶子分别保留。真实目录不新增query/readable，Agent逐条当前值query按预期拒绝，resolvedProperties只作为上下文；复制来源、专用查询／撤销卡不因批量创建与配置接入自动开放。宿主599项属性测试通过（579扩展、11结构、9本表引用），完整合并报告另含1312条操作级stored前后证据，与609目录全部advertised操作逐项闭合（expected1312／verified1312／missing0）；每条有真实public engine、testName及status。该覆盖仍受每条操作前置条件约束，不宣称所有状态无条件可写；最终跨端总验收由协调会话汇总。

## 2026-12-02 Radio.Group 宿主授权接入

用户明确授权在 `/Users/mac1/company/project/drive-flow-openspec-coding/frontend/ts-ui-ai-form-frontend` 当前分支本地修改，基线 `dev-1.6.1` / `10a34790c2ea09e7b54e8f7eb1f82280b20c1a6b`，修改前工作区干净。Agent 工作区原有 manifest 与 ZIP 改动保留，不重发 Agent 包、不修改 ai-chat、不部署。

- `designer-capabilities.ts` 接入 Radio.Group 的基础 Flow 创建授权；复用真实 meta、移动注册及既有简化选项适配器，不开放 Grid，也不扩展七槽位。已有高级属性仍只 PC Flow。
- `property-engine-catalog.ts` 注册20条非暂缓语义：公共15条（不含数据库字段名称）、排列方向、自定义选项、默认值、颜色、关联父字段。公共三项自定义标题／文字／只读显示复用既有标量；不继承下拉搜索、占位提示、反选或数量限制。context 自动导出真实目录、节点 allowedProperties、保存锁及 stored/resolvedValue，不由 Agent 合成。
- `property-engine.ts` 接入选项补丁、单选默认值、`choice-color.v1` 和 `choice-parent-relation.v1`。默认项使用真实业务 value，同步 activeKey 与启用状态；clear/reset 删除单选局部默认值并清空激活项。颜色需要完整明确色值，关闭原子清空逐项颜色，不随机配色或迁移历史数组。父关系仅引用本表已有唯一顶层普通选项字段，校验父子业务值、循环以及缺选其他节点解除动作时的安全性；clear/reset 删除局部关系。before 保留真实存在性。
- **2026-12-02 接入时状态（后续变更见下条）**：选项、颜色、关联父字段当时受 saved/disabledName 保存锁。原始已有 Radio.Group options 替换明确拒绝，必须使用语义补丁；原始标题／必填修改不重建已有 options，不丢关系或未知配置。删除仍被父关系引用的字段拒绝。
- **2026-12-07 Agent 规则更新**：四类选项组件 `SelectSingle`、`SelectMulti`、`Radio.Group`、`CheckboxGroup` 的自定义选项、颜色及关联父字段可在保存／入库后按语义路径修改，不因 saved、disabledName 或 sourceFieldId 拒绝。既有节点显式锁、能力、处理器、身份／选项值结构及候选校验继续生效；原始 options 替换、增删选项及删除仍被引用字段没有开放。该前序更新仅涉及 Agent 本地规则，不代表宿主目录及 Apply 已同步；后续联修须以设计器正式导出的执行定义和四模式 profile 为准。
- 选择关联表单字段、关联知识库目录、公式仍暂缓，数据库字段名称／节点和选项身份不可普通修改。此单选框先行接入时尚未开放复选框；同日后续批量接入已为复选框补齐21条非暂缓语义，见上方批量接入记录。规则、复制及专用查询／撤销卡片不因写入目录接入获得新能力。

自动验证使用真实宿主 context → 当前 Python compile_form_proposal → 单一确认草稿 → 控制器 preview/apply/undo 和 Store；20项完整批次保持固定 nodeId，证明预览不改画布、原子应用、幂等、一步撤销及保存快照不变。基础创建通过真实字段 IR 和既有适配器验证。缺目录、限权、保存锁、歧义目标、缺选依赖、编辑后非法默认值、错误 before、过期 revision 均拒绝，不部分写入。验证数据均在离线测试 Store 中，不操作用户表单。

验证结果：宿主8组221项全部通过（含新增单选框10项），Agent选项／父关系／补丁兼容／宿主兼容／模式57项通过，7份更新文档本地文件链接及两仓差异空白检查通过。使用时需加载更新后的设计器并携最新 context 重发，旧 unsupported 不自动转为确认草稿。宿主 `typecheck` 和 `build` 当前均被既有 `AgentChatPanel.tsx` 的 `@react/ai-chat/loading` 缺失阻断：HEAD 已有该导入，但仓库 vendor 的 `react-ai-chat-0.1.21.tgz` 未导出 loading 子入口；本次不修改无关聊天依赖或伪造类型声明。测试通过不代表完整构建、真实模型、聊天安装产物或部署验收通过。

## 2026-12-01 十七类组件属性转换边界

本轮仅在Agent登记关联流程、人员选择、部门选择、关联表单、关联文档、富文本、编号、运算、国家地区、进度条、幻灯片、数据级联、项目ID、关联数据、收发文单位、重复周期、消息提醒的属性规则与说明；真实身份、静态／复合配置及条件见[组件目录](../specialized-agent-package/specs/components/README.md)中的五组规范。属性登记共37类，基础字段仍10种；本轮没有扩大字段IR、生成目录或动作／展示协议。

真实宿主没有为这17类提供属性目录与对应执行闭环。新增本地规则不授予scalar或复合处理器能力，复杂配置须注册真实有界schema、适用handler和最终候选复验；不能直接spread props。接口资料依赖配置继续暂缓，不能手填来源ID、对象、文件地址或公式绕过。普通静态配置不以运行时服务为前提，实际排程、提醒、编号分配与远程查询仍由宿主业务执行。

知识说明只输出既有no_change/summary，独立于当前值读取授权。修改使用唯一顶层actions及before、dependsOn；查询、复制、撤销分别要求原有能力与PC Flow范围。确认卡名称来自真实宿主目录及消费端投影，Agent模型副本补中文名不表示ai-chat已同步。来源对账与本地验证记录见[核验清单](./component-property-inventory.md#2026-12-01-十七类组件属性转换)；本轮未修改外部项目、安装产物、打包或部署。

## 2026-12-02 TimePicker 中文确认

用户反馈分钟步长、秒步长、最早／最晚时间及默认值在确认卡显示内部英文。通过 ai-chat 真实 `confirmationGroups` 路径复现：四个专有属性名缺少映射，默认值标题已是中文，但默认值与范围对象仍落入通用 JSON 展示。已在指定本地 ai-chat `src/form/confirmation.ts` 为 TimePicker 补齐“分钟步长／秒步长／最早时间／最晚时间”，复用既有“默认值”名称；默认值模式显示“无／自定义：时间／系统时间”，范围按“关闭／固定值／字段值／动态值：填写时”解释。缺失与关闭分开，未知／非法结构保留原值，不把其他组件的同名属性套用为时间语义。

这是消费端展示修复，原始 property/value、before、dependsOn、选择与桥提交保持不变，不计算系统时间，不修改 Agent、宿主授权或格式保存锁。局部属性变更使用 `shared.form-change-confirm`，整表增量可在 `shared.form-create-confirm` 展示已有字段属性；不为显示问题更换协议。需使用更新后的 ai-chat 构建；本地修复不表示已替换宿主安装包或发布部署。

验证：ai-chat 时间、数字、文本确认投影、真实组件静态渲染、属性桥及展示 kind 六组42项全部通过，新增时间回归3项；`typecheck:form`、`build:all`、改动文件定向格式检查及 UI 检测通过。全仓 `format:check` 仍报两份未修改 JSON（blank-canvas-context.json、component-list-test.json）的既有问题，本次不顺带修复。未进行浏览器、真实模型或宿主安装／应用验收。

## 2026-12-01 NumberPicker 面板范围与中文确认

用户明确数字组件仅保留25项面板配置，并确认包括自定义标题文字、金额大写显示位置、必填与范围各自提示等子配置。Agent 显式固定 NumberPicker 公共组合，保留32条现有本地语义；不增加宿主目录授权，已有数据库字段名称禁改、关联字段及公式暂缓、保存锁与 PC Flow 门禁不变。原始新增／修改限制为既有基础字段键，高级数字配置走已有节点语义处理器，不能借扩展 writableProps 绕过保存锁或写入内部样式。完整范围见[数字规范](../specialized-agent-package/specs/components/number.md#当前面板范围2026-12-01)。

英文名称已通过真实 `confirmationGroups` 路径复现：ai-chat 缺少 precision、numberType、showAmountInUppercase、amountInUppercase、thousandsSeparator、step、innerAfter、numericRange 的名称映射，枚举与复合值也落入通用展示。修复在 ai-chat `src/form/confirmation.ts`，分别显示“小数位数／类型／金额大写／金额大写显示／千位分隔符／步长／单位／数值范围”；类型、金额大写位置用面板选项，默认值和范围逐侧用中文摘要，保留零、缺失、关闭、空提示及未知结构。显示数值仍为存储值，不做百分比换算；只读显示只解释形式，不改变权限。

回归涵盖同一字段八项配置的三列真实渲染和桥提交、默认值／范围边界、组件隔离、原始 payload／before／dependsOn 不变。Agent 数字18项及全量515项通过；ai-chat 聚焦43项、typecheck:form、build:all、改动文件定向格式检查与 UI 检测通过。扩展确认组53项中52通过，唯一失败为此前已记录的统计标签空格断言；全仓格式检查仍只有两份未改 JSON 既有问题。两种浏览器工具均因已有实例占用无法启动，本轮表格渲染证据来自源码组件静态渲染回归，不宣称浏览器或宿主安装验证。中文确认需消费新 ai-chat 构建；Agent 范围限制需重新打包加载，本轮不自动生成上传 ZIP、发布或更新宿主安装包，不代表真实模型、表单应用或部署验收。

## 2026-12-01 Input.TextArea 面板范围与中文确认

用户明确只保留24项面板配置，完整清单见[多行文本规则](../specialized-agent-package/specs/components/text.md#多行文本字段配置)。数据库字段名称仍限新增命名，已有节点禁止改身份，其余对应23条语义。InputTextArea.py 显式选择公共与族规则，移除关联字段、独立 showLimitHint/textMaxLength 及旧叶子别名；底层存储与复合快照、UTF-16 最终默认值长度校验保留，不清理已有绑定或样式。默认值公式继续暂缓。原始新增／更新仅保留原有基础键；高级面板配置走语义动作，额外 writableProps 不能绕行写内部高度、样式或独立计数器叶子，模型上下文同步过滤。

ai-chat `src/form/confirmation.ts` 补齐“禁止手工编辑、隐藏标题、只读显示、显示空行、禁止高度自撑、描述显示方式”，以及同行数、编辑、显示；多行文本字段标题／必填按面板名展示。Input/TextArea 只读布尔仍映射“显示输入框／显示文本”，描述 text/icon 映射“平铺／问号”，未知值保留原文。现有三列表格和原始 payload、before、依赖、选择、桥提交不变。此处不是新增宿主授权或实际 Apply。

本轮修改 Agent 运行时，线上使用需重新打包并加载更新 Agent；中文确认还需消费更新后的 ai-chat 构建。未自动替换已有 ZIP、安装包或发布部署；旧拒绝结果仍需携新 context 重发。验证：Agent 全量513项、ai-chat 确认投影／真实渲染及属性桥22项通过；聊天 typecheck:form、build:all、改动文件定向格式检查和 UI 检测通过。全仓格式检查仅两份未改 JSON（blank-canvas-context.json、component-list-test.json）既有问题。宿主首次四组组合159通过／1项5秒超时，独立重跑真实 Python 集成26项通过，最终串行四组160项全部通过。ai-chat 全表单129/130，唯一失败仍为既有统计标签空格断言；本轮22项聚焦回归全部通过。

## 2026-12-01 Input.TextArea 公共属性宿主接入

用户请求将“备注”多行文本一次性修改14项配置，原输出因 enableCustomTitle/customTitle/readOnlyDisplay 缺少真实目录及节点授权整批 unsupported。Agent 的 common.py 与 TextArea 组合规则已经包含三项；缺口位于指定设计器 createPropertyDefinitions() 的 `name === 'Input'` 分支。附件 SSE 仅含拒绝结果及截断审计快照，不能据此宣称已核实当次目标唯一性或全部 allowedProperties。

经用户确认在 `/Users/mac1/company/project/drive-flow-openspec-coding/frontend/ts-ui-ai-form-frontend` 当前分支本地直改，基线 `dev-1.6.1` / `526cbf6acc43051bbc8c20053f94851eb2f36593`，本次将三项放入仅 Input/Input.TextArea 组合的 textProperties，复用真实 scalar.v1。开关默认 false，set/reset；文字默认空串、最多50字符，set/clear/reset，依赖最终开关为 true，关闭保留文字；只读显示仍为布尔 set/reset，默认 false，只改呈现。context 自动导出目录、allowedProperties、实际 stored 与 resolvedValue，不由 Agent 合成授权。其他组件、模式与新增字段范围保持原授权。

自动验证通过：宿主属性引擎、context、真实 Python Agent 与属性桥四组160项；Agent 多行文本、公共属性、只读显示、宿主复合兼容、模式及知识说明六组88项；设计器 typecheck/build 通过。完整请求生成同一确认草稿的19个语义动作，原标题统一从发送快照定位并固定真实 nodeId，修改 label 后不重找目标；默认值保留中间空行，计数器只有 textLengthLimit=200，不增加独立长度规则。预览不改 Store、revision 或保存快照；离线测试确认后整批应用、重复 Apply 幂等、一步撤销、不保存。缺目录/节点授权、缺选标题开关、非法编辑值、最终条件冲突、错误 before 和过期 revision 均不部分应用；Agent 目标重名继续澄清。

本次没有修改 ai-chat、Renderer、Agent 运行时代码或协议，没有重发 Agent 包、部署或操作用户表单。测试确认草稿与控制器使用当前唯一 actions 契约；未重新验收实际模型或聊天卡片渲染。使用更新后的设计器重新发起请求，必须发送最新 context；旧 unsupported 结果不会自动变为草稿。快捷复制和链接解析的实际展示仍取决于具体编辑/只读/查看入口。NumberPicker、TimePicker、DatePicker 等同名属性仍须独立接入，详见[原待办](../component-property-backlog.md)。

## 2026-12-01 画布属性还原后的提案复验

用户反馈生成属性建议后，手动修改组件属性再改回原值，虽与发送上下文一致仍提示“画布或目标已变化”。指定设计器的全局 revision 持续递增，原属性桥仅凭版本不同就拒绝。本地宿主现为纯 `form.apply_property_change` 提案增加等价快照复验：原 requestId/baseRevision 继续匹配发送记录，完整画布存储内容已恢复，保存基线未因保存回读或重载替换，且身份、设备、布局和目录仍有效时，可继续原有 before、解析状态、权限、payload、依赖及完整候选校验。

全局 revision 不回退，SDK 不改写 proposal.target.baseRevision；回执 previousRevision 使用实际提交前版本。对象键顺序与 Store 自动补入的根层 grid:undefined 不产生差异，其他实际属性值、缺失状态、节点身份、数组顺序及未知配置均需保持一致。内容仍有变化、保存/重载、错误请求或目标继续冲突；字段及混合动作保持严格 revision。独立 Apply 幂等、提案单次消费、一次撤销和应用/保存分离不变。Agent 输出与平台事件无需调整；本地宿主实现不代表已发布部署。

验证：属性桥及统一事务55/55，真实本地聊天SSE确认卡、属性引擎、宿主context及Python Agent集成131/131，合计186项通过；设计器typecheck/build通过。确认卡覆盖手动还原、撤销还原和生成期间还原后应用、一步撤销，同时保留真实手改冲突及保存/重载拒绝。ai-chat本轮仅同步文档，实际逻辑修复位于设计器property-proposal.ts；无需重发Agent包或更新聊天载荷。

## 2026-11-30 四类属性规则转换边界

日期 `DatePicker` 规则补齐及日期区间 `RangePicker`、级联选择 `CascaderSelect`、附件 `Upload` 的本地登记见[核验清单](./component-property-inventory.md#2026-11-30-日期日期区间级联选择附件转换复核)。新增三类只有属性与说明路径，真实设计器 `createPropertyDefinitions()` 当前没有它们的属性目录或处理器接入。Agent 返回已登记知识不表示可应用，测试fixture授权不代替真实宿主。日期的自定义标题两项、只读显示同样仍缺真实目录。

本次不新增动作、卡片、平台事件、网络结构或新增字段槽位。已有属性仍使用唯一 `form.apply_property_change` actions，固定真实节点、before、依赖和最终候选；复杂属性需要真实有界 schema 和专用 handler，编辑后草稿继续完整复验。新三类不能通过原始 props update 绕开规则。接口依赖配置继续按约定暂缓，静态附件数量／大小等配置与实际上传服务执行分别处理。查询、复制、撤销各自仍需宿主授权和消费端支持，外部应用、真实模型及安装／部署未在本次执行。

## 2026-11-30 八类组件转换边界

本地继续登记文本 `CustomText`、按钮 `CustomButton`、分割线 `Divider`、图片上传 `ImageUpload`、开关 `Switch`、描述文本 `CustomParagraph`、轮播图 `CustomSlider`、评分 `Rating`，合计二十类属性规则。真实设计器七类目录未因此扩大；知识说明、模型目录名称、测试专用授权与真实确认卡／Apply接入分别验收。名称见[组件目录](../specialized-agent-package/specs/components/README.md)，来源与操作边界见[核验清单](./component-property-inventory.md#2026-11-30-八类组件全部属性转换复核)。

辅助组件只组合真实适用公共项；CustomText的textAlign控制内容（含居中），不能用字段标题对齐handler替代。开关排除必填及其提示，评分保留面板小数配置而不由Agent模拟运行时取整写回。按钮事件、富文本／颜色副作用、图片来源清理等必须用真实限定结构和专用处理器复验；按钮静态HTTP(S)外链已支持四种打开方式、静态参数、尺寸、名称、启停和排序，onClick目录仍须递归有界schema与专用原子handler。不能spread任意JSON或把新规则当作脚本／上传授权。接口依赖配置继续暂缓，普通静态配置与实际远程执行分开。

已有协议、动作及七槽位不变，属性操作仍PC Flow；新增七种属性独占组件不可通过form.field.define或原始props更新绕行。Switch已有字段生成仍保留其原范围，已有属性能力与create分别授权。宿主在最终草稿重新校验before、依赖与原子副作用，应用、撤销和保存分离；本地通过不等于外部接入或部署。

## 2026-11-25 PC 双确认接入补充

本节规定当前唯一可写契约。空表整表纯字段新增使用 `form_agent_proposal.v1` / `1.0` 或 `1.1` / `replace_empty_form` / `shared.form-create-confirm`，只接受纯新增。增量使用 `form_change_proposal.v1` / `form_change_actions.v1`（语义新增 v2，含容器 v3）/ `append`，整表推荐展示 `shared.form-create-confirm`，局部操作展示 `shared.form-change-confirm`，支持既有字段动作和 form.apply_property_change；属性动作只定位已有节点。新节点属性由合法新增 props 表达。

统一变更仍须同时具备 form_change_proposal.v1、shared.form-change-confirm 与 form_change_actions.v1；整表增量额外要求 shared.form-create-confirm；空表替换须该 kind 与新增动作 1.0，扩展版本另行授权。form_context.v2 从 profileRef 对应的已核验基线恢复这些静态声明，并受本轮 restrictions 收窄；请求不再逐轮传协议列表或顶层动作版本。缺少或收窄必需能力时所有可写路径明确拒绝，不回退旧纯路径与旧注册组件。target.schemaId/baseRevision 必需，formId 适用时保留；含属性、语义新增或容器动作时要求 catalogVersion。query/undo 继续走独立专用路径；属性 rule/linkage 尚无新协议，明确拒绝。

UI 按同一节点聚合多个 actionId，分组按需显示；编辑、选择和删除建议始终作用于唯一 actions 草稿，展示次序不改变执行次序。一次提交 `{proposal}`，独立 applyRequestId，一次原子应用和撤销帧；不能拆成两次 bridge.apply。SDK/宿主需要识别新增契约与版本并对完整批次复验，Agent 本地测试不代表外仓已接通。

Agent 支持默认追加字段 IR 与删除已有节点同批，由编译器按顺序计算追加位置及动作依赖。其他无法确定位置的结构混合、同节点生命周期与修改重叠、重复语义属性和不安全的跨字段交叉仍会被拒绝。完整限制见[动作规范](../specialized-agent-package/specs/actions.md)。真实编译样例：[混合提案](./form-change-proposal.example.json)、[对应上下文](./form-change-context.example.json)、[对应 IR](./form-change-ir.example.json)、[新建提案](./form-create-proposal.example.json)。纯属性样例为 [上下文](./property-context.example.json)、[IR](./property-ir.example.json)、[提案](./property-proposal.example.json)；新建对应 [上下文](./form-create-context.example.json) 和 [IR](./form-create-ir.example.json)。三组提案均由当前编译器复现验证，不解析旧 result 嵌套结构。

## 属性中文名接入要求（2026-11-27）

Agent 的标准中文名、识别别名与能力限制见[属性规范](../specialized-agent-package/specs/properties.md#设计器标准中文名)。面向用户的说明、确认卡和选项文字须使用真实设计器面板原名；简称可以用于识别，但不能用“尺寸／标题位置／标题对齐”代替“组件尺寸／字段标题位置／文字对齐方式”。复合“显示计数器”须解释输入长度联动，不能与独立布尔写入混淆。

2026-11-27 Agent 在模型可见的已有宿主目录中补标准 label/aliases/options，并归一化本次七项中文名；未增加 proposal、display 或 payload 字段。消费端仍以 actions 语义键及真实宿主目录派生展示。当时仅调整 Agent，不能据此宣称确认卡展示已同步；其他目录展示名仍需按面板逐项核验。只读显示与唯一性属性配置的后续接入见下节；已有字段改名以及真实目录未授权项继续拒绝，中文名不能作为授权。

## 2026-12-01 Input 确认卡英文与复合值展示修复

用户对“男女”单行文本一次请求19项属性修改后，真实 SSE 提案为 ready，19条 `form.apply_property_change` 的值与依赖完整；截图中的 `requiredMessage/formatValidation/allowClear/enableQuickCopy/enableLinkParser` 英文来自 ai-chat 确认投影缺少名称映射，默认值、计数器和格式复合值则落入通用 JSON 展示。修复位于 ai-chat 的 `src/form/confirmation.ts`，无需修改 Agent 输出、宿主能力或重新上传 Agent。

- 补齐“提示内容（必填）／格式校验及提示／清除按钮／快捷复制／解析超链接”。Input 与 Input.TextArea 的受控文本默认值展示“无／自定义：男”，计数器展示“开启或关闭（长度上限：20）”；Input 格式复合值展示面板中文选项并附提示，none 下的已存储提示注明不生效。
- 缺失值仍为“未设置”，空字符串明确表示；未知枚举、非法类型和额外结构保留原值，不猜测转换。clear/reset/unset 沿用操作文字，展示不修改 payload、before、actionId、dependsOn 或选择与提交行为。
- ai-chat 以真实流中去标识的19动作提案加入回归，覆盖真实三列表格、枚举与边界值、属性桥原动作提交；已有确认投影及动作契约共31项聚焦检查通过，主入口与表单入口构建通过。设计器用真实 context → Python → 两种 SSE 完成事件去重 → 本地聊天构建 → 19行中文确认 → 单次原子应用 → 一步撤销验证通过；同组标题及只读显示回归共5项通过，设计器类型检查通过。
- 当前运行的设计器 `AgentChatPanel` 已核验直接加载相邻 ai-chat 的 `dist/lib`、`dist/form` 与样式，本地新构建已由开发服务提供；刷新页面后可重测。普通安装包或部署环境仍需更新实际消费的聊天产物，不以源码和本地测试代替发布。ai-chat 全仓格式检查仍仅报告两份未修改 JSON 的既有问题，修改文件格式检查通过。

## 2026-11-30 Input 只读显示接入

用户指定的本地设计器与 ai-chat 接入已有顶层 PC Flow 单行文本的 `readOnlyDisplay`。标准名称为“只读显示”，`false` 表示“显示输入框”，`true` 表示“显示文本”，未存储时有效默认值为 false。该配置仅改变只读态的呈现；编辑权限、access、required 和独立查看态保持原有语义。

- 设计器在 Input 语义目录新增 `valueSchema:{type:"boolean"}`、`handlerId:"scalar.v1"`、`operations:["set","reset"]`、`default:false`，沿用 `component-properties.v1`。context 自动导出节点授权和实际存储／有效快照；reset 写 false，clear/unset/copy 不开放。既有 InputField 已消费此属性，无需修改 Renderer。
- Agent 复用已有公共布尔规则、标准中文名和选项元数据。set 值必须是布尔，reset 不携带 value；未存储 before 为 `{exists:false}`，显式 false 为 `{exists:true,value:false}`。仍需真实目录、节点策略和 PC Flow 门禁，不因本地登记授权其他组件或新增字段七槽位。
- ai-chat 复用 `shared.form-change-confirm` 的三列只读表格，每个实际属性动作一行。仅 Input.readOnlyDisplay 的布尔值显示“显示输入框／显示文本”；未存储显示“未设置”，非法类型及 clear/reset/unset 保留既有通用展示。提交仍保留布尔值及唯一 actions 草稿，不增加编辑器或协议字段。
- 宿主对最终提案继续复验 revision、before、目录、节点授权和类型，原子应用、幂等和撤销沿用现有事务；应用与保存分离。属性查询仍需独立 readable/query 授权，此次没有接入新查询卡或扩大其他组件、移动端和 Grid 范围。

当前 Agent 编译器无需新增执行逻辑，只读显示回归见 `tests/test_readonly_display.py`。相关 Python 回归 66/66、ai-chat 聚焦 11/11 与主入口／表单入口构建通过；宿主引擎／提案／context 105/105、只读渲染 12/12 通过。真实 `createDesignerProposalContext` 经 Python `form_changes` 编译，保留真实 revision、布尔值与 before，并保存为设计器自包含 fixture；基于该 fixture 重跑本地新 ai-chat 构建的双向 set/reset→确认表格→桥→成功回执→Store→单步撤销，3/3 通过。宿主相关组合 120 通过、2 个既有跳过，renderer／designer 类型检查和构建通过。ai-chat 全表单回归 116/117，唯一失败为既有统计标签空格断言；全量格式检查仍有两份未修改 JSON 问题。完整验收记录在本次 OpenSpec 第13节。未安装新聊天消费包、未发布或部署，真实 SDK 集成使用 `AI_CHAT_LOCAL=true` 本地构建。

## 2026-11-30 Input 自定义标题拒绝与确认卡排查

实际请求“将单行文本组件的 label 改为姓名，开启自定义标题，自定义标题填写为男女”曾返回 `unsupported/UNSUPPORTED_PROPERTY`，没有 actions/presentation。该结果表示生成被拒绝，尚未调用宿主 Apply；ai-chat 不应将它强制显示成可应用卡。宿主上下文存在并不代表目录包含每个面板属性。本地修复为 Input PC Flow 注册 `enableCustomTitle/customTitle`，复用标量处理器，并在整批最终候选上校验标题开关依赖；不扩大其他组件或布局。

`enableCustomTitle` 默认 false，set/reset；`customTitle` 默认空串、最多 50 字符，set/clear/reset。关闭开关保留已有文字；修改文字必须满足最终开关 true，可同批启用。Agent 使用标准中文名“自定义标题／自定义标题文字”，从真实 resolvedProperties 保留 false／空串的 before，为文字动作生成依赖。最终输出仍是 `form_change_proposal.v1` / `form_change_actions.v1` / `shared.form-change-confirm` 的唯一动作草稿。

本次还发现设计器依赖指向本地 `react-ai-chat-0.1.15-no-suggestion-column.tgz`，实际安装包没有注册 `shared.form-change-confirm`，因此即便生成 ready 也不能展示当前协议卡片。本地已从当前 ai-chat 0.1.21 源码构建主入口和表单入口，生成新的 `vendor/react-ai-chat-0.1.21.tgz` 并将设计器依赖切换到此包，保留旧 tarball。包内已核对新建／变更注册及标题中文名。仅更新 Agent、仅修改展示 kind 或查看新版聊天源码均不能替代安装和构建。保留非 ready 拒绝、依赖选择、revision/before 复验、独立 Apply 幂等和一次撤销。新请求必须携带修复后宿主上下文，旧 unsupported 输出不会变成可执行提案；本地回归不代表真实平台已部署或模型已完成验收。

本次验证：Agent Python 全量 265/265；ai-chat 标题确认／事件解析聚焦 21/21，主入口／表单入口构建通过；设计器使用实际安装的新 tarball（无本地 alias）执行属性引擎、context、真实 Python、属性桥及聊天 SSE 集成，148 通过，1 项既有本地 alias 专用测试按环境跳过；标题运行时 7/7、设计器类型检查和构建通过。原请求从 SSE 到单张变更卡、三项原子应用、真实标题解析及一步撤销均已覆盖。ai-chat 全量格式检查仍报两份未修改 JSON 的既有格式问题，相关 TS/MJS 检查通过。运行中的开发服务需重启并刷新依赖预构建，再携最新 context 发起新请求。

## Input 不允许重复值与提示内容配置修复

请求“开启男女字段不允许重复值，重复提示写：值重复请重写”原先在生成阶段返回 `UNSUPPORTED_PROPERTY`。原因是宿主没有登记 `isUnique/uniqueMessage`，同时 Agent 错把配置开关绑定到了真实查重服务，即使补齐目录仍会因 `serviceAvailable` 缺失而拒绝。用户已确认：Agent 负责配置这两项属性，值是否重复以及重复提示展示由表单设计器项目负责；不在本次 Agent 修复中实现查重。

- 指定本地宿主只为 Input PC Flow 登记 `isUnique` 布尔（默认 false，set/reset）与 `uniqueMessage` 字符串（默认有效值空串，set/clear/reset），均使用 `scalar.v1`。reset 开关写 false 并保留提示；清空／重置提示写空串；修改提示须满足最终 `isUnique=true`，可同批启用。
- Agent 保留目录、schema/handler、节点策略、PC Flow、before 和依赖门禁，移除配置操作对查重服务的要求及“请求服务”的错误派生说明。模型提示明确配置／执行边界；提示内容用已核验父级限定名“提示内容（不允许重复值）”，支持“重复提示”等识别别名，不新增动作或输出协议。
- 用户称字段为“男女”时，快照实际是 `label=姓名,enableCustomTitle=true,customTitle=男女`。属性目标现在可用启用且非空的自定义标题唯一匹配，仍保留原 label 定位；重复名称或选择器冲突继续澄清。最终动作只绑定真实 nodeId，不按标题猜测控件类型或修改 options。
- 现有已安装 ai-chat 0.1.21 已支持这两项配置的中文行和依赖，无需为本次配置再改聊天源码或替换 tarball。仍输出单一 `shared.form-change-confirm`，用户提交最终草稿，宿主原子应用、幂等、撤销与保存分离。

回归包含真实宿主 context → Python 编译 → 两种完成事件去重 → 实际安装的确认卡 → Apply 回执 → Store → 一步撤销；同时验证 false／未存储／空串、依赖缺选、编辑后类型与最终条件、before 错配和合法编辑后的提示。Agent 全量 266/266；设计器相关五组测试 155 通过、1 项既有 alias 专用测试跳过，类型检查与构建通过。实际重复值校验仍按设计器原有能力处理，配置成功不代表查重接口或后端约束已接通。需用更新后的 Agent 源码重新打包上传并加载更新后的设计器，再以最新 context 发起新请求；旧 ZIP 和旧 unsupported 结果不自动更新。本地测试不代表真实模型或平台部署已验收。

## 2026-11-30 组件与属性知识说明

请求“现在将单行文本组件所有可以配置的属性告诉我”曾误走当前值 property_query，在本地编译器因目录缺少 query/readable 授权产生 QUERY_UNSUPPORTED；SSE 的该诊断不是宿主服务实际读取调用的拒绝回执。Agent 现增加内部 `component_description + form.component.describe`，从本地注册规则生成组件列表、全部已登记属性或单项规则说明，不读属性当前值；明确组件类型时不依赖宿主快照或读取权限。简短组件索引用于模型路由，属性规则由 Python 按需展开，不将 Markdown 或完整属性表注入每轮模型输入。

输出使用既有 `form_agent_proposal.v1` 的 `no_change/summary`，仍只有 `{form_proposal: proposal}`，没有 actions、presentation 或新卡片；平台 output／完成事件不变，消费端按非执行说明呈现，不调用 Apply。当前值查询卡及其 query/readable、节点策略、revision 和 PC Flow 校验保持原路径；不能放宽这些检查来修复知识问答。规则说明不代表宿主操作已授权，不声称覆盖全部面板，未知项如实说明。内部 IR 与错误语义见[说明查询契约](../specialized-agent-package/specs/properties.md#组件与属性知识说明2026-11-30)。

本次仅修改 Agent 仓库，回归使用受控 Native Capability IR 验证编译、准备／引导／最终事件；真实模型路由和聊天端是否完整展示 summary 需上传更新插件后联调验收，不能据此宣称部署完成。

## 1. 目标和范围

让用户用自然语言查询或调整组件配置，由 Agent 生成可勾选的属性建议卡片，用户选择后，设计器将对应修改事务性应用到画布 Schema。

**历史状态（截至2026-11-30）**：真实宿主原有属性处理器覆盖七类组件：`Input`、`Input.TextArea`、`NumberPicker`、`DatePicker`、`TimePicker`、`SelectSingle`、`SelectMulti`。当时 Agent 本地另登记 `Radio.Group`（单选框）、`CheckboxGroup`（复选框），真实宿主的单／复选框 create 白名单、属性目录与处理器仍未接入。该历史快照已被上方“2026-12-02 批量组件双授权接入”覆盖：当前四选项组件均已在同日后续批量接入补齐，非暂缓属性语义分别20／21／23／25条，不能继续将整个单／复选框目录判为缺失。来源与差异见[四选项组件复核](./component-property-inventory.md#2026-11-30-四选项组件全量转换复核)，不能用历史本地注册或测试 fixture 当作三端已开放。

能力范围：

- 修改、查询、清空属性，恢复默认或继承。
- 属性规则新增、修改和删除暂不支持，返回 unsupported。
- 复制指定属性到兼容组件。
- 属性联动暂不支持，返回 unsupported。
- 撤销一次明确的应用事务。
- 兼容同义词、口语和常见错别字；目标或语义不明确时追问。

本文同时约束字段确认与属性确认；属性语义、查询、独立规则、复制和撤销仍受真实能力及专用处理器限制，不能因统一 actions 或本地新增组件登记就假定宿主已支持。选项真实补丁数组与完整存储快照、默认项自动启用、颜色开关以及本表单静态“关联父字段”的处理器边界见[选项族规则](../specialized-agent-package/specs/components/choice.md)；真实目录的名称也须与面板一致，模型输入补名不会自动修正确认卡。

应用成功只代表画布状态已更新，不代表已经保存到服务端。

## 2. 三端职责与协议分层

| 层级 | 职责 | 禁止混用 |
| --- | --- | --- |
| Agent | 识别意图、解析目标和语义值、澄清、编译受控提案 | 不生成持久化 ID，不直接操作 Store，不宣称已应用 |
| ai-chat | 接收完整产物、从 actions 投影卡片、维护唯一可编辑草稿、按 actionId 勾选并提交、呈现回执 | 不根据文案重建动作，不提交未编辑原载荷或第二份字段列表 |
| 设计器宿主 | 提供真实上下文、验证能力、执行属性 helper、原子提交、撤销、保存 | 不直接 spread 任意模型属性，不跳过保存锁、引用检查和 revision 检查 |

ai-chat 从真实 context 读取 `formDraftCapabilities`；该前端接入能力不替代 Agent 每轮所需的 capabilities、节点策略和真实处理器授权。属性应用直接调用 `bridge.apply({proposal, applyRequestId})`，proposal 是最终已编辑且已选择的草稿，applyRequestId 是独立 Apply 幂等键；没有前置 register 步骤。成功回执按 `appliedActionIds` 关联动作。用户指定的本地设计器已接入此属性路径；完整生产部署及其他能力仍须按真实处理器和验收状态判断。

数据链路：

```mermaid
flowchart TD
    A[设计器发送 Schema、selection、revision 和能力目录] --> B[Agent 解析语义并编译提案]
    B --> C[完整提案事件]
    C --> D[ai-chat 编辑并勾选唯一 actions 草稿]
    D --> E[提交最终 proposal；宿主独立 Apply 幂等键]
    E --> F[宿主重新验证草稿并调用受支持处理器]
    F --> G[一次 Store 提交与一个撤销帧]
    G --> H[回执、画布刷新、最新上下文]
```

复用现有 `form-agent.v1`、既有 contractVersion 和 `form.proposal.completed` 事件名；平台最终 output 通道不变。业务提案契约为：

| 位置 | 约束 |
| --- | --- |
| proposal 顶层 | mode、actionVersion、actions；保留 proposalId、requestId、target、summary 等元数据，schemaVersion 可选 |
| 普通修改 presentation | 仅 kind/title；整表推荐使用 shared.form-create-confirm，局部操作使用 shared.form-change-confirm |
| 每条 action | actionId、action、payload、dependsOn: actionId[]、display.selectedByDefault: boolean |
| 属性变更前置条件 | preconditions.before={exists,value?}，从生成快照读取；exists=false 不带 value |
| 派生说明 | 可选 display.effects: string[]；仅解释处理器派生影响，不携带新值副本或执行表达式 |
| 目标新值 | set/copy 只在 payload.value；clear/unset/reset 无 value，属性规则与联动暂不支持 |

修改产物没有 result、validation、after 或重复 fields/items/changes；update 动作内部既有 payload.changes 属性映射不受此限制。before 是原状态而非新值副本，存储键缺失与 false/null/0/空字符串必须区分。

只读查询是例外：保留 form_property_query.v1、component_property_query 的 readOnly/items，无 actions，不要求写动作版本。撤销也是专用路径：component_property_undo 保留专用 form_property_proposal.v1 / form_property_actions.v1 及真实 transactionId/canUndo，执行动作 form.undo_property_transaction 位于顶层 actions，不进入普通确认卡。因此修改确认的 kind/title 限制不覆盖查询和撤销。

完整 JSON、ready、有效领域契约、匹配 kind、已注册且被业务白名单允许必须同时满足，才可展示对应确认卡；未知、无效或错配 kind 拒绝，不尝试其他卡片兜底。非 ready、只读查询和撤销不因设置 kind 获得普通应用资格。此次不解析旧 kind、显式 component 或旧嵌套动作格式。append 表示增量应用，不表示把卡片或字段列表追加到旧列表。

## 2.1 场景引导接入（Agent 1.2.15，平台与 ai-chat 待联调）

Agent 先在内部步骤生成并冻结需求提案，再用 SDK `context.clarification.request` 等待答案。模糊业务场景提供三个语境相关推荐和第四项“其他”；普通目标歧义不强制四项。前置模型结果进入平台检查点，等待步骤恢复不得再次调用模型生成另一组候选。最终仍返回既有 `{form_proposal: proposal}`，回答不直接调用 bridge.apply。

ai-chat 应消费平台 `interrupt.waiting`，按 `type=clarification` 的 `payload.clarification` 渲染候选 id/label/description 与文本入口。不得把业务 proposal 的 needs_clarification 状态当作一个已经存在的 interrupt。只有真实等待事件提供的 interrupt_id、actions、current_round、input_enabled 才能授权调用 resolve。场景推荐不需要新增自定义 SSE 事件或另建 Run。

按最新平台外部接口参考提交 `POST /openapi/v1/runs/{run_id}/interrupts/{interrupt_id}/resolve`：action 为当前允许的 answer，单选 payload 为 `{kind:"selected",selected_option_id:冻结候选ID,round:当前轮次}`；允许自由文本时为 `{kind:"text",text:非空文本,round:当前轮次}`。同时提交 user_id 和稳定 idempotency_key；结果未知用同键同参数重试。选择“其他”后 Agent 发起下一条文本询问，客户端不自行把选项和文本混成未声明的答案格式。取消仅在 actions 允许时提交 cancel。

resolve 响应不返回后续 SSE，继续订阅原 Run。clarification.requested/fulfilled/exhausted/late_input_discarded 是 status.update.source_event_type；interrupt.resolved 不代表 Run 完成，followup_suggestions 是后置建议而不是本次阻塞问答。终态或迟到答案按平台拒绝语义处理。

没有 SDK 澄清入口时 Agent 保留非执行 question/choices 或 clarificationOptions，客户端可以展示但不能编造 interrupt_id。首次回答后仍有关键歧义时本次实现返回 needs_clarification，不自动无限追问。客户端布局、推荐标记及四项卡片渲染仍须 ai-chat 实施核验；本仓库未修改该项目。接口标记 resolve 为“部分可用”，发布前必须联调真实等待、其他文本、取消、重连恢复和过期 revision。

### 空表单与同名字段

进入设计器即已有表单，`currentSchema.fields=[]` 表示空表单。空表局部新增直接走 append + change；整表推荐用 create，非空画布也只做 append。即使处理同名后只剩属性修改，整表意图不变。续改继承原模式和卡片。详见[动作规范](../specialized-agent-package/specs/actions.md#空表单与同名字段)。

两类新增遇到真实同名字段都先走平台原生 `interrupt.waiting`。Agent 请求普通 `request_group`，稳定组键不带 `:inline`。接入时核对外层 `actions:["answer","cancel"]`、`clarification.input_enabled:true` 和 `clarification.group={key,questions}`。每题含 `id`、`question`、`options:[{id,label,description?}]`，`options_mode:"flat"`、`selection_mode:"single"`、`allow_free_text:true`、`input_enabled:true`。候选为保留已有、更新已有、新增同名；输入框不是第四个选项。只在 `current_round < max_rounds` 时允许文字，末轮禁止文字。

沿原中断回复 `{kind:"group",group_key,round,answers:[...]}`。每条含 `question_id`，并按 `kind:"selected"` 提供 `selected_option_id` 或按 `kind:"text"` 提供 `text`。按题号而非数组顺序关联；核验组键、轮次、题号完整性和候选。更新多个同名目标之一时须再选择具体字段。改名后重新检查同名，不能以回答代替应用确认。保持原 Run 订阅，字段结构缺口继续补齐，未完成时不交付部分提案。

ai-chat 与设计器已在本地源码适配 append 双卡，共用原提交桥接与原子复验。整表推荐及局部新增均须点击应用；非空画布不得替换。设计器安装的 `@react/ai-chat 0.1.26` 尚缺草稿事件及回调类型，须更新构建产物后验证真实等待事件、恢复、应用与撤销，不能据源码推定已部署。

2026-12-22 Agent 清理未注册的旧字段状态机后，不再接收 `fieldClarification/resume_field_clarification` 独立恢复格式。当前原生等待与显式暂停恢复使用 `component-work.v3` 完整检查点及最新宿主复验，不重跑已完成生成，不把非执行状态交给Apply。此为Agent内部收口，不新增平台参数、事件或消费端协议；历史UI记录不能作为恢复旧Run的授权。详见[当前工作流](../specialized-agent-package/README.md#140-静态按需串行工作队列当前实现)。

### 默认表单业务域与前置澄清（Agent 1.2.35）

用户说“生成／创建／新增学生表”时，默认指设计器表单，澄清不得推荐 MySQL、SQL 建表、Markdown 表格、Excel/CSV 或文件格式；只问当前表单项、名称／描述、校验、选项、组件、分组、布局和提交后联动等相关缺失信息。未支持的配置明确说明限制，不因方向属于表单业务就开放能力。

先前 append 仍保留公共意图集合，未命中 form_design 时可能进入公共表格生成及其前置问题。1.2.35 改用 SDK replace 声明只提供表单主意图集合，并将领域规则传入人设、委派、family、intent、Plan 和 Native Capability。仅凭 UI 中“需求分析／问题澄清”标题不能证明具体由哪一层产生问题；应核对本次 Run 的实际意图、输出策略和 PREPARE_STEP 是否已开始。`pipeline.step.aborted` 是另一路编译失败，不能将两者混为同一原因。

开发指南仅说明 replace 的注册／builder-local 支持，未承诺真实平台 Run E2E；本仓库使用 SDK 替身验证注册和业务等待链路，不能替代真实模型及消费端验收。上线检查三种动词都落在 form_design/design_form 和原表单 Pipeline，字段澄清进入原生 interrupt、回答后产生唯一提案；已明确字段不重复问、空表新增不要求创建实例、同名先澄清。若 Pipeline 前已出现域外问题，需平台修正其意图／Plan 澄清行为，不在 ai-chat 隐藏问题冒充修复，也不新增 SDK 参数。完整范围见 [Agent README](../specialized-agent-package/README.md#默认表单业务域1235)。

### 生成提案前补齐结构（Agent 1.2.36）

“选项组件必须包含至少一个 option”属于可补齐业务信息，1.2.36 将字段缺名称／类型、缺真实选项及不合法选项转为 `needs_clarification` / `clarificationKind=form_completion`，通过原生 clarification.request 逐题收集。无字段时先问一个字段名称再问组件类型；选项组件必须补足真实显示名和业务值，不提供空选项方案、不猜序号、不自动改成文本组件。原始新增选项组件及 options 更新动作也不能绕过此校验。

准备阶段冻结完整 IR，没有执行动作或可应用卡；回答只补当前槽位，整批编译成功才输出 ready 和原有确认卡。即使已回答过场景问题，最终生成遇到结构缺口也会继续原生澄清，不因方案或计划已确认就接受空 options。取消为 no_change；暂停／轮次耗尽／缺少 SDK 保留非执行 formCompletion；不开放“忽略必需选项稍后编辑”。此状态只供检查点保存，不能交给 Apply，不能套用旧 fieldClarification 恢复入口。

历史1.2.43（该 field_draft 执行链现已移除）修复已有画布的嵌套 field_draft：内部编译已返回“需要补齐性别”，但引导层要求 ready 并抛出 ValueError，平台适配层因此返回 form_proposal_validation_failed。现已在本地复现并修复为冻结整份 IR 后原生补齐；基线选项回答解决同字段 data_source 歧义，不重复问，其他组继续原分组流程。候选缺选项则只补该候选，仍需选择。姓名、性别、原插入位置与已有画布均保留，不输出部分提案。

用户已确认新增性别可采用男、女同名保存值；信息完整且单选组件获新增授权时直接生成，缺选项草稿仍提问，新单选性别无现存选项时可直接回答“男、女”。不推导 0/1 或 male/female，不覆盖已有编码／其他范围，不用于既有节点选项修改。该修复只改 Agent，沿用现有 clarification.request / request_group 和最终确认卡，无需新增 ai-chat 协议；真实模型、interrupt 恢复及宿主部署仍待联调。

本仓库只控制表单 Pipeline 内部的完整性校验及提问，不能修改平台先于该 Pipeline 展示的计划确认。真实 Run 需验收：直接生成合法提案无多余提问；三种选项组件缺值会等待原生 interrupt；回答不足继续提问，完整后仅交付一次最终提案；用户编辑后的最终 actions 仍由宿主复验 revision、结构、能力和完整候选状态。详见 [结构完整性](../specialized-agent-package/README.md#提案确认前的结构完整性1236)。

## 2.2 字段级槽位引导（Agent 1.2.17）

**历史状态机说明**：2026-12-22 已移除旧 `field_draft/fieldGuidance/fieldSelection` 执行链和四轮复核，仅保留当前组件工作流仍使用的原生题组、同题自定义文本及冻结类型校验。下文旧草稿／回退流程不是当前输入合同；当前实现见[字段级分组引导](../specialized-agent-package/README.md#字段级分组引导当前组件工作流)。本次未改 ai-chat 源码、最终 actions 或宿主 Apply，不宣称旧Run可恢复或已部署。

1.2.32 修复已有字段画布再次请求“新增一个字段”时，准备步骤因 field_draft.begin 类型或槽位不匹配而直接 `pipeline.step.aborted` 的问题。嵌套 Schema 与校验统一接受 form_fields/form_changes + 显式 append，以及可选 request_intent=field_change；不接受未知槽位或替换已有表单。合法草稿进入下面的原生分组澄清链路，完成前无执行动作或应用卡。旧日志将类型、模式和未知槽位合并为一句话，无法仅据该事件确认模型究竟输出了哪一种非法 begin；新诊断按具体字段区分。此修复仅在 Agent，需重新打包部署插件；实际平台 interrupt、SSE 与 ai-chat 问题板块仍需联调验证。

1.2.17 增加前置分类与一次修复：普通未分类澄清须先判定真实意图，字段新增缺草稿时修复成完整候选；上下文缺失或修复仍无效则失败，不发空选项字段问题。语义未定的候选可同时修改名称、控件及有依据属性，独立属性组保留；显式 unset 及整批复验防止跨控件残留被静默丢弃。修复在等待前完成，SDK 参数和平台事件均不变。

本仓库已实现：新增字段组合的冻结草稿、仅歧义槽位分组、候选 ID 到结构化 patch 的映射、整组原子合并和复验、直接字段编译、版本防旧答案、保留确认值与本轮回退。1.2.41 增加字段标题与类型的同组自定义表单；消费端渲染需要 ai-chat 配套实现，并非仅上传插件即可改变控件。完整业务结构及允许的槽位键见[字段槽位草稿](../specialized-agent-package/specs/actions.md#字段槽位草稿)。

真实平台 SDK 使用 `clarification.request/request_group`，支持 id/label/description 及 options_mode=tree 的 children/selectable；不支持自定义 payload/slot_key、条件表单、按钮布局、更新草稿事件或原生回退参数。本实现不向 SDK 增加参数：每题对应一个歧义槽位，Agent 内部检查点保存 patch。必须整组显式提交，不能仅提交第一题或把点击一个选项当作整组回答。用户题面不拼接 prefill/reason、内部槽位键或字段 JSON；外层流程大标题始终保留“问题澄清”。

点击“自定义”即在当前题下展开“字段标题”输入框和“字段类型”单选下拉框，一次确定当前整组。业务组 key 为 `field-<24hex>:v<1..4>:inline`，题 ID 为 `<组key>:g<原组号>`。semantics 题声明 tree/single，最多显示3条业务推荐，末项 `:custom` 为不可原生选择的父节点。其 children 为 `:custom:component:<类型标识>` 的可选冻结类型叶子。类型标识只含字母、数字、下划线，前端必须原样回传，Agent 在当前题查表恢复实际组件键，例如 `Input.TextArea`。推荐仍为 `:oN`，保留值为 `:keep`。类型仅来自本题真实授权，无默认值。标题为空或类型未选时不能提交。旧 `:custom:form:r` 的两题配对布局仅供既有记录。完整合同见[字段槽位草稿](../specialized-agent-package/specs/actions.md#字段槽位草稿)。

线上 `interrupt.waiting` 可在澄清外层返回 `allow_free_text=false` 和 `input_enabled=false`，同时在 `group.questions[]` 的子题返回 `input_enabled=true` 并省略 `allow_free_text`。ai-chat 对分组题优先读取该题的输入权限。题级 `input_enabled=true` 在未提供 `allow_free_text` 时足以识别文本入口。显式禁用和末轮限制仍生效。

已明确名称但只需选类型时，Agent 使用纯 control 组，key 为 `field-<24hex>:v<1..4>:types`；ai-chat 依该冻结身份把内部题组标题显示为“选择字段类型”，外层仍为“问题澄清”。每题由 Agent 提供真实名称，如“采购事项用什么类型？”“采购物品用什么类型？”，不再仅显示第1／第2个字段。该组仍为平铺题，不展开语义自定义的标题／类型双控件；所有名称、顺序与其他已确认配置保留。混合组的已知名称类型题也带字段名；模型按需求确定 control/semantics，前端不解析文案猜类别。

本轮同题自定义源码联调使用 Agent 实际生成的 single/mixed/multiple 三组请求，经 ai-chat runtime、真实 `FormClarification` 与公共 Input/Select 交互后，保留实际提交的原生 resolve answers，再交回原冻结宿主上下文编译。单个审批人、多字段推荐混合自定义、邮箱与审批人两字段均 ready，只消费原首组一次，不另发标题／类型组；字段名称、组件、位置和未涉及字段保留。界面历史显示业务摘要，并核对 320/430/720 宽度。该验证没有发送真实平台 resolve 或运行模型，不等于网络 Run、安装产物或线上已生效。

纯类型组另以采购五字段的实际请求驱动真实控件，核对“问题澄清／选择字段类型”层级、五个按名称提问的小标题和一次整组提交；将实际 round=4、原始五个 `:o0` 答案交回同一冻结上下文后编译为 ready。字段名称／业务 name、所选组件、原插入顺序及宿主原状态均保留，没有手工重绑题目身份或修订。该路径同样仅为源码与编译器联测，不代表真实模型已按 control 正确分类或线上部署完成。

历史记录：2026-12-02 本地 ai-chat 在 `src/runtime/fieldClarification.ts` 和 `FormClarification.tsx` 接入的是先提交推荐、再收标题／类型的两题同组布局，保留原生权限、轮次、取消、幂等及历史只读展示。当时已将 Agent 实际生成的题组经模拟 waiting 输入组件，核对 resolve answers，再交回 Python 编译为 ready 字段；该证据不代替本次同题交互的联测，也不证明实际平台或设计器已部署。1.2.42 进一步明确了外层流程“问题澄清”和内容区题组说明的层级；生效需更新 Agent 与配套 ai-chat 产物，宿主按实际入口重新打包安装并刷新；仅上传插件不能更新前端控件。

同日修正 ai-chat 外层标题被字段组说明覆盖的问题：`FormClarification.tsx` 的折叠头恢复固定“问题澄清”，“选择字段／自定义字段”仅作为内容区内的题组标题，整组显示一次并随内容展开收起。推荐、自定义的待确认、提交中、确认后及历史状态均已回归验证；标题／类型表单与真实答案提交保持原行为。此前生成的 `dist/form` 不包含本次标题修正，进入宿主前须从最终源码重新构建并更新安装产物。

按真实 interrupt 的 group.key、questions[].id、current_round 组装 resolve（外部接口的 answers 是数组，SDK handler 收到的 answers 是按题 ID 索引的映射）：

```json
{
  "action": "answer",
  "payload": {
    "kind": "group",
    "group_key": "<当前 clarification.group.key>",
    "round": 1,
    "answers": [
      {"question_id": "<题ID>", "kind": "selected", "selected_option_id": "<冻结选项ID>"}
    ]
  },
  "idempotency_key": "<本次提交稳定键>",
  "user_id": "<当前用户>"
}
```

answers 必须覆盖全部题目。推荐仍提交 kind=selected/selected_option_id；同题自定义提交 kind=text，text 由控件内部编码为精确的 `{schema:"form_field.custom.v1",title:"邮箱",typeOptionId:"<本题冻结类型ID>"}`，不向用户展示 JSON 或 ID，历史按本题类型 label 展示中文摘要。后端仅在对应 semantics 题解码并校验完整三键、版本及冻结类型，不接受额外配置。原生 group_key、round、interrupt_id、幂等和完整答案协议保持；自定义继续受 allow_free_text、input_enabled 和末轮限制，不能通过隐藏题或伪造答案绕过。普通配置 text 仍是“非必填”“请填写联系人姓名”等业务内容。模糊标题仅补问标题并保留已选类型，选项组件必要时另补真实选项（每行“选项名称=实际保存的值”）；不是一律免除后续业务澄清。Agent 确定性映射受限补丁，每项最多三次补问，不解释成任意属性或规则；所有请求统一 max_rounds=128。跨组件删除原选项另行确认。最终仍需生成提案与确认应用。

合并通过后另发一条原生复核题，用中文逐项列出字段名称、组件和已确认配置，询问是否生成提案，说明后续仍需确认应用；不展示 client_ref、name、component_name 或字段数组。操作为“按以上内容生成提案”“返回修改”“换一组推荐”。这些是独立操作，不属于字段槽位推荐；当前平台不能将其原生放置在同一 chip 卡外部工具栏，也不能撤销已经 resolve 的答案。Agent 的回退方式是用新版本问题恢复本轮合并前的字段与确认状态；重新生成是在冻结的真实候选池中换一组，保留已确认值，而不是重新调用模型创造候选。客户端只能回答当前真实等待题，不得对旧 interrupt 回放新控制值；未提交时的局部修改撤销由客户端负责。本轮最多四次分组修改，超限不交付动作。

缺少 request_group 的运行环境保留非执行 fieldGuidance，不串行退化逐槽位询问、不虚构 interrupt；消费端须提示当前环境缺少分组澄清能力。宿主快照或能力发生变化、回答缺组、选项身份/版本不符都会阻断；需新请求携带最新上下文。通过后的最终产物只含既有 actions 草稿，不含 fieldGuidance/fieldSelection，仍须另行编辑确认、宿主复验与 Apply。集成验收需实际平台恢复、group resolve、SSE 和 ai-chat UI；本仓库测试使用遵循文档签名的 SDK 替身，不代表这些外部能力已部署。

## 3. ai-chat 待办清单

### P0：属性勾选闭环

- [ ] 按 contractVersion 和 presentation.kind 校验并投影字段/属性卡片；只接收本次统一结构，未知协议、无效或错配 kind 不渲染，不尝试其他卡片兜底。
- [ ] 校验完整 JSON、状态、顶层 mode/actionVersion/actions、唯一 actionId、完整 payload、前置条件和依赖结构；普通修改 presentation 仅有 kind/title。
- [ ] 实现卡片标题、逐项复选框、全选/半选、应用按钮、换一换及状态提示。
- [ ] display.selectedByDefault 仅用于初始化；后续重渲染和重放不覆盖用户手动编辑或勾选。
- [ ] 将用户明确要求的操作与额外建议区分；额外建议默认不勾选。
- [ ] 每行对应一个完整语义操作；默认值模式和值、access 联动不能拆成独立叶子键勾选。
- [ ] 展示派生影响，例如“必填，同时开启显示和编辑”；展示继承值与局部覆盖的区别。
- [ ] 按 actionId 勾选；字段 clientRef 仍是新节点身份。直接编辑唯一 actions 草稿，提交 `{proposal: 最终已编辑且已选择的提案}`；不另附 selectedClientRefs、selectedChangeIds、selectedActionIds 或 edits。
- [ ] 空选择时禁用应用；应用过程中防重复点击；失败后保留选择和具体错误。
- [ ] dependsOn 引用本批其他 actionId，无环或悬空依赖；新节点引用须依赖在前创建动作。依赖缺选明确阻止，不静默代选。删除建议后复验引用、依赖与位置；下标子集仅在整批纯新增、显式 root index 连续且可证明独立时重算，其他复杂位置子集拒绝或重新生成。
- [ ] 同节点同属性的互斥设置阻止应用；不能采用最后一项覆盖来掩盖冲突。
- [ ] 应用回执成功后显示实际结果及“尚未保存”；保存状态由宿主真实回执驱动。

### P0：流式接收与生命周期

- [ ] 流式阶段显示进度；完整提案到达前不提供可执行卡片。
- [ ] 接收 `form.proposal.completed` 完整载荷；若平台只交付标准步骤完成事件，接入等价最终 output 通道。
- [ ] 两个通道同时到达时去重；同一 `proposalId` 的内容指纹不一致时拒绝覆盖。
- [ ] SSE 重连按事件 ID 去重；取消、截断、失败不产生可应用结果。
- [x] 2026-11-26 ai-chat 本地源码：`shared.form-create-confirm` 与 `shared.form-change-confirm` 的“重新生成”共用 `context.onRegenerate()`，先清空末轮全部 AI 内容并使旧卡失效，保留原问题和此前历史，以原请求快照发送 `retry_last_turn: true`；不读取最新上下文、不追加用户消息，失败保持清空。同次受理未知请求使用原幂等键恢复；仅末轮终态且原快照仍在内存时开放。其他组件需自行接入，清空聊天不撤销画布，宿主仍须复验原 revision。源码接入不代表发布或部署。
- [ ] 卡片目标固定为生成时的节点，不随用户切换选中组件而改变。
- [ ] 已应用提案不能换一组动作子集再次执行；希望应用剩余项时基于新 revision 生成新 proposalId。

### P1：其他意图

- [ ] 查询卡片只读展示存储值、有效值、来源和读取时 revision，不带修改按钮。
- [ ] 澄清交互支持目标选择、属性含义选择、规则参数补充，并绑定待澄清请求。
- [ ] 复制属性展示来源、目标、兼容性和拟复制值，不复制组件身份信息。
- [ ] 重置卡片逐项列出恢复值、删除局部覆盖及保留内容，不使用含糊的“一键全部重置”。
- [ ] 撤销入口绑定具体应用事务，显示可撤销状态；不按历史聊天文字构造反向补丁。

## 单行文本关联字段两轮澄清接入

首期Input流程本轮已按用户要求扩展到真实meta含该属性的22类组件，包括明确恢复的Input.TextArea，名单见[公共关联规则](../specialized-agent-package/specs/properties.md#选择关联表单字段)。仅PC Flow已有顶层字段设置、改绑及clear解除；新增关联、清单外组件、copy/reset/unset、监控和公式仍不开放。此节更新下方历史relatedField待办范围，其他未验收项不改为已完成；本轮ai-chat无需源码修改。

- **Agent**：先从本轮完整最新currentSchema收集真实来源，使用第一轮原生“问题澄清”固定sourceNodeId；再调用公开HTTP门面读取固定getType配置目录，用第二轮原生澄清选具体字段。来源为form/document/process/person/department，不按同类首个来源猜绑定，不读取业务记录。目录和冻结回答按当前Run内部检查点恢复，网络context和普通文本恢复不继承远程目录授权。
- **地址与认证**：复用 `service_config.base_url` 和 `request_token`，不新造host-bound工具、Secret或浏览器回调。开发网关使用真实业务代理target装配平台后端可达基址，线上使用既有浏览器origin适配；业务Authorization传原令牌，禁止重定向。令牌及基址不写模型输入、检查点或最终提案；浏览器能访问代理不表示平台后端能访问浏览器localhost。
- **ai-chat**：继续复用既有FormClarificationCard、原生中断／恢复和回答状态；第一轮回答后展示第二轮，不在resolve提交字段目录或新context。最终确认沿原“配置项／变更前／变更后”表格，以 `display.property.valueFormat.kind="related-field"` 通用投影真实来源标题和目录label；旧来源或名称不能唯一确定时如实说明，不展示内部ID或JSON。不新增组合选择器、搜索／分页，不修改唯一执行payload或Apply协议。
- **设计器**：正式目录为22类目标分别开放relatedField set／clear、专用related-field.v1，每个执行定义的componentName仅限自身原始类型，getType.type同源不转别名。入库不是配置锁，显式节点／属性锁优先。Apply异步重读真实来源目录，复验最终草稿的固定身份、before、revision和字段，在副本中原子双写节点relatedField与根relatedFields；改绑清理该目标旧映射、保留无关映射和兼容数据，旧来源歧义不猜。全部成功后一次提交、一步撤销，保存独立。
- **交付契约**：仍为一条form.apply_property_change，set value只含来源节点、relatedType、目标真实componentName、目录字段及适用外部表单ID／真实label；各身份最多200字符、目录label最多1000字符，与正式执行定义一致。clear无value并删除绑定，不写null或{}；仅根残留时仍可清理，整份候选无变化才no_change。Agent候选模拟与宿主使用相同根目标匹配，保留无关条目、拒绝重复占用和旧来源歧义；根label是目标标题，与局部目录label不同。同批删除或改写来源、目录失败／不完整、明确要求冲突、授权及候选失败均拒绝，不静默换源或返回部分绑定。

本轮扩展验证：真实设计器37类／720条语义的正式执行定义与四模式profile已同步，两个`sync_component_contracts.py --check`通过。设计器8套核心302通过，9项默认外部Agent路径skip；指定实际Agent路径的Python→controller 22类联测全部通过（另32项按筛选未运行），覆盖每类set／改绑／clear、preview与Apply独立目录读取、原子双写、幂等、undo／redo和保存分离。PC Renderer关联运行时既有12项、designer类型检查与构建通过。Agent核心验证结果见包README；平台真实模型／业务服务与部署未验收。

Input首期历史验证：正式设计器执行定义与四模式profile已同步并通过`sync_component_contracts.py --check`；Agent定向核心190项通过，另新增／转换／既有画布39项通过，关联回归包含两轮暂停恢复、单次模型及HTTP、清空无需读取、根残留、旧来源歧义、目录与权限拒绝。ai-chat展示7项与本轮原生两轮路径3项通过，typecheck及build:form通过；完整澄清套件另2项失败已在隔离未改HEAD复现，全仓格式检查仅2份未改文档告警，未顺手修改。设计器引用／提案／定义／profile定向118项及配对Python profile 5项通过；现有`property-agent.integration.test.ts`按`真实生产profile编译关联`筛选的Python→controller联测1项通过、32项未选中跳过，覆盖set／改绑／clear、Apply独立目录读取、幂等、原子双写、一步撤销／redo及savedSchema不变。designer类型检查及构建通过；app构建仍被未改`dsh-preview-renderer.tsx:239`类型错误阻断，旧AgentChatPanel测试另有14项失败，未为本次恢复旧入口。平台真实模型、HTTP装配、生产身份／网关、真实浏览器、安装发布与部署仍须验收。不以预览或本地源码声称线上生效。值结构与限制见[文本规则](../specialized-agent-package/specs/components/text.md#选择关联表单字段首期接入)。

## 4. 表单设计器宿主待办清单

### P0：上下文和机器可读属性目录

- [ ] 每轮提供最新 `currentSchema`、`target.schemaId`、`target.revision`、`selection.nodeId`。
- [ ] 提供节点组件类型、保存状态、系统字段限制、Flow/Grid、设备和实际可写能力。
- [ ] 将属性清单转为机器可读注册表：语义属性、别名、类型、枚举、范围、长度、写入条件、默认值、清空/重置方式、处理器 ID。
- [ ] 区分新增属性和已有组件修改能力；`name`、`identifiers` 不列为已有字段修改能力。
- [ ] 能力目录带 `catalogVersion`；应用时版本不一致则要求刷新，不继续使用旧语义。
- [ ] 提供属性存储状态和解析后的有效值；局部键缺失不能与 false、null、空字符串混淆。
- [ ] 白名单缺失或属性未知时默认拒绝，不能把未声明当成无限制。

### P0：统一语义属性执行器

- [ ] 实现 `form.apply_property_change`，按组件、语义属性和 operation 分派到注册处理器。
- [ ] 普通标量验证类型、有限数值、枚举、范围、字符串长度；不能从 defaultProps 的 typeof 推断完整类型。
- [ ] 权限复用 `applyAccessToggle`：required/edit/display/disableManualEdit 映射到 access，并同步必要兼容字段。
- [ ] 默认值复用 paired helper；设置时维护模式和值，清空时显式删除无效静态值。
- [ ] 文本长度以 `textLengthLimit` 语义成组维护 `showLimitHint` 和 `textMaxLength`。
- [ ] 下拉默认值同步 `options.dataSource[].activeKey` 与 `defaultValue`，检查值存在、启用状态和单选约束。
- [ ] 选项编辑保留 primaryKey、业务 value、目录及父子关系，删除前执行引用检查；未完成前保留已保存字段禁止 AI 修改的限制。
- [ ] 日期仅在 format 真正改变时执行派生更新；普通描述修改不得重置 placeholder。
- [ ] 日期时间范围按 source 规范化分支；验证引用、同类字段和上下界。
- [ ] relatedField 专用处理器同步节点绑定和表单 relatedFields；缺少远程元数据时不开放。
- [ ] `unset` 恢复局部布局继承；`clear` 与 `reset` 按属性分别实现，不能统一写 null/0/false。
- [ ] 严格执行保存锁和布局条件；条件属性基于整批最终候选状态验证。
- [ ] 展示预览和实际应用复用相同处理器；预览在副本上运行，不修改真实 Store。

### P0：目标、并发、事务和回执

- [ ] 恢复并完成实际 schemaId/baseRevision 比较；不能只校验字段存在而跳过比较。
- [ ] revision 覆盖相关本地编辑，不仅是服务端保存版本；手工修改、撤销、重做也推进 revision。
- [ ] 应用时按固定 nodeId 定位并验证 componentName；不重新绑定当前 selection。
- [ ] 校验 action.preconditions.before 及处理器读取的前置状态，复制时复验来源；继承有效值变化同样需要识别。
- [ ] 不把生成时校验视为编辑后授权；重新验证最终草稿的能力、payload、依赖、引用、动作顺序与位置，在 Schema 副本上执行并验证最终候选，通过一次比较并提交写 Store。
- [ ] 验证失败整批不提交，以 actionId 关联具体错误；不出现半批成功。
- [ ] 一批应用产生一个撤销帧，并记录实际联动修改和事务 ID。
- [ ] 幂等绑定 applyRequestId 与请求指纹；同键同请求重试返回原回执，同键不同请求拒绝。
- [ ] 将 proposalId 标记为已消费；更换动作子集或编辑载荷重放旧提案也拒绝。
- [ ] 提供实际已应用动作标识、新 revision、派生修改、unsaved 状态、撤销事务 ID 及新增 clientRef 到真实 ID 的映射；回执字段以宿主实际通道实现为准。
- [ ] 接入现有保存链路，保存成功后以真实 Schema 和版本回读更新上下文。

### P1：规则、联动、查询、复制与撤销

- [ ] 查询走真实快照解析器，返回 source=local/inherited/default 和 resolvedValue。
- [ ] 内置校验优先复用 format、必填、上下界等配置；独立规则建立稳定 ruleId 和受控类型。
- [ ] 明确规则新增/替换/删除、提示文案、组合关系、重复规则处理和后端校验边界。
- [ ] 条件联动采用受控 AST 和真实字段引用，禁止执行模型生成的 JS/eval 字符串。
- [ ] 定义严格大于/大于等于、小数精度/输入校验的差别；宿主无表达能力时返回不支持。
- [ ] 唯一性字段配置不依赖查重服务；真实唯一性检查接入后才宣告运行时校验支持，不因 isUnique=true 就声称后端约束已生效。
- [ ] 复制校验源和目标快照、组件兼容性及引用迁移；跨表单能力未接通前明确拒绝。
- [ ] 重置排除 ID、name、identifiers、业务绑定及受保存锁保护的属性，范围必须可预览。
- [ ] 撤销基于真实事务历史；后续修改存在时使用宿主历史规则，不盲目执行旧反向补丁。

## 5. Agent 侧配套待办

- [ ] 将意图拆为 query/set/clear/unset/reset/copy/rule/linkage/undo，允许一句话含多项操作。
- [ ] 将“必添”等别名归一化为已注册语义属性；歧义依上下文澄清，不只依赖关键词。
- [ ] 使用宿主真实节点和选项 value，目标重名、不存在或 selection 为空时澄清。
- [ ] 值转换保留组件语义：文本默认值“1”为字符串，数字默认值为有限 number，0 是合法值。
- [ ] 不虚构 width、disabled、maxLength、labelAlign 或 rules 等当前组件未声明的字段。
- [ ] 只生成既有受控 IR；编译器生成稳定 actionId、动作依赖及 display；不生成并列 changeId/展示业务数据副本。
- [ ] preconditions.before 从快照读取；目标新值仅保留在 payload，派生说明在 display.effects；不输出 after，预览不能冒充宿主最终候选校验。
- [ ] 缺少动作、复合处理器或规则运行时能力时返回 unsupported；需要用户决定时返回 needs_clarification。
- [ ] 保留查询专用只读结构；查询成功不能伪装成 no_change 或可执行修改提案，撤销也不能进入普通确认卡。
- [ ] 增加七组件、口语、歧义、错误值、依赖、重置、规则和回执相关回归用例。

## 6. 属性语义与底层 Schema 映射

| 语义属性 | 示例值 | 宿主执行效果 |
| --- | --- | --- |
| placeholder | `"请输入说明"` | 设置 props.placeholder |
| description | `"填写申请原因"` | 设置 props.extra |
| descriptionDisplay | `"text"` | 设置 props.extraType；检查布局覆盖 |
| required | `true` | access helper 更新权限联动和兼容 required |
| defaultValue（Input） | `{mode:"custom",value:"1"}` | 成对设置 defaultValueConfig/defaultValue |
| titleHidden | `true` | props.hideTitle=true |
| titleAlign | `"left"` | props.textAlign=left；unset 删除局部键恢复继承 |
| titlePosition | `"top"` | props.labelPosition=top；unset 恢复继承 |
| size | `"large"` | props.size=large，不写控件内部 middle |
| textLengthLimit | `20` | showLimitHint=true、textMaxLength=20 |
| formatValidation（Input） | `{format:"phone",message:"请输入手机号"}` | format=phone、formatMessage；不凭空生成 rules 数组 |

这张表定义建议的语义标识，完整范围仍由注册表决定。SelectSingle、SelectMulti 的默认值需要各自的联合类型，不能复用 Input 默认值结构直接写入。

操作含义：

| operation | 含义 | 示例 |
| --- | --- | --- |
| set | 设置语义值，必须有 value | size=large |
| clear | 清空内容或停用配置，由处理器定义 | 默认值模式设为字符串 undefined 并清静态值 |
| unset | 删除允许删除的局部覆盖 | 删除 textAlign，恢复表单继承 |
| reset | 恢复注册表定义的默认或继承 | size 恢复 medium |

clear/unset/reset 不携带 value。标题不能清空；已有字段 name 不能修改或清空。JSON 中不使用 JavaScript undefined，null 仅允许用于明确声明可空的语义。

## 7. Agent 最终输出 JSON 示例

以下是最终 output 的完整信封，不是输入 IR。示例假定目标、能力、动作版本和 before 均由真实宿主快照确认；不表示示例组件或属性在任意宿主都可执行。输入 plan_items、result_kind 和 slots 不因本次输出调整而变化。

### 7.1 字段新增

在当前根列表第 2 个下标插入“监护人”，保留已有组件。本例协商 form_change_actions.v1；schemaVersion 仍仅是画布元数据。

```json
{
  "form_proposal": {
    "protocol": "form-agent.v1",
    "contractVersion": "form_change_proposal.v1",
    "proposalId": "proposal-field-001",
    "requestId": "request-field-001",
    "status": "ready",
    "target": {"schemaId": "form-example", "baseRevision": "rev-10"},
    "summary": "在学号后新增监护人。",
    "mode": "append",
    "actionVersion": "form_change_actions.v1",
    "actions": [
      {
        "actionId": "add-field-001",
        "action": "form.add_component",
        "payload": {
          "clientRef": "guardian",
          "componentName": "Input",
          "props": {"label": "监护人", "name": "guardian", "required": false},
          "target": {"kind": "root", "index": 2}
        },
        "dependsOn": [],
        "display": {"selectedByDefault": true}
      }
    ],
    "presentation": {"kind": "shared.form-change-confirm", "title": "新增字段建议"}
  }
}
```

动作顺序确定。字段 IR 默认追加由编译器转成明确 root index，位置为最后字段之后、尾部非字段之前；原始 root 动作无 index 才是物理根列表末尾。多个新增按执行后列表下标递增，不能重复同一锚点导致顺序颠倒。

删除已有字段也使用 `shared.form-change-confirm`：Agent 输出默认选中的 `form.remove_component` 动作，消费端按固定节点 ID 读取真实快照展示名称和类型，纯删除卡仅提供“删除”。取消勾选或显示卡片不改画布，点击后仅提交所选 actions；宿主复验并原子删除，成功回执提示未保存并支持撤销。当前本地设计器处理器仅开放已注册的普通顶层字段，拒绝系统字段、容器、失效/歧义目标及最终候选中的业务引用，并清理 Flow/Grid 画布位置、草稿和失效选中态。此说明不代表已部署到平台。

引用本批新节点的后续受支持动作，dependsOn 必须包含创建动作 actionId，clientRef 不作为勾选 ID。取消创建动作后不可静默保留其依赖。整批纯新增且显式 root index 连续为 2、3 时只选后者，须证明序列独立再重算为 2；混有其他位置/引用影响、复杂位置或无法证明时拒绝该子集并要求重生成。删除建议是改草稿，删除已有画布节点是 form.remove_component，两者不能混用。

### 7.2 属性修改

修改“申请说明”的占位提示并恢复标题对齐继承。before 从生成快照读取；set 的唯一新值在 payload.value，unset 无 value。用户可取消第二项或直接编辑第一项 payload.value，再提交同一草稿。

```json
{
  "form_proposal": {
    "protocol": "form-agent.v1",
    "contractVersion": "form_change_proposal.v1",
    "schemaVersion": "1.1.0",
    "catalogVersion": "component-properties.v1",
    "proposalId": "proposal-property-001",
    "requestId": "request-property-001",
    "status": "ready",
    "target": {"schemaId": "form-example", "baseRevision": "rev-10"},
    "summary": "调整申请说明字段的属性。",
    "mode": "append",
    "actionVersion": "form_change_actions.v1",
    "actions": [
      {
        "actionId": "action-placeholder",
        "action": "form.apply_property_change",
        "payload": {
          "nodeId": "field-example", "componentName": "Input",
          "property": "placeholder", "operation": "set", "value": "请输入申请说明"
        },
        "preconditions": {"before": {"exists": true, "value": ""}},
        "dependsOn": [],
        "display": {"selectedByDefault": true}
      },
      {
        "actionId": "action-align",
        "action": "form.apply_property_change",
        "payload": {
          "nodeId": "field-example", "componentName": "Input",
          "property": "titleAlign", "operation": "unset"
        },
        "preconditions": {"before": {"exists": true, "value": "right"}},
        "dependsOn": [],
        "display": {"selectedByDefault": false, "effects": ["有效对齐方式由表单配置决定"]}
      }
    ],
    "presentation": {"kind": "shared.form-change-confirm", "title": "属性修改建议"}
  }
}
```

### 7.3 共同约束

- schemaVersion 只作可选画布元数据；actionVersion 才是动作版本。新建使用 form_agent_proposal.v1，已有表单字段/属性修改使用 form_change_proposal.v1，只读查询使用 form_property_query.v1，不引入旧新结构双解析。
- 每行对应一个完整语义动作，以 actionId 勾选；复合语义的底层联动效果封装在处理器内，不另生成叶子动作或展示 items。
- dependsOn 引用本批其他 actionId，唯一且无环；引用本批新节点须依赖在前创建动作。任何选择/编辑后都复验依赖、引用、顺序及最终候选，不静默补选依赖。
- preconditions.before 表示原语义存储状态，exists=false 无 value；继承有效值与本地覆盖分开解析。copy 的来源身份、权限、来源快照也需复验，payload.value 是唯一拟写入值。
- display.effects 只解释派生影响，不能放执行表达式、after 或第二份目标新值；派生效果不能代替真实处理器校验。
- 非 ready 没有执行动作或可应用确认卡。needs_clarification 提供 question/choices，unsupported 提供原因，no_change 表示请求已满足。
- 查询保留 component_property_query、readOnly/items 且无 actions；撤销使用真实事务的 component_property_undo 专用展示与顶层动作。二者不受普通确认 kind/title 限制，也不转为普通确认卡。
- 生成校验不授权编辑后草稿；宿主新解析、完整语义校验和执行器完成前不得宣称支持。本仓库不修改宿主，不新增平台 API 或事件。

## 8. 流式交付约定

保留原最终业务事件名及载荷键；proposal 位置放第 7 节信封中的 form_proposal 内层对象，不再套 form_proposal、不追加 component 或第二份提案。

```json
{
  "event": "form.proposal.completed",
  "eventId": "event-property-001",
  "data": {
    "block_id": "form_proposal",
    "title": "组件属性修改建议",
    "status": "ready",
    "proposal": {}
  }
}
```

这里的空对象仅为位置说明，生产事件必须包含完整 proposal。eventId 可以位于平台 SSE 的 id 字段，按实际传输协议统一，不要求平台同时重复包装 event 字段。

原始 token 不直接当成卡片 JSON 使用，片段完整前不提供可执行卡片。完整文本 JSON、`specialized_state.update` 快照、标准 `pipeline.step.output.completed` 的 content/output、自定义业务事件及历史回放共用同一提案校验和去重；`form_proposal_generation` / `form.proposal.generate`、现有事件键与顺序保持不变，不新增逐字段事件。每个逻辑载荷仅含一次完整 proposal，多通道到达按 proposalId 去重，渲染不触发应用。平台业务事件透传、持久化、重放和断线补发仍需联调验证。

## 9. ai-chat 应用请求

用户将第 7.2 节占位提示改为“请说明申请原因”，并只选择该动作后，业务正文为：

```json
{
  "proposal": {
    "protocol": "form-agent.v1",
    "contractVersion": "form_change_proposal.v1",
    "schemaVersion": "1.1.0",
    "catalogVersion": "component-properties.v1",
    "proposalId": "proposal-property-001",
    "requestId": "request-property-001",
    "status": "ready",
    "target": {"schemaId": "form-example", "baseRevision": "rev-10"},
    "summary": "调整申请说明字段的属性。",
    "mode": "append",
    "actionVersion": "form_change_actions.v1",
    "actions": [
      {
        "actionId": "action-placeholder",
        "action": "form.apply_property_change",
        "payload": {
          "nodeId": "field-example", "componentName": "Input",
          "property": "placeholder", "operation": "set", "value": "请说明申请原因"
        },
        "preconditions": {"before": {"exists": true, "value": ""}},
        "dependsOn": [],
        "display": {"selectedByDefault": true}
      }
    ],
    "presentation": {"kind": "shared.form-change-confirm", "title": "属性修改建议"}
  }
}
```

业务正文中的 proposal 只含最终已编辑且已选择的草稿。display.selectedByDefault 仅用于初始 UI 状态，最终 actions 是否包含该动作才表达选择。禁止另传 selectedClientRefs、selectedChangeIds、selectedActionIds、edits 或原始动作副本。不可只改文案后仍提交未编辑原动作；也不要求用户手动编辑后再次调用模型生成提案。

已交付的属性前端接口直接调用 `bridge.apply({proposal, applyRequestId})`；applyRequestId 与 proposal 并列传给 bridge，不进入 proposal，不是一份选择数据。它是宿主 Apply 的独立幂等键，与 /invoke 幂等键无关，不新增平台 API/header。幂等指纹必须绑定最终草稿，不能只绑定原提案或 proposalId。前端读取真实 context 的 formDraftCapabilities，不虚构宿主声明。

没有 register 调用或提案预注册前置要求；宿主须直接校验 apply 收到的最终草稿，内部消费/幂等记录不构成第二套前端登记协议。需要实现的执行顺序为：

1. 解析最终 proposal，检查协议、状态、唯一 actionId、非空动作和展示路由，固定原目标、baseRevision、动作身份等不可由普通值编辑改变的元数据。
2. 检查独立 Apply 幂等键及最终请求指纹；同键同请求返回原回执，同键不同请求拒绝。拒绝已被替换或消费的旧提案换子集重放。
3. 检查 schemaId/formId 等固定目标和 baseRevision 与当前画布一致，校验动作版本、真实能力、目录版本、保存锁及布局设备条件。
4. 按真实 nodeId 定位，复验组件类型、preconditions.before 及复制来源。用户编辑只改变受允许的 payload 值，不能改写 before 以绕过并发检测。
5. 按数组顺序验证完整依赖和受控引用；取消项不得留下悬空 clientRef。下标相关子集仅在整批纯新增、显式 root index 连续且可证明独立时重算位置；其他复杂位置或无法证明保持原意的子集拒绝或重生成，不静默代选。
6. 在副本上运行受支持的属性、选项、转换或其他动作处理器，验证完整最终候选、互斥条件、引用与实际派生影响。类型转换不能靠 UI 猜迁移结果；缺少处理器明确拒绝。
7. 提交前再次比较 revision，全部成功后一次原子写 Store、推进 revision，生成一个实际历史帧与事务 ID。任一步失败整批不提交。
8. 记录实际请求的幂等回执和提案消费状态，向聊天及下一轮 Agent 上下文同步真实结果；保存仍走现有设计器链路。

以上是本次未修改宿主必须完成的接入要求，不能以 Agent 生成成功或 ai-chat 已展示卡片替代。

## 10. 宿主回执

已交付的属性前端 bridge 按 appliedActionIds 识别实际应用的动作，不使用独立 changeId，也不需要 register。下例列出该回执标识及宿主接入所需的事务信息；事务详情和错误码仍须宿主实际实现，不表示平台新增事件或现有宿主已经提供全部字段。回执实际差异来自宿主处理器，不能由 Agent 输出提前伪造。

### 10.1 应用成功

```json
{
  "status": "applied",
  "proposalId": "proposal-property-001",
  "applyRequestId": "apply-property-001",
  "appliedActionIds": ["action-placeholder"],
  "schemaId": "form-example",
  "previousRevision": "rev-10",
  "revision": "rev-11",
  "transactionId": "transaction-property-001",
  "unsaved": true,
  "actualChanges": [
    { "nodeId": "field-example", "operation": "set", "path": ["props", "placeholder"], "value": "请说明申请原因" }
  ]
}
```

actualChanges 是宿主计算的实际差异；未改变的路径可以省略。此示例不是 JSON Patch，也不是 Agent 可任意发送的写入接口。完整 Schema 通过宿主最新上下文同步。

### 10.2 版本冲突

```json
{
  "status": "conflict",
  "proposalId": "proposal-property-001",
  "applyRequestId": "apply-property-001",
  "errorCode": "REVISION_CONFLICT",
  "expectedRevision": "rev-10",
  "actualRevision": "rev-12",
  "message": "画布已发生变化，请刷新组件状态后重新生成建议。",
  "appliedActionIds": []
}
```

其他建议错误码：TARGET_NOT_FOUND、COMPONENT_TYPE_MISMATCH、PROPERTY_UNSUPPORTED、VALUE_INVALID、PROPERTY_LOCKED、DEPENDENCY_UNSATISFIED、BEFORE_MISMATCH、CATALOG_VERSION_MISMATCH、PROPOSAL_CONSUMED、IDEMPOTENCY_CONFLICT。除 revision conflict 外可返回 rejected，并附 actionId 和具体原因；无法安全重算位置的子集也应明确说明并整批拒绝。错误码是接入建议，不表示宿主已经提供。

## 11. 如何改变画布 Schema

第 9 节只提交用户改过值的占位提示动作，因此宿主验证后：

- 将目标节点 props.placeholder 设置为“请说明申请原因”，而非原建议值。
- 标题对齐覆盖不删除，因为该动作没有出现在最终 actions。
- 节点 id、props.name、identifiers、选项身份、其他属性、字段和布局均保留。

宿主在 Schema 副本上递归查找 nodeId，按当前支持的布局和节点范围执行。children 中的字段只有在目录明确声明支持时才允许编辑；能递归定位不等于已经支持容器或 Grid 编辑。提交 Store 后，画布和属性面板通过现有订阅刷新，不操作 DOM，也不使用聊天展示字段替换整份 Schema。

## 12. 验收清单

- [ ] 七组件的合法标量修改与属性面板得到一致结果；非法类型、范围和枚举被拒绝。
- [ ] “必添”“不能为空”“提示文字”等口语映射正确；“大一点”“加个规则”等歧义进入澄清。
- [ ] 字段、属性均从唯一 actions 草稿展示；手动编辑后应用真实编辑值，仅执行最终包含的动作，无重复 fields/items/changes/result/validation 或选择 ID 副本。
- [ ] set/copy 唯一新值在 payload；clear/unset/reset 无 value，before 保留原状态，无 after；不存在、false/null/0/空串不混淆。
- [ ] 仅应用勾选项，未选择项及所有无关配置保持不变；actionId 与 clientRef 身份用途不混淆。
- [ ] 新节点引用依赖创建动作；缺选依赖、悬空引用阻止提交且不静默代选。仅整批纯新增、显式 root index 连续且可证明独立时可为部分选择重算下标，其他复杂位置子集拒绝。
- [ ] 必填与可见/编辑联动一致，默认值模式和值原子更新。
- [ ] showLimitHint/textMaxLength 成组生效，关闭长度限制语义明确。
- [ ] 数字默认值 0、文本默认值“1”、日期/时间格式和下拉默认项得到正确处理。
- [ ] 日期只改描述不影响自定义占位提示；保存锁无法绕过。
- [ ] unset 恢复继承，reset 与关闭功能不同；JSON 丢失 undefined 不影响清空语义。
- [ ] 空选择、依赖缺失、互斥修改、节点删除、组件变更均阻止整批应用。
- [ ] 生成后画布手工修改、撤销或重做推进 revision；仍有实际内容差异的旧提案触发 conflict。纯属性提案仅在完整存储内容恢复为发送快照且保存基线未替换时允许复验继续应用，字段/混合仍严格 revision；卡片内编辑仅更新草稿，原 baseRevision/before 不改写。
- [ ] 重复点击、网络重试、双完成事件、SSE 重放不重复执行。
- [ ] 换一换后旧卡片不可应用；同提案不能分多个子集反复应用。
- [ ] 一次应用可按宿主历史规则一次撤销；保存并重开后属性和运行效果一致。
- [ ] 查询保持 component_property_query 的 readOnly/items，无 actions、不修改 Schema；撤销保持 component_property_undo 专用展示与顶层动作，不进入普通确认卡。
- [ ] 不支持的规则、联动、转换处理器或布局明确返回不支持，编辑后草稿重新校验能力、before、依赖、引用、顺序和最终候选，不能借生成时校验绕过。
- [ ] 真实查重、公式执行、关联字段等外部依赖能力只有联调通过后才声明；isUnique/uniqueMessage 的字段配置能力由实际目录和处理器授权，不绑定查重服务。

## 13. 推荐交付顺序

1. **P0-A：目录与执行器。** 注册表、上下文、权限/默认值/标量处理器、校验、revision、事务。
2. **P0-B：卡片闭环。** 新输出契约、完整事件、勾选应用、幂等、回执、撤销帧和保存回读。
3. **P1-A：查询与恢复。** 只读查询、clear/unset/reset、兼容属性复制。
4. **P1-B：复杂规则与联动。** 稳定规则标识、受控条件结构、公式、关联字段及远程校验。

每个阶段仅声明已完成并验证的能力；不要一次将清单中所有属性都标记为可执行。

## 14. Agent 升级后设计器的维护流程

Agent、ai-chat、宿主分别升级，不能用 Agent 包版本替代能力协商。所有已有表单修改使用 form_change_proposal.v1 / form_change_actions.v1；保留成组属性语义与 stored 快照校验，不再输出旧可写契约。

| 更新内容 | 设计器需要做什么 | ai-chat 需要做什么 |
| --- | --- | --- |
| 同义词、错别字、提示词优化，输出契约不变 | 通常无需改代码，使用真实 context 回归旧案例 | 通常无需改代码，确认完整事件仍能解析 |
| 已有执行器对应的新属性或新组件 | 核对类型、范围、锁、布局、继承/默认/清空语义；通过测试后纳入目录和节点授权 | 确认中文展示、选中项与动作映射支持该语义 |
| 新复合属性或派生效果 | 先实现专用处理器、语义读取、预览与事务验证，再声明 capability | 从唯一 payload 与已支持的处理器派生展示，不另造 after 或第二份新值 |
| 新动作、新卡片、破坏性协议变化 | 新增分派/执行与能力校验，未知动作拒绝；本次不维护旧输出兼容路径 | 同步升级解析器、组件与 SDK 导出，未知版本不执行 |
| 规则、公式、远程校验、关联数据 | 接通真实运行时与服务、校验引用及权限后才开放 | 展示实际结果，不把提案生成当成规则已经生效 |

### 发布和验收步骤

1. 对比 Agent 输出契约、属性语义、动作版本及上下文字段变化；目录只包含当前宿主可执行的能力。
2. 有语义变化时同步处理器与解析值。`resolvedProperties[nodeId][property]` 使用 `stored`、`resolvedValue`、`source`；before 与 stored 一致，不能从显示值倒推原始配置。
3. 人类说明与机器条件分开：中文条件说明使用 `conditionDescriptions`，`conditions` 只允许依赖映射，不能把说明数组送给 Python 编译器当条件。
4. 更新 Agent 包并发布到目标平台；若 ai-chat 公共 API 变化，设计器必须安装含实际运行代码与类型的新 SDK，不能只强制断言类型。
5. 本地联调允许使用工作区内 vendor tarball 和 file 依赖；这不是 Registry 发布。正式部署若采用公司 Registry，发布已验证版本后再替换依赖引用并更新锁文件。
6. 自动验证真实 context → 生产 Python 编译器 → 完整流式事件 → 卡片勾选 → 真实 Store/回执 → 下一轮新 context；至少包含手工编辑冲突、重复应用、未勾选不改、clear/reset/unset、撤销及新建字段路径。
7. 单独验证保存回读；`applied + unsaved=true` 不能显示“已保存”。更新宿主能力目录和版本后，旧提案必须重新检查 revision、目录与前置状态。

不支持的 Grid、移动端、独立规则或外部服务应保持不支持；不要为了兼容新 Agent 提示词而直接扩充白名单。


### 动作版本隔离

空表替换使用 1.0／1.1；增量按动作协商 form_change_actions.v1／v2／v3。撤销保留独立 form_property_actions.v1 授权。版本来自本轮 profile 及收窄限制，不回退网络顶层。schemaVersion 仅是可选画布元数据。

## 端与布局模式（2026-11-27）

网络上下文仅使用 `canvas.deviceMode`（`pc` / `mobile`）与 `canvas.layoutMode`（`flow` / `grid`）；宿主将源 `deviceType` 映射到 deviceMode。未提供、null、空字符串或纯空白分别默认 pc、flow；显式非法类型或值返回 unsupported（INVALID_DEVICE_MODE / INVALID_LAYOUT_MODE），不读取旧 device，也不从 schema.grid 是否存在猜测模式。currentSchema.layoutMode 明确声明时必须有效并与规范画布布局一致，否则 LAYOUT_MODE_CONFLICT；canvas 未提供布局时仍默认 flow。

Agent 字段与原始动作当前仅支持单层 Flow，Grid 明确返回 LAYOUT_RESTRICTED。Flow 新增仍需真实组件目录及独立 create 授权；缺少 devices/layouts 不扩充原有能力，显式范围（包括空列表或错误类型）必须符合当前模式。组件根层范围与 create 范围取交集；create.writableProps 独立于既有节点属性目录，显式空列表不得回退。组件 properties 中已核验的 PC Flow 语义范围不授予或限制另一套 create.props 能力；create 自身 properties 如有范围也需校验。

语义属性修改、查询、复制和撤销仍仅支持 PC Flow（其他端返回 DEVICE_RESTRICTED），目录不能扩大处理器实现范围。查询与复制来源同样检查组件/属性 devices/layouts。节点策略、保存锁、复合处理器及动作版本继续独立生效。模型上下文过滤不适用的组件、create 和属性候选，编译器再次硬校验；用户编辑后的草稿仍由宿主按实际模式重新验证，不能复用生成授权。范围缺失或不支持的需求不得静默省略后交付部分 ready。
