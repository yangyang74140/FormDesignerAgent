# 数字族：NumberPicker

组合[公共属性规则](../properties.md)，额外定义数值配置、范围和金额展示。2026-11-30 按指定 `ts-ui-ai-form-frontend` 当前磁盘源码核验：`packages/form-designer/src/configs/component-metas/basic/number-picker.meta.ts` 的 meta、`sharedProperties.ts` 的完整组合、setter、PC 编辑／查看、移动注册／投影／Renderer、共享默认值／校验及真实 AI 目录。来源提交 `feca92c1eab81ab3c7e159a52e49b3d4a68b5e49`；设计器仅已有 `packages/form-designer/package.json` 用户改动，未修改或构建外部项目。

## 当前面板范围（2026-12-01）

用户确认保留25项面板配置：字段标题、自定义标题、数据库字段名称、描述信息、描述显示方式、占位提示、默认值、小数位数、类型、金额大写、千位分隔符、步长、单位、选择关联表单字段、必填、最小值、最大值、编辑、显示、禁止手工编辑、隐藏标题、只读显示、文字对齐方式、字段标题位置、组件尺寸。自定义标题文字、金额大写显示位置、必填及最小／最大值各自的提示内容包含在父项内，并非被排除。数据库字段名称限新增；关联字段曾暂缓，本轮已按用户要求恢复已有字段set／改绑／clear，见[公共关联规则](../properties.md#选择关联表单字段)，公式仍暂缓。

NumberPicker 通过显式 `COMMON_PROPERTY_NAMES` 复用公共规则，保持既有32条本地语义与真实宿主交集，不自动继承未来新增公共属性。六个范围叶子保留既有规则知识及受控验证，真实目录普通修改使用复合 `numericRange`。原始 `form.update_component` 只允许 label/required/placeholder，新增在此基础上允许 name；高级数字配置必须走既有节点语义处理器，不能借宿主 writableProps 扩权写入任意样式、公式、value 或绕过保存锁。

ai-chat 的确认投影补齐小数位数、类型、金额大写、金额大写显示、千位分隔符、步长、单位、数值范围八项中文名；数字类型及大写位置用面板中文选项，默认值与范围用中文摘要。只影响展示，payload、before、dependsOn 与提交动作保持原值；仍需消费更新构建，不代表授权或应用成功。

## 属性、名称与存储

面板共有 **33 个唯一属性键、34 行 setter**：公共基础／布局／必填 16 键、数字 meta 11 键（`defaultValue` 按 custom/formula 重复两行）、共享数字范围 6 键。`name` 作为身份排除，模式键与内容合成 `defaultValue`；六范围叶子保留本地知识，同时形成宿主实际开放的 `numericRange`。组合后的 Agent 规则共 **32 个语义**，不是 33 个独立可写属性。

| 面板原名／父级 | Agent 语义与存储 | 类型、默认与实际效果 |
| --- | --- | --- |
| 占位提示 | `placeholder` | 字符串；reset 为“请输入数字”，clear 为空串 |
| 默认值；其下两个内容 setter 标签均为空白 | `defaultValue` → `defaultValueConfig/defaultValue` | 面板无／自定义／公式编辑器；Agent 仅 `{mode:"undefined"}`、`{mode:"custom",value:有限数值}`。0 合法，拒绝布尔、字符串、NaN、Infinity。clear/reset 设置无并删除内容；unset 不支持 |
| 小数位数 | `precision` | meta NumberSetter 的有限数值 0–10，默认 0，保存后锁定；未设置 `precision:0`，故本地不凭经验新增整数限制。真实 AI 目录额外约束为 integer 0–10，以本轮目录交集为准 |
| 类型 | `numberType` | 数值 numeric／千分比 permille／百分比 percent，默认 numeric，保存后锁定；“数字类型／数值类型”为识别别名 |
| 金额大写 | `showAmountInUppercase` | 布尔，默认 false；仅 numeric 生效，percent/permille 保留配置但不显示 |
| 金额大写显示 | `amountInUppercase` | 大写显示在输入框内 inner／大写显示在输入框外 outer；默认 outer；依赖最终 `showAmountInUppercase=true`，同批启用有动作依赖 |
| 千位分隔符 | `thousandsSeparator` | 布尔，meta 未写默认，但 helper 严格 `===true`，实际默认 false；只影响显示和逗号解析，不改变数字值 |
| 步长 | `step` | 有限数值 ≥0，默认 1，0 合法；PC 控件按显示值增减，移动无步进器、不消费该配置 |
| 单位 | `innerAfter` | 字符串，默认空；显示时 trim，numeric 使用单位，percent/permille 的 %／‰优先；面板未限长，真实 AI 目录收窄到 50 字 |
| 最小值／最大值开关 | `minEnable/maxEnable` | 布尔，缺失时按关闭理解；本地可解释与校验，真实 AI 目录不开放叶子。关闭保留数值与提示，清理整组走 `numericRange` |
| 最小值／最大值下标签为空的数值项 | `min/max` | 有限存储值，分别依赖对应启用开关；本地展示“最小值数值／最大值数值”是消歧文字，不宣称面板原标签如此 |
| 提示内容（最小值／最大值） | `minMessage/maxMessage` | 面板原名均“提示内容”；带父级的展示名用于消歧，提示上限 200 来自真实范围目录。空白提示回退运行时默认文案；与必填提示同名时裸“提示内容”必须澄清 |
| 最小值、最大值及提示的组合 | `numericRange` → 六个范围键 | `{min?:{value:有限数值,message?:字符串},max?:{value:有限数值,message?:字符串}}`；需本轮 schema 与 `numeric-range.v1` 等真实 handler；省略边界关闭并删除旧值／提示，clear/reset 为 `{}`，unset 不支持。面板没有名为“数值范围”的独立 setter，组合名来自真实 AI 目录 |
| 选择关联表单字段 | `relatedField` 与表单 `relatedFields` | PC Flow已有字段set／改绑／clear；两轮原生澄清、getType.type=NumberPicker、真实目录和节点／根映射原子同步；新增与copy/reset/unset不开放，数值回填不在配置阶段执行 |

公共 16 项包含 `label/enableCustomTitle/customTitle/name/extra/extraType/edit/display/disableManualEdit/hideTitle/readOnlyDisplay/textAlign/labelPosition/size/required/requiredMessage`。公共默认、权限联动、表单覆盖及标准名使用公共规则；其中 `name` 仅新增时受命名规则配置，已有身份不改名。真实数字属性目录尚无自定义标题开关／文字和只读显示，本地登记及规则说明不构成写入授权。

修改已有数字字段时，逐组件规划将面板最小值、最大值及各自的开关和提示归并为 `numericRange`，并校验草稿是否保留已明确的边界和提示。只调整一侧或其提示时，草稿应保留快照中未要求修改的已启用边界及提示，因为处理器会清理省略的一侧。是否可修改仍以本轮组合属性授权及节点策略为准，不要求单独授权底层键。

## 显示值、默认值与候选校验

PC `fields/shared/number-picker-display.ts` 和移动同名 helper：存储值 `0.12` 在 percent 下显示 `12%`，`0.012` 在 permille 下显示 `12‰`；回写分别除以 100／1000。`defaultValue`、min、max 均使用存储值，不能按显示百分数擅自换算或改存储。PC 步长 1 在 percent 下对应存储增量 0.01；无额外 multiplier 属性。

金额大写 inner 与单位并列、outer 独立显示；两端仅 numeric 消费。精度 helper 向下取整；PC helper 上限 20、移动上限 10，面板和真实语义目录均限定 0–10。不得以历史 Renderer 容错扩大 Agent 输入范围，也不把显示精度解释为普通提交时独立小数位校验；共享公式入参校验另按显示倍率检查精度，不代表 Agent 配置时要调用公式服务。

范围包含端点，运行时校验比较存储值，不给 PC InputNumber 或移动 Input 设置 min/max 夹紧。最终候选开启边界时必须有有限数值，min≤max，静态默认值在范围内；新值先全部模拟再复验，因此顺序不改变结论。默认值动作依赖本批数值范围／边界动作，缺选依赖拒绝，不静默代选。复合与叶子同批改写互相覆盖时由最终语义快照拒绝，不能用两份执行指令掩盖冲突。

缺少 `defaultValueConfig` 的历史快照按真实 setter 规则识别：有限数值（包括 0）为 custom，普通字符串、布尔、null 为 undefined；已知公式对象／前缀仅保留说明和快照识别，不执行公式。显式模式优先。改范围时也复验无模式键的有限静态默认值，不漏过其范围约束。公式选择器调用公共公式目录，属于当前接口配置暂缓范围。

## 操作与真实宿主差异

真实 `property-engine-catalog.ts`：标量通常只开放 set/reset；单位及占位、提示开放 set/clear/reset；`numericRange` 与默认值开放 set/clear/reset；标题继承项才开放 unset/reset。真实目录不开放 copy；本地复制仅在宿主明确声明 copy、来源读取策略和实际快照可用时成立。当前值查询与知识说明分离，未授权读取不能阻止介绍规则；已保存 precision/numberType 禁止写操作但仍可授权查询。save/disabledName 必须明确，不能缺失即当作未保存。

numericRange 的六叶子、自定义标题、只读显示等可由本地规则解释、用显式测试授权验证，但真实 NumberPicker 目录未接入；不能从测试 fixture 推导真实 handler 支持。字段新增 `form.field.define` 保持七槽位（client_ref/component_name/label/name/required/placeholder/options），真实 NumberPicker create 只开放 label/name/required/placeholder；精度、类型、单位、默认值、步长、范围等不能由现有新增 IR 表达，也不能对本批新节点补属性动作绕行。

| 端／布局 | 面板与运行时实际来源 | Agent 操作范围 |
| --- | --- | --- |
| PC Flow | 数字 meta 全量；PC edit/view 与共用校验消费，标题布局可继承 | 语义属性按真实目录／节点策略；新增受既有七槽位和 create 授权 |
| PC Grid | 数字 meta 支持 grid；hideTitle/textAlign/labelPosition 经 gridLayoutPropertyRules 隐藏，标题格／内容格及样式由 Grid 入口管理；PC 数字 renderer 仍消费专有项 | 当前 Agent Grid 新增及语义修改／查询／复制／撤销均拒绝 |
| 移动 Flow | meta 注册 NumberPicker，Flow 投影与公共字段分发；只读保留禁用输入壳，不消费 readOnlyDisplay/size；当前面板仅全局隐藏这两项，step 仍可见但无步进器 | 既有字段新增可按 Flow/create 授权；语义修改／查询／复制／撤销仍拒绝 |
| 移动 Grid | 独立 MobileGridPreviewRenderer→projectGridSchemaToMobile→公共组件分发存在，保留二维表格与移动字段；不能用 Flow 投影直接拒绝 Grid 来否认该路径 | Agent 仍拒绝 Grid 操作，不因可渲染开放能力 |

设计器稳定 `pc-to-mobile/components/NumberPicker.md` 仍声称 Grid 不支持、step 隐藏、relatedField 禁用，部分内容已落后于当前 PropertyPanel 和 MobilePreviewRenderer。此处以当前实际代码记录差异；本次没有修改外部文档或执行外部测试。

## 运行时与隐藏配置的独立处置

除 33 个面板唯一键外，来源审计单列 **12 组相关运行时／隐藏来源项**，不与键数混算：access 权威状态与 required 兼容；节点 id；identifiers；disabledName 保存标记；labelWidth；表单派生标题前后缀；Grid／presentation 样式及内部标记；运行时 value/onChange/disabled/readOnly/readonly；节点类型／标题／系统标记；关联表单 relatedFields；隐藏 functionFormula；monitoredFields/monitoredType。`valueProperty="value"` 是组件绑定约定，不是静态配置。

身份、保存标记、任意 CSS／DOM 或 `__*`、临时控件状态不登记普通可写属性；Grid 格样式由布局入口处理。运行时默认值扫描可消费隐藏 functionFormula 及 monitoredFields，NumberPicker meta 并无对应 setter；这只证明历史运行链可读取，不证明当前面板有这些属性或 Agent 可配置。其公式／监控资料依赖按约定暂缓，不新增任意 JSON 和接口。与公式无关的普通数字配置不以运行时服务可用性为前提。

来源逐项对账覆盖 34 行 setter＋12 组运行时／隐藏项，共 **46 条来源记录，46 条已处理、0 条未处理**；“已处理”包括有依据排除、暂缓和外部未接入，不代表全部可写。稳定实现、名称、说明、来源反向映射和边界由独立 `tests/test_number_conversion.py` 验证；期望清单直接抄录真实来源，未从本地 `property_names()` 反推。fixture 放行仅证明 Agent 本地规则，不证明真实模型识别、三端安装、宿主应用或部署。
