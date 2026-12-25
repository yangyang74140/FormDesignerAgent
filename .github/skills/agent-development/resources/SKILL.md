# 二开 Agent 开发与发布

## 开发资料

用户描述业务需求时，先调用 `discover_by_need` 查找候选能力与适用边界，再按需调用 `get_capability_detail`、`search_sdk`、`list_doc_sections` 和 `read_doc_sections` 获取依据。分页请求必须继续使用返回的 publication ID 和 cursor；遇到版本不一致时重新从目录首页读取。资料 MCP 没有给出依据时，明确列出缺少的资料，不推断 SDK 方法、接口字段或平台当前状态。

## 生命周期查询

涉及现有员工、版本、ClientApp、服务发布或 operation 状态时，先查询对应管理工具。回答必须区分 Agent 包 revision 与服务 release，不以开发资料代替数据库状态。

## 本地上传

在用户明确指定的二开包根目录运行 `agent_development_package_cli.py package-summary`。把返回的 SHA-256 和大小传给 `prepare_package_upload`。先展示操作、目标摘要和影响，等待宿主 Elicitation 的批准结果。用户取消或宿主不支持 Elicitation 时停止，不以聊天文本代替审批。

审批通过后，告知用户在同一工作区运行 `package-upload --operation-id <id>`。上传后查询 operation 状态；只有状态为成功且返回 revision ID 时，才能继续创建或更新员工。

## 有副作用的操作

每次创建、更新、绑定、建 Key、切换 revision、发布、下架或回滚都必须调用对应写工具并等待该次 Elicitation。先向用户展示对象、版本、CAS 基线和影响，不能将 tool arguments 中的确认字段视为批准。取消、超时、断线或结果未知时只查询原 operation，不盲目重发。

API Key 明文仅从平台登录态的专用复制界面获取。不得要求用户把管理 Token 或 API Key 发到聊天中，不得输出凭证、上传票据或 ZIP 内容。
