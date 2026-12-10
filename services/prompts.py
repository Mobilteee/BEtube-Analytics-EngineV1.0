from __future__ import annotations

import os
import re
from typing import Dict, Tuple

PROMPTS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "prompts")

TEMPLATE_FILES: Dict[str, str] = {
    "bilibili": "Mobiliteee_B站视频审计方法论_V1.txt",
    "youtube": "Mobiliteee_YouTube 视频审计方法论_V1.txt",
    "default": "system_prompt.txt",
}

TEMPLATE_LABELS: Dict[str, str] = {
    "auto": "🤖 自动识别平台（推荐）",
    "bilibili": "📺 B站长视频审计方法论 V1",
    "youtube": "🌐 YouTube 出海反向审计 V1",
    "custom": "✍️ 自定义 Prompt 模板",
}


def extract_video_url(raw_text: str) -> str:
    """
    Extract a clean Bilibili or YouTube URL (or bare BV id) from messy share text,
    e.g. '【一集封神！】 https://b23.tv/abc123 复制打开' -> 'https://b23.tv/abc123'.
    """
    text = (raw_text or "").strip()
    if not text:
        return ""

    # 1. Extract first http(s) URL from arbitrary copied share text
    url_match = re.search(r"https?://[^\s\u4e00-\u9fff\"'<>，。！？、）】]+", text)
    if url_match:
        return url_match.group(0).rstrip(".,;:!?)】》")

    # 2. Match bare domain without scheme (e.g. www.bilibili.com/video/BV..., youtu.be/...)
    bare_match = re.search(
        r"(?:www\.|m\.)?(?:bilibili\.com|b23\.tv|youtube\.com|youtu\.be)/[^\s\u4e00-\u9fff\"'<>，。！？、）】]+",
        text,
        re.IGNORECASE,
    )
    if bare_match:
        return "https://" + bare_match.group(0).rstrip(".,;:!?)】》")

    # 3. Match bare BV id
    bv_match = re.search(r"\b(BV[a-zA-Z0-9]{8,})\b", text)
    if bv_match:
        return f"https://www.bilibili.com/video/{bv_match.group(1)}"

    return text


def detect_platform(url: str) -> str:
    """Detect source video platform from URL or share text."""
    cleaned = extract_video_url(url)
    u = cleaned.lower()
    if not u:
        return "manual"
    if any(host in u for host in ("bilibili.com", "b23.tv", "bili2233.cn")) or u.startswith("bv"):
        return "bilibili"
    if any(host in u for host in ("youtube.com", "youtu.be", "youtube-nocookie.com")):
        return "youtube"
    return "manual"


def load_prompt_template(mode: str, detected_platform: str = "youtube", custom_prompt: str = "") -> Tuple[str, str]:
    """
    Return `(prompt_text, resolved_template_label)` based on user selection and detected platform.
    """
    if mode == "custom":
        cleaned = (custom_prompt or "").strip()
        if cleaned:
            return cleaned, "自定义 Prompt 模板"
        mode = "auto"

    resolved_key = detected_platform if mode == "auto" else mode
    if resolved_key not in ("bilibili", "youtube"):
        resolved_key = "default"

    filename = TEMPLATE_FILES.get(resolved_key, TEMPLATE_FILES["default"])
    filepath = os.path.join(PROMPTS_DIR, filename)

    try:
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read().strip()
    except OSError:
        content = "请基于提供的视频数据、字幕文案和评论区样本，输出结构化内容审计报告，并在末尾附上标准 JSON 可视化数据。"

    label_map = {
        "bilibili": "Mobiliteee B站长视频审计方法论 V1",
        "youtube": "Mobiliteee YouTube 出海审计方法论 V1",
        "default": "Mobiliteee 综合长视频审计模板",
    }
    return content, label_map.get(resolved_key, "Mobiliteee 审计模板")
