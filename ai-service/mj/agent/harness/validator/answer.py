"""
读校验
"""
import re

from mj.agent.harness.validator.errors import AgentValidatedError
from mj.app.models.models import AgentToolCall
from mj.common.utils import normalize_resource_id

# 正则使用的过程中，漏判、误判。
# 提取业务编码号的正则
RESOURCE_ID_RE = re.compile(
    r"\b(?:ORDER|PRODUCT|AS)[_-][A-Z0-9_-]+\b",
    re.IGNORECASE,
)

# 提取金额和数量部分的数值
NUMBER_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:元|块|件|台|套|笔|单)")


# 提取状态用到的状态表
STATUS_CODE_MAP = {
    "已支付": "paid",
    "待发货": "pending_shipment",
    "已发货": "shipped",
    "已完成": "completed",
    "已取消": "cancelled",
    "已退款": "refunded",
    "运输中": "in_transit",
    "已签收": "delivered",
    "待处理": "pending",
    "已通过": "approved",
    "处理中": "processing",
    "已拒绝": "rejected"
}


def validate_answer(
        text: str,
        success_bs_tool_calls: list[AgentToolCall]):
    """
    职责： 校验读操作
    校验目标： llm输出的自由文本
    校验的事实依据：依据过滤成功的也工具调用记录
    如果校验失败，继续抛出异常，如果校验成功，直接放行。


    text：“我已经帮你查询到订单ORDER_001的价格是199.0,且订单ORDER_001对应的状态是已发货”
    success_bs_tool_calls：【Agent调用过成功的业务工具记录】
    :param text:
    :param success_bs_tool_calls:
    :return:
    """
    unsupported_facts: list[str] = []
    # 1. 筛选工具记录的证据
    evidence_number, evidence_str = _collect_evidences(success_bs_tool_calls)

    # 2. 从LLM回复文本中提取三类指标(编号/数值/状态)

    # 2.1 提取编号(订单编号ORDER_001、商品编号PRODUCT_001、售后单AS_001)
    for raw_resource_id in set(re.findall(RESOURCE_ID_RE, text)):
        normalized_id = normalize_resource_id(raw_resource_id)
        if normalized_id not in evidence_str:
            unsupported_facts.append(normalized_id)

    # 2.2 提取数值
    for  raw_number in  set(re.findall(NUMBER_RE, text)):
        if  float(raw_number) not in evidence_number:
            unsupported_facts.append(raw_number)


    # 2.3 提取状态（订单状态6种、物流状态2种 售后单状态4种）
    for  label,status_code in STATUS_CODE_MAP.items():
        if (label in text or status_code in text) and status_code not in evidence_str:
            unsupported_facts.append(status_code)

    # 3. 判断不支持的事实有哪些
    if unsupported_facts:
        values = "、".join(unsupported_facts)
        raise AgentValidatedError(
            f"回复中的业务事实缺少工具支持：{values}，请仅根据工具返回结果回答"
        )




def _collect_evidences(success_bs_tool_calls: list[AgentToolCall]) -> tuple[set[str], set[float]]:
    """
    职责： 从工具记录中获取参数、结果 放入到两个set集合中
    :param success_bs_tool_calls:
    :return:
    """

    # 1. 定义两个小箱子
    evidence_number: set[float] = set()
    evidence_str: set[str] = set()

    def collect_evidence(object: object):
        """
        递归处理
        :param object:
        :return:
        """
        if isinstance(object, dict):
            for value in object.values():
                collect_evidence(value)
        if isinstance(object, list):
            for value in object:
                collect_evidence(value)
        if isinstance(object, str):
            evidence_str.add(object)
        if isinstance(object, int | float):
            evidence_number.add(float(object))

    # 2.遍历工具记录列表
    for bs_tool_call in success_bs_tool_calls:
        # 2.1 获取记录的参数值(结构是固定的dict[str,Any])
        collect_evidence(bs_tool_call.arguments)

        # 2.2 获取记录的结果值(数据)：dict[str,Any]    list[dict[str,Any]]
        collect_evidence(bs_tool_call.result['data'])

    # 3. 返回两个容器
    return evidence_str, evidence_number
