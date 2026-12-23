"""
此文件用来提供主备模型创建
"""
from langchain_deepseek import ChatDeepSeek
from langchain_openai import ChatOpenAI
from typesafe_sdk import AsyncTypeSafeClient

from mj.common.settings import get_settings


def get_main_llm_model_client():
    settings = get_settings()
    return ChatDeepSeek(
        model=settings.llm_model,
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url,
        timeout=settings.llm_timeout_seconds,
        max_retries=settings.llm_max_retries,
        extra_body={"thinking": {"type": "disabled"}} # 关闭DeepSeek的深度思考模式
    )


def get_fallback_llm_model_client():
    settings = get_settings()
    return ChatOpenAI(
        model=settings.llm_fallback_model,
        api_key=settings.llm_fallback_api_key,
        base_url=settings.llm_fallback_base_url,
        timeout=settings.llm_timeout_seconds,
        max_retries=settings.llm_fallback_max_retries
    )


def get_jev_client() -> AsyncTypeSafeClient:
    """获取 TypeSafe Jev 模型客户端实例"""
    settings = get_settings()
    return AsyncTypeSafeClient(
        api_key=settings.typesafe_api_key,
        base_url=settings.typesafe_base_url,
        model=settings.typesafe_model
    )