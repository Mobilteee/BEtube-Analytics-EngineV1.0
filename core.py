"""Backward-compatible entry point delegating to services.analyzer."""
from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from services.analyzer import run_dify_analysis
from services.models import ComputedMetrics, VideoMetadata


def analyze_content(
    api_key: str,
    api_provider: str,
    video_data: str,
    transcript: str,
    comments: str,
    system_prompt: str,
    custom_base_url: Optional[str] = None,
    custom_model_name: Optional[str] = None,
) -> Tuple[str, Optional[Dict[str, Any]]]:
    result = run_dify_analysis(
        api_key=api_key,
        video_data=video_data,
        transcript=transcript,
        comments=comments,
        system_prompt=system_prompt,
        metadata=VideoMetadata(platform="manual"),
        metrics=ComputedMetrics(),
        template_name=api_provider or "Dify 中台",
        dify_base_url=custom_base_url or "https://api.dify.ai/v1",
        api_mode="chat_blocking",
    )
    viz_json = {
        "radar_chart": result.radar_chart,
        "word_cloud": {"keywords": result.word_cloud or {}},
    }
    return result.raw_markdown, viz_json
