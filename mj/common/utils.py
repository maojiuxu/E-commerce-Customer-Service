"""
该文件用来定义工具方法
"""
import uuid
from datetime import datetime, UTC


def get_uid(prefix: str) -> str:
    """
    作用：生成uuid随机数
    :param prefix: 前缀
    :return: 生成后加上前缀最终的结果
    """
    # uuid.uuid4(): 生成一个随机 UUID（版本 4），比如：550e8400-e29b-41d4-a716-446655440000
    # .hex: 将 UUID 转换为 32 位十六进制字符串，不包含连字符 -，比如：550e8400e29b41d4a716446655440000
    return f"{prefix}_{uuid.uuid4().hex}"


def get_utcnow() -> datetime:
    """
    获取当前的日期时间对象
    :return:
    """
    return datetime.now(tz=UTC)