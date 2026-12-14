"""
有状态的组件，用类
无状态的组件，用方法
"""
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mj.app.models.enums import ConversationMode, TurnStatus
from mj.app.models.models import Message, Conversation, ConversationTurn
from mj.app.schemas import ChatMessageRequest
from mj.app.services.realtime import RealtimeService
from mj.common.settings import get_settings
from mj.common.utils import get_utcnow


class ChatService:

    def __init__(self, session: AsyncSession, ):
        self._session = session
        self._settings = get_settings()
        self.realtime_service = RealtimeService(session)


    async def get_chat_history(self, user_id: str) -> dict[str, Any]:
        """
        作用： 返回全量的历史消息，并且恢复会话的模式
        {
            "conversation_id": 当前用户活跃的会话ID,
            "conversation_mode": str 当前用户活跃会话的模式（恢复当前的会话模式）
            "messages": []  当前用户所有会话下的消息  （返回全量历史消息）
        }
        :param user_id:
        :return:
        """
        # 1、查询当前用户的全量历史消息（有效会话下的消息、关闭会话下的消息）
        stmt = select(Message).join(Conversation, Message.conversation_id == Conversation.id).where(
            Conversation.user_id == user_id
        ).order_by(Message.id)

        # 2、执行sql语句
        messages = (await self._session.scalars(stmt)).all()

        # 3、获取当前用户的活跃会话
        current_conversation = await self._get_create_conversation(user_id)

        # 4、提交事务
        await self._session.commit()

        # 5、返回数据
        return {
            "conversation_id": current_conversation.id,
            "conversation_mode": current_conversation.mode,
            "content": [
                {
                    "conversation_id": message.conversation_id,
                    "role": message.role,
                    "content": message.content
                }
                for message in messages
            ]
        }

    async def process_chat(self, user_id: str, payload: ChatMessageRequest):
        """
        处理对话聊天逻辑  查库操作
        :param user_id:
        :param payload:
        :return:
        """
        # 1、消息去重：主要是根据前端传递过来的数据，判断数据库中是否已经存在该数据
        # 1.1、根据message_id查询数据库，如果数据库当中已经有了，则直接返回
        # 定义sql语句
        stmt = select(Message).where(Message.message_id == payload.message_id)

        # 执行sql语句
        message = await self._session.scalar(stmt)

        # 如果数据库中已经存在该条消息，则直接退出
        if message:
            return


        # 2、判断当前消息的有效会话，如果当前消息的会话正常，则继续，如果当前消息的会话已经过期或者还没有会话则创建一个新的会话
        conversation = await self._get_create_conversation(user_id)

        # 3、存储当前的用户消息
        # 构建Message数据模型实例对象
        message = Message(
            message_id=payload.message_id,
            conversation_id=conversation.id,
            role="USER",
            message_type=payload.type,
            content=payload.content
        )

        self._session.add(message)
        # 当前会话有效时间更新
        conversation.last_active_at = get_utcnow()

        # 4、判断该消息的类型，从而确定该消息给谁（AI或者人工（包含等待人工处理））处理
        if conversation.mode == ConversationMode.AI:
            # a) 像轮次表中插入轮次状态是初始COLLECTING轮次的记录
            await self._create_turn(conversation)
        else:
            # QUEUED/HUMAN
            # b) 交给人工客服 （像realtime_events插入一条事件）
            self.realtime_service.add_event(message, conversation, notify_staff=True)

        # 5、落盘，消息分流后最终的统一的数据库提交（数据库事务的提交：即数据库存库落盘）
        await self._session.commit()

    async def _get_create_conversation(self, user_id) -> Conversation:
        # 创建sql查询
        stmt = select(Conversation).where(
            Conversation.user_id == user_id,
            Conversation.mode != ConversationMode.CLOSED
        )

        # 执行sql
        conversation = await self._session.scalar(stmt)

        # 如果会话不存在则创建会话
        if conversation:
            timeout = timedelta(minutes=self._settings.conversation_idle_timeout_minutes)
            # 判断当前会话的模式是否为过期的AI模式
            if get_utcnow() - conversation.last_active_at >= timeout and conversation.mode == ConversationMode.AI:
                conversation.mode = ConversationMode.CLOSED
            # 会话模式不是AI或者是AI（而是QUEUED或者HUMAN）模式但是当前仍然没有过期，有效，所以可以直接返回数据
            else:
                return conversation
        # 创建一个新的有效会话
        conversation = Conversation(user_id=user_id)
        return conversation

    async def _create_turn(self, conversation: Conversation) -> ConversationTurn:
        """
        作用：创建会话伦次（复用或者创建）
        :param conversation:
        :return:
        """

        # 1、查询初始状态的轮次
        stmt = select(ConversationTurn).where(
            ConversationTurn.conversation_id == conversation.id,
            ConversationTurn.status == TurnStatus.COLLECTING
        )

        turn = await self._session.scalar(stmt)

        # 2、不存在初始化状态的伦次时，则创建：
        if turn is None:
            turn = ConversationTurn(
                conversation_id=conversation.id,
                status=TurnStatus.COLLECTING,
                collect_until=get_utcnow() + timedelta(
                    milliseconds=self._settings.message_merge_delay_ms
                )
            )
            self._session.add(turn)

        return turn




