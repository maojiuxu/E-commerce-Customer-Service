from typing import Any, Literal

from pydantic import BaseModel


class AgentRunPayload(BaseModel):
    conversation_id: str
    current_messages: list[dict[str, Any]]
    history_messages: list[dict[str, Any]]


class CurrentUser(BaseModel):
    user_id: str
    role: Literal["user", "admin"]
    access_token: str
