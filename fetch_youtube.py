"""Backward-compatible entry point delegating to services.fetcher."""
from __future__ import annotations

from typing import Optional, Tuple

from services.fetcher import fetch_video_bundle


def fetch_video_info(url: str, cookie_path: Optional[str] = None) -> Tuple[bool, str, str, str]:
    bundle = fetch_video_bundle(url, cookie_path=cookie_path)
    if not bundle.success:
        return False, bundle.message, "", ""
    return True, bundle.data_text, bundle.transcript_text, bundle.comments_text
