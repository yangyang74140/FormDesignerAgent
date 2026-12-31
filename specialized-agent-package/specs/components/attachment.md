# 附件 `Upload`

2026-12-02 更新：附件已纳入受控创建，静态键见[创建矩阵](./README.md#2026-12-02-受控创建矩阵)；本轮接入证据见[接入记录](../../../doc/ai-chat-property-edit-integration.md#2026-12-02-批量组件双授权接入)。下文仅属性／七槽位／目录缺失为此前转换时点；接口目录与新增文件来源继续暂缓，普通配置不以上传服务为前提。

2026-11-30 依据指定设计器 `/Users/mac1/company/project/drive-flow-openspec-coding/frontend/ts-ui-ai-form-frontend` 当前磁盘源码转换；HEAD 为 `feca92c1eab81ab3c7e159a52e49b3d4a68b5e49`，仅 `packages/form-designer/package.json` 有既有改动。真实组件名 `Upload`、面板名“附件”，不是 `ImageUpload`。本次只实现 Agent；外部项目保持只读。

来源全集以 `configs/component-metas/basic/upload.meta.ts` 的 `composeFieldProperties("Upload", …)` 展开公共面板，再核对专用 setter、PC 编辑／查看、移动公共 Renderer／独立 Grid、共享 runtime、默认模板及 AI 目录。来源面板共 30 项：16 项公共（包括受保护 `name`）、14 项专有（包括 `relatedField`）；目标登记 29 条语义规则，`name` 作为身份解释而不写入。显示设置还展开 3 个子键及 10 个选项。隐藏兼容键、运行时值、公式／监控和接口配置分别登记于会话 `attachment-conversion-audit.json`，没有把现有规则表当作来源全集。

## 公共属性

附件实际组合字段标题、自定义标题、自定义标题文字、数据库字段名称、描述信息／描述显示方式、必填／提示内容、编辑／显示／禁止手工编辑、隐藏标题、只读显示、文字对齐方式、字段标题位置、组件尺寸。复用[公共规则](../properties.md)，不复制权限、身份和依赖处理。`requiredMessage` 原面板名“提示内容”，按父级展示为“提示内容（必填）”。`name` 不能修改；无 `placeholder`、文本长度、唯一性或选项规则。

PC `FormRenderer` 公共壳层消费 `readOnlyDisplay`，`fieldDescription` 消费尺寸／标题样式；`UploadField` 自身没有输入框尺寸控制。因此尺寸仅公共壳层生效，不保证附件按钮按尺寸改变。移动端面板全局隐藏尺寸和只读显示，移动上传控件不消费这两项。关联字段本轮已按用户要求恢复PC Flow已有Upload的set／改绑／clear，getType.type=Upload；两轮原生澄清与真实目录、原子双写见[公共关联规则](../properties.md#选择关联表单字段)。配置阶段不回填附件值，新增及copy/reset/unset仍拒绝。

## 专有属性与有界语义

| 语义／标准名 | 类型、默认与操作 | 约束和效果 |
| --- | --- | --- |
| `uploadType`／上传类型 | `click` 点击、`drag` 拖拽；默认 `click`，set/reset | PC 拖拽入口文案固定；移动端均适配为点击来源菜单 |
| `buttonText`／按钮内容 | 字符串，默认“上传附件”，set/clear/reset | 空白由 Renderer 回退默认；点击入口消费，不改变拖拽入口文案 |
| `uploadFormat`／上传格式 | `all/document/image/video/audio/compressed/custom`，面板为全部／文档类／图片类／视频类／音频类／压缩包／自定义；默认 all，set/reset | 预置扩展名从共享工具核验；custom 需要最终非空自定义格式；切换预置保留隐藏自定义内容 |
| `customAllowedTypes`／自定义格式 | 带点扩展名字符串；默认空串，set/clear/reset | 英文／中文逗号、空白分隔，归一小写英文逗号并去重；允许 `.tar.gz`。拒绝 MIME、通配符、路径／URL／代码，防止运行时只识别点扩展名后意外不限格式；custom 激活时不能清空 |
| `uploadSizeLimit`／上传大小 | 字符串 `1/5/10/20/50/100/custom`；标签 1MB…100MB／自定义，默认 `10`，set/reset | custom 需要最终有效的自定义上传大小；不接受数字 10 替代字符串枚举 |
| `customUploadSizeLimit`／自定义上传大小（上传大小） | 有限正数 MB，set | 面板原标签为单个空格、仅父级为 custom 时显示、后缀 MB。源码无额外最大值或整数精度；允许正小数，不猜上限。没有默认和清空语义；0／负数／非有限数会令运行时不限制，Agent 拒绝 |
| `displaySettings`／显示设置 | 完整有界对象，set/clear/reset | `hiddenActions`、`visibleFields`、`showAttachmentTip` 三键均必填，无未知键。clear/reset 恢复默认，不是隐藏全部；需要真实专用 handler 和有界 schema |
| `showUploadButton`／显示上传按钮 | 布尔，默认 true，set/clear/reset | false 仅隐藏上传入口，保留列表及其操作，不等于关闭显示或编辑权限 |
| `singleFileUpload`／单文件上传 | 布尔，默认 false，set/clear/reset | true 的最大数量1，后续提交对象、清空 null；false 提交数组。保留数量配置，不迁移现有附件值；无附件专有保存锁 |
| `uploadFileLimit`／上传文件数量 | 有限数值 ≥1，默认5，set/reset | 面板无 precision／最大值；源码按 slice 截断数量，小数有效但取截断整数；单文件时隐藏并忽略、保留配置；不接收0为“不限” |
| `enableDefaultValue`／默认附件 | 布尔，默认 false，set/clear/reset；专用 handler | true 仅启用已存在的默认配置；false/clear/reset 同步 `defaultValue=[]`。不上传新文件、不删除已上传文件或运行时附件 |
| `defaultValue`／默认附件列表（默认附件） | 默认[]，仅 set 空数组／clear/reset；专用 handler | 面板原标签为空格、父级默认附件。只清空已有默认列表，保留开关；非空附件对象／URL／ID／复制均明确拒绝，真实附件选择接口按约定暂缓 |
| `uploadDirectory`／上传目录 | 知识登记，Agent配置暂缓，画布手动选择 | 2026-12-30 用户确认：深层嵌套目录树尚无经确认可用的 Agent 呈现与选择方式，引导用户在画布选中附件，通过属性面板“上传目录”手动选择。Agent 不调用 `/api/ai-knowledge/v1/knowledge/tree`、不发目录选择澄清、不索要ID／路径、不生成设置／更换／清空等目录动作。设计器只选择并保存目录ID，此属性不移动／上传文件、不新建文件夹；不清理既有目录、不影响普通格式／大小／数量及关联字段配置。这是当前产品范围，不是永久平台能力限制 |

`displaySettings.hiddenActions` 只能是去重数组：`sort` 排序、`batchDownload` 批量下载、`download` 下载、`preview` 预览、`edit` 编辑、`rename` 重命名、`delete` 删除；默认 `[]`。`visibleFields` 只能选 `uploader` 附件上传人、`uploadTime` 上传时间、`fileSize` 附件大小；默认三项全选。`showAttachmentTip` 的 setter 文案为“附件提示语”，默认 true。这些是配置可见性，不是远程操作权限或文件内容安全校验。

PC 编辑态的 `edit` 按钮与上传人／上传时间 DOM 当前在注释中，排序、重命名、预览、下载和删除按实际消费者执行；PC 查看只消费预览／下载显隐。移动端显示附件信息和全屏管理、滑动操作，排序配置保留但不执行。不得声称切换显示设置会执行重命名、上传、下载或服务鉴权。

## 依赖、快照和保护

需求分析把「附件大小限制」识别为 `uploadSizeLimit`，「文件类型限制」或「仅允许某类文件」识别为 `uploadFormat`，「按钮文案」识别为 `buttonText`。生成提案时，非预置上限如 200 MB 使用 `uploadSizeLimit="custom"` 和 `customUploadSizeLimit=200`。仅允许 Word 文件使用 `uploadFormat="custom"` 和 `customAllowedTypes=".doc,.docx"`。用户明确指定扩展名时按该范围处理。

「附件上传方式」识别为 `uploadType`，拖拽上传设为 `drag`。「隐藏上传按钮」设 `showUploadButton=false`。「单文件模式／多文件上传」分别设 `singleFileUpload=true/false`。「最多上传 3 个附件」设 `uploadFileLimit=3`。「关闭附件提示语」通过 `displaySettings` 提交完整对象，仅调整 `showAttachmentTip`。关闭默认附件通过 `enableDefaultValue=false` 同步清空默认列表，单独清空列表使用 `defaultValue` 的 `clear` 并保留开关。

上传格式为 custom 时校验最终 `customAllowedTypes`；自定义上传大小同理。激活模式动作依赖本批自定义值动作，缺选依赖阻止应用，不形成互相依赖环。设置隐藏的自定义值可以保留到以后启用；仅改变格式／大小不改写已有附件值。

默认附件关闭必须原子清空列表；默认列表清空不改变开关。保存格式中的 `enableDefaultValue=false` 会由 `form-schema/default-values.ts` 删除空默认值；Agent 不直接保存。运行时 `collectDefaultValues` 仍收集显式静态 `defaultValue`，Renderer 仅在 `value===undefined` 且开关为 true 时补默认；显式 `[]/null` 表示用户已清空，不再次回填。历史 `defaultAttachment=true` 会遮蔽关闭开关，相关请求明确澄清，不擅自清理兼容键。

原始 stored 快照保留缺失／false／空串／空数组；只读说明不读取 stored／resolvedProperties。读取默认附件的真实列表必须有独立 query 权限；本地空数组写入 schema 不授权构造、上传或复制附件。专用 handler 缺失或错误使用 scalar／选项／其他组件 handler 时明确拒绝，clear/reset 也不能绕过。

无依据新增 `watermark/waterMark`、`accept/multiple/maxCount`、`fileList/value`、服务 URL／headers／token、附件对象任意键均被拒绝。`displayText` 是隐藏模板键，PC 仅提示“正文添加能力暂未接入”，移动端不消费，不开放。`defaultValueConfig/functionFormula` 存在共享隐藏公式入口但无 Upload 面板入口，按约定暂缓；`monitoredFields/monitoredType` 的计算仅适用于 Calculate/CustomCalculate，不给附件新增监控配置。附件不适用 options／搜索／分页配置。

## 四模式和接入范围

| 模式 | 当前设计器事实 | Agent 操作 |
| --- | --- | --- |
| PC Flow | meta 默认模板、公共面板、UploadField／UploadFieldView 及 FormRenderer 入口注册；普通配置本地，上传／目录／默认文件需服务 | 仅语义属性已实现，仍需本轮目录、节点策略、版本和专用 handler |
| PC Grid | meta supportedCanvasModes 含 grid，GridPreview／GridCellContent 走公开字段注册；隐藏 hideTitle/textAlign/labelPosition，标题由单元格承载 | 当前明确拒绝属性修改、查询、复制和撤销 |
| 移动 Flow | mobileUploadMeta + projection + MobileField 公共入口；点击来源菜单／全屏列表适配；忽略拖拽／size/readOnlyDisplay等差异 | 当前明确拒绝属性操作，可做规则知识说明 |
| 移动 Grid | 当前独立 MobileGridRenderer 从单元格进入 MobileField，MobilePreviewRenderer 公共入口使用它；与 Flow 投影拒绝 Grid 是不同链路 | 当前明确拒绝属性操作，可做规则知识说明 |

`docs/agent-rules/pc-to-mobile/components/Upload.md` 仍写移动 Grid 不支持，并称移动面板隐藏 uploadType；当前源码已有独立 Grid，`PropertyPanel.tsx` 当前只全局隐藏 size/readOnlyDisplay，没再对 Upload 隐藏 uploadType。本次按源码记录差异，不修改外部文档或授予 Agent 新模式。

历史宿主 `modules/left-panel/ai/property-engine-catalog.ts:createPropertyDefinitions()` 仅原七类组件，没有 Upload 附件专有 handler；本地规则和测试 fixture 不能证明复杂配置已接入。2026-12-02 Upload 已登记 label/name/required 基础新增，真实空上传组件不要求先上传文件或配置附件服务；仍依赖本轮 create 授权，格式、大小、默认文件等高级初始配置不在七槽位表达，也不能用原始 props 动作绕过。已有属性基础语义与附件专用 handler 分开授权。

知识说明／中文名／合法值／依赖／拒绝和 PC Flow 编译通过独立 `tests/test_attachment_conversion.py` 验证；fixture 的 `attachment-*.test-only` handler 明确只作测试授权。模拟模型测试只证明目录进入现有 pipeline 并由编译器生成动作，不代表真实模型、外部应用、安装产物或部署验收。Apply、撤销和保存仍由宿主分别授权和执行。
