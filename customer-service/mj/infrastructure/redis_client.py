"""
@Author   : TX
@Time     : 2026/12/15
@Desc     :
"""
import redis.asyncio as redis

from mj.common.settings import get_settings

settings = get_settings()

redis_client = redis.Redis(
    host=settings.redis_host,
    port=settings.redis_port,
    decode_responses=True
)