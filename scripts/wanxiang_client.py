"""
通义万相 Wan2.6-T2I AI 生图客户端
调用阿里云百炼 DashScope API 生成小红书封面主图
"""
import os
import time
import json
import requests
from datetime import datetime

# 配置常量
WANXIANG_MODEL = "wan2.6-t2i"
WANXIANG_ENDPOINT = "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"
WANXIANG_SIZE = "1280*1280"
WANXIANG_TIMEOUT = 60  # 同步请求超时（秒）


class WanxiangClient:
    """通义万相 AI 生图客户端"""

    def __init__(self, api_key: str, output_dir: str):
        self.api_key = api_key
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)

    # ------------------------------------------------------------------
    # 公开接口
    # ------------------------------------------------------------------

    def generate_main_image(self, title: str, content: str = "") -> str | None:
        """生成封面主图，返回本地文件路径；失败返回 None"""
        if not self.api_key:
            print("[万相] 未配置 api_key，跳过")
            return None

        prompt = self._build_prompt(title, content)
        print(f"[万相] 提示词: {prompt[:100]}...")

        try:
            image_url = self._call_api(prompt)
            if not image_url:
                return None

            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filepath = os.path.join(self.output_dir, f"wanxiang_main_{timestamp}.jpg")
            if self._download_image(image_url, filepath):
                return filepath
            return None

        except Exception as e:
            print(f"[万相] 异常: {e}")
            return None

    # ------------------------------------------------------------------
    # 内部方法
    # ------------------------------------------------------------------

    def _build_prompt(self, title: str, content: str = "") -> str:
        """构建万相生图提示词"""
        import re
        clean = re.sub(r'[^一-鿿\w\s]', '', title).strip()
        prompt = (
            f"小红书封面图，{clean[:60]}，"
            "清新自然风格，柔和配色，高质感摄影，"
            "适合社交媒体分享，明亮光线，简约构图，"
            "竖版构图，留白适合加文字"
        )
        return prompt

    def _call_api(self, prompt: str) -> str | None:
        """
        调用万相 Wan2.6-T2I V2 同步API
        返回：图片 URL 或 base64 字符串
        """
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        body = {
            "model": WANXIANG_MODEL,
            "input": {
                "messages": [
                    {"role": "user", "content": [{"text": prompt}]}
                ]
            },
            "parameters": {
                "size": WANXIANG_SIZE,
                "n": 1,
                "prompt_extend": True,
                "watermark": False,
            },
        }

        print(f"[万相] 调用 V2 同步API (model={WANXIANG_MODEL}, size={WANXIANG_SIZE})...")
        resp = requests.post(
            WANXIANG_ENDPOINT,
            headers=headers,
            json=body,
            timeout=WANXIANG_TIMEOUT,
        )
        data = resp.json()

        if resp.status_code != 200:
            err_msg = data.get("message", data.get("code", "unknown"))
            print(f"[万相] API错误 HTTP{resp.status_code}: {err_msg}")
            print(f"[万相] 完整响应: {json.dumps(data, ensure_ascii=False)[:500]}")
            return None

        return self._parse_response(data)

    def _parse_response(self, data: dict) -> str | None:
        """解析 V2 同步API 响应，提取图片"""
        output = data.get("output", {})
        choices = output.get("choices", [])

        if not choices:
            task_id = output.get("task_id", "")
            if task_id:
                print(f"[万相] 返回了异步任务(task_id={task_id})，尝试轮询...")
                return self._poll_legacy(task_id)
            print(f"[万相] 无choices且无task_id: {json.dumps(data, ensure_ascii=False)[:300]}")
            return None

        message = choices[0].get("message", {})
        content_list = message.get("content", [])
        if not content_list:
            print(f"[万相] 无content: {json.dumps(data, ensure_ascii=False)[:300]}")
            return None

        image_data = content_list[0].get("image", "")
        if not image_data:
            print(f"[万相] 无image字段: {json.dumps(content_list[0], ensure_ascii=False)[:200]}")
            return None

        print(f"[万相] [OK] 生成成功 (图片数据长度={len(image_data)})")
        return image_data

    def _poll_legacy(self, task_id: str) -> str | None:
        """兼容旧版异步任务轮询"""
        url = f"https://dashscope.aliyuncs.com/api/v1/tasks/{task_id}"
        headers = {"Authorization": f"Bearer {self.api_key}"}

        start = time.time()
        max_wait = 90
        while (time.time() - start) < max_wait:
            time.sleep(2)
            try:
                resp = requests.get(url, headers=headers, timeout=15)
                data = resp.json()
                status = data.get("output", {}).get("task_status", "")

                if status == "SUCCEEDED":
                    results = data.get("output", {}).get("results", [])
                    if results:
                        img_url = results[0].get("url", "")
                        if img_url:
                            print(f"[万相] [OK] 异步任务完成")
                            return img_url
                    print("[万相] 任务成功但无图片URL")
                    return None

                elif status == "FAILED":
                    err = data.get("output", {}).get("message", "unknown")
                    print(f"[万相] 任务失败: {err}")
                    return None

                else:
                    elapsed = int(time.time() - start)
                    print(f"[万相] 等待中...{elapsed}s [{status}]")

            except Exception as e:
                print(f"[万相] 轮询异常: {e}")

        print(f"[万相] 超时({max_wait}s)")
        return None

    def _download_image(self, url_or_base64: str, filepath: str) -> bool:
        """下载图片到本地（支持 URL 和 base64 两种格式）"""
        import base64 as b64

        try:
            # base64 格式
            if url_or_base64.startswith("data:") or (
                len(url_or_base64) > 200 and not url_or_base64.startswith("http")
            ):
                if url_or_base64.startswith("data:"):
                    _, _, encoded = url_or_base64.partition(",")
                else:
                    encoded = url_or_base64
                with open(filepath, "wb") as f:
                    f.write(b64.b64decode(encoded))
                print(f"[下载] base64解码成功 -> {filepath} ({os.path.getsize(filepath)} bytes)")
                return True

            # URL 格式
            resp = requests.get(url_or_base64, timeout=30)
            if resp.status_code == 200 and len(resp.content) > 1000:
                with open(filepath, "wb") as f:
                    f.write(resp.content)
                print(f"[下载] URL下载成功 -> {filepath} ({len(resp.content)} bytes)")
                return True
            else:
                print(f"[下载] 失败 HTTP{resp.status_code} size={len(resp.content)}")
                return False
        except Exception as e:
            print(f"[下载] 异常: {e}")
            return False
