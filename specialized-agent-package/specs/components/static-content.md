# 文本、分割线与描述文本

2026-12-02 更新：三类辅助组件已纳入受控创建，不强造name/required/options；静态键见[创建矩阵](./README.md#2026-12-02-受控创建矩阵)，实际接入验证见[接入记录](../../../doc/ai-chat-property-edit-integration.md#2026-12-02-批量组件双授权接入)。下文未新增／目录缺失为此前转换时点；不以helper的isLinkageContainer标记冒充结构容器或更改身份；模板空态及七槽位之外的静态键仍逐项取创建授权交集。

2026-11-30 从用户指定设计器 `frontend/ts-ui-ai-form-frontend` 的当前磁盘源码核验 `CustomText`（文本）、`Divider`（分割线）、`CustomParagraph`（描述文本）。提交为 `feca92c1eab81ab3c7e159a52e49b3d4a68b5e49`，外部已有改动仅 `packages/form-designer/package.json`；本次保持外部只读、未调用接口。稳定业务规则由三个同名组件模块维护，共享的 helper 子集由 `definitions/_shared/helper.py` 复用。当时只有属性及知识路径，未扩展十种基础字段、七槽位 IR 或全局 PC Flow 属性操作范围；当前创建和属性接入按上段及创建矩阵判断。

## 来源与身份

真实 meta 位于 `packages/form-designer/src/configs/component-metas/helpers/{custom-text,divider,custom-paragraph}.meta.ts`。三者 `componentCategory=helper`、`category=field`、支持 Flow/Grid、整行显示，虽然声明 `valueProperty=value`，其 Renderer 不读取运行时 value 或调用 onChange。描述文本的 `isLinkageContainer=true` 是元数据，不能据此把它当作布局容器。

公共候选展开自 `sharedProperties.ts`，先保留六项 BASE 和八项 LAYOUT 再按 meta 筛选。三者选入 `label/enableCustomTitle/customTitle/name/display/hideTitle`，`name` 是受保护身份，不登记普通写入；文本额外定义正文 `textAlign`，覆盖共享的标题对齐语义。`extra/extraType/edit/disableManualEdit/readOnlyDisplay/labelPosition/size` 不在这三类实际面板；共享标题对齐也不适用。未开放 required、默认值、关联字段或任意 CSS/props 路径。`PropertyPanel` 的“样式”页仅显示“样式编辑（即将开放）”，不代表可写样式目录。

运行时的通用默认值／函数公式收集会遍历节点，没有 helper 排除；历史 `defaultValue/defaultValueConfig/functionFormula` 不能当作不存在。本次没有这些组件的配置入口，不新增通用默认／公式写入，公式配置按既定接口依赖约定暂缓。`readMonitoredFormulaContent` 明确仅处理 Calculate／CustomCalculate，`monitoredFields/monitoredType` 对本组三组件不适用，有意排除而不误列为待接入属性。节点身份、内部 `__hideLabel/__canvasLayoutMode`、presentation、元数据与运行时 value 均保留而不开放普通属性修改。

## 实际复用的公共属性

| Agent 语义 | 面板标准名称 | 存储、默认和边界 |
| --- | --- | --- |
| `label` | 字段标题 | 最多50字且非空白。三组件 reset 分别为文本／分割线／描述文字；描述文本的组件名与默认标题不同 |
| `enableCustomTitle` | 自定义标题 | 默认 false，关闭保留文字 |
| `customTitle` | 自定义标题文字 | 默认空串，最多50字，依赖最终开关开启；同批需动作依赖 |
| `display` | 显示 | 权威 `access.visible`，缺省 true；关闭通过 access helper 同步关闭编辑、必填、禁止手工编辑，并同步兼容 required |
| `titleHidden` | 隐藏标题 | `hideTitle`，默认 false，只隐藏组件内标题 |

`DISPLAY_PROPERTY` 虽来自 helper meta，但仍带 `accessKey=visible`；`PropertyPanel.tsx` 的 access 分支读取 access 并调用 `applyAccessToggle`，所以显示不能映射成 `props.display`。PC 文本与描述文本 Renderer 另读历史 `props.display=false`，这是额外门禁。显示请求启用时遇到该历史键明确澄清，不擅自删除或写另一份显示配置。PC 分割线不直接读取该键；移动公共根入口按 access 过滤，嵌套入口还会检查旧 display，不能把不同消费者描述成统一行为。

自定义标题的配置与消费也不同：当前 PC 三个组件的内绘标题直接读取 `label`；移动文本通过 `resolveFieldTitle` 使用已开启的 `customTitle`，移动分割线和描述文本仍直接读 `label`。Grid 单元格标题另走公共路径。规则说明如实披露差异，保存配置不代表所有 Renderer 的内部标题已切换。

## 文本 CustomText（7条规则）

| 属性 | 标准名、值与操作 |
| --- | --- |
| `content` | 内容；字符串，默认“文本”。普通文本保留换行，编辑器空串或空段落不生成正文节点。clear 写空串，reset 写“文本”，授权 unset 删除覆盖后回退“文本” |
| `textAlign` | 文字对齐方式；左对齐=left、居中=center、右对齐=right。控制正文，不是字段标题；默认left，不继承表单标题对齐。reset写left，授权unset删除后仍为left；clear不支持 |

`CustomRichTextSetter` 使用 wangEditor 的正文编辑器，工具栏包含标题、粗斜体、下划线、删除线、颜色／背景色、字号／字体／行高、列表／待办、段落对齐、链接、表格、代码块与分割线。它写入普通字符串HTML；PC／移动均存在 `dangerouslySetInnerHTML` 消费，不能透传任意脚本或把公式对象字符串化。

本地内容规则保留受控静态 HTML：段落／标题、静态文字格式、列表、表格、代码文字、分割线及 http/https/mailto 链接。格式使用有界标签、属性和 style 白名单；href拒绝控制字符、凭据、相对／协议相对地址及脚本／data协议。拒绝脚本、事件属性、iframe/SVG、资源媒体、任意 CSS URL／表达式、未知属性及不闭合结构，不静默清洗后交付丢失需求的提案。普通段落内容里的代码文字可以展示，不执行JavaScript。工具栏存在待办项不表示可透传未知交互HTML；带input或未核验编辑器data属性的待办序列明确拒绝，可使用静态列表，不伪造编辑器序列化结构。媒体选择／上传不是此文本面板的静态内容配置，不用 image/src 绕过资源约束。

## 分割线 Divider（7条规则）

| 属性 | 标准名、值与操作 |
| --- | --- |
| `dividerType` | 分割线类型，默认solid。实线=solid、虚线=dashed、点线=dotted、双实线=double、双虚线=double-dashed、实线2=solid-2、实线3=solid-3。reset为solid，授权unset回退solid；clear不支持 |
| `dividerColor` | 分割线颜色，默认`#DFE2E7`。受控十六进制色值；clear写空串，reset写默认色，授权unset删除覆盖恢复默认 |

名称按面板原文保留。PC及移动线型实际为 solid 1px、dashed 1px、dotted 1px、double 2px、dashed 2px、double 4px、double 6px，不能把“实线2/3”猜成2/3像素。PC空颜色保留空内联borderColor，由CSS层叠决定，不能声称空串等于默认；移动非空检查会把空串回退默认色。颜色只接受ColorPicker使用的十六进制（3/4/6/8位）或清除空串，不接受URL、CSS变量、任意代码。

## 描述文本 CustomParagraph（10条规则）

| 属性 | 标准名、值与操作 |
| --- | --- |
| `content` | 段落内容；默认“描述文字”，最多200个UTF-16代码单元（面板TextareaSetter限制），换行保留。纯文本，HTML按文字显示；clear空串、reset默认文字，授权unset删除覆盖 |
| `paragraphType` | 段落样式；面板选项原文与值一致：blue、green、red、orange、darkBlue、grey，默认blue。2026-12-09 用户要求确认卡显示中文，Agent 同源展示标签依次为蓝色、绿色、红色、橙色、深蓝色、灰色；不改面板知识选项或执行值。set/reset及授权unset均由专用原子handler更新并删除三颜色键，clear不支持 |
| `backgroundColor` | 背景颜色；缺失／空串／空白回退最终主题背景，没有固定局部默认色。clear/reset写空串恢复主题，授权unset删除键 |
| `fontColor` | 文字颜色；非空fontColor优先，再读非空borderColor，最后主题文字色。clear/reset可能显露兼容颜色，不能宣称总恢复主题；授权unset删除键 |
| `borderColor` | 兼容文字颜色；真实meta存在ColorSetter，但linkage隐藏；它是历史文字色，不是边框。有效颜色按fontColor→borderColor→主题，保留独立stored状态 |

六种主题的背景／文字为 blue `#e5f7ff/#00a4ee`、green `#e0f7f0/#1ab081`、red `#fdf4f3/#f8544b`、orange `#fff1e3/#fa8c16`、darkBlue `#e3ecfb/#002fa7`、grey `#f6f7f8/#dfe2e7`。缺失、空串、继承与主题有效值分开记录；查询／复制读取有效颜色但保留来源stored快照，宿主显式resolvedProperties优先。

`linkageRules` 在paragraphType变更时把backgroundColor/fontColor/borderColor同时置undefined；Agent以删除三键模拟，不能用scalar.v1只改主题。同批重新配置颜色须放在样式动作之后，并依赖样式动作；缺选依赖拒绝。反向顺序导致颜色被清除，最终候选 `SEMANTIC_CONFLICT` 整批拒绝。复合before仍为该语义真实stored状态，宿主必须按相同revision原子复验全部派生键。

## 四模式事实与授权

| 端／布局 | 面板事实与运行时事实 | Agent操作 |
| --- | --- | --- |
| PC Flow | 三meta明确支持；正文与线型／主题编辑、查看均有真实Renderer。文本对齐控制正文；自绘标题及access门禁按上文 | 本地规则可执行测试授权的已有属性set/clear/reset、明确allowUnset的unset、query/copy；仍需真实目录与节点策略 |
| PC Grid | 三meta支持；文本与描述文本通过hideTitleOnly隐藏hideTitle面板，文本正文对齐保留。Divider未调用该过滤器，hideTitle面板仍存在；公共`__canvasLayoutMode`避免重复内绘标题；段落使用Grid内容对齐CSS变量 | 全局属性链拒绝Grid，不能凭meta开放 |
| 移动 Flow | 公共meta注册、projection支持、MobileField分发、fieldAccess和公共Renderer均已接线；查看仍走自身内容Renderer。内容／线型／主题映射adapted，编辑权限对无输入展示内容not-applicable；自定义标题与旧display差异如上 | 全局属性链拒绝mobile；知识说明可用，不授权写入 |
| 移动 Grid | 当前独立`MobileGridRenderer`通过MobileField渲染三类，access过滤和cellStyle生效；Grid标题拆分抑制内部标题。`projectGridSchemaToMobile`还提供保持props的Flow投影，不能用旧文档所说“Flow投影拒绝Grid”否定独立Grid路径 | 全局属性链仍拒绝；没有扩大移动或Grid应用处理器 |

外部旧的三份PC到移动映射文档仍宣称Grid整体不支持，与当前独立Grid实现不一致，本次只记录差异。四模式事实来自源码，本次没有运行外部构建或真实浏览器／安装产物测试。

## 外部目录与验证边界

实际 `property-engine-catalog.ts:createPropertyDefinitions()` 只有七类已有字段，不含这三helper；本地规则、标准名与知识完成不代表真实宿主已有目录、handler、确认卡或应用能力。生成／create目录和已有属性目录分别授权；三组件未登记基础字段生成。测试fixture显式是本地测试授权，段落样式使用`paragraph-theme.test-only`，不能据此声称真实目录已接入。

来源逐项审计保存在当前会话产物 `static-content-conversion-audit.json`，含公共筛选前候选、meta、setter副作用、PC查看、移动Flow/Grid公共入口、通用runtime和实际AI目录。来源条目为文本33/33、分割线33/33、描述文本37/37，总计103项、已处理103、未处理0；其中已实现24项、有意排除73项、按约定暂缓6项（每组件隐藏公式2项；监控配置仅适用于计算组件，已按源码排除）。数量包含公共筛选前候选和组合元数据，不能与24条可写规则的语义条目混同。验证结果以该文件最终统计为准。持久回归文件为 `tests/test_static_content_conversion.py`，覆盖来源侧独立清单、标准名／选项、公开compile、模型目录及模拟模型完整pipeline、知识无query、非法输入、clear/reset/unset/copy、存储存在性、主题原子清色／依赖、共享helper引用者和四模式拒绝。模拟模型仅证明输入与编排，不等于真实模型识别或外部应用验收。

本次验证：`PYTHONPATH=specialized-agent-package/tests python3 -B -m unittest test_static_content_conversion -q` 的15项持久测试全部通过；按钮静态事件收束后，与按钮、媒体共享引用者合跑46项全部通过。三组件模块AST、103项审计证据路径与打包source_files收集均通过，收集包含三模块、helper共享模块及本规范，未生成ZIP。父任务最终全量509项全部通过；本组专项是其子集，外部构建和部署不在本次执行范围。
