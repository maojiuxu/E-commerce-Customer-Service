"""
@Author   : TX
@Time     : 2026/12/22
@Desc     :
"""
from enum import StrEnum

from pydantic import BaseModel, Field

from mj.agent.harness.rule.action import ActionCode, ACTION_CATALOG

class ReplyType(StrEnum):
    ANSWER = "ANSWER"
    CLARIFY = "CLARIFY"
    DECLINE = "DECLINE"
    REQUEST_HANDOFF = "REQUEST_HANDOFF"

class PageAction(BaseModel):
    """
    定义 Agent 建议用户前往页面完成的操作
    """
    action_code: ActionCode = Field(description="对应用户办理诉求的可用页面动作编码")
    resource_id: str = Field(description="目标订单编号，须与查询返回的订单编号一致")

class AgentOutput(BaseModel):
    reply_type: ReplyType = Field(
        description=(
            "本轮客服回复的业务类型，按以下规则选择："
            "ANSWER：已获取可靠依据（含工具正常返回暂无记录），能够直接回答用户问题，或进行日常礼貌寒暄；"
            "CLARIFY：缺少继续查询或办理所需的关键信息，需先向用户确认或补充；"
            "DECLINE：非电商问题、超出服务职责，或工具调用失败无法获取可靠依据；"
            "REQUEST_HANDOFF：用户明确要求转人工，或遇到复杂投诉、交易争议需人工介入（不得仅因查不到记录就转人工）"
        )
    )
    text: str = Field(description="面向用户的完整礼貌回复正文")
    summary: str | None = Field(
        default=None,
        description="仅当 reply_type 为 REQUEST_HANDOFF 时必须提供，简要概括用户诉求供人工客服接手；其他类型必须为 null"
    )
    page_action: PageAction = Field(
        default=None,
        description=(
            "仅在 reply_type 为 ANSWER、用户明确办理可用页面动作且订单状态满足条件时提供；"
            "纯查询及其他情况一律为 null。可用页面动作及允许的订单状态如下：\n"
            f"{ACTION_CATALOG.get_action_index()}"
        )
    )

