"""
@Author   : TX
@Time     : 2026/12/15
@Desc     :
"""
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from mj.app.models.enums import HandoffStatus, ConversationMode, MessageRole
from mj.app.models.models import Handoff, Conversation, Message
from mj.app.schemas import ReplyMessageRequest
from mj.app.services.realtime import RealtimeService
from mj.common.utils import get_uid, get_utcnow


class AdminService:

    def __init__(self, session: AsyncSession):
        self._session = session
        self._realtime_service = RealtimeService(session)

    def create_handoff(self, conversation: Conversation, summary: str):
        handoff = Handoff(
            conversation_id=conversation.id,
            user_id=conversation.user_id,
            summary=summary,
            status=HandoffStatus.WAITING
        )

        self._session.add(handoff)

    async def get_handoffs(self) -> list[Handoff]:
        """
        查询所有用户对话的活跃状态（非RESOLVED）的工单列表，后台管理客服界面的左侧展示
        """
        stmt = select(Handoff).where(
            Handoff.status.in_([HandoffStatus.WAITING, HandoffStatus.ACTIVE])
        ).order_by(Handoff.created_at)

        handoffs = (await self._session.scalars(stmt)).all()

        return handoffs

    async def get_handoff_messages(self, handoff_id: str) -> dict[str, Any]:
        """
        作用：查询工单对应会话下的所有消息：用于点击左侧工单时，右侧展示会话消息
        """
        stmt = (select(Message).join(
            Conversation,
            Message.conversation_id == Conversation.id
        ).where(
            Handoff.id == handoff_id
        )).order_by(Message.created_at)

        messages = (await self._session.scalars(stmt)).all()

        return {
            "messages": messages
        }

    async def accept_handoff(self, handoff_id: str, staff_id: str):
        """
        作用：人工客服接受工单会话
        1、校验工单是否被别的客服接入
        2、状态协同（客服界面和用户界面）
        3、给用户端发送实时事件，让用户端能够看到客服接入的时刻
        """
        # 1、 查询工单、会话对象
        handoff, conversation = await self._get_handoff_and_conversation(handoff_id)

        # 2、 判断是否被别的客服接入
        if handoff.status == HandoffStatus.ACTIVE:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="该工单已经被客服接入过")

        # 3、修改工单状态以及会话模式
        handoff.status = HandoffStatus.ACTIVE
        handoff.staff_id = staff_id
        conversation.mode = ConversationMode.HUMAN

        # 4、保存回复
        self._save_human_reply(conversation, reply_content=f"人工客服{staff_id}已接入")


        # 5、提交（落盘）
        await self._session.commit()

    async def _get_handoff_and_conversation(self, handoff_id: str) -> tuple[Handoff, Conversation]:
        """
        根据工单id查询工单对象以及会话对象
        """

        # 1、工单对象
        handoff = await self._session.scalar(select(Handoff).where( Handoff.id == handoff_id ).with_for_update())

        # 2、会话对象
        conversation = await self._session.scalar(select(Conversation).where(Conversation.id == handoff.conversation_id).with_for_update())

        # 返回
        return handoff, conversation

    def _save_human_reply(self, conversation: Conversation, *, reply_content: str):
        """
        作用：
            保存客服接入工单的指引语句、回复客服回复内容、结束工单的消息到messages表
            保存实时事件realtime_events表
        """

        # 1、创建message消息
        message = Message(
            message_id=get_uid("msg"),
            conversation_id=conversation.id,
            role=MessageRole.HUMAN,
            message_type="text",
            content={"text": reply_content}
        )

        # 添加消息
        self._session.add(message)

        conversation.last_active_at = get_utcnow()

        self._realtime_service.add_event(message, conversation, notify_user=True)

    async def reply_messages(self, handoff_id: str, payload: ReplyMessageRequest):
        """
        作用： 客服回复用户
        这里只需要将数据保存到数据库即可，后面的事情由worker来做
        """
        # 1、查询会话
        _, conversation = await self._get_handoff_and_conversation(handoff_id)

        # 2、保存
        self._save_human_reply(conversation, reply_content=payload.text)

        # 3、提交
        await self._session.commit()

    async def resolve_reply(self, handoff_id: str):
        """
        作用： 客服结束对话
        1、 修改工单状态
        2、 修改会话模式
        3、 保存消息和实时事件（用户、结束语）
        """
        # 1. 查询工单以及会话
        handoff, conversation = await  self._get_handoff_and_conversation(handoff_id)

        # 2. 修改
        # a) 修改工单状态
        handoff.status = HandoffStatus.RESOLVED
        # b) 修改会话模式(切回AI)
        conversation.mode = ConversationMode.AI

        # 3. 保存
        self._save_human_reply(conversation, reply_content="人工客服已结束服务，后续将由 AI 客服继续为您服务")

        # 4. 提交
        await self._session.commit()

    async def get_metrics(self) -> dict[str, Any]:
        """
        作用： 查询四类指标总数
        """

        return {
            "conversations": await self._get_count(Conversation.id),
            "handoffs": await self._get_count(Handoff.id),
            "queued": await  self._get_count(Conversation.id, Conversation.mode == ConversationMode.QUEUED),
            "human": await self._get_count(Conversation.id, Conversation.mode == ConversationMode.HUMAN)
        }

    async def _get_count(self, col: Any, *condition_expr: Any) -> int:
        return await self._session.scalar(select(func.count(col)).where(*condition_expr))

