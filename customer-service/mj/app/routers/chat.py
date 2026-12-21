from typing import Any

from fastapi import APIRouter, status

from mj.app.dependencies import ChatServiceDep, UserRoleDep
from mj.app.schemas import ChatMessageRequest

router = APIRouter(prefix="/api/v1", tags=["对话聊天、加载历史对话路由"])


# 该接口用来接收并处理前端发来的消息请求
# 主要是接到一条消息，然后
@router.post("/chat/messages", status_code=status.HTTP_204_NO_CONTENT)
async def chat_endpoint(
        chat_service: ChatServiceDep,  #
        user_role_info: UserRoleDep,   # 前端发送的用户的信息
        payload: ChatMessageRequest    # 前端发送过来的数据
):
    # 将数据给到服务处理的地方，而不在接收路由请求的地方处理数据
    await chat_service.process_chat(user_role_info.user_id, payload)

@router.get("/chat/history")
async def get_chat_history_endpoint(
        user_role_info: UserRoleDep,
        chat_service: ChatServiceDep
) -> dict[str, Any]:
    return await chat_service.get_chat_history(user_role_info.user_id)