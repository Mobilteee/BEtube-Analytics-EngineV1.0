from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List

from services.models import AnalysisResult, HotTitleItem


@dataclass
class ClipCue:
    """An executable editing timestamp extracted from the audit report or danmaku peaks."""
    timecode: str
    role: str
    role_color: str   # "rose" | "cyan" | "violet"
    summary: str
    suggested_caption: str


@dataclass
class PlatformPlan:
    platform: str
    badge_color: str
    format_spec: str
    cover_formula: str
    pinned_comment: str
    hashtags: List[str] = field(default_factory=list)


def extract_clip_cues(res: AnalysisResult) -> List[ClipCue]:
    """
    Automatically extract actionable editing timestamps from Sections 01 & 04
    (plus Bilibili danmaku peaks if present) so creators get an immediate shot list.
    """
    cues: List[ClipCue] = []
    seen_tc = set()

    # Search in Section 01 (AVD Boosters) and Section 04 (Golden 3s Hook)
    search_sources = [
        ("黄金3秒首帧", "rose", res.sections.get("04", "")),
        ("高能留存节点", "cyan", res.sections.get("01", "")),
    ]
    if not res.sections:
        search_sources = [("高能切片", "cyan", res.raw_markdown)]

    # Match patterns like: 03:20 - 04:10, 00:00-01:15, 19:10 - 19:20, 15:30
    tc_pat = re.compile(r"(\d{1,2}:\d{2}(?:\s*[-–~]\s*\d{1,2}:\d{2})?)")

    for default_role, color, text in search_sources:
        for raw_line in text.splitlines():
            line = raw_line.strip().lstrip("-*•0123456789. ").replace("**", "")
            if not line:
                continue
            m = tc_pat.search(line)
            if not m:
                continue
            tc = re.sub(r"\s*[-–~]\s*", " - ", m.group(1).strip())
            if tc in seen_tc:
                continue
            seen_tc.add(tc)

            # Determine role tag from context
            role = default_role
            r_color = color
            if any(k in line for k in ("黄金", "首帧", "3秒", "Hook", "开篇")):
                role, r_color = "黄金3秒首帧", "rose"
            elif any(k in line for k in ("终局", "夺冠", "审判", "峰值", "最高", "反转", "泪点")):
                role, r_color = "情绪/争议爆点", "violet"

            # Extract quoted caption if present
            quote_m = re.search(r"[“\"]([^”\"]{6,48})[”\"]", line)
            caption = quote_m.group(1).strip("* ") if quote_m else ""

            # Clean summary by removing leading timestamp prefix
            summary = re.sub(r"^[^：:]{0,28}[：:]\s*", "", line).strip()
            if len(summary) < 12:
                summary = line
            if len(summary) > 105:
                summary = summary[:103].rstrip("，。；、 ") + "…"

            if not caption:
                top_kw = list((res.word_cloud or {}).keys())[:2]
                kw_hint = " · ".join(top_kw) if top_kw else "全程高能"
                caption = f"字幕卡点建议：放大「{kw_hint}」情绪字幕 + 0.8x 慢放定格"

            cues.append(
                ClipCue(
                    timecode=tc,
                    role=role,
                    role_color=r_color,
                    summary=summary,
                    suggested_caption=caption,
                )
            )
            if len(cues) >= 6:
                break
        if len(cues) >= 6:
            break

    # Supplement from real Bilibili danmaku peaks if fewer than 3 cues found
    if len(cues) < 3 and res.metadata.danmaku_timeline:
        top_peaks = sorted(res.metadata.danmaku_timeline, key=lambda p: p.count, reverse=True)[:4]
        for p in top_peaks:
            if p.count <= 0 or p.label in seen_tc:
                continue
            seen_tc.add(p.label)
            sample = " / ".join(p.sample_texts[:3]) or "弹幕密集刷屏"
            cues.append(
                ClipCue(
                    timecode=p.label,
                    role="弹幕波峰实测",
                    role_color="violet",
                    summary=f"该时间点聚合 {p.count} 条弹幕，高频词：{sample}",
                    suggested_caption=f"建议保留原声并高亮弹幕热词「{p.sample_texts[0] if p.sample_texts else '高能'}」",
                )
            )

    return cues[:5]


def generate_remix_script(
    res: AnalysisResult,
    selected_title: HotTitleItem,
    target_platform: str,
) -> Dict[str, str]:
    """
    Assemble an immediate, ready-to-shoot 4-beat domestic remix script
    from the chosen Hot Search title, top keywords, and extracted clip cues.
    """
    cues = extract_clip_cues(res)
    hook_cue = cues[0] if cues else None
    climax_cue = cues[1] if len(cues) > 1 else hook_cue

    kws = selected_title.keywords or list((res.word_cloud or {}).keys())[:4]
    kw_str = " / ".join(kws[:4])
    tags_line = " ".join(f"#{k}" for k in kws[:4])

    spec_map = {
        "抖音短视频（30-45秒）": {
            "pace": "极速卡点（前 3 秒零废话，每 4 秒切换一个视觉画面）",
            "opening": f"【00:00 - 00:03 黄金首帧】直接切入 {hook_cue.timecode if hook_cue else '全片最高能瞬间'} 画面定格，配大号黄白撞色花字：「{selected_title.title[:26]}」",
            "setup": f"【00:03 - 00:12 去符号化铺垫】不讲原片冗长背景，用 2 句大白话交代冲突核心，高频埋入关键词（{kw_str}），把海外/圈层设定翻译成人人秒懂的痛点。",
            "climax": f"【00:12 - 00:32 核心切片释放】切入 {climax_cue.timecode if climax_cue else '主高潮段落'}，配合重低音转场与情绪字幕放大反转瞬间，中途用画中画弹出实时进度/人数计数条。",
            "cta": f"【00:32 - 00:42 评论区钩子】在情绪最高点戛然而止，口播提问：“如果是你遇到这种情况，你会怎么选？评论区说出你的答案！”",
            "tags": f"{tags_line} #热门切片 #高能反转",
        },
        "B站中视频（3-5分钟深度解说）": {
            "pace": "强悬念开篇 + 沉浸式信息增量（保留人物细节与弹幕互动梗）",
            "opening": f"【00:00 - 00:15 前置悬念钩子】先倒放展示 {climax_cue.timecode if climax_cue else '终极名场面'} 5 秒静音高光，再切回标题立意：「{selected_title.title}」。",
            "setup": f"【00:15 - 01:10 认知降维建场】用 40 秒讲透原视频背后的核心看点与数据反差（结合关键词：{kw_str}），避免前奏科普过长导致滑走。",
            "climax": f"【01:10 - 03:30 分段高能拆解】按时间轴串讲关键节点（优先放大 {hook_cue.timecode if hook_cue else '首个爆点'} 与 {climax_cue.timecode if climax_cue else '终局爆点'}），穿插海外/原评论区神评翻译增强共鸣。",
            "cta": "【03:30 - 04:00 三连与弹幕锚点】抛出开放式社会议题投票，引导观众发弹幕站队 + 置顶评论补充彩蛋，拉高三连转化与评论率。",
            "tags": f"{tags_line} #深度解析 #影视/内容拆解 #B站精选",
        },
        "微信视频号（45-60秒公域传播）": {
            "pace": "情绪共鸣优先 + 强议题感（适配 25-45 岁熟人社交转发场景）",
            "opening": f"【00:00 - 00:04 议题直击】黑底白字/居中大字标题弹出：「{selected_title.title}」，直接抛出强烈情绪反差。",
            "setup": f"【00:04 - 00:20 痛点共鸣叙事】放慢语速使用沉稳旁白，重点围绕「{selected_title.angle}」与关键词（{kw_str}）建立代入感，让观众产生“转发给朋友看看”的冲动。",
            "climax": f"【00:20 - 00:48 核心画面佐证】截取 {hook_cue.timecode if hook_cue else '核心片段'} 完整呈现冲突与结果，配大字双行字幕方便中老年及静音用户阅读。",
            "cta": "【00:48 - 00:58 转发引导】结尾字幕提示：“看到这里你有什么感想？点个推荐，转给身边的人一起聊聊。”",
            "tags": f"{tags_line} #社会热点 #深度思考",
        },
        "小红书（封面首图+60秒精华切片）": {
            "pace": "高颜值/强反差首图 + 清单式信息干货感",
            "opening": f"【封面首图设计】截取最具冲击力的定格帧，上方 3:4 排版压大字：「{selected_title.title[:22]}」，右下角贴亮色贴纸标出「{kws[0] if kws else '必看高能'}」。",
            "setup": f"【00:00 - 00:15 痛点切入】用第一人称分享语气开场（“刷到这个真的惊呆了…”），快速点出 {kw_str} 三个核心亮点。",
            "climax": f"【00:15 - 00:45 高光混剪】浓缩剪出 {hook_cue.timecode if hook_cue else '核心名场面'}，同步在正文笔记中附带文字版要点清单提高收藏率。",
            "cta": "【正文与评论互动】文末留悬念问题，引导“收藏慢慢看 / 评论区蹲后续”，提升小红书 CES 综合互动分。",
            "tags": f"{tags_line} #宝藏视频 #热点拆解 #内容灵感",
        },
    }

    chosen = spec_map.get(target_platform, spec_map["抖音短视频（30-45秒）"])
    copy_text = (
        f"【二创选题】{selected_title.title}\n"
        f"【目标平台】{target_platform} ｜ 切入角度：{selected_title.angle}\n"
        f"【侧重关键词】{kw_str}\n\n"
        f"{chosen['opening']}\n"
        f"{chosen['setup']}\n"
        f"{chosen['climax']}\n"
        f"{chosen['cta']}\n\n"
        f"【推荐标签】{chosen['tags']}"
    )
    return {**chosen, "copy_text": copy_text}


def build_platform_matrix(res: AnalysisResult) -> List[PlatformPlan]:
    """Generate a tailored 4-platform Chinese distribution matrix based on video metrics."""
    top_kws = list((res.word_cloud or {}).keys())[:6]
    kw1 = top_kws[0] if len(top_kws) > 0 else "高能名场面"
    kw2 = top_kws[1] if len(top_kws) > 1 else "强反转"
    kw3 = top_kws[2] if len(top_kws) > 2 else "情绪共鸣"
    kw4 = top_kws[3] if len(top_kws) > 3 else "热议话题"

    low_comment = res.metrics.comment_rate < 0.08
    comment_tip = (
        "原片评论率偏低，务必在置顶评论埋“二选一站队题”强制拉互动！"
        if low_comment
        else "原片评论情绪极旺，直接搬运 2 条海外/原区高赞神评置顶引爆讨论。"
    )

    return [
        PlatformPlan(
            platform="抖音 · 爆款切片",
            badge_color="rose",
            format_spec="9:16 竖屏 · 35-45秒 · 前3秒高能前置",
            cover_formula=f"强对比定格画面 + 顶部黄字「{kw1}」+ 底部白字痛点悬念",
            pinned_comment=comment_tip,
            hashtags=[kw1, kw2, "黄金3秒"],
        ),
        PlatformPlan(
            platform="B站 · 深度二创",
            badge_color="cyan",
            format_spec="16:9 横屏 · 3-6分钟 · 高信息密度解说",
            cover_formula=f"人物特写/奇观全景 + 左侧大字反差数字 + 突出「{kw3}」",
            pinned_comment=f"置顶补充幕后彩蛋 + 发起「你站哪一边？」弹幕投票拉升三连。",
            hashtags=[kw1, kw3, kw4],
        ),
        PlatformPlan(
            platform="视频号 · 社交裂变",
            badge_color="violet",
            format_spec="3:4 / 9:16 · 50-70秒 · 双行大字幕",
            cover_formula=f"社会议题式大标题（去小众梗，聚焦「{kw2}」与普世情绪）",
            pinned_comment="结尾引导推荐与好友讨论，切忌过度快节奏喊叫配音。",
            hashtags=[kw2, kw4, "热点观察"],
        ),
        PlatformPlan(
            platform="小红书 · 收藏种草",
            badge_color="amber",
            format_spec="3:4 竖图/切片 · 45-60秒 + 图文清单正文",
            cover_formula=f"杂志感强反差首图 + 标签贴纸「{kw1} · 必看」",
            pinned_comment="正文整理 3 点核心高光时间线，最大化提升收藏与转发率。",
            hashtags=[kw1, kw3, "灵感拆解"],
        ),
    ]
