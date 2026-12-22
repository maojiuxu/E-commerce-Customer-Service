from typing import Any

import httpx

from mj.common.settings import get_settings


class EcommerceClient:

    def __init__(self, access_token: str):
        self.access_token = access_token
        self.settings = get_settings()

    async def get_json(
            self,
            resource_path: str,
            query_params: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """
        发送请求并返回 JSON 响应数据
        :param resource_path:
        :param query_params:
        :return:
        """
        # 1、构建请求接口地址
        request_url = f"{self.settings.ecommerce_base_url}{resource_path}"

        # 2、构建请求头
        request_headers = {
            "Authorization": f"Bearer {self.access_token}"
        }

        # 3、构建客户端
        async with httpx.AsyncClient(
            timeout=self.settings.ecommerce_timeout_seconds,
            trust_env=False
        ) as http_client:
            # 发送请求获取数据
            response = await http_client.get(
                request_url,
                headers=request_headers,
                params=query_params
            )

            # 将 HTTP 层面的失败转换为 Python 异常，防止后续业务代码将错误响应当作正常数据继续处理。
            # 错误则直接抛出异常
            response.raise_for_status()

            return response.json()