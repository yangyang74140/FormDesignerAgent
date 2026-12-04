# 数据级联、重复周期与消息提醒

2026-12-02 更新：三类已纳入受控创建，静态键见[创建矩阵](./README.md#2026-12-02-受控创建矩阵)。下文十种／七槽位／未接入为此前转换时点，实际最新验证见[批量接入记录](../../../doc/ai-chat-property-edit-integration.md#2026-12-02-批量组件双授权接入)。本地树、周期／消息静态默认均不属远程接口暂缓；创建不直接开放这些复杂默认，已有节点由专用语义处理器授权。公式与远程来源映射仍暂缓；数据级联的 placeholder 不因模板存在而自动获得创建授权。

来源为指定设计器 `ts-ui-ai-form-frontend`，2026-12-01 核验 HEAD `10a34790c2ea09e7b54e8f7eb1f82280b20c1a6b`，读取时工作区干净。设计器只读，本次仅实现 Agent 属性与知识路径；基础字段十种、七槽位 IR 和已有动作协议保持原范围。逐项机器清单为本会话 `files/cascade-cycle-reminder-source-inventory.json`：185条来源记录（数据级联73／重复周期55／消息提醒57），逐项处理185，未处理0；计数包含公共候选排除、内部存储和复合子键，不等于面板行数或62条本地语义数。

| Schema 身份 | 面板名称 | 本地定义 | 规则数 |
| --- | --- | --- | --- |
| `CustomDatasourceCascader` | 数据级联 | `definitions/CustomDatasourceCascader.py` | 28 |
| `RepeatCycle` | 重复周期 | `definitions/RepeatCycle.py` | 17 |
| `MessageRemind` | 消息提醒 | `definitions/MessageRemind.py` | 17 |

三类都是 `componentCategory=field`。标准组件中文名即识别名；不把数据级联混同于 `CascaderSelect`。公共语义按 `composeFieldProperties` 选取：字段标题、自定义标题及文字、描述及显示方式、必填及提示、编辑、显示、禁止手工编辑、隐藏标题、只读显示、文字对齐方式、字段标题位置、组件尺寸。已有数据库字段名称、节点 ID 和 identifiers 仍是保护身份。三类没有 `relatedField` 面板；不继承关联表单字段规则。重复周期和消息提醒的只读显示模板默认 `true`，数据级联为 `false`。

## 数据级联

真实来源：`advanced/custom-datasource-cascader.meta.ts`、`custom-datasource-cascader-associate-form-setter.tsx`、`custom-datasource-cascader-field-select-setter.tsx`、`custom-data-source-setter.tsx`，PC 的 `CustomDatasourceCascaderField`／`FieldView`、`custom-datasource-cascader-{sync,tag-utils}.ts`，移动端同名组件目录及公共字段壳层。

- `showSearch`（显示搜索）模板 `true`；PC 仅显式 `true` 开启，移动端缺键也开启。`hasClear`（清除按钮）模板 `false`；PC 和移动端还兼容 `allowClear=true`。若旧 `allowClear` 仍开启，不能用 `hasClear=false` 声称已关闭，返回明确澄清，须先宿主迁移。`allowClear` 不是新的独立可写语义。
- `enableAdd`（开启新增）为静态布尔开关，默认 `false`；开启后由真实运行时在既有路径下新增二／三级自定义事项，提交 `{value,dataSource,valueSeq?}`，不代表 Agent 创建运行态数据。关闭保留树、值和序号，不依赖远程服务即可配置。
- `placeholder`（占位提示）来自隐藏模板与 Renderer，默认“请选择”；远程加载暂显“加载中…”。没有专用占位提示面板 setter，不伪装成直接面板项。
- `customOption`（数据源）是 **本地** JSON setter，配置本身不需接口。输入仅 `{dataSource:[{label,value,children?,disabled?}]}`；字符串或有限数字 value、16层、总计1000节点、同级值按运行时字符串匹配必须唯一。PC 仅单选且写死 `changeOnSelect=false`；不开放多选或 changeOnSelect 属性。
- 树修改保留已有节点路径、value 原类型和未知元数据；可修改静态显示名及 disabled，可添加有界静态节点。使已有默认路径不再是启用叶子的修改要求先单独清空默认值，防止用户勾选子集后失效。不删除、移动、改值或改绑既有节点，避免绕过引用检查；跨节点整体复制树也拒绝。处理器将 `dataSourceOrigin` 原子设为 `manual`，保留容器未知元数据。`clear/reset` 请求手动空树；非空旧树因删除引用保护而拒绝，不能借清空绕过。手动空树阻止远程请求，但运行时仍可能回退已持久化树，不能宣称已删除业务数据。
- `defaultValue` 是隐藏 Schema 默认值；可写输入 `{value:[完整真实叶子路径]}`，空数组表示空路径。非空路径只接受最终本地手动树，逐级、类型、禁用与叶子校验，不用远程表单猜 ID。处理器保留默认对象元数据及 `valueSeq`；非空路径写入最终本地树快照。clear/reset 仅清空路径并保留已有树、序号和当前运行时值。复制只取真实来源路径，在目标树复验，保留目标元数据，不复制来源树或序号。默认路径依赖同批数据源动作，缺选依赖明确阻止。
- 树和默认值均需真实专用 `handlerId` 与宿主有界 schema；标量、平面选项或其他组件 handler 不能授权。所有提案先在副本模拟，before 保留原始完整 `customOption/defaultValue`，payload 新值只出现一次，effects 仅解释。

以下配置按当前约定暂缓，知识说明保留，set／clear／unset／reset／copy 均由本组件 hooks 明确拒绝：

| 语义／存储键 | 标准名 | 接口与副作用依据 |
| --- | --- | --- |
| `associateForm` | 关联表单 | `queryFormTree/getAssociateFormList` 提供应用分组与真实表单；切换应原子清空下面五项映射 |
| `parentId` | 父级ID | `getUserBackendFormColList` 提供关联表单真实字段 |
| `selectLabel` | 数据标题（label） | 同上，单字段 `{value,label,key}` |
| `selectValue` | 数据内容（value） | 同上，单字段 `{value,label,key}` |
| `isCustom` | 自定义标识 | 同上；这里是字段映射，不能误当树节点的静态布尔属性 |
| `condition` | 条件配置 | 同上，多字段 `{value,label,key}[]`；不透传任意条件JSON |
| `functionFormula` | 无本组件直接面板名 | 共享公式扫描存在；公式资料接口暂缓，不手填公式 |

`dataSourceOrigin` 是树处理器派生来源标记；`value/dataSource/valueSeq/isCustom` 的运行时提交键不是独立属性写入口。`__designMode/__runtimeContext` 为宿主注入。监控配置只由 Calculate／CustomCalculate 消费，本组三类不登记 `monitoredFields/monitoredType`。

## 重复周期

真实来源：`advanced/repeat-cycle.meta.ts`、共享 `form-runtime/src/repeat-cycle.ts`、PC `fields/repeat-cycle/RepeatCycleField.tsx`、移动 `components/repeat-cycle/`。meta 除公共属性外没有专有面板项；`defaultValue` 模板为 `{type:"none"}`，隐藏静态默认值配置由本地受控语义提供。

`defaultValue` 作为一个原子复合配置，不开放叶子点路径：

| 键 | 标准显示名／枚举 | 范围与依赖 |
| --- | --- | --- |
| `type` | 不重复=none、每天=daily、每周=weekly、每月=monthly、每年=yearly、每工作日=weekdays | none 仅保留 type；其他类型必须有结束配置 |
| `interval` | 频率／重复频率 | 除 none/weekdays 外为1–99整数 |
| `weekdays` | 重复于／重复星期 | weekly，非空且唯一，周日=0到周六=6 |
| `monthDay` | 重复于／重复日期 | monthly/yearly，1–31整数 |
| `month` | 重复月份 | yearly，1–12整数；允许2月29日，拒绝4月31日等永不存在月日 |
| `endType` | 结束方式：限定次数=count、截止日期=until | 活动周期必需 |
| `count` | 限定次数 | count，1–999整数 |
| `until` | 截止日期 | until，真实 `YYYY-MM-DD`；不与其他开始字段比较 |

按类型和结束方式使用有界联合 schema，拒绝不适用的额外字段、编辑中间态 null/空截止日期、非法日期、重复星期和公式对象。每工作日固定周一至周五，只跳过周末，不承诺节假日／调休。clear/reset 恢复 `{type:"none"}`，copy 验证完整来源结构；不删除默认键、不修改 runtime 当前值、不创建排程实例，也不要求排程服务已接入。需专用整体 handler 与有界 schema，不使用普通 `modeled-default.v1`。默认值历史为 formula 时拒绝 set/clear/reset/copy 覆盖；隐藏 `functionFormula` 的全部写操作按接口约定暂缓。

## 消息提醒

真实来源：`advanced/message-remind.meta.ts`、共享 `form-runtime/src/message-remind.ts`、PC `fields/message-remind/MessageRemindField.tsx`、移动 `components/message-remind/`。meta 无专有面板项，默认静态对象：

```json
{"enabled":false,"roles":[],"beforeStart":{"mode":"none","minutes":0},"beforeEnd":{"mode":"none","minutes":0}}
```

`defaultValue` 整体原子写入，schema 只允许上述四键；两项时长只允许 mode/minutes：

- enabled 为真实布尔。开启时 roles 至少一项，仅本地枚举创建人=creator、召集人=convener、参与人=participant，不能提交人员 ID／对象，也不要求人员接口。角色唯一；数组次序不表示优先级，运行时按创建人、召集人、参与人显示。
- beforeStart=开始前提醒、beforeEnd=结束前提醒，各自独立。none=不提醒且 minutes=0；preset=预设5/10/15/30/60/120分钟；custom=自定义1–59999整数总分钟。小时输入0–999、分钟0–59由 UI 换算；规范存储不带 hours，不接受字符串或非有限数值。
- 开启但两项均不提醒合法。关闭必须同时清空角色并将两项时长设为 none/0，不保留失效配置。clear/reset 使用默认关闭对象；copy 验证完整结构；不通用删除或拆成独立叶子动作。
- 真实开关由关闭开启时，Renderer 初始化召集人、开始前10分钟、结束前不提醒；这不是 Agent 对未明确对象的猜测默认。Agent 接受明确完整静态对象，不自动补齐缺失配置。
- 专用 handler 原子写配置，before 为原完整对象；不解析真实人员、不发消息、不选择消息渠道，不保证通知送达，也不以消息服务为配置前提。源码没有渠道选择面板，不伪造可配置渠道；未来涉及远程渠道资料时仍遵守接口暂缓。
- `functionFormula` 仅共享扫描的隐藏配置，全部写操作暂缓；历史 formula 默认值不能用静态值覆写。

## 四模式、授权与外部差异

| 模式 | 真实面板及运行时事实 | Agent 操作 |
| --- | --- | --- |
| PC Flow | 三meta均可用；通用权限／标题／描述／尺寸；数据级联PC下拉及二三级事项，周期与提醒内联复合编辑，查看用专用摘要 | 本地规则已实现，仍需每轮真实目录、节点策略、专用handler及版本授权 |
| PC Grid | meta支持；Grid面板隐藏hideTitle/textAlign/labelPosition，独立Grid预览复用字段Renderer及单元格样式，标题由单元格承载 | 明确拒绝，现有PC Flow属性门禁不扩大 |
| 移动 Flow | 三meta已注册、addable；数据级联底部级联抽屉、周期类型抽屉及行内参数、提醒角色／时长抽屉；查看摘要；size/readOnlyDisplay面板隐藏，后两类只读始终摘要 | 明确拒绝属性操作；知识可解释 |
| 移动 Grid | 独立MobileGridRenderer分发MobileField／同组件meta，单元格独立标题与对齐；不是projectFlowToMobile的Grid拒绝路径 | 明确拒绝属性操作；不把可渲染当授权 |

移动壳层 `descriptionEnabled` 未列 RepeatCycle/MessageRemind，Flow 平铺描述对两者存在消费缺口；数据级联在名单内。RepeatCycle 移动只读直接摘要，MessageRemind 保留自身Renderer但同样只读摘要；均不声明消费 PC 的只读展示变体。历史移动映射 Markdown 仍写“不支持Grid”、原生日期等，与当前独立Grid及 MobileDatePicker 实现不一致，以当前源码为本次事实，未修改外部文档。

本组三类通过 `DEFERRED_EXTENSION_ACTIONS` 局部声明拒绝 `form.set_formula`，防止通用动作绕过隐藏公式配置暂缓。数据级联同时拒绝 `form.upsert_linkage` 配置暂缓关联数据来源／映射；重复周期、消息提醒没有远程联动配置来源，不额外声明联动拒绝。公共扩展入口按真实目标调用 `validate_extension`，nodeId／fieldId／useSelection／targetFieldId／fieldRef 均验证，返回 `CONFIGURATION_DEFERRED`；旧组件入口不受本组声明影响。

真实 AI `property-engine-catalog.ts` 仍只构建 Input、Input.TextArea、NumberPicker、DatePicker、TimePicker、SelectSingle、SelectMulti 七类目录，本组三组件目录及树／周期／提醒专用handler未接入。本文与测试中的 `test.*` handler 不代表宿主实现或部署；新建授权、当前值 query、copy 来源可读、撤销事务及最终用户编辑草稿仍各自复验。知识说明不读取当前值，不以缺少query拒绝解释。用户提供的生成十种及IR槽位不扩展；原始新增／修改不能绕过这些属性规则。

本次回归入口为 `tests/test_cascade_cycle_reminder_conversion.py`，覆盖来源名称集合、公开编译／知识／模型元数据、复合合法与非法结构、最终候选与依赖、接口暂缓全部操作、before与无突变、query/copy/clear/reset、权限／模式、公式历史及原始动作绕过。外部项目未修改、未运行其构建，未打包或提交。
