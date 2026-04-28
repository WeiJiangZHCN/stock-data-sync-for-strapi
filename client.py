import requests
import qs_codec as qs


class StrapiClient:
    def __init__(self, base_url, token):
        """
        初始化 Strapi 客户端（优化版：使用 Session 保持连接）
        """
        base_url = base_url.rstrip("/")
        if not base_url.endswith("/api"):
            base_url = f"{base_url}/api"

        self.base_url = base_url

        # 实例化 Session 对象
        self.session = requests.Session()

        # 将公共 Header 直接绑定在 session 上，后续请求无需重复书写
        self.session.headers.update({
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        })

    def get(self, content_type, params=None):
        """
        获取数据，连接复用
        """
        url = f"{self.base_url}/{content_type}"

        if params:
            query_string = qs.encode(params)
            url = f"{url}?{query_string}"

        # 使用 self.session 发起请求
        response = self.session.get(url)
        response.raise_for_status()
        return response.json()

    def create(self, content_type, data):
        """
        创建数据
        """
        url = f"{self.base_url}/{content_type}"
        # self.session 会自动带上 headers
        response = self.session.post(url, json={"data": data})
        response.raise_for_status()
        return response.json()

    def update(self, content_type, id, data):
        """
        更新数据
        """
        url = f"{self.base_url}/{content_type}/{id}"
        response = self.session.put(url, json={"data": data})
        response.raise_for_status()
        return response.json()

    def delete(self, content_type, id):
        """
        删除数据
        """
        url = f"{self.base_url}/{content_type}/{id}"
        response = self.session.delete(url)
        return response.status_code == 204

    def close(self):
        """
        手动关闭会话（可选）
        """
        self.session.close()