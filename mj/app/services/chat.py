"""
有状态的组件，用类
无状态的组件，用方法
"""
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession


class ChatService:

    def __init__(self, session: AsyncSession):
        self._session = session

    def process_chat(self) -> dict[str, Any]:
        """
        处理对话聊天逻辑  查库操作
        :return:
        """
        pass




