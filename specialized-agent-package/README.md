---
document_type: 外置专属 Agent 说明
purpose: 基于宿主真实能力生成 form-agent.v1 表单设计提案
---

# 表单设计 Agent

该插件遵循[第三方开发指南](../specialized-agent-development-guide.md)的三件套结构；行为边界由 manifest、受控 IR 和本包业务规范共同约束：

- `manifest.yaml`：员工身份、人设、执行边界和委派说明。
- `bootstrap.py`：平台要求的 `register_specialized_agent(context)` 入口。
- `agent_definition.py`：表单专属 replace 意图、Plan、结构化输出和逐组件提案 Pipeline 注册。
- `form_generation/component_workflow.py`：稳定骨架、有限独立组件步骤、依赖分组、当前组件澄清及最终整批汇总。
- `form_generation/proposal.py`：统一提案入口、状态路由和字段动作编译。
- `form_generation/drafts.py`：单一动作草稿封装、动作 ID 与依赖结构校验。
- `form_generation/guidance.py`：场景推荐校验、检查点输入与平台等待式澄清、答案映射和取消。
- `form_generation/completion.py`：生成结构缺口的冻结 IR、原生逐题补齐与整批复验，完整前不交付确认卡。
- `form_generation/field_guidance.py`：既有表单的字段槽位冻结、原生分组回答、补丁整体复验、候选换组和回退。
- `form_generation/field_questions.py`：简短业务问句、中文字段摘要、自定义字段标题与类型的同组表单，以及其余配置的确定性收集。
- `form_generation/field_clarification.py`：无表单确认后的部分字段、逐题循环、模糊回答重问、暂停恢复与整体编译。
- `form_generation/excel_requirements.py`：从平台原生解析的 XLSX 表格材料提取字段需求、保留来源，确定性构造现有 IR。
- `form_generation/json_requirements.py`：从完整 JSON 材料提取受控字段并复用字段编译；未知配置或不支持的布局不会静默丢弃。
- `form_generation/action_rules/`：表单动作注册表与组件动作、规则/公式动作校验。
- `form_generation/components/`：公共属性定义与统一注册；`definitions/` 按组件名维护属性文件，`definitions/_shared/` 维护实际复用的族处理。单行文本 `Input` 的公共／专有属性、条件、复合格式校验与未开放能力见 [文本组件规则](./specs/components/text.md)。
- `form_generation/properties.py`：属性提案编排、宿主授权与批次依赖校验。
- `form_generation/host.py`：宿主组件目录和节点身份读取。
- `specs/`：本 Agent 的动作、属性和组件业务规范。

## 1.3.2 新增标题重复声明修复

逐组件新增菜单不再把当前组所有键以 `{}` 补进扩展 `properties`。基础五键 `label/name/required/placeholder/options` 只使用同名基础槽位；扩展语义只保留本轮真实创建授权已经提供的类型与值约束，不补未知或未授权键。原始 `props` 同样排除基础五键及已走语义入口的同一配置，后续组仍只允许当前扩展语义片段。

此前模型可以按错误菜单只输出 `properties.label`，原生补齐又从稳定骨架写入基础 `label`，导致编译器按约定返回 `PROPERTY_CONFLICT`。修复从菜单源头阻止这种生成结果，保留基础／扩展及别名重复的拒绝，不做同值去重或隐式覆盖，不改变最终提案协议或宿主授权。回归按实际菜单选择字段标题位置，覆盖姓名、年龄、性别、兴趣、学科五字段、当前组件选项澄清及单份最终草稿；也验证冻结值、错误类型、非法枚举和缺失创建授权仍拒绝。

本次只修复配置冲突，不包含506个预注册空步骤的执行及展示优化；旧Run／检查点不自动修复。须上传激活1.3.2并重新发起原需求后验收，不能据本地替身测试宣称线上已生效。

## 1.3.1 学生表生成失败修复

针对首个组件生成时的 `component_fragment_scope_mismatch`：新增骨架里的字段 `title` 在属性分组和明确值冻结前统一为正式 `label`（含同义键冲突校验），仅作为新增内部规划别名，不扩展既有属性动作或最终输出；表单名称仍使用规划的顶层 `title`。规划提示同步明确这一区别。

四类选择组件首组已规划但未提供真实 `options` 时，先保留内部未完成片段，由独立原生澄清步骤按当前字段补齐；已冻结选项不重复问且不能被改写。该缺口不再直接终止 Run，也不表示组件已完成；真实选项、宿主新增授权、其他配置遗漏及最终整批校验仍必须通过，不编造兴趣或学科选项。本地回归覆盖姓名、年龄、性别、兴趣、学科五字段及仅对后三者补选项；仍须上传激活新包后进行真实平台验收。

## 1.3.9 合并兼容修复

合并逐组件工作流与远端会话／附件改进：当前注册链保留平台会话历史、完整 JSON／XLSX 材料提取和原 Run 累计业务问答；普通业务澄清共享10轮上限，保留等待重放、取消、暂停与一次最终交付。静态能力基线改用无损压缩表示，真实能力与指纹不变，上传 ZIP 仍须严格小于1 MiB。以下旧版本记录仅描述当时实现，不代表旧内部检查点兼容或线上已部署。

## 1.3.0 逐组件检查点流程

执行顺序改为：**规划组件骨架 → 逐组件／属性依赖组生成 → 当前组件缺口澄清 → 回填内部草稿 → 全部完成后整批编译 → 唯一确认草稿**。每批最多20个组件，超过上限明确拒绝，不裁切需求。规划保留组件顺序、稳定引用及完整要求，不提前写入画布；后续修改基于最新完整快照，仅生成相关组件的必要动作。

每个生成、澄清阶段均预注册为独立平台步骤。合并版固定1124个槽位（22个规划／前置步骤、20×〔1个核心信息步骤＋18×3个配置工作轮步骤〕、汇总及最终交付），属性依赖簇不拆分，每组件最多8个属性组；额外工作轮承接当前组追问，尚有待补齐信息时不重复生成。同一任务的场景与普通业务追问共享最多10轮预算，累计问题与回答随检查点进入后续模型；第10轮后仍有业务歧义则以 `form_guidance_round_limit` 中止，不发布第11题或部分提案。字段结构逐题补齐保留独立预算。显式暂停或配置工作轮耗尽保留非执行草稿，不截断要求，可基于完整相同画布恢复续跑；恢复不清零已用业务澄清预算。真实平台对该注册规模的接受情况、调度与成本尚未验证，本地 Mock SDK 注册通过不是容量证明。

生成完成先返回检查点，澄清恢复只重入当前步骤，不重跑已完成的模型生成。内部骨架与分组结果使用 `internal` 输出，不承载可应用 `form_proposal`，也不逐组件发布 `form.proposal.completed`。进展只来自平台真实 `pipeline.step.*` 事件；日志、模型文字、计划映射和输出收口均不冒充步骤完成。未使用的预注册槽位不等于生成了组件，也不按槽位总数计算组件百分比。

最终流水线仍为 `form_proposal_generation`，最终步骤仍为 `form.proposal.generate`，全部结果汇总后复用现有编译器和真实能力校验。只有整批满足结构、身份、授权、引用、依赖及候选状态校验才生成可确认草稿，业务澄清不放宽这些门禁。ai-chat 编辑并提交唯一 actions，宿主独立复验、原子应用、一步撤销，保存另行处理；最终协议未因内部流程改变。开发阶段不提供旧内部骨架、检查点和恢复数据的兼容解析。

新内部检查点版本为 `component-work.v1`。暂停或工作轮耗尽时，非执行提案可携 `componentWork`；恢复输入必须且只能为 `{"resume_component_workflow": 上次componentWork完整对象}`，并由宿主另附完整最新 context，不能夹带新需求。恢复比对完整画布、revision、能力、节点策略及其余绑定事实，仅允许顶层请求号更新；通过后重新整批编译并绑定本次请求，不改写旧 ready 草稿。已取消、画布或授权变化、旧版本、删减状态和冻结配置冲突均不能借恢复绕过检查。

第一版不等同于旧引导全部交互迁移：新需求排队／跨需求切换及中文复核的返回、重新推荐流程尚未完整接入；使用明确的暂停／取消入口，修改已冻结要求应重新发起需求。XLSX 范围选择只支持原工作表保序子集，不开放任意行列改写或补造材料。模型首次提取全部原文要求的准确性仍需真实请求验收，Python 冻结已提取值不等于证明自然语言没有漏译。

源码测试和本地事件演示不等于真实平台模型、SDK检查点持久化或三端部署验收。ai-chat 须加载支持真实步骤状态的构建，Agent 须上传并激活新包；未完成这些操作前不能将旧运行效果视为本流程验证。

## 业务规范与维护入口

### JSON 字段材料（初步支持）

当前逐组件注册链也接入平台实际提供的完整 `.json` 文本：工作规划保留内部 `json_source`，Python 严格解析并提取顶层 `fields` 中的组件类型、标题、数据库字段名称、必填、占位符和简单选项，冻结成字段种子后进入现有整批编译与最终确认，不为每个种子字段再调用模型重造内容；不是新的平台附件接口。JSON 和 XLSX 来源互斥。缺失内容、重复键、非法／不支持 JSON 配置和超出20项的范围不会生成部分提案；来源身份不写入新增节点。容器字段须用户明确同意仅作平级提取；明确拒绝时保留原结构并返回不可执行结果，不再反复询问或调用模型重规划。澄清只能改变受控展平选项，原文件内容及元数据保持不变。`json_source` 的完整性依赖平台实际提供材料和模型转录，本地校验不能证明传输或转录完整。

当前不支持通用 JSON Schema、业务数据推断、伪代码解析、复杂选项、保留布局或导入整棵组件树；包括根级表单 `props` 的真实设计器 Schema 暂不能完整导入。现有字段重名、宿主能力和选项校验仍生效，不覆盖已有字段，不将新增模拟成更新或转换。最终仍输出现有动作提案，应用、撤销和保存由宿主负责；本地实现不代表平台已部署或附件链路已联调。

### 1.2.86 原 Run 多轮业务澄清

复验再次返回普通 `needs_clarification` 时，不再直接发布提案并结束 Run。按用户确认，每个任务最多10轮业务澄清；各轮使用独立的等待、分析、复验步骤和平台原生中断，保留原始需求及累计问答，客户端通过原 Run 的 stream / resolve 继续，不另发 invoke。已完成分析和生成从检查点恢复，当前等待步骤重放不调用模型；信息齐备后的剩余步骤直接透传，不额外分析。最终只发布一次完整提案。第10轮回答后仍需业务澄清则以 `form_guidance_round_limit` 明确中止，不将第11道未绑定问题发布为最终产物。

平台原生等待配置统一使用128轮容量，给“其他”补充及既有字段逐题补齐留出空间；它不改变10轮业务澄清上限。字段补齐、组件转换、取消和暂停仍沿用冻结草稿及既有预算，不被后续普通澄清步骤重复提交。该修复需要上传新版插件并发布服务；本地 SDK 替身测试不能证明现有线上 Run 已迁移，旧 Run 的完成状态不会被新版包改写。

### 1.2.85 选项建议与默认组件

自然语言生成表单或新增选项字段时，按明确业务场景先提出静态选项建议，不再逐项要求用户提供选项和选择组件。用户未指定具体组件且为单选语义时，1～3项使用单选框 `Radio.Group`，4项及以上使用下拉单选 `SelectSingle`；已有非空 options 但缺组件的字段定义及无表单冻结需求也由Python按此边界补齐。用户已指定组件、选项、编码或多选要求时优先保留。建议在摘要列出名称并标为可调整建议，经整批编译后直接交付原有确认卡，最终确认应用独立。

选项内容由模型结合场景推荐，不使用字段名称硬编码企业字典；不能虚构人员、部门或动态来源。用户明确要求真实字典但未提供、场景不明或配置冲突时仍澄清。XLSX来源保真、不从样本推导选项、数字编码、必填／默认值不推断及全部宿主授权保持。默认组件未获创建授权时明确拒绝，不自动换成其他组件。该规则仅用于新增字段，不按选项数量转换已有组件。实现与本地模型替身回归不代表真实平台模型及等待恢复已验收。

### 2026-12-09 选择组件选项数字编码

四类选择组件的新增、转换与已授权 options 修改使用唯一数字字符串保存值，选项中文名称仍为 label。例如“唱歌、跳舞、运动”在没有既有数字编码或种子时生成 `"1"、"2"、"3"`。已有唯一数字串（含0与前导零）保留，非数字值从 `max(1,nextValueSeed,已有数字最大值+1)` 顺序分配；重复原值、非法身份与安全整数溢出明确拒绝。静态默认值同步映射，不由模型猜码。XLSX来源原值保留，最终提案按相同规则编码；覆盖历史性别同名值与非数字编码原样写入约定。

已有选项仍引用真实 primaryKey，`option-patches.v2` 可在同一 options 动作内展开全部需改码项，原子同步默认项、选项序号和已知 `relatedParentField` 引用；不新增／删除选项或生成持久身份。需改码的已入库／状态未知字段、受影响已入库引用及公式／未知引用明确阻断，不能通过配置改码迁移已保存业务记录。v1不开放 value 修改。四模式能力与执行合同来自指定设计器正式导出；源码及本地回归不代表安装部署。

先读 [规范入口](./specs/README.md)，再按改动阅读 [动作规范](./specs/actions.md)、[公共属性规则](./specs/properties.md) 或 [组件目录](./specs/components/README.md)。组件属性与专有处理放在 `components/definitions/` 下的同名文件，如 `NumberPicker.py`；`Input.TextArea` 使用 `InputTextArea.py`。新增组件复用公共属性，仅将多个组件实际共享的规则和处理提取到 `_shared/`，由 `registry.py` 统一注册，不继续集中到提案编译器。

属性标准中文名与设计器面板一致，简称仅用于识别；“显示计数器、组件尺寸、字段标题位置、文字对齐方式、只读显示、不允许重复值、数据库字段名称”的映射与能力边界见[标准中文名](./specs/properties.md#设计器标准中文名)。2026-11-30 指定本地宿主补入 Input PC Flow 的只读显示，2026-12-01 按相同定义补入 Input.TextArea：false 为显示输入框、true 为显示文本，支持 set/reset、默认 false；ai-chat 沿用三列差异表展示。它只改变只读态形式，不改变编辑权限，也不扩展新增 IR；详见[三端接入说明](../doc/ai-chat-property-edit-integration.md#2026-11-30-input-只读显示接入)。名称按公共／族／组件规则复用，能力仍由每轮真实宿主授权决定。

2026-11-30 修复 Input PC Flow 自定义标题的本地宿主目录缺口，支持同批修改 label、开启自定义标题并填写文字；Agent 使用标准中文名并保留文字到开关的动作依赖。确认卡还依赖设计器实际安装的聊天产物包含 `shared.form-change-confirm`，旧 0.1.15 本地包不能消费当前协议。排查依据及更新要求见[标题与确认卡排查](../doc/ai-chat-property-edit-integration.md#2026-11-30-input-自定义标题拒绝与确认卡排查)。

Input PC Flow 的“不允许重复值／提示内容”已接入指定本地宿主的 isUnique/uniqueMessage 配置；Agent 不再以查重服务接入作为配置前提，真实重复判定和提示展示由表单设计器项目负责。同批开关与提示保留依赖，目标可用已开启且非空的自定义标题唯一定位。配置应用仍需本轮目录、节点授权及最终草稿复验，详见[属性规则](./specs/properties.md)。

本文采用用户已确认的单一 actions 草稿契约，保留模型输入 IR 和既有动作语义。2026-11-23 用户指定的本地设计器已接入 PC Flow 既有属性处理器的最终草稿复验、原子应用和 appliedActionIds 回执；ai-chat 同步读取真实完成事件信封。**本地验证不代表三端已部署，也不扩展未实现的规则、联动、复制或查询/撤销卡片。** 不提供旧格式解析、迁移或结构版本分流。

从真实设计器补充组件或属性时，先读仓库根目录的[组件与属性转换规范](../component-conversion.md)。后续会话提供目标组件／属性和设计器项目路径即可依此完成源码核验、规则复用、端与布局差异管理、实现、注册、测试及文档；该规范不自动开放宿主或 Agent 尚未实现的能力。

2026-11-30 按指定设计器全量复核多行文本 `Input.TextArea`、数字 `NumberPicker`、时间 `TimePicker`：补齐真实中文名、选项、默认、知识说明、类型和最终候选校验，复用公共与族规则。来源逐项对账见[属性核验清单](../doc/component-property-inventory.md#2026-11-30-三组件全量转换复核)，专有语义见[文本](./specs/components/text.md)、[数字](./specs/components/number.md)、[日期时间](./specs/components/temporal.md)。接口依赖配置按约定暂缓；新增七槽位、PC Flow 属性门禁和真实目录授权仍分别生效。2026-12-01 用户明确多行文本仅保留24项面板配置，数据库字段名称限新增命名，其余对应23条已有节点语义；移除独立计数器叶子和关联字段入口，计数器只走复合 textLengthLimit，内部样式不开放。完整清单及条件见[多行文本范围](./specs/components/text.md#多行文本字段配置)。2026-12-01 指定本地宿主已为 Input.TextArea 补入自定义标题、文字及只读显示，复用 Input 的标量定义；完整14项请求经真实 context、Python 编译和宿主控制器验证为19条动作，预览不改画布、原子应用后可一步撤销且不保存。NumberPicker、TimePicker 等组件的同名本地规则仍不代表真实宿主目录已接入，具体缺口维护在[属性待办](../component-property-backlog.md)，本次接入见[多行文本公共属性](../doc/ai-chat-property-edit-integration.md#2026-12-01-inputtextarea-公共属性宿主接入)。本次只交付 Agent 源码，不代表真实模型、外部应用或部署验收。

2026-12-01 数字 `NumberPicker` 按用户25项面板清单及其子配置固定公共组合，保留32条本地语义，身份保护、接口暂缓、保存锁与宿主缺口不变。原始新增／修改仅限既有基础字段键，其他配置走语义处理器，宿主扩权不能开放任意样式或运行时键。ai-chat 补齐八项数字属性中文名、类型／金额大写选项及默认／范围摘要，需更新消费构建。完整范围见[数字规范](./specs/components/number.md#当前面板范围2026-12-01)。

2026-11-30 继续全量转换单选框 `Radio.Group`、复选框 `CheckboxGroup`、下拉单选 `SelectSingle`、下拉复选 `SelectMulti`：新增单／复选框属性注册与单选框生成链路，补全选项补丁、默认项启用／同步、颜色原子处理、排列和下拉专有配置。标准中文名与真实面板一致，保留下拉多选／复选框组为识别别名；来源、模式差异和限制见[选项族](./specs/components/choice.md)。**“真实宿主仍待接入”仅是2026-11-30历史状态，不是当前结论。** 2026-12-02批量接入后，指定本地宿主四组件均已接入 Flow 创建及非暂缓 PC Flow 属性，分别20／21／23／25条，颜色和静态父关系均有专用处理器与实际存储证据。接口依赖配置继续暂缓；新增按受控 props、已有属性按语义目录分别授权，PC Flow 属性门禁不变。详见[本地接入记录](../doc/ai-chat-property-edit-integration.md#2026-12-02-radiogroup-宿主授权接入)。

2026-11-30 转换日期 `DatePicker`、日期区间 `RangePicker`、级联选择 `CascaderSelect`、附件 `Upload` 的属性规则，分别见[日期](./specs/components/temporal.md#datepicker-完整来源复核2026-11-30)、[日期区间](./specs/components/date-range.md)、[级联选择](./specs/components/cascader.md)、[附件](./specs/components/attachment.md)。后三类只登记属性及说明路径，未扩展基础字段生成和七槽位 IR；真实宿主属性目录仍需接入。完整来源处置与已知缺口见[核验清单](../doc/component-property-inventory.md#2026-11-30-日期日期区间级联选择附件转换复核)和[属性待办](../component-property-backlog.md)，接口依赖配置继续暂缓。

2026-11-30 继续全量转换文本 `CustomText`、按钮 `CustomButton`、分割线 `Divider`、图片上传 `ImageUpload`（图片）、开关 `Switch`、描述文本 `CustomParagraph`、轮播图 `CustomSlider`、评分 `Rating`。规则见[静态内容](./specs/components/static-content.md)、[按钮](./specs/components/button.md)、[图片／轮播图](./specs/components/media.md)、[开关／评分](./specs/components/switch-rating.md)。辅助组件按真实来源选择公共子集；内容对齐、图标大小、默认布尔／数值等使用组件自己的语义。真实宿主仍缺这八类属性目录，基础字段仍十种；接口依赖配置暂缓，知识与可执行授权分别校验。

## 2026-12-09 属性澄清误入字段引导修复

用户将平台思考时限改为300秒后，Run `2d1b2415-4b3e-424c-83a3-4a1239194ffd` 越过原60秒边界。方案准备步骤首次生成约61.97秒返回（编译317ms），随后记录 `field_guidance_structure_missing`，再次需求分析约9.85秒、生成约34.28秒，最终步骤总耗时106.81秒，报 `form_field_guidance_repair_failed`。本次是结构修复失败，不能继续归为60秒超时；该流未保留两次编译所得提案，尚不能确认线上具体哪个属性条件触发。

本地真实编译器与准备handler可复现同一错误链：关联流程的列／排序缺少已有真实来源时，属性编译返回 `needs_clarification/PROPERTY_CONDITION_UNMET`，却未设置 `clarificationKind`；准备步骤把缺分类的澄清送入字段引导修复，再次生成同一属性问题仍会被报成字段候选失败。现由属性编译器确定性标记：`TARGET_REQUIRED` 为 `target`，其他可澄清属性错误为 `property`，保留原问题、诊断且不交付动作；原生等待步骤直接消费该业务问题，不增加模型修复调用。未分类模型澄清及真实新增字段缺候选的原有有界修复保持。

回归先在通用及精简两条入口捕获多出的分析／生成调用，再验证修复后仅一次独立分析、一次生成；同时覆盖同名目标、原始原因、原生等待／取消、无动作、快照不变和原新增字段修复。需求分析提示还区分明确保留的配置、目标前置条件与实际需加载的属性规则，不把保存／入库状态伪造为属性；这是提示约束，不宣称确定性理解了所有自然语言。源码及本地回归不代表已发布，也不证明线上全部23项已通过；更新后仍需用原请求复验，有真实条件缺口时应显示具体原因。

## 2026-12-09 已有组件纯属性生成减载

需求分析可在内部范围中提供 `proposal_kinds`。完整需求仅修改已有节点语义属性时为 `["property_changes"]`；新增、原始动作、查询、撤销、说明及混合请求须保留其真实种类，不能仅凭组件、节点或属性数量推断。分类未给出、混合操作、知识说明、无表单或含根级容器配置时仍使用通用生成路径。它只是模型读取范围，不扩大宿主授权，不改变每轮 `form_context.v2` 或最终提案协议。

`form_generation/property_generation.py` 为该明确分类提供5项能力菜单（4种状态及 `form.property.change`）、属性专用提示及最多3个相关示例；移除新增组件目录、字段推荐与全组件说明索引。所有本次属性、依赖、真实节点及原始需求保留；编译回调仍使用独立完整宿主快照。若IR越界生成其他操作，整批拒绝，不按属性子集返回ready，也不自动重新分析增加同一步调用。纯属性、混合、新增及查询／撤销的业务协议保持不变。精简属性提示同样遵循上文的选择组件数字编码规则，区分 `option-patches.v1` 与真实 `option-patches.v2` 授权，保留已入库／状态未知改码及引用迁移的拒绝边界。

同一关联流程23项本地样例的生成入口序列化请求由85,894字节降至27,276字节（约68%），通用提示由31,180降至5,618字节，示例由8,997降至889字节，能力菜单由17,484降至2,980字节。新回归先捕获旧请求超过42KB预算，再验证23条动作、原目标绑定、before、动作依赖及整批授权；保存态选项依赖、混合新增和缺失授权／显式锁拒绝另行覆盖。样例使用模拟模型IR；这证明请求减载，不证明真实模型延时或线上60秒超时已经解决。

`FORM_GENERATION_TRACE` 的 `native_generate.started` 记录增加固定枚举 `generationProfile=existing_properties/general` 及 `requestBytes`，便于核对精简分支是否命中；分析调用只记录字节数。字节数为排除compiler后的入口JSON的UTF-8长度，不是token数，也不含SDK内部模板；序列化不支持时省略计数，不影响调用。不记录任何正文。更新后须以同一完整原请求复验整批草稿，并对照该分支、字节数、生成／编译边界；源码与本地测试不代表已打包、发布或部署。

## 2026-12-09 生成阶段最小脱敏诊断

关联流程批量属性请求的流记录显示：需求分析约11.53秒完成，随后独立的 `form_requirement_preparation` 约60.21秒后超时；后台原始原因是“Agent 执行超过 60s 未产生有效进展”。方案步骤内两条模型阶段审计只保留结构摘要，不能据此确认调用成功、SDK repair 或编译耗时。本次不是已证实的“两次正常调用共用一个步骤”问题，也未认定自动诊断报告中的校验失败结论。

`form_generation/generation_trace.py` 为需求分析、方案准备、澄清后分析／复验和直接生成入口增加边界诊断，不改变业务事件、确认／Apply 协议、超时配置或批次数量：

- 专用标准日志 `form_agent.generation_trace` 在边界发生时以 INFO 写出 `FORM_GENERATION_TRACE {JSON}`；不配置根 logger、不新增 handler、定时器、后台任务或保活事件。平台须采集该 logger 的 INFO 日志；是否出现在后台运行详情取决于平台日志接入，不保证进入 SSE 或运行轨迹。没有日志采集时，异常／超时前的记录可能不可取回；进程被硬终止也不保证写出取消／结束记录。
- 步骤正常返回（包括返回失败状态）时，同批记录追加到已有 `diagnostics`；保留原有诊断，不加入最终 `form_proposal` 或业务完成事件。异常和取消原样传播，日志出口异常不替代原结果。
- 字段仅含固定阶段／原因、随机 `traceId`、可选合法 UUID `runId`、调用／回调序号、结果状态、单调时钟耗时及计数。每个步骤最多128条，预留结束记录并报告 `droppedRecords`；并发步骤独立计数。不记录用户原文、画布、节点身份、令牌、模型内容／思考或异常消息。
- `nativeCalls`／`call` 仅统计 Agent 调用 `native_capability.generate` 的次数；`compilerCalls`／`callback` 仅统计实际编译回调，不能当成模型调用或 repair 次数。SDK 内部模型请求和修复仍不可见（`sdkRepairVisibility=opaque`），需平台单独补充追踪。Agent 自身的知识范围重分析和字段引导结构修复用固定 `reason` 区分，不增加重试次数。

排查时按 `runId`（若有）、`traceId` 和 `sequence` 对齐：`native_generate.started` 后无 compiler 记录，表示尚未进入 Agent 编译回调，但不能区分模型、SDK 校验／修复或平台等待；`compiler.started` 后无返回，表示停在该回调范围；compiler 已完成而 native 未返回，表示仍在 SDK 调用返回前。`completed` 表示对应调用返回 completed 信封，不代表提案 ready、已应用或已保存。记录截断、日志缺失或硬终止时不能仅凭缺失记录断言阻塞点。

本地回归验证脱敏、即时边界、异常／取消、重分析、回调计数、有界记录及原协议保持；不是线上超时修复，也未自动打包、发布或重跑请求。

2026-12-09 后续运行 `0650c4a7-327d-4102-86e2-b166e301a8b8` 的后台审计标记插件为 `1.2.81`；用户提供的服务日志确认 INFO 正常采集，共10条边界记录且 `droppedRecords=0`。需求分析步骤总耗时17510.028ms，一次原生生成调用及一次编译回调，编译耗时30.163ms，正常完成。方案准备步骤在322.155ms发起原生生成，等待59896.607ms后被取消；步骤总耗时60219.198ms，`nativeCalls=1`、`compilerCalls=0`。这将本次阻塞限定在原生生成调用内部、首次 Agent 编译回调之前；没有证据表明本次已执行方案编译、Agent 自身重分析或字段引导修复，也不是前一分析步骤与方案步骤累计耗时导致。一次原生调用仍可能包含 SDK 内部首次模型请求及默认的一次受控修复，不能据此断定只发生一次模型请求或认定模型服务是根因。用户进一步确认平台仅记录15:48:37.242的idle_timeout取消（阈值60秒）及15:48:37.343的generator_task_cancelled结束，未采集内部首次／修复模型请求和首片段时间；现有日志已到观测边界。缺少后端源码和内部追踪时不能进一步判定首次生成、SDK修复或调度等待。上述减载只针对可复现的入口负担；真实模型复验前，不以关闭修复、加长时限、伪造进度或拆动作批次作为已验证超时修复。

## 1.2.74 需求分析与方案生成检查点

发布版1.2.73实测仍在 `form_requirement_preparation` 被 `idle_exceeded_60s` 终止：步骤开始约28秒后已有一次内部模型诊断，至60秒仍没有步骤完成。该事件只说明一次模型调用已返回，不能证明第二次调用是否仍在生成或修复。原Agent把“轻量需求分析”和“读取规则后生成／编译提案”两个串行模型调用放在同一 handler；本地注册流水线时间驱动回归中，28秒与35秒的两个成功调用累计63秒，重现相同空闲预算失败。

现在将需求分析注册为独立 internal step，完成后由平台产生真实步骤完成事件，再进入原方案准备步骤；普通澄清回答后的重新分析与方案复验同样分离。检查点仅携原始业务输入、已校验规则范围和完整宿主快照指纹，不复制画布、全量能力或令牌。后续从独立 `context` 重新读取完整最新快照，核对指纹与原始需求，变更时返回 `form_requirement_analysis_stale`，不使用旧快照继续生成。最终输出仍只有一个提案、一次业务完成事件；不拆动作批次、不改确认／Apply协议、不延长超时或伪造心跳。原有有界修复与知识范围重分析保留。

验证界限：时间回归使用虚拟模型耗时和观测到的60秒规则，并非真实平台执行器／真实模型。它证明并修复了两个正常调用共享一次步骤窗口的问题，不能保证单次模型或内部修复低于60秒，也不能证明平台对新步骤完成事件的实际计时行为。更新发布后须用同一24项请求核验：`form_requirement_analysis` 完成后进入 `form_requirement_preparation`，整批提案生成成功；若仍失败，可按步骤明确区分分析与生成，继续取证，不能把本地通过当作线上修复完成。设计器和ai-chat无需为此改业务代码。

## 1.2.73 属性生成入口减载

修复两处可复现的模型输入膨胀：能力菜单中的 `form.field.define`、字段澄清与无表单字段要求曾重复加载全量组件创建属性，绕过按需 `host_context` 的裁剪；平台 `original_input` 信封也曾整体作为用户原文重传。现在创建语义 Schema 与需求分析所得组件、属性及依赖范围一致；已有表单不注入只供无表单引导的 `field_requirements`。平台信封仅提取 `user_input`，澄清重放保留用户原文，不将内部计划当作用户约束。独立完整编译快照、节点与能力授权、原子批次和所有既有动作协议不变。

回归同时检查 `input_data`、`allowed_capabilities`、提示及示例的完整请求预算，不再仅测轻量画布视图。真实设计器下拉复选24项配置的能力菜单由约27.7万字符降至约1.85万字符；原快照24条属性动作可整批编译，选项身份和依赖保持。捕获的发布版1.2.72运行由平台 `idle_exceeded_60s` 终止，本地修复与模拟模型回归不等于线上超时已消失；需更新发布包后用同一请求复验。没有提高超时、伪造进度、删减画布或自动重试，设计器及 ai-chat 无需为这两处 Agent 入口问题改业务代码。

## 2026-12-08 最多选择数三行展示

下拉复选的 `selectionLimit` 使用 Agent 同源 `selection-limit` 展示描述，在 ai-chat 现有差异表中显示“是否开启／最多选择数量／提示内容”三行，不修改样式。执行仍是一条成组属性动作，actionId、勾选、payload、before、依赖和宿主能力合同不变；不以展示扩展开放三个底层叶子。缺失、null 与非法空对象不混同，具体规则见[下拉规范](./specs/components/dropdown.md#最多选择数)。Agent 与 ai-chat 须分别加载匹配的更新产物，源码和测试不代表已安装或部署；设计器原有成组执行逻辑无需调整。

## 2026-12-08 组件转换提案目录版本保留

修复 `form_changes` 汇总原始动作时遗漏 `catalogVersion`：单条转换已验证目录并生成版本，但此前汇总仅复制 actions，导致澄清确认后的 ready 提案无法通过 ai-chat 契约校验。现在最终提案保留已编译动作的真实目录版本，覆盖纯转换和转换加新增；不改变动作版本、属性迁移、授权或最终应用确认。ai-chat 对 ready 但契约无效的提案显示生成失败，实时事件及历史恢复保持一致。两端须分别更新构建，源码修复不代表已发布。

## 2026-12-07 选项属性保存后编辑

四类选项组件 `SelectSingle`、`SelectMulti`、`Radio.Group`、`CheckboxGroup` 的“自定义选项”（options）、“颜色”（enableColor）和“关联父字段”（relatedParentField），保存或入库后仍可通过原有语义属性路径修改，不再因 saved、disabledName 或 sourceFieldId 拒绝。仅解除这三项语义操作的字段状态锁；不扩大选项增删、业务值／身份修改、原始 options 写入或其他属性权限。宿主授权、节点显式锁、处理器、before／revision、动作依赖及整批候选校验保持。详见[选项族](./specs/components/choice.md)与[下拉组件](./specs/components/dropdown.md#操作与候选状态)。前序版本仅调整 Agent 本地规则；宿主仍可能把旧保存策略导出为节点显式锁，不能仅靠 Agent 例外覆盖。两端须同步真实执行合同并独立验证宿主应用，源码接入不代表部署。

1.2.64 同步在按需模型属性视图中提供有效 `savedLock` 与 `editableAfterSave`，提示生成阶段不得仅因节点已保存而提前拒绝这三项；有效策略与确定性编译器一致，显式节点锁仍原样保留。生产 profile 和两阶段生成入口的本地回归覆盖四类组件的保存态选项／颜色批次及显式锁拒绝；生成入口使用模拟模型输出，不代表真实平台模型已验证。流日志中的自报保存锁不能单独证明编译器拒绝或实际运行版本，排查仍需完整本轮 context 和原始 IR。1.2.64 当时保留了表单级描述显示覆盖的配置门禁；该历史门禁已按下节用户决定在1.2.66移除。

### 1.2.67 指定设计器保存策略联修

指定设计器同步移除四类组件这三项语义的 `lockAfterSave`，上下文不再仅因保存态生成对应 `lockedProperties`，Apply 使用同源目录规则；原始整包 options 替换仍拒绝，其他属性保存锁不变。宿主也移除描述显示方式因表单级 extraType 而拒绝配置的专属门禁，既有修改和语义新增使用同一引擎，实际显示优先级不改变。

包内执行定义及四模式 profile 由真实设计器正式测试出口导出，再经 `sync_component_contracts.py` 校验生成；仅12条组件／属性绑定的保存锁及相应约束更新，仍为37类／698条定义、204份去重合同。新引用见下方静态能力说明。设计器和 Agent 必须成对更新并用最新画布重新发起请求；旧 profile 明确返回 `CAPABILITY_PROFILE_MISMATCH`，不兼容或自动重签。旧 unsupported 结果不会自动转成确认草稿。显式网络 `nodePolicies` 属性锁仍由 Agent 拒绝；此次不新增节点 props ACL 载体，也不把保存策略移除宣称为新的宿主 ACL 接入。联修不更改动作、确认卡或 Apply 协议，不表示已发布或部署。

## 2026-12-07 描述显示方式不设专属配置限制

1.2.66 移除已有字段修改及新增语义配置中“表单级 extraType 已设置就拒绝局部配置”的两处门禁。描述显示方式仍为“平铺 text／问号 icon”，不因表单级配置、字段保存或入库状态而拒绝、澄清或要求先改全局。模型按需属性说明和生成提示同步调整，不绕过真实宿主授权、合法值、显式节点只读与通用端／布局、revision／before及整批校验；没有对应属性的组件不会因此获得授权。

仅写入用户要求的字段局部配置，不擅自改变表单级设置。查询继续保留局部存储及宿主真实有效来源；写入局部值不代表已改变全局显示优先级或已验证运行时展示。生产 profile、共享组件及两阶段生成入口回归验证本地链路；真实模型、宿主 Apply 和部署须独立验收。

## 2026-12-02 选项补丁生成入口修复

已有选项补丁需要引用真实 `primaryKey`，但原生成入口将它列入 SDK 递归 `forbidden_fields`，与 `option-patches.v1` 的必需字段冲突。现已移除这项全局禁令，保留补丁身份、键范围和宿主授权校验；新增选项仍只接受 label/value，不得生成 primaryKey。新增入口回归模拟文档规定的递归字段门禁，验证四类选项组件及19项单选框批次的固定目标、依赖与数据保留，原有仅直接调用编译器的测试无法发现此冲突。

值结构校验失败会报告具体属性、对象值路径及缺失／多余键；最终回复不得将 `INVALID_VALUE` 推断为快照缺失、节点无授权或服务器拒绝读取，也不能建议先保存受保存锁保护的字段来修复结构错误。本次 SSE 记录不含原始模型 IR，审计快照被截断，因此无法据此认定线上具体丢失了哪个键。此修复与本地回归不代表真实平台部署验收；详细边界见[选项族规范](./specs/components/choice.md)。

## 2026-12-01 十七类组件属性转换

按指定设计器源码继续转换关联流程、人员选择、部门选择、关联表单、关联文档、富文本、编号、运算、国家地区、进度条、幻灯片、数据级联、项目ID、关联数据、收发文单位、重复周期、消息提醒。组件身份、标准名称、条件与专有语义见[组件目录](./specs/components/README.md)和对应五组规范；来源处置及宿主缺口见[属性核验清单](../doc/component-property-inventory.md#2026-12-01-十七类组件属性转换)。本地属性／说明登记扩至37类，基础字段生成仍为10种及既有七槽位。

每个组件按真实面板选择公共子集，复合配置使用专用校验与副本模拟；接口资料依赖项保留知识和明确配置拒绝，具体暂缓与恢复条件记在[属性待办](../component-property-backlog.md)。属性登记不合成本轮目录、处理器或节点授权；原始新增、转换、props更新与平面选项动作不能绕过本地范围。属性修改、当前值查询、复制及撤销仍仅PC Flow，说明路径不读取当前值。指定设计器和ai-chat本轮保持只读，确认卡、真实Apply及部署需另有接入证据。

## 组件与属性知识说明

### 基础组件新增扩展（2026-12-02）

2026-12-02 基础新增阶段 `FIELD_COMPONENTS` 登记36类（不含级联选择）：原十类，以及日期区间、附件、评分、文本、按钮、分割线、图片上传、描述文本、轮播图、人员选择、部门选择、收发文单位、国家地区、进度条、幻灯片、数据级联、重复周期、消息提醒、富文本、编号、运算组件、关联流程、关联表单、关联文档、关联数据、项目ID。上文“基础字段仍十种”和各族历史转换段落描述当时基线；当前范围以本节及[组件目录](./specs/components/README.md)为准。

组件定义用 `RAW_CREATE_PROPERTY_NAMES` 显式登记可创建的基础键，模型 enum、自定义类型选择、编译器和原始新增共同取本地与本轮宿主 `create` 的交集。`component_reference` 提供标准名、识别别名、`fieldGenerationRegistered` 与真实 `componentCategory`，不注入整份属性文档。“新增审批人，组件类型为人员类型／人员选择”对应 `PersonSelect`；标题、类型已明确且宿主授权时直接生成提案，不以配置人员默认值或指定范围为前提。

上述为12-02的基础七项路径；12-03 新增受控 `properties` 配置，见下节。四类平面选项组件仍须真实 options；宿主由真实工厂补模板，Agent 不复制人员范围、来源、公式或内部样式；辅助组件与运算组件不写必填。关联／计算／图片等未配来源或内容时只能承诺生成组件空态，不能声称业务候选、计算、上传、编号或提醒服务已生效。`CascaderSelect` 只允许受控静态创建键，不能采用模板中的示例省市树作为真实业务选项。

原 `FLOW_COMPONENTS` 保留原始更新范围，新增扩展不会开放另外27类组件的原始 props 更新和平面选项写入；已有属性修改仍走语义规则、真实目录与 PC Flow。2026-12-03 类型替换使用下述独立协商能力，不能仅凭新增目录放行。真实设计器和 ai-chat 接入须使用更新源码／构建产物；本地实现与线上部署分别验收。

### 新增组件语义属性（2026-12-03）

字段定义、无表单部分需求、冻结澄清草稿和候选补丁共同支持 `properties`。它只承载组件语义键，如多行文本的描述／行数、数字的小数位／复合数值范围／静态默认值；基础 `label/name/required/placeholder/options` 不在其中重复。每项必须同时通过本地组件规则及本轮独立 `create.properties` 的 set、值约束、已实现处理器、端／布局与最终候选校验；已有节点的修改目录不授予新增权限，不开放任意 raw props。

含扩展语义新增的整批提案要求 `capabilities.componentCreation`、目录版本和新动作版本：新建 `1.1`，追加／混合 `form_change_actions.v2`；普通基础新增仍使用原版本。最终保持唯一 `form.add_component.payload.props` 平铺配置，不另发新节点属性动作。缺新授权明确拒绝，防止旧宿主把同名语义键当成旧 raw 值误应用。完整形状见[动作规范](./specs/actions.md#新增组件语义属性2026-12-03)。

属性澄清用每字段／每属性的问题及中文复核，不要求用户填写 JSON；数字范围等复合值按业务子项收集，同字段不同配置逐项合并。类型改变时保留并复验原要求，不静默丢属性。错误定位字段、中文配置项与原因，执行诊断另保留 actionId、code、path。仍只在信息完整、整批通过时进入确认；接口依赖、公式、身份及各组件面板范围不放宽。ai-chat 与宿主使用相同创建能力快照复验最终草稿，应用原子、撤销一步、保存独立；源码接入不代表安装或部署。

### 未入库组件原子替换（2026-12-03）

复用单条 `form.convert_component`，在已协商 `component_replacement.v1`、`atomic=true`、目标创建授权和节点 `canConvert` 的单层 PC Flow 中替换为 `FIELD_COMPONENTS` 与真实目录交集内的类型。sourceFieldId、任何入库／保存锁优先，未知状态拒绝，正常删除独立校验，已入库删除不能与新增／转换同批组成旁路。原始属性与选项入口同步保护身份及存储配置。

`payload.props` 携带目标语义配置；基础创建键及其他真实属性分别通过既有创建、语义及最终候选规则整批验证。真实选项不足先澄清，未知或暂缓属性不交付部分动作。除数据库字段名称 `name` 及受保护身份、绑定外，双方已登记、获授权且真实存在的同名语义属性按目标规则迁移，包括兼容的静态默认值；明确目标值优先。目标专有配置不自动迁移，有外部业务引用则拒绝。ai-chat 展示类型及全部目标配置和删除重建影响，一个动作整体确认；宿主原位置创建新节点并一次提交，可一步撤销，保存独立。完整契约见[动作规范](./specs/actions.md#组件原子替换与入库硬校验2026-12-03)。

涉及单选框／下拉单选、复选框／下拉复选的转换先走原生“问题澄清”引导确认；转多行文本未定行数时提供 `3`、`4`、`6` 和“稍后手动更新”，不猜默认值。其他可补齐属性按目标规则逐项询问，可选项允许延期，核心标题、真实选项与转换确认不能跳过。延期项不写入 props，并在提案中标明；依赖子配置一并延期时提前说明。完整批次、回答和决定冻结在 `conversionGuidance`，等待不重跑模型；上下文变化即阻断，全部重编译通过后才给最终应用确认卡。无法完整表达的选项停用、颜色、关联等元信息明确拒绝，不静默丢失。

迁移规则位于 `conversion.py`，冻结问答位于 `conversion_guidance.py`，已接入直接生成及流水线澄清入口。兼容类型与跨类转换均沿用单动作原位置重建，不新增保留旧节点身份的协议；`name` 不作为迁移配置，不改变宿主既有保留未入库业务名称的行为。本轮仅更新 Agent 源码，历史设计器／ai-chat 联调不能代替本轮扩展属性与原生问答的实际消费、安装、部署和真实模型验收。

精简模型上下文须保留从 profile 解析并经 restrictions 收窄的 `capabilities.componentConversion`，以及范围内节点的 `canConvert`。遗漏替换声明会让模型在生成转换 IR 前误判为“宿主未声明能力”；不能要求网络重新传完整授权或绕过编译器校验。模型看到的声明仅用于规划，最终仍依据独立完整快照验证。

“有哪些组件”“单行文本有哪些可配置属性”“只读显示是什么意思”使用独立 `component_description + form.component.describe` IR；编译器从已登记组件与属性规则按需生成完整说明，复用类型、枚举、标准名、依赖、默认／重置及专用边界，不要求宿主读取当前值的授权。组件索引包含三十七种组件，三十七种受控创建、三十七种已登记属性规则；未登记组件和属性明确说明未知，不补造。可指定组件类型或仅从真实节点／选择定位类型。

说明使用已有 `{form_proposal: proposal}`、`form_agent_proposal.v1`、`status=no_change`，内容在 summary，无 actions、presentation 或新增卡片；不改画布、不要求空表确认、不读取属性当前值或 resolvedProperties。属性规则不是宿主写入授权，也不保证覆盖设计器全部组件或面板项。当前值查询仍用 `property_query + form.property.query`，保留 readable/query、节点策略、revision 与 PC Flow 校验。详情见[说明查询契约](./specs/properties.md#组件与属性知识说明2026-11-30)。新增模块为 `form_generation/reference.py`，回归入口为 `tests/test_component_reference.py`。

## 2026-12-02 批量创建与属性接入

用户已授权33类组件同时打通新增和已有属性配置。当前本地创建登记37类：原Input、Input.TextArea、NumberPicker、TimePicker保留基础创建收口，另33类使用与指定宿主 `component-creation-catalog.ts` 对齐的显式静态schema；详见[逐类创建矩阵](./specs/components/README.md#2026-12-02-受控创建矩阵)。`form.field.define`增加可选受控props，原始新增共用校验，不开放任意JSON或完整Schema。辅助及ProjectId命名例外不强造数据库name；Calculate不允许required、Switch仅false。旧修改／转换10类范围独立保留。

基础槽位与props同语义重复明确拒绝；核心信息与真实选项完整性不能绕过。复杂默认与资料来源由真实meta初始化，不用后补修改本批clientRef绕过创建授权。33类props经真实宿主context编译均ready；创建边界修正后的全套回归635项通过。已有属性的目录、handler、节点策略与set/clear/reset实际存储仍单独验收，创建成功不能证明全部属性可改。接口暂缓、PC Flow语义属性、身份、保存锁、before/revision、依赖及原子应用保护保持。

本节更新此前“十种基础字段／七槽位／仅属性登记”的历史创建限制；既有转换来源与暂缓项仍有效。未升级版本、打包、覆盖样例或ZIP，源码接入不代表实际模型、消费构建或线上部署已验收。

## 支持范围

字段生成支持单层 Flow 表单（包括已保存画布），依据实际结构和宿主能力校验，不限制 FormSchema 版本：

- 根据自然语言一次性生成完整字段列表，例如“员工入职登记表”。
- 支持37类本地受控创建组件，逐类静态键及辅助／命名例外见[创建矩阵](./specs/components/README.md#2026-12-02-受控创建矩阵)；创建与已有属性分别取宿主真实授权交集。
- 字段定义只编译为顶层 `form.add_component` actions；ai-chat 从同一动作草稿派生展示行，用户编辑直接写回 payload。
- 修改现有字段属性或选项，在根层或真实锚点前后插入，删除、移动组件。
- 仅替换明确未入库且获得独立原子转换授权的组件；目标全部属性通过校验后整体确认。
- 在宿主明确声明时生成字段/表单规则和公式动作。
- 处理 `applied`、`rejected`、`conflict` 等回执，并区分提案、应用和保存。

首期不支持容器嵌套、槽位、Grid、直接生成持久化节点 ID、直接应用或保存。Agent 不操作 React、DOM、画布、Store 或浏览器存储。

## 宿主上下文

### 表单容器全局配置（1.2.71）

PC Flow 通过 `form.update_form_config` 支持真实容器面板的11项语义：列数、行高、字段标题位置、字段标题宽度、标题对齐方式、标题前缀、标题后缀、外边距、内边距、背景颜色、边框。属性最终写入 Schema 根级 `props`；边距、背景及边框合并到 `props.styles`，保留无关配置及所有字段。全局配置不改写字段局部属性，实际展示优先级仍由设计器决定；不开放任意 CSS、属性路径、表单描述、移动端或 Grid 配置。

真实执行定义、默认值和 `formConfig={version:"form_container_properties.v1",atomic:true,properties,rules}` 纳入设计器导出的四模式 profile，只在 PC Flow 授权，网络仍仅传 `form_context.v2` 引用与仅收窄限制。第一阶段只提供名称索引，`form_properties` 指定本次规则范围；第二阶段按需投影规则及真实当前值，独立完整快照编译不裁剪。复合子项补全只能使用已有存储和真实导出默认值，缺业务信息先澄清，不省略要求。

每个动作只允许 `payload={changes:{一个语义键:完整值}}`。含容器配置的统一变更使用 `form_change_actions.v3` 和真实 `catalogVersion`，允许字段／属性混批，仍校验相应独立授权；一批同项重复拒绝。`preconditions.before` 保留单值或复合原始存储状态，中文元数据在 `display.properties`，不增加新执行清单。容器确认卡逐项以“配置项／变更前／变更后”三列只读展示，支持勾选，容器值不提供编辑控件。纯配置允许修改空字段的真实 Schema，不自动新增字段；混合字段需求仍遵守无实例引导。宿主须重新验证最终完整草稿、标题范围引用、revision/before 和最终候选，再原子更新、一步撤销，保存独立。三端源码和插件发布、实际模型、浏览器及部署分别验收。

每次 Run 应在顶层 `context` 提供：

- `requestId`：本次业务请求关联 ID。
- `schemaVersion`：可选的 FormSchema 元数据，不设版本白名单，也不要求与 `currentSchema.schemaVersion` 一致；省略时从当前 Schema 推导。Action 契约版本和 `target.revision` 并发检查独立保留。
- `target`：`schemaId`、`formId`、`revision`，可附带 `appId`、`layoutId`。
- `snapshotScope`：固定 `full`，声明本轮发送完整最新画布，而不是选中节点或差量。
- `currentSchema`：完整最新设计状态，保留全部节点、身份、属性、真实选项及顺序，包括尚未保存的修改；新建显式提供空 `fields`。不能使用历史会话、上轮提案或 `savedSchema` 替代。
- `selection`：发送时的真实 `nodeId` 和未保存状态。
- `canvas`：`deviceMode: pc/mobile`、`layoutMode: flow/grid` 和 `isBlank`，默认 pc/flow；当前编译范围见文末模式契约。
- `capabilities`：仅 `{contextVersion:"form_context.v2",profileRef,restrictions?}`。profile绑定真实设计器四模式静态能力；不再传组件、属性操作、处理器、命名规则或协议目录。可选restrictions只表达运行时减少的授权，缺项继承已验证基线。
- `nodePolicies`、`resolvedProperties`：本轮真实节点权限／保存状态和存储／解析值，位于context顶层，不移入静态profile。
- `fieldNameRules/optionRules/supportedActionVersions/supportedProposalVersions`：从profile恢复，仅供Agent内部编译使用；网络顶层不再传送或覆盖。
- `executionResult`：前次提案的真实执行回执。

缺少 `form.add_component`、动作版本、组件目录或空白画布证明时，编译器拒绝生成完整表单。字段 `name`、`clientRef`、选项值和可写属性均由 Python 编译器校验。

组件候选按本地37类受控创建规则与本轮宿主可用目录取交集，组件级 `supported:false` 不开放。字段生成、原始新增和转换缺少组件目录时返回 `unsupported`；生成或原始新增缺少独立且非空的 `create.writableProps`、原始属性或选项更新缺少明确且非空的 `writableProps` 时也拒绝；语义属性按逐属性operations与handler授权，不以原始可写键替代。字段定义未知槽位、生命周期动作未知 payload 字段不再静默忽略；具体原因写入 summary 和 diagnostics，不交付部分动作。可补齐的字段名称、类型及真实选项缺口进入[结构完整性澄清](#提案确认前的结构完整性1236)，其他非法字段值或引用继续按校验失败中止。

目录授权针对本轮新增或修改，不要求完整快照中的未修改节点也在新增目录中。例如画布已有 `DepartmentSelect`，用户要求“生成学生信息表：字段有姓名”时，保留部门节点，仅追加已授权的 `Input` 姓名字段；不能因此整批拒绝，也不生成额外部门字段。既有节点仍须满足单层结构、非空组件名与唯一非空 ID，命名、位置、字段数和非空画布禁止覆盖等检查保留。请求新增或修改未授权组件仍明确拒绝。详见[组件动作边界](./specs/actions.md#组件动作)。

例如“生成一个禁用的姓名字段”：姓名可用 `Input`，但没有明确注册的禁用语义及写入规则时，返回“姓名字段可使用 Input，但暂时还不支持禁用，当前没有已声明的禁用属性及写入规则”。不能猜 `disabled/readOnly/edit=false/access` 或用禁止手工编辑替代，也不能忽略禁用后交付 ready。此语义选择通过提示规则和示例约束；确定性校验拦截实际 IR 中的未知属性，真实模型能否完整保留用户要求仍需平台验收。

## PC 双确认（2026-11-25）

本节规定当前唯一可写契约。新建经 supportedPresentationKinds 协商后使用 `shared.form-create-confirm`，保持 `form_agent_proposal.v1`、动作版本 `1.0` 和 `replace_empty_form`，只含 add。已有表单经三项能力协商后统一使用 `form_change_proposal.v1` / `form_change_actions.v1` / `append` / `shared.form-change-confirm`，支持字段动作与既有节点的属性 change 单项或混合；纯 append、纯属性也升级。缺少任何必需能力均明确拒绝，包括纯字段与纯属性路径。

混合输入为 `proposal.begin.result_kind=form_changes`（位于 slots），保持 IR 项目和输出 actions 的相对顺序。未指定位置的新增字段可以与删除已有字段同批，编译器按执行顺序计算追加下标及动作依赖。目标必须含 schemaId/baseRevision，属性还需 catalogVersion。新节点属性由已授权新增 props 表达。聚合与分组由 UI 投影，不增加第二份执行数据。查询与撤销保持独立；属性 rule/linkage 暂无新协议，明确拒绝。完整协商字段、保守冲突限制和真实编译 JSON 见[动作规范](./specs/actions.md#2026-11-25-pc-双确认与统一变更)。不提供旧卡片、旧可写属性包装器、旧字段动作版本或 result 格式兼容。

## 输出协议

逻辑最终 output 固定为 `{form_proposal: proposal}`，只含一份完整提案，不另包 component 或复制 props.proposal。保留 `protocol=form-agent.v1` 与既有 contractVersion；新建为 `form_agent_proposal.v1`，所有已有表单修改为 `form_change_proposal.v1`，查询为 `form_property_query.v1`。状态为 ready、needs_clarification、unsupported 或 no_change；非 ready 不带执行动作或可应用确认卡。

修改提案的共同结构：

- 顶层 `mode`：完整空白表单为 replace_empty_form，增量为 append；不得覆盖非空画布。
- 顶层 `actionVersion`：新建固定 1.0，已有表单修改固定 form_change_actions.v1；撤销单独使用 form_property_actions.v1。顶层 schemaVersion 仅是可选 FormSchema 元数据，不设白名单。
- 顶层 `actions`：每项为 `{actionId,action,payload,dependsOn,display}`，display.selectedByDefault 是布尔值。动作 ID 唯一稳定，依赖使用本批其他 actionId 且无环；引用本批新节点须依赖在前创建动作。
- 属性变更的 `preconditions.before={exists,value?}` 是原状态；新值只在 payload.value。set/copy 带 value，clear/unset/reset 不带 value，不附 after。可选 display.effects 仅说明派生影响。`display.property` 由 Agent 从同一属性规则生成本次所需的中文名称、原值选项及受控格式描述，普通字段修改的 `display.properties` 按配置键复用同结构规则；ai-chat 通用投影，不按组件再维护翻译表。元数据不授权、不执行、不写入 props。三端独立打包，须分别加载新版 Agent、ai-chat 和接受该展示字段的宿主；无元数据或未知描述安全回退原键值。没有新增模型调用或平台事件，完整[展示契约](./specs/properties.md#确认卡展示元数据)见属性规范。
- 普通修改确认的 `presentation` 仅含 kind/title：新建为 shared.form-create-confirm，已有表单变更为 shared.form-change-confirm。没有 result、validation，也没有重复的 fields/items/changes 或动作副本。

查询保留 readOnly 的 component_property_query presentation.items，无 actions；撤销保留 component_property_undo 的事务展示与顶层 actions，二者均不进入普通确认卡。完整字段和属性 JSON 示例见[三端接入说明](../doc/ai-chat-property-edit-integration.md)。

新增字段 payload 保留 clientRef、componentName、合法 props 和 target，不带持久化 ID。clientRef 以小写字母开头，其后允许小写字母、数字、下划线或连字符，唯一且原样贯穿动作和回执；它是新节点身份，UI 勾选使用 actionId。业务 name 另按 fieldNameRules 校验。已有节点以真实身份修改并保留无关属性；宿主分配新节点真实 ID 后回传 clientRef 映射，不由聊天构造。增量 append 不表示追加旧卡片列表，更不表示保存。

## 已有画布追加与最新列表

宿主每轮发送最新 `currentSchema` 和 `target.revision`，不能只发送上轮新增字段。以 `tests/fixtures/student-form-data.json` 为例，现有字段为姓名、学号、性别、出生日期、班级、联系电话、备注：

- “追加监护人和监护人电话”：输入 IR 使用 `form_fields + append` 并省略定位 target；默认插入到最后一个 `componentCategory=field` 的组件之后，缺省 category 视为字段。编译后的新增动作有明确 root index；末尾若有非字段组件，新增字段插入到它之前。
- “在学号后新增监护人和监护人电话”：模型从当前快照定位学号，也可将原样标签交给编译器唯一匹配；编译器按顺序生成 root 下标 `2`、`3` 的新增动作，避免多个字段在同一锚点后插入时顺序颠倒。
- 标签重名、目标不存在、选择为空时返回 `needs_clarification`，没有执行动作；不会静默追加到末尾。可以用 `anchorName` 或真实 `anchorNodeId` 消除歧义，也可以用 `useSelection: true` 引用本轮选中字段。
- 新增字段 name、clientRef 不得与已有字段冲突；`maxFields` 对已有字段加新增字段的总数生效。即使 `canvas.isBlank=true`，非空 `currentSchema.fields` 也不能被 `replace_empty_form` 覆盖。

受控 IR 示例：

```json
{
  "plan_items": [
    {
      "capability": "proposal.begin",
      "slots": {
        "summary": "在学号后新增监护人字段。",
        "result_kind": "form_fields",
        "mode": "append",
        "target": {"kind": "relative", "anchorLabel": "学号", "position": "after"}
      }
    },
    {
      "capability": "form.field.define",
      "slots": {
        "client_ref": "guardian",
        "component_name": "Input",
        "label": "监护人",
        "name": "guardian",
        "required": false
      }
    }
  ]
}
```

返回提案只包含本次动作，不附已有画布的完整快照或第二份展示变更列表。字段编译器输出明确 root index，按执行顺序递增；原始 root 动作省略 index 表示物理根列表末尾，与字段 IR 默认插入在末尾非字段之前不同。标签匹配、目标选择仍是输入 IR 的解析行为，最终动作固定真实目标。

ai-chat 从 actions 派生预览并维护唯一草稿。取消或删除新增建议是移除草稿动作；删除画布已有节点是 form.remove_component，同样使用字段卡且默认选中，名称和类型从宿主快照读取。纯删除卡点击“删除”后才提交所选动作并由宿主移除字段，点击前不改画布；成功提示尚未保存并保留宿主撤销。引用本批新 clientRef 的动作须依赖创建动作 actionId，缺选依赖不得静默代选。只选择连续新增中的部分项时须复验位置；仅可对整批纯新增、显式 root index 连续且可证明独立的序列按保留顺序重算 index，其他复杂位置子集拒绝或重新生成。完整规则见[动作规范](./specs/actions.md)。

类型转换的默认值、属性迁移与有损决定交给已支持处理器，不能从展示投影伪造完成。应用后刷新真实 Schema；规则、公式和选项的完整引用校验也依赖宿主实际处理器。

### 宿主接入要求（本地既有属性处理器已接入，其他能力须逐项验证）

1. 完整提案到达后校验状态、contractVersion、actionVersion、kind 与业务白名单，按 proposalId 去重。普通确认从 actions 派生展示，以 actionId 勾选；选项保留真实 value，不能以展示标签重建动作。
2. 用户编辑直接写入唯一草稿的 payload。提交 `{proposal: 最终已编辑且已选择的提案}`，不另传选择 ID、edits 或未编辑原载荷。Apply 幂等键通过宿主独立通道传递；/invoke 幂等不能替代 Apply。
3. 宿主把提交草稿作为待验证请求，重新检查固定目标、target.baseRevision、真实能力、动作版本、before、依赖、引用、位置顺序与最终候选。生成时校验不授权编辑后的动作；不允许仅因它属于原提案就跳过校验。
4. 在副本上由受支持处理器验证全部语义后原子提交，记录独立 Apply 幂等、提案消费状态和一个撤销事务。遇到冲突刷新 context 重生成，不能应用旧下标。
5. 应用只更新画布。保存由设计器与既有后端接口完成；真实 Schema、revision、unsaved 状态及新增 ID 映射由宿主回传，聊天展示以真实结果为准。

本仓库负责 Agent 生成、确定性编译和返回协议。ai-chat 已交付真实 context 的 formDraftCapabilities 支持；属性前端直接调用 `bridge.apply({proposal, applyRequestId})`，按 appliedActionIds 读取回执，无 register 步骤。applyRequestId 独立于 proposal，生成校验不授权编辑后的载荷。指定本地设计器已接入 PC Flow 既有属性处理器的新解析、草稿复验、原子应用和回执；保存仍走独立链路，其他能力不因本次接入自动开放，不能将本地验证视为三端已部署证明。

## 运行编排

### XLSX 资料转新增字段（1.2.70）

1.2.87 优化上传后材料判断：平台原生解析后的文本或表格保留真实文件、工作表、行列及完整选定范围时即可提取，无需模型读取原始 XLSX 二进制。“根据表格中的数据追加字段”加入意图示例，规则同步需求分析、人设与 Plan，明确走既有字段提案 Pipeline；不以计划、操作教程或“只有文本请重新上传”代替提案。字段长度仍仅作来源，不自行排除示例行或按同名去重。该路由约束是模型提示与既有输出策略声明，不是平台运行时强制门禁。

1.3.5 针对真实失败回复补充明确逐行保真规则及同构样例：导入表中每条非空数据行（包含“示例：”开头标题）都进入候选字段，除非原生解析明确标记为说明行或用户明确排除；不以模型的模板判断过滤行。字段长度不要求补填，也不生成长度配置。意图示例补入“根据上传的导入表追加字段”，字段提案要求最终生成 form_proposal。回归按“测试导入的数据/test123/多行文本”、“123465/time111/时间”及“示例：入职日期/example_date/日期”断言生成三条动作。所有源材料仍经既有命名、组件创建授权和完整候选校验；提示和示例不能保证外层平台一定执行 Pipeline。

预览字符数与上限不表示文件总长，不单凭 `9612/200000` 判断截断或完整。范围不明确仍业务澄清；范围已确定但 `complete=false` 时确定性转为 `unavailable`，以 `EXCEL_CONTENT_INCOMPLETE` 输出无动作拒绝，说明接入端需补齐原生解析内容，不进入重复上传／范围确认循环。多表任一不完整同样阻断整批。诊断增加 `sourceStatus/requirementStatus/sourceComplete`，均来自内部转录与提取状态，不记录正文，也不等于平台解析状态或完整性证明。真实存在且获授权的补读能力可由平台使用，本包不新增未知读取 SDK、工具或解析器。

新增回归使用模拟模型将截图同类的原生解析文本转录为 `excel_source`，通过分析、准备、等待透传、复验及最终交付得到多行文本／时间两条确认动作；单表和多表材料不完整均无动作、无业务追问。该验证不包含实际上传、平台附件注入或真实模型；本包没有平台运行时源码，不能保证 `planned_reply` 路由、全文按需读取或内部模型材料装配已修复。发布后须检查实际命中的 `design_form`、输出策略及 Pipeline 记录，并确认需求分析模型看到完整材料。

1.2.84 修复普通自然语言需求误走附件路径：未引用 Excel 资料的“生成一个审批表”不要求文件，按既有业务场景澄清；字段明确后正常生成提案。需求分析 task 不再无条件要求提取 XLSX，optional excel_source 明示适用条件，人设、委派和 Plan 同步区分“没有附件”和“引用的附件不可读”。“全部”仅对应当前问题中的业务候选，所指不明继续业务澄清，不推断为全部工作表；新增上传附件组件也不表示本次上传了需求文件。已引用、已冻结的 Excel 材料仍保留完整性与不可读阻断，不静默回退普通生成。

首期支持两类 `.xlsx`：字段说明表（字段名称、类型、必填、选项、说明等列）和普通数据表（首行为字段标题，后续为业务记录）。文件读取由平台原生解析完成，不随包重复声明 XLSX 解析器，不访问本地附件路径、对象存储或未公开 SDK。上传仍按平台附件能力准入、解析 ready、invoke attachments 传递；上线前必须验证已发布服务向本包需求分析调用实际装配的表格内容，只有摘要或不可读时明确返回 unsupported，不当成无附件继续生成。

现有 `form.requirements.analyze` 增加可选内部 `excel_source` 槽位，模型只从实际可见材料转录原始列、行及来源，代码校验并提取。字段说明表的明确配置直接进入字段需求，描述进入受控 `properties.description`；数字／布尔必填只按显式值转换，未指定不补 false。具体组件复用本地标准名与别名；“文本／单选／多选”等歧义类型留待原生逐题补齐。选项要求真实 label/value，缺编码先业务澄清；仅现有“性别：男、女”约定允许同名值，不推广到其他字段。未知有内容的配置列、未登记类型及公式表达明确阻断，不删列或替换组件后输出部分 ready。

2026-12-08 补充兼容《表单设计器导入模版.xlsx》这类字段说明导入表：注意事项不作为表头，保留实际 header_row；末尾仅有格式的纯空白行不纳入字段定义区域，区域内空行仍保留。“数据库字段名称／数据库字段名”映射新增 name，“数据库表名”仅作来源，“字段长度”明确忽略，不转成 textLengthLimit 等配置。选项兼容 `显示名=保存值`、`保存值:显示名` 及全角分隔符，可换行、分号等分项；`0:男`、`1:女` 必须保留字符串编码 `0`、`1`，前导零也不丢失。原始表头、单元格和“示例：”前缀仍保留，不猜真实业务替换值。辅助按钮按 CustomButton 创建；经用户确认，按钮数据库字段名只留在来源材料，确认摘要说明不写入画布，不强加必填或扩大按钮 name 授权。

数据表保留全部表头，每列一个字段，最多5条样本仅供模型给出独立类型建议，不带入必填、选项、默认值、范围或格式规则；手机号／编号等按语义判断，不按数字外观改变保存语义。无具体类型建议时走现有 completion 流程。两种表格每批最多20个字段，受现有字段澄清预算约束；超限要求缩小范围，不截取前20项。行列不一致、空白／重复表头、缺字段行和未读完整分别明确报错或澄清；多工作表／多区域无明确选择时先询问，不默认第一张。

`excel_source` 是本项目模型 IR 扩展，不是平台附件返回结构或新网络参数。单表保留文件名、工作表、1起始 header_row／可选 start_column、表头、原始行、完整性和类型建议；明确选择多表时使用顶层 file_name／complete 和有序 tables，每项独立保留单表来源，不与顶层单表范围混用。用户明确排除子表单容器或同意平级提取时设置 flatten_subforms=true，才允许把“子表单-XXX”内的字段作为平级新增；否则先澄清，不伪造容器。按 tables 顺序再按行顺序提取，合计仍最多20项，任一表不完整、不支持或命名冲突均不能返回部分 ready。来源单元格由代码计算，供冻结需求及排查。字段说明表必须包含全部选定定义行，数据表只要求完整表头且允许记录采样；模型转录的真实性与 complete 判断仍需真实平台验证，代码不能证明模型未遗漏原文。原始材料及澄清答案通过现有检查点保存，不使用全局会话状态；补充选项编码后重新分析，并保留文件、字段顺序及其他明确配置。

提取通过后，代码直接构造已有 `form.field.define` IR 并使用完整独立宿主快照整批编译，不再调用第二次模型改写字段。未知必填保持未指定，组件创建、独立新增语义、端／布局、引用、命名和动作版本检查不放宽。已有画布只追加；明确插入位置保留真实 target，不能自动覆盖同名节点；空白画布的字段操作仍先确认准备表单。缺类型／真实选项继续现有原生澄清，只有整批通过才交付确认卡。最终 `{form_proposal: proposal}`、唯一 actions、确认及 Apply 协议不变。

当前验证覆盖原生表格材料的提取、该导入模板三张工作表的5个平级组件、真实 profile 编译、完整字段保留、类型补齐、选项编码补充、无表单引导、不可读与创建授权拒绝；未验收真实 XLSX 上传、平台模型装配、模型转录、宿主 Apply 或部署。JSON、填写模板、图片识别及复杂布局仍属后续范围。详见[动作规范](./specs/actions.md#xlsx-需求材料转换1270)与[实施计划](../doc/attachment-form-requirements-plan.md)。

1.2.84 的本地回归覆盖无附件审批用途澄清、带原问题的“全部”答案经过分析／复验检查点保留六项审批字段、真实不可读附件保留拒绝及最终正文。最终交付在结果信封返回独立 display_summary，直接使用提案摘要，仍待澄清时附上原问题，避免最终正文模型重新引入附件要求；不放进 output 或 actions。自然语言来源判断仍由平台模型执行，本地样例与模拟调用不能证明真实模型已正确判断；发布后需在无历史附件的新会话及原会话分别验收“生成一个审批表→业务回答／全部→确认方案”，并确认最终平台正文采用 display_summary。外层 Plan 也须消费更新后的人设和委派说明。

### 默认表单业务域（1.2.35）

2026-12-01 用户确认：当前员工是【表单AI Agent】，所有对话默认处于表单业务域，优先于通用表格生成。“生成／创建／新增一个学生表”均按设计器中的学生信息表单理解；动词和省略“表单”二字不改变业务域。澄清仅围绕当前需求缺少的表单项、名称、描述、校验、选项、组件、分组、布局和提交后联动等配置，不询问 MySQL、SQL 建表、Markdown 表格、Excel/CSV 或输出文件格式。已知信息不重复问，不把全部方向变成必答清单；明确域外请求说明职责限制，不切换到通用生成。

`register_agent()` 使用 SDK 已声明的 `use_replace_intent(families=[form_family])` 完整提供表单主意图集合，替代先前仍保留公共意图的 append 配置；唯一 design_form intent 和 fallback 均指向原有表单 Pipeline。表单域规则同时进入 manifest 人设／委派、family boundary、intent description、Plan success_criteria 和 Native Capability task/prompt_rules；三种动词都有识别示例与字段澄清示例。关键词只作模型识别辅助，不使用关键词代码猜测用户需求或更改无表单前置确认。

这些业务方向不自动授权配置：名称／描述写入、格式校验、分组、布局和提交后联动仍须有本地处理器、受控 IR 及本轮宿主能力，缺失明确说明限制，不收集无法执行的配置。既有单层 Flow、PC 属性修改和接口依赖项暂缓约束保持有效。

验证边界：本地测试覆盖 replace 注册声明、规则传递、示例 IR 到原生澄清与回答后编译；没有确定性自然语言领域分类器或任意话术拦截器。第三方指南将 replace 限定为注册期／builder-local 验证，未验收真实平台 Run E2E。重新打包部署后须用真实模型验证三种动词均路由 form_design/design_form、进入表单 Pipeline 并产生业务相关的 interrupt；若平台在 Pipeline 前仍生成域外问题，需在平台的意图／Plan 澄清层排查，不能宣称包内校验已覆盖该层。

### 静态能力本地化与按需规则（2026-12-04）

问题澄清、字段草稿修复与回答后的整批编译共用此版本的宿主快照。旧版澄清分支要求网络顶层 supportedActionVersions 的条件已失效；静态动作版本由 profileRef 恢复，restrictions 只能收窄。缺完整快照、引用不匹配或必需授权被关闭时，报告实际能力错误，不向业务用户追问协议键。候选冻结编译保留原始能力诊断并返回 unsupported，不将其转成普通校验异常。遇到“宿主未声明统一变更协议、展示组件及动作版本”时，须结合本轮真实 context/profileRef、restrictions 和正在运行的插件版本排查，不能仅凭界面事件断定哪一项缺失。

网络context只传一个已核验静态能力引用与动态事实：

```json
{"snapshotScope":"full","capabilities":{"contextVersion":"form_context.v2","profileRef":"sha256:0af7c69f9ecae586ff4277d2567e72bf304f954d50101d936f219a9af563d9fd"},"canvas":{"deviceMode":"pc","layoutMode":"flow","isBlank":true},"currentSchema":{"fields":[]}}
```

实际请求另含真实target/revision/requestId/selection及节点策略、resolvedProperties等。上例仅展示输入形状，不授权省略并发或节点保护信息。完整画布每轮重新获取，含全部未保存编辑；只有发给模型的内部视图按需投影，编译快照不裁剪。

更新真实导出的能力基线时，须同步以上引用、`doc/*-context.example.json` 以及固定真实引用的生产回归测试，不通过兼容旧引用或修改生成的指纹绕过版本校验。选择组件的新增／转换测试保留原始需求作为输入，最终提案按数字编码断言；已保存字段的普通选项编辑测试使用既有数字编码，旧非数字编码另验拒绝改码。

包内 `capability_profiles.py` 来自真实设计器全builtin注册的四模式构造结果，保存组件、create/原始writableProps、逐属性operations、真实handler、动作和展示协议、propertyEditing及命名约束。生成文件使用标准库 LZMA／Base85 无损存储以满足上传包大小限制，导入后还原同一份完整 JSON 数据；能力、校验规则及真实指纹不变。按本轮canvas选择模式，并施加可选 `restrictions={capabilities?,supportedActionVersions?,supportedProposalVersions?}`。缺项继承；数组只能子集，布尔只能关闭，未知字段或扩权整批拒绝。null只可删除组件、该组件create/原始writableProps、具体属性或逐动作版本授权；不能删除devices/layouts、命名约束或禁用开关。fieldNameRules/optionRules/unsupportedIntents不可通过子集放宽。完整规则见[profile合同](./specs/properties.md#静态能力profile合同2026-12-04)。

profileRef同时绑定四模式能力和属性规则集合。37类/698条真实执行定义（204份去重合同）仍由 `execution_contracts.py` 保存；中文名／说明继续由 `PropertyRule` 同源维护。普通规则知识不自动授权，只有匹配profile才恢复真实静态基线；节点权限、操作开关和PC Flow门禁独立保留。不兼容v1／完整目录，不允许请求覆盖静态版本、Schema或处理器；引用不匹配明确拒绝，需构建期同步，运行时不读取其他项目。

`generate_form_proposal()` 内部先用轻量组件/节点索引分析完整需求范围，再由Python读取相关本地规则，向第二次Native Capability调用提供选定组件/属性的值结构、当前值与约束；生成现有受控IR。分析包含复制/引用来源和位置锚点，不用关键词或只按selection裁剪；缺少、非法范围不回退全量注入。第二次能力声明只展开本轮组件；模型上下文中的新增语义属性也按本轮属性范围及依赖裁剪，不因 profile 新增创建授权就附带该组件全部新增属性规则。未指定范围的本地完整规则视图保持不变，模型视图不改变编译器的完整创建授权。编译器始终使用独立完整宿主快照，依然整批校验、失败关闭，最终输出/确认卡/Apply协议不变。

已有画布组件共用第一阶段的 `propertyIndex`。索引从本地注册规则生成，按画布中实际出现的组件类型各提供一份语义键、面板名和识别别名。该索引用于识别需求。第二阶段才加载本轮请求及其依赖的已授权属性的类型、值映射和操作说明。附件的「附件大小限制」「文件类型限制」「按钮文案」作为识别别名维护在组件定义中。

宿主稳定导出（在设计器项目执行）：

```sh
DESIGNER_PROPERTY_CONTRACT_EXPORT=/绝对路径/designer-property-contracts.json pnpm --filter @ai-form/designer exec vitest run tests/ai/property-definition-reference.test.ts --maxWorkers=1
DESIGNER_CAPABILITY_PROFILE_EXPORT=/绝对路径/designer-capability-profile.json pnpm --filter @ai-form/designer exec vitest run tests/ai/designer-capability-profile.test.ts --maxWorkers=1
```

本仓按顺序执行 `python3 -B sync_component_contracts.py /绝对路径/designer-property-contracts.json` 和 `python3 -B sync_component_contracts.py /绝对路径/designer-capability-profile.json`。二者均可追加 `--check` 无写入复验；脚本验证逐条／属性集合及全profile摘要，并检查profile不超出真实执行定义。新组件或执行语义改变须先更新真实宿主、重导出并审查同步，不能只换摘要；测试通过后分别发布设计器和Agent。

1.2.59 从当前设计器重新导出并同步完整四模式基线，修复 `CAPABILITY_PROFILE_MISMATCH`。PC Flow 补入真实 `componentCreation`、`componentConversion`、独立创建属性及新动作版本；其余三模式和属性规则集合指纹保持不变。仅已解析包内基线的 `components.*.create.properties.*.valueSchema` 使用96层元数据预算，避免树形创建 Schema 阻断已有属性操作；网络输入、字段值、默认值仍受30层限制，非有限数值、原型键和容器数量检查不放宽。未知引用仍拒绝，不以手工替换摘要或跳过校验兼容旧发布。

正常路径是两次内部模型调用，不新增平台事件或SDK工具。规则说明查询仍从本地注册表确定性生成；README/specs Markdown不进入模型。第一阶段只见轻索引，第二阶段只见本轮规则；真实平台自然语言覆盖、token/延迟、部署仍需验收。

1.2.55 修复新建表单被误标为 `knowledge_only` 后中止的问题。仅询问组件或属性规则属于知识说明；待确认的表单提案、当前值查询及对应业务澄清均不属于该范围。若编译器判定知识说明范围与生成的 IR 冲突，丢弃该 IR，使用同一原始需求、澄清答案和完整宿主快照重新分析并生成一次，记录 `FORM_REQUIREMENT_KNOWLEDGE_SCOPE_RETRY`。仍冲突则保留 `form_requirement_scope_mismatch`，不发布提案。普通规则范围错误和能力拒绝不会触发此重试，授权及整批校验不放宽。

`design_form` intent 指向单一 `form_proposal_generation` Pipeline，当前注册采用[逐组件检查点流程](#130-逐组件检查点流程)：`form_work_plan` 规划骨架，独立前置等待与回答解释，再逐组件生成、澄清和汇总，最后通过 `form_work_assemble` 与 `form.proposal.generate` 整批校验交付。规划、片段生成及业务回答解释均设置 `include_conversation_context=true`；原始需求和本任务累计问答独立保存在检查点中，历史提案不替代当前画布或授权。前置场景与组件普通业务澄清共享10轮上限，等待重入不重跑已完成模型，每个步骤最多一次模型调用。所有前置步骤只输出 internal 数据，最终仍只有 `{form_proposal: proposal}` 与一次 `form.proposal.completed`。旧 `form_requirement_analysis` 等 helper 留作独立回归，不再注册为第二条生成链；旧内部检查点不兼容。

### 提案确认前的结构完整性（1.2.36）

直接生成与澄清后生成都必须先通过 Python 编译器；是否问过问题、是否已确认场景或平台计划，均不能替代字段结构校验。只有整批编译通过才输出 ready 和新建／变更确认卡。字段定义要求合法且唯一的 name/client_ref、名称和本轮授权组件；选项组件必须有非空的真实 label/value 选项，业务值不可重复，数量遵守宿主限制。

`completion.py` 将可补齐的业务信息缺口转成 `needs_clarification` / `clarificationKind=form_completion` / `FORM_INFORMATION_REQUIRED`：form_fields 无字段、字段定义缺名称或类型、选项缺失／空值／非法对象／空显示名或业务值／重复值／超过数量限制。原始新增选项组件及已有节点的 options 更新（含 update_component.changes.options）同样检查选项，防止通过原始动作绕过。其他非法身份、引用、位置、未知属性或缺少能力仍按既有失败／unsupported 规则处理，不把系统错误伪装成可用业务选择。

非执行 `formCompletion` 冻结整份输入 IR、当前待补齐位置和槽位、宿主指纹及编译标志；没有顶层 actions/mode/actionVersion/presentation。受控创建 `props.options` 与字段基础槽位、已有画布的嵌套字段草稿共用业务问答补齐，其他静态配置和动作顺序保持不变；类型候选仍取本地创建规则与当前宿主模式、授权的交集，保留标准中文名和既有识别别名。等待调用已有原生 clarification.request，每次只问一项，复用组件候选和选项解析规则；除下述已确认的新增性别同名值约定外，真实业务值必须由用户提供，不猜值、不将选项组件换成文本框，不用默认选项占位。回答只替换当前业务槽位，已有字段、选项中用户要求保留的内容、动作顺序、目标和其他配置不得静默改写；提示用户提供完整修正选项，避免丢失原有部分。无字段时先收集一个字段名称，再问类型；技术身份沿用确定性 field_N 分配并交原命名规则复验。

1.2.43 修复已有画布追加“姓名和性别”时，field_draft 内部编译返回 form_completion 却被 compile_draft 升级为 ValueError 的路径。本地已复现与“需要补齐性别”相同的失败摘要。现在补齐位置可指向嵌套基线字段或候选补丁，保留整份 IR、两个新增字段及插入位置；基线选项回答即完成同字段 data_source 歧义，不重复提问。仍有其他组时继续原分组引导，候选补丁补齐后仍须选择候选；没有剩余组则整批编译后直接交付确认卡。取消、暂停、稳定重放及宿主指纹检查沿用原规则。

新增性别可使用已确认的男、女两项，具体单选组件仍须本轮授权；信息齐全直接生成，不强制造题。若模型已输出待确认的缺选项草稿，仍按真实回答补齐，不能仅凭字段名偷偷补选项。2026-12-09起四类选择组件的真实选项名称均可经自然回答收集，最终保存值统一唯一数字串；该性别场景默认1、2，覆盖历史同名中文值约定，不覆盖其他选项范围。编译器验证完整结构；真实模型与平台等待仍需部署验收。

回答后整批重编译；还有缺口继续提问，全部通过才产生可确认提案。初次准备和普通场景回答后的最终生成都接入该分支，不会因第一次场景澄清已结束而直接中止缺选项的提案。不再调用模型重写冻结 IR，也不接受部分 ready。取消为 no_change；暂停、轮次耗尽、缺少 SDK 均保留非执行草稿，必需选项不能“稍后编辑”后放行。本轮最多120题，max_rounds=128，问题 key 基于冻结内容及轮次稳定生成；宿主快照变化或非法选项身份阻断。formCompletion 仅为检查点／非执行状态，没有新增对外恢复参数或宿主动作，不能使用旧 fieldClarification 恢复入口恢复该类型。

验证覆盖完整表单直通、三种选项组件、名称／类型／选项逐题补齐、多字段与混合删除的顺序、普通澄清后的补问、重放、取消和宿主变化。平台在进入本包 Pipeline 前的通用计划确认不由本包重新定义，实际等待恢复与 UI 仍需线上联调；用户编辑后的草稿、并发 revision 与宿主运行时状态仍须宿主复验，不能保证任意编辑或外部变化后 Apply 永不失败。

### 无表单实例时的字段操作前置确认

当前宿主已约定 `currentSchema.fields=[]` 且 `canvas.isBlank=true` 表示无表单实例；即使 target 有 formId，也不据此绕过引导。单独缺少快照、空选中或缺少 isBlank 不能证明无表单。无表单时用户要求新增、删除或修改字段，先输出非执行引导，选项为“生成表单”和“取消”，不自动创建、应用或丢弃原字段要求。已有表单继续按现有增删改路径处理。

无表单时 Native Capability 的每个 proposal 状态都要求 `request_intent=form_creation|field_change|other`；模型按完整语义分类，运行时校验不能缺省。`field_change` 或空画布上的增量修改由编译器转为 `clarificationKind=form_creation_required`，不输出 actions 或应用卡。分类依赖模型语义判断，不能宣称已确定性证明自然语言意图。明确请求生成表单仍走原路径。

平台原生 `clarification.request` 使用稳定 key `form_creation_confirmation`，仅接受固定选项，不接收自由文本作为确认。确认仅允许准备空白表单草稿；`hasCurrentForm=false`、`draftFormSchema.fields=[]` 不代表创建了真实画布或修改宿主 context。随后进入[逐题字段澄清循环](./specs/actions.md#确认后的逐题字段澄清循环)，字段信息完整才生成 `form_fields + replace_empty_form` 提案。初始状态项目新增 `field_requirements={fields:[部分字段对象],unsupported_reason?}`，只提取用户明确值；生成一个字段用 `[{}]`，生成姓名字段只保留 label，不猜 Input 或 required=false。生产回调缺此结构时失败关闭。新模块 `form_generation/field_clarification.py` 保存部分元信息、逐题等待与整体编译，原有非空画布分组引导不受影响。

每次仅问一题，固定名称→组件类型→该组件已授权且可由基础槽位表达的待补属性；已明确的受控 props 保留并按组件创建规则复验，不能将已有属性目录当作新增授权。模糊回答继续同一槽位的新轮次，不重复已明确值。必填、占位提示可延后，真实 options 是选项组件必需信息。用户选择“剩下稍后编辑”后，仅在名称/类型/真实 options 齐备时生成，未指定的 required 不补 false，summary 标明待编辑；基础元信息仍缺则保存非执行草稿。其他创建配置仅取组件受控 schema 与本轮 create 授权的交集，例如附件静态按钮／数量和日期区间格式已有有界入口；未开放的复杂默认、最大长度、数字范围和单位等仍明确拒绝而不猜配置。字段业务 name/client_ref 缺省可确定性分配，再走原命名规则校验，不由名称推断控件或属性。

等待每题使用字段草稿身份、轮次和已知内容生成稳定 key；全流程 max_rounds=128，每次恢复最多120条新问题，超预算/平台 exhausted 保留非执行草稿而非猜测生成。等待重放不调用模型；收集完直接结构化编译，只交付一次最终事件。取消返回 no_change，暂停保留 fieldClarification（含原需求、pendingIndex、fields、deferred、queuedRequests、状态）；中途新需求先询问继续当前字段还是暂停，不覆盖 pending。新需求记录为待处理，跨需求执行仍须消费端携带最新宿主 context 另发请求，不伪装已执行。下一次可用原业务输入 `{resume_field_clarification: 上次未完成的proposal}` 恢复，复验字段结构及除 requestId 外的宿主快照，再原生确认；revision/能力变化拒绝恢复。此为项目业务输入，不新增平台 SDK 方法或事件。无 SDK 保留非执行状态。详见[动作规范](./specs/actions.md#无表单实例的前置引导)。

### 场景引导与槽位补齐

“生成一个审批表单”等缺少业务用途、也没有明确字段清单的请求，模型返回 `proposal.needs_clarification`，以 `scenario_options` 提供三个符合当前语境的 `{label,description}`。编译器检查数量、非空、重复和保留入口，分配稳定 ID 并追加“其他”，形成四项 `clarificationOptions`。审批场景示例为请假、采购、报销；其他主题动态生成，不能照搬审批菜单。语境匹配由模型规则和示例约束，真实模型效果须平台验收。明确用途或字段时直接生成；属性、目标歧义不强制凑四项，继续使用已有 question/choices。能力不足仍 unsupported，不静默缩减需求。

旧引导 helper 的等待步骤使用 SDK `context.clarification.request`，稳定 key 为当前 pipeline step 范围内的 `form_requirement`；当前逐组件注册使用组件／配置组／轮次组成的稳定 key，前置范围使用独立 step；不会在同一等待身份下换题。选择“其他”时在独立 key `form_requirement_other` 收集文本；这是第二次原生请求，仍允许自由文本。候选在前置检查点冻结，等待步骤重入只重放同一问题与答案，不调用模型。普通选择只按冻结候选 ID 解析标签，不能提交候选 value 覆盖语义。回答、原始输入与累计 `clarificationHistory` 一起交给原生成器，最新可获得的本轮宿主 context 仍是编译依据。用户取消返回非执行 no_change（平台若已终止 Run 则不会继续 handler）。

场景分支每轮支持一个引导问题及可选的“其他”文本补充；补齐后若仍有新歧义，在原 Run 的下一轮检查点继续原生澄清，最多10轮，不无限追问或猜测。缺失宿主上下文不向业务用户追问技术参数。SDK 未提供澄清入口时保留非执行提案，消费端可展示问题，不假装已创建 interrupt。原始需求、问题和答案只通过步骤检查点传递，不使用模块全局会话状态、不自行创建新 Run。

平台负责 `interrupt.waiting(type=clarification)`、resolve、轮次、终态和恢复；表单 Agent 不自行发布这些事件。回答只确认需求，最终 actions 仍须用户另行确认后由宿主验证应用。原 Run 恢复不保证画布实时刷新，宿主必须继续校验 revision；冲突时刷新上下文重生成。resolve 在接口参考中标为部分可用，本地 SDK 替身测试不代表线上链路已部署。

### 字段级分组引导（1.2.17）

已有非空单层 Flow 表单插入字段组合，且字段槽位存在歧义时，模型应提供 `proposal.needs_clarification.slots.field_draft`。`field_guidance.py` 冻结一句话预填、完整字段组合、插入位置及真实候选；按字段将语义、控件类型、校验、数据来源、字段属性分别分组，只显示有歧义的组。明确需求继续直通；场景推荐仍为三个加其他。

1.2.32 修复已有画布“新增一个字段”在准备阶段被中止的问题：field_draft.begin 的模型 Schema 与编译校验同步支持 `form_fields` 或 `form_changes` + 显式 `append`，允许可选 `request_intent=field_change`。此前这两类合法槽位均可能命中同一笼统报错，尚未进入澄清步骤。现分别报告非法模式、类型与未知槽位，并提供已有画布新增字段的生成示例；原生分组收集后仍整体复验再交付统一变更提案。范围及排查见[字段槽位草稿](./specs/actions.md#字段槽位草稿)。

语义未定（如“添加一个字段”）推荐完整字段名称、控件和有依据的属性；手机号等语义明确时仅展示实际歧义槽位。完整语义候选与属性组不可重叠写入，跨控件残留属性只允许显式 unset 并整体复验。前置生成后检查结构化 clarification_kind；未分类普通澄清或字段引导缺草稿时，宿主上下文齐备才允许一次受控修复，再失败明确中止；等待重入不重跑模型。缺上下文明确报告，分类依赖受控模型语义判断，不以简单关键词替代。

用户已明确采购事项、采购物品、数量、预算金额、申请说明等名称，仅组件类型待定时，模型按字段生成 `control` 组，不再把它们当作名称未定的 `semantics` 组。纯类型组内部标题显示“选择字段类型”，每题直接显示“采购事项用什么类型？”等实际名称；已明确名称与顺序保持不变。混合题组仍为“选择字段”，其中已明确名称的类型题同样带名称。外层“问题澄清”标题不变。

候选携带 Agent 内部结构化 patch，标签为最终结果、最长16字，不以选择/设置/配置开头。新增字段语义题从冻结候选中抽取最多3条业务推荐，其他题每页最多5条，另有自定义入口。组件目录只在自定义分支展示为单选下拉。原生 SDK 接收冻结的 id/label，以及语义题自定义分支的标准 children/selectable 树选项，完整分组一次提交；回答查表合并，整体复验后直接调用 `form.field.define` 编译链，不再调用自然语言生成器。

1.2.40 起用户可见内容使用业务问答，不拼接模型 prefill/reason 或内部字段对象。外层流程大标题保留“问题澄清”；内部题组说明“选择字段”和小标题“第1个字段选什么？”不替换流程标题。2026-12-03 调整为点击“自定义”即在当前题内展开“字段标题”输入框与“字段类型”下拉框，填写后一次确定当前原生题组，不再先提交推荐组、再发第二轮标题／类型表单。推荐与多个自定义字段可同组提交；组件标准中文名只来自本地受控创建规则与本轮宿主新增目录、可写属性、端和布局的交集，没有预选类型。其余配置按需补充；选项组件仍需真实选项，每行“选项名称=实际保存的值”。题组身份及输入控件接入见[三端接入说明](../doc/ai-chat-property-edit-integration.md#22-字段级槽位引导agent-1217)。

同题表单沿用原生树选项和文本回答：新 key 带 `:inline`，自定义分支包含冻结的类型选项；ai-chat 将标题与本题类型 ID 编码为一条内部业务 text，用户只操作输入框和下拉框，历史显示中文标题及类型。后端严格校验业务标记、精确字段和本题冻结 ID，不接受额外配置或跨题／旧版本类型。模糊标题只补问名称并保留已选类型。明确输入通过整批校验后直接生成待应用提案。

不要求用户填写 JSON 或槽位键，也不把任意一句配置要求解释成字段名或规则。模糊回答重新提问，每项最多三次补问；原生请求统一 max_rounds=128，为四次修改内的补问预留预算，仍遵守平台 input_enabled 与末轮限制。更换组件需要删除原选项时单独确认，不静默移除。结构缺口补齐分支也用中文选项清单描述已有内容，不输出原始选项数组。

1.2.42 同步明确标题层级：ai-chat 外层折叠头固定显示“问题澄清”，内容区再显示“选择字段／自定义字段”及短问题；提示与文档不再将内部题组说明称为流程大标题。自定义字段、类型授权、原生回答和最终提案契约保持不变。

字段定义当前使用基础槽位及组件显式有界 props：校验仅接受适用且授权的 required，数据来源组仅能表达有依据的静态 options，字段属性组除适用 placeholder 外可携带该组件已登记创建键。受控 props 仍须在冻结候选、回答合并和最终编译时复验，不能设置动态数据源、11位/正则、禁用或未登记的字段属性。明确要求无法表达时必须 unsupported，不能通过更换类型或省略值降级。未明确的必填不自动设为 true，类型标签不能成为规则依据。

未使用同题自定义时，分组回答后用中文列出全部待新增字段的名称、组件、已确认必填状态、占位提示及选项，并询问是否生成提案；提供“按以上内容生成提案”“返回修改”“换一组推荐”。题面不输出 client_ref/name/component_name 等内部键或字段数组，并说明提案仍需后续确认应用。重新生成在已冻结且已验证的候选池中换一组，保留确认值并提供保留当前值入口；候选不足不会凭空追加。回退恢复本轮回答前的字段值与确认状态；四次分组修改为上限，超限失败关闭。所有问题/选项均绑定确定性的草稿 ID 与递增版本；重入只重放原生澄清记录，不重跑模型，旧版本回答、缺题和宿主快照变化均拒绝。具体 IR、接入限制及示例见[动作规范](./specs/actions.md#字段槽位草稿)和[三端接入说明](../doc/ai-chat-property-edit-integration.md#22-字段级槽位引导agent-1217)。

已有画布只收到「新增一个字段」时，可在组件范围为空的情况下进入问题澄清。同题自定义新增字段的内部名称取最终标题的拼音首字母，加下划线和四位随机小写字母或数字，比如「采购数量」生成 `cgsl_a1b2`。取不到拼音时使用规范化的组件名，比如 `input_textarea_a1b2`。选项类组件缺少真实选项时仍需补齐。

上述表单使用原生分组澄清，不新增 SDK 参数、事件或确认卡；同题输入框与下拉框需要配套 ai-chat 业务渲染，旧消费端不能完成同题表单提交，须更新匹配产物。缺少 request_group 时保留非执行提案，不降级逐槽位追问。最终仍是唯一 actions 草稿，选择推荐或生成提案均不授权应用或保存；插件和聊天组件更新不代表平台或设计器已经部署。

### 生成与交付约束

1. 从 handler 的 `step_context.context` 归一化并隔离本轮宿主快照，不从历史对话补猜画布状态。需求分析和方案生成的子编排模型调用显式设置 `include_conversation_context=True`，将平台会话历史加入本次模型请求；无关历史由提示规则排除。生成器接收宿主快照副本，编译器通过本轮闭包使用同一份权威快照；不依赖 Native Capability 回调的第二个参数重新读取宿主状态。模型上下文同时投影平台提供的 `proposalId`，用于辨认页面最近应用提案的关系；它不是需求或授权。历史提案不能替代本轮快照、目标、修订或能力。
2. Native Capability 只生成受控 IR，根对象统一为 `{"plan_items":[{"capability":"...","slots":{...}}]}`；一个 `proposal.*` 状态，新建时再生成若干 `form.field.define`。
3. Python 编译器完成字段名、选项、组件、可写属性、单层 Flow、已有画布锚点和动作版本校验。平台回调仍使用文档签名 (ir_payload, context)，支持位置和关键字调用；第二个参数只用于脱敏诊断。handler 快照缺失 currentSchema 时返回 HOST_CONTEXT_REQUIRED 澄清；网络 capabilities 必须是匹配的 form_context.v2 profileRef，完整快照和具体能力错误按实际诊断返回 unsupported。网络顶层 supportedActionVersions 已禁止传入，动作版本由 profile 恢复并受 restrictions 收窄。编译器不从回调借用其他上下文，不生成动作；其余业务校验失败返回 failed、form_proposal_validation_failed、具体原因及 abort_run: true，阻止平台继续通用 final_response；不把无效提案作为成功结果。未知运行时异常仍交由平台处理。
4. Native Capability 的返回值先归一化为步骤结果字典，兼容普通映射和通过属性暴露 `status/output/diagnostics` 的 SDK 结果对象，避免因非 dict 返回值跳过后处理。失败结果保留 `error_code/artifact_ref` 及原始诊断，统一设置 `abort_run: true`；缺少最终提案也按失败终止。提示词始终约束设计器表单场景，失败后不转问 Excel、CSV 或重复索要已明确的字段。handler 的最终 `output` 仅为 `{ form_proposal: proposal }`；对校验通过且可展示的 `ready` 结果，Python 在原提案的 `presentation.kind` 使用对应注册组件 ID，不复制提案为 `component.props.proposal`，不接受模型任意指定组件 ID。平台标准 `pipeline.step.output.completed` 的事件类型和步骤键不变。
5. 保留原有的单次业务事件 `form.proposal.completed`，`block_id/title/status/proposal` 等原 payload 字段不变，仅移除重复 `component`；每个逻辑 output 或业务 payload 内完整提案只出现一次。不额外发布组件事件、骨架或逐字段事件。
6. ai-chat 对完整文本 JSON、state 快照、标准步骤、自定义业务事件及历史回放统一校验、投影并按 `proposalId` 去重。设计器仍在用户确认后通过独立 Apply 幂等键事务应用，保存和回传 ID 映射由宿主负责。

| 结果 | `presentation.kind` | ai-chat 行为 |
| --- | --- | --- |
| ready 新建 | `shared.form-create-confirm` | 从 actions 派生展示行，按 actionId 勾选并编辑同一草稿 |
| ready 已有表单变更（字段/属性/混合） | `shared.form-change-confirm` | 从 payload、preconditions 和 display 派生属性行 |
| 只读查询 | `component_property_query` | 保留 readOnly/items，不提供修改入口 |
| 事务撤销 | `component_property_undo` | 使用专用撤销入口，不能进入普通确认卡 |
| 澄清、无变更或失败 | 保留状态与领域语义 | 不渲染可应用确认卡 |

ready、有效契约、匹配 kind、注册组件与当前业务白名单必须同时满足。无效、未知或字段/属性错配 kind 不渲染，也不尝试另一种卡片兜底；kind 不授予执行资格。旧展示 kind、显式 component、result.actions 和旧字段/属性列表均不进入本次单一契约解析，不维护双格式历史分支。

步骤返回的顶层 `diagnostics` 保留平台原有诊断，并追加 `FORM_HOST_CONTEXT_TRACE`：`stage=handler/compiler`、入参类型、提取后的上下文类型、白名单内的协议键名，以及 `requestId/target/currentSchema/capabilities/supportedActionVersions` 在原始上下文中的键存在标记。`capability_resolution` 单独记录 `missing`、`resolved`、`empty_or_legacy` 或实际校验错误码；键存在不代表授权生效。compiler 记录 `compile_source=handler_snapshot`。不记录字段值、任意业务键名、Schema 内容、用户输入、业务 ID 或令牌，也不把诊断加入 `output` 或业务事件。可从 `pipeline.step.completed` 的 `diagnostics` 或 `specialized_builder.context.snapshot.output_pipeline_result.step_results[].diagnostics` 检查；事件透传以目标平台实际行为为准。handler 诊断同时记录 `native_result_type`，用于确认原生生成 helper 的实际返回类型。完整提案、业务事件和 handler 诊断同时缺失时，先检查是否运行了包含结果对象兼容修复的版本，再检查平台透传；新版本不再输出独立 component，不能用它的缺失判断异常。handler 完整、compiler 标记缺失时，快照绑定仍可正常编译。每轮缺失上下文仍返回澄清，不用默认画布绕过检查。

字段行和属性行都是唯一 actions 草稿的 UI 投影，不单独持有执行副本。选项标签用于展示，真实 value 与其他配置在 payload 中保留；用户编辑写回 payload，不能由卡片文案反推操作。/invoke 幂等键只防重复创建 Run，不能替代 Apply 幂等。标准步骤与业务事件透传、状态/历史持久化、SSE 断线补发及三端应用仍须在目标平台验证，本地检查不等于线上部署。

### 1.2.51 属性输入诊断包

`INVALID_INPUT` 在提案 `diagnostics` 中明确区分属性 IR 与归一化宿主上下文，提供脱敏路径、原因、类型及深度／数量上限，标记 `diagnosticVersion=property-json.v1`；摘要包含同一原因，便于完整流日志回传。不会记录业务值、节点 ID、任意业务键或令牌，不放宽30层网络JSON数据及其他校验；静态Schema已从网络移至包内，不再保留旧目录128层特例。具体字段和脱敏规则见[属性输入诊断](./specs/properties.md#json-输入失败诊断1251)。该错误不证明快照缺失或插件过旧。本地合法22项下拉单选回放可通过，不替代真实平台生成 IR 的验收。

上传并启用新包后，使用原请求及最新宿主上下文重试；若仍失败，提供带上述诊断的新一轮完整流日志，不手填节点／选项身份，也不缩减原配置掩盖异常。1.2.49原包保留，诊断版不是绕过异常输入的兼容路径。

## 更新包与入口加载

`bootstrap.py` 使用 `from .agent_definition import register_agent`，由平台在固定 Revision 包命名空间中加载；包内模块全部使用相对导入，不手动注册全局模块或改写 `sys.path`。入口应通过平台包加载器导入，不能作为独立脚本执行。

上传 ZIP 根目录包含 `manifest.yaml`、`bootstrap.py`、`agent_definition.py`、`README.md`、`form_generation/` 及 `specs/`；递归包含动作和组件子包源码、业务规范。发布包不包含 `tests/`、测试数据、`__pycache__/` 或隐藏文件；测试在源码目录运行。升级保持原 `agent_key`、`plugin_key`，提升包版本，通过“更新代码包”上传并重新校验发布。

请使用仓库根目录的 `python3 -B package_agent.py` 生成上传包，避免直接压缩整个源码文件夹。首次运行全量回归；源码、测试／fixtures、规范、根脚本与资料、doc 及 Python 环境内容未变时复用成功测试缓存，变化或缓存无效时自动重测；`--retest` 可强制全量重测，`--output /tmp/form-agent.zip` 可指定产物。缓存位于根目录 `.cache/form-agent-package/`，不进入 ZIP。脚本每次都检查 ZIP 实际字节的 CRC、文本编码、Python 语法和相对导入依赖，不重复解析同一条目；任一失败或运行期间输入变化都不会替换正式产物，并显示分段耗时。回归测试直接从 ZIP 原始字节加载两个独立 Revision 的入口，并通过 SDK 接口替身验证注册调用；真实 SDK 的兼容性仍需在平台校验。

遇到 `bootstrap_load_failed` 时，应检查 ZIP **内部原始字节**。本机能打开或解压后能执行，不能证明平台拿到的是可执行源码：文件透明加密可能让压缩条目包含 `%TSD-Header-###%`、空字节等二进制内容，导致平台报 `source code string cannot contain null bytes`。这类条目应通过上述脚本从可读取的源码重新打包，不应通过修改相对导入规避。

## 校验

本地测试无需平台 SDK：

```sh
python3 -B -m unittest discover -s specialized-agent-package/tests -q
```

回归须覆盖四种提案状态、10 种生成组件、唯一 actions 草稿、无重复快照、无持久化 ID、空白 Flow 限制、字段命名、保留名、重复 clientRef、选项完整性、可写属性、增量动作目标、依赖及位置选择子集和唯一最终事件。`test_capability_refusal.py` 额外覆盖缺失/空能力目录、禁用及未知属性拒绝、整批拒绝、真实权限保留、宿主候选交集与最终拒绝事件。`test_output_preview.py` 的单提案回归需验证字典、通用映射、属性对象和不可变 dataclass 返回值均只输出一次完整提案、唯一业务事件及诊断，并保留失败对象的错误码和中止标记；本次结果由实施会话回填。`test_host_context.py` 额外验证不同形态与过期 compiler 上下文、本轮快照隔离、并发运行互不串单、缺失 handler 快照仍拒绝动作，以及上下文诊断脱敏和原生失败诊断保留。旧三组件编译器只作为兼容模块保留，不注册为生产 Pipeline，也不参与新建表单输出。

平台验收仍需提供真实 `specialized.builder` SDK，并验证完整 JSON 交付、ai-chat 一次性渲染、设计器事务执行、Apply 幂等、一次撤销、保存重开、`clientRef -> final ID` 回执、SSE 重连去重、取消和 revision 冲突处理。


## 已登记组件属性能力

2026-12-08 级联选择数据源修复：已有节点的 `code` 等元数据及容器附加键从完整快照保留，IR 原样回传的元数据经核对后不进入受控树执行载荷；不开放元数据改写或新节点未知键。指定设计器同步修复单选完整路径被通用默认项计数误拒，22项批量配置的编译、预览、原子应用、幂等与撤销已纳入真实联调回归；需分别更新 Agent 与设计器产物，不代表已部署。详见[级联选择规则](./specs/components/cascader.md)。

属性路径使用既有受控 IR 与确定性提案编译，支持 `Input`、`Input.TextArea`、`NumberPicker`、`DatePicker`、`TimePicker`、`Radio.Group`、`CheckboxGroup`、`SelectSingle`、`SelectMulti`、`RangePicker`、`CascaderSelect`、`Upload`、`CustomText`、`CustomButton`、`Divider`、`ImageUpload`、`Switch`、`CustomParagraph`、`CustomSlider`、`Rating`。自然语言意图由平台 Native Capability 解析；Python 负责目标、能力、值及输出校验，不依赖独立关键词分类器。

- `proposal.begin.slots.result_kind=property_changes`：后接 `form.property.change`。
- `property_query`：后接 `form.property.query`，只读输出，不要求写动作版本。
- `property_undo`：后接 `form.property.undo`（`transaction_id`）；必须提供宿主真实可撤销事务和已声明动作。
- `property_changes` 还支持 `form.property.rule`（`operation=add/replace/remove`、`rule_type`、`rule_id`、`value`）和 `form.property.linkage`（`operation`、`linkage_type`、`linkage_id`、`value`），目标字段与 change 一致。仅允许宿主已注册的 ruleCatalog/linkageCatalog、结构化 schema 和处理器；没有运行能力时返回 unsupported。
- 查询产物 form_property_query.v1 的 status=ready，保留 component_property_query 的 readOnly/items，无 actions；撤销保留 form_property_proposal.v1 / form_property_actions.v1 和 component_property_undo 专用展示，顶层 actions 中使用 form.undo_property_transaction，不能交给普通属性处理器。
- 属性 change 使用 `node_id` 或 `use_selection=true`，也可使用 `node_label/node_name` 唯一匹配；操作包括 `set/clear/unset/reset/copy`，复制提供 `source_node_id/source_property`。
- 属性输出保留 form_change_proposal.v1；presentation 仅含 shared.form-change-confirm 的 kind/title。顶层 actionVersion=form_change_actions.v1；form.apply_property_change 名称和语义不变；属性 rule/linkage 暂时拒绝，before、依赖和派生影响位于对应动作，不附 items 或 after。
- 读取并保留顶层 `resolvedProperties`、`history`、`rules`、`linkages`；支持直接 context 映射或平台 StepContext。目录 `capabilities.components.<component>.properties`、`catalogVersion`、`nodePolicies` 应与宿主执行器保持一致。
- 目录需明确每个属性的 `valueSchema`、`operations`、默认/重置语义、复合 handler。未声明能力不生成可执行结果；不存在/歧义目标进入澄清。
- 宿主负责将语义动作交给属性 helper，执行 revision/before 检查、逐项勾选、事务、撤销和保存；本包不修改真实画布，也不宣称规则服务或保存已经接通。

示例受控 IR：

```json
{
  "plan_items": [
    {"capability": "proposal.begin", "slots": {"result_kind": "property_changes", "summary": "设置当前字段为必填"}},
    {"capability": "form.property.change", "slots": {"use_selection": true, "property": "required", "operation": "set", "value": true, "selected": true}}
  ]
}
```

宿主待办、context、字段/属性 JSON 示例和最终草稿提交见[三端接入说明](../doc/ai-chat-property-edit-integration.md)。平台仍使用同一个 Pipeline 的 form_agent_proposal.v1 结构化输出通道，内部保留既有 contractVersion；此次只调整业务提案结构，不新增平台接口、事件或 SDK 能力，实际透传仍需联调。

打包使用 Python 标准库：

```sh
python3 package_agent.py
```

在仓库根目录执行。脚本运行回归测试或复用内容指纹一致的成功结果，每次检查最终 ZIP 的 Python 语法、相对导入和内容完整性，按 manifest 当前版本生成上传包；强制重测使用 `--retest`。生成或上传不代表三端已部署。上传包根目录为插件入口，不包含测试、缓存或本地资料。


### 规则、联动和撤销上下文约定

规则/联动尚无已约定的新可写协议，旧目录和旧动作版本不能授权这些操作。受控属性能力清单仅发布 change/query/undo；收到旧 rule/linkage IR 时明确拒绝。

属性规则/联动暂不支持。撤销动作 form.undo_property_transaction 继续要求 supportedActionVersions[动作名] 包含 form_property_actions.v1，并要求真实 history.current 或平铺 history 中的 {canUndo:true,transactionId,revision} 与当前 revision 一致。撤销保持 form_property_proposal.v1 专用信封，不是普通属性可写建议。

属性 reset 需要注册 reset 操作。titleAlign/titlePosition 或 `reset.source=inherited` 删除局部覆盖；其他属性优先读取目录 `default`，其次使用已明确的内置默认值。受保存锁保护的属性必须提供真实保存状态，不能因状态缺失当成新字段。

JSON Schema 仅支持编译器已实现的受控子集，未实现关键字（如 `$ref`、`not`、`format`）会明确拒绝。公式默认值、缺少引用检查的选项删除及未注册规则/联动不生成执行动作，需宿主补齐专用处理器后另行接入。


## 1.2.1：真实设计器协议兼容

- 支持 NumberPicker 的成组 `numericRange` 和 SelectMulti 的 `selectionLimit`。
- `resolvedProperties[nodeId][property].stored` 为宿主提供的语义配置状态；经过结构校验后用于 before。查询有效值使用 `resolvedValue` 与 `source`。
- `textLengthLimit` 的 set 输入遵守宿主数值 schema；clear/reset 不把内部派生配置作为 set 输入校验。原状态在 action.preconditions.before，新值只在 payload，不输出 after。TimePicker 动态当前时间支持面板的 `dynamicAnchor="today"`。
- 以上修复已整合到当前 `1.2.19` 包和单一 actions 契约；上传发布后仍需宿主和聊天包完成对应协议接入，不能仅更新 Agent 就认为画布执行已就绪。

### Agent 能力更新后宿主需要做什么

| Agent 更新类型 | 设计器 / ai-chat 所需操作 |
| --- | --- |
| 提示词、同义词、错别字识别优化，输出契约不变 | 更新 Agent 发布版本，复测真实请求与旧案例；通常无需修改宿主代码 |
| 新组件或新属性，宿主已有同语义处理器 | 核对组件范围、类型、默认/清空/继承语义、保存锁和布局条件；测试通过后才加入当前能力目录 |
| 新复合属性或新执行效果 | 先实现并测试宿主处理器、预览和事务差异，再更新目录/策略/解析值；Agent 不得仅靠 writableProps 宣称支持 |
| 新动作、新展示或破坏性契约变化 | 同步升级 ai-chat 解析/卡片、设计器动作分派/执行器，未知动作或版本明确拒绝；本次单一 actions 契约不维护旧输出兼容路径 |
| 新规则、公式、联动、远程校验 | 先接通真实运行时/服务、字段引用校验及权限，再注册 capability；无运行时继续返回不支持 |

发布前至少验证：宿主当前 context → 生产 Python 编译器 → 完整 SSE 卡片 → 勾选子集 → 真实 Store 与回执 → 下一轮新 Schema/revision。覆盖手工编辑冲突、重复应用、清空/重置、撤销以及原有新增字段流程。应用成功只表示未保存的画布更新；持久化仍须单独验证保存回读。目录是宿主真实支持能力的交集，Agent 升级不得自动开放尚未实现的属性。


## 字段生成与属性能力共存

当前合并包保留远端的动作版本隔离修复，不修改 ai-chat 或设计器。单层 Flow 字段新建、已有画布追加和增量编辑按实际结构与能力判断，不限制画布 Schema 版本；同一 context 可以声明字段生成和属性编辑。按本轮意图分派，不把不同动作协议混在一个结果中。

### 版本分层与选择规则

| 输出字段 | 含义 | 选择规则 |
| --- | --- | --- |
| proposal.schemaVersion | 可选画布 Schema 元数据 | 原样保留宿主值，不设版本白名单 |
| proposal.contractVersion | 本轮提案契约 | 字段生成用 `form_agent_proposal.v1`，属性修改用 `form_change_proposal.v1` |
| proposal.actionVersion | 本批动作协议 | 只从本批实际动作的版本集合协商，禁止借用其他动作版本 |

新建仅接受 profile 已声明的 1.0；变更仅接受三项协商后的 form_change_actions.v1。编译器使用 profile 解析出的 capabilities.supportedActionVersions，缺失或 restrictions 显式清空时不回退其他动作版本。网络顶层动作版本不接受，也不能以旧字段版本及旧属性写版本授权当前可写提案。

### 新增组件白名单

新增动作只读取已解析profile中的独立 `create.writableProps`，缺失或空数组明确拒绝，不回退根层 `writableProps` 或旧别名。原始更新只读取根层 `writableProps`，语义属性独立校验逐属性operations及handler。网络不接受嵌套辅助属性目录或第二份静态目录。

- Switch 仅声明 label/name 时，字段定义中的缺省或 false 必填不再自动写入 required；明确请求 required=true 仍拒绝，不静默丢弃。
- 其他字段未声明 required 且用户未请求时，不主动写入未授权默认属性。
- 字段定义和直接 `form.add_component` 都执行同一新增白名单检查。

### 验证与宿主边界

新增回归覆盖双 Schema、混合能力、已有画布追加、批次共同版本、缺失/未知动作版本、创建白名单及属性动作隔离。另使用用户实际设计器 context 编译九类字段，通过并保留画布版本1.1.0，新增动作版本为1.0。

宿主及聊天解析器应依据结构和真实能力处理可选 schemaVersion 元数据，不能硬编码仅接受 1.0.0 或 1.1.0，也不能伪造降级输出绕过检查。测试覆盖确定性编译和模拟平台 SDK 入口，不等于目标平台真实模型/SSE 网络联调已完成。


## 固定发布版本配置

包内 `release_config.json` 记录本次指定的发布标识：

```json
{
  "release_id": "d4d9ebc4-98a1-4d83-be4a-21344de9d036"
}
```

该文件随 ZIP 交付，用于调用配置对照；不作为 manifest 字段，也不自动改变平台 Release。`release_id` 的选择在 Agent 执行之前由平台完成，调用方需要在 `/invoke` 请求顶层（与 input、stream、context 同级）传入上述值，不要放入 context。平台会检查其属于目标 service_id 且可用，包内记录不代表已验证远程发布状态。后续发布新版本时，应核对并更新调用方的固定 release_id，否则请求仍固定到旧发布快照。

1.2.59 尚未取得平台新 Release；上述值保留为历史配置，不代表本包已发布。本地设计器 `apps/designer-app/.env.development.local` 当前固定 `VITE_AGENT_RELEASE_ID=a3add579-ad74-4865-8340-16ec04d7ccc6`，与包内历史值也不同。通过已有员工的“更新代码包”上传新版 ZIP、校验并重新发布后，须以平台返回的新 Release ID 更新调用方固定配置；本地 Vite 需重启，部署构建需重新生成，不能猜测或直接复用历史 ID。

## 端与布局模式（2026-11-27）

网络上下文仅使用 `canvas.deviceMode`（`pc` / `mobile`）与 `canvas.layoutMode`（`flow` / `grid`）；宿主将源 `deviceType` 映射到 deviceMode。未提供、null、空字符串或纯空白分别默认 pc、flow；显式非法类型或值返回 unsupported（INVALID_DEVICE_MODE / INVALID_LAYOUT_MODE），不读取旧 device，也不从 schema.grid 是否存在猜测模式。currentSchema.layoutMode 明确声明时必须有效并与规范画布布局一致，否则 LAYOUT_MODE_CONFLICT；canvas 未提供布局时仍默认 flow。

Agent 字段与原始动作当前仅支持单层 Flow，Grid 明确返回 LAYOUT_RESTRICTED。Flow 新增仍需真实组件目录及独立 create 授权；缺少 devices/layouts 不扩充原有能力，显式范围（包括空列表或错误类型）必须符合当前模式。组件根层范围与 create 范围取交集；create.writableProps 独立于既有节点属性目录，显式空列表不得回退。组件 properties 中已核验的 PC Flow 语义范围不授予或限制另一套 create.props 能力；create 自身 properties 如有范围也需校验。

语义属性修改、查询、复制和撤销仍仅支持 PC Flow（其他端返回 DEVICE_RESTRICTED），目录不能扩大处理器实现范围。查询与复制来源同样检查组件/属性 devices/layouts。节点策略、保存锁、复合处理器及动作版本继续独立生效。模型上下文过滤不适用的组件、create 和属性候选，编译器再次硬校验；用户编辑后的草稿仍由宿主按实际模式重新验证，不能复用生成授权。范围缺失或不支持的需求不得静默省略后交付部分 ready。
