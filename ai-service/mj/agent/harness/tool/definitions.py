"""
定义工具
"""
from typing import Annotated

from langchain_core.tools import tool, ToolRuntime

from mj.agent.harness.run.context import RequestContext
from mj.agent.harness.tool.executor import tool_executor
from mj.common.utils import normalize_resource_id
from mj.infrastructure.client import EcommerceClient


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
    ecommerce_client = EcommerceClient(runtime.context.access_token)

    # 2、清洗
    normalized_resource_id = normalize_resource_id(order_id)

    # 3、构建参数
    arguments = {"order_id": normalized_resource_id}

    # 4、工具执行器执行
    return await tool_executor.execute_tool(
        runtime=runtime,
        tool_name="get_order",
        tool_params=arguments,
        operator=lambda: ecommerce_client.get_json(f"/orders/{normalized_resource_id}")
    )

