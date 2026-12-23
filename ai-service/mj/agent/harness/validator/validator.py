from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mj.agent.harness.tool.catalog import TOOL_CATALOG, ToolCategory
from mj.agent.harness.validator.action import validate_page
from mj.agent.harness.validator.answer import validate_answer
from mj.agent.harness.validator.errors import AgentValidatedError
from mj.agent.harness.validator.jev import check_output
from mj.agent.llm.output import AgentOutput, ReplyType
from mj.app.models.models import AgentToolCall

BUSINESS_FAILURE_MESSAGE = "暂时无法查询到可靠的订单、商品、物流或售后信息，请您稍后重试，或直接发送“转人工”由人工客服为您处理。"

class Validator:
    """
    业务校验
    """

    def __init__(self, session: AsyncSession):
        self._session = session

    async def validate(
            self,
            agent_out: AgentOutput,
            trace_id: str,
            skill_code: str | None
    ) -> dict[str, Any]:
        """
        校验对象： AgentOutput结构化对象
        校验依据： 实时依据（AgentToolCall）：Agent调用工具的信息
        校验位置： AgentExecutor执行器调用完agent之后
        校验结果： 不通过，则抛出自定义异常，外层通过捕获自定义异常，进行纠错（错误信息反哺给LLM）重试；通过，可信的输出（customer-service）字典对象上游使用
        :param agent_out:
        :param trace_id:
        :param skill_code:
        :return:
        """
        # 1、根据trace_id查询工具记录（找实时依据）
        agent_traces = list((await self._session.scalars(select(AgentToolCall).where(AgentToolCall.trace_id == trace_id).order_by(AgentToolCall.created_at))).all())

        # 2、 获取回复类型
        reply_type = agent_out.reply_type

        # 3、回复类型分流校验
        # 3.1、 直接回复类型
        if reply_type == ReplyType.ANSWER:
            # 狠狠校验
            # 1) 校验skill_tools闭环
            if skill_code is not None and not agent_traces:
                raise AgentValidatedError(
                    f"已加载技能{skill_code}，但没有调用工具查询获取回复结果，请调用工具查询"
                )

            # 寒暄回复、带了skill且调用工具
            # 2) 过滤业务工具
            bs_tool_calls = [tool_call for tool_call in agent_traces
                             if TOOL_CATALOG.get_tool_category(tool_call.tool_name) == ToolCategory.BUSINESS]

            # 3) 排除搜索工具，搜索工具不会进行校验（直接放行） ---- 只有搜索工具
            if agent_traces and not bs_tool_calls:
                return build_result(ReplyType.ANSWER, agent_out.text)

            # 4) 获取所有调用成功的业务工具（success有False，业务没有数据，留下来）
            success_bs_tool_calls = [bs_tool_call for bs_tool_call in bs_tool_calls if
                                     bs_tool_call.result['code'] != "TOOL_CALL_FAILED"]

            # 5) 业务工具调用失败，自己动手触发拒绝
            if bs_tool_calls and not success_bs_tool_calls:
                return build_result(ReplyType.DECLINE, BUSINESS_FAILURE_MESSAGE)

            # 6) 有调用成功的业务工具，校验事实，进行读写校验
            validate_answer(agent_out.text, success_bs_tool_calls)
            # 读校验(使用jev模型) 语义校验
            await check_output(agent_out.text, success_bs_tool_calls)
            # 写校验(使用LLM回复的page_action)
            page_action: dict[str, Any] = validate_page(agent_out.page_action, success_bs_tool_calls)

            # 7) 返回
            return build_result(ReplyType.ANSWER, agent_out.text, page_action=page_action)

        # 3.2、 转人工请求回复类型
        if reply_type == ReplyType.REQUEST_HANDOFF:
            if agent_out.summary is None:
                raise AgentValidatedError("请求转人工必须提供 handoff_summary")
            return build_result(ReplyType.REQUEST_HANDOFF, agent_out.text, summary=agent_out.summary)

        # 3.3、 意图澄清回复类型
        if reply_type == ReplyType.CLARIFY:
            # 无需校验 只需要构建澄清选项
            choices = _build_choices(agent_traces)
            return build_result(ReplyType.CLARIFY, agent_out.text, choices=choices)

        # 3.4、 拒绝回复类型
        return build_result(ReplyType.DECLINE, text=agent_out.text)


def _build_choices(agent_traces: list[AgentToolCall]) -> list[dict[str, Any]] | None:
    """
    构建意图澄清的选项列表（只对订单）
    读：没有明确的操作目标： 如： 我想查询订单
    写：没有明确的操作目标   如： 我想取消订单
    :param agent_trace:
    :return:
    """
    for tool_call in agent_traces:
        if tool_call.tool_name == "list_orders" and tool_call.success is True:
            return [
                {
                    "object_type":"order",
                    "object_id": order["id"],
                    "label": f"{order['id']} · {'、'.join(item['product_name'] for item in order['items'])}",
                    "description": f"￥{order['total_amount']} · {order['status_label']}"
                }
                for order in tool_call.result['data'][:3]
            ]

    return None

def build_result(
        reply_type: ReplyType,
        text: str,
        *,
        summary: str | None = None,
        choices: list[dict[str, Any]] | None = None,
        page_action: dict[str, Any] | None = None
) -> dict[str, Any]:
    """
    统一四种回复类型的数据结构
    :param reply_type:
    :param text:
    :param summary:
    :param choices:
    :param page_action:
    :return:
    """
    return {
        "reply_type": reply_type,
        "text": text,
        "summary": summary,
        "choices": choices,
        "page_action": page_action
    }




