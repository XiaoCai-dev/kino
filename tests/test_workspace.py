import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import httpx

from core.workspace import SessionWorkspace, WorkspaceViolation
from media_tools.download import DownloadTool
from media_tools.extract_frame import ExtractLastFrameTool
from media_tools.ffmpeg_compose import FFmpegComposeTool
from media_tools.file_ops import EditFileTool, ReadFileTool, WriteFileTool
from media_tools.media_host_tool import PublishMediaTool
from media_tools.registry import build_registry_for_session
from media_tools.video_gen import VideoGenTool


class WorkspacePathTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.ws = SessionWorkspace("chat_current", base_dir=self.base)
        self.ws.ensure_dirs()
        self.outside = self.base / "secret.txt"
        self.outside.write_text("secret", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_relative_and_legacy_paths_resolve_inside_session(self):
        expected = self.ws.output_root / "notes" / "script.txt"
        self.assertEqual(self.ws.resolve("notes/script.txt"), expected)
        self.assertEqual(
            self.ws.resolve("output/chat_current/notes/script.txt"), expected
        )
        self.assertEqual(
            self.ws.resolve("/output/chat_current/notes/script.txt"), expected
        )

    def test_rejects_paths_outside_session(self):
        for value in (
            "../secret.txt",
            str(self.outside),
            "output/chat_other/secret.txt",
            "/uploads/chat_other/secret.txt",
        ):
            with self.subTest(value=value), self.assertRaises(WorkspaceViolation):
                self.ws.resolve(value)

    def test_rejects_symlink_escape(self):
        outside_dir = self.base / "outside"
        outside_dir.mkdir()
        (outside_dir / "secret.txt").write_text("secret", encoding="utf-8")
        link = self.ws.output_root / "link"
        link.symlink_to(outside_dir, target_is_directory=True)
        with self.assertRaises(WorkspaceViolation):
            self.ws.resolve("link/secret.txt")

    def test_material_filename_is_sanitized(self):
        self.assertEqual(self.ws.safe_filename("../../secret.txt"), "secret.txt")
        with self.assertRaises(WorkspaceViolation):
            self.ws.safe_filename("..")
        with self.assertRaises(WorkspaceViolation):
            self.ws.material_path("../etc", "passwd")

    def test_media_url_cannot_use_public_host_for_session_files(self):
        with self.assertRaises(WorkspaceViolation):
            self.ws.validate_media_url(
                "https://kino.example.com/uploads/chat_other/secret.txt"
            )
        self.assertIsNone(self.ws.validate_media_url("https://cdn.example.com/a.png"))


class WorkspaceToolTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.ws = SessionWorkspace("chat_current", base_dir=self.base)
        self.ws.ensure_dirs()
        self.outside = self.base / "secret.txt"
        self.outside.write_text("secret", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    async def test_file_tools_allow_inside_and_reject_outside(self):
        writer = WriteFileTool(workspace=self.ws)
        result = await writer.execute("notes/script.txt", "hello")
        self.assertTrue(result.success, result.error)

        reader = ReadFileTool(workspace=self.ws)
        result = await reader.execute("notes/script.txt")
        self.assertTrue(result.success, result.error)
        self.assertEqual(result.data["content"], "hello")

        editor = EditFileTool(workspace=self.ws)
        result = await editor.execute("notes/script.txt", "hello", "world")
        self.assertTrue(result.success, result.error)

        for tool, args in (
            (reader, (str(self.outside),)),
            (writer, (str(self.outside), "changed")),
            (editor, (str(self.outside), "secret", "changed")),
        ):
            result = await tool.execute(*args)
            self.assertFalse(result.success)
            self.assertIn("工作区", result.error)
        self.assertEqual(self.outside.read_text(encoding="utf-8"), "secret")

    async def test_download_rejects_other_session_localhost_url(self):
        other = self.base / "uploads" / "chat_other"
        other.mkdir(parents=True)
        (other / "secret.txt").write_text("secret", encoding="utf-8")
        tool = DownloadTool(session_id="chat_current", workspace=self.ws)
        tool._download = AsyncMock()
        result = await tool.execute(
            "http://localhost:8000/uploads/chat_other/secret.txt", "secret.txt"
        )
        self.assertFalse(result.success)
        tool._download.assert_not_awaited()

    async def test_download_copies_current_session_localhost_url(self):
        source = self.ws.material_path("text", "script.txt")
        source.write_text("script", encoding="utf-8")
        tool = DownloadTool(session_id="chat_current", workspace=self.ws)
        result = await tool.execute(
            "http://localhost:8000/uploads/chat_current/text/script.txt", "copy.txt"
        )
        self.assertTrue(result.success, result.error)
        copied = Path(result.data["file_path"])
        self.assertTrue(copied.is_relative_to(self.ws.output_root))
        self.assertEqual(copied.read_text(encoding="utf-8"), "script")

    async def test_download_rejects_redirect_to_other_session(self):
        other = self.base / "uploads" / "chat_other"
        other.mkdir(parents=True)
        (other / "secret.txt").write_text("secret", encoding="utf-8")

        def handler(request):
            return httpx.Response(
                302,
                headers={"location": "http://localhost:8000/uploads/chat_other/secret.txt"},
            )

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        tool = DownloadTool(session_id="chat_current", workspace=self.ws)
        with patch("media_tools.download.httpx.AsyncClient", return_value=client):
            result = await tool.execute("https://cdn.example.com/file", "copy.txt")
        self.assertFalse(result.success)
        self.assertIn("工作区", result.error)

    async def test_video_rejects_outside_reference_image(self):
        tool = VideoGenTool(
            config={"api_key": "test", "base_url": "https://example.invalid/v1"},
            workspace=self.ws,
        )
        result = await tool.execute(
            prompt="test", duration=1, image=str(self.outside)
        )
        self.assertFalse(result.success)
        self.assertIn("工作区", result.error)

    async def test_ffmpeg_rejects_outside_clip(self):
        tool = FFmpegComposeTool(session_id="chat_current", workspace=self.ws)
        result = await tool.execute(
            clips=[{"type": "video", "path": str(self.outside)}],
            output_path="final.mp4",
        )
        self.assertFalse(result.success)
        self.assertIn("工作区", result.error)

    async def test_extract_frame_rejects_outside_video(self):
        tool = ExtractLastFrameTool(session_id="chat_current", workspace=self.ws)
        result = await tool.execute(video_url=str(self.outside))
        self.assertFalse(result.success)
        self.assertIn("工作区", result.error)

    async def test_publish_media_rejects_outside_source(self):
        host = Mock()
        host.is_ready.return_value = True
        host.ensure_public_url = Mock(return_value="https://media.example/x")
        tool = PublishMediaTool(workspace=self.ws)
        with patch("core.media_host.get_media_host", return_value=host):
            result = await tool.execute(sources=[str(self.outside)])
        self.assertFalse(result.success)
        host.ensure_public_url.assert_not_called()

    def test_session_registry_does_not_expose_bash(self):
        manager = Mock()
        manager.get_active.return_value = None
        skills = Mock()
        skills.build_skill_tools.return_value = []
        with patch("media_tools.registry.get_manager", return_value=manager), patch(
            "media_tools.registry.get_skill_manager", return_value=skills
        ):
            registry = build_registry_for_session("chat_current", workspace=self.ws)
        self.assertNotIn("bash", registry.names())
        self.assertIn("read_file", registry.names())
        self.assertIn("list_materials", registry.names())
        self.assertIn("ffmpeg_compose", registry.names())


if __name__ == "__main__":
    unittest.main()
