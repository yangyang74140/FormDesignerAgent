# FormDesignerAgent

## 生成上传压缩包

在仓库根目录执行（需要 Python 3）：

```sh
./package_agent.sh
```

如果 `package_agent.sh` 是单独下载的附件，先在终端进入仓库根目录，再用 `sh "/附件目录/package_agent.sh"` 运行。脚本会从仓库根目录找到 Python 入口和插件源码。

脚本调用 `package_agent.py`，首次运行全量回归测试；源码、测试／fixtures、规范、根目录脚本与资料、doc 文件及 Python 环境均未变化时，复用上次成功测试结果。缓存按文件内容计算，新增、删除或修改都会失效，损坏缓存会自动重测。缓存位于 `.cache/form-agent-package/`，不进入上传包；首次或输入变化后的全量测试仍需原有耗时。

每次使用标准 DEFLATE 重新生成并校验实际 ZIP 的 CRC、UTF-8、Python 语法和相对导入。本地按 1 MiB（1,048,576 字节）上传请求预算预留 32 KiB 的 multipart 封装空间，归档必须小于 992 KiB（1,015,808 字节）。Python 标准库压缩后若超出预算，脚本使用 PATH 中的 7-Zip 命令 `7zz` 进行多轮 DEFLATE，并逐项校验内容不变；缺少 `7zz` 或仍超限时打包失败，保留已有产物。该预算防止 ZIP 本身通过、完整上传请求却超过网关大小限制；不是平台页面所示 50 MB 文件上限，也不代表已核验部署网关配置。按 `specialized-agent-package/manifest.yaml` 中的版本输出根目录下的 `specialized-agent-package-<版本>.zip`。成功后原子替换同版本压缩包；测试、校验失败或运行期间输入变化时保留已有产物。脚本显示测试及压缩校验的分段耗时。也可直接运行 `python3 -B package_agent.py`。

若输出 `FAILED (failures=...)` 后退出，说明打包前的回归测试失败，ZIP 尚未生成；先处理日志中的 `FAIL`／`ERROR`。更新真实能力基线后应同步文档示例的 `profileRef` 与固定引用测试；行为规则变更也须同步测试数据和预期，不能通过跳过测试生成上传包。

强制重新运行全量测试，或指定输出文件：

```sh
./package_agent.sh --retest
./package_agent.sh --output /tmp/form-agent.zip
```

脚本支持从其他工作目录通过完整路径调用，默认产物始终写入仓库根目录；`--output` 的相对路径按调用时工作目录解析。

## 逐组件生成流程

当前实现（1.4.0）使用四个固定Pipeline阶段：规划骨架、按真实需求逐项处理、整批校验、唯一最终交付。处理阶段仍是静态串行，不动态注册步骤；它在一个 handler 内按冻结顺序逐个完成真实组件和属性依赖组，不生成预留空槽，也不因组件数量固定上限截断需求。每个真实工作单元完成后保存内部检查点，只有真实业务缺口才等待；恢复复用已完成片段，不重跑已完成模型。组件越多只意味着实际工作更多，不会因为195个槽位不存在而报错。最终 actions、宿主复验、原子应用及独立保存保持原约定；支持范围与验收边界见[包说明](./specialized-agent-package/README.md#140-静态按需串行工作队列当前实现)。1.3.x 的1124／195槽位说明仅保留作历史记录。

## 项目资料

AI 协作请先阅读 [AGENTS.md](./AGENTS.md)，其中说明根目录文件用途、文档权威范围、只读第三方资料及当前已确认的设计约束。

组件转换按[转换规范](./component-conversion.md)执行；暂不能通过 Agent 配置的组件属性、依赖接口而暂缓的配置及后续补齐进展统一记录在[组件属性待办](./component-property-backlog.md)。该清单从已知缺口持续补充，不是全部设计器属性或运行时能力白名单。

表单设计专属 Agent 的能力、宿主输入和单一动作输出契约见 [包说明](./specialized-agent-package/README.md)，动作、公共属性和组件族规则见 [包内业务规范](./specialized-agent-package/specs/README.md)。最终 output 为 `{form_proposal: proposal}`；修改提案使用顶层 `mode/actionVersion/actions`，确认展示仅保留注册组件 `kind/title`。ai-chat 编辑并选择同一份 actions 草稿，提交 `{proposal: 最终提案}`，宿主复验后原子应用，保存另行处理。新建仅使用 `form_agent_proposal.v1` / `1.0` / `replace_empty_form` / `shared.form-create-confirm`；已有表单的字段、属性及混合变更仅使用 `form_change_proposal.v1` / `form_change_actions.v1` / `append` / `shared.form-change-confirm`。必需能力缺失明确拒绝，不回退旧卡片或版本。查询和撤销保留专用展示语义；属性规则/联动暂无新协议，明确拒绝。

宿主输入使用 `form_context.v2`：一个 `profileRef` 引用包内真实设计器四模式静态能力，不再逐轮传组件／属性操作／处理器及协议目录；可附仅收窄的动态 restrictions。每轮必须携 `snapshotScope=full` 和完整最新画布（含未保存修改）、节点策略及 revision，不以历史会话替代。Agent先分析需求，再按范围读取本地规则，独立完整快照编译。执行定义和能力profile从真实设计器稳定导出，通过 `python3 -B sync_component_contracts.py <导出JSON>` 校验、同步，`--check` 可验证重放一致；完整合同和两个导出命令见[包说明](./specialized-agent-package/README.md#静态能力本地化与按需规则2026-12-04)。

**Agent 实现、指定本地宿主接入与线上部署分别验收。** 各次本地接入及其实际验证范围见[三端协议说明](./doc/ai-chat-property-edit-integration.md)，不能用旧“宿主未修改”或本地测试fixture推断当前目录，也不能把源码接入当作已部署。不提供旧格式兼容、双格式解析或迁移。
