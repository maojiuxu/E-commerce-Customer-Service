"""
契约的数据模型
客户端与服务端交互时需要双方都遵循的数据模型（对外）

BaseModel:
1、提供很多序列化和反序列化方法
2、在程序运行期间做检验（类型转换、如果转换通过，则可以直接使用，否则报错抛出异常）
"""
from pydantic import BaseModel
from typing import Literal


class CurrentUser(BaseModel):
    user_id: str
    role: Literal["user", "staff", "admin"] = "user"