from enum import StrEnum


class MessageRole(StrEnum):
    """
    消息角色枚举值（3个）
    """
    USER = "USER"
    AI = "AI"
    HUMAN = "HUMAN"

class ConversationMode(StrEnum):
    """
    会话模式枚举值（4）
    """

    AI = "AI"
    QUEUED = "QUEUED"
    HUMAN = "HUMAN"
    CLOSED = "CLOSED"

class TurnStatus(StrEnum):
    """
    会话状态的枚举值
    """
    COLLECTING = "COLLECTING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    SUPERSEDED = "SUPERSEDED"
    FAILED = "FAILED"

class HandoffStatus(StrEnum):
    WAITING = "WAITING"
    ACTIVE = "ACTIVE"
    RESOLVED = "RESOLVED"