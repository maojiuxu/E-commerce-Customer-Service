import json
import time
from typing import Any, Awaitable, Callable

from pydantic import BaseModel

from mj.agent.harness.run.context import RequestContext


from langchain.tools import ToolRuntime

from mj.app.models.models import AgentToolCall
from mj.infrastructure.db import session_factory


class ToolExecutedResult(BaseModel):
    success: bool
    code: str
    message: str
    data: Any | None = None  # 实际上是 dict[str, Any] | list[dict[str, Any]]


class ToolExecutor:

    async def execute_tool(
            self,
            runtime: ToolRuntime[RequestContext],
            tool_name: str,
            tool_params: dict[str, Any],
            operator: Callable[[], Awaitable[dict[str, Any]]]
    ) -> str:
        """
        作用：
        1、发送请求给电商服务接口
        2、将电商服务返回的结果存储到agent_tool_calls表中
        3、返回工具的 结果给Agent
        :param tool_name:
        :param runtime:
        :param tool_params:
        :param operator:
        :return:
        """
        # 1、发送请求
        start_time = time.perf_counter()
        try:
            raw_response = await operator() # 可能接口超时
            tool_result = ToolExecutedResult.model_validate(raw_response)
        except Exception as exc:
            # 异常转译
            # 1)、Agent运行期间调用某个业务失败，由于转译了，所以Agent不会中断，可以继续执行
            # 2)、不会因为Agent调用某一个工具失败，触发上游重试
            tool_result = ToolExecutedResult(
                success=False,
                code="TOOL_CALL_FAILED",
                message=f"工具调用失败，暂时无法获取到可靠的事实依据，异常原因：{str(exc)}"
            )


        # 2、入库
        await self._save_tool_result(
            trace_id=runtime.context.trace_id,
            tool_call_id=runtime.tool_call_id,
            tool_name=tool_name,
            arguments=tool_params,
            result=tool_result,
            start_time=int(start_time)
        )

        # 3、返回
        return json.dumps(tool_result.model_dump(), ensure_ascii=False)

    async def _save_tool_result(
            self,
            trace_id: str,
            tool_call_id: str,
            tool_name: str,
            arguments: dict[str, Any],
            result: ToolExecutedResult,
            start_time: int
    ):
        async with session_factory() as session:
            agent_tool_call = AgentToolCall(
                trace_id=trace_id,
                tool_call_id=tool_call_id,
                tool_name=tool_name,
                arguments=arguments,
                result=result.model_dump(),
                success=result.success,
                latency_ms=int((time.perf_counter() - start_time) * 1000)
            )
            session.add(agent_tool_call)
            await session.commit()

tool_executor = ToolExecutor()