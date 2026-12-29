# 国家地区、进度条与幻灯片

2026-12-02 更新：三类已纳入受控创建，静态键见[创建矩阵](./README.md#2026-12-02-受控创建矩阵)。下文十种／七槽位／未接入为此前转换时点，最新实际验证见[批量接入记录](../../../doc/ai-chat-property-edit-integration.md#2026-12-02-批量组件双授权接入)。本地行政区默认及已有图集编辑不属接口暂缓；新文件来源、公式仍暂缓。PowerPoint创建间隔仅隐藏静态预置，不自动切换轮播模式。地区新增不猜业务编码，幻灯片未配素材时保留空态。

2026-12-01 按只读设计器 `10a34790c2ea09e7b54e8f7eb1f82280b20c1a6b` 的当前干净源码转换。三类只登记属性与知识说明，不扩展十种基础字段、七槽位字段 IR、动作或确认协议。已有节点属性操作仍仅 PC Flow，真实宿主 `createPropertyDefinitions()` 的七类目录尚不包含这三类；本地规则、测试授权不表示宿主已接入。

## 来源与组织

| Schema 身份／标准中文名 | 来源 meta | 本地定义 | 规则数 |
| --- | --- | --- | --- |
| AreaCascader／国家地区 | `packages/form-designer/src/configs/component-metas/basic/area-cascader.meta.ts` | `definitions/AreaCascader.py` | 25 |
| CustomProgress／进度条 | `packages/form-designer/src/configs/component-metas/advanced/custom-progress.meta.ts` | `definitions/CustomProgress.py` | 18 |
| PowerPoint／幻灯片 | `packages/form-designer/src/configs/component-metas/advanced/power-point.meta.ts` | `definitions/PowerPoint.py` | 15 |

国家地区、进度条使用真实 `composeFieldProperties` 的15条公共语义；幻灯片只复用标题、自定义标题、文字、显示、隐藏标题五条，不继承描述、必填、编辑、禁止手工编辑、尺寸或关联字段。数据库字段名称仍为受保护身份，不加入可写规则。无面板中文名的隐藏键以原键说明，不伪造面板标签。组件识别使用标准中文名；内部语义／公共别名按既有注册表归一化。

来源全集的机器记录在本次会话 `files/region-progress-presentation-source-inventory.json`，包括公共组合、条件双setter、模板、运行时隐藏键、排除依据、四种模式和真实宿主缺口；不以本地注册表反推来源全集。

## 国家地区 AreaCascader

- 清除按钮 `allowClear` 默认 true、显示搜索 `showSearch` 默认 true、是否显示国家 `showCountry` 默认 false。
- 开启单选为 inverseValue：开启提交 `multiple=false`，关闭提交 true；模板多选，缺键按 `singleSelect=true` 历史兜底，否则多选，不独立写历史键。
- 类型选择 `areaLevel`：省或州/市/区/街道、 省或州/市/区、省或州/市、省或州，依次对应 `province_city_district_street`、`province_city_district`、`province_city`、`province`。
- 隐藏 `placeholder` 由 PC/移动 Renderer 消费，默认及空串回退“请选择地区”；可配置普通文字。PC 的 `hasClear` 历史布尔覆盖 `allowClear` 时，矛盾配置明确澄清，不宣称清除按钮设置已生效。移动 `multipleContentDisplay` 只登记知识，PC Flow 写入拒绝。
- 默认值是末级字符串 ID，单选为标量，多选为唯一 ID 数组且一项归一为标量，空为 null。不能提交级联路径、国家根、数字、任意树或猜测 ID。必须是最终层级下可达叶子；不将父节点静默展开为后代。上限1000项为 Agent 有界批次限制。
- 静态行政区来源是 `packages/form-renderer/src/shared/assets/area/{province,area,county,street}.json`，共47,458条。街道仅按需本地 `import()`，不属于配置接口暂缓。定义文件按原顺序将 ID、父 ID、名称分列无损压缩；回归测试将实际目录还原为逐行记录，核对原始摘要及子节点顺序。不依赖外部绝对路径或运行时下载。源数据52条街道父节点缺失、6条自环共58条不可从根到达，明确拒绝，不补造行政路径。
- 专用 `area-cascader-default.v1` 原子维护 `defaultValue` 和 `defaultValueLabelSnapshot`。set/copy 载荷仍仅为新 ID 值；`before.value` 是仅含实际存在的这两个存储键的对象，保留每键存在性与旧标签。派生标签为 `{value,label,path}`，path 不含国家根，showCountry 时 label 带“中国 / ”。clear/reset 写 null 与 []；unset 拒绝。宿主需使用相同语义快照及有界 DEFAULT_SCHEMA，不可复用 CascaderSelect 路径、平面选项或标量处理器。
- 默认值依赖本批 multiple/showCountry/areaLevel，顺序不影响最终校验。已有非空默认值时，改模式、国家显示或层级前先单独清空，避免任一确认勾选子集留下不兼容 ID 或旧标签。静态默认模式被历史公式／禁用默认设置覆盖时明确拒绝。
- 复制读取真实来源及权限，将 ID 按目标最终模式／层级复验并重建目标标签，不复制任意来源快照；查询分离 stored 对象与 resolvedValue ID。缺失默认配置返回 stored.exists=false、默认有效值 null。
- 选择关联表单字段本轮恢复PC Flow已有AreaCascader的set／改绑／clear，getType.type=AreaCascader，见[公共关联规则](../properties.md#选择关联表单字段)；新增及copy/reset/unset仍拒绝。共享隐藏functionFormula继续暂缓。defaultValueLabelSnapshot、singleSelect、hasClear、dataSource、options/customOption/dataOrigin、readOnly/readonly、value、Grid注入键及 style 不能独立写入。

## 进度条 CustomProgress

真实面板专有项只有函数公式、选择关联表单字段；后者本轮恢复PC Flow已有CustomProgress的set／改绑／clear，getType.type=CustomProgress，使用公共两轮真实目录及原子映射，不在配置阶段取首值回填。新增及copy/reset/unset不开放；函数公式仍暂缓，拒绝手填ID、公式或JSON绕过。公共标题、描述、必填／提示、权限和布局沿用已核验规则。

隐藏模板 `defaultValue=0` 及共享 runtime 收集可作为静态有限数字配置，知识以原键说明“无独立面板setter”。clear/reset 恢复0，unset不支持；不构造模式对象、不改业务运行时值。真实 Renderer 使用 `Number(value)||0` 后夹紧0–100，移动拖动提交整数；存储配置仍保留有限数值（含小数和超出显示范围值），Agent 不擅自改写为夹紧数。0视为已填；历史缺失defaultValue不据模板或显示0推断当前默认来源，查询／复制需宿主resolvedProperties。没有可配 min/max；历史 min/max 不消费，不能开放为范围配置。

`defaultValueConfig=formula/undefined`、`enableDefaultValue=false` 或现有 functionFormula 会覆盖静态默认进度时明确澄清，不能宣称静态配置已生效。监控字段只适用于 Calculate/CustomCalculate，不给进度条新增监控属性。当前共享 runtime 在注入 formulaExecutor 时可以处理 functionFormula；旧移动文档“没有公式执行链”不能替代当前源码事实，亦不授权 Agent 公式配置。

## 幻灯片 PowerPoint

| 面板标准名 | 语义与默认 | 操作边界 |
| --- | --- | --- |
| 图片来源 | imageSource=local；system 系统素材库、local 本地素材库 | set/reset切换setter及空态，保留图集，不执行选择或上传 |
| 图片添加(最多上传20张)／图片添加(最多选择20张) | images=[]，按来源条件切换label | 本地已有图可保留、排序、改名、删除；系统已有图仅删除并保留顺序及名称；最多20张 |
| 切换动画 | transitionEffect=fade | 淡入淡出fade、左右滑动slideHorizontal、上下滑动slideVertical、方块cube3d、3d流flow3d、3d旋转rotate3d、多图展示multi |
| 轮播设置 | autoplayMode=none | 不轮播none、3s=`3`、5s=`5`、7s=`7`、自定义custom；枚举值为字符串 |
| 自定义轮播间隔 | customInterval=2秒 | 有限数字≥1，小数合法；只在最终custom模式配置；依赖本批轮播设置；reset恢复2，clear拒绝 |
| 图片懒加载 | lazyLoad=false | 布尔 set/clear/reset；不改变图集或上传设置 |

新本地图片经 `uploadFile()`，系统图片经 `SystemLibrary` 查询及选择，按接口依赖约定暂缓。不能手填新 URL/素材 ID/文件对象或跨节点复制图集。`images` 仅接受 `[{url,name?}]` 选择本节点真实已有唯一 URL；保留原图全部未知元数据，本地空名称按既有名称／文件名回退。clear/reset写[]，不删远程文件；unset拒绝，防止删除后回退运行时 value。缺失实际 props.images 时不从 value 猜来源；历史缺身份／重复 URL 仅允许整体清空。

图集需要 `power-point-images.v1` 和有界 IMAGE_SCHEMA，复验最终来源、数量、真实原图身份与系统删除限制。图集动作依赖同批 imageSource/uploadQuantityLimit；来源切换和图集编辑相对顺序不放宽最终候选规则。隐藏 `uploadQuantityLimit` 默认20，为系统setter本地消费的有限正数，slice向零取整；本地setter固定20，Renderer总上限20。减少限制使既有图片超限时澄清，不静默截断；可同批明确保留列表。隐藏 singleImageUpload、displayMode=stretch 不被本组件 setter/Renderer 消费，只登记知识并拒绝写入。

PC／移动组件内部标题直接读 label，自定义标题配置保留面板语义但不能宣称已替换内部标题；Grid标题格另走公共路径。辅助组件没有默认值、必填、编辑、关联字段面板；共享隐藏 functionFormula 只登记暂缓知识，全部写入拒绝，不新增监控配置。

## 四种模式事实与接入差异

| 模式 | 面板 | 当前真实运行时 | Agent 操作 |
| --- | --- | --- | --- |
| PC Flow | 三类按各自meta公共／专有组合；条件setter存在 | 国家地区TsAreaCascader；进度Slider/Progress；幻灯片七种效果、组件内标题 | 规则已实现；仍需本轮真实目录、节点权限、schema、handler |
| PC Grid | 国家地区／进度隐藏hideTitle/textAlign/labelPosition，幻灯片隐藏hideTitle | 通用Grid单元格及标题拆分，原组件Renderer复用 | 全部拒绝；不靠删除门禁开放Grid写入 |
| 移动 Flow | size/readOnlyDisplay全局隐藏；关联字段有白名单，公式禁用；幻灯片保留静态项 | 国家地区底部Popup及远程地区控件；进度Slider/ProgressBar；幻灯片Swiper/fade/multi，3D回退fade | 全部属性操作拒绝；运行时接口不阻止PC静态配置 |
| 移动独立 Grid | 继承Grid删减，地区布局项另隐藏 | `MobileGridRenderer.tsx`的MobileField分发复用三类meta/Renderer、独立标题格与cellStyle；旧两份组件规则所述Grid不支持已过时 | 全部拒绝；独立Renderer存在不扩大当前Agent范围 |

共享 runtime 已收集显式默认值、权限和必填，公式／关联仍按执行资料与专用入口判断；进度0非空，幻灯片不采集输入。Mobile/Grid事实来自当前源码静态核验，本轮未执行外部测试或浏览器验收。当前宿主没有三组件属性目录、默认地区／幻灯片专用handler及确认卡名称接入，本轮未修改外部项目或打包部署。

当前通用 `form.set_formula/form.upsert_linkage` 未获真实宿主授权，已整体撤下注册及组件专属扩展声明；未知动作明确未支持。组件自身的公式／远程配置拒绝仍保留，不能借身份别名或其他动作绕过暂缓。

验证入口：`PYTHONPATH=specialized-agent-package/tests python3 -B -m unittest test_region_progress_presentation_conversion -q`。覆盖完整来源标签、静态目录摘要／可达性、公开编译、模型目录及模拟Pipeline、全部暂缓操作、before与无突变、复制／查询、条件／依赖／最终候选、权限、身份保护和四模式拒绝。真实自然语言模型和宿主编辑后应用仍须外部接入验证。
