# 文本族：Input、Input.TextArea

两者按组件范围组合[公共属性规则](../properties.md)，共享占位、字符串默认值、复合长度、快捷复制和链接解析；多行文本按用户确认的面板白名单排除独立计数器叶子；关联字段曾排除，本轮用户明确恢复此项，其他收口不变。公共定义放在 `components/common.py`，文本族处理放在 `definitions/_shared/text.py`，单行专有规则放在 `definitions/Input.py`；本地登记不授予宿主写入能力。

“显示计数器”“只读显示”“不允许重复值”等名称、选项与边界见[设计器标准中文名](../properties.md#设计器标准中文名)。Input 的 readOnlyDisplay 已按下文接入本地 PC Flow 宿主；目录缺失时仍拒绝，isUnique 和独立 showLimitHint/textMaxLength 也不会因名称识别而获得操作授权；计数器中文名通过既有 textLengthLimit 复合语义编译，不把开关与输入长度联动拆开。

## Input 全量属性映射

依据用户指定的 `ts-ui-ai-form-frontend` 当前磁盘源码核验。下表区分面板存储键与 Agent 语义；所有写操作仍须通过本轮属性目录、operations、节点策略及 PC Flow 门禁。reset 优先采用宿主明确声明的默认值，不从当前快照猜默认值。

| 面板／宿主键 | Agent 语义与类型 | 默认、条件与操作规则 |
| --- | --- | --- |
| label | label：非空字符串，最多 50 字符 | 模板为“单行文本”；clear 拒绝，reset 需要明确默认值 |
| enableCustomTitle、customTitle | 同名布尔／字符串，标题最多 50 字符 | 模板 false／空串；customTitle 依赖最终 enableCustomTitle=true；重置文字为空串 |
| name、id、identifiers | 字段与节点身份，不作为可修改属性 | 新增 name 按字段命名规则生成；禁止用属性 change 改名、删身份或写点路径 |
| extra、extraType | description：字符串最多 200 字符；descriptionDisplay：text/icon | 默认空串／icon；说明可清空；描述显示方式不因表单级 extraType、保存或入库限制配置，不要求先改全局；查询仍区分局部存储与实际有效来源 |
| required、requiredMessage | required：布尔；requiredMessage：字符串 | 权威权限为 access.required，默认 false；提示依赖 required；宿主语义目录提示最多 200 字符，面板未单独设限 |
| edit、display、disableManualEdit | 布尔，映射 access.editable/visible/forbidManualInput | 默认 true/true/false；权限 helper 原子联动并同步兼容 required；不是 disabled/readOnly 的别名 |
| hideTitle | titleHidden：布尔 | 默认 false；Flow 标题隐藏，不表示字段不可见 |
| readOnlyDisplay | 同名布尔 | 默认 false；PC false 显示只读输入框，true 显示文本；查看态仍为纯文本。指定本地宿主仅 Input PC Flow 授权 scalar.v1 的 set/reset；reset 写 false，不开放 clear/unset/copy，不改变 access 或其他编辑权限 |
| textAlign、labelPosition | titleAlign：left/right；titlePosition：top/left | 未存储时继承表单，最终回退 left；unset/reset 删除局部覆盖，clear 不猜值；Grid 隐藏这两项及 hideTitle |
| size | small/medium/large | 默认 medium；移动端不采用 PC 控件尺寸 |
| placeholder | 字符串 | 模板空串；clear/reset 为空串；实际宿主语义目录另限制最多 4096 字符 |
| defaultValueConfig、defaultValue | defaultValue：`{mode:"undefined"}` 或 `{mode:"custom",value:"字符串"}` | 模板模式为字符串 undefined，静态值空串；clear/reset 成对写模式并删除静态值；拒绝数字、布尔及公式对象 |
| allowClear | 布尔，单行专有 | 默认 false；clear/reset 关闭；仅编辑输入框提供清除按钮 |
| showLimitHint、textMaxLength | textLengthLimit 复合语义；本地另登记同名布尔／有限数值叶子 | 默认 false／200；面板阈值至少 1，无额外整数限制；叶子 textMaxLength 依赖 showLimitHint=true。实际宿主只开放复合语义且阈值须正整数 |
| enableQuickCopy、enableLinkParser | 同名布尔 | 默认 false；clear/reset 关闭；复制／链接解析只在相应只读、查看路径消费，不改变编辑输入值 |
| relatedField | 有界来源身份与真实字段结构 | PC Flow已有Input的set／改绑／clear；其他21类按公共清单显式登记同一流程，专用 `related-field.v1`、真实目录和原子双写。两轮原生澄清见下节，新增及copy/reset/unset不开放 |
| isUnique、uniqueMessage | 布尔／字符串，单行专有 | 模板 false／提示未存储；配置不要求查重服务。指定本地宿主 isUnique 支持 set/reset，reset 写 false 并保留提示；uniqueMessage 支持 set/clear/reset，清空／重置写空串，修改依赖最终 isUnique=true。同批启用时生成动作依赖，仍需本轮目录及节点授权 |
| format、formatMessage | 枚举／字符串，单行专有；实际宿主通过 formatValidation 成组修改 | 默认 none／提示未存储；format clear/reset 为 none；单独 formatMessage 依赖最终 format!=none，面板未声明提示长度上限 |

### 默认值、长度与复合格式

- 默认值是模式与内容的一个原子操作，不单独开放 defaultValueConfig。组件规则声明内部静态内容为字符串，规划／生成／回答中的同一明确内容先整理为 `{mode:"custom",value:原字符串}` 再冻结比较；空串和多行原样保留，字面文字 undefined/systemDate 不猜模式。此整理不改变最终Schema，不将数字、布尔或null转成字符串。设计器面板还提供 formula 模式；本地 Agent 未开放公式默认值，不能透传对象、字符串化公式或改用其他动作绕过限制。
- `textLengthLimit` 设置正数开启计数器及输入长度限制；本地关闭语义为 `{enabled:false,maxLength?:正数}`，clear 关闭并保留历史阈值，reset 关闭并恢复 200。快照带 maxLength，缺省 200。宿主本轮 schema 可进一步收窄输入；当前真实目录只接受正整数 set，不接受关闭对象，关闭应使用 clear/reset。最终静态默认文本按 JavaScript UTF-16 长度不得超过启用的长度限制，独立 showLimitHint/textMaxLength 叶子在明确授权时也执行相同候选校验。
- 已有文本字段仅要求开启计数器时，规划与分组归一为唯一 `textLengthLimit`：用户明确上限优先，其次沿用真实字段显式存在的合法正整数 `props.textMaxLength`；缺失或非法则用原生问题提供“使用默认200字／自定义上限”，允许直接输入，并告知同时限制输入长度。不能因展示快照缺省200就自动采用；用户选择默认后才设置200，不把布尔开关当数值。关闭归为已授权clear，底层叶子仍不成为独立动作。Python已确定的计数器片段可在模型遗漏时补回并完整校验，冲突值、安全与授权错误仍拒绝。具体流程与一次普通属性漏项修复边界见[包README](../../README.md#显示计数器的规划补值与片段修复)。
- 格式枚举：`none/chinese/number/letter/letter_num/phone/tel/postcode/idcard/email`。数字格式允许负数和小数；内置手机、电话、邮编、身份证、邮箱规则来自共享运行时，不冒充完整业务身份认证；空值跳过格式校验，必填另行判断。
- `formatValidation` 是已有 AI 目录的复合语义，不是普通面板键。set/copy 使用 `{format,message?}`，message 最多 200 字符，未知键拒绝；缺少 message 时删除旧 formatMessage，不能自动复制旧提示。`format=none` 可保留显式 message 作为不生效的存储配置，与宿主 schema 一致。clear/reset 写 none 并删除提示；unset 拒绝。所有写入需要有界 schema 和专用 handler，不创建任意 rules 数组。
- 共享运行时优先使用 `validation.pattern`，缺省再取 `props.pattern`，已有自定义正则会遮蔽内置 format。当前宿主格式处理器对 pattern 冲突整体拒绝，clear/reset 也不绕过；本地复合格式路径同样拒绝非空 pattern。单独 format/formatMessage 的本地候选校验也阻止启用被遮蔽的内置格式。
- 唯一性属性配置与运行时校验分离。Agent 仅配置 isUnique 和 uniqueMessage，不要求 serviceAvailable，不调用查重接口；重复判定和提示展示由表单设计器项目负责。当前 PC／移动共享运行时没有执行查重，不能声称配置应用后已验证值唯一性或后端约束生效，也不在 Agent 中用客户端数组扫描替代服务。关联字段、公式、独立规则和联动仍不能因面板存在而获得 Agent 授权。

### 选择关联表单字段首期接入

Input首期流程现已按用户要求扩展到[22类真实组件](../properties.md#选择关联表单字段)，包括明确恢复的 Input.TextArea。以下以 Input 为例说明同源链路；仅 **PC Flow 已有顶层字段的设置、改绑和clear解除**，不开放创建关联、copy/reset/unset或公式。公共来源与目录逻辑位于 `form_generation/related_fields.py`，组件通过 `RELATED_FIELD_COMPONENT` 选择 `_shared/related_field.py`，不在编排器复制组件属性。每轮仍需真实属性目录、专用 `related-field.v1`、操作、节点写入和显式锁校验；保存／入库本身不锁此配置。

1. 第一轮使用原生“问题澄清”选择当前完整画布上的真实关联来源：AssociateForm、AssociateDocument、AssociateProcess、PersonSelect或DepartmentSelect，分别对应form/document/process/person/department。排除目标自身、CustomSubForm子树与系统来源（props.isSystem=true、componentCategory=system或semanticType=system），整树id及非空name去空白后预检唯一；同类型多个来源按nodeId区分，不按类型选首个，关联表单须已配置外部表单身份。
2. 选定后通过公开HTTP门面读取固定 `POST /api/intellidraw/v1/form/designer/get/getType`，参数 `type:目标原始componentName`（Input示例为 `"Input"`，多行文本为 `"Input.TextArea"`，不转别名）、relatedType，以及关联表单所需formId；只读配置目录，不调用业务记录接口。外部formId按 `props.associateForm.formId/id`、`props.formId/id/dataFormId/bindFormId` 首个非null原值核验，仅非空字符串或有限安全整数，trim后最多200字符；空白、布尔、对象或非法数字不回退后备ID。第二轮沿用原生卡片选择真实字段，不把目录塞进澄清答案、不恢复已撤回的搜索／分页或组合选择器。

   目录key按 `fieldKey/fieldName/dbName/dataKey/dataIndex/id/key/value` 的首个非null原值读取，字符串保留前导零及原串，数字仅有限安全整数，不合法不fallback。标签按 `label/title/name/fieldTitle`（含已登记中文对象标签）再回退key；原序深度优先以 ` / ` 保留路径，有key父项可选，无key仅作分组，不从未知disabled/selectable字段推导权限。响应提取与宿主同源：`d=response.data ?? response`，`v`为对象d（否则空对象），`n`为对象v.data（否则空对象），依次取 `[d,v.list,v.records,v.items,v.data,n.list,n.records]` 中第一个数组，不合并其他列表、不递归猜包装。逐一检查response、d、n的完整性与成功状态；`complete=false`、truncated／hasMore／hasNext为true、nextCursor不是缺失／null／空串（包括0和false）均拒绝。total若存在须为有限安全非负整数，且等于所选原始顶层数组长度而不是展平数。信封缺失、无身份叶子及非法树拒绝，不截断候选。
3. 受控set值仅含 `sourceNodeId`、`relatedType`、`componentName:目标真实类型`、`relatedFieldId`，以及适用的 `relatedFormId` 和来自目录的 `label`；各身份字符串最多200字符，label最多1000字符，与真实宿主执行定义一致，拒绝额外键。来源或字段不存在、身份重复、类型／外部表单改变、目录失败／不完整、与已明确要求冲突均阻断，不猜ID、截断或静默换源。
4. 来源、真实目录和第二轮问题由当前Run内部检查点冻结，暂停恢复不重跑已完成模型、不重复取目录；快照、授权、revision或业务基址变化即失效。网络context里的同名目录不能成为可信证据；普通文本恢复草稿须重新读取和确认，不继承旧远程授权。认证仅在真实HTTP调用时读取，不进入模型、检查点或提案。
5. 最终仍是一条 `form.apply_property_change`，before为局部原状态，set新值仅在payload.value；clear不带value，删除局部绑定和该目标根映射，不能写null或空对象。Agent完整候选与宿主Apply均按来源name保存根 `schema.props.relatedFields`，目标条目使用relatedComponentName=目标name、componentType=目标真实类型、目标标题label、relatedType、relatedFieldId及当前宿主formId（不是外部relatedFormId）。改绑先移除唯一旧目标再追加，保留其他目标、未知无关数据及legacy单对象。所选来源的剩余映射仅接受对象或纯对象数组，primitive或混合数组不能安全追加时拒绝，不覆盖未知数据；clear仍保留无关primitive映射。多条目标占用拒绝；缺局部但唯一根残留的clear仍清理，无局部及根变化才no_change。旧局部自有sourceNodeId时不fallback；否则以唯一一致根映射解析或在无根时仅接受唯一同类来源，歧义／失效／循环拒绝。宿主Apply独立重读真实目录、复验并一次提交，两端不依赖提案携带的目录授权。
   私有目录可保留真实fieldType/dataFormId，以同一setter规则计算根bindFormId：AssociateForm目标配置优先，各目标均可用所选AssociateForm目录项回退，均缺失则不写，来源relatedFormId不作目标绑定ID。具体类型及优先级见[公共关联规则](../properties.md#选择关联表单字段)，最终value不增字段。
6. ai-chat原三列差异表用 `related-field` 展示描述投影中文来源及字段名称，旧绑定缺身份／标签如实说明，执行载荷不变。用户仍须点击应用，原子提交、一步撤销与独立保存不变。Agent本地生成与宿主真实应用、平台HTTP和模型、网关装配及部署分别验收；当前源码不证明已部署。

## 端、布局和运行时差异

| 端／布局 | 属性面板与运行时事实 | Agent 当前操作范围 |
| --- | --- | --- |
| PC Flow | 面板包含以上公共／专有属性；编辑控件消费占位、清除、计数及长度；只读 InputField 消费 readOnlyDisplay、链接与复制；InputFieldView 查看态解析链接但不显示快捷复制 | 已登记语义的修改／查询／复制需宿主逐项授权；撤销需真实历史与版本；仍限顶层普通字段 |
| PC Grid | Input meta 支持 Grid；标题由单元格承载，hideTitle/textAlign/labelPosition 隐藏；控件还接收 Grid 样式 | 新增、原始动作、语义属性均拒绝 Grid，不把可渲染当作写入授权 |
| 移动 Flow | 相同 Input 身份，clearable 适配清除；长度与计数共同开关；面板隐藏 size/readOnlyDisplay，公共字段壳处理权限、标题和查看分发 | Flow 字段生成仍可按 create 独立授权；属性修改、查询、复制、撤销均拒绝移动端 |
| 移动 Grid | 独立 MobileGridRenderer 通过公共 MobileField 分发 Input，不能因 Flow 投影拒绝 Grid 就说移动 Grid 不存在；面板仍隐藏 PC 专属属性和 Grid 标题布局项 | 所有 Grid 操作拒绝；不扩张语义属性处理器范围 |

移动文本组件将复制限制在 view/readonly；当前公共字段壳 `fieldAccess.ts` 的 keepsQuickCopyRenderer 在 mode=view 且 enableQuickCopy=true 时保留 Input／TextArea Renderer，因此该查看入口可显示复制。mode=edit 的字段只读不自动满足复制按钮的 mode 条件，不能把所有只读来源视为同一入口。`size` 在移动端被忽略，`readOnlyDisplay` 没有对应 PC 双展示策略。稳定映射文档中关于复制出现模式、移动 Grid 和公式的历史说明须以当前实际入口复核，不能直接当作 Agent 能力。公式及关联运行链即使在设计器其他入口实现，也不改变本地 Agent 和 AI 宿主的拒绝边界。

## 本地规则与真实宿主目录

当前 `property-engine-catalog.ts` 对 Input 提供公共标题／描述／权限／布局语义，以及 placeholder、defaultValue、textLengthLimit、enableQuickCopy、enableLinkParser、allowClear、formatValidation。2026-11-30 补入仅 Input PC Flow 的 readOnlyDisplay（布尔、default=false、scalar.v1、set/reset），context 从真实目录自动导出节点 allowedProperties 和 resolvedProperties。同日修复 Input PC Flow 的自定义标题接入：enableCustomTitle 为布尔，默认 false，支持 set/reset；customTitle 为最多 50 字符的字符串，默认空串，支持 set/clear/reset。两者复用 scalar.v1，文字修改须满足最终 enableCustomTitle=true，允许同批开启并填写；关闭开关保留已有文字。context 导出真实存储状态和节点授权，Agent 为同批文字动作生成开关依赖。其他组件、布局和端不因此开放。同次按用户确认的职责边界补入 Input PC Flow 的 isUnique/uniqueMessage 配置，复用 scalar.v1；开关与提示操作、最终条件见上表，配置无需查重服务。上述历史接入不含 relatedField；当前按上节及公共规则恢复22类已有组件的设置／改绑／解除，不单独开放 showLimitHint/textMaxLength、format/formatMessage。缺少本轮目录或节点授权时必须返回 unsupported，不合成授权、不输出部分成功。

ai-chat 的现有“配置项／变更前／变更后”表格对 Input 与 Input.TextArea 的 readOnlyDisplay 布尔值显示“显示输入框／显示文本”，未存储仍显示“未设置”，reset 等操作沿用操作文字；执行值保持布尔，不增加编辑器或展示专用 payload。此次不扩展其他组件的宿主能力、查询卡或新增字段七槽位。Agent 的属性查询仍需额外 readable/query 授权，不能因宿主存在有效快照就推定可输出查询卡。本地集成与发布状态见[三端接入说明](../../../doc/ai-chat-property-edit-integration.md#2026-11-30-input-只读显示接入)。

`form.field.define` 仍只接收 client_ref、component_name、label、name、required、placeholder、options；本次没有扩展 IR。高级属性不能塞进未知槽位；新节点只能由实际获授权的新增 props 表达，不通过属性 change 引用本批新节点。原始动作的既有校验深度与语义属性编译不同。多行文本原始新增仅保留 label/name/required/placeholder、原始更新仅 label/required/placeholder，再与宿主授权取交集；行数等高级配置使用语义属性，额外宿主 writableProps 不能开放任意 style/height、关联字段或计数器叶子。最终草稿仍由宿主真实处理器复验；本地测试不是三端部署证明。

## 源码与回归入口

下列路径均相对用户指定设计器仓库；2026-11-30 只读显示接入修改 AI 目录并验证既有渲染、上下文和应用链，其他项仍按已核验源码记录：

- `packages/form-designer/src/configs/component-metas/basic/input.meta.ts`：身份、默认模板、单行属性与 Flow/Grid 注册。
- `packages/form-designer/src/modules/property-panel/sharedProperties.ts`、`gridLayoutPropertyRules.ts`、`PropertyPanel.tsx`：公共属性、枚举、条件、access 绑定及端／布局显隐。
- `packages/form-renderer/src/fields/InputField.tsx`、`InputFieldView.tsx`：PC 编辑／只读／查看的实际属性消费。
- `packages/form-runtime/src/validation.ts`：必填、内置格式、pattern 优先级与唯一性缺口。
- `packages/mobile-renderer/src/components/input/MobileInputField.tsx`、`fields.tsx`、`MobileGridRenderer.tsx`：移动控件适配、公共查看分支与独立 Grid 入口。
- `packages/form-designer/src/modules/left-panel/ai/property-engine-catalog.ts`、`property-engine.ts`：真实 AI 属性目录、结构、操作、复合处理器与未开放项。

本仓库 `tests/test_properties.py` 覆盖全量登记、类型、默认值／长度、格式清理／复制／查询／无变化、handler/schema、依赖缺选、pattern 和无需查重服务的唯一性属性配置；`test_host_property_compatibility.py` 覆盖复合长度等宿主兼容；`test_readonly_display.py` 覆盖只读显示的双向布尔、reset、缺失与显式 false、只读查询授权、模型选项及不改变权限；`test_modes.py` 覆盖四种端／布局及直接编译门禁。测试 fixture 是最小授权样例，不表示宿主已部署测试中声明的能力。

## Input.TextArea 差异

2026-11-30 按指定设计器 `input-textarea.meta.ts`、公共面板、setter、PC／移动 Renderer、共享 runtime 和真实 AI 目录重新对账。面板过滤前共有 **27 个不同属性键**：16 个公共面板键、11 个组件配置键；实际是 **28 条 setter 行**，`defaultValue` 的 custom/formula 两个条件入口产生 1 条重复键行。另追踪 **49 个运行时／隐藏独立键**，连同条件 setter 共 **77 个来源条目，已处理 77、未处理 0**，分组排除和按约定暂缓均保留具体证据，不表示配置完成。2026-11-30 扣除受保护的 `name`、合并默认值模式与值并加计数复合投影后，历史共26条语义规则；2026-12-01 按用户明确的24项清单移除关联字段及两条独立计数器叶子后，当前为 **23 条语义规则**。这两个计数口径不可互换。额外的运行时兼容键、身份、派生布局及内部状态分组排除，不混作面板键或可写语义。

### 多行文本字段配置

用户确认的24项为：字段标题、自定义标题、自定义标题文字、数据库字段名称、描述信息、描述显示方式、占位符、默认值、行数、禁止高度自撑、显示空行、显示计数器、快捷复制、解析超链接、必填、提示内容、编辑、显示、禁止手工编辑、隐藏标题、只读显示、文字对齐方式、字段标题位置、组件尺寸。其中数据库字段名称保留新增命名，已有字段仍禁改；原清单其余对应23条语义，本轮明确单独恢复relatedField后增加为24条，不能因宿主提供更多键就开放额外样式／内部属性。公式默认值继续按既定约定暂缓。条件展示的文字、默认值、长度和提示仍按最终开关与依赖复验，不以发送时隐藏为由删除。

| 面板标准名／来源键 | Agent 语义、默认与操作 | 条件、效果及真实宿主差异 |
| --- | --- | --- |
| 占位符／placeholder | 同名字符串，默认空串；set/clear/reset | 不作为默认值；真实目录最多 4096 字符 |
| 默认值／defaultValueConfig + defaultValue | `defaultValue` 成组配置；无=`{mode:"undefined"}`，自定义=`{mode:"custom",value:"字符串"}`；clear/reset 写 undefined 模式并删除静态值 | 允许空串与多行文本；面板模板模式为 undefined、静态值空串。面板“公式编辑器”=formula，配置依赖公式目录／详情接口，按当前约定暂缓；现有公式对象不能透传或字符串化 |
| 行数／rows | 整数 3–10，默认 3；set/reset；无清空语义 | 面板 NumberSetter 仅 min=3/max=10，未设 precision，实际 AI catalog 明确 integer；Agent 采用真实操作目录的整数限制。PC 自动撑高 maxRows=9999，移动为 max(rows,8)；禁止高度自撑时两端 minRows=maxRows=rows |
| 禁止高度自撑／disableAutoHeight | 布尔，默认 false；本地 clear/reset 为 false；识别别名“禁止自撑高” | true 固定为 rows 行、超出滚动；false 随内容撑高；实际目录仅 set/reset，不改变编辑权限或内容 |
| 显示空行／showEmptyLines | 布尔，默认 false；本地 clear/reset 为 false | false 把连续 `\\n` 折叠为单换行，true 保留；PC 和移动的编辑、只读、查看均消费。渲染归一化本身不直接写存储；后续输入事件仍由宿主提交控件值。实际目录仅 set/reset |
| 显示计数器／showLimitHint + textMaxLength | `textLengthLimit` 为唯一面板名对应的复合语义；默认 false／200；set 正整数开启，clear 关闭且保留阈值，reset 关闭并恢复 200 | 关闭后不施加该输入限制。计数采用 JavaScript UTF-16 长度；显示空行关闭时 PC 计原始文本、移动计折叠后文本，不能保证计数相同。不新增 `validation.maxLength` 规则 |
| 显示计数器下空白标签／textMaxLength | 与 showLimitHint 一起仅作为复合计数器的底层存储，独立语义及其旧别名已移除 | 面板阈值至少1；真实目录要求正整数 textLengthLimit。宿主即使额外声明两条叶子，Agent 仍拒绝独立修改／查询／复制；已存储阈值仍参与复合快照与最终默认值长度校验 |
| 快捷复制／enableQuickCopy | 布尔，默认 false；本地 clear/reset 关闭 | PC 只读复制原始文本，PC InputTextAreaFieldView 无复制按钮。移动 `fieldAccess.ts` 在查看且开启复制时保留 Renderer，可展示复制；mode=edit 的字段只读状态不因此自动获得复制。实际目录仅 set/reset |
| 解析超链接／enableLinkParser | 布尔，默认 false；本地 clear/reset 关闭 | PC 和移动只读／查看解析 http(s)；编辑保持普通文本，不改值；实际目录仅 set/reset |
| 选择关联表单字段／relatedField | 2026-12-01 曾按白名单移除；本轮用户明确恢复 PC Flow 已有字段 set／改绑／clear，共享两轮原生澄清与专用处理器 | getType.type 与动作componentName均为 `Input.TextArea`；真实目录、节点／根relatedFields原子同步及一步撤销。新增、copy/reset/unset仍拒绝，其他面板收口保持 |

公共的 16 个来源键为 label、enableCustomTitle、customTitle、name、extra、extraType、edit、display、disableManualEdit、hideTitle、readOnlyDisplay、textAlign、labelPosition、size、required、requiredMessage；名称、默认、access 联动、描述继承、必填提示和标题规则复用[公共属性](../properties.md)。多行文本没有行数／高度／空行的保存锁，宿主通用锁仍生效；字段身份始终保护。2026-11-30 实际 TextArea AI 目录曾缺 enableCustomTitle/customTitle/readOnlyDisplay；2026-12-01 指定本地宿主已将三项提取到 Input 与 Input.TextArea 共用的 textProperties，保持原 scalar.v1、schema、默认与操作。context 自动导出真实 allowedProperties 和 stored/resolvedValue；customTitle 仍需最终 enableCustomTitle=true，关闭保留文字；readOnlyDisplay 仅布尔 set/reset、不改变编辑权限。完整14项请求通过真实 context→Python→确认草稿→测试 Store 原子应用及单步撤销验证，19动作固定原 nodeId、计数器单独一个复合动作、不新增 validation.maxLength。详见[本次接入](../../../doc/ai-chat-property-edit-integration.md#2026-12-01-inputtextarea-公共属性宿主接入)；本地接入不代表线上部署或其他组件授权。当前目录也没有 query/copy 操作；最小授权 fixture 的查询／复制回归不代表真实宿主开放。

### 最终候选、模式和新增边界

多行文本通过 `defaultValue` 与复合 `textLengthLimit` 检查最终候选；Input 仍保留其已登记叶子的同类检查：启用时阈值须为至少 1 的有限数值，静态默认文本按 UTF-16 计数不得超长；旧快照缺模式但有静态值时沿既有默认值解析复核。默认值与长度同批修改按最终状态判断，多行文本默认值动作依赖同批长度调整，缺选依赖阻止。不同叶子与复合动作不能互相覆盖显式意图。关闭计数后允许长默认文本，不添加另一套运行时校验。

| 模式 | 面板与运行时事实 | Agent 操作 |
| --- | --- | --- |
| PC Flow | 全量公共／专有面板；PC 编辑、只读使用 TextArea，查看使用独立 InputTextAreaFieldView | 已有语义仅逐项按目录与策略授权；行数、高度、空行真实目录可 set/reset |
| PC Grid | meta supportedCanvasModes 含 grid，公共标题布局 hideTitle/textAlign/labelPosition 被隐藏；控件消费 Grid 派生样式 | Grid 新增、原始动作、语义修改／查询／复制／撤销拒绝 |
| 移动 Flow | mobile meta 与组件注册、Flow projection 均保留 Input.TextArea；size/readOnlyDisplay 面板隐藏；移动 TextArea 适配高度、计数、链接、复制，公共壳处理权限与查看 | 字段生成按 create 独立授权；语义修改／查询／复制／撤销拒绝移动端 |
| 移动 Grid | 独立 MobileGridRenderer 通过 MobileField 分发，不能用 Flow projection 拒绝 Grid 推断不存在；同样隐藏 PC 专属项和 Grid 标题布局项 | 全部 Grid 操作拒绝，不扩张当前处理器范围 |

`form.field.define` 仍只有七槽位，实际 TextArea create 仅 label/name/required/placeholder；rows、高度、空行、计数、默认值、复制、链接等高级新建配置均不可表达。原始动作同样检查真实 create/writableProps；本次不借原始动作授权或属性 change 引用本批新节点绕行。旧通用动作的校验深度与语义路径不同，不宣称两者已经全面等价。

### 来源中排除和暂缓的额外配置

- 单行专有 allowClear/isUnique/uniqueMessage/format/formatMessage 不进入多行规则。公共面板明确把唯一性、内置格式限制为 Input；移动 TextArea 虽兼容读取 allowClear，PC meta／Renderer 没有该多行配置，不据单个消费者新增跨端写权限。
- 共享 runtime 可读取既有 `validation` 或历史顶层 minLength/maxLength/pattern 及相应 Message；面板相关入口全部注释、AI 目录未注册，当前作为兼容数据保留，非可写多行属性。PC 计数开启且 textMaxLength 无有效值时还回退 maxLength；移动不使用该回退。不能把这些兼容键提升为新规则或任意点路径写入。
- `functionFormula`、`monitoredFields/monitoredType` 在 PC 默认值运行链中被通用读取；TextArea meta 没有相应面板入口，已核验的默认值公式入口使用 PublicFormulaSelector。新增函数公式／监控配置按当前接口暂缓决定处理，不把运行时通用消费冒充 TextArea 面板属性或已接入能力。
- id/name/identifiers、disabledName、access 权威态与 required 兼容、Schema title 回退、运行时 value/onChange/disabled/readOnly/readonly、mode/error/validationName、labelWidth、align、Grid cell/style/presentation、内部 `__printTemplatePreview` 和表单派生标题／样式标记分别是身份、锁、权限派生、运行时参数或布局状态，按其现有入口管理，不作为普通可写组件属性。仍可通过公共说明解释身份与权限边界。

证据入口：`input-textarea.meta.ts`、`sharedProperties.ts`、`number-setter.tsx`、`default-value-helpers.ts`、`custom-text-default-setter.tsx`、`public-formula-selector.tsx`、`custom-related-fields-setter.tsx`、`InputTextAreaField.tsx`、`InputTextAreaFieldView.tsx`、`readonly-view-utils.tsx`、`mobile-renderer/src/components/input-textarea/{meta.ts,MobileInputTextAreaField.tsx}`、`fields.tsx`、`fieldAccess.ts`、`projection.ts`、`MobileGridRenderer.tsx`、`form-runtime/src/validation.ts`、`form-renderer/src/default-values.ts` 和 AI `designer-capabilities.ts`／`property-engine-catalog.ts`／`property-engine.ts`。移动稳定映射文档关于 Grid 不支持、公式无执行链和查看复制的历史结论与当前运行入口存在差异，本次以当前源码记录，不修改外部项目。

独立来源侧断言及公开编译、知识说明、模型目录、四模式、叶子与复合最终候选、UTF-16、默认值清理、权限和新增 IR 回归见 `tests/test_textarea_conversion.py`。上述转换测试为历史来源记录；当前核心回归统一位于根tests，`test_property_integration.py`覆盖22类真实profile的两轮目录、改绑、clear及锁，独立叶子仍拒绝。多行文本关联入口仅因本轮用户明确恢复而开放；额外query/copy或Input叶子fixture不表示真实宿主已开放或部署。
