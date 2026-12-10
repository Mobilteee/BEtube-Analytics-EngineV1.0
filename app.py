from __future__ import annotations

import os
import uuid
from typing import Dict, List, Optional

import streamlit as st

from services.analyzer import build_cache_key, run_dify_analysis
from services.demos import get_demo_reports
from services.fetcher import (
    DEFAULT_COOKIE_FILE,
    fetch_video_bundle,
    get_persisted_cookie_path,
)
from services.metrics import clean_srt_content, compute_metrics
from services.models import AnalysisResult, ComputedMetrics, HotTitleItem, VideoMetadata
from services.niche import NICHE_FACTORS, diversify_hot_titles
from services.prompts import (
    TEMPLATE_LABELS,
    detect_platform,
    extract_video_url,
    load_prompt_template,
)
from services.security import is_local_runtime, load_local_secret
from services.studio import (
    build_platform_matrix,
    extract_clip_cues,
    generate_remix_script,
)
from ui.charts import (
    draw_danmaku_energy_curve,
    draw_dynamic_radar,
    draw_keyword_ranking,
    render_dark_wordcloud_png,
)
from ui.styles import (
    inject_global_styles,
    render_clip_cues,
    render_hero,
    render_kpi_strip,
    render_onboarding_cards,
    render_platform_matrix,
    render_script_beats,
    render_video_banner,
    render_weibo_hot_titles,
)

# -----------------------------------------------------------------------------
# Page Config & Calm Theme Styles
# -----------------------------------------------------------------------------
st.set_page_config(
    page_title="BEtube · 视频拆解与二创选题工作台",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)
inject_global_styles()


# -----------------------------------------------------------------------------
# Cached Helpers & Session State
# -----------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def _cached_demos() -> Dict[str, AnalysisResult]:
    return get_demo_reports()


def _init_state() -> None:
    defaults = {
        "video_url": "",
        "last_fetched_url": "",
        "video_data_text": "",
        "transcript_text": "",
        "comments_text": "",
        "fetched_meta": None,
        "fetched_metrics": None,
        "fetch_warnings": [],
        "corpus_expanded": False,
        "active_result": None,
        "analysis_cache": {},
        "history": [],
        "last_srt_sig": None,
        "selected_niches": [],
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


def _build_export_markdown(res: AnalysisResult, displayed_titles: List[HotTitleItem]) -> str:
    meta = res.metadata
    m = res.metrics
    lines = [
        f"# BEtube 视频审计与二创方案 — {meta.title or '未命名视频'}",
        "",
        f"- 平台：{meta.platform.upper()} | 模板：{res.template_name} | 链接：{meta.url or '手动输入'}",
        f"- 播放量：{meta.views:,} | 点赞率：{m.like_rate:.2f}% | 评论：{meta.comments_count:,} | 综合互动率：{m.engagement_rate:.2f}%",
    ]
    if meta.platform == "bilibili":
        lines.append(
            f"- 投币：{meta.coins:,} | 收藏：{meta.favorites:,}（转化率 {m.triple_rate:.2f}%） | 弹幕：{meta.danmaku_count:,}"
        )
    if displayed_titles:
        lines.extend(["", "## 🔥 国内二创爆款标题榜"])
        for item in displayed_titles:
            kws = " ".join(f"#{k}" for k in item.keywords)
            lines.append(f"{item.rank}. [{item.tag}]（{item.angle}）**{item.title}** — {kws}")
    lines.extend(["", "---", "", res.raw_markdown])
    return "\n".join(lines)


def _load_demo(key: str) -> None:
    demos = _cached_demos()
    if key in demos:
        st.session_state["active_result"] = demos[key]


@st.fragment
def _render_script_studio_fragment(res: AnalysisResult, displayed_titles: List[HotTitleItem]) -> None:
    """Isolated fragment so switching title/platform updates instantly without full-page rerun."""
    if not displayed_titles:
        st.caption("生成标题榜后，可在此一键组装多平台分镜脚本。")
        return

    c1, c2 = st.columns([1.25, 1.0])
    with c1:
        selected_idx = st.selectbox(
            "选择热搜标题",
            options=list(range(len(displayed_titles))),
            format_func=lambda i: f"TOP {displayed_titles[i].rank} · {displayed_titles[i].angle}",
            key=f"frag_title_{res.id}_{len(displayed_titles)}",
        )
    with c2:
        target_plat = st.selectbox(
            "目标发布平台",
            options=[
                "抖音短视频（30-45秒）",
                "B站中视频（3-5分钟深度解说）",
                "微信视频号（45-60秒公域传播）",
                "小红书（封面首图+60秒精华切片）",
            ],
            key=f"frag_plat_{res.id}",
        )

    chosen_title = displayed_titles[selected_idx]
    script_data = generate_remix_script(res, chosen_title, target_plat)
    st.caption(f"节奏建议：{script_data['pace']}")
    render_script_beats(script_data)
    with st.expander("复制完整分镜与标签", expanded=False):
        st.code(script_data["copy_text"], language=None)


_init_state()
IS_LOCAL = is_local_runtime()


# -----------------------------------------------------------------------------
# Sidebar — Minimal Navigation & Collapsed Advanced Settings
# -----------------------------------------------------------------------------
with st.sidebar:
    st.html(
        '<div class="sidebar-brand">'
        '<div class="sidebar-brand-name">BETUBE STUDIO</div>'
        '<div class="sidebar-brand-sub">长视频反向工程与二创工作台</div>'
        '</div>'
    )

    st.caption("免 Key 快速体验")
    d1, d2 = st.columns(2)
    with d1:
        if st.button("B站示例", width="stretch", help="《铁拳教育》P1 深度拆解"):
            _load_demo("bilibili")
    with d2:
        if st.button("YouTube示例", width="stretch", help="MrBeast《真人鱿鱼游戏》9.9亿播放拆解"):
            _load_demo("youtube")

    # Session history (shown only when non-empty)
    history_items: List[AnalysisResult] = st.session_state.get("history", [])
    if history_items:
        st.divider()
        st.caption("本次分析记录")
        for idx, item in enumerate(history_items[:6]):
            short_title = (item.metadata.title or "自定义文本")[:16]
            if st.button(f"{short_title} · {item.created_at}", key=f"hist_{item.id}_{idx}", width="stretch"):
                st.session_state["active_result"] = item

    st.divider()

    # Local-only API key resolution (NEVER auto-loads owner secrets on public deployments!)
    local_deepseek_key = load_local_secret("DEEPSEEK_API_KEY")
    local_dify_key = load_local_secret("DIFY_API_KEY")
    local_bili_cookie = load_local_secret("BILIBILI_COOKIE")
    local_yt_key = load_local_secret("YOUTUBE_API_KEY")
    local_supadata_key = load_local_secret("SUPADATA_API_KEY")
    local_proxy = load_local_secret("PROXY_URL")
    persisted_cookie = get_persisted_cookie_path()

    # Concise connection status
    if IS_LOCAL:
        if local_deepseek_key or local_dify_key:
            st.caption("🟢 本地模式 · 已安全载入本机密钥")
        else:
            st.caption("🟡 本地模式 · 请在下方填入 API Key")
    else:
        st.caption("🔒 在线演示模式 · 仅支持浏览示例或填自有 Key")

    with st.expander("⚙️ 模型、Cookie 与高级设置", expanded=False):
        default_engine_idx = 0 if (local_deepseek_key and not local_dify_key) else 1
        engine_choice = st.selectbox(
            "推理引擎",
            options=["deepseek_direct", "chat_streaming", "workflow"],
            index=default_engine_idx,
            format_func=lambda x: {
                "deepseek_direct": "DeepSeek 直连（流式）",
                "chat_streaming": "Dify 对话工作流（流式）",
                "workflow": "Dify Workflow 编排",
            }[x],
        )

        # Session-only password input (never persisted to disk or HTML)
        key_placeholder = "已从本机安全载入（留空即使用）" if (
            IS_LOCAL and ((engine_choice == "deepseek_direct" and local_deepseek_key) or (engine_choice != "deepseek_direct" and local_dify_key))
        ) else "sk-..." if engine_choice == "deepseek_direct" else "app-..."

        manual_api_key = st.text_input(
            "API Key（仅当前会话生效，不会写入代码）",
            type="password",
            placeholder=key_placeholder,
        )

        dify_base_url = "https://api.deepseek.com" if engine_choice == "deepseek_direct" else "https://api.dify.ai/v1"
        if engine_choice != "deepseek_direct":
            dify_base_url = st.text_input("Dify Endpoint", value=dify_base_url)

        prompt_mode = st.selectbox(
            "审计模板",
            options=list(TEMPLATE_LABELS.keys()),
            format_func=lambda k: TEMPLATE_LABELS[k],
            index=0,
        )
        custom_prompt_text = ""
        if prompt_mode == "custom":
            custom_prompt_text = st.text_area("自定义 Prompt", height=120)

        st.markdown("---")
        st.caption("抓取加速配置（本地保存一次后免重复上传）")
        if IS_LOCAL:
            saved_cookie_upload = st.file_uploader("保存本地 cookies.txt", type=["txt"], key="sb_cookie_up")
            if saved_cookie_upload is not None:
                if st.button("保存到本地 cookies.txt", width="stretch"):
                    with open(DEFAULT_COOKIE_FILE, "wb") as f:
                        f.write(saved_cookie_upload.getbuffer())
                    st.toast("已保存到本地 cookies.txt", icon="✅")
                    st.rerun()
            if persisted_cookie:
                st.caption("✅ 已自动挂载本地 cookies.txt")
                if st.button("移除本地 cookies.txt", width="stretch"):
                    try:
                        os.remove(DEFAULT_COOKIE_FILE)
                        st.rerun()
                    except OSError:
                        pass

        manual_bili_cookie = st.text_input("B站 Cookie（选填，拉 AI 字幕）", type="password")
        manual_yt_key = st.text_input("YouTube Data API Key（选填，1秒免反爬）", type="password")
        manual_supadata_key = st.text_input("Supadata API Key（选填，0.5秒字幕）", type="password")
        manual_proxy = st.text_input("HTTP 代理（选填）", value=local_proxy if IS_LOCAL else "", placeholder="http://127.0.0.1:7890")

    # Resolve effective keys strictly honoring local-only isolation
    if engine_choice == "deepseek_direct":
        effective_api_key = (manual_api_key or "").strip() or (local_deepseek_key if IS_LOCAL else "")
    else:
        effective_api_key = (manual_api_key or "").strip() or (local_dify_key if IS_LOCAL else "")

    effective_bili_cookie = (manual_bili_cookie or "").strip() or (local_bili_cookie if IS_LOCAL else "")
    effective_yt_key = (manual_yt_key or "").strip() or (local_yt_key if IS_LOCAL else "")
    effective_supadata_key = (manual_supadata_key or "").strip() or (local_supadata_key if IS_LOCAL else "")
    effective_proxy = (manual_proxy or "").strip()


# -----------------------------------------------------------------------------
# Pipeline Helpers
# -----------------------------------------------------------------------------
def _run_fetch_step(raw_url_text: str) -> bool:
    clean_url = extract_video_url(raw_url_text)
    if not clean_url:
        st.warning("请先贴入 Bilibili 或 YouTube 视频链接。")
        return False

    with st.status("正在抓取视频数据、高赞热评与字幕...", expanded=False) as status:
        bundle = fetch_video_bundle(
            clean_url,
            cookie_path=persisted_cookie if IS_LOCAL else None,
            bilibili_cookie=effective_bili_cookie,
            youtube_api_key=effective_yt_key,
            proxy_url=effective_proxy,
            supadata_api_key=effective_supadata_key,
        )
        if bundle.success:
            st.session_state["last_fetched_url"] = clean_url
            st.session_state["fetched_meta"] = bundle.metadata
            st.session_state["fetched_metrics"] = bundle.metrics
            st.session_state["video_data_text"] = bundle.data_text
            st.session_state["transcript_text"] = bundle.transcript_text
            st.session_state["comments_text"] = bundle.comments_text
            st.session_state["fetch_warnings"] = bundle.warnings
            status.update(label=bundle.message, state="complete", expanded=False)
            return True

        status.update(label="抓取失败", state="error", expanded=True)
        st.error(bundle.message)
        return False


def _execute_analysis(raw_url_text: str, niche_keys: List[str], force_refresh: bool = False) -> None:
    transcript_val = (st.session_state.get("transcript_text") or "").strip()
    data_val = (st.session_state.get("video_data_text") or "").strip()
    comments_val = (st.session_state.get("comments_text") or "").strip()

    if not transcript_val and not data_val and not comments_val:
        st.session_state["corpus_expanded"] = True
        st.warning("请先贴入视频链接，或展开下方语料区手动粘贴文案。")
        return

    if not effective_api_key:
        if IS_LOCAL:
            st.error("尚未检测到本地 API Key。请在左侧「⚙️ 高级设置」填入 DeepSeek / Dify Key，或写入本地 `.streamlit/secrets.toml`。")
        else:
            st.error("当前为在线演示模式，请在左侧「⚙️ 高级设置」临时填入您自己的 API Key，或点击左侧示例免 Key 体验。")
        return

    clean_url = extract_video_url(raw_url_text)
    plat_now = detect_platform(clean_url)
    meta: VideoMetadata = st.session_state.get("fetched_meta") or VideoMetadata(
        platform=plat_now if plat_now != "manual" else "manual",
        url=clean_url,
        title="手动输入文案审计",
    )
    metrics: ComputedMetrics = st.session_state.get("fetched_metrics") or compute_metrics(meta)

    prompt_text, tpl_name = load_prompt_template(prompt_mode, meta.platform, custom_prompt_text)
    cache_key = build_cache_key(meta.platform, tpl_name, data_val, transcript_val, comments_val, niche_keys=niche_keys)
    cache_store: Dict[str, AnalysisResult] = st.session_state["analysis_cache"]

    if not force_refresh and cache_key in cache_store:
        cached_res = cache_store[cache_key]
        cached_res.cached = True
        st.session_state["active_result"] = cached_res
        return

    stream_placeholder = st.empty()
    with st.status("正在生成深度审计报告与国内二创热搜榜...", expanded=False) as status:
        def _on_stream_chunk(partial_text: str) -> None:
            preview = partial_text.split("```json")[0]
            stream_placeholder.markdown(preview + " ▌")

        try:
            res = run_dify_analysis(
                api_key=effective_api_key,
                video_data=data_val,
                transcript=transcript_val,
                comments=comments_val,
                system_prompt=prompt_text,
                metadata=meta,
                metrics=metrics,
                template_name=tpl_name,
                dify_base_url=dify_base_url,
                api_mode=engine_choice,
                on_chunk=_on_stream_chunk if engine_choice in ("chat_streaming", "deepseek_direct") else None,
                proxy_url=effective_proxy,
                niche_keys=niche_keys,
            )
            stream_placeholder.empty()
            status.update(label="分析完成", state="complete", expanded=False)

            cache_store[cache_key] = res
            st.session_state["active_result"] = res
            hist: List[AnalysisResult] = st.session_state["history"]
            st.session_state["history"] = [res] + [h for h in hist if h.id != res.id][:9]
        except Exception as e:
            stream_placeholder.empty()
            status.update(label="分析失败", state="error", expanded=True)
            st.error(str(e))


# -----------------------------------------------------------------------------
# Main Workspace — Guided Header & One-Click Input Bar
# -----------------------------------------------------------------------------
active_res: Optional[AnalysisResult] = st.session_state.get("active_result")
current_step = 3 if active_res is not None else (2 if st.session_state.get("selected_niches") else 1)
render_hero(active_step=current_step)

with st.container(border=True):
    with st.form("one_click_bar", border=False):
        bar_c1, bar_c2, bar_c3 = st.columns([5.6, 1.5, 1.15], vertical_alignment="bottom")
        with bar_c1:
            url_input = st.text_input(
                "视频链接或分享口令（回车直接分析）",
                key="video_url",
                placeholder="粘贴 B站 / b23.tv / YouTube 链接或整段分享文案...",
            )
        with bar_c2:
            one_click_clicked = st.form_submit_button("🚀 开始分析", type="primary", width="stretch")
        with bar_c3:
            fetch_only_clicked = st.form_submit_button("仅抓取", width="stretch")

    # Optional Video Category / Niche Influence Factor selector (multi-select pills)
    niche_options = list(NICHE_FACTORS.keys())
    selected_niches = st.pills(
        "二创选题分区影响因子（可选，多选让热搜标题更多元）",
        options=niche_options,
        format_func=lambda k: NICHE_FACTORS[k].label,
        selection_mode="multi",
        key="selected_niches",
    ) or []

    # Execute pipeline BEFORE instantiating manual corpus text areas
    cleaned_preview_url = extract_video_url(url_input)
    if one_click_clicked:
        if cleaned_preview_url:
            needs_fetch = (
                cleaned_preview_url != st.session_state.get("last_fetched_url")
                or not (st.session_state.get("transcript_text") or "").strip()
            )
            fetch_ok = _run_fetch_step(url_input) if needs_fetch else True
            if fetch_ok:
                st.session_state["corpus_expanded"] = False
                _execute_analysis(url_input, niche_keys=selected_niches, force_refresh=False)
        else:
            _execute_analysis(url_input, niche_keys=selected_niches, force_refresh=False)
    elif fetch_only_clicked:
        if _run_fetch_step(url_input):
            st.session_state["corpus_expanded"] = True

    with st.expander("手动编辑语料或上传 .srt 字幕", expanded=st.session_state["corpus_expanded"]):
        up_c1, up_c2 = st.columns([2, 1], vertical_alignment="bottom")
        with up_c1:
            uploaded_srt = st.file_uploader("上传本地字幕（.srt / .txt）", type=["srt", "txt"])
            if uploaded_srt is not None:
                sig = f"{uploaded_srt.name}:{uploaded_srt.size}"
                if sig != st.session_state.get("last_srt_sig"):
                    raw_sub = uploaded_srt.getvalue().decode("utf-8", errors="ignore")
                    st.session_state["transcript_text"] = clean_srt_content(raw_sub)
                    st.session_state["last_srt_sig"] = sig
                    st.toast(f"已解析字幕：{uploaded_srt.name}", icon="✅")
        with up_c2:
            if st.button("用微调后语料重算", width="stretch"):
                _execute_analysis(url_input, niche_keys=selected_niches, force_refresh=True)

        ed_c1, ed_c2, ed_c3 = st.columns([1, 1.35, 1.15])
        with ed_c1:
            st.text_area("基础数据", key="video_data_text", height=150)
        with ed_c2:
            st.text_area("视频文案 / 字幕", key="transcript_text", height=150)
        with ed_c3:
            st.text_area("高赞评论", key="comments_text", height=150)


# Soft warnings (concise)
if st.session_state.get("fetch_warnings"):
    for w in st.session_state["fetch_warnings"]:
        st.caption(f"💡 {w}")


# -----------------------------------------------------------------------------
# Main Results Dashboard — Clean Guided Empty State OR 2x2 Bento Grid
# -----------------------------------------------------------------------------
active_res = st.session_state.get("active_result")

if active_res is None:
    if st.session_state.get("fetched_meta") is not None:
        f_meta: VideoMetadata = st.session_state["fetched_meta"]
        f_metrics: ComputedMetrics = st.session_state["fetched_metrics"]
        render_video_banner(f_meta, "")
        render_kpi_strip(f_meta, f_metrics)

    st.html('<div style="height: 0.35rem"></div>')
    render_onboarding_cards()
    d_left, d_right = st.columns(2)
    with d_left:
        if st.button("📺 体验 B站《铁拳教育》完整拆解", width="stretch", key="empty_demo_bili"):
            _load_demo("bilibili")
            st.rerun()
    with d_right:
        if st.button("🌐 体验 YouTube MrBeast《真人鱿鱼游戏》拆解", width="stretch", key="empty_demo_yt"):
            _load_demo("youtube")
            st.rerun()
else:
    # Diversify Hot Search titles live using selected optional niche factors
    displayed_hot_titles = diversify_hot_titles(active_res, selected_niches)
    active_niche_labels = [NICHE_FACTORS[k].label for k in selected_niches if k in NICHE_FACTORS]

    # Compact utility bar
    act_c1, act_c2, act_c3, act_c4 = st.columns([5.6, 1.35, 1.35, 0.9])
    with act_c1:
        if active_res.used_fallback_viz:
            st.caption("图表已自动使用本地词频兜底渲染")
        else:
            st.caption(f"当前视图：{active_res.template_name}")
    with act_c2:
        export_md = _build_export_markdown(active_res, displayed_hot_titles)
        st.download_button(
            "导出 Markdown",
            data=export_md.encode("utf-8"),
            file_name=f"BEtube_{active_res.metadata.video_id or active_res.id}.md",
            mime="text/markdown",
            width="stretch",
        )
    with act_c3:
        if not active_res.is_demo:
            if st.button("重新生成", width="stretch"):
                _execute_analysis(url_input, niche_keys=selected_niches, force_refresh=True)
                st.rerun()
        else:
            other_key = "youtube" if active_res.platform == "bilibili" else "bilibili"
            other_label = "切到 YouTube 示例" if other_key == "youtube" else "切到 B站示例"
            if st.button(other_label, width="stretch"):
                _load_demo(other_key)
                st.rerun()
    with act_c4:
        if st.button("清空", width="stretch"):
            st.session_state["active_result"] = None
            st.rerun()

    render_video_banner(
        active_res.metadata,
        active_res.template_name,
        is_demo=active_res.is_demo,
        cached=active_res.cached,
    )
    render_kpi_strip(active_res.metadata, active_res.metrics)

    # =========================================================================
    # ROW 1: First-Glance Hot Search Board + Cached Interactive Charts
    # =========================================================================
    top_left, top_right = st.columns([1.18, 1.0], gap="medium")

    with top_left:
        if displayed_hot_titles:
            render_weibo_hot_titles(displayed_hot_titles, active_niche_labels=active_niche_labels)
            with st.expander("复制热搜标题与关键词", expanded=False):
                for item in displayed_hot_titles:
                    kws_str = " ".join(f"#{k}" for k in item.keywords)
                    st.code(f"{item.title}\n{kws_str}", language=None)
        else:
            with st.container(border=True):
                st.caption("暂无结构化标题，请查看下方「04 切片重构」。")

    with top_right:
        with st.container(border=True):
            st.markdown("##### 情绪与语料分析")
            viz_tab_names = ["情绪雷达", "词频权重", "词云图"]
            has_danmaku = bool(active_res.metadata.danmaku_timeline)
            if has_danmaku:
                viz_tab_names.append("弹幕波峰")

            viz_tabs = st.tabs(viz_tab_names)
            with viz_tabs[0]:
                if active_res.radar_chart:
                    rc = active_res.radar_chart
                    fig = draw_dynamic_radar(tuple(rc["dimensions"]), tuple(rc["scores"]))
                    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
            with viz_tabs[1]:
                if active_res.word_cloud:
                    fig = draw_keyword_ranking(tuple(sorted(active_res.word_cloud.items())))
                    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
            with viz_tabs[2]:
                if active_res.word_cloud:
                    wc_bytes = render_dark_wordcloud_png(tuple(sorted(active_res.word_cloud.items())))
                    st.image(wc_bytes, width="stretch")
            if has_danmaku:
                with viz_tabs[3]:
                    dm_pts = tuple(
                        (p.label, p.count, " / ".join(p.sample_texts) if p.sample_texts else "常规互动")
                        for p in active_res.metadata.danmaku_timeline
                    )
                    st.plotly_chart(
                        draw_danmaku_energy_curve(dm_pts),
                        width="stretch",
                        config={"displayModeBar": False},
                    )

    # =========================================================================
    # ROW 2: Deep Audit Report + Executable Remix Studio (Fragment-accelerated)
    # =========================================================================
    bot_left, bot_right = st.columns([1.18, 1.0], gap="medium")

    with bot_left:
        with st.container(border=True):
            st.markdown("##### 深度审计报告")
            secs = active_res.sections
            if len(secs) >= 3:
                r_tabs = st.tabs(["01 流量诊断", "02 情绪反推", "03 错位风险", "04 切片重构", "全文"])
                for tab_widget, key_num in zip(r_tabs[:4], ["01", "02", "03", "04"]):
                    with tab_widget:
                        st.markdown(secs.get(key_num, "_请查看「全文」标签页。_"))
                with r_tabs[4]:
                    with st.container(height=450, border=False):
                        st.markdown(active_res.raw_markdown)
            else:
                with st.container(height=470, border=False):
                    st.markdown(active_res.raw_markdown)

    with bot_right:
        with st.container(border=True):
            st.markdown("##### 二创执行台")
            s_tab1, s_tab2, s_tab3 = st.tabs(["高能剪辑单", "互动脚本", "多平台打法"])

            with s_tab1:
                render_clip_cues(extract_clip_cues(active_res))

            with s_tab2:
                _render_script_studio_fragment(active_res, displayed_hot_titles)

            with s_tab3:
                render_platform_matrix(build_platform_matrix(active_res))
