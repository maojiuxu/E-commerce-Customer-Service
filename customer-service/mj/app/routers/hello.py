from fastapi import APIRouter
from sqlalchemy import text

from mj.infrastructure.db import session_factory

router = APIRouter(tags=["测试使用hello代码"])

@router.get("/hello")
async def get_hello():
    return "hello mj"

@router.get("/get_bd")
async def get_db():
    async with session_factory() as session:
        result = session.execute(text("select 1"))
        print(result)
