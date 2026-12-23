import json
from dataclasses import dataclass
from typing import Any, NotRequired

from langchain.agents import AgentState
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage

from mj.agent.harness.rule.skill import SKILL_CATALOG, SkillCode
from mj.app.schemas import AgentRunPayload
from mj.common.settings import get_settings


@dataclass(slots=True, frozen=True)
class RequestContext:
    access_token: str
    trace_id: str

class AgentRunState(AgentState):
    skill_code: NotRequired[str]

def build_message_context(payload: AgentRunPayload, skill_code: SkillCode) -> list[BaseMessage]:
    """
    职责: 根据用户的载荷消息内容，标准为LangChain的消息对象列表
    :param payload:
    :return:
    """

    final_messages: list[BaseMessage] = []

    # 1、获取领域码对应的指导
    if skill_code is not None:
        skill_definition = SKILL_CATALOG.get_skill_definition(skill_code)
        skill_guidance = "\n".join(
            f"{index}. {guidance}" for index, guidance in enumerate(skill_definition.guidance, start=1)
        )
        final_messages.append(
            SystemMessage(content=f"已加载技能 {skill_code}，请遵循以下指引：\n{skill_guidance}")
        )

    # 1. 当前轮对应的历史消息
    history_messages: list[dict[str, Any]] = _build_history_messages(payload.history_messages)

    final_messages.extend([
        HumanMessage(content=_format_message(history_message))
        if history_message['role'] == "USER"
        else
        AIMessage(content=_format_message(history_message))
        for history_message in history_messages
    ])

    # 2. 当前轮次的消息
    message_content = _build_turn_messages(payload.current_messages)
    final_messages.append(HumanMessage(content=message_content))

    # 3. 返回
    return final_messages

def _build_history_messages(history_messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    职责：裁剪历史消息
    三级策略裁剪：
    一级：根据条数
    二级：消息内容字符数
    三级：根据消息角色(历史消息的开始第一条一定要是用户角色消息)
    :param history_messages:
    :return:
    """
    settings = get_settings()
    # 1. 根据条数裁剪,留最近的30条
    candidate_history = history_messages[-settings.history_message_limit:]

    # 2. 根据消息内容的长度裁剪，(最大允许消息内容的长度【字符数】12000)
    total_usage = 0
    messages: list[dict[str, Any]] = []
    for history_message in reversed(candidate_history):
        # a) 计算每一条消息内容的长度
        message_content = _format_message(history_message)
        message_content_len = len(message_content)

        # b) 超过容量阈值
        if message_content_len + total_usage > settings.history_character_budget:
            break

        # c) 没有超过容量阈值
        messages.append(history_message)
        total_usage += message_content_len

    messages.reverse()
    # 3. 根据消息角色裁剪(生成器对象)
    user_message_index = next((index for index, message in enumerate(messages) if message['role'] == "USER"), None)

    # 4. 返回历史消息
    return messages[user_message_index:] if user_message_index is not None else messages


def _format_message(message: dict[str, Any]) -> str:
    """
    职责：获取每一条消息的内容
    :param history_message:
    :return:
    """

    # 1. 获取消息的类型
    message_type = message['type']

    # 2. 判断消息类型
    # 2.1 消息类型是文本
    if message_type == "text":
        return message['content'].get('text')

    # 2.2 消息类型是对象(用户角色的消息)
    return "该消息内容是一个对象:\n" + json.dumps(message['content'], ensure_ascii=False)

def _build_turn_messages(current_messages: list[dict[str, Any]]) -> str:
    """
    职责：构建当前轮次的消息内容
    当前轮次消息可能是1条 or 多条
    xxxx
    yyyy

    "1. xxxx
     2. yyyy
    "
    :param current_messages:
    :return:
    """

    message_contents = [_format_message(message) for message in current_messages]

    if len(message_contents) == 1:
        return message_contents[0]

    item = "\n".join(f"{index}. {content}" for index, content in enumerate(message_contents, start=1))

    return "当前轮次包含多条消息，请您作为一个整体理解:\n" + item

