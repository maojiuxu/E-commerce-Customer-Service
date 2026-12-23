import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from mj.agent.agent import create_ai_agent
from mj.app.routers import run, admin

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def lifespan(my_app: FastAPI):
    logger.info("开始准备初始化Agent")
    my_app.state.agent = create_ai_agent()

    yield # 处理路由请求


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(run.router)
app.include_router(admin.router)
