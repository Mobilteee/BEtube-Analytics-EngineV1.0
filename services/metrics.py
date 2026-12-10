from __future__ import annotations

import re
from collections import Counter
from typing import Dict, List

from services.models import ComputedMetrics, VideoMetadata


_STOPWORDS = {
    "的", "了", "是", "我", "你", "他", "她", "它", "们", "这", "那", "就", "都", "也",
    "在", "有", "和", "不", "人", "说", "看", "真", "好", "啊", "吧", "吗", "呢", "哈",
    "哈哈", "哈哈哈", "就是", "真的", "一个", "什么", "怎么", "为什么", "感觉", "觉得",
    "视频", "这个", "那个", "一下", "出来", "可以", "没有", "还是", "但是", "因为", "所以",
    "the", "and", "for", "that", "this", "with", "you", "are", "was", "have", "from",
    "they", "will", "just", "like", "what", "when", "your", "about", "been", "she", "her",
    "his", "not", "but", "all", "can", "out", "one", "really", "very", "too", "here",
}


def format_number(n: int) -> str:
    if n >= 100_000_000:
        return f"{n / 100_000_000:.2f}亿"
    if n >= 10_000:
        return f"{n / 10_000:.1f}万"
    return f"{n:,}"


def format_duration(seconds: int) -> str:
    if seconds <= 0:
        return "--:--"
    hours, rem = divmod(seconds, 3600)
    mins, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours:d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def compute_metrics(meta: VideoMetadata) -> ComputedMetrics:
    """Deterministically compute video funnel ratios and anomaly signals in Python."""
    m = ComputedMetrics()
    views = max(meta.views, 0)
    if views <= 0:
        return m

    m.like_rate = (meta.likes / views) * 100.0
    m.comment_rate = (meta.comments_count / views) * 100.0

    if meta.platform == "bilibili":
        m.triple_rate = ((meta.coins + meta.favorites) / views) * 100.0
        m.danmaku_per_1k_views = (meta.danmaku_count / views) * 1000.0
        if meta.duration_sec > 0:
            m.danmaku_density = meta.danmaku_count / (meta.duration_sec / 60.0)
        m.engagement_rate = ((meta.likes + meta.comments_count + meta.danmaku_count) / views) * 100.0

        # Bilibili benchmark grading
        if m.like_rate >= 5.0:
            m.like_health = "极佳 (强爆款信号)"
        elif m.like_rate >= 2.0:
            m.like_health = "中上 (达标)"
        else:
            m.like_health = "偏低 (泛流居多)"

        if m.triple_rate >= 3.0:
            m.triple_health = "高收藏/硬核认可"
        elif m.triple_rate >= 1.0:
            m.triple_health = "常规健康"
        else:
            m.triple_health = "偏低 (快餐消费为主)"

        if m.engagement_rate >= 6.0:
            m.engagement_health = "高粘性互动池"
        elif m.engagement_rate >= 2.5:
            m.engagement_health = "良性互动"
        else:
            m.engagement_health = "弱互动 (被动推荐流)"

        # Anomaly checks
        if views >= 500_000 and m.comment_rate < 0.02:
            m.anomaly_flags.append("高播放极低评论比（被动推流/缺乏争议钩子或存在流量注水疑点）")
        if views >= 100_000 and meta.danmaku_count > 0 and m.danmaku_per_1k_views < 0.5:
            m.anomaly_flags.append("弹幕密度异常偏低（千播不足 0.5 条）")
        if meta.likes > 0 and meta.coins == 0 and meta.favorites == 0 and views > 50_000:
            m.anomaly_flags.append("投币与收藏数据缺失或偏低")
    else:
        m.engagement_rate = ((meta.likes + meta.comments_count) / views) * 100.0

        # YouTube benchmark grading (scale-aware: 100M+ global viral videos naturally have diluted ratios)
        if views >= 100_000_000:
            m.like_health = "亿级全球现象爆款" if m.like_rate >= 1.8 else "亿级泛娱乐大盘"
            m.engagement_health = "超高讨论大盘池" if meta.comments_count >= 200_000 else "全球公域长尾"
        else:
            if m.like_rate >= 6.0:
                m.like_health = "病毒级核心粉"
            elif m.like_rate >= 3.0:
                m.like_health = "健康强势"
            else:
                m.like_health = "泛娱乐大盘"

            if m.engagement_rate >= 7.0:
                m.engagement_health = "超高情绪燃料"
            elif m.engagement_rate >= 3.5:
                m.engagement_health = "良性互动"
            else:
                m.engagement_health = "被动观看为主"

        if views >= 100_000 and m.comment_rate < 0.05 and meta.comments_count < 10_000:
            m.anomaly_flags.append("评论互动率偏低（低于 0.05%），评论区话题度不足")

    return m


def clean_srt_content(raw_text: str, max_chars: int = 18000) -> str:
    """
    Convert raw SRT subtitle text into compact timestamped lines `[MM:SS] text`.
    If text is already plain text, gently trims excessive whitespace and caps length
    with smart head + middle + tail sampling so LLM keeps Hook, Climax, and Ending.
    """
    text = raw_text.replace("\r\n", "\n").strip()
    if not text:
        return ""

    # Detect SRT timestamp pattern: 00:01:23,450 --> 00:01:25,000
    srt_block_pattern = re.compile(
        r"(?:\d+\n)?(\d{2}:\d{2}:\d{2})[,\.]\d{3}\s*-->\s*\d{2}:\d{2}:\d{2}[,\.]\d{3}\n(.*?)(?=\n\n|\Z)",
        re.DOTALL,
    )
    matches = srt_block_pattern.findall(text)
    if matches:
        compact_lines: List[str] = []
        last_ts = ""
        for ts_hms, body in matches:
            cleaned_body = re.sub(r"<[^>]+>", "", body).replace("\n", " ").strip()
            if not cleaned_body:
                continue
            hh, mm, ss = ts_hms.split(":")
            ts_short = f"{int(hh) * 60 + int(mm):02d}:{ss}"
            # Avoid printing duplicate timestamps every second for readability
            if ts_short != last_ts:
                compact_lines.append(f"[{ts_short}] {cleaned_body}")
                last_ts = ts_short
            else:
                compact_lines.append(cleaned_body)
        text = "\n".join(compact_lines)

    if len(text) <= max_chars:
        return text

    # Smart 3-segment sampling (preserve First 30s Hook, middle climax, and ending)
    head_len = int(max_chars * 0.45)
    mid_len = int(max_chars * 0.30)
    tail_len = max_chars - head_len - mid_len
    mid_start = max(head_len, (len(text) - mid_len) // 2)

    return (
        text[:head_len].rstrip()
        + "\n\n... [系统已按首/中/尾智能压缩超长字幕，保留核心时间戳] ...\n\n"
        + text[mid_start : mid_start + mid_len].strip()
        + "\n\n... [省略过渡段] ...\n\n"
        + text[-tail_len:].lstrip()
    )


def extract_fallback_keywords(comments_text: str, transcript_text: str = "", top_n: int = 15) -> Dict[str, int]:
    """Local zero-dependency keyword frequency extractor used if LLM omits valid JSON."""
    combined = f"{comments_text}\n{transcript_text[:4000]}"
    # Extract 2-4 char Chinese tokens and 3+ char English words
    zh_tokens = re.findall(r"[\u4e00-\u9fff]{2,4}", combined)
    en_tokens = [w.lower() for w in re.findall(r"[A-Za-z]{3,16}", combined)]

    counts = Counter()
    for tok in zh_tokens + en_tokens:
        if tok not in _STOPWORDS and not tok.isdigit():
            counts[tok] += 1

    most_common = counts.most_common(top_n)
    if not most_common:
        return {"情绪共鸣": 90, "叙事节奏": 80, "高能切片": 70, "评论热梗": 60, "本土重构": 50}

    max_cnt = most_common[0][1]
    return {
        word: max(20, int((cnt / max_cnt) * 100))
        for word, cnt in most_common
    }
