"""
@Author   : TX
@Time     : 2026/12/15
@Desc     :
1、负责专门接收ws协议的请求
2、该请求，只有前端的用户端、和管理员端的客服会调用(管理员角色是不会调用)
3、请求发送时机很早，在各自角色的页面一加载的时候，触发
"""
import asyncio, logging
from typing import Any

from fastapi import APIRouter, WebSocket, status

from mj.app.services.auth import decode_access_token
from mj.infrastructure.redis_client import redis_client

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["实时事件路由，充当Redis的订阅者"])

@router.websocket("/realtime")
async def realtime_endpoint(ws: WebSocket):
    """
    1. 建立通道的连接  websocket.accpet()
    """
    # 1. 和客户端建立好通道连接
    await ws.accept()

    try:
        # 2. 从通道中获取用户信息(user/staff)：{"type":"","token":"jwt的值"}
        user_info: dict[str, Any] = await ws.receive_json()

        # 3. 获取令牌
        access_token = user_info['token']

        current_user = decode_access_token(access_token)
    except Exception as exc:
        logger.exception(f"获取用户信息失败,原因%s", str(exc))
        # 关闭通道
        await ws.close(code=status.WS_1008_POLICY_VIOLATION, reason="获取用户信息失败")
        # 退出
        return

    # 4. 确定用户通道：用户id(用户角色：user_001 user_002 客服角色：staff)
    target_channel = current_user.user_id if current_user.role == "user" else "staff"

    print(f"目标通道:{target_channel}")

    # 5. 给通道推送在线的数据(控制图标)
    await ws.send_json({"event_type": "connected"})

    # 6. 注册通道 订阅通道
    async  with redis_client.pubsub() as pubsub:

        # a) 注册通道
        await pubsub.subscribe(target_channel)

        # b) 订阅通道的数据
        async def forward_event():
            """
            职责： 负责将redis通道的数据转发到ws通道
            """
            async for message in pubsub.listen():

                if message['type'] == "message":
                    # c) 只留业务数据
                    data = message['data']
                    print(f"消息内容:{data}")
                    # d) 推送给前端
                    await ws.send_text(data)

        async def disconnected():
            """
             只想感知前端是否关闭了通道，并不是从通道中获取数据
            """
            while True:
                await ws.receive_text()

        # 并发启动两个协程任务，并且返回两个协程任务对象列表
        tasks = [asyncio.create_task(forward_event()),
                 asyncio.create_task(disconnected())]

        # 监视两个协程任务（只要发现任意一个协程任务做完或者出现了异常）
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)

        for pd in pending:  # 支持多个传入的携程任务
            pd.cancel()  # 取消： 只是发送了一个要取消这个协程任务的信号 CancelError

        # for d in done:
        #     d.exception() #  手动将出异常的协程任务对象的异常手动提取出来
        await asyncio.gather(*tasks, return_exceptions=True)

# 监视器 ： task1 task2 (谁死了，谁活着)
# 获取到的活着任务，手动关闭（同生共死）


