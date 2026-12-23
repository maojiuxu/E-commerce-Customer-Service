from dataclasses import dataclass
from enum import StrEnum

class SkillCode(StrEnum):
    """
    定义五种领域码
    """
    PRODUCT_SERVICE = "product_service"  # 商品领域
    ORDER_SERVICE = "order_service"  # 订单领域
    LOGISTICS_SERVICE = "logistics_service"  # 物流领域
    AFTER_SALES_SERVICE = "after_sales_service" # 售后领域
    POLICY_SERVICE = "policy_service" # 政策领域


@dataclass
class SkillDefinition:
    """
    领域技能包（五个领域包结构）
    每个技能包的结构
    """

    skill_code: SkillCode
    description: str
    tools: list[str] # 领域技能下的工具名称列表
    guidance: list[str]


class SkillCatalog:
    """
    职责：集中管理skill
    """

    def __init__(self, skills: list[SkillDefinition]):
        self.skills = skills
        self.code_to_definition = {
            definition.skill_code: definition
            for definition in skills
        }

    def get_skill_definition(self, skill_code) -> SkillDefinition:
        return self.code_to_definition[skill_code]

    def get_skill_index(self) -> str:
        """
        返回所有领域下的索引（元数据）
        :return:
        """
        return "\n".join(f"{skill_code} {definition.description}" for skill_code, definition in self.code_to_definition.items())

    def get_skill_definitions(self) -> list[SkillDefinition]:
        return self.skills


SKILL_CATALOG = SkillCatalog(
    skills=[
        SkillDefinition(
            skill_code=SkillCode.PRODUCT_SERVICE,
            description="商品搜索与详情查询（价格、规格、实时库存）",
            tools=["search_products", "get_product"],
            guidance=[
                "未提供商品编号时，先调用 search_products 按关键词搜索商品。",
                "已提供商品编号时，调用 get_product 查询商品详情、价格、规格或实时库存。"
            ]
        ),
        SkillDefinition(
            skill_code=SkillCode.ORDER_SERVICE,
            description="个人订单查询（列表、状态、金额）及取消订单、修改地址",
            tools=["list_orders", "get_order"],
            guidance=[
                "未提供订单编号时，先调用 list_orders 查询订单列表，不得替用户选定订单。",
                "已提供订单编号时，调用 get_order 查询订单详情或核实订单状态。",
            ],
        ),
        SkillDefinition(
            skill_code=SkillCode.LOGISTICS_SERVICE,
            description="订单物流与配送进度查询（物流公司、运单号、轨迹）",
            tools=["list_orders", "get_logistics"],
            guidance=[
                "未提供订单编号时，先调用 list_orders 查询订单列表，不得替用户选定订单。",
                "已提供订单编号时，调用 get_logistics 查询配送进度、物流公司、运单号和物流轨迹。",
            ],
        ),
        SkillDefinition(
            skill_code=SkillCode.POLICY_SERVICE,
            description="平台通用规则与服务政策咨询（如退换货、退款规则）",
            tools=["search_knowledge"],
            guidance=[
                "询问平台退换货政策、退款规则或服务说明时，调用 search_knowledge 查询知识库。",
                "知识库内容仅用于解释平台通用规则，不用于判断用户实际的售后申请进度。",
            ],
        ),
        SkillDefinition(
            skill_code=SkillCode.AFTER_SALES_SERVICE,
            description="个人售后进度查询（退款、退货、换货记录）及申请售后",
            tools=["list_orders", "get_order", "list_after_sales"],
            guidance=[
                "查询个人退款、退货或换货进度时，调用 list_after_sales 查询售后记录。",
                "申请售后但未提供订单编号时，先调用 list_orders 查询订单列表，不得替用户选定订单。",
                "申请售后且已提供订单编号时，必须先调用 get_order 核实订单状态。",
            ],
        ),
    ]
)
