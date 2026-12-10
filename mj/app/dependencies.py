from typing import Annotated

from fastapi import Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas import CurrentUser
from app.services.auth import authorized_user
from app.services.chat import ChatService
from infrastructure.db import get_async_session

AsyncSessionDep = Annotated[AsyncSession, Depends(get_async_session)]

def get_chat_service(session: AsyncSessionDep) -> ChatService:
    return ChatService(session)

ChatServiceDep = Annotated[ChatService, Depends(get_chat_service)]

def required_user_role(authorization: Annotated[str | None, Header()] = None) -> CurrentUser:
    return authorized_user(authorization, "user")

UserRoleDep = Annotated[CurrentUser, Depends(required_user_role)]