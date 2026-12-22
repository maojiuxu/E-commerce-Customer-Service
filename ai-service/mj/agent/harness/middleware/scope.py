from typing import Callable, Awaitable

from langchain.agents.middleware import AgentMiddleware, ModelRequest, ModelResponse
from langchain.agents.middleware.types import ResponseT

from mj.agent.harness.rule.skill import SKILL_CATALOG
from mj.agent.harness.run.context import RequestContext, AgentRunState
from mj.agent.llm.output import AgentOutput

class SkillScopeMiddleware(AgentMiddleware[AgentRunState, RequestContext]):
    async def awrap_model_call(
            self,
            request: ModelRequest[RequestContext],
            handler: Callable[
                [ModelRequest[RequestContext]], Awaitable[ModelResponse[ResponseT]]
            ]
    ) -> ModelResponse[AgentOutput]:
        """
        包装风格：环绕增强
        调用时机：每一次Agent调用LLM的时候都会自动进入到该方法
        :param request:   ModelRequest：LangChain框架封装调用LLM的请求对象
        :param handler:   函数对象（链式调用剩下中间件或者直接调用LLM）黄绕增强的分水岭
        :return:
        """

        # 1、从AgentState中获取skill_code
        skill_code = request.state.get('skill_code')
        allow_tool_name = ["load_skill"]
        if skill_code is not None:

            # a) 非第一次调用LLM，即领域码不确定，把该领域下的工具放入
            skill_definition = SKILL_CATALOG.get_skill_definition(skill_code)
            allow_tool_name.extend(skill_definition.tools)


        # 2、获取领域下的工具对象列表
        allow_tool = [tool for tool in request.tools if tool.name in allow_tool_name]


        # 3、将领域下的工具列表给LLM看
        return await handler(request.override(tools=allow_tool,model_settings={"paraller_tool_calls":False})) # Agent调用LLM放行