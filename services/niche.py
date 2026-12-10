from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List

from services.models import AnalysisResult, HotTitleItem


@dataclass(frozen=True)
class NicheFactor:
    key: str
    label: str
    angle_name: str
    prompt_hint: str
    keywords: List[str] = field(default_factory=list)


NICHE_FACTORS: Dict[str, NicheFactor] = {
    "movie": NicheFactor(
        key="movie",
        label="影视爽剧",
        angle_name="影视爽剧解说",
        prompt_hint="突出高能反转、名场面压迫感、高分口碑背书与三分钟速看节奏",
        keywords=["高能名场面", "极致反转", "三分钟速看", "口碑神作"],
    ),
    "society": NicheFactor(
        key="society",
        label="社会议题",
        angle_name="社会人文思辨",
        prompt_hint="提炼现实映射、人性/规则博弈、普世痛点与强评论站队讨论点",
        keywords=["人性博弈", "现实映射", "规则困境", "全网热议"],
    ),
    "comedy": NicheFactor(
        key="comedy",
        label="搞笑整活",
        angle_name="整活玩梗向",
        prompt_hint="挖掘反差笑点、抽象名台词、弹幕热梗与轻松下饭的吐槽视角",
        keywords=["离谱反差", "笑到失声", "弹幕玩梗", "电子榨菜"],
    ),
    "business": NicheFactor(
        key="business",
        label="商业科普",
        angle_name="商业逻辑拆解",
        prompt_hint="聚焦制作成本、流量算法密码、幕后工业体系与硬核数字反差",
        keywords=["千万级投入", "流量密码", "幕后拆解", "工业天花板"],
    ),
    "persona": NicheFactor(
        key="persona",
        label="人设安利",
        angle_name="人物魅力安利",
        prompt_hint="放大主角反差气质、养成系逆袭成长线、氛围感高光与粉丝情感代偿",
        keywords=["人设封神", "逆袭高光", "反差魅力", "情绪代偿"],
    ),
    "challenge": NicheFactor(
        key="challenge",
        label="极限挑战",
        angle_name="极限生存悬念",
        prompt_hint="强化高额奖惩赌注、残酷淘汰赛制、倒计时压迫感与最终胜负悬念",
        keywords=["残酷淘汰", "终局悬念", "极限挑战", "心跳拉满"],
    ),
    "career": NicheFactor(
        key="career",
        label="职场认知",
        angle_name="职场破局视角",
        prompt_hint="将剧情或事件转化为普通人职场反击、向上管理、破局思维与认知升级",
        keywords=["普通人破局", "职场反击", "认知觉醒", "向上博弈"],
    ),
}


def build_niche_prompt_addon(selected_keys: List[str]) -> str:
    """Build an optional prompt appendix instructing the LLM to diversify hot_titles by niche."""
    valid = [NICHE_FACTORS[k] for k in selected_keys if k in NICHE_FACTORS]
    if not valid:
        return ""
    lines = [
        "\n\n【附加要求：热搜标题分区影响因子】",
        "在生成第 04 节标题与第 05 节 `hot_titles`（5 条）时，请务必融合以下选定内容分区的影响因子，确保 5 条标题风格明显多元化、不要同质化：",
    ]
    for nf in valid:
        lines.append(f"- 【{nf.label}】({nf.angle_name})：{nf.prompt_hint}；可结合流量词：{'/'.join(nf.keywords)}")
    return "\n".join(lines)


def _synthesize_niche_title(res: AnalysisResult, nf: NicheFactor) -> HotTitleItem:
    """Generate a tailored domestic remix title for a specific niche factor from video context."""
    meta = res.metadata
    top_kws = list((res.word_cloud or {}).keys())
    k1 = top_kws[0] if len(top_kws) > 0 else "高能反转"
    k2 = top_kws[1] if len(top_kws) > 1 else "全网热议"
    k3 = top_kws[2] if len(top_kws) > 2 else "神级细节"
    subject = (meta.title or "这部爆款长视频").strip()
    # Keep concise subject anchor
    if "铁拳教育" in subject:
        short_sub = "《铁拳教育》"
        core_scene = "硬核老师整顿校园霸凌"
        scale_num = "494万"
    elif "Squid Game" in subject or "MrBeast" in (meta.author or ""):
        short_sub = "真人版《鱿鱼游戏》"
        core_scene = "2500万实景456人抢330万现金"
        scale_num = "9.9亿"
    else:
        short_sub = f"《{subject[:14]}》"
        core_scene = f"{k1}与{k2}"
        scale_num = f"{meta.views // 10000}万" if meta.views >= 10000 else "全网热议"

    templates = {
        "movie": (
            f"一集封神！{short_sub}凭什么狂揽{scale_num}播放？3分钟高能剪辑带你直击{core_scene}！",
            [k1, "三分钟速看", "高能名场面", k2],
            96,
        ),
        "society": (
            f"当规则失效时我们究竟在期待什么？借{short_sub}看透{k1}背后的现实人性博弈！",
            ["现实人性", k1, "社会议题", "引发站队"],
            95,
        ),
        "comedy": (
            f"哈哈哈哈真敢拍啊！{short_sub}这波「{k1}」操作离谱到弹幕刷屏，年度最强电子榨菜！",
            ["离谱反差", k1, "弹幕玩梗", "下饭神片"],
            91,
        ),
        "business": (
            f"狂揽{scale_num}播放的底层逻辑：拆解{short_sub}如何靠「{k1}+{k3}」做到零废话留存！",
            ["流量密码", "商业拆解", k1, k3],
            94,
        ),
        "persona": (
            f"这主角气场直接封神！从被低估到全场掌控，{short_sub}这段反差高光看一次爽一次！",
            ["人设封神", "反差魅力", k1, "高光混剪"],
            92,
        ),
        "challenge": (
            f"全员淘汰、赌注拉满！{short_sub}「{core_scene}」把压迫感拉到极致，最后反转太窒息！",
            ["残酷淘汰", "终局反转", k1, "心跳拉满"],
            93,
        ),
        "career": (
            f"普通人看懂少走三年弯路：从{short_sub}的{k2}里，拆出3条顶级破局思维！",
            ["普通人破局", "认知升级", k2, "职场思维"],
            89,
        ),
    }

    title_str, kws, base_score = templates.get(
        nf.key,
        (f"{short_sub}深度二创切入：{core_scene}背后的爆款密码！", [k1, k2, nf.label], 90),
    )
    return HotTitleItem(
        rank=1,
        title=title_str,
        angle=nf.angle_name,
        keywords=kws[:4],
        tag="热",
        heat_score=base_score,
    )


def diversify_hot_titles(res: AnalysisResult, selected_keys: List[str]) -> List[HotTitleItem]:
    """
    When optional niche influence factors are selected, blend tailored niche titles
    with the original top titles so the leaderboard becomes genuinely diversified
    across chosen categories without losing the video's #1 core hook.
    """
    base_items = [
        HotTitleItem(
            rank=item.rank,
            title=item.title,
            angle=item.angle,
            keywords=list(item.keywords),
            tag=item.tag,
            heat_score=item.heat_score,
        )
        for item in (res.hot_titles or [])
    ]

    valid_niches = [NICHE_FACTORS[k] for k in selected_keys if k in NICHE_FACTORS]
    if not valid_niches:
        return base_items

    # Keep top core titles + inject diversified niche-driven titles up to 5 total
    niche_items = [_synthesize_niche_title(res, nf) for nf in valid_niches[:3]]

    # Interleave: preserve #1 original anchor if available, then niche-diversified angles, then remaining originals
    merged: List[HotTitleItem] = []
    if base_items:
        merged.append(base_items[0])
    merged.extend(niche_items)
    for item in base_items[1:]:
        if len(merged) >= 5:
            break
        if all(item.title != existing.title for existing in merged):
            merged.append(item)

    merged = merged[:5]
    tags_order = ["爆", "沸", "热", "热", "新"]
    for idx, item in enumerate(merged):
        item.rank = idx + 1
        item.tag = tags_order[min(idx, len(tags_order) - 1)]
        item.heat_score = max(82, min(99, 98 - idx * 3))
    return merged
