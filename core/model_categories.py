"""根据模型名称推断可用于项目模型选择的能力类别。"""
from __future__ import annotations

from typing import Iterable, List


def infer_model_categories(model: str) -> List[str]:
    name = (model or "").lower()
    if not name:
        return []

    # 这些模型不属于四类生成能力，避免作为文本模型出现在下拉框中。
    if any(token in name for token in ("embedding", "rerank", "-asr", "asr-", "intent-detect")):
        return []

    if "image" in name:
        return ["image"]
    if any(token in name for token in ("-t2v", "-i2v", "video")):
        return ["video"]
    # 万相视频模型常用 wanx-t2v / wan2.1-t2v-plus 等命名。
    if "wan" in name and "image" not in name:
        return ["video"]
    if "tts" in name or "speech" in name:
        return ["tts"]
    return ["llm"]


def model_categories(
    model: str,
    provider_categories: Iterable[str],
    explicit: Iterable[str] | None = None,
) -> List[str]:
    """优先使用保存的分类，否则按模型名推断，未知名称默认文本。"""
    allowed = set(provider_categories or [])
    saved = [category for category in (explicit or []) if category in {"llm", "image", "video", "tts"}]
    if saved:
        return saved
    return [category for category in infer_model_categories(model) if category in allowed]
