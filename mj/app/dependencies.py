from typing import Annotated

from fastapi import Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from mj.app.schemas import CurrentUser
from mj.app.services.admin import AdminService
from mj.app.services.auth import authorized_user
from mj.app.services.chat import ChatService
from mj.infrastructure.db import get_async_session

AsyncSessionDep = Annotated[AsyncSession, Depends(get_async_session)]

def required_staff_role(authorization: Annotated[str | None, Header()] = None) -> CurrentUser:
    return authorized_user(authorization, "staff")


StaffRoleDep = Annotated[CurrentUser, Depends(required_staff_role)]


def required_admin_role(authorization: Annotated[str | None, Header()] = None) -> CurrentUser:
    return authorized_user(authorization, "admin")


AdminRoleDep = Annotated[CurrentUser, Depends(required_admin_role)]

def get_admin_service(session: AsyncSessionDep) -> AdminService:
    return AdminService(session)

AdminServiceDep = Annotated[AdminService, Depends(get_admin_service)]

def get_chat_service(session: AsyncSessionDep) -> ChatService:
    return ChatService(session)

ChatServiceDep = Annotated[ChatService, Depends(get_chat_service)]

def required_user_role(authorization: Annotated[str | None, Header()] = None) -> CurrentUser:
    return authorized_user(authorization, "user")

UserRoleDep = Annotated[CurrentUser, Depends(required_user_role)]