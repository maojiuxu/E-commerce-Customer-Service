"""
写校验
"""
from typing import Any

from mj.agent.harness.rule.action import ACTION_CATALOG, ActionCode
from mj.agent.harness.validator.errors import AgentValidatedError
from mj.agent.llm.output import PageAction
from mj.app.models.models import AgentToolCall
from mj.common.utils import normalize_resource_id


def validate_page(
        page_action: PageAction | None,
        success_bs_tool_calls: list[AgentToolCall]) -> dict[str, Any] | None:
    """
    职责：校验写操作（ 判断用户任务是读还是写）
    :param page_action:
    :param success_bs_tool_calls:
    :return:
    """

    # 1. 用户任务是一次读操作
    if page_action is None:
        return None

    # 2. 用户任务是一次写操作（ 校验action_code、resource_id）
    # 2.1 校验action_code(防御性校验)
    action_code = page_action.action_code
    action_definition = ACTION_CATALOG.get_action_definition(action_code)
    if action_definition is None:
        raise AgentValidatedError(f"生成的行动码{action_code}，不在白明单允许范围之内")

    # 2.2 获取resource_id
    resource_id = page_action.resource_id
    normalized_resource_id = normalize_resource_id(resource_id)

    # 2.3 确认成功调用对应的订单确认记录
    order_info = _validate_get_order(normalized_resource_id, success_bs_tool_calls)

    # 2.4 校验行动码对应的订单状态是否是允许的
    _validate_action_order_status(normalized_resource_id, action_code, order_info['status'])

    # 2.5 构建按钮信息
    return action_definition.build_page(normalized_resource_id)


def _validate_get_order(normalized_resource_id: str,
                        bs_tool_calls: list[AgentToolCall]
                        ) -> dict[str, Any]:
    """
    职责：找到页面引用的订单id对应的订单确认记录
    :param normalized_resource_id:
    :return:
    """

    for bs_tool_call in bs_tool_calls:
        if bs_tool_call.tool_name == "get_order" and bs_tool_call.arguments[
            'order_id'] == normalized_resource_id and bs_tool_call.success is True:
            return bs_tool_call.result['data']

    raise AgentValidatedError(
        f"页面动作引用的订单未经 get_order 工具确认：{normalize_resource_id}"
    )


def _validate_action_order_status(resource_id: str,
                                  action_code: ActionCode,
                                  order_status: str):
    """
    职责：校验当前行动码对应的确认下来的订单状态是否是允许的。
    :param action_code:
    :param order_status:
    :return:
    """

    # 1. 定义三种动码对应允许的订单状态
    action_to_order_status: dict[str, tuple[str, ...]] = {

        ActionCode.CANCEL_ORDER: ("paid", "pending_shipment"),
        ActionCode.EDIT_ADDRESS: ("paid", "pending_shipment"),
        ActionCode.APPLY_AFTER_SALE: ("paid", "pending_shipment", "shipped", "completed")
    }

    if order_status not in action_to_order_status[action_code]:
        raise AgentValidatedError(
            f"订单 {normalize_resource_id} 当前状态为 {order_status}，不支持生成 {action_code} 页面跳转动作"
        )
