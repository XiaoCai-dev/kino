"""图传工具：把本地参考素材上传到图床，换取公网可访问 URL。

为什么要有这个工具：
- ``generate_video`` 的 image 参数、以及未来其他需要「参考视频/参考音频」的接口，
  部分上游只接受公网 URL；
- Agent 生成过程中手里的素材往往是本地路径（/uploads/...、/output/...），
  需要显式换成公网地址后再交给上游。

注意：``generate_video`` 已内置自动换链（本地路径会自动走图传，失败才回退 data URI），
本工具用于「想提前拿地址」或「一次上传多个素材」的场景。
"""
from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Optional

from core.media_host import get_media_host
from core.tools.base import ToolBase, ToolResult
from core.workspace import SessionWorkspace, WorkspaceViolation
from logger import logger


class PublishMediaTool(ToolBase):
    name = "publish_media"

    description = (
        "把本地素材（图片/视频/音频）上传到图床，返回公网可访问 URL。"
        "当生成接口需要「公网可访问的参考素材地址」时使用。"
        "输入可以是 /uploads/... 、/output/... 这类本地路径，也可以是已经公网的 http(s) 地址"
        "（已公网的地址会原样返回，不会重复上传）。"
        "generate_video 的 image 参数支持自动换链，通常无需手动调用本工具。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "sources": {
                "type": "array",
                "items": {"type": "string"},
                "description": "要上传的素材列表：本地路径（/uploads/xxx、/output/xxx）或公网 URL",
            },
        },
        "required": ["sources"],
    }

    def __init__(self, workspace: SessionWorkspace | None = None) -> None:
        self.workspace = workspace

    async def execute(self, sources: Optional[List[str]] = None) -> ToolResult:
        host = get_media_host()
        if not host.is_ready():
            cfg = host.get_config()
            missing = "、".join(cfg.get("missing") or []) or "未启用"
            return ToolResult(
                success=False,
                error=(
                    f"图传未就绪（{missing}）。请在「设置 → 图传」里配置对象存储，"
                    "或直接调用 generate_video，本地图片会自动回退为 base64 上传。"
                ),
            )

        items: List[Dict[str, Any]] = []
        failed: List[Dict[str, str]] = []
        for source in sources or []:
            source = str(source or "").strip()
            if not source:
                continue
            try:
                if self.workspace is not None:
                    if source.startswith(("http://", "https://")):
                        self.workspace.validate_media_url(source)
                    else:
                        source = str(self.workspace.resolve(source, must_exist=True))
                url = await asyncio.to_thread(host.ensure_public_url, source)
            except WorkspaceViolation as e:
                failed.append({"source": source, "error": str(e)})
                continue
            except Exception as e:  # noqa: BLE001
                logger.warning(f"图传上传异常 {source}: {e}")
                failed.append({"source": source, "error": str(e)})
                continue
            if url:
                items.append({"source": source, "url": url})
            else:
                failed.append({"source": source, "error": "文件不存在或上传失败"})

        if not items:
            return ToolResult(success=False, error="没有可上传的素材", data={"failed": failed})

        return ToolResult(
            success=True,
            data={
                "items": items,
                "failed": failed,
                "message": f"已上传 {len(items)} 个素材到图传",
            },
        )
