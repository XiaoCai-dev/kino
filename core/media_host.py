"""图传（媒体托管）：把本地参考素材上传到对象存储，换取公网可访问的 URL。

为什么需要：
- 文生图/图生视频的部分上游接口只接受「公网可访问」的图片/视频地址；
- 本地文件（uploads/、output/）只有同一个 Kino 实例能访问，直链无法给第三方；
- 之前用 base64 data URI 兜底，体积大、部分接口不认。

两种 provider：
- ``s3``    ：任意 S3 兼容对象存储（MinIO / Cloudflare R2 / AWS S3 / 腾讯 COS / 七牛）
- ``local`` ：落到本地 output/media_host/，靠反向代理或隧道把站点暴露成公网域名

设计原则：
- 密钥不出后端：对外只返回对象 URL，配置接口里的 secret 一律打码；
- 内容寻址去重：key 带 sha256 前 16 位，同内容重复上传直接复用；
- 失败不阻塞主链路：调用方拿到 None 就回退原有逻辑（如 data URI）。
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import mimetypes
import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx

from logger import logger

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = BASE_DIR / "config"
CONFIG_FILE = CONFIG_DIR / "media_host.json"
# local provider 的对象落盘根目录（由 /output 静态挂载直接提供访问）
LOCAL_ROOT = BASE_DIR / "output" / "media_host"

DEFAULTS: Dict[str, Any] = {
    "enabled": False,
    "provider": "s3",          # s3 | local
    "endpoint": "",            # 如 http://minio:9000 / https://<account>.r2.cloudflarestorage.com
    "region": "auto",
    "bucket": "",
    "access_key": "",
    "secret_key": "",
    "public_base_url": "",     # 对象 key 之前的完整公网前缀（含桶/CDN 路径）
    "path_prefix": "kino",
    "path_style": True,        # MinIO 必须 true；R2/AWS 一般 false
    "url_ttl": 604800,         # 无 public_base_url 时预签名 GET 的有效期（秒，SigV4 上限 7 天）
    "max_upload_mb": 512,
    "last_test": {},
}

ALLOWED_PROVIDERS = ("s3", "local")
_LOCALHOST_HOSTS = ("localhost", "127.0.0.1", "0.0.0.0", "::1")
_EXT_MIME_FALLBACK = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".bmp": "image/bmp",
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".webm": "video/webm",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".m4a": "audio/mp4",
}


class MediaHostError(Exception):
    """图传配置或上传失败。"""


def _mask(secret: str) -> str:
    if not secret:
        return ""
    if len(secret) <= 8:
        return "****"
    return secret[:4] + "*" * (len(secret) - 8) + secret[-4:]


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())


class MediaHost:
    """图传管理器：单例，读写 config/media_host.json。"""

    _instance: Optional["MediaHost"] = None
    _instance_lock = threading.Lock()

    def __new__(cls) -> "MediaHost":
        if cls._instance is None:
            with cls._instance_lock:
                if cls._instance is None:
                    obj = super().__new__(cls)
                    obj._loaded = False
                    obj._cache = {}
                    obj._config = dict(DEFAULTS)
                    cls._instance = obj
        return cls._instance

    # ==================== 配置 ====================

    def _load(self) -> None:
        cfg = dict(DEFAULTS)
        if CONFIG_FILE.exists():
            try:
                data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    cfg.update({k: v for k, v in data.items() if k in DEFAULTS})
            except (json.JSONDecodeError, OSError) as e:
                logger.error(f"图传配置读取失败，使用默认值: {e}")

        # 环境变量兜底：只填充「配置文件里为空」的字段，不覆盖界面上已保存的值。
        # 这样 docker-compose 里注入的 MEDIA_HOST_* 能开箱生效，也不会把界面配置改回去。
        env_map = {
            "enabled": "MEDIA_HOST_ENABLED",
            "provider": "MEDIA_HOST_PROVIDER",
            "endpoint": "MEDIA_HOST_ENDPOINT",
            "region": "MEDIA_HOST_REGION",
            "bucket": "MEDIA_HOST_BUCKET",
            "access_key": "MEDIA_HOST_ACCESS_KEY",
            "secret_key": "MEDIA_HOST_SECRET_KEY",
            "public_base_url": "MEDIA_HOST_PUBLIC_BASE_URL",
            "path_prefix": "MEDIA_HOST_PATH_PREFIX",
        }
        for field, env_name in env_map.items():
            raw = os.getenv(env_name, "")
            if not raw:
                continue
            if field == "enabled":
                if not cfg.get("enabled") and raw.strip().lower() in ("1", "true", "yes", "on"):
                    cfg["enabled"] = True
                continue
            if not str(cfg.get(field) or "").strip():
                cfg[field] = raw.strip()

        self._config = cfg
        self._loaded = True
        if not CONFIG_FILE.exists():
            # 首次运行落盘一份默认配置，方便后续在界面上修改
            try:
                self._save()
            except OSError:
                pass

    def reload(self) -> None:
        self._load()

    def _save(self) -> None:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(
            json.dumps(self._config, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _missing_fields(self, cfg: Optional[Dict[str, Any]] = None) -> List[str]:
        cfg = cfg or self._config
        missing: List[str] = []
        if cfg.get("provider") == "local":
            if not (cfg.get("public_base_url") or "").strip():
                missing.append("公网地址前缀")
            return missing
        for field, label in (
            ("endpoint", "Endpoint"),
            ("bucket", "Bucket"),
            ("access_key", "AccessKey"),
            ("secret_key", "SecretKey"),
        ):
            if not (cfg.get(field) or "").strip():
                missing.append(label)
        return missing

    def is_ready(self) -> bool:
        """启用且必填项齐全，才认为可用。"""
        if not self._loaded:
            self._load()
        return bool(self._config.get("enabled")) and not self._missing_fields()

    def get_config(self, mask: bool = True) -> Dict[str, Any]:
        if not self._loaded:
            self._load()
        cfg = dict(self._config)
        cfg["has_secret"] = bool(cfg.get("secret_key"))
        cfg["has_access_key"] = bool(cfg.get("access_key"))
        if mask:
            cfg["secret_key"] = _mask(cfg.get("secret_key", ""))
            cfg["access_key"] = _mask(cfg.get("access_key", ""))
        cfg["ready"] = self.is_ready()
        cfg["missing"] = self._missing_fields()
        cfg["providers"] = list(ALLOWED_PROVIDERS)
        return cfg

    def update_config(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """更新配置。secret_key / access_key 传空表示保留原值。"""
        if not self._loaded:
            self._load()
        cfg = self._config
        if "enabled" in data:
            cfg["enabled"] = bool(data.get("enabled"))
        if data.get("provider"):
            provider = str(data["provider"]).strip()
            if provider not in ALLOWED_PROVIDERS:
                raise ValueError(f"不支持的图传类型: {provider}")
            cfg["provider"] = provider
        for field in ("endpoint", "region", "bucket", "public_base_url", "path_prefix"):
            if field in data:
                cfg[field] = str(data.get(field) or "").strip()
        # 凭据：留空不覆盖，避免前端回填打码值
        for field in ("access_key", "secret_key"):
            value = str(data.get(field) or "").strip()
            if value:
                cfg[field] = value
        if "path_style" in data:
            cfg["path_style"] = bool(data.get("path_style"))
        for field, default in (("url_ttl", 604800), ("max_upload_mb", 512)):
            if field in data and str(data.get(field)).strip() != "":
                try:
                    cfg[field] = max(60, int(float(data[field]))) if field == "url_ttl" else max(1, int(float(data[field])))
                except (TypeError, ValueError):
                    cfg[field] = default
        # 规整
        cfg["endpoint"] = (cfg.get("endpoint") or "").rstrip("/")
        cfg["public_base_url"] = (cfg.get("public_base_url") or "").rstrip("/")
        cfg["path_prefix"] = (cfg.get("path_prefix") or "kino").strip("/")
        if cfg["endpoint"] and not cfg["endpoint"].startswith(("http://", "https://")):
            raise ValueError("Endpoint 必须以 http:// 或 https:// 开头")
        if cfg["public_base_url"] and not cfg["public_base_url"].startswith(("http://", "https://")):
            raise ValueError("公网地址前缀必须以 http:// 或 https:// 开头")
        self._cache.clear()
        self._save()
        return self.get_config()

    # ==================== 对象存储客户端 ====================

    def _s3_client(self):
        try:
            import boto3  # 延迟导入：未用到图传时不强制依赖
            from botocore.config import Config as BotoConfig
        except ImportError as e:  # pragma: no cover - 依赖缺失时给出明确提示
            raise MediaHostError(
                "缺少 boto3 依赖，无法使用 S3 图传。请执行 pip install boto3（或改用 local 模式）"
            ) from e

        cfg = self._config
        addressing = "path" if cfg.get("path_style") else "virtual"
        return boto3.client(
            "s3",
            endpoint_url=cfg.get("endpoint") or None,
            region_name=cfg.get("region") or "us-east-1",
            aws_access_key_id=cfg.get("access_key") or None,
            aws_secret_access_key=cfg.get("secret_key") or None,
            config=BotoConfig(
                signature_version="s3v4",
                s3={"addressing_style": addressing},
                retries={"max_attempts": 2, "mode": "standard"},
                connect_timeout=10,
                read_timeout=60,
            ),
        )

    # ==================== URL / key ====================

    def _object_key(self, sha: str, ext: str) -> str:
        prefix = (self._config.get("path_prefix") or "kino").strip("/")
        date_path = time.strftime("%Y/%m/%d", time.localtime())
        return f"{prefix}/refs/{date_path}/{sha[:16]}{ext}"

    def _public_url(self, key: str) -> str:
        """构造公网可访问地址：优先 public_base_url，否则 S3 预签名。"""
        base = (self._config.get("public_base_url") or "").rstrip("/")
        if self._config.get("provider") == "local":
            if not base:
                raise MediaHostError("local 模式必须配置公网地址前缀（public_base_url）")
            return f"{base}/output/media_host/{key}"
        if base:
            return f"{base}/{key}"
        client = self._s3_client()
        return client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self._config["bucket"], "Key": key},
            ExpiresIn=int(self._config.get("url_ttl") or 604800),
        )

    # ==================== 上传 ====================

    def put_bytes(
        self,
        data: bytes,
        ext: str = "",
        content_type: str = "",
        filename: str = "",
    ) -> Dict[str, Any]:
        """上传一段字节，返回 {url, key, size, sha256, deduped, provider}。"""
        if not self.is_ready():
            missing = "、".join(self._missing_fields()) or "未启用"
            raise MediaHostError(f"图传未就绪：{missing}")

        max_bytes = int(self._config.get("max_upload_mb") or 512) * 1024 * 1024
        if len(data) > max_bytes:
            raise MediaHostError(
                f"文件超过图传单文件上限 {self._config.get('max_upload_mb')}MB"
            )

        ext = (ext or "").lower()
        if ext and not ext.startswith("."):
            ext = "." + ext
        if not ext and filename:
            ext = Path(filename).suffix.lower()
        if not ext:
            ext = ".bin"
        content_type = content_type or mimetypes.guess_type("x" + ext)[0] or _EXT_MIME_FALLBACK.get(ext, "application/octet-stream")

        sha = hashlib.sha256(data).hexdigest()
        key = self._object_key(sha, ext)
        provider = self._config.get("provider")
        deduped = False

        if provider == "local":
            target = LOCAL_ROOT / key
            if target.exists() and target.stat().st_size == len(data):
                deduped = True
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                tmp = target.with_suffix(target.suffix + ".part")
                tmp.write_bytes(data)
                tmp.replace(target)
        else:
            client = self._s3_client()
            bucket = self._config["bucket"]
            try:
                head = client.head_object(Bucket=bucket, Key=key)
                deduped = int(head.get("ContentLength", 0)) == len(data)
            except Exception:  # noqa: BLE001 - 不存在或无权访问都按「需要上传」处理
                deduped = False
            if not deduped:
                client.put_object(
                    Bucket=bucket,
                    Key=key,
                    Body=data,
                    ContentType=content_type,
                    CacheControl="public, max-age=31536000, immutable",
                )

        url = self._public_url(key)
        logger.info(f"图传上传成功: {key} ({len(data)} bytes, deduped={deduped})")
        return {
            "url": url,
            "key": key,
            "size": len(data),
            "sha256": sha,
            "deduped": deduped,
            "provider": provider,
            "content_type": content_type,
        }

    def put_file(self, path: str) -> Dict[str, Any]:
        local = self.resolve_local_path(path)
        if not local:
            raise MediaHostError(f"文件不存在，无法上传: {path}")
        data = Path(local).read_bytes()
        return self.put_bytes(data, filename=local, content_type="")

    def delete_key(self, key: str) -> bool:
        try:
            if self._config.get("provider") == "local":
                target = LOCAL_ROOT / key
                if target.exists():
                    target.unlink()
                return True
            self._s3_client().delete_object(Bucket=self._config["bucket"], Key=key)
            return True
        except Exception as e:  # noqa: BLE001
            logger.warning(f"图传删除失败 {key}: {e}")
            return False

    # ==================== 本地路径解析 ====================

    @staticmethod
    def resolve_local_path(source: str) -> Optional[str]:
        """把绝对路径 / /output/... / /uploads/... 解析成真实文件路径。"""
        if not source:
            return None
        source = source.strip()
        candidates = []
        if os.path.isabs(source):
            candidates.append(source)
        candidates.append(str(BASE_DIR / source.lstrip("/")))
        for candidate in candidates:
            if os.path.isfile(candidate):
                return candidate
        return None

    # ==================== 对外：确保拿到公网地址 ====================

    def ensure_public_url(self, source: str) -> Optional[str]:
        """把「本地路径或本地 URL」换成公网 URL；已是公网 URL 则原样返回。

        返回 None 表示无法处理（未启用 / 文件不存在 / 上传失败），
        调用方应回退到原有逻辑。
        """
        if not source or not self.is_ready():
            return None
        source = source.strip()

        # 1) 已经是 http(s)：公网地址直接复用；localhost 先映射成本地文件
        if source.startswith(("http://", "https://")):
            from urllib.parse import urlparse

            host = (urlparse(source).hostname or "").lower()
            if host not in _LOCALHOST_HOSTS:
                return source
            path = urlparse(source).path
            local = self.resolve_local_path(path)
            if not local:
                return None
            source = local

        # 2) 本地路径：命中缓存直接返回，否则上传
        local = self.resolve_local_path(source)
        if not local:
            return None
        try:
            stat = os.stat(local)
        except OSError:
            return None

        cache_key: Tuple[str, float, int] = (local, stat.st_mtime, stat.st_size)
        cached = self._cache.get(cache_key)
        if cached:
            return cached
        try:
            result = self.put_file(local)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"图传上传失败，将回退原逻辑: {local}: {e}")
            return None
        self._cache[cache_key] = result["url"]
        return result["url"]

    async def ensure_public_url_async(self, source: str) -> Optional[str]:
        return await asyncio.to_thread(self.ensure_public_url, source)

    # ==================== 连接测试 ====================

    def test(self) -> Dict[str, Any]:
        """写入→读取→删除，全流程实测。返回逐步结果，便于前端定位。"""
        steps: List[Dict[str, Any]] = []

        def step(name: str, ok: bool, detail: str = "") -> None:
            steps.append({"name": name, "ok": ok, "detail": detail})

        if not self._config.get("enabled"):
            return {"ok": False, "steps": [{"name": "配置检查", "ok": False, "detail": "图传未启用"}]}
        missing = self._missing_fields()
        if missing:
            return {
                "ok": False,
                "steps": [{"name": "配置检查", "ok": False, "detail": "缺少: " + "、".join(missing)}],
            }

        payload = f"kino-media-host-test-{time.time()}".encode()
        key = ""

        # 公网可达性提示：本机/内网前缀能通过自测，但上游模型抓不到
        base = (self._config.get("public_base_url") or "").strip()
        if base:
            from urllib.parse import urlparse

            host = (urlparse(base).hostname or "").lower()
            private = (
                host in _LOCALHOST_HOSTS
                or host.startswith("10.")
                or host.startswith("192.168.")
                or any(host.startswith(f"172.{i}.") for i in range(16, 32))
            )
            if private:
                step(
                    "公网可达性",
                    True,
                    f"⚠ {host} 是本机/内网地址，只有同一网络内能访问；上游模型无法抓取，正式使用请换成公网域名",
                )
        try:
            result = self.put_bytes(payload, ext=".txt", content_type="text/plain")
            key = result["key"]
            step("写入", True, f"{key} ({result['provider']})")
        except Exception as e:  # noqa: BLE001
            step("写入", False, str(e))
            return self._finish_test(steps)

        try:
            with httpx.Client(timeout=15, follow_redirects=True) as client:
                resp = client.get(result["url"])
            if resp.status_code == 200 and resp.content == payload:
                step("读取", True, f"HTTP 200 {result['url'][:120]}")
            elif resp.status_code in (401, 403):
                step(
                    "读取",
                    False,
                    f"HTTP {resp.status_code}：桶没有开公共读，或「公网地址前缀」写错。"
                    "二选一：把桶设为 public-read（MinIO 上加 anonymous download / R2 开 Public URL），"
                    "或清空「公网地址前缀」改用预签名地址（默认 7 天有效）。",
                )
            elif resp.status_code == 404:
                step(
                    "读取",
                    False,
                    f"HTTP 404：对象写进去了但公网路径取不到，检查「公网地址前缀」是否漏了桶名或 CDN 路径。{result['url'][:100]}",
                )
            else:
                step("读取", False, f"HTTP {resp.status_code} {result['url'][:120]}")
        except Exception as e:  # noqa: BLE001
            step("读取", False, f"无法访问公网地址: {e}")

        try:
            deleted = self.delete_key(key)
            step("清理", deleted, key)
        except Exception as e:  # noqa: BLE001
            step("清理", False, str(e))

        return self._finish_test(steps)

    def _finish_test(self, steps: List[Dict[str, Any]]) -> Dict[str, Any]:
        ok = all(s["ok"] for s in steps)
        self._config["last_test"] = {"at": _now_iso(), "ok": ok, "steps": steps}
        try:
            self._save()
        except OSError:
            pass
        return {"ok": ok, "steps": steps, "at": self._config["last_test"]["at"]}


def get_media_host() -> MediaHost:
    return MediaHost()
