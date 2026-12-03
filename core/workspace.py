"""Session workspace boundary for Agent tools.

A workspace has two allowed roots:
- uploads/<session_id>/ for user materials
- output/<session_id>/ for generated assets

Every Agent-controlled filesystem path must resolve inside one of these roots.
Relative paths are resolved from the session output directory; legacy paths such
as ``output/<session_id>/...`` and ``/output/<session_id>/...`` remain supported.
"""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlparse


_BASE_DIR = Path(__file__).resolve().parent.parent
_SESSION_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_MATERIAL_CATEGORIES = ("images", "videos", "text", "other")
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "::1"}


class WorkspaceViolation(PermissionError):
    """Raised when a path escapes the current session workspace."""


class SessionWorkspace:
    """Resolve and validate paths that Agent tools are allowed to touch."""

    def __init__(self, session_id: str, base_dir: Path | str = _BASE_DIR) -> None:
        if not _SESSION_ID_RE.fullmatch(session_id or ""):
            raise WorkspaceViolation(f"非法会话 ID: {session_id!r}")
        self.session_id = session_id
        self.base_dir = Path(base_dir).resolve()
        self.upload_root = (self.base_dir / "uploads" / session_id).resolve()
        self.output_root = (self.base_dir / "output" / session_id).resolve()
        self.materials_root = self.upload_root
        self.allowed_roots = (self.upload_root, self.output_root)

    def ensure_dirs(self) -> None:
        self.upload_root.mkdir(parents=True, exist_ok=True)
        self.output_root.mkdir(parents=True, exist_ok=True)
        for category in _MATERIAL_CATEGORIES:
            (self.upload_root / category).mkdir(parents=True, exist_ok=True)

    def _is_within(self, path: Path, root: Path) -> bool:
        try:
            path.relative_to(root)
            return True
        except ValueError:
            return False

    def _validate(self, path: Path) -> Path:
        resolved = path.resolve(strict=False)
        if not any(self._is_within(resolved, root) for root in self.allowed_roots):
            raise WorkspaceViolation(
                f"路径超出会话 {self.session_id} 的工作区: {path}"
            )
        return resolved

    def resolve(self, value: str | Path, *, must_exist: bool = False) -> Path:
        """Resolve an Agent-supplied path and enforce the session boundary."""
        raw = str(value or "").strip()
        if not raw:
            raise WorkspaceViolation("路径不能为空")

        path = Path(raw)
        if path.is_absolute():
            # Web URL paths are rooted at the Kino project directory.
            if raw.startswith(("/uploads/", "/output/")):
                candidate = self.base_dir / raw.lstrip("/")
            else:
                candidate = path
        else:
            # Preserve project-root-relative paths used by older prompts.
            if raw.startswith(("uploads/", "output/")):
                candidate = self.base_dir / raw
            else:
                candidate = self.output_root / path

        resolved = self._validate(candidate)
        if must_exist and not resolved.exists():
            raise WorkspaceViolation(f"文件不存在: {resolved}")
        return resolved

    def resolve_local_url(self, url: str) -> Path | None:
        """Map a localhost /uploads or /output URL into this workspace.

        External HTTP(S) URLs return None. Local URLs pointing outside the
        session raise WorkspaceViolation instead of being fetched.
        """
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return None
        if (parsed.hostname or "").lower() not in _LOCAL_HOSTS:
            return None
        path = parsed.path or ""
        if not path.startswith(("/uploads/", "/output/")):
            raise WorkspaceViolation(f"不允许访问本地 URL: {url}")
        return self.resolve(path, must_exist=True)

    def validate_media_url(self, url: str) -> Path | None:
        """Validate a media URL before Kino or an upstream service fetches it.

        Public HTTP(S) URLs are allowed. Kino's own /uploads and /output routes
        are only allowed through localhost and only when they point into this
        session, preventing cross-session access through a public server URL.
        """
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return None
        host = (parsed.hostname or "").lower()
        path = parsed.path or ""
        if path.startswith(("/uploads/", "/output/")):
            if host not in _LOCAL_HOSTS:
                raise WorkspaceViolation(
                    f"不允许通过公网地址访问 Kino 会话文件: {url}"
                )
            return self.resolve_local_url(url)
        if host in _LOCAL_HOSTS:
            raise WorkspaceViolation(f"不允许访问本地 URL: {url}")
        return None

    def material_path(
        self, category: str, filename: str, *, must_exist: bool = False
    ) -> Path:
        if category not in _MATERIAL_CATEGORIES:
            raise WorkspaceViolation(f"非法素材分类: {category}")
        safe_name = self.safe_filename(filename)
        return self.resolve(
            self.materials_root / category / safe_name, must_exist=must_exist
        )

    @staticmethod
    def safe_filename(filename: str) -> str:
        name = Path(str(filename or "").replace("\\", "/")).name
        if not name or name in (".", "..") or "\x00" in name:
            raise WorkspaceViolation("非法文件名")
        return name

    def task_path(self, task_id: str, category: str, filename: str = "") -> Path:
        if task_id and not _SESSION_ID_RE.fullmatch(task_id):
            raise WorkspaceViolation(f"非法任务 ID: {task_id!r}")
        if category not in ("images", "videos", "audio", "frames", "final", "other", ".tmp"):
            raise WorkspaceViolation(f"非法任务目录: {category}")
        path = self.output_root / task_id / category if task_id else self.output_root / category
        if filename:
            path /= self.safe_filename(filename)
        return self.resolve(path)

    @property
    def temp_root(self) -> Path:
        return self.resolve(self.output_root / ".tmp")
