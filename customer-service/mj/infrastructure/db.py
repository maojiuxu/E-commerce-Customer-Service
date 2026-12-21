"""
该文件主要用来获取session来供接口使用
"""
from typing import AsyncGenerator
import logging


from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from mj.app.models.models import Base
from mj.common.event_loop import run_async
from mj.common.settings import get_settings


logging.basicConfig(level=logging.INFO)

logger = logging.getLogger(__name__)

# 1、创建异步引擎（管理数据库连接以及数据库方言）
engine = create_async_engine(url=get_settings().database_url, echo=False)

# 2、创建异步session工厂
session_factory = async_sessionmaker(engine, expire_on_commit=False)

# 3、从session工厂中获取session
async def get_async_session() -> AsyncGenerator[AsyncSession]:
    async with session_factory() as session:
        try:
            yield session # 此处的session用于执行业务逻辑
        except Exception as exc:
            logger.error(f"业务放出现了异常原因:{exc}")
            await session.rollback()




#  4. 初始化表创建

async def init_db():
    async with  engine.begin() as con:
        await con.run_sync(Base.metadata.drop_all)
        await con.run_sync(Base.metadata.create_all)
        logger.info("customer-service服务表结构初始化成功")


if __name__ == '__main__':
    run_async(init_db())