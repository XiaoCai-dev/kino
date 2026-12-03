"""模型供应商目录。

这是「设置 → 渠道配置 → 接口类型」下拉框的唯一数据源，前端通过
`GET /api/settings` 的 `provider_catalog` 字段拿到分组与默认值。

设计原则：
- 供应商（provider）只描述“接谁”，协议（protocol）才决定“怎么发请求”。
  目前内置两种协议族：`anthropic`（Messages API）与 `openai`（/chat/completions、
  /images/generations、/audio/speech、视频端点），另有 `comfyui` 与 `custom`。
- 一个供应商可以同时服务多类模型（文本/图片/视频/语音），用 categories 声明，
  前端据此提示“适用于”，后端据此推断工具实现。
- 默认 Base URL 只做填报便利，允许用户改；需要替换占位符的（如 Vertex）在 hint 里说明。
"""
from __future__ import annotations

from typing import Any, Dict, List

# 分组：顺序即前端下拉里的顺序
PROVIDER_GROUPS: List[Dict[str, str]] = [
    {"key": "anthropic_messages", "label": "Anthropic Messages 兼容接口"},
    {"key": "generation", "label": "生成模型接口（文本、图片、视频、语音）"},
    {"key": "custom", "label": "自定义"},
]

# 类别中文名（用于提示文案）
CATEGORY_NAMES = {
    "llm": "文本",
    "image": "图片",
    "video": "视频",
    "tts": "语音",
}

# 协议族中文名
PROTOCOL_LABELS = {
    "anthropic": "Anthropic Messages",
    "openai": "OpenAI 兼容",
    "comfyui": "ComfyUI",
    "custom": "自定义",
    "edge_tts": "Edge TTS",
}

# 旧版本已经存在的 provider 值，保持向后兼容
LEGACY_PROTOCOLS = {
    "openai_compatible": "openai",
    "anthropic": "anthropic",
    "agnes": "openai",
    "async_poll": "openai",
    "sync": "openai",
    "edge_tts": "edge_tts",
}

LEGACY_LABELS = {
    "openai_compatible": "OpenAI 兼容",
    "anthropic": "Anthropic (Claude)",
    "agnes": "Agnes",
    "async_poll": "通用异步轮询",
    "sync": "通用同步接口",
    "edge_tts": "Edge TTS",
}

_ALL = ["llm", "image", "video", "tts"]

# 供应商清单（顺序即展示顺序）
PROVIDERS: List[Dict[str, Any]] = [
    # ==================== Anthropic Messages 兼容 ====================
    {
        "id": "anthropic_official",
        "label": "Anthropic 官方",
        "group": "anthropic_messages",
        "protocol": "anthropic",
        "base_url": "https://api.anthropic.com",
        "categories": ["llm"],
        "hint": "Claude 原生 Messages 接口，需可访问海外网络",
    },
    {
        "id": "deepseek_anthropic",
        "label": "DeepSeek",
        "group": "anthropic_messages",
        "protocol": "anthropic",
        "base_url": "https://api.deepseek.com/anthropic",
        "categories": ["llm"],
        "hint": "DeepSeek 的 Anthropic 兼容端点，模型名用 deepseek-v4.1-flash 等",
    },
    {
        "id": "kimi_anthropic",
        "label": "Kimi",
        "group": "anthropic_messages",
        "protocol": "anthropic",
        "base_url": "https://api.moonshot.cn/anthropic",
        "categories": ["llm"],
        "hint": "国内站 api.moonshot.cn；海外站改为 https://api.moonshot.ai/anthropic",
    },
    {
        "id": "mimo_anthropic",
        "label": "小米 MiMo",
        "group": "anthropic_messages",
        "protocol": "anthropic",
        "base_url": "https://api.xiaomimimo.com/anthropic",
        "categories": ["llm"],
        "hint": "Token Plan 套餐请填 https://token-plan-cn.xiaomimimo.com/anthropic",
    },
    {
        "id": "zhipu_anthropic_cn",
        "label": "智谱 GLM（国内）",
        "group": "anthropic_messages",
        "protocol": "anthropic",
        "base_url": "https://open.bigmodel.cn/api/anthropic",
        "categories": ["llm"],
        "hint": "国内站；Coding Plan 的 Key 与普通 API Key 不通用",
    },
    {
        "id": "zhipu_anthropic_intl",
        "label": "智谱 GLM（国际）",
        "group": "anthropic_messages",
        "protocol": "anthropic",
        "base_url": "https://api.z.ai/api/anthropic",
        "categories": ["llm"],
        "hint": "国际站 api.z.ai",
    },
    {
        "id": "minimax_anthropic_cn",
        "label": "MiniMax（国内）",
        "group": "anthropic_messages",
        "protocol": "anthropic",
        "base_url": "https://api.minimaxi.com/anthropic",
        "categories": ["llm"],
        "hint": "国内站 api.minimaxi.com",
    },
    {
        "id": "minimax_anthropic_intl",
        "label": "MiniMax（国际）",
        "group": "anthropic_messages",
        "protocol": "anthropic",
        "base_url": "https://api.minimax.io/anthropic",
        "categories": ["llm"],
        "hint": "国际站 api.minimax.io",
    },
    {
        "id": "volc_coding_anthropic",
        "label": "火山方舟 Coding Plan",
        "group": "anthropic_messages",
        "protocol": "anthropic",
        "base_url": "https://ark.cn-beijing.volces.com/api/coding",
        "categories": ["llm"],
        "hint": "需用 Coding Plan 专属 API Key；OpenAI 协议地址是 .../api/coding/v3",
    },
    {
        "id": "volc_agent_anthropic",
        "label": "火山方舟 Agent Plan",
        "group": "anthropic_messages",
        "protocol": "anthropic",
        "base_url": "https://ark.cn-beijing.volces.com/api/plan",
        "categories": ["llm"],
        "hint": "需用 Agent Plan 专属 API Key；OpenAI 协议地址是 .../api/plan/v3",
    },
    {
        "id": "anthropic_gateway",
        "label": "自定义 Anthropic 兼容网关",
        "group": "anthropic_messages",
        "protocol": "anthropic",
        "base_url": "",
        "categories": ["llm"],
        "hint": "填网关根地址（如 https://your-gateway.com），不要带 /v1/messages",
    },
    # ==================== 生成模型接口 ====================
    {
        "id": "gemini_aistudio",
        "label": "Google Gemini AI Studio",
        "group": "generation",
        "protocol": "openai",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "categories": ["llm", "image"],
        "hint": "走 Gemini 的 OpenAI 兼容层；原生 v1beta 协议未接入",
    },
    {
        "id": "vertex_ai",
        "label": "Google Vertex AI",
        "group": "generation",
        "protocol": "openai",
        "base_url": "https://{region}-aiplatform.googleapis.com/v1/projects/{project}/locations/{region}/endpoints/openapi",
        "categories": ["llm", "image"],
        "hint": "把 {region}、{project} 替换成实际值；API Key 填访问令牌（Bearer）",
    },
    {
        "id": "volc_ark",
        "label": "火山方舟",
        "group": "generation",
        "protocol": "openai",
        "base_url": "https://ark.cn-beijing.volces.com/api/v3",
        "categories": ["llm", "image", "video", "tts"],
        "hint": "标准方舟 OpenAI 兼容接口，模型名填 Endpoint ID 或模型 ID",
    },
    {
        "id": "volc_agent",
        "label": "火山方舟 Agent Plan",
        "group": "generation",
        "protocol": "openai",
        "base_url": "https://ark.cn-beijing.volces.com/api/plan/v3",
        "categories": ["llm"],
        "hint": "Agent Plan 的 OpenAI 协议地址，需专属 API Key",
    },
    {
        "id": "grok",
        "label": "Grok",
        "group": "generation",
        "protocol": "openai",
        "base_url": "https://api.x.ai/v1",
        "categories": ["llm", "image"],
        "hint": "xAI 的 Grok 模型，OpenAI 兼容",
    },
    {
        "id": "openai",
        "label": "OpenAI",
        "group": "generation",
        "protocol": "openai",
        "base_url": "https://api.openai.com/v1",
        "categories": _ALL,
        "hint": "支持 /chat/completions、/images/generations、/audio/speech",
    },
    {
        "id": "vidu",
        "label": "Vidu",
        "group": "generation",
        "protocol": "openai",
        "base_url": "https://api.vidu.cn/ent/v2",
        "categories": ["video"],
        "hint": "海外站 https://api.vidu.com/ent/v2；视频创建路径按官方文档填在「参数」里",
    },
    {
        "id": "dashscope",
        "label": "阿里百炼",
        "group": "generation",
        "protocol": "openai",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "categories": _ALL,
        "hint": "国际站 https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
    },
    {
        "id": "minimax",
        "label": "MiniMax",
        "group": "generation",
        "protocol": "openai",
        "base_url": "https://api.minimaxi.com/v1",
        "categories": ["llm", "image", "video", "tts"],
        "hint": "国际站 https://api.minimax.io/v1",
    },
    {
        "id": "kling",
        "label": "可灵 Kling",
        "group": "generation",
        "protocol": "openai",
        "base_url": "https://api-beijing.klingai.com/v1",
        "categories": ["video"],
        "hint": "海外站 https://api.klingai.com/v1；鉴权用 AccessKey+SecretKey 签发的 JWT",
    },
    {
        "id": "agnes",
        "label": "Agnes",
        "group": "generation",
        "protocol": "openai",
        "base_url": "https://apihub.agnes-ai.com/v1",
        "categories": ["llm", "image", "video"],
        "hint": "Agnes 专用视频轮询逻辑（provider=agnes 时生效）",
    },
    {
        "id": "custom_openai",
        "label": "自定义供应商（OpenAI 兼容）",
        "group": "generation",
        "protocol": "openai",
        "base_url": "",
        "categories": _ALL,
        "hint": "任意兼容 /chat/completions、/images/generations 的服务或中转站",
    },
    {
        "id": "comfyui",
        "label": "ComfyUI",
        "group": "generation",
        "protocol": "comfyui",
        "base_url": "http://127.0.0.1:8188",
        "categories": ["image"],
        "hint": "ComfyUI 本身不是 OpenAI 接口，建议填 OpenAI 兼容网关地址；直连仅能拉取工作流",
    },
    {
        "id": "minimax_hailuo",
        "label": "MiniMax Hailuo（内置视频端点）",
        "group": "generation",
        "protocol": "openai",
        "base_url": "https://api.minimaxi.com/v1",
        "categories": ["video"],
        "hint": "内置视频端点定义，创建/轮询路径在模型「参数」里按官方文档调整",
    },
    {
        "id": "s2v",
        "label": "S2V（内置视频端点）",
        "group": "generation",
        "protocol": "openai",
        "base_url": "",
        "categories": ["video"],
        "hint": "内置视频端点定义，需手动填 Base URL 与创建/轮询路径",
    },
    {
        "id": "newapi",
        "label": "New API",
        "group": "generation",
        "protocol": "openai",
        "base_url": "",
        "categories": _ALL,
        "hint": "自建中转站，通常形如 https://your-newapi.com/v1",
    },
    {
        "id": "openrouter",
        "label": "OpenRouter",
        "group": "generation",
        "protocol": "openai",
        "base_url": "https://openrouter.ai/api/v1",
        "categories": ["llm", "image"],
        "hint": "模型名需带前缀，如 anthropic/claude-sonnet-4.5",
    },
    {
        "id": "xai",
        "label": "xAI",
        "group": "generation",
        "protocol": "openai",
        "base_url": "https://api.x.ai/v1",
        "categories": ["llm", "image"],
        "hint": "xAI 官方接口，与 Grok 同一端点",
    },
    {
        "id": "video_v2_generations",
        "label": "通用 /v2/video/generations",
        "group": "generation",
        "protocol": "openai",
        "base_url": "",
        "categories": ["video"],
        "hint": "Base URL 填到 /v2 之前；创建路径设为 /v2/video/generations，模式选「同步」",
    },
    # ==================== 自定义 ====================
    {
        "id": "custom",
        "label": "自定义供应商",
        "group": "custom",
        "protocol": "custom",
        "base_url": "",
        "categories": _ALL,
        "hint": "自己选协议（OpenAI 兼容 / Anthropic Messages）并填 Base URL，适配任意网关",
    },
]

PROVIDER_MAP: Dict[str, Dict[str, Any]] = {p["id"]: p for p in PROVIDERS}

# 自定义供应商可选的协议
CUSTOM_PROTOCOLS = ["openai", "anthropic", "comfyui"]


def protocol_of(provider_id: str, channel_protocol: str = "") -> str:
    """把供应商/旧版 provider 值归一化为协议族。

    自定义供应商（provider=custom）使用渠道上单独保存的 protocol 字段。
    """
    provider_id = (provider_id or "").strip()
    if provider_id == "custom":
        proto = (channel_protocol or "").strip()
        return proto if proto in CUSTOM_PROTOCOLS else "openai"
    if provider_id in LEGACY_PROTOCOLS:
        return LEGACY_PROTOCOLS[provider_id]
    spec = PROVIDER_MAP.get(provider_id)
    if not spec:
        return "openai"
    proto = spec.get("protocol", "openai")
    return proto if proto != "custom" else "openai"


def label_of(provider_id: str) -> str:
    """供应商显示名，未知值原样返回。"""
    spec = PROVIDER_MAP.get(provider_id)
    if spec:
        return spec["label"]
    return LEGACY_LABELS.get(provider_id, provider_id or "未指定")


def categories_of(provider_id: str) -> List[str]:
    spec = PROVIDER_MAP.get(provider_id)
    if not spec:
        return list(_ALL)
    return list(spec.get("categories") or [])


def catalog_payload() -> Dict[str, Any]:
    """给前端的目录数据：分组顺序 + 供应商扁平列表 + 协议选项。"""
    providers = []
    for spec in PROVIDERS:
        item = dict(spec)
        item["category_names"] = [CATEGORY_NAMES.get(c, c) for c in item.get("categories", [])]
        providers.append(item)
    return {
        "groups": PROVIDER_GROUPS,
        "providers": providers,
        "protocols": [
            {"value": p, "label": PROTOCOL_LABELS.get(p, p)} for p in CUSTOM_PROTOCOLS
        ],
        "legacy_map": LEGACY_PROTOCOLS,
    }
