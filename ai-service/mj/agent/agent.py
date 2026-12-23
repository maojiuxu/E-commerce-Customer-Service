from langchain.agents import create_agent
from langchain.agents.middleware import ModelFallbackMiddleware

from mj.agent.harness.middleware.scope import SkillScopeMiddleware
from mj.agent.harness.run.context import RequestContext, AgentRunState
from mj.agent.harness.tool.catalog import TOOL_CATALOG
from mj.agent.llm.adapter import get_main_llm_model_client, get_fallback_llm_model_client
from mj.agent.llm.output import AgentOutput
from mj.agent.llm.prompt import get_system_prompt


def create_ai_agent():
    """
    agent 入口函数：在此处创建agent智能体
    :return:
    """

    return create_agent(
        model=get_main_llm_model_client(), # 拿到主模型
        tools=TOOL_CATALOG.get_agent_tools(),
        system_prompt=get_system_prompt(),
        name="智能客服智能体",
        middleware=[
            SkillScopeMiddleware(),
            ModelFallbackMiddleware(get_fallback_llm_model_client()) # 使用中间件来创建备用模型
        ],
        context_schema=RequestContext,
        state_schema=AgentRunState,
        response_format=AgentOutput   # 客户端ChatDeepSeek
    )