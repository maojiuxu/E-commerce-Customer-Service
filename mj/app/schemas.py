"""
契约的数据模型
客户端与服务端交互时需要双方都遵循的数据模型（对外）

BaseModel:
1、提供很多序列化和反序列化方法
2、在程序运行期间做检验（类型转换、如果转换通过，则可以直接使用，否则报错抛出异常）
"""
from pydantic import BaseModel
from typing import Literal, Any


class CurrentUser(BaseModel):
    user_id: str
    role: Literal["user", "staff", "admin"] = "user"



class ChatMessageRequest(BaseModel):
    message_id: str     # 业务去重要用的消息ID，前端发送过来的
    type: str           # 消息的类型： text or object
    content: dict[str, Any]   # 消息的内容 字典（字典的值可以是任意类型，不固定）

class ReplyMessageRequest(BaseModel):
    text: str


