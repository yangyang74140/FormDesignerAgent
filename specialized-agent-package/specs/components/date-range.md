# 日期区间：RangePicker

2026-12-02 更新：已纳入受控创建，静态键见[创建矩阵](./README.md#2026-12-02-受控创建矩阵)，实际接入验证见[接入记录](../../../doc/ai-chat-property-edit-integration.md#2026-12-02-批量组件双授权接入)。下文仅属性／七槽位／目录缺失为此前时点；已有复合默认与边界需专用handler，公式及关联来源暂缓。

本组件按 2026-11-30 指定设计器 `ts-ui-ai-form-frontend` 当前磁盘源码核验，HEAD 为 `feca92c1eab81ab3c7e159a52e49b3d4a68b5e49`；设计器仅已有 `packages/form-designer/package.json` 未提交修改，本次只读。组合[公共属性规则](../properties.md)，独立定义位于 `form_generation/components/definitions/RangePicker.py`。

真实 Schema 身份为 `RangePicker`，面板名称“日期区间”，字段类别 `field`，设计器声明 Flow/Grid。2026-12-02 已加入基础新增目录 `FIELD_COMPONENTS`，七槽位可表达 label/name/required，不开放不存在的单一 placeholder；日期格式、双端默认和范围等高级初始配置仍未在新增 IR 表达。原始更新／转换目录 `FLOW_COMPONENTS` 不扩大。语义属性修改、当前值查询、复制、撤销仍限 PC Flow，并分别依赖真实目录、operations、节点策略、revision、保存锁与处理器。

## 来源清单与规则数量

独立来源清单以 meta 的 `composeFieldProperties` 为起点，展开 `sharedProperties.ts` 的公共字段、校验条件、默认模板和布局筛选；同时核验默认值／星期／时间条件 setter、PC 编辑／查看、移动 meta／注册／投影／分发／Flow 与 Grid 公共入口、共享 runtime 与真实 AI 目录／handler。

- 公共面板有 16 个键：label、enableCustomTitle、customTitle、name、extra、extraType、edit、display、disableManualEdit、hideTitle、readOnlyDisplay、textAlign、labelPosition、size、required、requiredMessage。name 属于受保护身份，其余 15 项复用 common；`relatedField` 在本组件专有面板出现，当前通过显式登记共享关联规则，PC Flow已有字段set／改绑／clear已恢复，见[公共关联规则](../properties.md#选择关联表单字段)。无需排除公共定义。
- 组件面板有 9 条 setter 行、8 个唯一键：dateFormat、allowClear、defaultValueConfig、defaultValue（custom／formula 条件重复行）、disabledDays、minTimeCondition、maxTimeCondition、relatedField。因此面板共 25 条 setter 行／24 个唯一键；“限制可选范围”是分组，不另算可写属性。
- Agent 共 22 条语义：16 条公共语义（含 relatedField、不含身份 name）与 6 条本组件语义。defaultValueConfig/defaultValue 组成一个默认值语义；名称与底层键不能按数量硬配对。共 60 条来源记录（25 条面板行、10 条 setter 子项、25 条跨层配置或排除项）均有处置，未处理 0；每项来源、模式、处置与验证记录保存在本次会话 `files/date-range-conversion-audit.json`。

## 组件专有语义

| 语义／面板标准名 | 值、默认与操作 | 副作用与约束 |
| --- | --- | --- |
| `dateFormat`／日期格式 | 默认 YYYY-MM-DD；set/reset，copy/query 仍需授权；保存后或保存状态不明禁止修改 | 键为 dateFormat，不能用 DatePicker 的 format；需要专用 handler 和值 schema。年/月格式原子清空 disabledDays，不写 placeholder |
| `allowClear`／清除按钮 | 布尔，默认 true；set/clear/reset；clear 为 false | 控制运行时清除按钮；PC/移动清除字段值写 `[]`，这不是清空默认值操作 |
| `defaultValue`／默认值 | `{mode:"undefined"}`、`{mode:"systemDate"}` 或 `{mode:"custom",value:[开始,结束]}`；clear/reset 为 undefined | 专用原子处理器同步 defaultValueConfig/defaultValue；无／系统日期删除静态内容；不创建独立 start/end props |
| `disabledDays`／可选星期 | `null` 或 `{enabled:boolean,days:string[]}`；clear/reset 为 null | days 表示允许选择的星期；唯一0–6字符串，启用时非空，年/月格式不允许；需有界 schema 与专用 handler |
| `minTimeCondition`／最早时间 | `null` 或 enabled=true 的互斥分支；clear/reset 为 null | 固定值、当前 Schema 日期字段引用或动态值；需有界 schema 和专用 handler |
| `maxTimeCondition`／最晚时间 | 同上 | 最早不得晚于最晚；固定范围按年/月/日粒度，带时格式仍不限制同日时分秒 |

日期格式的真实选项为：年=YYYY、年-月=YYYY-MM、年-月-日=YYYY-MM-DD、年-月-日 时=YYYY-MM-DD HH、年-月-日 时:分=YYYY-MM-DD HH:mm、年-月-日 时:分:秒=YYYY-MM-DD HH:mm:ss。星期真实选项为：周一=1、周二=2、周三=3、周四=4、周五=5、周六=6、周日=0。

默认模式的真实选项为“无／自定义／系统日期／公式编辑器”。custom 内容 setter 的 label 为空白，归属于“默认值”。本地受控 custom 必须恰有两个格式严格匹配、真实日历合法的日期字符串，且开始不晚于结束；支持同日。clear/reset 不带 payload.value；set/copy 的唯一目标新值在 payload.value，before 是组合存储快照。已有模式缺失时，空数组/null/空白两端按无默认值读取；非空历史数组保留原快照再复验。历史数字键对象和公式编码可被设计器回显，不作为本地新写入格式，不静默迁移或字符串化。

日期区间 setter `applyCustomRangeDefault` 与 `applyDefaultValueModeChange` 调用 `context.setProps` 同时写 `defaultValueConfig/defaultValue`，PropertyPanel 在一次 updateNode 中合并。PC/移动 Renderer 写两字符串数组；systemDate 在空值时播种 `[今天,今天]`，Agent 不读时钟生成两端。子表关联的 `targetPart=start/end` 是另一条关联映射协议，用于拆分目标选择，不是本组件默认值或可独立写入的 Schema 叶子。

## 范围、最终候选与选择依赖

时间条件 setter 的来源选项为“动态值 dynamic／固定值 fixed／字段值 field”；动态模式为“填写时 current／填写前 before／填写后 after”。current 的锚点为当天 today、当周 currentWeek、当月 currentMonth、下月 nextMonth、当季 currentQuarter、当年 currentYear；before/after 的单位为天 day、周 week、月 month、季 quarter、年 year，offsetValue 为非负有限数。PC 动态偏移按 1/7/30/90/365 天近似计算，不宣称日历月精确偏移。

- fixed：只带 enabled/source/fixedValue；fixedValue 必须匹配最终 dateFormat。
- field：只带 enabled/source/fieldName。本 meta 没有覆盖 setter 默认候选 `DatePicker`，因此本地验证引用其他唯一顶层 DatePicker 的真实 props.name，不接受自身、RangePicker、TimePicker、缺失／重复名称或嵌套节点。面板支持 name 缺失回退 id，当前本地受控路径不开放该回退。该引用读取当前 Schema，无接口依赖，不归入远程关联暂缓。
- dynamic/current：只带 enabled/source/dynamicMode/dynamicAnchor；before/after 只带 enabled/source/dynamicMode/dynamicUnit/offsetValue，禁止分支残留。

PC Renderer 会对年／月／日粒度取开始或结束边界；因此带时格式最早09:00、最晚12:00仍允许同一天01:00至23:00。本地按同样的日期粒度比较固定范围和默认区间，同时仍按完整精度检查默认起止顺序。动态边界不由 Agent 读取当前时间作静态推断；星期限制作用于选择器日期格，不宣称是后端或提交时强约束。

本地复用 temporal 的严格日期校验、清除、动态分支与引用校验，通过组件内映射提供 DatePicker 日期语义；不改共享族，也不把 TimePicker 默认格式误套入 RangePicker。批次先模拟后按最终 dateFormat 复验默认区间、已有固定边界和引用，默认值／星期／最早／最晚对本批日期格式建立 actionId 依赖。用户缺选依赖、年/月格式与显式启用星期冲突、非法区间整批拒绝。清空／重置仍检查 handler/schema，不能绕过授权。

## 四模式与运行时事实

| 模式 | 面板／真实入口与行为 | Agent 当前操作 |
| --- | --- | --- |
| PC Flow | meta→RangePickerField，六种日期精度、星期、边界、清除、系统日期、size及公共只读 helper；查看 RangePickerFieldView 将两端字符串用 ` ~ ` 连接，空值“-” | 唯一语义属性模式；真实宿主目前缺整个组件目录，未获授权仍拒绝 |
| PC Grid | meta明确支持；公共 GridPreview 经注册字段 Renderer，标题／内容格布局和样式由 Grid 管理，hideTitle/textAlign/labelPosition 面板隐藏 | 属性和本组件字段生成均拒绝 |
| 移动 Flow | RangePicker 同身份 meta→组件注册→projectFlowToMobile→MobileField→MobileRangePickerField→MobileFormRenderer；底部两步或四步向导，最终确认写数组，清除写[]，取消不写值 | 语义属性拒绝；本次不登记字段生成 |
| 移动 Grid | MobilePreviewRenderer 独立 Grid 入口→projectGridSchemaToMobile→Flow投影→MobileGridRenderer→MobileField，传 getFieldValue 复用本组件 | 语义属性和Grid生成均拒绝 |

移动面板隐藏 PC size/readOnlyDisplay；Grid 另隐藏标题布局三项。移动交互是适配，查看会按 dateFormat 规范化，PC 查看保留两端字符串原文。旧 `docs/agent-rules/pc-to-mobile/components/RangePicker.md` 的“Grid不支持”已落后于当前独立 Grid 入口；其旧“relatedField可编辑”也与当前 PropertyPanel 通用 disabled 规则有差异，不能用旧文档宣称放开。此处记录现有事实，不修改外部文件。

共享 runtime 按 defaultValue 收集静态值并跳过公式默认值；systemDate 由 Renderer 播种。必填把空数组视为空，权限继承公共 access helper；共享 validateField 没有独立日期区间格式、起止、星期或时间边界的提交校验。日期区间可作为计算组件监控日期的来源；monitoredFields/monitoredType 的配置入口归属 Calculate/CustomCalculate，并非本组件面板属性。共享 functionFormula 链可扫描任意节点的隐藏对象，但本 meta 无此 setter，配置资料需接口，不新增可写规则。

## 暂缓、排除与外部接入

选择关联表单字段 relatedField 本轮已按用户要求恢复PC Flow已有字段set／改绑／clear，两轮原生澄清用getType.type=RangePicker读取真实目录并原子同步节点／根relatedFields；日期区间的值数组不在配置时回填。新增及copy/reset/unset不开放。公式编辑器默认值仍依赖公共公式资料并明确暂缓，不将任意JSON、猜测ID或公式字符串透传。含暂缓请求的批次不交付部分执行动作；规则说明和读取当前值仍按各自授权处理。

name/id/identifiers、disabledName／保存状态、运行时 value/onChange/disabled/readOnly/readonly、Grid派生 style/className/align、打印内部标记和全局字号有意排除普通属性。placeholder/options/hourStep/minuteStep/secondStep 不属于本组件已核验配置；format 是 DatePicker 键，不能借中文别名写入。通用文本 validation 点路径不因共享消费者存在就开放。

真实 `createPropertyDefinitions()` 只含原七类组件，没有 RangePicker；现有 modeled-default.v1、temporal-format.v1、temporal-bound.v1 分支均按单日期／时间处理，不能仅加组件名或直接 spread 即视为完成接入。本组件 `validate_handler` 明确拒绝这些已知不兼容处理器，以及 scalar.v1/option-patches.v1/select-default.v1；共享注册器须在 `ComponentRules.validate_handler` 开头分派可选同名组件 hook，使 set/clear/reset 都经过检查。后续需宿主显式登记22条中实际开放项、两端默认值 schema、日期格式存储和星期副作用、DatePicker字段引用、最终草稿复验与原子应用／回执；query/copy/undo继续分别声明真实支持。本地测试 fixture 的 `test-range-*.v1` 是测试授权，不是现有宿主 handler 名或已部署证明。确认卡名称仍由真实目录投影，模型本地补名不能代替真实目录。

## 验证

`tests/test_date_range_conversion.py` 的来源预期独立于注册表：公共／专有数量和名称、枚举、无读取许可知识说明、模型目录、dateFormat隔离、保存锁、默认两端原子映射、遗留快照、公式／关联拒绝、日期合法性与顺序、最终格式及选择依赖、星期、边界粒度、DatePicker引用、handler门禁、clear/reset/copy/query、四模式拒绝及宿主输入不变。测试验证本地确定性编译，真实模型、外部组件测试和应用链路未在本次运行。

从仓库根目录运行：

```bash
PYTHONPATH=specialized-agent-package/tests python3 -B -m unittest test_date_range_conversion -q
```
