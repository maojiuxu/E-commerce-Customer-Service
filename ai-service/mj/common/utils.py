import uuid
from datetime import datetime, UTC


def get_uid(prefix: str) -> str:
    """
    职责： 生成随机数
    :param prefix:
    :return:
    """
    return f"{prefix}_{uuid.uuid4().hex}"


def get_utcnow() -> datetime:
    """
    职责：生成当前日期时间对象
    :return:
    """
    return datetime.now(tz=UTC)
