import unittest
from unittest.mock import Mock, patch

import httpx

from core.config_manager import ModelConfigManager


class UpstreamModelTests(unittest.IsolatedAsyncioTestCase):
    def test_dashscope_anthropic_uses_openai_compatible_model_endpoint(self):
        urls = ModelConfigManager._model_list_urls(
            "https://dashscope.aliyuncs.com/apps/anthropic", "anthropic"
        )
        self.assertEqual(
            urls[0],
            "https://dashscope.aliyuncs.com/compatible-mode/v1/models",
        )

    async def test_dashscope_model_list_uses_bearer_auth(self):
        manager = object.__new__(ModelConfigManager)
        manager._config = {
            "channels": {
                "aliyun": {
                    "provider": "anthropic_gateway",
                    "base_url": "https://dashscope.aliyuncs.com/apps/anthropic",
                    "api_key": "test-key",
                }
            }
        }
        requests = []

        def handler(request):
            requests.append(request)
            return httpx.Response(
                200,
                json={"data": [
                    {"id": "qwen-plus"},
                    {"id": "qwen-image-3.0"},
                    {"id": "qwen-plus"},
                ]},
            )

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        with patch("core.config_manager.httpx.AsyncClient", return_value=client):
            models = await manager.fetch_upstream_models("aliyun")

        self.assertEqual(
            [(m["id"], m["categories"]) for m in models],
            [("qwen-image-3.0", ["image"]), ("qwen-plus", ["llm"])],
        )
        self.assertEqual(len(requests), 1)
        self.assertEqual(
            str(requests[0].url),
            "https://dashscope.aliyuncs.com/compatible-mode/v1/models",
        )
        self.assertEqual(requests[0].headers["authorization"], "Bearer test-key")
        self.assertNotIn("x-api-key", requests[0].headers)


class ProjectModelCategoryTests(unittest.TestCase):
    def setUp(self):
        self.manager = object.__new__(ModelConfigManager)
        self.manager._config = {
            "channels": {
                "aliyun": {
                    "id": "aliyun",
                    "name": "aliyun",
                    "provider": "anthropic_gateway",
                    "base_url": "https://dashscope.aliyuncs.com/apps/anthropic",
                    "models": [
                        {"id": "m1", "model": "qwen-plus"},
                        {"id": "m2", "model": "qwen-image-3.0"},
                        {"id": "m3", "model": "wan2.2-t2v-plus"},
                        {"id": "m4", "model": "qwen3-tts-flash"},
                        {"id": "m5", "model": "qwen3-text-embedding"},
                    ],
                }
            },
            "llm": {"active_id": None, "configs": []},
            "image": {"active_id": None, "configs": []},
            "video": {"active_id": None, "configs": []},
            "tts": {"active_id": None, "configs": []},
        }
        self.manager._save = Mock()

    def test_settings_attach_categories_to_existing_models(self):
        channel = self.manager.get_settings()["channels"][0]
        self.assertEqual(
            {m["model"]: m["categories"] for m in channel["models"]},
            {
                "qwen-plus": ["llm"],
                "qwen-image-3.0": ["image"],
                "wan2.2-t2v-plus": ["video"],
                "qwen3-tts-flash": ["tts"],
                "qwen3-text-embedding": [],
            },
        )

    def test_select_matching_dashscope_image_model(self):
        config = self.manager.set_project_model("image", "aliyun", "qwen-image-3.0")
        self.assertEqual(config["model"], "qwen-image-3.0")

    def test_reject_model_from_wrong_category(self):
        with self.assertRaisesRegex(ValueError, "不属于图片模型"):
            self.manager.set_project_model("image", "aliyun", "qwen-plus")


if __name__ == "__main__":
    unittest.main()
