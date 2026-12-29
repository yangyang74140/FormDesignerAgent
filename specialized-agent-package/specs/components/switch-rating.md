# 开关与评分属性规则

2026-12-02 更新：两类均有受控创建，开关required仅false、评分按真实静态键；见[创建矩阵](./README.md#2026-12-02-受控创建矩阵)及[接入记录](../../../doc/ai-chat-property-edit-integration.md#2026-12-02-批量组件双授权接入)。下文仅属性／宿主目录缺失为此前时点；已有语义及PC Flow、接口暂缓不因创建扩展改变。

2026-11-30 依据指定设计器 `/Users/mac1/company/project/drive-flow-openspec-coding/frontend/ts-ui-ai-form-frontend` 当前磁盘源码，HEAD `feca92c1eab81ab3c7e159a52e49b3d4a68b5e49`。仅外部 `packages/form-designer/package.json` 存在既有修改，本次不修改外部项目。真实身份 `Switch`／开关、`Rating`／评分，均为 field，meta 声明 flow/grid；不因本地登记即授予宿主执行权限。

## 来源与完整性

完整来源从 `packages/form-designer/src/configs/component-metas/basic/switch.meta.ts`、`rating.meta.ts` 的 `composeFieldProperties` 展开。公共基础6项、布局8项、条件校验候选及组件专有项，按组件过滤后开关19个面板唯一键、评分21个（评分size覆盖公共size）。开关的必填及必填提示在公共候选中明确排除；两类的数据库字段名称均受身份保护。对应Agent开关18条语义、评分20条。

共117条来源记录（开关58、评分59）已处理、0未处理；会话产物 `switch-rating-conversion-audit.json` 保留每项来源、名称／选项、条件、四模式差异、目标和处置；包含不适用的其他组件校验候选、已注释的旧校验候选、隐藏运行时／公式键。公共规则不等于任意继承；Switch使用显式公共子集，Rating覆盖自己的图标大小和必填说明。

证据入口：

- 面板：`sharedProperties.ts`、`gridLayoutPropertyRules.ts`、`PropertyPanel.tsx`、`number-setter.tsx`，均在 `packages/form-designer/src` 对应模块／setter目录。
- PC：`packages/form-renderer/src/fields/SwitchField.tsx`、`SwitchFieldView.tsx`、`RatingField.tsx`、`RatingFieldView.tsx`、`rating-utils.tsx`；公开注册 `packages/form-renderer/src/index.ts`。
- 移动：`packages/mobile-renderer/src/components/switch/`、`rating/` 的Renderer/meta/utils；注册 `components/index.ts`，公共 `index.tsx`、`projection.ts`、`fieldAccess.ts` 和独立 `MobileGridRenderer.tsx`。
- 运行时：`packages/form-schema/src/access.ts`、`default-values.ts`；`packages/form-runtime/src/index.ts`、`validation.ts`；`packages/form-renderer/src/default-values.ts` 和 `FormRenderer.tsx`。
- 宿主：`packages/form-designer/src/modules/left-panel/ai/property-engine-catalog.ts` 的真实目录仍仅原七类，未登记本两类。

## 开关

| 面板标准名／语义 | 存储与默认 | 规则 |
| --- | --- | --- |
| 开关类型 `type` | `button` | 按钮开关 `button`／复选框 `checkbox`。PC两种形态；移动均为开关。clear无定义，reset默认，unset需宿主允许。 |
| 默认开启 `defaultValue` | 直接布尔，默认false | set/copy只接受boolean，clear/reset为false；不使用mode/value、不修改当前值。unset拒绝。 |
| 开启代称 `checkedChildren` | 空串 | PC按钮内、移动编辑旁文案；PC复选框忽略。主表查看为空回退“是”，保留空配置。 |
| 关闭代称 `unCheckedChildren` | 空串 | 大小写精确；查看为空回退“否”。clear/reset空串；不把查看回退写回。 |
| 选择关联表单字段 `relatedField` | 专用映射 | PC Flow已有Switch的set／改绑／clear已恢复；getType.type=Switch，复用[两轮真实目录与原子映射](../properties.md#选择关联表单字段)。新增及copy/reset/unset不开放。 |

保留真实公共标题、自定义标题、描述、显示／编辑／禁止手工编辑、隐藏标题、只读显示、标题布局和组件尺寸。面板不提供必填及必填提示，本地不因宿主误授予而开放。权限 `display` 等仍按 `access` helper；关闭编辑不能被解释为新的禁用属性。PC按钮size仅small变小，其余使用默认控件尺寸；移动不消费size，面板隐藏该项。

PC和移动运行时会兼容字符串／数字布尔值，这是历史业务值读取行为，不扩大Agent布尔配置输入。子表只读按钮隐藏代称；主表查看使用代称文字，子表使用禁用开关。`className/style/__subformCell/disabled/readOnly/readonly` 是运行时注入或内部标记，不授予属性修改。

## 评分

| 面板标准名／语义 | 存储与默认 | 规则 |
| --- | --- | --- |
| 外观显示 `character` | `star` | 星星star、喜欢like、点赞thumbsUp、奖杯trophy、莲花lotus；两端图标各自映射，不接受HTML或任意图标名。 |
| 支持半分 `allowHalf` | false | 运行时夹紧后整数四舍五入，开启后按0.5四舍五入。不会迁移已存默认分数。 |
| 默认分数 `defaultValue` | 有限数0–10，新建模板0；历史缺失需宿主有效来源 | 面板未声明precision，允许小数；set/copy保留原数，clear/reset为0。unset拒绝，禁止公式对象。 |
| 最大分数 `count` | 有限数1–10，默认5 | 面板未声明precision，允许小数；运行时向下取整，夹紧1–10。识别“评分量表、星数、星级数、星级数量、最大星级、星级上限、maxStars、starCount”等说法；不是`max`，不重写默认或当前值。 |
| 图标大小 `size` | `medium` | 小small／中medium／大large，PC16/20/24；覆盖公共尺寸中文名与选项。移动保留但不消费size。 |
| 选择关联表单字段 `relatedField` | 专用映射 | PC Flow已有Rating的set／改绑／clear已恢复，getType.type=Rating；与Switch同源链路，不在配置阶段回填评分。新增及copy/reset/unset不开放。 |

默认分数大于count可以存储：运行时先夹紧、再按allowHalf取整；不凭经验加“默认分数不能超过count”的新规则，也不自动生成迁移动作。三项都是独立保存值，选择子集不依赖另外两项修改。评分0和字符串0在真实共享必填校验中视为未打分；这不改变其他数字字段的0语义。PC查看空值输出`-`，非空禁用Rate；移动编辑／只读仍显示Rate，查看空值`-`。

## 状态、操作与授权

- 缺失、false、0、空串、null分别保留快照。缺失默认开启按真实Renderer回退false且source=default；评分的新建模板为0，但历史缺失默认分数不从模板推断，查询／复制需宿主真实resolvedProperties，缺少时明确拒绝；存在时source=local。存储与运行时取整后的显示值不同，不假造resolvedProperties。
- 普通scalar清空／重置、继承标题unset/reset仍走既有注册规则及本轮宿主操作授权；枚举不把clear解释为任意空值。标题不可清空。
- `defaultValueConfig=undefined/formula` 或 `enableDefaultValue=false` 属隐藏历史兼容状态，会影响序列化或默认值运行时。修改默认值时明确澄清，不能悄悄移除隐藏键来宣称生效；其他无关静态配置不受其连带阻止。
- 隐藏`functionFormula`和公式默认来源可由共享runtime消费，配置本身依赖接口资料，按既有决定暂缓。`readMonitoredFormulaContent` 只处理 Calculate／CustomCalculate；`monitoredFields/monitoredType` 对开关和评分不适用，不新增配置。仅说明不注册任意表达式，历史通用扩展路径不因本文变成全局已部署门禁。
- 新登记两类本地语义不代表真实宿主已接入。测试目录的`test-only-scalar.v1`是测试授权；错误模式默认值／选项handler在clear/reset也会被拒绝。真实catalog/schema/handler、节点策略、revision、before与宿主最终草稿原子复验仍必需。
- 查询和复制检查真实读取策略；只读知识不读节点值。撤销仍走既有历史专用路径，与保存分离。

## 四模式事实

| 模式 | 面板与运行时 | Agent |
| --- | --- | --- |
| PC Flow | 全部适用面板项；PC字段编辑／只读与查看Renderer分别消费 | 规则已登记；有真实授权才能生成属性动作 |
| PC Grid | 两类meta支持；hideTitle/textAlign/labelPosition隐藏，单元格承载标题与布局；不等于Flow布局属性可写 | 全局Grid属性操作仍拒绝 |
| 移动 Flow | 共享面板隐藏size/readOnlyDisplay；开关checkbox适配为Switch；评分同值归一化、独立图标，无PC size | 全局移动属性操作仍拒绝 |
| 移动 Grid | 独立MobileGridRenderer经注册meta和fieldAccess分发；布局由格子承担；不能用Flow投影拒绝Grid推断此入口不存在 | 全局移动Grid属性操作仍拒绝 |

外部旧`docs/agent-rules/pc-to-mobile/components/Rating.md`同时含“Grid不支持”及历史“0不为空”等过期或互相矛盾句子；当前独立Grid入口与共享validation源码为本次事实依据。Switch旧映射同样未涵盖独立Grid入口。本次记录差异，不修改外部文档。

## 验证

`test_switch_rating_conversion.py`覆盖来源名／选项、模型目录、不适用项过滤、公开编译、布尔false／数值0、小数保存、重置清空区别、历史遮蔽、错误handler、查询／复制读取、评分缺失值拒绝及宿主有效来源优先、知识四模式和模拟真实Pipeline。与共享属性／知识回归合跑60项通过，含属性独占组件隔离合跑65项通过；最终集成全量509项全部通过，包含本文件10项专项。
