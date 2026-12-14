"""
@Author   : TX
@Time     : 2026/12/15
@Desc     :
"""
from sqlalchemy.ext.asyncio import AsyncSession

from mj.app.models.enums import HandoffStatus
from mj.app.models.models import Handoff, Conversation


class AdminService:

    def __init__(self, session: AsyncSession):
        self._session = session

    def create_handoff(self, conversation: Conversation, summary: str):
        handoff = Handoff(
            conversation_id=conversation.id,
            user_id=conversation.user_id,
            summary=summary,
            status=HandoffStatus.WAITING
        )

        self._session.add(handoff)
