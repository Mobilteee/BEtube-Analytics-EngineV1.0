from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class DanmakuPeak:
    """A single time bucket for danmaku / energy curve visualization."""
    time_sec: int
    label: str
    count: int
    sample_texts: List[str] = field(default_factory=list)


@dataclass
class VideoMetadata:
    platform: str = "unknown"  # "bilibili" | "youtube" | "manual"
    video_id: str = ""
    url: str = ""
    title: str = ""
    author: str = ""
    category: str = ""
    cover_url: str = ""
    duration_sec: int = 0
    views: int = 0
    likes: int = 0
    comments_count: int = 0
    coins: int = 0
    favorites: int = 0
    shares: int = 0
    danmaku_count: int = 0
    description: str = ""
    danmaku_timeline: List[DanmakuPeak] = field(default_factory=list)


@dataclass
class ComputedMetrics:
    like_rate: float = 0.0           # likes / views (%)
    comment_rate: float = 0.0        # comments / views (%)
    engagement_rate: float = 0.0     # (likes + comments + ...) / views (%)
    triple_rate: float = 0.0         # Bilibili: (coin + fav) / views (%)
    danmaku_density: float = 0.0     # Bilibili: danmaku per minute of video or per 1k views
    danmaku_per_1k_views: float = 0.0
    like_health: str = "常规"
    engagement_health: str = "常规"
    triple_health: str = "常规"
    anomaly_flags: List[str] = field(default_factory=list)

    def to_prompt_block(self, meta: VideoMetadata) -> str:
        lines = [
            "【Python 精确预计算指标（请直接引用，勿自行重算）】",
            f"- 平台：{meta.platform.upper()}",
            f"- 视频标题：{meta.title or '未提供'}",
        ]
        if meta.author:
            lines.append(f"- 创作者/UP主：{meta.author}")
        if meta.category:
            lines.append(f"- 分区/标签：{meta.category}")
        if meta.duration_sec > 0:
            mins, secs = divmod(meta.duration_sec, 60)
            lines.append(f"- 视频时长：{mins:02d}:{secs:02d} ({meta.duration_sec}秒)")

        lines.extend([
            f"- 播放量：{meta.views:,}",
            f"- 点赞数：{meta.likes:,}（点赞率：{self.like_rate:.2f}%，评级：{self.like_health}）",
            f"- 评论数：{meta.comments_count:,}（评论率：{self.comment_rate:.3f}%）",
        ])

        if meta.platform == "bilibili":
            lines.extend([
                f"- 投币数：{meta.coins:,} | 收藏数：{meta.favorites:,} | 转发数：{meta.shares:,}",
                f"- 弹幕总数：{meta.danmaku_count:,}（千播弹幕密度：{self.danmaku_per_1k_views:.2f} 条/千播）",
                f"- 投币+收藏转化率：{self.triple_rate:.2f}%（评级：{self.triple_health}）",
                f"- 综合互动率（点赞+评论+弹幕/播放）：{self.engagement_rate:.2f}%（评级：{self.engagement_health}）",
            ])
        else:
            lines.append(
                f"- 综合互动率（点赞+评论/播放）：{self.engagement_rate:.2f}%（评级：{self.engagement_health}）"
            )

        if self.anomaly_flags:
            lines.append(f"- ⚠️ 系统初筛异常信号：{'；'.join(self.anomaly_flags)}")

        if meta.danmaku_timeline:
            top_peaks = sorted(meta.danmaku_timeline, key=lambda p: p.count, reverse=True)[:5]
            peak_str = "；".join(
                f"{p.label}（{p.count}条弹幕，代表词：{'/'.join(p.sample_texts[:2]) or '高频互动'}）"
                for p in top_peaks
                if p.count > 0
            )
            if peak_str:
                lines.append(f"- 🔥 真实弹幕高能波峰时间戳：{peak_str}")

        return "\n".join(lines)


@dataclass
class FetchedVideoData:
    success: bool
    message: str
    metadata: VideoMetadata = field(default_factory=VideoMetadata)
    metrics: ComputedMetrics = field(default_factory=ComputedMetrics)
    data_text: str = ""
    transcript_text: str = ""
    comments_text: str = ""
    warnings: List[str] = field(default_factory=list)
    used_fallback_transcript: bool = False


@dataclass
class HotTitleItem:
    """Single ranked domestic remix title entry for the Weibo Hot Search board."""
    rank: int
    title: str
    angle: str = "爆款切入"
    keywords: List[str] = field(default_factory=list)
    tag: str = "热"          # "爆" | "沸" | "热" | "新"
    heat_score: int = 85     # 0-100 viral potential index


@dataclass
class AnalysisResult:
    id: str
    created_at: str
    platform: str
    template_name: str
    metadata: VideoMetadata
    metrics: ComputedMetrics
    raw_markdown: str
    sections: Dict[str, str] = field(default_factory=dict)
    radar_chart: Optional[Dict[str, Any]] = None
    word_cloud: Optional[Dict[str, int]] = None
    extracted_titles: List[str] = field(default_factory=list)
    hot_titles: List[HotTitleItem] = field(default_factory=list)
    used_fallback_viz: bool = False
    is_demo: bool = False
    cached: bool = False
