from fastapi import APIRouter

from app.dependencies import ChatServiceDep, UserRoleDep

router = APIRouter(prefix="/api/v1", tags=["对话聊天、加载历史对话路由"])

@router.post("/chat/messages")
async def chat_endpoint(
        chat_service: ChatServiceDep,
        user_role_info: UserRoleDep
):
    processed_result = chat_service.process_chat()
    return processed_result