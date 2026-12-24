"""
有状态的组件，用类
无状态的组件，用方法
"""
from datetime import timedelta
from typing import Any

from sqlalchemy import select,func
from sqlalchemy.ext.asyncio import AsyncSession

from mj.app.models.enums import ConversationMode, TurnStatus, MessageRole
from mj.app.models.models import Message, Conversation, ConversationTurn
from mj.app.schemas import ChatMessageRequest
from mj.app.services.admin import AdminService
from mj.app.services.realtime import RealtimeService
from mj.common.settings import get_settings
from mj.common.utils import get_utcnow, get_uid


class ChatService:

    def __init__(self, session: AsyncSession, ):
        self._session = session
        self._settings = get_settings()
        self.realtime_service = RealtimeService(session)
        self.admin_service = AdminService(session)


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
            "messages": [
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
        ).with_for_update()

        # 执行sql
        conversation = await self._session.scalar(stmt)

        # 如果会话不存在则创建会话
        if conversation:
            # timeout = timedelta(minutes=self._settings.conversation_idle_timeout_minutes)
            # # 判断当前会话的模式是否为过期的AI模式
            # if get_utcnow() - conversation.last_active_at >= timeout and conversation.mode == ConversationMode.AI:
            #     conversation.mode = ConversationMode.CLOSED
            # # 会话模式不是AI或者是AI（而是QUEUED或者HUMAN）模式但是当前仍然没有过期，有效，所以可以直接返回数据
            # else:
            #     return conversation
            # ---------------
            timeout = timedelta(minutes=self._settings.conversation_idle_timeout_minutes)
            # 2.1) 会话模式AI 且当前会话已经过期了
            if conversation.mode == ConversationMode.AI and get_utcnow() - conversation.last_active_at >= timeout:
                # a) 将该会话修改为关闭模式
                conversation.mode = ConversationMode.CLOSED
            # 2.2) 会话模式不是AI （而是QUEUED或者HUMAN）或者是AI 模式但是当前仍然没有过期，有效
            else:
                return conversation
        # 创建一个新的有效会话
        conversation = Conversation(id=get_uid("conv"), user_id=user_id, mode=ConversationMode.AI)

        # 3. 加入
        self._session.add(conversation)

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

    async def claim_turn_build_payload(self)->tuple[ConversationTurn,dict[str,Any],str] | None:
        """
        职责：领取轮次,并且构建二阶段的载荷数据
        :return: 1、 领取到的轮次，2.构建二阶段调用ai-service需要的载荷数据 3. 返回user_id
        """


        # 1、 领取轮次
        stmt = select(ConversationTurn).where(
            ConversationTurn.status == TurnStatus.COLLECTING,
            ConversationTurn.collect_until <= get_utcnow()
        ).order_by(ConversationTurn.created_at)

        # 1.1、 执行sql
        claimed_turn = await self._session.scalar(stmt)

        if claimed_turn is None:
            return None

        # 查询会话
        conversation = await self._session.scalar(
            select(Conversation).where(
                Conversation.id == claimed_turn.conversation_id
            ).with_for_update()
        )

        # 2、 修改轮次的信息（轮次状态修改为Running）
        claimed_turn.status = TurnStatus.RUNNING
        claimed_turn.attempts += 1
        claimed_turn.snapshot_message_id = await self._get_latest_user_message_id(str(conversation.id))  # 作用1：为当前轮次固定消息充当边界条件 作用2：充当插话校验的条件

        # 3、 固定轮次的消息和历史消息（载荷数据）
        payload = await self._build_request_payload(claimed_turn, str(conversation.id))

        # 4、 提交
        await self._session.commit()

        # 5、 返回
        return claimed_turn, payload, str(conversation.user_id)

    async def _get_latest_user_message_id(self, conversation_id: str) -> int:
        """
        作用： 返回当前轮次对应会话下最新用户角色的消息ID
        """
        stmt = select(func.max(Message.id)).where(
            Message.conversation_id == conversation_id,
            Message.role == MessageRole.USER
        )

        return await self._session.scalar(stmt)

    async def _build_request_payload(self, claimed_turn: ConversationTurn, conversation_id: str) -> dict[str,Any]:
        """
        作用：构建用于发送给AI的数据，共三部分：
        {
            "conversation_id": conversation_id,
             "current_messages":[],
             "history_messages":[]
        }
        """
        # 1、构建当前轮次的消息
        # -定义当前轮消息上限的SQL语句
        # 此处查询的是非用户的最新消息消息（可能是AI、或者staff，代表上一次的轮次结束，所以是可以直接将SUPERSEDED状态的消息包含在内的）
        stmt = select(func.max(Message.id)).where(
            Message.conversation_id == conversation_id,
            Message.role != MessageRole.USER,
            Message.id < claimed_turn.snapshot_message_id
        )

        # -执行当前轮次上限SQL
        no_user_latest_message_id = await self._session.scalar(stmt) or 0

        # -定义当前轮次消息的SQL语句
        current_turn_messages_stmt = select(Message).where(
            Message.conversation_id == conversation_id,
            Message.id > no_user_latest_message_id,
            Message.id <= claimed_turn.snapshot_message_id
        ).order_by(Message.id)

        # -执行当前轮次消息的SQL语句
        current_turn_messages = (await self._session.scalars(current_turn_messages_stmt)).all()

        # 2、构建辅助当前任务推理的历史对话消息
        # -查询历史消息的SQL语句
        history_messages_stmt = select(Message).where(
            Message.conversation_id == conversation_id,
            Message.id < current_turn_messages[0].id
        ).order_by(Message.id.desc()).limit(30) # 取最近的三十条消息（包含所有类型的消息：AI、Staff、Human）

        # -执行历史消息的SQL语句
        history_messages = reversed((await self._session.scalars(history_messages_stmt)).all())

        # 返回整理后的载荷数据
        return {
            "conversation_id": conversation_id,
            "current_messages": [
                {
                    "type": current_turn_message.message_type,
                    "content": current_turn_message.content
                }
                for current_turn_message in current_turn_messages
            ],
            "history_messages": [
                {
                    "type": history_message.message_type,
                    "role": history_message.role,
                    "content": history_message.content
                }
                for history_message in history_messages
            ]
        }

    async def finish_turn(self,
                          claimed_turn: ConversationTurn,
                          ai_result: dict[str,Any] | None,
                          error: Exception | None):
        """
        结算轮次
        判断用户是否插话
        判断是否需要重试、转人工兜底、正常落库
        """
        # 查询会话
        conversation = await self._session.scalar(
            select(Conversation).where(
                Conversation.id == claimed_turn.conversation_id
            ).with_for_update()
        )

        # 2、 校验插话
        if claimed_turn.snapshot_message_id != await self._get_latest_user_message_id(claimed_turn.conversation_id):
            # a) 修改轮次状态为已作废
            claimed_turn.status = TurnStatus.SUPERSEDED

            # b) 提交
            await self._session.commit()

            # c) 退出
            return

        # 3、判断是否出现异常
        if error is not None:
            if claimed_turn.attempts >= get_settings().ai_worker_max_attempts:
                # a) 修改轮次状态为失败
                claimed_turn.status = TurnStatus.FAILED
                # 转人工兜底
                # a) 初始化工单表记录
                self.admin_service.create_handoff(conversation, summary="AI 服务多次调用异常，系统自动降级转接人工客服")

                # b) 修改会话的模式
                conversation.mode = ConversationMode.QUEUED

                # c) 保存消息&&实时事件
                self._save_ai_reply({"text": "当前智能助手正忙，已自动为您转接人工客服处理，请稍候"}, conversation)
            else:
                # 继续重试
                # a) 退状态
                claimed_turn.status = TurnStatus.COLLECTING

                # b) 顺延轮次重试时间
                claimed_turn.collect_until = get_utcnow() + timedelta(seconds=get_settings().ai_worker_retry_delay_seconds)

            # 提交
            await self._session.commit()

            # 退出
            return

        # 4、正常落库
        # a) 修改轮次状态为已完成
        claimed_turn.status = TurnStatus.COMPLETED
        # 4.1 从ai_result获取回复类型（AI返回的为固定格式）
        reply_type = ai_result['reply_type']

        # 4.2 回复类型是转人工
        if reply_type == "REQUEST_HANDOFF":
            # a) 初始化工单表记录
            self.admin_service.create_handoff(conversation, summary=ai_result['summary'])

            # b) 修改会话的模式
            conversation.mode = ConversationMode.QUEUED

        # 4.3 回复类型不管是转人工还是非转人工
        self._save_ai_reply(ai_result, conversation)

        await self._session.commit()

    def _save_ai_reply(self,
                       ai_result: dict[str, Any],
                       conversation: Conversation):
        """
        职责： 分别像消息表以及事实事件表中插入记录
        1. 如果不是转接人工，只需要推送给用户端即可，让用户端可以看到AI 推理后结果
        2. 如果是转接人工，即需要通知用后端（让用户端看到转接提示），还需要通知客服端（让客服的前端 调用刷新工单列表的接口，让客服能够看到哪个用户创建了哪个工单）
        """
        # a) 保存ai_result到messages表
        message = Message(
            message_id=get_uid("msg"),
            conversation_id=conversation.id,
            role=MessageRole.AI,
            message_type="text",
            content=ai_result
        )

        self._session.add(message)

        # b) 更新会话的时间
        conversation.last_active_at = get_utcnow()

        # c) 保存实时推送事件到realtime_events
        self.realtime_service.add_event(message,
                                        conversation,
                                        notify_user=True,
                                        notify_staff=conversation.mode == ConversationMode.QUEUED)
