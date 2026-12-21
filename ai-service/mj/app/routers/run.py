from typing import Annotated, Any

from fastapi import Depends, APIRouter

from mj.app.dependencies import require_internal_service, UserInfoRole, AgentExecutorDep
from mj.app.schemas import AgentRunPayload

router = APIRouter(prefix="/internal/v1", tags=["AI Service的Agent运行路由"])

@router.post("/agent/runs")
async def start_run_endpoint(
        payload: AgentRunPayload,
        _: Annotated[None, Depends(require_internal_service)],
        user_info_role: UserInfoRole,
        agent_executor: AgentExecutorDep
) -> dict[str, Any]:
    """
    FastAPI 自动完成反序列
    1. 从请求体中获取json格式字符串
    2. 将json格式字符串转换成指定的数据模型对象
    2.1 字段缺失、字段类型的校验（还可以给我们自动转换）
    :param agent_executor:
    :param user_info_role:
    :param _:
    :param payload:
    :return:
    """
    return await agent_executor.run_execute(payload, user_info_role.access_token)

