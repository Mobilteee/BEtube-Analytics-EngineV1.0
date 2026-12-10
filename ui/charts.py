from __future__ import annotations

import io
import os
import random
from typing import Any, Dict, List, Tuple

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from services.models import DanmakuPeak

_ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@st.cache_data(show_spinner=False)
def draw_dynamic_radar(dims: Tuple[str, ...], scores: Tuple[int, ...]) -> go.Figure:
    """Calm, high-legibility dark Plotly polar radar chart (cached)."""
    d_list = list(dims) or ["爽感", "共鸣", "节奏", "话题", "切片潜力"]
    s_list = list(scores) or [70, 70, 70, 70, 70]

    dims_closed = d_list + [d_list[0]]
    scores_closed = s_list + [s_list[0]]

    fig = go.Figure()
    fig.add_trace(
        go.Scatterpolar(
            r=scores_closed,
            theta=dims_closed,
            fill="toself",
            fillcolor="rgba(122, 162, 247, 0.16)",
            line=dict(color="#7AA2F7", width=2.2),
            marker=dict(color="#E5484D", size=6, line=dict(color="#14151A", width=1.4)),
            hovertemplate="<b>%{theta}</b><br>评分: %{r} / 100<extra></extra>",
        )
    )
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#C4C8D4", family="-apple-system, PingFang SC, Microsoft YaHei, sans-serif", size=12),
        polar=dict(
            bgcolor="rgba(255,255,255,0.015)",
            radialaxis=dict(
                visible=True,
                range=[0, 100],
                tickvals=[25, 50, 75, 100],
                tickfont=dict(size=10, color="#6B7080"),
                gridcolor="rgba(255,255,255,0.08)",
                linecolor="rgba(255,255,255,0.05)",
            ),
            angularaxis=dict(
                gridcolor="rgba(255,255,255,0.08)",
                linecolor="rgba(255,255,255,0.10)",
                tickfont=dict(size=12, color="#E2E5EC"),
            ),
        ),
        showlegend=False,
        height=355,
        margin=dict(l=48, r=48, t=30, b=30),
    )
    return fig


@st.cache_data(show_spinner=False)
def draw_keyword_ranking(items: Tuple[Tuple[str, int], ...]) -> go.Figure:
    """Cached horizontal bar ranking with restrained coral/slate-blue palette."""
    sorted_items = sorted(items, key=lambda kv: kv[1], reverse=True)[:14]
    items_asc = list(reversed(sorted_items))
    words = [k for k, _ in items_asc]
    weights = [v for _, v in items_asc]

    max_w = max(weights) if weights else 100
    colors = [
        "#E5484D" if (w / max_w) >= 0.88 else ("#7AA2F7" if (w / max_w) >= 0.65 else "#566380")
        for w in weights
    ]

    fig = go.Figure(
        go.Bar(
            x=weights,
            y=words,
            orientation="h",
            marker=dict(color=colors, opacity=0.9),
            text=[f"{w}" for w in weights],
            textposition="outside",
            textfont=dict(color="#9AA2B2", family="Consolas, monospace", size=11),
            hovertemplate="<b>%{y}</b><br>权重: %{x}<extra></extra>",
        )
    )
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#C4C8D4", family="-apple-system, PingFang SC, Microsoft YaHei, sans-serif", size=12),
        xaxis=dict(
            range=[0, max(112, int(max_w * 1.15))],
            showgrid=True,
            gridcolor="rgba(255,255,255,0.05)",
            zeroline=False,
            tickfont=dict(size=10, color="#6B7080"),
            title=None,
        ),
        yaxis=dict(
            showgrid=False,
            tickfont=dict(size=12, color="#E2E5EC"),
            title=None,
        ),
        height=365,
        margin=dict(l=12, r=32, t=12, b=14),
    )
    return fig


@st.cache_data(show_spinner=False)
def render_dark_wordcloud_png(items: Tuple[Tuple[str, int], ...]) -> bytes:
    """
    Lazy-import WordCloud & Matplotlib and cache rasterized PNG bytes so reruns
    take 0ms instead of reloading 9.7MB simhei.ttf on every interaction.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from wordcloud import WordCloud

    keyword_dict = dict(items)
    font_candidate = os.path.join(_ROOT_DIR, "simhei.ttf")
    font_path = font_candidate if os.path.exists(font_candidate) else None

    palette = ["#E5484D", "#7AA2F7", "#ECEEF2", "#A5B4CC", "#D9A760", "#848A99"]

    def _color_func(word, font_size, position, orientation, random_state=None, **kwargs):
        if font_size >= 62:
            return "#E5484D"
        if font_size >= 44:
            return "#7AA2F7"
        rng = random_state or random
        return rng.choice(palette[2:])

    wc = WordCloud(
        font_path=font_path,
        width=840,
        height=420,
        background_color="#14151A",
        color_func=_color_func,
        max_words=32,
        prefer_horizontal=0.9,
        margin=6,
        random_state=42,
    ).generate_from_frequencies(keyword_dict)

    buf = io.BytesIO()
    fig, ax = plt.subplots(figsize=(7.5, 3.75), dpi=130)
    fig.patch.set_facecolor("#14151A")
    ax.set_facecolor("#14151A")
    ax.imshow(wc, interpolation="bilinear")
    ax.axis("off")
    plt.tight_layout(pad=0)
    fig.savefig(buf, format="png", facecolor="#14151A", bbox_inches="tight", pad_inches=0)
    plt.close(fig)
    return buf.getvalue()


@st.cache_data(show_spinner=False)
def draw_danmaku_energy_curve(points: Tuple[Tuple[str, int, str], ...]) -> go.Figure:
    """Cached area sparkline for Bilibili danmaku energy peaks."""
    df = pd.DataFrame(points, columns=["时间", "弹幕数", "热词"])

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=df["时间"],
            y=df["弹幕数"],
            mode="lines+markers",
            fill="tozeroy",
            fillcolor="rgba(122, 162, 247, 0.14)",
            line=dict(color="#7AA2F7", width=2.2, shape="spline"),
            marker=dict(color="#ECEEF2", size=5, line=dict(color="#14151A", width=1)),
            customdata=df["热词"],
            hovertemplate="<b>%{x}</b><br>弹幕: %{y} 条<br>热词: %{customdata}<extra></extra>",
        )
    )

    if len(points) >= 3:
        top_peaks = sorted(points, key=lambda p: p[1], reverse=True)[:2]
        for lbl, cnt, _ in top_peaks:
            if cnt > 0:
                fig.add_annotation(
                    x=lbl,
                    y=cnt,
                    text=f"波峰 {lbl}",
                    showarrow=True,
                    arrowhead=0,
                    arrowcolor="#E5484D",
                    ax=0,
                    ay=-24,
                    font=dict(color="#E88286", size=10, family="Consolas, monospace"),
                    bgcolor="rgba(20, 21, 26, 0.92)",
                    bordercolor="rgba(229, 72, 77, 0.4)",
                    borderwidth=1,
                    borderpad=3,
                )

    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#C4C8D4", family="-apple-system, PingFang SC, Microsoft YaHei, sans-serif", size=11),
        xaxis=dict(showgrid=False, tickfont=dict(color="#848A99", family="Consolas, monospace", size=10)),
        yaxis=dict(
            showgrid=True,
            gridcolor="rgba(255,255,255,0.05)",
            zeroline=False,
            tickfont=dict(color="#6B7080", size=10),
            title="弹幕数",
        ),
        height=320,
        margin=dict(l=36, r=18, t=28, b=24),
    )
    return fig
