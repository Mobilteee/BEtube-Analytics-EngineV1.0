from __future__ import annotations

import html
from typing import List

import streamlit as st

from services.metrics import format_duration, format_number
from services.models import ComputedMetrics, HotTitleItem, VideoMetadata


def _compact_html(raw: str) -> str:
    """Remove leading indentation and empty lines so HTML can never be parsed as code."""
    return "\n".join(line.strip() for line in raw.splitlines() if line.strip())


def inject_global_styles() -> None:
    """
    Calm, restrained editorial-dark theme:
    - Zero external blocking font imports (instant paint in mainland China).
    - Balanced text contrast (#ECEEF2 headings, #C4C8D4 body, #848A99 meta).
    - Single disciplined accent (#E5484D coral-crimson) + quiet data blue (#7AA2F7).
    """
    st.markdown(
        """
        <style>
        :root {
            --bg-canvas: #0C0D10;
            --bg-surface: #14151A;
            --bg-elevated: #1A1C23;
            --border-subtle: rgba(255, 255, 255, 0.075);
            --border-hover: rgba(255, 255, 255, 0.16);
            --text-heading: #ECEEF2;
            --text-body: #C4C8D4;
            --text-muted: #848A99;
            --accent-primary: #E5484D;
            --accent-data: #7AA2F7;
            --accent-warm: #E5984B;
            --accent-ok: #46A758;
            --font-sans: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Segoe UI", sans-serif;
            --font-mono: "JetBrains Mono", "Cascadia Code", "SFMono-Regular", Consolas, monospace;
        }

        /* Clean dark canvas without distracting grid clutter */
        .stApp {
            background-color: var(--bg-canvas);
            background-image: radial-gradient(ellipse 65% 32% at 50% -10%, rgba(122, 162, 247, 0.065), transparent 72%);
            font-family: var(--font-sans);
            color: var(--text-body);
        }

        #MainMenu, footer { visibility: hidden; }
        header[data-testid="stHeader"] {
            background: rgba(12, 13, 16, 0.82);
            backdrop-filter: blur(12px);
            border-bottom: 1px solid var(--border-subtle);
        }

        .block-container {
            padding-top: 1.75rem !important;
            padding-bottom: 2.5rem !important;
            max-width: 1360px;
        }

        /* Sidebar */
        section[data-testid="stSidebar"] {
            background-color: #101115;
            border-right: 1px solid var(--border-subtle);
        }
        section[data-testid="stSidebar"] .block-container {
            padding-top: 1.3rem !important;
        }

        /* Compact Editorial Hero */
        .betube-hero {
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            justify-content: space-between;
            gap: 0.75rem;
            padding: 0.15rem 0 0.95rem 0;
            border-bottom: 1px solid var(--border-subtle);
            margin-bottom: 1rem;
        }
        .betube-hero-title {
            font-size: clamp(1.45rem, 2.1vw, 1.85rem);
            font-weight: 700;
            letter-spacing: -0.02em;
            color: var(--text-heading);
            margin: 0 0 0.28rem 0;
            line-height: 1.2;
        }
        .betube-hero-ver {
            font-family: var(--font-mono);
            font-size: 0.72rem;
            font-weight: 600;
            color: var(--text-muted);
            background: rgba(255, 255, 255, 0.05);
            border: 1px solid var(--border-subtle);
            padding: 2px 8px;
            border-radius: 999px;
            vertical-align: middle;
            margin-left: 0.45rem;
        }
        .betube-hero-sub {
            color: var(--text-muted);
            font-size: 0.88rem;
            margin: 0;
        }

        /* 3-Step Visual User Guide */
        .step-guide {
            display: flex;
            align-items: center;
            gap: 0.5rem;
            flex-wrap: wrap;
        }
        .step-chip {
            display: inline-flex;
            align-items: center;
            gap: 0.35rem;
            font-size: 0.77rem;
            color: var(--text-muted);
            background: rgba(255, 255, 255, 0.03);
            border: 1px solid var(--border-subtle);
            padding: 5px 11px;
            border-radius: 999px;
        }
        .step-chip.active {
            color: var(--text-heading);
            background: rgba(122, 162, 247, 0.10);
            border-color: rgba(122, 162, 247, 0.32);
            font-weight: 600;
        }
        .step-chip.done {
            color: #9CC5A1;
            border-color: rgba(70, 167, 88, 0.25);
        }
        .step-num {
            font-family: var(--font-mono);
            font-size: 0.7rem;
            opacity: 0.85;
        }
        .step-arrow {
            color: rgba(255, 255, 255, 0.2);
            font-size: 0.75rem;
        }

        /* Video Identity Banner */
        .video-banner {
            display: flex;
            gap: 1rem;
            align-items: center;
            background: var(--bg-surface);
            border: 1px solid var(--border-subtle);
            border-radius: 14px;
            padding: 0.9rem 1.15rem;
            margin-bottom: 0.85rem;
        }
        .video-thumb-placeholder {
            width: 132px;
            height: 76px;
            border-radius: 9px;
            background: linear-gradient(135deg, #1E222E 0%, #171923 100%);
            border: 1px solid var(--border-subtle);
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            font-family: var(--font-mono);
            font-size: 0.72rem;
            font-weight: 600;
            color: #A5B4CC;
            flex-shrink: 0;
            text-align: center;
            line-height: 1.45;
        }
        .video-meta-body { min-width: 0; flex: 1; }
        .video-meta-title {
            font-size: 1.02rem;
            font-weight: 700;
            color: var(--text-heading);
            margin: 0 0 0.4rem 0;
            line-height: 1.38;
        }
        .video-meta-tags {
            display: flex;
            flex-wrap: wrap;
            gap: 0.55rem;
            align-items: center;
            font-size: 0.78rem;
            color: var(--text-muted);
        }
        .video-meta-tags a {
            color: var(--accent-data);
            text-decoration: none;
        }
        .video-meta-tags a:hover { text-decoration: underline; }
        .meta-pill {
            font-family: var(--font-mono);
            font-size: 0.7rem;
            color: #B4BCCB;
            background: rgba(255, 255, 255, 0.05);
            border: 1px solid var(--border-subtle);
            padding: 2px 8px;
            border-radius: 6px;
        }

        /* KPI Strip */
        .kpi-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
            gap: 0.75rem;
            margin-bottom: 1rem;
        }
        .kpi-card {
            background: var(--bg-surface);
            border: 1px solid var(--border-subtle);
            border-radius: 12px;
            padding: 0.85rem 1rem;
        }
        .kpi-label {
            font-size: 0.76rem;
            color: var(--text-muted);
            margin-bottom: 0.3rem;
        }
        .kpi-value {
            font-family: var(--font-mono);
            font-variant-numeric: tabular-nums;
            font-size: 1.38rem;
            font-weight: 700;
            color: var(--text-heading);
            line-height: 1.2;
            margin-bottom: 0.28rem;
        }
        .kpi-sub {
            font-size: 0.74rem;
            color: var(--text-muted);
            line-height: 1.35;
        }
        .badge-good { color: #7CC88D; }
        .badge-warn { color: #D9A760; }
        .badge-alert { color: #E88286; }
        .badge-neutral { color: #9BA4B5; }

        .anomaly-strip {
            background: rgba(229, 72, 77, 0.08);
            border: 1px solid rgba(229, 72, 77, 0.24);
            border-radius: 10px;
            padding: 0.65rem 0.95rem;
            margin-bottom: 0.95rem;
            font-size: 0.82rem;
            color: #E5B4B6;
            line-height: 1.5;
        }

        /* Refined Editorial Prose inside Report Tabs */
        .stTabs [data-testid="stMarkdownContainer"] p,
        .stTabs [data-testid="stMarkdownContainer"] li {
            font-size: 0.91rem;
            line-height: 1.76;
            color: var(--text-body);
        }
        .stTabs [data-testid="stMarkdownContainer"] h3 {
            color: var(--text-heading);
            font-size: 1.0rem;
            font-weight: 700;
            margin-top: 0.25rem;
            margin-bottom: 0.7rem;
            padding-bottom: 0.42rem;
            border-bottom: 1px solid var(--border-subtle);
        }
        .stTabs [data-testid="stMarkdownContainer"] strong {
            color: var(--text-heading);
            font-weight: 600;
        }

        /* Inputs & Buttons */
        div[data-testid="stTextInput"] input,
        div[data-testid="stTextArea"] textarea {
            background-color: #111217 !important;
            border: 1px solid rgba(255, 255, 255, 0.10) !important;
            border-radius: 9px !important;
            color: var(--text-heading) !important;
        }
        div[data-testid="stTextInput"] input:focus,
        div[data-testid="stTextArea"] textarea:focus {
            border-color: var(--accent-data) !important;
            box-shadow: 0 0 0 1px rgba(122, 162, 247, 0.28) !important;
        }
        button[kind="primary"] {
            background: #E5484D !important;
            border: 1px solid rgba(229, 72, 77, 0.55) !important;
            border-radius: 9px !important;
            font-weight: 600 !important;
            color: #FFFFFF !important;
        }
        button[kind="primary"]:hover {
            background: #D63D42 !important;
        }
        button[kind="secondary"] {
            background-color: rgba(255, 255, 255, 0.035) !important;
            border: 1px solid var(--border-subtle) !important;
            border-radius: 9px !important;
            color: var(--text-body) !important;
        }
        button[kind="secondary"]:hover {
            border-color: var(--border-hover) !important;
            color: var(--text-heading) !important;
        }

        /* Tabs */
        .stTabs [data-baseweb="tab-list"] {
            gap: 0.25rem;
            border-bottom: 1px solid var(--border-subtle);
            padding-bottom: 0.15rem;
        }
        .stTabs [data-baseweb="tab"] {
            background: transparent;
            border-radius: 7px 7px 0 0;
            color: var(--text-muted);
            font-size: 0.84rem;
            font-weight: 500;
            padding: 0.42rem 0.78rem;
        }
        .stTabs [aria-selected="true"] {
            color: var(--text-heading) !important;
            background: rgba(255, 255, 255, 0.05);
        }

        /* Containers & Expanders */
        div[data-testid="stVerticalBlockBorderWrapper"] {
            background: var(--bg-surface);
            border: 1px solid var(--border-subtle) !important;
            border-radius: 14px !important;
            padding: 0.18rem;
        }
        details[data-testid="stExpander"] {
            background: rgba(255, 255, 255, 0.02);
            border: 1px solid var(--border-subtle);
            border-radius: 10px;
        }

        /* Sidebar Brand */
        .sidebar-brand {
            padding: 0.2rem 0 0.8rem 0;
            border-bottom: 1px solid var(--border-subtle);
            margin-bottom: 0.85rem;
        }
        .sidebar-brand-name {
            font-family: var(--font-mono);
            font-size: 0.9rem;
            font-weight: 700;
            color: var(--text-heading);
            letter-spacing: 0.05em;
        }
        .sidebar-brand-sub {
            font-size: 0.74rem;
            color: var(--text-muted);
            margin-top: 0.18rem;
        }

        /* Restrained Weibo Hot Search Title Board (Headlines are the undisputed hero) */
        .hotboard-wrap {
            background: var(--bg-surface);
            border: 1px solid var(--border-subtle);
            border-top: 2px solid var(--accent-primary);
            border-radius: 14px;
            overflow: hidden;
            margin-top: 0.25rem;
            margin-bottom: 0.55rem;
        }
        .hotboard-header {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 0.6rem;
            padding: 0.82rem 1.1rem;
            border-bottom: 1px solid var(--border-subtle);
            background: rgba(255, 255, 255, 0.015);
        }
        .hotboard-title {
            font-size: 0.98rem;
            font-weight: 700;
            color: var(--text-heading);
        }
        .hotboard-sub {
            font-size: 0.75rem;
            color: var(--text-muted);
            margin-left: 0.5rem;
        }
        .hotboard-live-pill {
            font-family: var(--font-mono);
            font-size: 0.7rem;
            font-weight: 600;
            color: #E88286;
            background: rgba(229, 72, 77, 0.10);
            border: 1px solid rgba(229, 72, 77, 0.26);
            padding: 3px 9px;
            border-radius: 999px;
            white-space: nowrap;
        }
        .hotboard-row {
            display: flex;
            align-items: flex-start;
            gap: 0.8rem;
            padding: 0.78rem 1.05rem;
            border-bottom: 1px solid rgba(255, 255, 255, 0.05);
        }
        .hotboard-row:last-child { border-bottom: none; }
        .hotboard-row:hover { background: rgba(255, 255, 255, 0.022); }
        .hotboard-rank {
            font-family: var(--font-mono);
            font-size: 1.05rem;
            font-weight: 700;
            width: 22px;
            text-align: center;
            flex-shrink: 0;
            padding-top: 1px;
        }
        .rank-1 { color: #E5484D; }
        .rank-2 { color: #E5834B; }
        .rank-3 { color: #D9A760; }
        .rank-other { color: #6B7080; font-size: 0.94rem; }
        .hotboard-main { flex: 1; min-width: 0; }
        .hotboard-headline {
            font-size: 0.94rem;
            font-weight: 600;
            color: var(--text-heading);
            line-height: 1.48;
            margin-bottom: 0.38rem;
        }
        .wb-tag {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            font-size: 0.66rem;
            font-weight: 700;
            padding: 1px 5px;
            border-radius: 4px;
            margin-left: 0.4rem;
            vertical-align: middle;
            line-height: 1.3;
        }
        .wb-tag-bao { background: #C9353B; color: #FFF; }
        .wb-tag-fei { background: #C2652E; color: #FFF; }
        .wb-tag-re  { background: #B88635; color: #0C0D10; }
        .wb-tag-xin { background: #4F7EC7; color: #FFF; }
        .hotboard-chips {
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            gap: 0.35rem;
        }
        .hotboard-angle {
            font-size: 0.71rem;
            font-weight: 600;
            color: #B4C4E4;
            background: rgba(122, 162, 247, 0.10);
            border: 1px solid rgba(122, 162, 247, 0.22);
            padding: 1px 7px;
            border-radius: 5px;
        }
        .hotboard-kw {
            font-size: 0.71rem;
            color: #9AA2B2;
            background: rgba(255, 255, 255, 0.04);
            border: 1px solid rgba(255, 255, 255, 0.08);
            padding: 1px 7px;
            border-radius: 999px;
        }
        .hotboard-heat {
            flex-shrink: 0;
            text-align: right;
            min-width: 58px;
            padding-top: 2px;
        }
        .hotboard-heat-num {
            font-family: var(--font-mono);
            font-size: 0.88rem;
            font-weight: 600;
            color: #C8CDD8;
        }
        .hotboard-heat-lbl {
            font-size: 0.65rem;
            color: var(--text-muted);
        }
        .hotboard-bar-bg {
            width: 54px;
            height: 3px;
            background: rgba(255, 255, 255, 0.07);
            border-radius: 999px;
            margin-left: auto;
            margin-top: 4px;
            overflow: hidden;
        }
        .hotboard-bar-fill {
            height: 100%;
            border-radius: 999px;
            background: linear-gradient(90deg, #E5834B 0%, #E5484D 100%);
        }

        /* Clean Copyable Cards */
        div[data-testid="stCode"] pre,
        div[data-testid="stCode"] code {
            font-family: var(--font-sans) !important;
            font-size: 0.86rem !important;
            line-height: 1.58 !important;
            color: var(--text-heading) !important;
            background: #111217 !important;
            white-space: pre-wrap !important;
            word-break: break-word !important;
        }
        div[data-testid="stCode"] {
            border: 1px solid var(--border-subtle);
            border-radius: 9px;
            overflow: hidden;
        }

        /* Clip Shot-List & Remix Studio Cards */
        .studio-cue-list {
            display: flex;
            flex-direction: column;
            gap: 0.55rem;
            margin-top: 0.2rem;
        }
        .studio-cue-card {
            background: rgba(255, 255, 255, 0.022);
            border: 1px solid var(--border-subtle);
            border-radius: 10px;
            padding: 0.72rem 0.9rem;
        }
        .studio-cue-top {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 0.5rem;
            margin-bottom: 0.32rem;
        }
        .studio-tc {
            font-family: var(--font-mono);
            font-size: 0.8rem;
            font-weight: 600;
            color: var(--accent-data);
            background: rgba(122, 162, 247, 0.10);
            border: 1px solid rgba(122, 162, 247, 0.24);
            padding: 2px 8px;
            border-radius: 5px;
        }
        .studio-role {
            font-size: 0.7rem;
            font-weight: 600;
            padding: 2px 8px;
            border-radius: 999px;
            color: #B4BCCB;
            background: rgba(255, 255, 255, 0.05);
            border: 1px solid var(--border-subtle);
        }
        .studio-role.rose { color: #E88286; background: rgba(229, 72, 77, 0.10); border-color: rgba(229, 72, 77, 0.25); }
        .studio-cue-desc {
            font-size: 0.85rem;
            color: var(--text-body);
            line-height: 1.54;
            margin-bottom: 0.3rem;
        }
        .studio-cue-cap {
            font-size: 0.75rem;
            color: var(--text-muted);
            background: rgba(0, 0, 0, 0.22);
            border-left: 2px solid var(--accent-data);
            padding: 3px 8px;
            border-radius: 0 5px 5px 0;
        }

        /* 4-Beat Script Card */
        .script-beat-list {
            display: flex;
            flex-direction: column;
            gap: 0.5rem;
            margin: 0.4rem 0 0.7rem 0;
        }
        .script-beat {
            background: rgba(255, 255, 255, 0.022);
            border: 1px solid var(--border-subtle);
            border-left: 3px solid var(--accent-data);
            border-radius: 0 9px 9px 0;
            padding: 0.6rem 0.82rem;
            font-size: 0.84rem;
            color: var(--text-body);
            line-height: 1.58;
        }
        .script-beat.hook { border-left-color: var(--accent-primary); }
        .script-beat.cta { border-left-color: var(--accent-ok); }

        /* Platform Distribution Matrix */
        .plat-grid {
            display: grid;
            grid-template-columns: repeat(2, minmax(0, 1fr));
            gap: 0.6rem;
            margin-top: 0.2rem;
        }
        .plat-card {
            background: rgba(255, 255, 255, 0.022);
            border: 1px solid var(--border-subtle);
            border-radius: 10px;
            padding: 0.75rem 0.85rem;
        }
        .plat-head {
            font-size: 0.85rem;
            font-weight: 700;
            color: var(--text-heading);
            margin-bottom: 0.28rem;
        }
        .plat-line {
            font-size: 0.77rem;
            color: var(--text-body);
            line-height: 1.5;
            margin-bottom: 0.24rem;
        }
        .plat-line strong { color: var(--text-heading); font-weight: 600; }

        /* Onboarding scenario cards */
        .onboard-grid {
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 0.75rem;
            margin-bottom: 0.85rem;
        }
        .onboard-card {
            background: rgba(255, 255, 255, 0.02);
            border: 1px solid var(--border-subtle);
            border-radius: 11px;
            padding: 0.85rem 0.95rem;
        }
        .onboard-step {
            font-family: var(--font-mono);
            font-size: 0.72rem;
            color: var(--accent-data);
            margin-bottom: 0.28rem;
        }
        .onboard-title {
            font-size: 0.9rem;
            font-weight: 600;
            color: var(--text-heading);
            margin-bottom: 0.25rem;
        }
        .onboard-desc {
            font-size: 0.79rem;
            color: var(--text-muted);
            line-height: 1.5;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_hero(active_step: int = 1) -> None:
    """Compact header with 3-step live user guidance."""
    steps = [
        (1, "贴入链接"),
        (2, "选分区风格"),
        (3, "拿走热搜榜与脚本"),
    ]
    step_parts: List[str] = []
    for idx, (num, label) in enumerate(steps):
        cls = "active" if num == active_step else ("done" if num < active_step else "")
        step_parts.append(
            f'<span class="step-chip {cls}"><span class="step-num">0{num}</span>{html.escape(label)}</span>'
        )
        if idx < len(steps) - 1:
            step_parts.append('<span class="step-arrow">›</span>')

    st.html(
        _compact_html(
            f"""
            <div class="betube-hero">
                <div>
                    <h1 class="betube-hero-title">BEtube 视频拆解工作台<span class="betube-hero-ver">V3</span></h1>
                    <p class="betube-hero-sub">贴入 B站 / YouTube 链接，一键生成国内二创热搜榜、剪辑单与拍摄脚本</p>
                </div>
                <div class="step-guide">{"".join(step_parts)}</div>
            </div>
            """
        )
    )


def render_onboarding_cards() -> None:
    st.html(
        _compact_html(
            """
            <div class="onboard-grid">
                <div class="onboard-card">
                    <div class="onboard-step">STEP 01</div>
                    <div class="onboard-title">贴入链接直接回车</div>
                    <div class="onboard-desc">支持 B站 / b23.tv 短链 / YouTube 链接或整段分享口令，自动识别平台并提取热评与字幕。</div>
                </div>
                <div class="onboard-card">
                    <div class="onboard-step">STEP 02</div>
                    <div class="onboard-title">叠加内容分区因子</div>
                    <div class="onboard-desc">按需勾选「社会议题 / 搞笑整活 / 商业拆解」等分区，即时生成多元风格的二创热搜标题。</div>
                </div>
                <div class="onboard-card">
                    <div class="onboard-step">STEP 03</div>
                    <div class="onboard-title">直接开剪与发布</div>
                    <div class="onboard-desc">自动输出高能切片时间码、四段式多平台拍摄脚本与封面打法，一键复制即可投入生产。</div>
                </div>
            </div>
            """
        )
    )


def render_video_banner(meta: VideoMetadata, template_name: str, is_demo: bool = False, cached: bool = False) -> None:
    platform_label = {"bilibili": "BILIBILI", "youtube": "YOUTUBE", "manual": "MANUAL"}.get(
        meta.platform, "VIDEO"
    )
    title_safe = html.escape(meta.title or "自定义文案审计任务")
    author_safe = html.escape(meta.author) if meta.author else ""
    cat_safe = html.escape(meta.category) if meta.category else ""

    badge_txt = f"{platform_label}<br/>{html.escape(meta.video_id[:12] or 'AUDIT')}"
    # Only render remote cover images from fast domestic hosts (hdslb.com) so China browsers never stall on ytimg
    if meta.cover_url and "hdslb.com" in meta.cover_url:
        safe_cover = html.escape(meta.cover_url, quote=True)
        thumb_html = (
            f'<div class="video-thumb-placeholder" '
            f'style="background-image: url(\'{safe_cover}\'), linear-gradient(135deg, #1E222E, #171923); '
            f'background-size: cover; background-position: center; text-shadow: 0 1px 6px rgba(0,0,0,0.85);">'
            f'{badge_txt}</div>'
        )
    else:
        thumb_html = f'<div class="video-thumb-placeholder">{badge_txt}</div>'

    meta_items: List[str] = [f'<span class="meta-pill">{platform_label}</span>']
    if is_demo:
        meta_items.append('<span class="meta-pill">示例</span>')
    if cached:
        meta_items.append('<span class="meta-pill">缓存</span>')
    if author_safe:
        meta_items.append(f"<span>{author_safe}</span>")
    if cat_safe:
        meta_items.append(f"<span>{cat_safe}</span>")
    if meta.duration_sec > 0:
        meta_items.append(f"<span>{format_duration(meta.duration_sec)}</span>")
    if meta.url and meta.url.startswith("http"):
        meta_items.append(f'<a href="{html.escape(meta.url)}" target="_blank">原视频 ↗</a>')

    st.html(
        _compact_html(
            f"""
            <div class="video-banner">
                {thumb_html}
                <div class="video-meta-body">
                    <div class="video-meta-title">{title_safe}</div>
                    <div class="video-meta-tags">{"".join(meta_items)}</div>
                </div>
            </div>
            """
        )
    )


def _health_cls(text: str) -> str:
    if any(k in text for k in ("极佳", "病毒", "极强", "高粘性", "高收藏", "强势", "现象爆款", "超高")):
        return "badge-good"
    if any(k in text for k in ("偏低", "弱互动", "快餐", "异常")):
        return "badge-alert"
    return "badge-neutral"


def render_kpi_strip(meta: VideoMetadata, metrics: ComputedMetrics) -> None:
    if meta.views <= 0 and meta.likes <= 0 and meta.comments_count <= 0:
        return

    cards = [
        (
            "播放量",
            format_number(meta.views),
            f"时长 {format_duration(meta.duration_sec)}" if meta.duration_sec else "公域大盘",
            "badge-neutral",
        ),
        (
            "点赞率",
            f"{metrics.like_rate:.2f}%",
            f"{format_number(meta.likes)} 赞 · {metrics.like_health}",
            _health_cls(metrics.like_health),
        ),
        (
            "综合互动率",
            f"{metrics.engagement_rate:.2f}%",
            f"{format_number(meta.comments_count)} 评论 · {metrics.engagement_health}",
            _health_cls(metrics.engagement_health),
        ),
    ]

    if meta.platform == "bilibili":
        cards.append(
            (
                "币藏转化率",
                f"{metrics.triple_rate:.2f}%",
                f"币 {format_number(meta.coins)} / 藏 {format_number(meta.favorites)}",
                _health_cls(metrics.triple_health),
            )
        )
        cards.append(
            (
                "弹幕密度",
                f"{metrics.danmaku_per_1k_views:.2f}/千播",
                f"弹幕 {format_number(meta.danmaku_count)} 条",
                "badge-good" if metrics.danmaku_per_1k_views >= 2.0 else "badge-warn",
            )
        )
    else:
        cards.append(
            (
                "评论规模",
                format_number(meta.comments_count),
                f"评论率 {metrics.comment_rate:.2f}%",
                "badge-good" if meta.comments_count >= 50_000 else "badge-neutral",
            )
        )

    cards_html = [
        f'<div class="kpi-card">'
        f'<div class="kpi-label">{html.escape(label)}</div>'
        f'<div class="kpi-value">{html.escape(val)}</div>'
        f'<div class="kpi-sub"><span class="{cls}">{html.escape(sub)}</span></div>'
        f'</div>'
        for label, val, sub, cls in cards
    ]
    st.html(f'<div class="kpi-grid">{"".join(cards_html)}</div>')

    if metrics.anomaly_flags:
        flags_text = " ｜ ".join(html.escape(f) for f in metrics.anomaly_flags)
        st.html(f'<div class="anomaly-strip"><strong>异常提示：</strong>{flags_text}</div>')


def render_weibo_hot_titles(hot_titles: List[HotTitleItem], active_niche_labels: List[str] | None = None) -> None:
    """Render a calm, readable Weibo Hot Search style domestic remix title leaderboard."""
    if not hot_titles:
        return

    tag_cls_map = {
        "爆": "wb-tag-bao",
        "沸": "wb-tag-fei",
        "热": "wb-tag-re",
        "新": "wb-tag-xin",
        "荐": "wb-tag-xin",
    }

    rows_html: List[str] = []
    for item in hot_titles:
        rank_cls = f"rank-{item.rank}" if item.rank in (1, 2, 3) else "rank-other"
        wb_cls = tag_cls_map.get(item.tag, "wb-tag-re")
        title_safe = html.escape(item.title)
        angle_safe = html.escape(item.angle)
        tag_safe = html.escape(item.tag)
        kw_html = "".join(
            f'<span class="hotboard-kw">#{html.escape(kw)}</span>'
            for kw in item.keywords[:4]
        )
        heat_val = max(60, min(100, int(item.heat_score)))
        rows_html.append(
            f'<div class="hotboard-row">'
            f'<div class="hotboard-rank {rank_cls}">{item.rank}</div>'
            f'<div class="hotboard-main">'
            f'<div class="hotboard-headline">{title_safe}<span class="wb-tag {wb_cls}">{tag_safe}</span></div>'
            f'<div class="hotboard-chips"><span class="hotboard-angle">{angle_safe}</span>{kw_html}</div>'
            f'</div>'
            f'<div class="hotboard-heat">'
            f'<div class="hotboard-heat-num">{heat_val}</div>'
            f'<div class="hotboard-heat-lbl">推荐度</div>'
            f'<div class="hotboard-bar-bg"><div class="hotboard-bar-fill" style="width: {heat_val}%;"></div></div>'
            f'</div>'
            f'</div>'
        )

    sub_text = (
        f"已融合分区：{' · '.join(active_niche_labels)}"
        if active_niche_labels
        else "按国内公域潜力排序 · 附侧重关键词"
    )
    board_html = (
        '<div class="hotboard-wrap">'
        '<div class="hotboard-header">'
        f'<div><span class="hotboard-title">🔥 国内二创爆款标题榜</span><span class="hotboard-sub">{html.escape(sub_text)}</span></div>'
        f'<span class="hotboard-live-pill">TOP {len(hot_titles)}</span>'
        '</div>'
        f'{"".join(rows_html)}'
        '</div>'
    )
    st.html(board_html)


def render_clip_cues(cues) -> None:
    if not cues:
        st.caption("暂未识别到显式时间戳，可先查看左侧「01 流量诊断」。")
        return
    cards = [
        '<div class="studio-cue-card">'
        '<div class="studio-cue-top">'
        f'<span class="studio-tc">{html.escape(c.timecode)}</span>'
        f'<span class="studio-role {html.escape(c.role_color)}">{html.escape(c.role)}</span>'
        '</div>'
        f'<div class="studio-cue-desc">{html.escape(c.summary)}</div>'
        f'<div class="studio-cue-cap">{html.escape(c.suggested_caption)}</div>'
        '</div>'
        for c in cues
    ]
    st.html(f'<div class="studio-cue-list">{"".join(cards)}</div>')


def render_script_beats(script_dict: dict) -> None:
    beats_html = (
        '<div class="script-beat-list">'
        f'<div class="script-beat hook">{html.escape(script_dict["opening"])}</div>'
        f'<div class="script-beat">{html.escape(script_dict["setup"])}</div>'
        f'<div class="script-beat">{html.escape(script_dict["climax"])}</div>'
        f'<div class="script-beat cta">{html.escape(script_dict["cta"])}</div>'
        '</div>'
    )
    st.html(beats_html)


def render_platform_matrix(plans) -> None:
    cards = []
    for p in plans:
        tags_html = "".join(f'<span class="hotboard-kw">#{html.escape(t)}</span>' for t in p.hashtags)
        cards.append(
            '<div class="plat-card">'
            f'<div class="plat-head">{html.escape(p.platform)}</div>'
            f'<div class="plat-line"><strong>规格：</strong>{html.escape(p.format_spec)}</div>'
            f'<div class="plat-line"><strong>封面：</strong>{html.escape(p.cover_formula)}</div>'
            f'<div class="plat-line"><strong>互动：</strong>{html.escape(p.pinned_comment)}</div>'
            f'<div class="hotboard-chips" style="margin-top: 0.4rem;">{tags_html}</div>'
            '</div>'
        )
    st.html(f'<div class="plat-grid">{"".join(cards)}</div>')
