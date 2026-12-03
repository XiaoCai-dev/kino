"""模型配置管理：四类模型（LLM / 图片 / 视频 / TTS）独立配置，JSON 持久化。

设计要点：
- 每类模型可添加多个配置项，其中一个是 active（当前使用）。
- 工具运行时根据 active 配置动态构建，不写死任何 provider。
- 配置存储在 config/models.json，支持热更新。
- API key 前端返回时打码，保存时支持"留空则不修改"。
"""
from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from core.provider_catalog import (
    CUSTOM_PROTOCOLS,
    PROTOCOL_LABELS,
    catalog_payload,
    categories_of,
    label_of,
    protocol_of,
)
from core.model_categories import model_categories

# 配置文件路径
_CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"
_CONFIG_FILE = _CONFIG_DIR / "models.json"

# 四类模型类别
CATEGORIES = ("llm", "image", "video", "tts")

# 类别中文名（用于错误提示/前端兜底）
CATEGORY_LABELS = {
    "llm": "文本模型",
    "image": "图片模型",
    "video": "视频模型",
    "tts": "语音模型",
}


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())

# 每类支持的 provider 及其字段定义
PROVIDER_SCHEMAS: Dict[str, Dict[str, Any]] = {
    "llm": {
        "providers": ["openai_compatible", "anthropic"],
        "fields": ["name", "provider", "api_key", "base_url", "model"],
    },
    "image": {
        "providers": ["openai_compatible", "agnes"],
        "fields": ["name", "provider", "api_key", "base_url", "model", "default_size"],
    },
    "video": {
        "providers": ["agnes", "async_poll", "sync"],
        "fields": ["name", "provider", "api_key", "base_url", "model",
                    "default_width", "default_height", "default_duration",
                    "default_frame_rate", "default_num_frames",
                    "mode", "create_path", "poll_path",
                    "task_id_key", "status_key", "done_value", "fail_value", "url_key"],
    },
    "tts": {
        "providers": ["edge_tts", "openai_compatible", "agnes"],
        "fields": ["name", "provider", "api_key", "base_url", "model", "default_voice"],
    },
}


def _mask_key(key: str) -> str:
    """API key 打码：只显示前 4 位和后 4 位。"""
    if not key or len(key) <= 12:
        return "****" if key else ""
    return key[:4] + "*" * (len(key) - 8) + key[-4:]


def _default_config() -> Dict[str, Any]:
    """生成默认配置（从 .env 读取已有配置）。"""
    from dotenv import load_dotenv
    env_path = _CONFIG_DIR.parent / ".env"
    if env_path.exists():
        load_dotenv(env_path)

    llm_key = os.getenv("api_key", "")
    llm_url = os.getenv("base_url", "")
    llm_model = os.getenv("model", "")

    agnes_key = os.getenv("AGNES_API_KEY", "")

    configs: Dict[str, Any] = {}
    for cat in CATEGORIES:
        configs[cat] = {"active_id": None, "configs": []}
    # 渠道（Base URL + API Key）独立于模型：一个渠道下可挂多个上游模型
    configs["channels"] = {}

    # LLM 默认配置
    if llm_key and llm_url and llm_model:
        llm_id = str(uuid.uuid4())[:8]
        configs["llm"]["configs"].append({
            "id": llm_id,
            "name": "默认 LLM",
            "provider": "openai_compatible",
            "api_key": llm_key,
            "base_url": llm_url,
            "model": llm_model,
        })
        configs["llm"]["active_id"] = llm_id

    # Image 默认配置（Agnes）
    if agnes_key:
        img_id = str(uuid.uuid4())[:8]
        configs["image"]["configs"].append({
            "id": img_id,
            "name": "Agnes 文生图",
            "provider": "agnes",
            "api_key": agnes_key,
            "base_url": "https://apihub.agnes-ai.com/v1",
            "model": "agnes-image-2.1-flash",
            "default_size": "1024x1024",
        })
        configs["image"]["active_id"] = img_id

        # Video 默认配置（Agnes）
        vid_id = str(uuid.uuid4())[:8]
        configs["video"]["configs"].append({
            "id": vid_id,
            "name": "Agnes 文生视频",
            "provider": "agnes",
            "api_key": agnes_key,
            "base_url": "https://apihub.agnes-ai.com/v1",
            "model": "agnes-video-v2.0",
            "default_width": 1152,
            "default_height": 768,
            "default_duration": 5,
            "default_frame_rate": 24,
            "default_num_frames": 121,
            "mode": "async_poll",
            "create_path": "/videos",
            "poll_path": "/videos/{task_id}",
            "task_id_key": "task_id",
            "status_key": "status",
            "done_value": "completed",
            "fail_value": "failed",
            "url_key": "remixed_from_video_id",
        })
        configs["video"]["active_id"] = vid_id

    # TTS 默认配置（edge-tts 免费）
    tts_id = str(uuid.uuid4())[:8]
    configs["tts"]["configs"].append({
        "id": tts_id,
        "name": "Edge TTS（免费）",
        "provider": "edge_tts",
        "api_key": "",
        "base_url": "",
        "model": "",
        "default_voice": "zh-CN-XiaoxiaoNeural",
    })
    configs["tts"]["active_id"] = tts_id

    return configs


class ModelConfigManager:
    """模型配置管理器：单例模式，读写 config/models.json。"""

    _instance: Optional["ModelConfigManager"] = None

    def __new__(cls) -> "ModelConfigManager":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._loaded = False
        return cls._instance

    def __init__(self) -> None:
        if not self._loaded:
            self._config: Dict[str, Any] = {}
            self._load()
            self._loaded = True

    def _load(self) -> None:
        """从文件加载配置，不存在则初始化。

        加载后做一次渠道迁移：旧版把 base_url/api_key 直接写在每个模型配置里，
        新版抽出 `channels`，模型通过 channel_id 引用。
        """
        if _CONFIG_FILE.exists():
            try:
                self._config = json.loads(_CONFIG_FILE.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                self._config = _default_config()
                self._save()
        else:
            self._config = _default_config()
            self._save()

        if self._ensure_channels():
            self._save()

    # ==================== 渠道迁移 ====================

    def _ensure_channels(self) -> bool:
        """把旧版内联凭据迁移为渠道，并补全渠道下已添加的模型。返回是否有改动。"""
        changed = False
        chans = self._config.get("channels")
        if not isinstance(chans, dict):
            self._config["channels"] = chans = {}
            changed = True

        for category in CATEGORIES:
            for cfg in self._config.get(category, {}).get("configs", []):
                channel_id = cfg.get("channel_id")
                channel = chans.get(channel_id) if channel_id else None

                if channel is not None and "protocol" not in channel:
                    channel["protocol"] = ""
                    changed = True

                if channel is None:
                    base_url = (cfg.get("base_url") or "").rstrip("/")
                    if not base_url:
                        continue
                    # 同一 base_url + api_key 视为同一渠道
                    channel = next(
                        (
                            ch for ch in chans.values()
                            if (ch.get("base_url") or "").rstrip("/") == base_url
                            and ch.get("api_key", "") == cfg.get("api_key", "")
                        ),
                        None,
                    )
                    if channel is None:
                        channel_id = f"ch_{uuid.uuid4().hex[:8]}"
                        channel = {
                            "id": channel_id,
                            "name": cfg.get("name") or base_url,
                            "provider": cfg.get("provider", "openai_compatible"),
                            "protocol": "",
                            "base_url": base_url,
                            "api_key": cfg.get("api_key", ""),
                            "models": [],
                            "created_at": _now_iso(),
                        }
                        chans[channel_id] = channel
                    cfg["channel_id"] = channel["id"]
                    changed = True

                # 确保模型已登记到渠道的模型库
                model = (cfg.get("model") or "").strip()
                if model:
                    channel.setdefault("models", [])
                    if not any(m.get("model") == model for m in channel["models"]):
                        channel["models"].append({
                            "id": f"m_{uuid.uuid4().hex[:8]}",
                            "model": model,
                            "added_at": _now_iso(),
                        })
                        changed = True

        return changed

    def _save(self) -> None:
        """保存配置到文件。"""
        _CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        _CONFIG_FILE.write_text(
            json.dumps(self._config, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def reload(self) -> None:
        """重新从文件加载（热更新）。"""
        self._load()

    # ==================== 查询 ====================

    def get_all(self, mask: bool = True) -> Dict[str, Any]:
        """获取全部配置。mask=True 时对 api_key 打码。"""
        result = {}
        for cat in CATEGORIES:
            result[cat] = self._get_category(cat, mask=mask)
        return result

    def _get_category(self, category: str, mask: bool = True) -> Dict[str, Any]:
        cat_data = self._config.get(category, {"active_id": None, "configs": []})
        channels = self._config.get("channels", {})
        configs = []
        for cfg in cat_data.get("configs", []):
            cfg_copy = dict(cfg)
            if mask and cfg_copy.get("api_key"):
                cfg_copy["api_key"] = _mask_key(cfg_copy["api_key"])
                cfg_copy["api_key_masked"] = True
            channel = channels.get(cfg_copy.get("channel_id", ""))
            if channel:
                cfg_copy["channel_name"] = channel.get("name", "")
            configs.append(cfg_copy)
        return {
            "active_id": cat_data.get("active_id"),
            "configs": configs,
        }

    def _resolve(self, cfg: Dict[str, Any], category: str = "") -> Dict[str, Any]:
        """把渠道凭据合并进模型配置（工具侧只需要 base_url/api_key/provider/model）。

        provider 是「派生值」：渠道换了供应商/协议后，模型配置里的旧 provider
        必须跟着重算，否则会把 OpenAI 请求打到 Anthropic 端点上。
        """
        resolved = dict(cfg)
        channel_id = resolved.get("channel_id")
        channel = self._config.get("channels", {}).get(channel_id) if channel_id else None
        if channel:
            resolved["base_url"] = channel.get("base_url", "")
            resolved["api_key"] = channel.get("api_key", "")
            if category in CATEGORIES:
                resolved["provider"] = self._provider_for(category, channel)
            else:
                resolved.setdefault("provider", channel.get("provider", "openai_compatible"))
            resolved["channel_name"] = channel.get("name", "")
        return resolved

    def get_active(self, category: str) -> Optional[Dict[str, Any]]:
        """获取某类模型的当前激活配置（不打码、已合并渠道凭据，内部使用）。"""
        cat_data = self._config.get(category, {})
        active_id = cat_data.get("active_id")
        if not active_id:
            return None
        for cfg in cat_data.get("configs", []):
            if cfg["id"] == active_id:
                return self._resolve(cfg, category)
        return None

    def get_providers(self) -> Dict[str, Any]:
        """获取各类模型支持的 provider 列表。"""
        return PROVIDER_SCHEMAS

    # ==================== 渠道 ====================

    def _channels(self) -> Dict[str, Any]:
        chans = self._config.get("channels")
        if not isinstance(chans, dict):
            self._config["channels"] = chans = {}
        return chans

    @staticmethod
    def _channel_model_categories(channel: Dict[str, Any], entry: Dict[str, Any]) -> List[str]:
        provider = channel.get("provider", "openai_compatible")
        allowed = categories_of(provider)
        # 百炼通过 Anthropic 网关接入，但兼容端点同时提供图片、视频、语音模型。
        if "dashscope.aliyuncs.com" in (channel.get("base_url") or ""):
            allowed = list(CATEGORIES)
        return model_categories(entry.get("model", ""), allowed, entry.get("categories"))

    def get_settings(self) -> Dict[str, Any]:
        """设置页数据：渠道（含模型库）+ 四类模型的当前选择。"""
        cmap = self._channels()
        channels = []
        for ch in cmap.values():
            provider = ch.get("provider", "openai_compatible")
            models = []
            for entry in ch.get("models", []):
                item = dict(entry)
                item["categories"] = self._channel_model_categories(ch, entry)
                models.append(item)
            channels.append({
                "id": ch.get("id", ""),
                "name": ch.get("name", ""),
                "provider": provider,
                "provider_label": label_of(provider),
                "protocol": ch.get("protocol", ""),
                "protocol_label": PROTOCOL_LABELS.get(
                    protocol_of(provider, ch.get("protocol", "")), ""
                ),
                "base_url": ch.get("base_url", ""),
                "api_key": _mask_key(ch.get("api_key", "")),
                "has_key": bool(ch.get("api_key")),
                "models": models,
                "created_at": ch.get("created_at", ""),
            })
        channels.sort(key=lambda c: c.get("name", ""))
        return {
            "channels": channels,
            "categories": {cat: self._get_category(cat, mask=True) for cat in CATEGORIES},
            "labels": CATEGORY_LABELS,
            "provider_catalog": catalog_payload(),
        }

    def add_channel(self, data: Dict[str, Any]) -> Dict[str, Any]:
        name = (data.get("name") or "").strip()
        base_url = (data.get("base_url") or "").strip().rstrip("/")
        provider = (data.get("provider") or "openai_compatible").strip()
        protocol = self._normalize_protocol(provider, data.get("protocol", ""))
        if not name:
            raise ValueError("渠道名称不能为空")
        if not base_url:
            raise ValueError("Base URL 不能为空")
        if not base_url.startswith(("http://", "https://")):
            raise ValueError("Base URL 必须以 http:// 或 https:// 开头")

        channel_id = f"ch_{uuid.uuid4().hex[:8]}"
        channel = {
            "id": channel_id,
            "name": name,
            "provider": provider,
            "protocol": protocol,
            "base_url": base_url,
            "api_key": (data.get("api_key") or "").strip(),
            "models": [],
            "created_at": _now_iso(),
        }
        self._channels()[channel_id] = channel
        self._save()
        return channel

    @staticmethod
    def _normalize_protocol(provider: str, protocol: Any) -> str:
        """只有自定义供应商需要显式协议；其余供应商由目录决定。"""
        proto = str(protocol or "").strip()
        if provider != "custom":
            return ""
        if not proto:
            return "openai"
        if proto not in CUSTOM_PROTOCOLS:
            raise ValueError(f"自定义供应商的协议必须是 {' / '.join(CUSTOM_PROTOCOLS)}")
        return proto

    def update_channel(self, channel_id: str, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        channel = self._channels().get(channel_id)
        if not channel:
            return None
        if "name" in data:
            name = (data.get("name") or "").strip()
            if not name:
                raise ValueError("渠道名称不能为空")
            channel["name"] = name
        if "provider" in data and data["provider"]:
            channel["provider"] = str(data["provider"]).strip()
        if "protocol" in data or "provider" in data:
            channel["protocol"] = self._normalize_protocol(
                channel.get("provider", "openai_compatible"), data.get("protocol", channel.get("protocol", ""))
            )
        if "base_url" in data:
            base_url = (data.get("base_url") or "").strip().rstrip("/")
            if not base_url.startswith(("http://", "https://")):
                raise ValueError("Base URL 必须以 http:// 或 https:// 开头")
            channel["base_url"] = base_url
        # api_key 留空则保留原值
        if data.get("api_key"):
            channel["api_key"] = str(data["api_key"]).strip()
        self._save()
        return channel

    def _references(self, channel_id: str, model: str = "") -> tuple:
        """返回（仍在使用该模型的类别, 可清理的旧配置）。"""
        active_categories = []
        stale = []
        for category in CATEGORIES:
            data = self._config.get(category, {})
            for cfg in data.get("configs", []):
                if cfg.get("channel_id") != channel_id:
                    continue
                if model and cfg.get("model") != model:
                    continue
                if cfg.get("id") == data.get("active_id"):
                    active_categories.append(category)
                else:
                    stale.append((category, cfg.get("id")))
        return active_categories, stale

    def _drop_configs(self, stale: List[tuple]) -> None:
        for category, config_id in stale:
            data = self._config.get(category, {})
            data["configs"] = [c for c in data.get("configs", []) if c.get("id") != config_id]

    def delete_channel(self, channel_id: str) -> bool:
        active_categories, stale = self._references(channel_id)
        if active_categories:
            labels = "、".join(CATEGORY_LABELS[c] for c in active_categories)
            raise ValueError(f"该渠道仍是「{labels}」的当前模型，请先在「项目模型」里换掉")
        if channel_id not in self._channels():
            return False
        self._drop_configs(stale)
        del self._channels()[channel_id]
        self._save()
        return True

    @staticmethod
    def _model_list_urls(base_url: str, protocol: str) -> List[str]:
        """按协议给出 /models 的候选地址（去重保序）。"""
        urls: List[str] = []

        def add(url: str) -> None:
            url = (url or "").rstrip("/")
            if url and url not in urls:
                urls.append(url)

        root = base_url
        for suffix in ("/apps/anthropic", "/anthropic", "/compatible-mode/v1", "/v1beta/openai", "/openai"):
            if root.endswith(suffix):
                root = root[: -len(suffix)]
                break

        # 供应商特有位置：智谱的模型列表在 paas/v4 下，方舟套餐在 /v3 下
        if "bigmodel.cn" in base_url and base_url.endswith("/api/anthropic"):
            add("https://open.bigmodel.cn/api/paas/v4/models")
        if base_url.endswith(("/api/coding", "/api/plan")):
            add(f"{base_url}/v3/models")
        # 百炼的 Anthropic 应用端点不提供模型列表，列表在 OpenAI 兼容端点下
        if "dashscope.aliyuncs.com" in base_url and base_url.endswith("/apps/anthropic"):
            add(f"{root}/compatible-mode/v1/models")

        if protocol == "anthropic":
            # 兼容端点多挂在 /anthropic 下，模型列表通常仍在根地址
            if root != base_url:
                add(f"{root}/v1/models")
                add(f"{root}/models")
            add(f"{base_url}/v1/models")
            add(f"{base_url}/models")
        else:
            add(f"{base_url}/models")
            if root != base_url:
                add(f"{root}/models")
                add(f"{root}/v1/models")
            if not base_url.endswith(("/v1", "/openai")):
                add(f"{base_url}/v1/models")
        return urls

    async def fetch_upstream_models(self, channel_id: str) -> List[Dict[str, Any]]:
        """拉取渠道的上游模型列表（GET /models）。

        不同供应商的 /models 位置不统一（Anthropic 兼容端点常挂在 /anthropic 下，
        真实模型列表却在根地址 /v1/models），因此按协议给出候选地址逐个尝试。
        """
        channel = self._channels().get(channel_id)
        if not channel:
            raise ValueError("渠道不存在")

        base_url = (channel.get("base_url") or "").rstrip("/")
        if not base_url:
            raise ValueError("渠道缺少 Base URL")
        provider = channel.get("provider", "openai_compatible")
        protocol = protocol_of(provider, channel.get("protocol", ""))
        api_key = channel.get("api_key", "")

        if protocol == "comfyui":
            raise ValueError("ComfyUI 不提供 /models 接口，请用「手动添加」填写模型或工作流名称")

        if protocol == "anthropic":
            headers = {"x-api-key": api_key, "anthropic-version": "2023-06-01"}
        else:
            headers = {"Authorization": f"Bearer {api_key}"}

        candidates = self._model_list_urls(base_url, protocol)
        errors: List[str] = []
        resp = None
        for url in candidates:
            # 百炼兼容端点使用 Bearer，不能沿用 Anthropic 的 x-api-key
            request_headers = (
                {"Authorization": f"Bearer {api_key}"}
                if "dashscope.aliyuncs.com" in url and "/compatible-mode/" in url
                else headers
            )
            try:
                async with httpx.AsyncClient(timeout=25, follow_redirects=True) as client:
                    attempt = await client.get(url, headers=request_headers)
            except Exception as e:  # noqa: BLE001
                errors.append(f"{url} → 连接失败({e})")
                continue
            if attempt.status_code < 400:
                resp = attempt
                break
            errors.append(f"{url} → HTTP {attempt.status_code}")

        if resp is None:
            detail = "；".join(errors[:4]) or "无可用地址"
            raise ValueError(
                f"无法从上游获取模型列表（已尝试 {len(candidates)} 个地址）：{detail}。"
                "可改用「手动添加」直接填模型名。"
            )
        try:
            payload = resp.json()
        except Exception as e:  # noqa: BLE001
            raise ValueError("上游返回的不是 JSON，可能不是兼容 /models 的接口") from e

        raw: List[Any] = []
        if isinstance(payload, list):
            raw = payload
        elif isinstance(payload, dict):
            for key in ("data", "models", "result", "items"):
                if isinstance(payload.get(key), list):
                    raw = payload[key]
                    break

        models: List[Dict[str, Any]] = []
        seen = set()
        for item in raw[:500]:
            if isinstance(item, str):
                model_id, display, owner = item, "", ""
            elif isinstance(item, dict):
                model_id = item.get("id") or item.get("model") or item.get("name") or ""
                display = item.get("display_name") or item.get("name") or ""
                owner = item.get("owned_by") or item.get("provider") or ""
            else:
                continue
            model_id = str(model_id).strip()
            if not model_id or model_id in seen:
                continue
            seen.add(model_id)
            models.append({
                "id": model_id,
                "display_name": "" if display == model_id else str(display),
                "owned_by": str(owner),
                "categories": self._channel_model_categories(channel, {"model": model_id}),
            })

        models.sort(key=lambda m: m["id"])
        return models

    def add_channel_models(self, channel_id: str, model_ids: List[str]) -> Dict[str, Any]:
        channel = self._channels().get(channel_id)
        if not channel:
            raise ValueError("渠道不存在")
        channel.setdefault("models", [])
        added = 0
        for model_id in model_ids or []:
            model_id = str(model_id).strip()
            if not model_id:
                continue
            if any(m.get("model") == model_id for m in channel["models"]):
                continue
            entry = {
                "id": f"m_{uuid.uuid4().hex[:8]}",
                "model": model_id,
                "added_at": _now_iso(),
            }
            entry["categories"] = self._channel_model_categories(channel, entry)
            channel["models"].append(entry)
            added += 1
        self._save()
        return {"channel": channel, "added": added}

    def remove_channel_model(self, channel_id: str, model_id: str) -> bool:
        channel = self._channels().get(channel_id)
        if not channel:
            return False
        entry = next((m for m in channel.get("models", []) if m.get("id") == model_id), None)
        if not entry:
            return False
        referencing = self._references(channel_id, entry.get("model"))
        active_categories, stale = referencing
        if active_categories:
            labels = "、".join(CATEGORY_LABELS[c] for c in active_categories)
            raise ValueError(f"模型 {entry.get('model')} 仍是「{labels}」的当前模型，请先换掉")
        self._drop_configs(stale)
        channel["models"] = [m for m in channel["models"] if m.get("id") != model_id]
        self._save()
        return True

    # ==================== 项目模型 ====================

    @staticmethod
    def _provider_for(category: str, channel: Dict[str, Any]) -> str:
        """根据类别与渠道推断工具需要的 provider（协议实现）。

        渠道上的 provider 是「供应商」，这里换算成工具认识的协议：
        - Anthropic Messages 兼容供应商 → anthropic 客户端
        - 其余（OpenAI 兼容 / Gemini / 中转站 / 自定义 OpenAI 协议）→ openai_compatible
        """
        provider_id = (channel.get("provider") or "openai_compatible").strip()
        protocol = protocol_of(provider_id, channel.get("protocol", ""))
        if category == "llm":
            return "anthropic" if protocol == "anthropic" else "openai_compatible"
        if category == "image":
            return "agnes" if provider_id == "agnes" else "openai_compatible"
        if category == "video":
            if provider_id == "agnes":
                return "agnes"
            if provider_id == "sync":  # 旧版渠道值
                return "sync"
            return "async_poll"
        if category == "tts":
            return "edge_tts" if provider_id == "edge_tts" else "openai_compatible"
        return "openai_compatible"

    def set_project_model(self, category: str, channel_id: str, model: str) -> Dict[str, Any]:
        """为某一类能力选定渠道下的某个模型（复用已有配置，否则新建）。"""
        if category not in CATEGORIES:
            raise ValueError(f"未知类别: {category}")
        channel = self._channels().get(channel_id)
        if not channel:
            raise ValueError("渠道不存在")
        model = (model or "").strip()
        if not model:
            raise ValueError("模型不能为空")
        entry = next((m for m in channel.get("models", []) if m.get("model") == model), None)
        if entry is None:
            raise ValueError("该模型尚未添加到渠道，请先在「渠道配置」中添加")
        categories = self._channel_model_categories(channel, entry)
        if category not in categories:
            label = CATEGORY_LABELS[category]
            raise ValueError(f"该模型不属于{label}，请选择匹配的模型")

        cat_data = self._config.setdefault(category, {"active_id": None, "configs": []})
        cfg = next(
            (
                c for c in cat_data["configs"]
                if c.get("channel_id") == channel_id and c.get("model") == model
            ),
            None,
        )
        if cfg is None:
            cfg = {
                "id": f"{uuid.uuid4().hex[:8]}",
                "name": model,
                "channel_id": channel_id,
                "model": model,
                "provider": self._provider_for(category, channel),
            }
            # 继承当前激活配置的额外参数（尺寸/帧率/音色等），换模型不丢调好的参数
            current = next(
                (c for c in cat_data["configs"] if c["id"] == cat_data.get("active_id")),
                None,
            )
            if current:
                for key, value in current.items():
                    if key not in ("id", "name", "channel_id", "model", "provider", "base_url", "api_key"):
                        cfg.setdefault(key, value)
            cat_data["configs"].append(cfg)

        cat_data["active_id"] = cfg["id"]
        self._save()
        return cfg

    # ==================== 旧版模型配置接口（保留兼容） ====================

    def add(self, category: str, config: Dict[str, Any]) -> Dict[str, Any]:
        """添加一个配置项。"""
        if category not in CATEGORIES:
            raise ValueError(f"未知类别: {category}")

        config_id = str(uuid.uuid4())[:8]
        new_cfg = {"id": config_id}
        for field in PROVIDER_SCHEMAS[category]["fields"]:
            new_cfg[field] = config.get(field, "")

        self._config.setdefault(category, {"active_id": None, "configs": []})
        self._config[category]["configs"].append(new_cfg)

        # 如果是第一个配置，自动激活
        if not self._config[category].get("active_id"):
            self._config[category]["active_id"] = config_id

        self._save()
        return new_cfg

    def update(self, category: str, config_id: str, config: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """更新配置项。api_key 为空字符串则保留原值。"""
        if category not in CATEGORIES:
            raise ValueError(f"未知类别: {category}")

        cat_data = self._config.setdefault(category, {"active_id": None, "configs": []})
        for cfg in cat_data["configs"]:
            if cfg["id"] == config_id:
                for field in PROVIDER_SCHEMAS[category]["fields"]:
                    if field in config:
                        # api_key 留空则不修改
                        if field == "api_key" and not config[field]:
                            continue
                        cfg[field] = config[field]
                self._save()
                return dict(cfg)
        return None

    def delete(self, category: str, config_id: str) -> bool:
        """删除配置项。"""
        if category not in CATEGORIES:
            raise ValueError(f"未知类别: {category}")

        cat_data = self._config.get(category, {})
        configs = cat_data.get("configs", [])
        cat_data["configs"] = [c for c in configs if c["id"] != config_id]

        # 如果删除的是激活项，自动切换到第一个
        if cat_data.get("active_id") == config_id:
            cat_data["active_id"] = cat_data["configs"][0]["id"] if cat_data["configs"] else None

        self._save()
        return True

    def activate(self, category: str, config_id: str) -> bool:
        """激活某个配置项。"""
        if category not in CATEGORIES:
            raise ValueError(f"未知类别: {category}")

        cat_data = self._config.get(category, {})
        ids = [c["id"] for c in cat_data.get("configs", [])]
        if config_id not in ids:
            return False
        cat_data["active_id"] = config_id
        self._save()
        return True


# 全局单例
def get_manager() -> ModelConfigManager:
    return ModelConfigManager()
