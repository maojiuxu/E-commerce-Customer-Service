"""
创建和管理FastApi实例对象
"""
import asyncio

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.cors import CORSMiddleware

from mj.app.routers import hello, chat, admin, realtime
from mj.common.settings import get_settings
from mj.workers.ai import AIWorker
from mj.workers.realtime import RealtimeWorker


async def lifespan(_: FastAPI):
    # yield之前: web应用启动之后
    # print("资源初始化当作")

    # 启动两个Worker
    asyncio.create_task(AIWorker().start()) # 正常启动
    asyncio.create_task(RealtimeWorker().start()) # 报错：target_channel = event.target

    yield # 必须要，让fastapi处理路由请求

    # print("资源释放动作")  # yield之后: web应用关闭之前执行

# 构建FastAPI的实例app
app = FastAPI(lifespan=lifespan)

# origins = [
#     "http://localhost.tiangolo.com",
#     "https://localhost.tiangolo.com",
#     "http://localhost",
#     "http://localhost:8080",
# ]

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


# 注册hello路由      将hello文件中的路由挂载到FastAPI实例上
app.include_router(hello.router)


# 注册chat路由      将chat文档中的router路由挂载到FastAPI实例上
app.include_router(chat.router)

app.include_router(admin.router)

app.include_router(realtime.router)

