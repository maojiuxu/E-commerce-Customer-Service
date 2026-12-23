"""
定义工具
"""
from typing import Annotated

from langchain.tools import tool, ToolRuntime
from langchain.messages import ToolMessage
from langgraph.types import Command

from mj.agent.harness.rule.skill import SkillCode, SKILL_CATALOG
from mj.agent.harness.run.context import RequestContext, AgentRunState
from mj.agent.harness.tool.executor import tool_executor
from mj.app.service.admin import search_kb
from mj.common.utils import normalize_resource_id
from mj.infrastructure.client import EcommerceClient


@tool()
async def search_products(
        query: Annotated[str, "商品名称、类别、规格或用户描述的购买需求"],
        runtime: ToolRuntime[RequestContext]
) -> str:
    """
    根据用户需求搜索当前在售商品。
    用户询问某类商品、商品名称，但没有明确商品编号时调用。
    返回匹配商品的名称、类别、价格、库存、状态、描述和规格。
    """
    # 1. 构建客户端
    ecommerce_client = EcommerceClient(runtime.context.access_token)

    # 2. 构建参数
    arguments = {"query": query}

    # 3. 工具执行器执行
    return await tool_executor.execute_tool(
        runtime=runtime,
        tool_name="search_products",
        tool_params=arguments,
        operator=lambda: ecommerce_client.get_json("/products", query_params=arguments)
    )


@tool()
async def get_product(
        product_id: Annotated[str, "用户明确提供商品编号或商品搜索结果返回的商品编号，例如 PRODUCT_001"],
        runtime: ToolRuntime[RequestContext]
) -> str:
    """
    查询一个商品的详细信息。
    用户已经明确商品编号，并询问该商品的详情或库存信息时调用。
    返回商品的名称、类别、价格、实时库存、销售状态、描述和规格。
    """

    # 1. 构建电商服务客户端
    ecommerce_client = EcommerceClient(access_token=runtime.context.access_token)

    # 2. 规范编码
    normalized_product_id = normalize_resource_id(product_id)

    # 3. 构建请求参数
    arguments = {"product_id": normalized_product_id}

    # 4. 调用工具执行器，返回结果
    return await tool_executor.execute_tool(runtime,
                                            "get_product",
                                            arguments,
                                            lambda: ecommerce_client.get_json(f"/products/{normalized_product_id}")
                                            )


@tool()
async def list_orders(runtime: ToolRuntime[RequestContext]) -> str:
    """
    查询当前用户的订单列表。
    用户询问自己的订单但没有明确订单编号时调用。
    返回订单编号、状态、金额、收货地址、创建时间和商品信息。
    """

    # 1. 构建电商服务客户端
    ecommerce_client = EcommerceClient(access_token=runtime.context.access_token)

    # 2. 调用工具执行器，返回结果
    return await tool_executor.execute_tool(runtime=runtime,
                                            tool_name="list_orders",
                                            tool_params={},
                                            operator=lambda: ecommerce_client.get_json("/orders"))



@tool()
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

@tool()
async def get_logistics(
        order_id: Annotated[str, "用户明确提供或已确认的订单编号，例如 ORDER_001"],
        runtime: ToolRuntime[RequestContext]
) -> str:
    """
    查询一个订单的物流信息。
    用户已经明确订单编号，并询问该订单的配送进度或物流信息时调用。
    返回物流公司、运单号、状态和物流轨迹。
    """

    # 1. 构建电商服务客户端
    ecommerce_client = EcommerceClient(access_token=runtime.context.access_token)

    # 2. 规范编码
    normalized_order_id = normalize_resource_id(order_id)

    # 3. 构建请求参数
    arguments = {"order_id": normalized_order_id}

    # 4. 调用工具执行器，返回结果
    return await tool_executor.execute_tool(runtime=runtime,
                                            tool_name="get_logistics",
                                            tool_params=arguments,
                                            operator=lambda: ecommerce_client.get_json(
                                                f"/orders/{normalized_order_id}/logistics"))


@tool()
async def list_after_sales(
        runtime: ToolRuntime[RequestContext],
        order_id: Annotated[str | None, "可选的订单编号；提供后只查询该订单的售后记录"] = None
) -> str:
    """
    查询当前用户的售后申请记录。
    用户询度问退款、退货或换货申请的处理进时调用。
    已经明确订单编号时按订单查询，否则返回当前用户的全部售后记录。
    """

    # 1. 构建电商服务客户端
    ecommerce_client = EcommerceClient(access_token=runtime.context.access_token)

    # 2. 规范编码
    normalized_order_id = normalize_resource_id(order_id) if order_id is not None else None

    # 3. 构建请求参数
    arguments = {"order_id": normalized_order_id} if normalized_order_id is not None else {}

    # 4. 调用工具执行器，返回结果
    return await tool_executor.execute_tool(runtime=runtime,
                                            tool_name="list_after_sales",
                                            tool_params=arguments,
                                            operator=lambda: ecommerce_client.get_json("/after-sales",
                                                                                       query_params=arguments))


@tool()
async def search_knowledge(
        query: Annotated[str, "需要查询的平台规则、服务政策或帮助说明"],
        runtime: ToolRuntime[RequestContext]
) -> str:
    """
    查询平台规则与服务政策知识库。
    用户询问退换货政策、退款时效、发货规则等平台通用政策时调用。
    返回匹配的平台规则与政策说明文本。
    """
    arguments = {"query": query}
    return await tool_executor.execute_tool(runtime=runtime,
                                            tool_name="search_knowledge",
                                            tool_params=arguments,
                                            operator=lambda: search_kb())

@tool()
async def load_skill(
        skill_code: Annotated[SkillCode, "与用户当前问题最相关的领域技能编码"],
        runtime: ToolRuntime[AgentRunState]
) -> Command:
    """
    加载与用户问题对应的客服领域技能
    用户问题属于某个领域时调用
    加载后返回该领域技能的处理指引
    :param skill_code:
    :param runtime:
    :return:
    """
    # 1、根据领域码获取领域对象
    skill_definition = SKILL_CATALOG.get_skill_definition(skill_code)

    # 2、获取领域指导
    skill_guidance = "\n".join(
        f"{index}. {guidance}" for index, guidance in enumerate(skill_definition.guidance, start=1)
    )

    return Command(
        update={
            "skill_code": skill_code,
            "messages": [
                ToolMessage(
                    content=f"已加载技能 {skill_code}，请遵守以下指引：\n{skill_guidance}",
                    tool_call_id=runtime.tool_call_id
                )
            ]
        }
    )

