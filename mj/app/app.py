"""
创建和管理FastApi实例对象
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.cors import CORSMiddleware

from mj.app.routers import hello, chat, admin, realtime
from mj.common.settings import get_settings

# 构建FastAPI的实例app
app = FastAPI()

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

