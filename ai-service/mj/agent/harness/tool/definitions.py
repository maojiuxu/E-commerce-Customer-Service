"""
定义工具
"""
from typing import Annotated

from langchain_core.tools import tool, ToolRuntime

from mj.agent.harness.run.context import RequestContext


@tool
async def get_order(
        order_id: Annotated[str, "用户明确提供或已确认的订单编号，例如 ORDER_001"],
        runtime: ToolRuntime[RequestContext]
) -> str:
    """
    查询当前用户的一条订单的详情
    用户已经明确订单编号，并询问该订单信息或需要核实订单状态时调用
    返回该订单的编号、状态、金额、收货地址、创建时间和商品信息
    :param order_id:
    :param runtime:
    :return:
    """

    # 1、构建客户端

    # 2、清洗

    # 3、构建参数

    # 4、工具执行器执行

