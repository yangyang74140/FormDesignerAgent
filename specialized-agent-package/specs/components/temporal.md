# 日期时间族：DatePicker、TimePicker

组合[公共属性规则](../properties.md)，共享格式化默认值、allowClear、关联字段与时间范围。保存后的 format 锁定；缺少明确保存状态时拒绝修改。

| 属性 | DatePicker | TimePicker |
| --- | --- | --- |
| format | YYYY、YYYY-MM、YYYY-MM-DD、YYYY-MM-DD HH、YYYY-MM-DD HH:mm、YYYY-MM-DD HH:mm:ss | HH:mm:ss、HH:mm |
| 默认 format | YYYY-MM-DD | HH:mm:ss |
| defaultValue | undefined/custom/systemDate 模式 | undefined/custom/systemTime 模式 |
| custom 内容 | 与最终 format 严格匹配的日期字符串 | 与最终 format 严格匹配的时间字符串 |
| allowClear | 布尔，默认 true | 布尔，默认 true |
| 专有配置 | disabledDays | minuteStep/secondStep：整数 1–59，默认 1；hourStep：整数 1–23，默认 1，运行时键，面板及当前真实属性目录未开放 |

默认值使用 `{mode:"custom",value:"..."}`；非 custom 不携带 value。历史没有模式键时，空串／空白／null 按无默认值读取，非空静态字符串按 custom 复验；不会把空值推断为非法自定义时间。最终静态默认日期或时间不得超出已启用的固定范围。公式模式未开放。按整批最终格式校验，不能因为 IR 顺序不同接受不匹配的默认值；已有静态默认值（含历史缺少模式但有值）和固定范围同样复验，不能只校验本次输入。修改格式／默认值时复验已有启用范围的分支及当前 Schema 字段引用。缺少或空白 format 使用组件默认格式，不能把缺失当作无效日期。默认值及范围对本批 format 修改建立选择依赖。

## 时间范围

minTimeCondition/maxTimeCondition 需要专用 handler 与有界 schema；clear 为 null。非空值必须 enabled=true，并且 source 分支不能残留其他分支字段：

- fixed：只带 fixedValue，按组件 format 校验；同时启用固定上下界时比较先后。
- field：只带 fieldName；引用真实且唯一的其他同类字段，禁止自引用。
- dynamic/current：TimePicker 只支持当前时间，dynamicAnchor 可省略或为 today；DatePicker 需 dynamicAnchor=today/currentWeek/currentMonth/nextMonth/currentQuarter/currentYear。
- dynamic/before 或 after：仅 DatePicker，带 dynamicUnit=day/week/month/quarter/year 和非负 offsetValue。当前说明使用 1/7/30/90/365 天近似偏移，不能宣称完整日历月算法。

## 日期专有联动

disabledDays 使用 `{enabled:boolean,days:["0"到"6"]}` 或 null；days 为允许选择的星期，唯一且启用时非空。YYYY/YYYY-MM 格式不支持星期限制。

仅 DatePicker 的 format 真正改变时更新 placeholder，切到年/月格式同时清除 disabledDays。普通描述修改不触发此联动。TimePicker 不继承日期专有的星期与日期偏移规则。placeholder 默认分别为“年-月-日”和“请选择时间”。

## TimePicker 来源核验与名称（2026-11-30）

来源为指定 `ts-ui-ai-form-frontend` 当前磁盘源码：`configs/component-metas/basic/time-picker.meta.ts`、`modules/property-panel/sharedProperties.ts`、时间默认值／范围 setter、PC 编辑与查看 Renderer、移动 meta／注册／投影／字段分发／公共 Renderer，以及共享 runtime 和 AI `property-engine-catalog.ts`／`property-engine.ts`（前两条相对 `packages/form-designer/src/`）。外部仅只读核验；已有 `packages/form-designer/package.json` 用户改动未修改。独立来源对账保存在本次会话 `files/time-conversion-audit.json`。

| 来源面板／运行时项 | Agent 语义与操作 | 真实差异与边界 |
| --- | --- | --- |
| 格式，时:分:秒／时:分 | `format=HH:mm:ss/HH:mm`；默认 HH:mm:ss，set/reset；保留“时间格式”别名 | 面板键为 format；外部目录首别名错误复用“日期格式”，模型名称补全不修复真实确认卡目录。保存后锁定；不开放 HH 或12小时格式 |
| 默认值；自定义内容项标签为空白 | `defaultValue={mode,value?}`；模式“无／自定义／系统时间”，custom 内容严格匹配最终格式；clear/reset 为 undefined 并删除静态值 | formula 的“公式编辑器”需要公共公式接口，按约定暂缓配置；不将公式对象字符串化。systemTime 由 Renderer 在空值时播种，不由 Agent 读取时钟 |
| 清除按钮 | `allowClear` 布尔，默认 true；本地 set/clear/reset（copy/query 仍需各自授权） | 当前真实目录仅 set/reset。运行时 allowClear 优先于兼容 hasClear；hasClear 不新增独立可写语义 |
| 分钟步长／秒步长 | `minuteStep/secondStep` 整数1–59，默认1，set/reset | meta NumberSetter 给出范围，真实目录明确整数；运行时对旧值取整并截断，本地不静默改写非法请求。HH:mm 保留 secondStep，隐藏秒列；步长不要求默认时间整除 |
| hourStep（无面板标准中文名） | 本地 `hourStep` 整数1–23，默认1，set/reset 规则和说明；不发明面板中文名 | 默认模板及PC/移动Renderer实际读取；无面板setter且真实AI目录缺少此项，因此当前宿主仍拒绝配置；不合成授权 |
| 限制可选范围：最早时间／最晚时间 | `minTimeCondition/maxTimeCondition`；来源“动态值／固定值／字段值”，时间动态仅“填写时”，分支成组替换；clear/reset 写 null | fixed 字符串按最终格式；field 从当前 Schema 枚举其他同类节点，配置不依赖远程接口，不归为关联字段暂缓。面板允许 name 缺失时回退 id，但真实AI handler仅接受唯一顶层 props.name，本地沿用该受控范围 |
| 选择关联表单字段 | 显式登记共享 `relatedField` 规则 | PC Flow已有DatePicker的set／改绑／clear；两轮原生澄清，getType.type=DatePicker，真实目录与原子映射，见[公共关联规则](../properties.md#选择关联表单字段)；新增及copy/reset/unset不开放 |

`timeFormat` 是PC编辑／查看与移动时间helper优先读取的历史运行时键，面板、setter及真实AI格式handler均只写 format。它不转成新的独立可写属性；非空且与最终 format 不一致时，相关格式／默认值／范围请求返回 `TIME_FORMAT_SHADOWED` 澄清，避免生成已被遮蔽的配置。无关描述修改不触发此保护；二者相同或历史键为空时走正常路径。

16个公共面板项逐项适用于时间，复用公共定义：label、enableCustomTitle、customTitle、name、extra、extraType、edit、display、disableManualEdit、hideTitle、readOnlyDisplay、textAlign、labelPosition、size、required、requiredMessage。公共 defaults、access 联动、描述显示方式的局部配置与有效值读取、中文名按[属性规范](../properties.md)处理；表单 extraType 不构成描述显示方式的配置门禁。name 为受保护身份；access 权威态与 required 兼容键属于一个语义操作。TimePicker 当前真实目录缺少自定义标题两项及只读显示，Agent 知识登记不会补授权。

## 四模式事实与操作边界

| 模式 | 真实设计器／运行时 | 本 Agent 当前路径 |
| --- | --- | --- |
| PC Flow | meta支持；TimePickerField消费格式、步长、静态／系统默认值、范围、清除、size及公共只读helper；TimePickerFieldView空值为“-”，字符串原样展示 | 已有属性修改／查询／复制／撤销限此模式，继续需目录、operation、schema、handler、节点策略、revision和保存锁 |
| PC Grid | meta明确支持；GridPreview复用字段控件，标题格、样式及内容格派生由布局入口管理；hideTitle/textAlign/labelPosition在Grid面板隐藏 | 属性路径拒绝，不能用新增本地规则开放Grid |
| 移动 Flow | 独立MobileTimePickerField经meta注册、Flow投影、MobileField分发及公共Renderer；抽屉确认写时间字符串、清除写空串；支持系统时间、三步长和本地字段边界 | 语义属性路径拒绝；基础字段新增仍受原有Flow目录授权 |
| 移动 Grid | 当前MobilePreviewRenderer独立Grid入口经projectGridSchemaToMobile→projectFlowToMobile建立节点映射，MobileGridRenderer→MobileField复用时间控件并传getFieldValue | 属性与字段新增Grid路径均拒绝；历史移动映射文档“Grid不支持”不能覆盖当前源码事实 |

移动端隐藏 size/readOnlyDisplay，使用自身尺寸与公共权限壳层；Grid另外隐藏标题布局三项。`projectFlowToMobile` 直接拒绝Grid，仅约束该投影入口。移动查看按格式规范化，PC查看保留字符串原文。共享runtime收集defaultValue但跳过formula对象；systemTime由Renderer处理。共享validateField做必填等校验，不把时间format当文本格式，也没有独立时间范围提交校验；选择器禁用及确认拒绝越界不能描述成后端约束。

运行时的 `value/disabled/readOnly/readonly/onChange`、表单／Grid派生style/className/align/labelWidth、打印与`__*`内部标记、全局字号、id/name/identifiers/disabledName 不作为普通组件可写属性；身份、保存状态、布局和权限分别沿既有入口。未声明的通用validation点路径也不开放。字段新增IR仍只有7个槽位（client_ref/component_name/label/name/required/placeholder/options），本次不新增格式、步长、默认值或范围槽位，不用后补修改本批新节点绕行。

本地测试用独立来源预期核对25条语义（公共16条含relatedField，时间9条含运行时hourStep），覆盖名称、模型目录、知识说明、格式、步长、默认、范围、引用、依赖、保存锁、模式和DatePicker共享兼容。来源口径为16个公共面板键、11条组件setter行（10个唯一键，defaultValue有自定义／公式条件重复行），合计26个面板唯一键／27条setter行；另有hourStep/timeFormat/hasClear三个独立时间运行时项，动态setter子项和相关运行时分组分别计数，44条来源记录均有处置。

本次同时补齐公共编排门禁：范围 clear/reset 可以跳过不适用的 set 值校验，但不能跳过 handlerId/schema 授权检查。缺少任一项均返回 MISSING_COMPOUND_HANDLER，无执行动作；set/copy/unset 同样保留处理器要求，实际 operations 仍由宿主目录声明。历史 hasClear 回退由Renderer消费，目录标量读取在缺少 allowClear 时使用默认 true；要反映其实际有效值需真实 resolvedProperties，不能将兼容键提升为独立可写语义。

测试fixture授权不等于真实宿主开放；真实自然语言模型、实际安装产物、卡片与外部应用链路未在本次执行。

## DatePicker 完整来源复核（2026-11-30）

本次按指定设计器 HEAD `feca92c1eab81ab3c7e159a52e49b3d4a68b5e49` 的实际磁盘源码复核。来源为 `packages/form-designer/src/configs/component-metas/basic/date-picker.meta.ts`、公共 `sharedProperties.ts`、日期默认值／星期／时间条件 setter、PC 编辑与查看 Renderer、移动日期 meta／注册／投影／字段分发和公共入口、共享 runtime 与 AI `property-engine-catalog.ts`／`property-engine.ts`。设计器仅只读，已有 `packages/form-designer/package.json` 改动保持原状。

来源面板为16个公共唯一键（含受保护 name）、10条组件 setter 行／9个组件唯一键，合计25个唯一键／26条 setter 行；默认值模式与内容合成一条语义，排除 name 后形成23条本地规则。41条来源记录包含分组、setter子结构、隐藏共享公式／监控、运行时注入、身份及四模式入口，均有处置，未处理0。独立来源审计存会话 `files/date-conversion-audit.json`，来源侧预期由 `tests/test_date_conversion.py` 固定，未从注册表反推。

| 面板标准名／来源项 | 本地规则与核验结果 | 真实宿主差异 |
| --- | --- | --- |
| 日期格式 | 六种格式对应“年／年-月／年-月-日／年-月-日 时／年-月-日 时:分／年-月-日 时:分:秒”；保留“格式”识别别名，默认 YYYY-MM-DD | 已保存锁定，真实目录 set/reset；按最终格式严格校验默认值和固定边界 |
| 占位提示 | 默认“年-月-日”，空串主动清空；format 真正变化才覆盖已有自定义占位并按对应中文格式更新 | 缺省 format 已具有 YYYY-MM-DD 的有效默认；补存同一默认格式不触发虚假的占位覆盖 |
| 默认值／空白内容子标签 | 无 undefined、自定义 custom、系统日期 systemDate；成组更新模式和值，clear/reset 删除静态值；真实日期与闰年严格验证 | “公式编辑器”配置依赖接口，按约定暂缓；systemDate 不读取 Agent 时钟，交给 Renderer 空值播种 |
| 清除按钮 | allowClear，布尔，默认 true；false 与缺失分开；clear/reset/copy/query 各自需要本轮 operations | 真实目录仅 set/reset；按钮清除运行时值为空串，不等于清空默认值 |
| 可选星期 | disabledDays，null 停用；启用对象含唯一字符串 days，周一1至周六6、周日0，days 表示允许选择而非禁止选择；年/月不接受启用 | 真实目录仅 enabled=true 且1至7项；历史数组仅保留快照，不能作为新结构；空数组不能声称禁止所有日期 |
| 最早时间／最晚时间（父级：限制可选范围） | 固定值、当前表单字段值、动态值成组互斥；“填写时／填写前／填写后”；当天／当周／当月／下月／当季／当年；单位天／周／月／季／年 | 当前 Schema 同类非自身唯一顶层 props.name 引用不依赖远程接口。偏移为0–10000整数；可静态证明的同单位或跨零点逆序整批拒绝，周期锚点与运行时时钟不猜测比较 |
| 选择关联表单字段 | 显式登记共享 `relatedField` 规则 | PC Flow已有TimePicker的set／改绑／clear；getType.type=TimePicker，其他流程与DatePicker共享，公式暂缓独立保留 |
| 公共16项／身份和隐藏来源 | 复用公共名称、权限、默认、继承与依赖；name/id/identifiers/disabledName不作为普通配置；dateFormat仅为条件setter历史回退 | 自定义标题两项与只读显示有真实面板／Renderer但宿主DatePicker属性目录缺失；隐藏functionFormula无本组件setter，配置继续暂缓；monitoredFields/monitoredType仅属计算组件，不给日期新增配置 |

PC Flow 由 DatePickerField 消费格式、星期、边界、清除、系统日期与公共尺寸／只读壳层；PC查看按 format 格式化，空值为“-”。PC Grid的meta支持与共享Grid控件成立，标题布局三项面板隐藏；移动 Flow为独立日期向导，经meta→projection→MobileField→公共Renderer，移动查看按格式展示，size/readOnlyDisplay隐藏或忽略；移动 Grid由独立预览入口投影并复用MobileField。旧移动映射文档仍写Grid不支持，以本次实际入口为准。

Agent 的语义属性修改、查询、复制、撤销仍只限 PC Flow；四模式可解释已登记知识。字段创建仍使用原7槽位，不新增格式、范围、星期、默认值配置槽位。默认值收集／必填等由共享runtime处理，日期边界由选择器消费；不能把它描述成后端提交约束或本次已执行日期选择。真实模型路由、实际确认卡安装产物和宿主应用未在本次验证，测试授权不代替真实目录。
