# FormDesignerAgent

## 生成上传压缩包

在仓库根目录执行（需要 Python 3）：

```sh
./package_agent.sh
```

脚本调用现有的 `package_agent.py`，先运行回归测试，再校验源码和 ZIP 内容，按 `specialized-agent-package/manifest.yaml` 中的版本生成根目录下的 `specialized-agent-package-<版本>.zip`。成功后会替换同版本压缩包；测试或校验失败时保留已有产物。也可直接运行 `python3 -B package_agent.py`。

脚本支持从其他工作目录通过完整路径调用，产物始终写入仓库根目录。

## 项目资料

AI 协作请先阅读 [AGENTS.md](./AGENTS.md)，其中说明根目录文件用途、文档权威范围、只读第三方资料及当前已确认的设计约束。

组件转换按[转换规范](./component-conversion.md)执行；暂不能通过 Agent 配置的组件属性、依赖接口而暂缓的配置及后续补齐进展统一记录在[组件属性待办](./component-property-backlog.md)。该清单从已知缺口持续补充，不是全部设计器属性或运行时能力白名单。

表单设计专属 Agent 的能力、宿主输入和单一动作输出契约见 [包说明](./specialized-agent-package/README.md)，动作、公共属性和组件族规则见 [包内业务规范](./specialized-agent-package/specs/README.md)。最终 output 为 `{form_proposal: proposal}`；修改提案使用顶层 `mode/actionVersion/actions`，确认展示仅保留注册组件 `kind/title`。ai-chat 编辑并选择同一份 actions 草稿，提交 `{proposal: 最终提案}`，宿主复验后原子应用，保存另行处理。新建仅使用 `form_agent_proposal.v1` / `1.0` / `replace_empty_form` / `shared.form-create-confirm`；已有表单的字段、属性及混合变更仅使用 `form_change_proposal.v1` / `form_change_actions.v1` / `append` / `shared.form-change-confirm`。必需能力缺失明确拒绝，不回退旧卡片或版本。查询和撤销保留专用展示语义；属性规则/联动暂无新协议，明确拒绝。

宿主输入使用 `form_context.v2`：一个 `profileRef` 引用包内真实设计器四模式静态能力，不再逐轮传组件／属性操作／处理器及协议目录；可附仅收窄的动态 restrictions。每轮必须携 `snapshotScope=full` 和完整最新画布（含未保存修改）、节点策略及 revision，不以历史会话替代。Agent先分析需求，再按范围读取本地规则，独立完整快照编译。执行定义和能力profile从真实设计器稳定导出，通过 `python3 -B sync_component_contracts.py <导出JSON>` 校验、同步，`--check` 可验证重放一致；完整合同和两个导出命令见[包说明](./specialized-agent-package/README.md#静态能力本地化与按需规则2026-12-04)。

**Agent 实现、指定本地宿主接入与线上部署分别验收。** 各次本地接入及其实际验证范围见[三端协议说明](./doc/ai-chat-property-edit-integration.md)，不能用旧“宿主未修改”或本地测试fixture推断当前目录，也不能把源码接入当作已部署。不提供旧格式兼容、双格式解析或迁移。
