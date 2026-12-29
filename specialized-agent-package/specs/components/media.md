# 图片上传 `ImageUpload` 与轮播图 `CustomSlider`

2026-12-02 更新：两类已纳入受控创建，轮播按辅助类别不要求数据库name；静态键见[创建矩阵](./README.md#2026-12-02-受控创建矩阵)，本轮验证见[接入记录](../../../doc/ai-chat-property-edit-integration.md#2026-12-02-批量组件双授权接入)。下文新增／目录缺失为此前时点；新文件来源仍暂缓，已有图集删除／排序等静态编辑与上传分开授权；真实空态模板不要求先上传图片，不将文件对象或图集默认值放入新增动作。

2026-11-30 按指定设计器 `/Users/mac1/company/project/drive-flow-openspec-coding/frontend/ts-ui-ai-form-frontend` 当前磁盘源码转换。HEAD `feca92c1eab81ab3c7e159a52e49b3d4a68b5e49`，仅 `packages/form-designer/package.json` 有既有改动；外部项目只读。本组只登记属性与知识，不扩展基础字段生成、选项目录、七槽位、动作协议或 PC Flow 属性范围。

“图片”在该项目唯一对应 `ImageUpload`，真实面板名“图片上传”，类别 field；`CustomSlider` 为辅助组件 helper，真实面板名“轮播图”。它不是附件 Upload、PowerPoint 或可上传字段。来源为 `configs/component-metas/basic/image-upload.meta.ts`、`helpers/custom-slider.meta.ts`，展开 `sharedProperties.ts`、setter、PC 编辑／查看、移动公共入口及独立 Grid、共享 runtime／保存和 AI 目录。不能把已登记规则表当作来源全集。

## 来源对账

图片上传来源面板 24 项：16 公共（含受保护 name）、8 专有（含 relatedField）；登记 23 条规则。公共候选中另有 13 项校验配置按 component filter 不适用于图片上传，已逐项排除；没有把这些候选登记为可写。轮播图来源面板 9 项：6 公共（含受保护 name）、3 专有；登记 8 条规则。其默认模板还含两个无消费者的历史上传键，保留解释但不开放。

会话 `media-conversion-audit.json` 保存每个来源项、目标规则／排除、四模式、隐藏键、接口暂缓及外部缺口。计数将面板项、过滤候选、隐藏／运行时项和复合子键分别统计，不以一条语义等于一个源码键计数。图集子结构由下面的有界语义处理，不开放原始文件对象。

## 图片上传公共属性

复用公共字段标题、自定义标题／文字、数据库字段名称、描述信息／显示方式、必填／提示内容、编辑／显示／禁止手工编辑、隐藏标题、只读显示、文字对齐方式、字段标题位置与组件尺寸。`name` 是身份，仅解释而不修改。必填提示原面板为“提示内容”，展示名“提示内容（必填）”。ImageUpload 无 placeholder、文本／数字校验、唯一性、options、附件显示设置／上传格式／大小配置。

PC 编辑与查看消费组件尺寸、卡片／列表、图片标题；公共壳层消费只读显示与标题布局。移动端使用缩略图网格，忽略 size/readOnlyDisplay，面板全局隐藏这两项；当前 `PropertyPanel.tsx` 已无旧 `MOBILE_IMAGE_UPLOAD_PROPERTY_KEYS`，uploadType 仍在面板但不改变移动上传入口。

| 语义／面板名 | 类型、默认和操作 | 实际效果与限制 |
| --- | --- | --- |
| `uploadType`／上传类型 | `click/card/drag`，点击／卡片／拖拽，默认 click；set/reset | PC 三入口；移动均为网格＋拍照／相册菜单。旧 button/dragger 仅 Renderer 兼容，不能作为新枚举 |
| `singleImageUpload`／单图片上传 | 布尔，默认 false；set/clear/reset/copy | true 隐藏数量项、后续上传最多1张，值为对象，清空 null；false 为数组。保留数量及已有图集，不迁移运行时值，没有保存锁 |
| `uploadQuantityLimit`／上传数量限制 | 有限数 ≥1，默认5；set/reset/copy | 源码无整数精度或最大值；运行时 slice 截断。单图模式忽略但保留，不把0当“不限” |
| `hideImageTitle`／隐藏图片标题 | 布尔，默认 false；set/clear/reset/copy | 隐藏图片文件名／大小；不隐藏字段标题，与 hideTitle 不同；PC 和移动均消费 |
| `uploadDirectory`／上传目录 | 知识与拒绝，配置暂缓 | getMoveTreeList 提供真实目录ID；缺目录阻止上传，但不阻止静态配置与已有默认图删除 |
| `enableDefaultValue`／默认图片 | 布尔，默认 false；专用 handler 的 set/clear/reset/copy | 关闭原子写 false 与 defaultValue=[]；开启保留既有列表，不选择或上传图片 |
| `defaultValue`／默认图片列表（默认图片） | 默认[]；set 已有 uid 的保留列表、clear/reset；专用 handler | 原面板 label 同为默认图片、title 为空。set `[{uid}]` 仅删除未保留项，必须保持原顺序及真实唯一 uid；保留 URL 和所有元数据。该 setter 没有改名或重排入口。不能提交新文件对象／URL／猜测ID；不支持跨节点复制 |
| `relatedField`／选择关联表单字段 | 本轮恢复PC Flow已有ImageUpload的set／改绑／clear | getType.type=ImageUpload，两轮原生澄清与真实目录、原子双写见[公共关联规则](../properties.md#选择关联表单字段)；配置时不回填图片值，新增及copy/reset/unset不开放 |

默认图片列表是本地配置图集，不是运行时上传值。`CustomDefaultImageSetter` 通过 `DesignerFileAPI.uploadFileToDirectory({file,kbId})` 添加图片，当前无静态链接输入；新增选择／上传按接口约定暂缓。删除既有默认配置不删除远程文件、不请求上传服务，目录尚未配置也可执行。缺 uid／重复 uid／历史字符串列表仅允许整体清空，不生成下标身份或伪造 uid。

Renderer 仅 `value===undefined`、enableDefaultValue=true 且默认列表非空才回填；显式 []/null 不回填。共享 runtime 的 collectDefaultValues 仍收集显式 defaultValue，序列化时 enableDefaultValue=false 或空列表会删除默认值；Agent 不调用保存。历史 defaultValueConfig=formula/undefined 会遮蔽默认图，相关操作明确澄清，不擅自改历史键。

关闭默认图片与清图为一个原子效果。启用开关依赖本批列表修改，列表修改依赖本批单图片／数量限制，缺选依赖拒绝。修改列表时按最终单图／数量检查保留项，超量要求明确保留哪些图片，不仿照setter静默截断；仅切换单图或数量仍保留现有默认列表。显式关闭与非空保留列表冲突整批拒绝；最终候选不允许其他动作重新引入被删除图片。

## 轮播图公共属性

仅组合字段标题、自定义标题、自定义标题文字、显示与隐藏标题五项公共语义；数据库字段名称只作为受保护身份解释。它没有必填、编辑、禁止手工编辑、描述、只读显示、字段标题位置、文字对齐或尺寸面板，不组合全部 COMMON。

显示的面板定义复用 `accessKey=visible`，`PropertyPanel.tsx` 实际读取 access.visible 并通过 applyAccessToggle 写权限；关闭同步关闭编辑、必填、禁止手工编辑，并兼容 required。Agent 保持此权威映射，不映射到 props.display。模板的 props.display=true 不是该面板的实际存储来源；兼容旧键保留，不删除也不声称已解除额外隐藏条件。当前轮播 Renderer 自身并不读取 props.display，其他辅助组件的兼容行为不能推广到轮播图。

当前 meta 已新增自定义标题两项，旧移动映射文档未记录；PC 和移动轮播内部标题仍直接读取 label，不调用 resolveFieldTitle。Agent 可保存已核验配置及依赖，但说明明确其内部标题暂不消费；Grid 标题格另由公共标题路径处理，不冒充已渲染自定义标题。

| 语义／面板名 | 类型、默认和操作 | 实际效果与限制 |
| --- | --- | --- |
| `speed`／切换速度 | 有限数 ≥0.1，默认3秒；set/reset/copy | 无整数精度或额外最大值；PC 同时为自动轮播间隔和 CSS 动画时长，移动水平／垂直仅为间隔，fade 同时为动画时长；多图才自动播放 |
| `effect`／轮播效果 | horizontal 水平滑动、vertical 垂直滚动、fade 淡入淡出，默认 horizontal；set/reset/copy | PC 箭头／指示点；移动手势 Swiper，fade 透明度叠层，不移植 PC 固定300px／fill 样式 |
| `images`／图片添加(最多上传20张) | 默认[]；有界完整保留／排序列表 `[{url,name?}]`，最多20；set/clear/reset；专用 handler | url 必须来自本节点真实已有图集且唯一，仅保留、删除、排序及改名；空 name 按 setter 回退文件名。clear/reset 写[]，防止删键后回退运行时 value；保留原始对象、URL和所有未知元数据；不支持跨节点复制 |

图片 setter `CustomImageRadioSetter` 支持本地改名、拖序、删除，添加只从 file input 选文件再调用 uploadFile。没有静态链接输入。`normalizeCustomImageRadioValue` 能读取历史 URL／对象仅证明兼容，不授予添加新 URL 的能力；Agent 允许引用已存储的字符串 URL，改名时转换为有 URL/name 的对象。来源为空、身份不唯一或无有效 URL 时，局部编辑澄清，整体清空可用。配置无新上传行为，不以文件服务已接入为前提。

`images` 位于 props，只有 null/undefined 才回退运行时 value；空列表不回退。轮播不调用 onChange、不提交图片字段值。两端固定最多20张；模板 `uploadQuantityLimit=20/singleImageUpload=false` 均无面板或 Renderer 消费，不能当作可配置上限／单图开关。顶层 isLinkageContainer 是结构标记，当前判定只认容器节点，本组件 helper 不因此成为容器或获得联动配置能力。

## 专用处理器与操作边界

默认图启停／保留列表分别需要 `image-upload-default-toggle*`／`image-upload-default-list*` 图片上传专用 handler，两者也不能混用，且值 schema 分别为 boolean／仅允许 uid 的有界对象数组；轮播图集需要 `custom-slider-images*` handler 与仅允许 url/name 的有界对象数组。这里是本地处理器族识别，不声明任何新宿主接口或已部署版本；测试使用 `.test-only` ID。真实宿主须提供同语义处理器后才能生成动作。

缺 handler、缺 schema、错误 scalar／option／附件／另一个媒体组件 handler，set、clear、reset 全部拒绝。标量仍受真实 operations/schema/节点策略限制；没有新增专用保存锁，不代表绕过 lockedProperties 或 saved 策略。unset 不替代图集清空。查询可以按独立授权读取完整 stored/resolved 图集，知识说明不读取当前值；复制标量保留来源读取权限，图集复制明确拒绝。

禁用、图片宽高、水印、accept/maxCount、任意 fileList/value、服务 URL／token／headers 不从常见控件经验补造。ImageUpload 的 accept 是 Renderer 固定控制参数，不是 Schema 可写属性。defaultValueConfig/functionFormula 存在通用隐藏公式入口但无本组件 setter，按约定暂缓；monitoredFields/monitoredType 只由 Calculate/CustomCalculate 消费，不给两媒体组件注册。

## 四模式事实与外部缺口

| 模式 | 图片上传 | 轮播图 | Agent 当前操作 |
| --- | --- | --- | --- |
| PC Flow | meta、FormRenderer、编辑／查看注册；三种入口，默认、数量、权限及尺寸 | helper meta、无 Form.Item 直接分发，查看复用编辑；速度、效果、图集 | 仅语义属性，需本轮真实目录／策略／handler |
| PC Grid | meta支持，GridPreview向公共renderField分发；面板隐藏hideTitle/textAlign/labelPosition | meta支持；仅隐藏hideTitle，标题单元格承载通用标题 | 修改／查询／复制／撤销均明确拒绝 |
| 移动 Flow | meta注册、projection、MobileField公共入口；拍照／相册、缩略图和自身查看；size/readOnlyDisplay忽略 | meta注册、自身Renderer，Swiper手势／fade，16:9 cover；无通用标题壳 | 仅规则知识说明，属性操作明确拒绝 |
| 移动 Grid | MobilePreviewRenderer→独立MobileGridRenderer→MobileField→组件meta；Grid结构独立保留 | 同一独立Grid入口，可从真实字段单元格分发；内部标题按Grid标记隐藏 | 属性操作明确拒绝，渲染存在不授予操作能力 |

两组件旧移动规则仍写 Grid 不支持，ImageUpload 还写隐藏 uploadType；当前独立 Grid 入口及面板代码已变化。按当前源码记录差异，不修改外部文档、不把 Flow 投影拒绝 Grid 推广为没有独立 Grid。

真实 `property-engine-catalog.ts:createPropertyDefinitions()` 仍只有原七类，ImageUpload/CustomSlider 均未接入；真实 property-engine 没有上述媒体 handler。Agent 本地规则与 test-only capabilities 不能证明外部应用、确认卡产物或部署。生成目录和七槽位保持不变，原始 props 更新不能绕过语义路径。Apply、撤销、保存分别由宿主授权与执行。

验证入口 `tests/test_media_conversion.py` 覆盖独立来源清单、逐项中文名与选项、模型目录、无读取权限的知识说明、公开编译、图集身份／元数据、默认图原子关闭／依赖、空值／false／0快照、保存状态、专用handler及跨组件误用、复制／查询权限、四模式、原始绕行及模拟模型 pipeline。模拟生成器只证明现有编排和目录可见，不代表真实模型／上传／外部应用验收。
