# 文本族：Input、Input.TextArea

两者组合[公共属性规则](../properties.md)，共享占位、字符串默认值、长度、快捷复制、链接解析及受限关联语义。公共定义放在 `components/common.py`，文本族处理放在 `definitions/_shared/text.py`，单行专有规则放在 `definitions/Input.py`；本地登记不授予宿主写入能力。

“显示计数器”“只读显示”“不允许重复值”等名称、选项与边界见[设计器标准中文名](../properties.md#设计器标准中文名)。Input 的 readOnlyDisplay 已按下文接入本地 PC Flow 宿主；目录缺失时仍拒绝，isUnique 和独立 showLimitHint/textMaxLength 也不会因名称识别而获得操作授权；计数器中文名通过既有 textLengthLimit 复合语义编译，不把开关与输入长度联动拆开。

## Input 全量属性映射

依据用户指定的 `ts-ui-ai-form-frontend` 当前磁盘源码核验。下表区分面板存储键与 Agent 语义；所有写操作仍须通过本轮属性目录、operations、节点策略及 PC Flow 门禁。reset 优先采用宿主明确声明的默认值，不从当前快照猜默认值。

| 面板／宿主键 | Agent 语义与类型 | 默认、条件与操作规则 |
| --- | --- | --- |
| label | label：非空字符串，最多 50 字符 | 模板为“单行文本”；clear 拒绝，reset 需要明确默认值 |
| enableCustomTitle、customTitle | 同名布尔／字符串，标题最多 50 字符 | 模板 false／空串；customTitle 依赖最终 enableCustomTitle=true；重置文字为空串 |
| name、id、identifiers | 字段与节点身份，不作为可修改属性 | 新增 name 按字段命名规则生成；禁止用属性 change 改名、删身份或写点路径 |
| extra、extraType | description：字符串最多 200 字符；descriptionDisplay：text/icon | 默认空串／icon；说明可清空；表单显式 extraType 可能覆盖字段显示方式，宿主据此锁定 |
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
| relatedField | 宿主有界结构 | 需要专用 handler、远程元数据及节点绑定／表单 relatedFields 同步；当前 AI 宿主未注册，不开放 |
| isUnique、uniqueMessage | 布尔／字符串，单行专有 | 模板 false／提示未存储；配置不要求查重服务。指定本地宿主 isUnique 支持 set/reset，reset 写 false 并保留提示；uniqueMessage 支持 set/clear/reset，清空／重置写空串，修改依赖最终 isUnique=true。同批启用时生成动作依赖，仍需本轮目录及节点授权 |
| format、formatMessage | 枚举／字符串，单行专有；实际宿主通过 formatValidation 成组修改 | 默认 none／提示未存储；format clear/reset 为 none；单独 formatMessage 依赖最终 format!=none，面板未声明提示长度上限 |

### 默认值、长度与复合格式

- 默认值是模式与内容的一个原子操作，不单独开放 defaultValueConfig。设计器面板还提供 formula 模式；本地 Agent 未开放公式默认值，不能透传对象、字符串化公式或改用其他动作绕过限制。
- `textLengthLimit` 设置正数开启计数器及输入长度限制；本地关闭语义为 `{enabled:false,maxLength?:正数}`，clear 关闭并保留历史阈值，reset 关闭并恢复 200。快照带 maxLength，缺省 200。宿主本轮 schema 可进一步收窄输入；当前真实目录只接受正整数 set，不接受关闭对象，关闭应使用 clear/reset。最终静态默认文本不得超过启用的长度限制。
- 格式枚举：`none/chinese/number/letter/letter_num/phone/tel/postcode/idcard/email`。数字格式允许负数和小数；内置手机、电话、邮编、身份证、邮箱规则来自共享运行时，不冒充完整业务身份认证；空值跳过格式校验，必填另行判断。
- `formatValidation` 是已有 AI 目录的复合语义，不是普通面板键。set/copy 使用 `{format,message?}`，message 最多 200 字符，未知键拒绝；缺少 message 时删除旧 formatMessage，不能自动复制旧提示。`format=none` 可保留显式 message 作为不生效的存储配置，与宿主 schema 一致。clear/reset 写 none 并删除提示；unset 拒绝。所有写入需要有界 schema 和专用 handler，不创建任意 rules 数组。
- 共享运行时优先使用 `validation.pattern`，缺省再取 `props.pattern`，已有自定义正则会遮蔽内置 format。当前宿主格式处理器对 pattern 冲突整体拒绝，clear/reset 也不绕过；本地复合格式路径同样拒绝非空 pattern。单独 format/formatMessage 的本地候选校验也阻止启用被遮蔽的内置格式。
- 唯一性属性配置与运行时校验分离。Agent 仅配置 isUnique 和 uniqueMessage，不要求 serviceAvailable，不调用查重接口；重复判定和提示展示由表单设计器项目负责。当前 PC／移动共享运行时没有执行查重，不能声称配置应用后已验证值唯一性或后端约束生效，也不在 Agent 中用客户端数组扫描替代服务。关联字段、公式、独立规则和联动仍不能因面板存在而获得 Agent 授权。

## 端、布局和运行时差异

| 端／布局 | 属性面板与运行时事实 | Agent 当前操作范围 |
| --- | --- | --- |
| PC Flow | 面板包含以上公共／专有属性；编辑控件消费占位、清除、计数及长度；只读 InputField 消费 readOnlyDisplay、链接与复制；InputFieldView 查看态解析链接但不显示快捷复制 | 已登记语义的修改／查询／复制需宿主逐项授权；撤销需真实历史与版本；仍限顶层普通字段 |
| PC Grid | Input meta 支持 Grid；标题由单元格承载，hideTitle/textAlign/labelPosition 隐藏；控件还接收 Grid 样式 | 新增、原始动作、语义属性均拒绝 Grid，不把可渲染当作写入授权 |
| 移动 Flow | 相同 Input 身份，clearable 适配清除；长度与计数共同开关；面板隐藏 size/readOnlyDisplay，公共字段壳处理权限、标题和查看分发 | Flow 字段生成仍可按 create 独立授权；属性修改、查询、复制、撤销均拒绝移动端 |
| 移动 Grid | 独立 MobileGridRenderer 通过公共 MobileField 分发 Input，不能因 Flow 投影拒绝 Grid 就说移动 Grid 不存在；面板仍隐藏 PC 专属属性和 Grid 标题布局项 | 所有 Grid 操作拒绝；不扩张语义属性处理器范围 |

移动 `MobileInputField` 当前将复制限制在 view/readonly，但公共字段壳的查看分支直接输出文本，不一定挂载它；不能仅凭组件内部按钮声明公共查看入口具备复制。`size` 在移动端被忽略，`readOnlyDisplay` 没有对应 PC 双展示策略。稳定映射文档中关于复制出现模式、移动 Grid 和公式的历史说明须以当前实际入口复核，不能直接当作 Agent 能力。公式及关联运行链即使在设计器其他入口实现，也不改变本地 Agent 和 AI 宿主的拒绝边界。

## 本地规则与真实宿主目录

当前 `property-engine-catalog.ts` 对 Input 提供公共标题／描述／权限／布局语义，以及 placeholder、defaultValue、textLengthLimit、enableQuickCopy、enableLinkParser、allowClear、formatValidation。2026-11-30 补入仅 Input PC Flow 的 readOnlyDisplay（布尔、default=false、scalar.v1、set/reset），context 从真实目录自动导出节点 allowedProperties 和 resolvedProperties。同日修复 Input PC Flow 的自定义标题接入：enableCustomTitle 为布尔，默认 false，支持 set/reset；customTitle 为最多 50 字符的字符串，默认空串，支持 set/clear/reset。两者复用 scalar.v1，文字修改须满足最终 enableCustomTitle=true，允许同批开启并填写；关闭开关保留已有文字。context 导出真实存储状态和节点授权，Agent 为同批文字动作生成开关依赖。其他组件、布局和端不因此开放。同次按用户确认的职责边界补入 Input PC Flow 的 isUnique/uniqueMessage 配置，复用 scalar.v1；开关与提示操作、最终条件见上表，配置无需查重服务。仍未开放 relatedField，也未单独开放 showLimitHint/textMaxLength、format/formatMessage。缺少本轮目录或节点授权时必须返回 unsupported，不合成授权、不输出部分成功。

ai-chat 的现有“配置项／变更前／变更后”表格对 Input.readOnlyDisplay 的布尔值显示“显示输入框／显示文本”，未存储仍显示“未设置”，reset 等操作沿用操作文字；执行值保持布尔，不增加编辑器或展示专用 payload。此次不扩展其他组件的宿主能力、查询卡或新增字段七槽位。Agent 的属性查询仍需额外 readable/query 授权，不能因宿主存在有效快照就推定可输出查询卡。本地集成与发布状态见[三端接入说明](../../../doc/ai-chat-property-edit-integration.md#2026-11-30-input-只读显示接入)。

`form.field.define` 仍只接收 client_ref、component_name、label、name、required、placeholder、options；本次没有扩展 IR。高级属性不能塞进未知槽位；新节点只能由实际获授权的新增 props 表达，不通过属性 change 引用本批新节点。原始动作的既有校验深度与语义属性编译不同，最终草稿仍由宿主真实处理器复验；本地测试不是三端部署证明。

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

多行文本专有 rows 为 3–10 的有限数值，默认 3；disableAutoHeight、showEmptyLines 为布尔。不继承单行 allowClear、唯一性或格式属性。本次不扩张多行文本能力；公共族组合不得泄漏单行专有规则。两者 placeholder 默认均为空字符串，权限与继承规则共用公共定义。
