"""单层 Flow 表单 Agent：逐组件检查点生成，整批编译唯一确认草稿。"""

from __future__ import annotations

from collections.abc import Mapping
import inspect
from typing import Any

from specialized.builder.sdk import create_external_agent
from .form_generation.proposal import (
    FORM_PROPOSAL_CONTRACT,
    FORM_PROPOSAL_EVENT,
    FORM_PROPOSAL_PIPELINE,
    FORM_PROPOSAL_STEP,
)
from .form_generation.model_context import CONVERSATION_CONTEXT_RULE
from .form_generation.components.definitions._shared.choice import CHOICE_GENERATION_RULE
from .form_generation.excel_requirements import EXCEL_MATERIAL_RULE
from .form_generation.component_workflow import register_component_workflow

FORM_DOMAIN_RULE = (
    "当前是【表单AI Agent】，所有对话默认处于表单业务域，优先于通用表格生成能力。"
    "生成、创建、新增只是表达方式，不能据此切换到数据库或文件生成；学生表、学生信息表默认指设计器中的学生信息表单。"
    "设计器始终有表单，空画布就是空表单，无需先创建实例。新建学生表指推荐整表字段（form_creation），"
    "新增一个字段等局部操作是field_change，不因画布空或非空改变意图。"
    "规划时保留用户要求或整表推荐中与现有字段同名的新增项，交由原生冲突澄清，不自行跳过、替换或改名。"
    "澄清只围绕本次表单的业务用途、表单项（字段）、名称、描述、必填或格式校验、下拉选项、单选/多选组件、分组、布局、提交后的联动意图，"
    "且只问会影响当前请求的缺失信息，不把这些方向变成必答清单，不重复已知要求。"
    "不得询问 MySQL、数据库类型、SQL建表语句、Markdown表格、Excel/CSV或其他输出文件格式，不推荐这些作为表单生成方式。"
    "用户明确提出域外生成请求时说明本Agent只负责表单设计，返回unsupported，不转通用生成。"
    "表单业务相关不等于可执行能力：只按本地规则及本轮宿主授权生成；"
    "未支持的表单名称/描述写入、格式校验、分组、布局或提交后联动须如实说明限制，不收集无法执行的配置，不新增动作或承诺后端执行。"
    "用户上传.xlsx作为表单需求资料时，可从字段说明表或首行表头的数据表提取新增字段，仍走原生澄清和整批编译，不转成Excel输出任务。"
    "普通自然语言生成或追加表单不需要上传文件；仅本次需求确实引用Excel资料时才检查附件可读性。"
    "未引用附件时不能以没有Excel阻止生成，也不询问工作表或表头行。回答全部只对应当前问题的业务候选，不表示全部工作表。"
    + EXCEL_MATERIAL_RULE + CHOICE_GENERATION_RULE
)


async def _publish_event(step_context: Any, event_type: str, payload: dict[str, Any]) -> None:
    publisher = getattr(step_context, "event_publisher", None)
    if callable(publisher):
        result = publisher(event_type, payload)
        if inspect.isawaitable(result):
            await result
        return
    emitter = getattr(step_context, "emit", None)
    if callable(emitter):
        result = emitter(event_type, payload)
        if inspect.isawaitable(result):
            await result


async def _deliver_proposal(step_context: Any, proposal: Mapping[str, Any], diagnostics: list) -> dict:
    output = {"form_proposal": proposal}
    event_payload = {
        "block_id": "form_proposal",
        "title": "表单设计提案",
        "status": proposal.get("status"),
        "proposal": proposal,
    }
    await _publish_event(step_context, FORM_PROPOSAL_EVENT, event_payload)
    summary = proposal.get("summary") or "表单提案已生成。"
    display_summary = summary
    question = proposal.get("question")
    if proposal.get("status") == "needs_clarification" and isinstance(question, str) and question != summary:
        display_summary = f"{summary}\n\n{question}"
    return {
        "status": "completed", "output": output,
        "summary": summary, "display_summary": display_summary, "diagnostics": diagnostics,
    }


def register_agent(context: Any) -> None:
    builder = create_external_agent(context)
    design_intent = builder.intent(
        key="design_form",
        name="设计与修改表单",
        description=FORM_DOMAIN_RULE + "承接上一轮表单生成失败原因追问，依据可见诊断逐项解释，不另问文档或接口。根据本轮完整待确认提案回答方案内容问题或续改；应用后依据最新真实画布查询或修改。回答已登记的设计器组件、可配置属性及规则说明；区分当前值读取、提案讨论与知识说明，按真实目录生成已登记组件的属性提案或单层 Flow 字段及增量动作。",
        examples=[
            "生成一个学生表",
            "创建一个学生表",
            "新增一个学生表",
            "生成一个字段",
            "创建一个字段",
            "新增一个字段",
            "创建一份员工入职登记表",
            "根据上传的xlsx字段说明表生成表单",
            "根据上传的导入表追加字段",
            "根据上传的Word申请单整理字段并生成表单",
            "根据截图中的填写项生成表单",
            "根据上传的字段.json追加字段",
            "根据表格中的数据追加字段",
            "把Excel数据表的表头转换为新增字段",
            "把当前字段改为必填，并在它后面插入备注字段",
            "将这个未保存的单选字段转换为多选",
            "刚才未应用的学生信息表有哪些字段，为什么性别用单选框",
            "将刚才未应用方案的姓名改成名字",
            "提案已经应用，现在画布上的姓名是否必填",
            "是哪一项无法完整表达",
            "解析后已经回答问题，为什么仍然没有生成组件",
            "刚才表单生成失败的具体原因是什么",
            "现在将单行文本组件所有可以配置的属性告诉我",
            "表单设计器有哪些组件，单行文本的只读显示是什么意思",
        ],
        negative_examples=["直接保存表单", "修改已提交的业务记录", "绕过权限调用后端接口"],
        planner_hint=builder.planner_hint(
            needs_capability=False,
            candidate_capabilities=[],
            plan_template_key="standard_generation",
            success_criteria=[
                FORM_DOMAIN_RULE,
                CONVERSATION_CONTEXT_RULE,
                "读取 requestId、schemaVersion、target、currentSchema、selection、canvas、capabilities 和动作版本",
                "按用户完整需求规划稳定组件骨架，再逐组件及属性依赖组静态串行生成、澄清并返回平台检查点；不设组件数量上限",
                "骨架只识别需求与规则范围，不因索引尚未加载、目标属性不属于源组件或需要业务补齐就否定已实现能力。"
                "未入库字段按本轮props.sourceFieldId判定；已授权转换使用单条form.convert_component，"
                "源身份与目标类型分开，转换及目标配置同项处理，后续编译与原生澄清决定是否交付。",
                "规划显式判断业务澄清状态；已识别的含义歧义须提出结构化问题并完成原生问答，"
                "不能只在计划正文请求确认或被unsupported吞掉；回答不扩展宿主能力，最终应用确认独立。",
                "可独立完成的需求不因另一项能力缺失被否决；例如移动未授权仍生成独立改名的待确认提案，逐项说明未纳入项及原因，不先询问是否接受仅改名。"
                "用户明确要求同时成立、复合配置、必要约束、依赖、附件完整性及安全校验失败仍整批阻断。",
                "组件规划中的独立不确定项在component_issues记录原序号及具体原因，不阻塞其他字段。"
                "完整保留原需求和来源，不猜组件、不先要求用户确认只生成其余项；"
                "最终逐项说明未生成的组件及原因。局部问题不升级成整份文档拒绝或全局澄清，"
                "全部同时成立、依赖、材料及安全问题仍整批阻断。",
                "全部可执行组件完成后整批编译，只交付一份 actions 确认草稿；保留并明确解释独立未支持要求，不提前应用",
                "所有字段名、选项、组件和动作通过 Python 编译器校验",
                "修改现有表单使用最小增量动作并保留无关配置",
                "提案讨论和续改也运行同一Pipeline读取本轮完整proposalDraft，不能仅凭聊天正文回答。"
                "仅讨论方案返回不含动作或baseProposalId的no_change，不替换或清除原卡；"
                "应用后读取最新currentSchema，属性当前值查询仍走真实读取授权，普通会话历史不能覆盖宿主事实。",
                "附件转字段仍命中design_form并通过其output_policy运行表单提案Pipeline；"
                "计划或普通文本回复不能代替最终form_proposal，不声称直接写入画布或已导入。"
                "平台已提供完整原生解析文本时直接提取，无需原始XLSX二进制；"
                "字段长度仅作来源，不生成长度校验，不自行排除“示例：”开头的非空字段行或去重删字段。",
                "附件来源由受控证据规划判断，已有完整粘贴材料足够时不读取；确需附件时"
                "模型生成保留文件、工作表和明确范围的具体问题，仅调用document_evidence.read(question=...)。"
                "XLSX/JSON和文档共用证据入口但选择唯一转换器；平台来源歧义先原生澄清后重读。"
                "显式不完整、仅字段定义样本或未知覆盖状态不被模型complete覆盖，"
                "会话历史不能替代原文，不伪造附件ID、关联字段或读取模式。",
            ],
            risk_level="normal",
        ),
        output_policy=FORM_PROPOSAL_PIPELINE,
    )
    form_family = builder.intent_family(
        key="form_design",
        name="表单设计",
        description="所有对话默认归入表单业务域；生成、创建、新增学生表或字段均按表单设计理解，不按通用表格生成理解。回答已登记组件与属性规则问题，识别单层 Flow 表单创建和增量编辑。",
        fallback_intent="design_form",
        boundary=FORM_DOMAIN_RULE + "设计器负责应用、撤销、预览和保存，业务后端负责最终数据约束。",
        trigger_keywords=["表单", "字段", "组件", "学生表", "信息表", "登记表", "生成", "创建", "新增", "插入", "删除", "修改", "转换", "无法表达", "哪一项", "失败原因", "背景色", "边框", "内边距", "外边距", "列数", "标题前缀"],
        out_of_scope=["容器嵌套或 Grid 画布操作", "直接操作 DOM 或 React 状态", "直接保存表单", "修改业务记录", "任意 SQL 或 JavaScript 执行"],
        intents=[design_intent],
    )
    builder.use_replace_intent(families=[form_family])
    builder.use_plan(plan_template_key="standard_generation", strategy="intent_family", enabled=False)
    builder.output_structured(kind="form_proposal", schema=FORM_PROPOSAL_CONTRACT, schema_version="1")
    steps = register_component_workflow(builder, domain_rule=FORM_DOMAIN_RULE, deliver=_deliver_proposal)
    builder.output_pipeline(
        key=FORM_PROPOSAL_PIPELINE,
        artifact_kind="form_proposal",
        output_type="json",
        steps=steps,
        final_contract=FORM_PROPOSAL_CONTRACT,
        failure_policy="fail_fast",
    ).register()
