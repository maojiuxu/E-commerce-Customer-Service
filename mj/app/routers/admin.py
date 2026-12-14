"""
@Author   : TX
@Time     : 2026/12/15
@Desc     :
"""
from fastapi import APIRouter

from mj.app.dependencies import StaffRoleDep, AdminServiceDep

router = APIRouter(prefix="/api/v1", tags=["后台管理页面管理员以及客服对应的路由"])

@router.get("/handoffs", description="查询所有用户的有效工单")
async def get_handoffs_endpoint(
        admin_service: AdminServiceDep,
        _: StaffRoleDep
):
    return await admin_service.get_handoffs()

@router.get("/handoffs/{handoff_id}/messages", description="查询工单对应会话下的所有消息")
async def get_handoff_message_endpoint(
        handoff_id: str,
        _: StaffRoleDep,
        admin_service: AdminServiceDep
):
    return await admin_service.get_handoff_messages(handoff_id)

@router.post("handoffs/{handoff_id}/accept", description="接受工单")
async def accept_handoff_endpoint(
        handoff_id: str,
        staff_role: StaffRoleDep,
        admin_service: AdminServiceDep
):
    return await admin_service.accept_handoff(handoff_id, staff_role.user_id)

