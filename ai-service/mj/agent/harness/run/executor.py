import logging
import time
from typing import Any

from fastapi import HTTPException, status
from langchain_core.callbacks import UsageMetadataCallbackHandler
from langchain_core.messages import BaseMessage, AIMessage, HumanMessage
from sqlalchemy.ext.asyncio import AsyncSession

from mj.agent.harness.run.context import RequestContext, build_message_context
from mj.agent.harness.validator.errors import AgentValidatedError
from mj.agent.harness.validator.jev import check_input
from mj.agent.harness.validator.validator import Validator, build_result
from mj.agent.llm.output import ReplyType
from mj.app.models.enums import AgentTraceStatus
from mj.app.models.models import AgentTrace
from mj.app.schemas import AgentRunPayload
from mj.common.settings import get_settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)





class AgentExecutor:
    def __init__(self, session: AsyncSession, agent: Any):
        self._session = session
        self._agent = agent
        self._validator = Validator(session)
        self._settings = get_settings()

    async def run_execute(self,
                          payload: AgentRunPayload,
                          access_token: str
                          ) -> dict[str, Any]:
        """
        1、session的I/O操作
        2、计算（agent）
        :param payload:
        :param access_token:
        :return:
        """

        # I/O（初始化agent运行轨迹记录）
        # 1、构建AgentTrace记录
        agent_trace=AgentTrace(
            conversation_id=payload.conversation_id,
            status=AgentTraceStatus.RUNNING,
            model_name=self._settings.llm_model,
            prompt_version=self._settings.prompt_version
        )

        # 1.2、添加
        self._session.add(agent_trace)

        # 1.3、提交(为了我们后续监控可以提前看到Agent是否成功)
        await self._session.commit()

        # 2、计算（推理）
        start_time = time.perf_counter()
        try:
            ai_result: dict[str, Any] = await self._execute_agent(payload, access_token, agent_trace)
        except Exception as exc:
            # 2.2、推理失败，则完善记录并提交保存：
            logger.exception("Agent运行失败,原因:%s", exc)

            agent_trace.status = AgentTraceStatus.FAILED
            agent_trace.result = {"text": f"Agent运行失败，异常原因:{str(exc)}"}
            agent_trace.latency_ms = int((time.perf_counter() - start_time) * 1000)

            await self._session.commit()
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="智能体服务出现异常")

        # 2.3、 推理成功同样需要修改状态并保存
        agent_trace.status = AgentTraceStatus.COMPLETED
        agent_trace.result = ai_result
        agent_trace.latency_ms = int((time.perf_counter() - start_time) * 1000)

        # 同样提交保存
        await self._session.commit()

        # 3、返回推理结果
        return ai_result

    async def _execute_agent(self, payload, access_token, agent_trace) -> dict[str, Any]:
        """
        真正负责执行agent，完成推理
        :param payload:
        :param access_token:
        :param agent_trace:
        :return:
        """
        usage_cb = UsageMetadataCallbackHandler()

        try:
            need_handoff, skill_code, jev_input_tokens, jev_output_tokens = await check_input(payload.current_messages)
            if need_handoff:
                return build_result(
                    ReplyType.REQUEST_HANDOFF,
                    text="已收到您的诉求，正在为您转接人工客服优先处理，请稍候。",
                    summary="用户要求转接人工客服或情绪较为焦急，请人工客服优先介入处理。"
                )

            # 1、构建上下文
            # 1.1、构建消息上下文
            standard_messages: list[BaseMessage] = build_message_context(payload, skill_code)
            # 1.2、构建请求上下文
            context = RequestContext(access_token=access_token, trace_id=agent_trace.id)

            # 2、核心推理逻辑（调用LLM\调用工具，跑循环）
            skill_code = None
            for attempt in range(self._settings.agent_max_attempts):
                # 2.1、推理开始
                state_result: dict[str, Any] = await self._agent.ainvoke(
                    {"messages": standard_messages, "skill_code": skill_code},
                    context=context,
                    config={"callbacks": [usage_cb]}
                )

                # 3、更新Agent使用模型的真实名字
                _update_model_name(agent_trace, state_result['messages'])

                try:
                    return await self._validator.validate(
                        agent_out=state_result['structured_response'],
                        trace_id=agent_trace.id,
                        skill_code=state_result.get('skill_code')
                    )
                except AgentValidatedError as exc:
                    # 纠错重试
                    if attempt == self._settings.agent_max_attempts - 1:
                        raise exc
                    # a) 技能延续(不传，需要重新调用load_skill,多一次llm调用)
                    skill_code = state_result.get("skill_code")
                    # b) 消息延续(上一次状态中的消息以及错误原因对应消息)，让LLM纠错重试
                    standard_messages = [
                        *state_result['messages'],
                        HumanMessage(content=f"上一次回复未通过校验：{exc}，请修正后重新回复。")
                    ]

        finally:
            # 4、计算token用量以及更新
            input_tokens, output_tokens = _summary__tokens(usage_cb)
            agent_trace.input_tokens = input_tokens
            agent_trace.output_tokens = output_tokens



def _summary__tokens(usage_cb: UsageMetadataCallbackHandler) -> tuple[int, int]:
    all_model_usage = list(usage_cb.usage_metadata.values())

    input_tokens = sum(usage_dict.get('input_tokens', 0) for usage_dict in all_model_usage)
    output_tokens = sum(usage_dict.get('output_tokens', 0) for usage_dict in all_model_usage)

    return input_tokens, output_tokens

def _update_model_name(agent_trace: AgentTrace, messages:list[dict[str, Any]]):
    for message in reversed(messages):
        if isinstance(message, AIMessage):
            agent_trace.model_name = message.response_metadata.get('model_name') or agent_trace.model_name
            break
