"""
@Author   : TX
@Time     : 2026/12/22
@Desc     :
"""
from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class ActionCode(StrEnum):
    """
    定义服务端允许生成的页面动作编码
    """
    CANCEL_ORDER = "cancel_order" # 取消订单页
    EDIT_ADDRESS = "edit_address" # 修改地址页
    APPLY_AFTER_SALE = "apply_after_sale"  # 新增售后单页

@dataclass
class ActionDefinition:
    action_code: ActionCode
    label: str
    description: str # 动作说明
    path_template: str # 路径模板，如"/meorders/{resource_id}/cancel"
    allowed_statuses: tuple[str, ...] # 允许触发该动作的订单状态白名单

    def build_page(self, resource_id: str) -> dict[str, Any]:
        return {
            "label": self.label,
            "description": self.description,
            "href": self.path_template.format(resource_id=resource_id)
        }

class ActionCatalog:
    """
    集中管理页面行动
    """

    def __init__(self, action_definitions: list[ActionDefinition]):
        self.code_to_definition = {
            definition.action_code: definition
            for definition in action_definitions
        }

    def get_action_definition(self, action_code: ActionCode) -> ActionDefinition:
        return self.code_to_definition[action_code]

    def get_action_index(self) -> str:
        """
        返回按钮信息的上下文给LLM，辅助LLM生成page_action
        :return:
        """
        return "\n".join(
            f"{action_code} {definition.description}"
            f" 可允许的订单状态 {"、".join(status for status in definition.allowed_statuses)}"
            for action_code, definition in self.code_to_definition.items()
        )

# 一共三个页面
ACTION_CATALOG = ActionCatalog(
    action_definitions=[
        ActionDefinition(
            action_code=ActionCode.CANCEL_ORDER,
            label="前往取消订单",
            description="进入订单页面核对状态并确认取消",
            path_template="/me/orders/{resource_id}/cancel",
            allowed_statuses=("paid", "pending_shipment")
        ),

        ActionDefinition(
            action_code=ActionCode.EDIT_ADDRESS,
            label="前往修改地址",
            description="进入订单页面修改收货地址",
            path_template="/me/orders/{resource_id}/address",
            allowed_statuses=("paid", "pending_shipment"),
        ),

        ActionDefinition(
            action_code=ActionCode.APPLY_AFTER_SALE,
            label="申请售后",
            description="进入订单页面填写售后申请",
            path_template="/me/orders/{resource_id}/after-sale",
            allowed_statuses=("paid", "pending_shipment", "completed", "shipped")
        )

    ]
)
