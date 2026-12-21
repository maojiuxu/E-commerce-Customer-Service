from langchain.agents import create_agent
from langchain.agents.middleware import ModelFallbackMiddleware

from mj.agent.harness.run.context import RequestContext
from mj.agent.llm.adapter import get_main_llm_model_client, get_fallback_llm_model_client


def create_ai_agent():
    """
    agent 入口函数：在此处创建agent智能体
    :return:
    """

    return create_agent(
        model=get_main_llm_model_client(), # 拿到主模型
        tools=[],
        name="智能客服智能体",
        middleware=[
            ModelFallbackMiddleware(get_fallback_llm_model_client()) # 使用中间件来创建备用模型
        ],
        context_schema=RequestContext
    )