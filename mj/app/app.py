"""
创建和管理FastApi实例对象
"""

from fastapi import FastAPI

from app.routers import hello

# 构建FastAPI的实例app
app = FastAPI()


# 将hello文件中的路由挂载到FastAPI实例上
app.include_router(hello.router)

