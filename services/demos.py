from __future__ import annotations

from typing import Dict

from services.analyzer import (
    _extract_json_block,
    _validate_viz_payload,
    build_hot_titles_board,
    extract_recommended_titles,
    split_report_sections,
)
from services.metrics import compute_metrics
from services.models import AnalysisResult, DanmakuPeak, HotTitleItem, VideoMetadata


def _build_bilibili_demo() -> AnalysisResult:
    meta = VideoMetadata(
        platform="bilibili",
        video_id="BV1DajN6CECS",
        url="https://www.bilibili.com/video/BV1DajN6CECS/",
        title="一集封神！堪称艺术的复仇爽剧，深度解析《铁拳教育》P1",
        author="阿WAI 影视解说",
        category="影视杂谈 · 韩剧解说",
        cover_url="",
        duration_sec=1740,
        views=4_940_000,
        likes=101_000,
        comments_count=207,
        coins=18_500,
        favorites=42_000,
        shares=9_200,
        danmaku_count=3_120,
        description="2026现象级复仇爽剧《铁拳教育》P1深度解析，教权保护局硬核整顿校园霸凌。",
        danmaku_timeline=[
            DanmakuPeak(0, "00:00", 65, ["高能预警", "前排"]),
            DanmakuPeak(180, "03:00", 120, ["来了来了", "帅啊"]),
            DanmakuPeak(210, "03:30", 390, ["巴掌战神", "太爽了", "马东锡既视感"]),
            DanmakuPeak(390, "06:30", 285, ["当爹面打脸", "权力反转"]),
            DanmakuPeak(660, "11:00", 110, ["铺垫略长", "快进"]),
            DanmakuPeak(900, "15:00", 165, ["黑化了", "气死我了"]),
            DanmakuPeak(1110, "18:30", 460, ["全场最高能", "头皮发麻", "正义审判"]),
            DanmakuPeak(1380, "23:00", 140, ["二案开启", "催更"]),
            DanmakuPeak(1560, "26:00", 315, ["校园漂移", "压迫感拉满"]),
        ],
    )
    metrics = compute_metrics(meta)

    md = """### 📊 01 核心算法指标与长视频留存诊断 (Algorithm & Retention Audit)
- **流量漏斗分析**：该视频播放量（494万）与点赞数（10.1万）形成的点赞率为 **2.04%**，投币+收藏转化率约 **1.22%**，在 B站长视频生态中属于中等偏上水平，说明内容精准触达了核心爽剧受众。但 **207 条评论（评论率 0.004%）** 与高播放量形成明显断层——这是典型的「被动推荐流/首页小电视分发」漏斗形态，内容虽然好看，但缺乏迫使观众停下来站队讨论的争议锚点。
- **长视频前置护城河 (First 30s Hook)**：开篇以“校园抛尸悬念”切入，前 5 秒猎奇感拉满；但在 30-60 秒迅速转向原漫背景与导演科普，对纯追“爽感”的泛娱乐受众存在一定的冗长劝退风险。
- **高能时间戳预测 (AVD Boosters)**：
  - **03:20 - 04:10**：新老师罗华镇登场一巴掌扇飞校霸，弹幕波峰飙升，是全片首个 AVD 强拉升节点。
  - **06:30 - 07:30**：登门在议员父亲面前强制带走校霸，完成权力压制反转。
  - **18:30 - 20:00**：终极“正义审判”名场面，全片弹幕密度峰值与最高争议点。
  - **26:00 - 28:00**：第二案校园漂移视觉奇观，为续集追更拉升完播率。

### 🧠 02 评论区情绪反向工程 (Sentiment Reverse Engineering)
- **模型 C：技术流共鸣创作欲（主导）**：大量高赞评论在主动解构爽剧叙事节奏（如“前段讲霸凌后段解决，一集一个闭环太爽了”），并与《弱小英雄》《流氓读书会》横向归类。
- **模型 B：内容气质的精神寄托（辅助）**：观众高频将主角类比为“孔刘/马东锡”，表达对“温柔又极具安全感的理想守护者”的高维精神代偿。
- **受众画像与核心痛点**：主力为 18-35 岁泛娱乐与影视解说受众，底层痛点在于对现实中“霸凌成本过低、规则失效”的无力感。他们需要的不是道德说教，而是一场突破掣肘的正义宣泄。

### ⚠️ 03 站内流量错位风险 (Platform Risk)
- **前置认知门槛**：直接以“韩剧”“教权保护局”“罗华镇”等陌生名词开局，对未追剧路人极不友好，极易在首页信息流第一秒被划走。
- **赛道内卷与信任损耗**：纯“韩剧解说”分区高度内卷，且评论区已有观众质疑播放与互动比异常，若缺乏站内互动引导（如置顶投票/议题提问），长尾推流权重会迅速衰减。

### 🔄 04 AI Native 优化与切片重构 (Matrix & Shorts Pivot)
- **站内优化建议**：缩减开篇 30-60 秒背景科普至 10 秒内，并在 18:30 争议处埋设“如果是你，支持规则内惩罚还是以暴制暴？”互动弹窗，拉升评论率。
- **切片矩阵“黄金 3 秒”提取**：直接截取 **03:20 - 03:30** 扇飞校霸的慢镜头作为切片首帧，彻底去掉“韩剧/人名”符号，配文：“*校长不管？家长施压？今天教你什么叫真正的铁拳教育！*”
- **本土爆款标题重构**：
  1. 【社会学议题型】：“当老师拥有‘无限开火权’：校园霸凌的终极解法，是让正义比拳头更硬！”
  2. 【情绪反差型】：“看完这一幕我承认酸了：为什么别人世界里有‘超人老师’，而我们只能忍？”
  3. 【强冲突爽感型】：“全网最硬核班主任：校霸横着走？他直接开进校园整顿规矩，看得太解压了！”
- **AIGC 放大策略**：利用 AI 语音精翻 + 悬疑解说重配音 + 动态字幕高能卡点，批量拆出 3 条 45 秒“职场/校园反霸凌”社会议题短视频，投向抖音与视频号公域测试高互动标签。"""

    sections = split_report_sections(md)
    bili_hot_titles = [
        HotTitleItem(
            rank=1,
            title="当老师拥有“无限开火权”：校园霸凌的终极解法，是让正义比拳头更硬！",
            angle="社会议题向",
            keywords=["无限开火权", "校园霸凌", "正义宣泄", "铁拳教育"],
            tag="爆",
            heat_score=98,
        ),
        HotTitleItem(
            rank=2,
            title="全网最硬核班主任：校霸横着走？他直接开车进校园整顿规矩，太解压了！",
            angle="强冲突爽感",
            keywords=["硬核班主任", "以暴制暴", "极度解压", "名场面切片"],
            tag="沸",
            heat_score=95,
        ),
        HotTitleItem(
            rank=3,
            title="看完这一幕我承认酸了：为什么别人世界里有“超人老师”，而我们只能忍？",
            angle="情绪共鸣反差",
            keywords=["现实无力感", "超人老师", "情绪代偿", "引发站队"],
            tag="热",
            heat_score=91,
        ),
        HotTitleItem(
            rank=4,
            title="一巴掌扇飞校霸！3分钟带你体验《黑暗荣耀》之后最解气的反霸凌爽剧！",
            angle="爆款对标借势",
            keywords=["黑暗荣耀对标", "黄金3秒打脸", "3分钟速看", "反霸凌"],
            tag="热",
            heat_score=87,
        ),
        HotTitleItem(
            rank=5,
            title="如果是你，支持规则内惩罚还是“以暴制暴”？这集结局让494万人吵翻了！",
            angle="高争议互动型",
            keywords=["道德困境", "评论区吵翻", "互动拉升", "494万播放"],
            tag="新",
            heat_score=84,
        ),
    ]
    return AnalysisResult(
        id="demo_bili",
        created_at="示例预设",
        platform="bilibili",
        template_name="Mobiliteee B站长视频审计方法论 V1",
        metadata=meta,
        metrics=metrics,
        raw_markdown=md,
        sections=sections,
        radar_chart={
            "dimensions": ["爽感冲击力", "社会议题共鸣", "主角人设魅力", "叙事节奏掌控", "切片改编潜力"],
            "scores": [95, 90, 86, 78, 94],
        },
        word_cloud={
            "太爽了": 100, "校园霸凌": 92, "铁拳教育": 88, "马东锡": 80, "正义审判": 76,
            "以暴制暴": 72, "无力感": 68, "羡慕": 64, "解压": 60, "权力反转": 56,
            "巴掌战神": 52, "安全感": 48, "爽剧节奏": 44, "现实痛点": 40, "催更": 35,
        },
        extracted_titles=extract_recommended_titles(sections.get("04", md)),
        hot_titles=bili_hot_titles,
        used_fallback_viz=False,
        is_demo=True,
    )


def _build_youtube_demo() -> AnalysisResult:
    meta = VideoMetadata(
        platform="youtube",
        video_id="0e3GPea1Tyg",
        url="https://www.youtube.com/watch?v=0e3GPea1Tyg",
        title="$456,000 Squid Game In Real Life!",
        author="MrBeast",
        category="Entertainment · Mega Challenge",
        cover_url="",
        duration_sec=1542,
        views=992_000_000,
        likes=20_200_000,
        comments_count=662_000,
        description=(
            "I recreated every single set from Squid Game in real life with a $3.5M production budget "
            "and 456 real contestants competing for $456,000 across Red Light Green Light, Honeycomb, "
            "Tug of War, Marbles, Glass Bridge, and the Final Showdown."
        ),
    )
    metrics = compute_metrics(meta)

    raw_llm_output = """### 📊 01 核心算法指标与长视频留存诊断 (Algorithm & Retention Audit)
- **流量漏斗分析**：该视频累计 **9.92 亿播放**、**2,020 万点赞（点赞率 2.04%）**与 **66.2 万条评论（综合互动率 2.10%）**，是 YouTube 非音乐类长视频的工业级标杆。在近 10 亿级全球跨语言泛娱乐大盘下，点赞率仍稳守 2% 以上且沉淀出 66 万级高活跃评论池，证明其不仅完成了首轮爆发式拉新，更具备极强的**跨周期长尾重刷率与全球公域推荐权重**。
- **长视频前置护城河 (First 30s Hook)**：**教科书级零废话开篇**。前 15 秒用航拍全景瞬间抛出 1:1 复刻的 456 人宿舍与巨型红绿灯赛场，口播直接锚定“耗资 350 万美元实景复刻 + 456 位真人争夺 45.6 万美元”，5 秒内兑现封面与标题的全部视觉预期，几乎彻底消除了长视频前 30 秒的劝退跳出风险。
- **高能时间戳预测 (AVD Boosters)**：
  - **00:00 - 01:15（开篇全景 + 木头人开机）**：巨型机械娃娃转头与淘汰者胸口安全爆破装置首次触发，完成“真金白银实景而非廉价 Cosplay”的信任建立。
  - **04:30 - 07:40（123 木头人绝杀与抠糖饼心理战）**：倒计时压迫感 + 舔糖饼名场面复刻，持续拉升前中段留存。
  - **11:00 - 14:20（高空拔河 + 现金赎买博弈）**：在淘汰前突然抛出“直接拿钱退出还是继续搏命”的现金诱惑，瞬间把纯体力对抗升维为人性贪婪实验。
  - **15:30 - 18:10（弹珠双人组队残酷反转）**：让选手先选最信任的搭档再宣布“你们必须淘汰彼此”，制造全片最强情绪落差与泪点。
  - **19:00 - 23:20（玻璃桥悬空坠落 + 079 号终局夺冠）**：视觉奇观与 45.6 万美元最终归属揭晓，把全片平均播放时长（AVD）死死钉在高位。

### 🧠 02 评论区情绪反向工程 (Sentiment Reverse Engineering)
- **模型 C：技术流共鸣创作欲（压倒性主导）**：66.2 万条评论中，最高赞主旋律集中在对其**“电影级工业置景 + 剪辑节奏掌控”**的震撼（如热评高频感叹 *“Spent $3.5M and recreated every single set better than a studio”*、*“25 minutes felt like 5 minutes, zero wasted seconds”*），大量全球创作者与剪辑师在评论区逐帧拆解其转场与道具设计。
- **模型 A：OG 养成系圈层自豪感（强长尾情感锚）**：大量早期老粉在评论区打卡（如 *“Watched him count to 100,000 in his bedroom, and now he built real-life Squid Game”*），把该视频视为“草根 YouTuber 逆袭传统好莱坞”的行业里程碑。
- **模型 B：人物群像与精神代偿（病毒副线）**：除 MrBeast 本人“极致豪爽、不画大饼真发钱”的人设魅力外，**067 号女选手（Camilla Araujo）**的抢眼表现与 **079 号普通素人逆袭赢走 45.6 万美元**的童话结局，引发海量二次讨论与社交裂变。
- **受众画像与核心痛点**：覆盖 14-35 岁全球泛娱乐与猎奇挑战受众；核心心理需求是在日常平淡生活中，通过“普通人一夜改命的高额奖金博弈 + 极致奇观消费”获得高多巴胺代偿。

### ⚠️ 03 跨境数据错位风险 (Cross-border Risk)
- **审美节奏与配音压迫感陷阱**：MrBeast 标志性的“平均 1.5 秒切镜头 + 高分贝美式亢奋喊叫解说 + 中段欧美手游《荒野乱斗》硬广植入”，若直接生肉或简单机翻搬运至 B站/抖音，极易引发国内观众“太吵、广告突兀、缺乏代入感”的跳出风险。
- **“剧本质疑”本土信任壁垒**：国内短视频用户对“动辄撒钱几百万”的海外挑战天然警惕，容易刷屏“一眼剧本”。若前 5 秒不优先亮出“2500 万人民币实景造价 + 456 位真实路人招募幕后”，很难在公域建立真实感。
- **25 分钟长片在短视频公域的失焦风险**：原片包含 6 个完整关卡，直接压缩成 1 分钟总剪辑会丧失全部紧张感，必须按“单关卡独立强冲突故事线”拆分矩阵。

### 🔄 04 AI Native 矩阵分发与切片重构 (Matrix & Shorts Pivot)
- **切片矩阵“黄金 3 秒”提取**：
  - **高能切片 A（视觉奇观向）**：截取 **19:10 - 19:20 玻璃桥碎裂坠落** + 胸口爆破淘汰实拍作为前 3 秒 Hook，彻底去符号化（先不提 MrBeast 名字），配文：“*花 2500 万搭出真玻璃桥，456 个路人赌 330 万现金，踩错一步直接出局！*”
  - **高能切片 B（人性博弈向）**：截取 **15:30 弹珠关选好搭档后宣布互淘汰**的震惊表情，切入“人性考验”高讨论赛道，强力拉升评论区站队互动。
- **本土爆款标题重构**：
  1. 【工业造景震撼型】：“砸 2500 万 1:1 建出真人版《鱿鱼游戏》！456 个普通人真刀真枪抢 330 万，这才是顶流降维打击！”
  2. 【人性博弈讨论型】：“先让你选最信任的朋友组队，再宣布只能活一个：330 万现金面前，人性到底经不经得起考验？”
  3. 【素人逆袭爽感型】：“456 人淘汰到只剩最后 2 个！这个普通小伙靠一把抢椅子赢走 330 万，全网 10 亿人看呆了！”
- **AIGC 放大策略**：使用 AI 音色克隆与风格改写，将原片高分贝美式口播重构为**本土悬疑综艺解说腔**，剔除欧美手游硬广段落，并叠加中文化“实时剩余人数 / 奖金池递增 HUD 动效”，把 25 分钟母片拆成 6 条 60-90 秒连续剧切片投向 B站/抖音，用单关强悬念引流回完整长视频。

### 💻 05 数据可视化大屏 (Data Visualization JSON)
```json
{
  "radar_chart": {
    "dimensions": ["工业置景奇观", "黄金30s留存力", "人性博弈张力", "OG情怀凝聚力", "本土切片潜力"],
    "scores": [99, 98, 92, 88, 95]
  },
  "word_cloud": {
    "keywords": {
      "350万造价": 100,
      "实景神还原": 96,
      "零废话剪辑": 92,
      "玻璃桥高能": 89,
      "人性博弈": 86,
      "456人挑战": 84,
      "079号夺冠": 80,
      "067号出圈": 76,
      "弹珠泪点": 73,
      "草根逆袭OG": 70,
      "木头人爆破": 66,
      "电影级工业": 63,
      "现金赎买": 58,
      "完播率拉满": 54,
      "降维打击": 50
    }
  },
  "hot_titles": [
    {
      "rank": 1,
      "title": "砸2500万1:1建出真人版《鱿鱼游戏》！456个路人真抢330万，这才是顶流降维打击！",
      "angle": "工业造景震撼",
      "keywords": ["2500万实景", "真人鱿鱼游戏", "330万现金", "降维打击"],
      "tag": "爆",
      "heat_score": 99
    },
    {
      "rank": 2,
      "title": "先让你选最信任的朋友组队，再宣布只能活一个：330万现金面前人性经得起考验吗？",
      "angle": "人性博弈热议",
      "keywords": ["弹珠关反转", "人性考验", "朋友互淘汰", "评论区争议"],
      "tag": "沸",
      "heat_score": 96
    },
    {
      "rank": 3,
      "title": "花2500万搭出悬空玻璃桥，踩错一步直接坠落！456人淘汰到最后谁能拿走大奖？",
      "angle": "黄金3秒奇观",
      "keywords": ["玻璃桥高能", "视觉奇观", "黄金3秒Hook", "完播拉满"],
      "tag": "热",
      "heat_score": 93
    },
    {
      "rank": 4,
      "title": "456人熬到最后只剩2人！普通小伙靠一把抢椅子赢走330万，全网10亿人看呆！",
      "angle": "素人逆袭爽文",
      "keywords": ["079号逆袭", "10亿播放", "终局反转", "素人改命"],
      "tag": "热",
      "heat_score": 89
    },
    {
      "rank": 5,
      "title": "66万人刷屏震撼！拆解野兽先生25分钟零废话剪辑，为什么一人吊打好莱坞综艺？",
      "angle": "B站深度拆解",
      "keywords": ["零废话剪辑", "影视工业化", "MrBeast方法论", "技术流共鸣"],
      "tag": "新",
      "heat_score": 85
    }
  ]
}
```"""

    # Pass through the real Code Node 2 pipeline (JSON split + schema validation + section split + title extraction)
    cleaned_md, raw_json = _extract_json_block(raw_llm_output)
    radar, word_cloud, used_fallback = _validate_viz_payload(raw_json, "", "")
    sections = split_report_sections(cleaned_md)
    extracted = extract_recommended_titles(sections.get("04", cleaned_md))
    hot_titles = build_hot_titles_board(raw_json, extracted, word_cloud)

    return AnalysisResult(
        id="demo_yt_mrbeast",
        created_at="示例预设",
        platform="youtube",
        template_name="Mobiliteee YouTube 出海审计方法论 V1",
        metadata=meta,
        metrics=metrics,
        raw_markdown=cleaned_md,
        sections=sections,
        radar_chart=radar,
        word_cloud=word_cloud,
        extracted_titles=extracted,
        hot_titles=hot_titles,
        used_fallback_viz=used_fallback,
        is_demo=True,
    )


def get_demo_reports() -> Dict[str, AnalysisResult]:
    return {
        "bilibili": _build_bilibili_demo(),
        "youtube": _build_youtube_demo(),
    }
