from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

class Settings(BaseSettings):
    database_url: str = Field("localhost:5432", description="数据库的地址配置信息")
    jwt_secret: str = Field("default-secret", description="JWT加密或者解密使用的密钥")
    jwt_algorithm: str = Field("HS256", description="加解密算法")
    api_host: str = Field("localhost", description="服务访问的IP")
    api_port: int = Field("8000", description="服务访问的端口")
    cors_origins: list[str] = Field(
        [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:5174",
            "http://127.0.0.1:5174"
        ],
        description="允许跨域的源"
    )
    conversation_idle_timeout_minutes: int = Field(30, description="会话的过期时间")
    message_merge_delay_ms: int = Field(800, description="消息防抖时间窗口")

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

@lru_cache
def get_settings() -> Settings:
    return Settings()


