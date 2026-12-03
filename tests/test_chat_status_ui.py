import re
import unittest
from pathlib import Path


class ChatStatusUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (Path(__file__).resolve().parents[1] / "web/static/index.html").read_text(
            encoding="utf-8"
        )

    def test_waiting_indicator_is_visible(self):
        self.assertIn('<span class="assistant-waiting">模型正在思考</span>', self.html)
        cursor_rule = re.search(r"\.typing-cursor\s*\{([^}]+)\}", self.html)
        self.assertIsNotNone(cursor_rule)
        self.assertIn("display: inline-block", cursor_rule.group(1))

    def test_task_status_bar_can_be_displayed(self):
        bar_rule = re.search(r"\.task-status-bar\s*\{([^}]+)\}", self.html)
        self.assertIsNotNone(bar_rule)
        self.assertNotIn("!important", bar_rule.group(1))
        self.assertIn("display: flex", self.html)

    def test_empty_and_disconnected_responses_have_messages(self):
        self.assertIn("模型未返回内容，请重试或检查模型配置。", self.html)
        self.assertIn("连接已断开，模型响应未完成，请重试。", self.html)
        self.assertIn("已停止生成，模型未返回内容。", self.html)


if __name__ == "__main__":
    unittest.main()
