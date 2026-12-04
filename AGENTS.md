# AI 协作必读

本文件是本仓库的 AI 工作入口。每次开始任务，必须先读本文件，再按任务范围读取相关文档和代码；不要一次性加载全部资料。人工协作者也可据此定位规范。

## 1. 仓库职责与协作边界

本项目要实现和维护的是**表单设计器 Agent**，其源码目录为仓库根目录下的 `specialized-agent-package/`。涉及本 Agent 的功能实现、行为调整和缺陷修复时，以该目录为主要修改范围，并同步维护相关文档、测试和根目录打包工具。

Agent 依据宿主真实上下文生成建议；ai-chat 展示并维护用户确认草稿；设计器宿主校验并应用到画布，保存另行处理。

- 表单设计器 Agent（`specialized-agent-package/`）：负责受控生成、编译、校验和插件打包。
- ai-chat：负责 `shared.form-change-confirm` 等注册组件及用户编辑、勾选、提交。
- 表单设计器宿主：负责实际组件能力、节点身份、修订检查、原子应用、撤销和保存。
- 字段属性配置与运行时执行分离：Agent 可按真实目录生成 `isUnique/uniqueMessage` 等配置提案；值是否重复以及重复提示的展示由表单设计器项目负责。配置操作不以查重服务接入为前提，也不代表已执行查重或后端约束已生效。
- 2026-11-30 用户确认：选择关联表单字段、监控字段、函数公式等配置本身依赖接口的属性，暂不新增 Agent 配置实现；仍盘点、解释已知限制并记入根目录 `component-property-backlog.md`。一般全量转换不解除暂缓，后续按用户明确指定项恢复；不得把运行时查重依赖混同为唯一性配置前提。现有条件处理／通用扩展入口与尚缺运行时拒绝的差异须如实记录，文档不冒充已实施门禁。
- 2026-12-01 用户确认：所有对话默认处于表单业务域，优先于通用表格生成；“生成／创建／新增学生表”均按表单理解。澄清仅围绕表单项、名称、描述、校验、选项、组件、分组、布局及提交后联动等业务配置，不询问 MySQL、SQL 建表、Markdown 表格、Excel/CSV 或输出格式。该领域约束不扩大真实配置能力，未支持项仍明确说明限制；路由、提示与线上验收边界见包 README。
- 2026-12-01 用户确认：直接生成或澄清后的表单提案，均须结构完整且通过整批校验才进入确认。缺少字段名称、组件类型或真实选项等可补齐信息先走业务澄清，不以方案／场景确认替代结构校验；不猜值、删要求或输出部分 ready。系统能力、身份、引用及并发等校验不因业务澄清放宽，用户编辑后的草稿仍须宿主复验。实现范围见包 README 的结构完整性章节。
- 2026-12-01 用户确认：字段澄清、自定义回答与生成提案确认均面向业务用户，使用自然问答和中文字段摘要，不展示或要求填写 JSON、内部槽位键或字段数组。自定义按需收集名称、具体组件、必填、占位提示和真实选项；模糊回答继续追问，内部冻结候选、能力授权及整批编译校验仍生效，生成提案仍需另行确认应用。
- 2026-12-02 用户确认：外层流程大标题保留“问题澄清”；内部题组说明与每题小标题保持简短、只讲业务，不用“选择字段／自定义字段”替换流程标题。字段自定义同组展示“字段标题”输入框与“字段类型”选择框，类型来自本地新增支持与本轮真实宿主新增授权、端与布局的交集。整组确定后根据输入编译字段，选项组件仍须补齐真实选项；交互由 Agent 原生题组与 ai-chat 共同接入，不伪造 SDK 表单参数或扩大能力。
- 2026-12-02 用户确认：已有画布新增姓名和性别时，性别选项确实未定应进入业务澄清，不能把可补齐状态升级为 Run 失败。新增性别可采用“男、女”两项，未指定编码时显示名与保存值均使用同名文字；已明确且通过整批校验时直接生成提案。已有编码、其他选项范围或明确待确认的约束须保留，不猜 0/1 或 male/female，不改写已有字段，也不推广为其他字段的默认选项。
- 2026-12-01 用户明确多行文本 `Input.TextArea` 仅保留24项面板配置：字段标题、自定义标题、自定义标题文字、数据库字段名称、描述信息、描述显示方式、占位符、默认值、行数、禁止高度自撑、显示空行、显示计数器、快捷复制、解析超链接、必填、提示内容、编辑、显示、禁止手工编辑、隐藏标题、只读显示、文字对齐方式、字段标题位置、组件尺寸。数据库字段名称仍仅新增命名，已有字段身份禁改；其余对应23条语义。计数器仅使用复合 `textLengthLimit`，不单独开放 `showLimitHint/textMaxLength`；排除 `relatedField` 及其他内部／派生样式入口，宿主扩大授权也不能扩大本地规则。默认值公式继续暂缓。
- 2026-12-01 用户明确数字 `NumberPicker` 仅保留25项面板配置及其子配置：字段标题、自定义标题、数据库字段名称、描述信息、描述显示方式、占位提示、默认值、小数位数、类型、金额大写、千位分隔符、步长、单位、选择关联表单字段、必填、最小值、最大值、编辑、显示、禁止手工编辑、隐藏标题、只读显示、文字对齐方式、字段标题位置、组件尺寸。自定义标题文字、金额大写显示及必填／范围提示属于相应子配置；已有数据库字段名称仍禁改，关联字段及公式配置继续暂缓。范围正常写入走 numericRange，不因本地叶子知识或宿主扩权改为独立叶子；原始新增／修改仅保留既有基础字段槽位，不绕过语义处理器。
- 2026-12-02 用户明确要求批量打通33类已有组件的新增与属性配置；创建与已有属性授权独立，以受控本地规则和真实宿主目录取交集，不合成授权。新增可使用显式有界静态 props，不能夹带节点／选项身份、远程来源或公式；旧槽位与 props 的重复语义须明确拒绝，不隐式覆盖。辅助组件按真实类别处理，不强造普通字段 name／required／options；普通字段核心信息和真实选项的完整性澄清保持。新增扩展不扩大原始修改／转换、Grid／移动属性操作，也不解除接口配置暂缓；原 Input、Input.TextArea、NumberPicker 的已确认收口保留。逐类现状以包内组件目录及本轮验证为准，不把33类名称视为全部属性无条件可写。
- 2026-12-02 用户明确选择富文本默认值开放安全静态HTML：常见格式按显式标签／属性／CSS／链接协议白名单校验，危险或未知内容整批拒绝、不strip改写原值；Agent与宿主使用同一 `_shared/safe_html.py` 合同，set/copy/reset及clear不得绕行宽松路径。公式暂缓独立保留，新增仍不开放模型直接传复杂默认；不顺带重构Renderer。
- 2026-12-04 用户进一步确认：每轮不再传全量组件、属性操作、处理器及静态协议授权。唯一 `form_context.v2` 用 `profileRef` 引用包内从真实设计器导出的四模式能力基线，可附仅收窄的稀疏 restrictions；缺项继承已核验基线，未知引用／动态扩权拒绝，不兼容v1或完整目录。每轮 `snapshotScope=full` 与完整最新 `currentSchema` 必须保留所有画布节点、属性、选项、顺序及未保存改动，另保留动态节点策略、resolvedProperties、target/revision等；不得用历史会话或已保存快照替代。Agent先分析需求，再加载相关本地规则，编译始终使用独立完整快照。构建期通过根目录 `sync_component_contracts.py` 校验并同步执行定义与真实能力profile，详见包README及属性规范；不扩写能力，不更改最终提案／确认／Apply协议。
- 跨项目修改前，先读取目标项目自己的 `AGENTS.md` 与相关规约；本文件不替代其他项目的约束。

## 2. 根目录文件导航

| 文件 | 用途 | 使用与修改规则 |
| --- | --- | --- |
| `AGENTS.md` | AI 每次必读的协作入口、文档导航和已确认约束 | 本项目自维护；项目级规则发生变化时同步更新，详细业务契约放在项目自己的文档中 |
| `README.md` | 面向开发者的项目简介与资料入口 | 本项目自维护；保持简洁，不复制整份动作或输出契约 |
| `component-conversion.md` | 从真实设计器实现转换组件与属性到 Agent 的专用操作规范 | 从设计器补充组件或属性前必读；按用户提供的项目路径核验源码，复用公共规则、管理端与布局差异，同步实现、注册、测试和文档；设计器默认只读，不因可渲染就授予 Agent 写入能力 |
| `component-property-backlog.md` | 尚不能通过 Agent 配置的组件属性、接口依赖暂缓项及后续接入记录 | 组件转换发现缺口时更新原条目，补齐后保留证据与历史；不是完整能力白名单，未知组件／属性不得猜测，暂缓配置需用户明确恢复 |
| `specialized-agent-development-guide.md` | **第三方 Agent 开发文档**：插件三件套、Builder SDK、能力生成、Pipeline、打包发布等平台机制 | **只读参考，不修改**；不要把本项目的表单业务规范写入、追加或改写到这份文档 |
| `external-publish-api-reference.md` | 平台对外调用参考：认证、invoke、SSE、Run、会话、附件等接口和事件 | 接入平台时按需查阅；本项目业务结构调整不能被写成平台已支持的新接口、事件或 SDK 能力 |
| `package_agent.sh` | 一键生成上传 ZIP 的 Shell 命令入口 | 执行 `./package_agent.sh`，内部调用同目录的 `package_agent.py`；支持从其他工作目录调用 |
| `package_agent.py` | 运行 Agent 测试、校验源码和导入完整性，生成上传 ZIP | 打包工具，不是业务协议规范；需要交付插件时使用 |
| `sync_component_contracts.py` | 校验真实宿主导出的逐条及集合指纹，生成去重包内执行定义 | 构建期运行；`--check` 无写入检查重放一致，不信任未知格式或篡改定义 |
| `canvas.json` | 本地表单画布数据样例 | 示例数据，不是规范或能力注册表；不能从示例中的具体业务标识推导通用规则 |
| `aa.json` | 本地生成结果样例，供排查提案结构和重复数据 | 用户样例，不作为正式契约，不擅自覆盖或把其中结构推广为标准 |
| `specialized-agent-package-*.zip` | 按插件版本生成的上传产物 | 从源码打包生成，不直接编辑 ZIP，也不以旧 ZIP 代替当前源码或规范 |

根目录新增其他 JSON、日志或压缩包时，先判断其来源和用途；未经确认，不把临时样例、诊断结果或构建产物当作规范。

## 3. 目录与项目文档导航

| 路径 | 用途 | 阅读时机 |
| --- | --- | --- |
| `specialized-agent-package/README.md` | 本项目 Agent 的支持范围、宿主输入、当前输出与应用约束 | 修改 Agent 能力、输入输出或接入逻辑前必读；与源码一起维护 |
| `specialized-agent-package/manifest.yaml` | 插件身份、人设、行为边界和委派说明 | 修改 Agent 行为或交付插件时读取；不是第三方 SDK 规范 |
| `specialized-agent-package/bootstrap.py` | 平台要求的插件注册入口 | 排查插件加载、注册或导入时读取 |
| `specialized-agent-package/agent_definition.py` | 本 Agent 的意图、受控能力调用和输出流水线 | 修改生成与编排行为时读取 |
| `specialized-agent-package/specs/README.md` | 包内业务规范入口，区分当前实现与已确认的后续目标 | 修改动作、属性、组件支持范围前必读；按链接读取相关规范 |
| `specialized-agent-package/specs/actions.md` | 表单动作名称、payload、身份、位置、顺序和错误语义 | 动作协议调整前读取；与动作注册表和测试同步维护 |
| `specialized-agent-package/specs/properties.md`、`specialized-agent-package/specs/components/` | 公共属性、组件族与专有属性规则 | 属性或组件扩展前读取；本地定义不替代宿主能力授权 |
| `specialized-agent-package/form_generation/` | 提案编排；`action_rules/` 管动作注册与校验，`components/` 管组件规则，`host.py` 读宿主能力 | 按职责修改；不要把组件规则重新集中到 proposal.py 或 properties.py |
| `specialized-agent-package/form_generation/components/definitions/` | 每个组件的同名属性文件；`InputTextArea.py` 对应 `Input.TextArea`；`_shared/` 放实际复用的族处理 | 组件专有属性与行为放在对应文件；公共文件保留在 components 根层，统一由 registry.py 注册；不为未实现的组件创建空定义 |
| `specialized-agent-package/tests/` | 生成、编译、事件、宿主上下文和上传包的回归测试 | 实施和验证时按改动范围读取、运行 |
| `doc/ai-chat-property-edit-integration.md` | 本项目维护的 Agent、ai-chat、设计器三端接入说明及待办 | 涉及跨端输出、确认、属性修改和应用回执时读取；历史待办不代表功能已部署 |
| `doc/component-property-inventory.md` | 七类组件的属性、类型、默认值、复杂结构和宿主能力核验记录 | 设计属性动作或核对可写配置时读取；“建议”与“已实现”必须区分 |
| `doc/property-context.example.json` | 属性场景的宿主输入示例 | 理解 context 时按需对照，不包含全部通用规则 |
| `doc/property-ir.example.json` | 属性样例的受控输入 IR | 与 context/proposal 一起由测试复现 |
| `doc/property-proposal.example.json` | 属性场景的输出示例 | 对照实际契约使用；示例不是独立规范，也不能替代校验器 |

## 4. 文档权威范围

1. 第三方开发指南约束平台 SDK 的真实用法；平台对外接口参考约束请求和事件。项目代码不能自行扩展这些平台能力。
2. **本项目的动作类型、输出结构和用户确认流程，由本项目自己的业务契约文档维护**，不修改第三方开发指南，不要求协作者从某个 Agent 脚本中自行猜协议。
3. 动作规范需要列明名称、payload、目标身份、位置、顺序、依赖、前置条件和错误语义；代码、示例和测试必须与规范一致。只在提示词里写约束，不代表协议已经被校验。
4. 现有文档与源码可能记录先前实现。用户确认的新设计是本次实施目标；发现冲突时明确指出并同步相关文档、代码和测试，不能宣称尚未完成的设计已经生效。2026-12-02批量接入后，指定本地宿主33类已有609条语义及1312条操作验证；单选框 `Radio.Group` 为20条非暂缓语义／47条操作，复选框为21条／49条。生成已有组件属性测试提示词时，应读取组件规范的当前接入记录，不得用更早“整组件未接入”的历史文字一律排除；实际运行仍须每轮 capabilities、节点和操作授权，不能把本地验证当线上部署。
5. 未经确认，不另创动作同义名或第二套输出结构。页面动作与表单动作分属不同业务，不因操作含义相近就混用 payload 或执行器。
6. 组件种类、属性、类型、默认值及支持范围必须有宿主真实源码、已核验资料或实际 capabilities 作为依据，不根据组件名称或常见控件经验自行猜测。现有 Agent 注册仅代表本地实现范围，不证明宿主支持；缺少依据时标为待核验，不擅自新增或推广。
7. 能力缺失必须明确拒绝并说明原因，不能静默省略用户要求后返回可执行提案。例如姓名字段可使用 Input，但未声明禁用属性及写入规则时，应说明“暂时还不支持禁用”；不得猜 disabled/readOnly、擅自改成 edit=false/access 或用禁止手工编辑替代禁用。
8. 面向用户的属性标准中文名与对应设计器属性面板一致；简称、口语仅作识别别名，选项中文名也应按真实面板核验。中文名称不改变语义键、Schema 键或宿主授权；复合语义注明对应面板项。名称元数据与公共／组件规则一起维护，不把完整文档或重复属性表塞入每轮提示词。详见组件转换规范与包内属性规范。

## 5. 已确认的单一动作输出契约

以下为统一实施的业务契约。Agent 与 ai-chat 按共同契约调整；2026-11-23 经用户确认，指定本地设计器已接入 PC Flow 属性草稿的解析、复验、原子应用与回执，不兼容旧结构。**本地接入不代表已经部署，未支持的组件、布局和规则等能力仍须明确拒绝**。

- 最终 output 固定为 `{form_proposal: proposal}`；保留既有 `protocol/contractVersion`，`schemaVersion` 只作可选画布元数据。修改提案的 `mode/actionVersion/actions` 均位于 proposal 顶层，不再输出 `result`、`validation` 或重复字段/变更清单。
- 每条动作为 `{actionId, action, payload, dependsOn, display}`；`dependsOn` 是 actionId 数组，`display.selectedByDefault` 为布尔值。属性变更另有 `preconditions.before={exists,value?}`；原状态只保留在此处，新值只保留在 payload。可选 `display.effects` 仅解释派生影响，不复制目标新值或执行指令。属性动作的 `display.property={version:"1.0",label,options?,valueFormat?}` 由 Agent 规则确定性生成，仅提供中文展示元数据；ai-chat 通用投影，不再按组件重复维护属性翻译。普通字段修改的 `display.properties` 按原始属性键复用同结构规则，不维护另一份中文字典。实际新值仍只在 payload，宿主忽略展示元数据执行，独立打包的三端须分别更新。
- 普通修改确认的 presentation 仅含 `kind/title`：新建使用 `shared.form-create-confirm`；已有表单的字段、属性和混合变更使用 `shared.form-change-confirm`。只读 `component_property_query` 保留 `readOnly/items` 且不含动作；`component_property_undo` 保留专用撤销展示，动作仍在顶层，不转普通确认卡。
- 保留现有表单动作名称和语义，包括组件生命周期动作及 `form.apply_property_change`、`form.undo_property_transaction`；不另造同义名，不混用页面动作。模型输入 IR 不因输出调整而变化。
- `set/copy` 的新值位于 payload.value；`clear/unset/reset` 不带 value，具体语义由已支持的组件规则与宿主处理器决定。不能附加 after 或第二份目标新值。
- ai-chat 编辑唯一 actions 草稿，以 actionId 勾选，提交 `{proposal: 最终已编辑且已选择的提案}`；Apply 幂等键经宿主独立通道传递。不提交选择 ID 数组、edits 或另一份原始载荷；clientRef 仅是新节点身份，不是复选框 ID。
- 动作顺序确定，dependsOn 引用本批其他动作且不得成环；引用本批新节点时必须依赖在前创建动作。用户缺选依赖时明确阻止，不静默代选。下标相关子集须重新验证；仅可对整批纯新增、显式 root index 连续且可证明独立的序列重算位置；其他复杂位置或无法保证语义的子集拒绝应用。
- 字段编译器输出明确 root index，保留插入顺序。原始动作省略 root index 表示物理根列表末尾；字段 IR 默认追加则是最后一个字段之后、末尾非字段之前，两者不能混同。
- 删除未应用建议只移除草稿动作，并复验引用与顺序；删除已有画布节点须使用受支持的 `form.remove_component`。类型转换和完整候选校验交给已支持处理器，缺少能力明确拒绝。
- 生成时校验不授权用户编辑后的草稿。宿主仍须复验固定目标、revision、能力、before、依赖、引用、顺序与最终候选状态，原子应用并执行独立 Apply 幂等、撤销和保存分离。
- 不兼容旧输出、不维护双格式解析或迁移，不新增 FormSchema 版本门禁；真实平台事件名和最终 output 通道保持不变。

### 2026-11-25 PC 双确认补充契约

本节规定当前唯一可写契约。已协商的新建使用 `form_agent_proposal.v1` / `1.0`、`replace_empty_form`、`shared.form-create-confirm`，仅纯新增。已有表单变更使用 `form_change_proposal.v1` / `form_change_actions.v1`、`append`、`shared.form-change-confirm`，actions 仍是唯一草稿，不改变动作 payload、before 或 dependsOn；display.property 按前述纯展示扩展提供同源中文元数据，不承载执行值。

统一变更需同时声明 `capabilities.supportedProposalContracts` 包含新契约、`capabilities.supportedPresentationKinds` 包含新 kind、`capabilities.supportedActionVersions` 包含新动作版本（该键缺省才回退 context 顶层同名声明，显式空值不回退）；新建 kind 单独通过 supportedPresentationKinds 协商，新增动作仍需 1.0 授权。缺少任何必需能力时返回 unsupported，不回退旧契约、旧卡片或旧动作版本。查询与撤销保持独立专用路径；属性 rule/linkage 尚无已约定的新可写协议，明确拒绝。

新 IR `result_kind=form_changes` 支持既有字段动作及 `form.property.change`，保留动作相对顺序。统一变更要求 schemaId/baseRevision，formId 适用时保留，含属性才要求 catalogVersion；属性仅定位既有节点，新节点属性在已授权新增 props 中表达。同字段聚合和分组仅是 UI 投影，不复制执行清单或重排动作。不能证明安全的重叠整批拒绝，规则与样例见包内动作规范和三端接入说明。

### 2026-11-27 无表单实例时的字段操作

当前宿主以 `currentSchema.fields=[]` 且 `canvas.isBlank=true` 表示无表单实例，不据 formId 或缺失上下文推断。无表单时新增/删除/修改字段必须先通过原生澄清引导确认；2026-11-27 用户进一步确认当前仅准备空白表单的非执行草稿，不直接创建真实表单或改宿主 state。确认后字段信息不足则依名称→组件类型→已授权且新增可表达的属性逐题循环，模糊回答继续追问，不默认 Input/required=false；足够才生成初始表单提案。用户延后编辑仅跳过可选信息，核心名称、类型、真实 options 仍缺则保留非执行草稿；取消结束，暂停保存 pending。已有表单继续原路径；新需求排队不覆盖旧字段，跨需求切换和恢复 UI 需消费端接入。无表单时模型状态槽位 request_intent 以及 field_change 的 field_requirements 必填，Python 冻结明确值并执行澄清循环，不只写提示词。此引导不新增宿主动作、应用卡或平台事件，不授权应用和保存；完整规则见动作规范的“无表单实例的前置引导”和“确认后的逐题字段澄清循环”。

## 6. 按任务阅读与验证

- 平台或 SDK 接入：本文件 → 第三方开发指南对应章节 → 平台接口参考对应接口。
- 表单动作或输出设计：本文件 → Agent 包 README → 包内 specs/actions.md → 相关三端接入文档 → 编译器与消费端对应实现；先锁定共同契约，再同步实施。
- 属性能力：本文件 → 包内 specs/properties.md 与对应组件族规范 → 组件属性清单 → 属性接入说明及示例 → 属性编译和宿主实现。
- 组件／属性知识问答：读取包内属性规范的说明查询契约与 `form_generation/reference.py`；已登记规则说明走 component_description，当前值读取走 property_query，不能因后者缺少读取授权而拒绝前者。说明不授予宿主操作能力，不把完整文档注入每轮提示词。
- 从设计器转换组件或属性：本文件 → [组件与属性转换规范](component-conversion.md)与[组件属性待办](component-property-backlog.md) → 包 README、动作／属性／组件规范 → 用户指定设计器的 AGENTS.md、相关规约与实际代码；用户提供目标组件／属性和真实项目路径即可按规范执行，无需重复输入通用规则。先区分面板配置、运行时消费与 Agent 操作授权，遵守接口依赖项的当前暂缓决定，保留未支持模式的明确拒绝。
- 插件交付：核对源码与文档后，运行 `python3 -B package_agent.py`；它会先运行现有 Python 测试，再校验并打包。仅验证测试可使用 `python3 -B -m unittest discover -s specialized-agent-package/tests -q`。
- 文档导航调整无需运行业务测试，但应检查文件路径、链接及第三方文件未被修改。

保留用户已有未提交改动；没有明确要求，不提交、不推送、不切分支、不自动覆盖样例文件。

## 7. 端与布局模式

宿主源 deviceType 映射到网络 context.canvas.deviceMode（pc/mobile）；canvas.layoutMode 使用 flow/grid。未提供、null、空白默认 pc/flow，非法值和明确布局冲突拒绝，不读取旧 device，不从 schema.grid 猜测。组件根层及 create 的 devices/layouts 均须满足；create 可写目录与既有语义属性授权独立。字段/原始动作仅支持单层 Flow；语义属性修改、查询、复制和撤销仅限 PC Flow，目录不扩大处理器范围。详见包内动作规范端与布局模式章节。
