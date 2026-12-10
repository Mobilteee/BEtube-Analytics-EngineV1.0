from __future__ import annotations

import concurrent.futures
import http.cookiejar
import os
import re
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Tuple

import requests
import yt_dlp
from youtube_transcript_api import YouTubeTranscriptApi

from services.metrics import clean_srt_content, compute_metrics, format_duration
from services.models import DanmakuPeak, FetchedVideoData, VideoMetadata
from services.prompts import detect_platform, extract_video_url

_ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_COOKIE_FILE = os.path.join(_ROOT_DIR, "cookies.txt")

_DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Referer": "https://www.bilibili.com",
}


def get_persisted_cookie_path() -> Optional[str]:
    """Return workspace root cookies.txt if the user saved one for zero-upload reuse."""
    return DEFAULT_COOKIE_FILE if os.path.exists(DEFAULT_COOKIE_FILE) else None


def _build_proxies(proxy_url: Optional[str]) -> Optional[Dict[str, str]]:
    p = (proxy_url or "").strip()
    if not p:
        return None
    return {"http": p, "https": p}


def _parse_cookie_file_to_header(cookie_path: Optional[str], domain_filter: str = "bilibili") -> str:
    """Parse a Netscape cookies.txt (or raw Cookie string file) into an HTTP Cookie header."""
    if not cookie_path or not os.path.exists(cookie_path):
        return ""
    try:
        with open(cookie_path, "r", encoding="utf-8", errors="ignore") as f:
            lines = [line.strip() for line in f if line.strip()]
    except OSError:
        return ""

    if len(lines) == 1 and "=" in lines[0] and "\t" not in lines[0]:
        return lines[0]

    pairs: List[str] = []
    for line in lines:
        if line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) >= 7:
            domain, _, _, _, _, name, value = parts[:7]
            if not domain_filter or domain_filter in domain.lower():
                pairs.append(f"{name}={value}")
    return "; ".join(pairs)


def _extract_youtube_video_id(url: str) -> Optional[str]:
    """Extract 11-char YouTube video ID from /watch?v=, /live/, /shorts/, or youtu.be/ URLs."""
    patterns = [
        r"(?:v=|/v/|/embed/|/shorts/|/live/|youtu\.be/)([A-Za-z0-9_-]{11})",
    ]
    for pat in patterns:
        m = re.search(pat, url)
        if m:
            return m.group(1)
    return None


def _parse_iso8601_duration(iso_dur: str) -> int:
    """Parse YouTube ISO 8601 duration like 'PT25M42S' or 'PT1H3M5S' into seconds."""
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso_dur or "")
    if not m:
        return 0
    h = int(m.group(1) or 0)
    mins = int(m.group(2) or 0)
    s = int(m.group(3) or 0)
    return h * 3600 + mins * 60 + s


def _resolve_bvid(url: str, headers: Dict[str, str]) -> Tuple[Optional[str], str]:
    """Extract BV id directly or after resolving b23.tv short links."""
    match = re.search(r"(BV[a-zA-Z0-9]+)", url)
    if match:
        return match.group(1), url

    if "b23.tv" in url.lower() or "bili2233.cn" in url.lower():
        try:
            resp = requests.get(url, headers=headers, allow_redirects=True, timeout=10)
            resolved_url = resp.url
            match = re.search(r"(BV[a-zA-Z0-9]+)", resolved_url)
            if match:
                return match.group(1), resolved_url
        except requests.RequestException:
            pass
    return None, url


def _fetch_bilibili_ai_subtitle(aid: int, cid: int, headers: Dict[str, str]) -> Tuple[str, Optional[str]]:
    """
    Attempt to fetch Bilibili official CC / AI-generated subtitle JSON via player v2 API.
    Requires Bilibili Cookie (SESSDATA) for AI subtitles on most videos.
    """
    if not aid or not cid:
        return "", None
    try:
        resp = requests.get(
            f"https://api.bilibili.com/x/player/wbi/v2?aid={aid}&cid={cid}",
            headers=headers,
            timeout=10,
        )
        if resp.status_code != 200:
            return "", None
        j = resp.json()
        if j.get("code") != 0:
            return "", None
        sub_list = ((j.get("data") or {}).get("subtitle") or {}).get("subtitles") or []
        if not sub_list:
            return "", None

        # Prefer Chinese (ai-zh / zh-CN / zh-Hans) subtitle track
        chosen = sub_list[0]
        for track in sub_list:
            lan = str(track.get("lan", "")).lower()
            if "zh" in lan:
                chosen = track
                break

        sub_url = chosen.get("subtitle_url", "")
        if not sub_url:
            return "", None
        if sub_url.startswith("//"):
            sub_url = "https:" + sub_url

        sub_resp = requests.get(sub_url, headers=headers, timeout=10)
        if sub_resp.status_code != 200:
            return "", None
        body = (sub_resp.json() or {}).get("body") or []
        if not body:
            return "", None

        lines: List[str] = []
        last_bucket = -1
        for seg in body:
            start = float(seg.get("from", 0.0))
            txt = str(seg.get("content", "")).replace("\n", " ").strip()
            if not txt:
                continue
            bucket = int(start // 10)
            if bucket != last_bucket:
                lines.append(f"[{format_duration(int(start))}] {txt}")
                last_bucket = bucket
            else:
                lines.append(txt)

        if not lines:
            return "", None
        return clean_srt_content("\n".join(lines), max_chars=18000), chosen.get("lan_doc", "B站官方字幕")
    except Exception:
        return "", None


def _fetch_bilibili_danmaku_peaks(
    cid: int, duration_sec: int, headers: Dict[str, str], bucket_sec: int = 30
) -> List[DanmakuPeak]:
    """Fetch public Bilibili danmaku XML and aggregate into time buckets for energy curve."""
    if not cid:
        return []
    try:
        resp = requests.get(
            f"https://comment.bilibili.com/{cid}.xml",
            headers=headers,
            timeout=10,
        )
        if resp.status_code != 200 or not resp.content:
            return []
        resp.encoding = "utf-8"
        root = ET.fromstring(resp.content)
    except Exception:
        return []

    buckets: Dict[int, List[str]] = defaultdict(list)
    max_t = max(duration_sec, 60)
    for d_node in root.findall("d"):
        p_attr = d_node.attrib.get("p", "")
        text = (d_node.text or "").strip()
        if not p_attr or not text:
            continue
        try:
            sec = int(float(p_attr.split(",")[0]))
        except ValueError:
            continue
        if sec < 0:
            continue
        max_t = max(max_t, sec)
        bucket_idx = (sec // bucket_sec) * bucket_sec
        buckets[bucket_idx].append(text)

    if not buckets:
        return []

    if max_t // bucket_sec > 60:
        new_bucket_sec = max(60, int(max_t / 45 // 10) * 10)
        re_buckets: Dict[int, List[str]] = defaultdict(list)
        for sec_key, items in buckets.items():
            re_buckets[(sec_key // new_bucket_sec) * new_bucket_sec].extend(items)
        buckets = re_buckets
        bucket_sec = new_bucket_sec

    peaks: List[DanmakuPeak] = []
    for t in range(0, max_t + 1, bucket_sec):
        texts = buckets.get(t, [])
        top_samples = [w for w, _ in Counter(texts).most_common(3)]
        peaks.append(
            DanmakuPeak(
                time_sec=t,
                label=format_duration(t),
                count=len(texts),
                sample_texts=top_samples,
            )
        )
    return peaks


class _TimeoutSession(requests.Session):
    """Session with a guaranteed default timeout so transcript threads never hang."""
    def __init__(self, default_timeout: int = 8) -> None:
        super().__init__()
        self._default_timeout = default_timeout

    def request(self, method, url, **kwargs):
        kwargs.setdefault("timeout", self._default_timeout)
        return super().request(method, url, **kwargs)


def _build_yta_session(
    cookie_path: Optional[str] = None,
    proxies: Optional[Dict[str, str]] = None,
) -> requests.Session:
    """Build a timeout-guarded Session with user proxy and cookies.txt for fast youtube-transcript-api calls."""
    sess = _TimeoutSession(default_timeout=8)
    sess.headers.update({"User-Agent": _DEFAULT_HEADERS["User-Agent"]})
    if proxies:
        sess.proxies.update(proxies)
    if cookie_path and os.path.exists(cookie_path):
        try:
            jar = http.cookiejar.MozillaCookieJar()
            jar.load(cookie_path, ignore_discard=True, ignore_expires=True)
            sess.cookies = jar
        except Exception:
            pass
    return sess


def _fetch_youtube_transcript_via_supadata(
    clean_url: str,
    supadata_api_key: str,
    proxies: Optional[Dict[str, str]] = None,
) -> Optional[str]:
    """Ultra-fast (~0.5-1s) cloud transcript channel via Supadata REST API."""
    if not supadata_api_key or not supadata_api_key.strip():
        return None
    try:
        resp = requests.get(
            "https://api.supadata.ai/v1/youtube/transcript",
            params={"url": clean_url, "text": "false"},
            headers={"x-api-key": supadata_api_key.strip()},
            proxies=proxies,
            timeout=12,
        )
        if resp.status_code != 200:
            return None
        data = resp.json() or {}
        content = data.get("content")
        if isinstance(content, str) and content.strip():
            return clean_srt_content(content, max_chars=18000)
        if isinstance(content, list) and content:
            lines: List[str] = []
            last_bucket = -1
            for seg in content:
                if not isinstance(seg, dict):
                    continue
                offset_ms = float(seg.get("offset", 0) or 0)
                start_sec = int(offset_ms / 1000) if offset_ms > 500 else int(offset_ms)
                txt = str(seg.get("text", "")).replace("\n", " ").strip()
                if not txt:
                    continue
                bucket = start_sec // 10
                if bucket != last_bucket:
                    lines.append(f"[{format_duration(start_sec)}] {txt}")
                    last_bucket = bucket
                else:
                    lines.append(txt)
            if lines:
                return clean_srt_content("\n".join(lines), max_chars=18000)
    except Exception:
        return None
    return None


def _fetch_youtube_transcript_with_timestamps(
    video_id: str,
    clean_url: str = "",
    ytdlp_info: Optional[Dict[str, Any]] = None,
    cookie_path: Optional[str] = None,
    proxies: Optional[Dict[str, str]] = None,
    supadata_api_key: Optional[str] = None,
) -> Tuple[str, Optional[str]]:
    """
    3-channel fast YouTube subtitle fetcher:
    0) Supadata API (~0.5s cloud transcript, if key provided)
    1) youtube-transcript-api (0.8-1.5s direct Innertube POST with proxy + cookies)
    2) yt-dlp `subtitles` / `automatic_captions` JSON3 fallback
    """
    preferred_langs = ["zh-Hans", "zh-Hant", "zh", "en", "ko", "ja"]

    # Channel 0: Supadata ultra-fast REST API
    if supadata_api_key and clean_url:
        supa_txt = _fetch_youtube_transcript_via_supadata(clean_url, supadata_api_key, proxies=proxies)
        if supa_txt:
            return supa_txt, None

    # Channel 1: youtube-transcript-api with user proxy & cookies session
    try:
        snippets = None
        if hasattr(YouTubeTranscriptApi, "get_transcript"):
            snippets = YouTubeTranscriptApi.get_transcript(video_id, languages=preferred_langs)
        else:
            sess = _build_yta_session(cookie_path=cookie_path, proxies=proxies)
            api = YouTubeTranscriptApi(http_client=sess)
            try:
                snippets = api.fetch(video_id, languages=preferred_langs)
            except Exception:
                t_list = api.list(video_id)
                first_t = next(iter(t_list), None)
                if first_t is not None:
                    snippets = first_t.fetch()

        if snippets:
            lines: List[str] = []
            last_bucket = -1
            for item in snippets:
                if isinstance(item, dict):
                    start = float(item.get("start", 0.0))
                    txt = str(item.get("text", "")).replace("\n", " ").strip()
                else:
                    start = float(getattr(item, "start", 0.0))
                    txt = str(getattr(item, "text", "")).replace("\n", " ").strip()
                if not txt:
                    continue
                bucket = int(start // 10)
                if bucket != last_bucket:
                    lines.append(f"[{format_duration(int(start))}] {txt}")
                    last_bucket = bucket
                else:
                    lines.append(txt)
            if lines:
                return clean_srt_content("\n".join(lines), max_chars=18000), None
    except Exception:
        pass

    # Channel 2: yt-dlp extracted subtitle / auto-caption JSON3 track
    if isinstance(ytdlp_info, dict):
        for cap_key in ("subtitles", "automatic_captions"):
            cap_dict = ytdlp_info.get(cap_key) or {}
            if not isinstance(cap_dict, dict):
                continue
            picked_lang = None
            for lang in preferred_langs:
                if lang in cap_dict:
                    picked_lang = lang
                    break
            if not picked_lang and cap_dict:
                picked_lang = next(iter(cap_dict.keys()))
            if not picked_lang:
                continue
            formats = cap_dict.get(picked_lang) or []
            json3_url = next((f.get("url") for f in formats if f.get("ext") == "json3" and f.get("url")), None)
            if json3_url:
                try:
                    r = requests.get(json3_url, headers=_DEFAULT_HEADERS, proxies=proxies, timeout=12)
                    if r.status_code == 200:
                        events = (r.json() or {}).get("events") or []
                        lines = []
                        last_bucket = -1
                        for ev in events:
                            segs = ev.get("segs") or []
                            txt = "".join(str(s.get("utf8", "")) for s in segs).replace("\n", " ").strip()
                            if not txt:
                                continue
                            start_sec = int((ev.get("tStartMs") or 0) / 1000)
                            bucket = start_sec // 10
                            if bucket != last_bucket:
                                lines.append(f"[{format_duration(start_sec)}] {txt}")
                                last_bucket = bucket
                            else:
                                lines.append(txt)
                        if lines:
                            return clean_srt_content("\n".join(lines), max_chars=18000), None
                except Exception:
                    continue

    return "", "未检测到官方/自动字幕（如直播回放或无字幕视频），系统已自动启用「简介 + 高赞热评」无字幕快速审计模式。"


def _fetch_youtube_via_official_api(
    video_id: str,
    api_key: str,
    proxies: Optional[Dict[str, str]] = None,
) -> Tuple[VideoMetadata, List[Dict[str, object]]]:
    """Fast, anti-bot-free YouTube metadata & top comments fetcher using official Data API v3."""
    v_resp = requests.get(
        "https://www.googleapis.com/youtube/v3/videos",
        params={"part": "snippet,statistics,contentDetails", "id": video_id, "key": api_key},
        proxies=proxies,
        timeout=12,
    )
    v_resp.raise_for_status()
    items = (v_resp.json() or {}).get("items") or []
    if not items:
        raise ValueError(f"YouTube Data API 未找到视频 ID: {video_id}")

    item = items[0]
    snippet = item.get("snippet") or {}
    stats = item.get("statistics") or {}
    content = item.get("contentDetails") or {}
    thumbs = snippet.get("thumbnails") or {}
    cover = (
        (thumbs.get("high") or {}).get("url")
        or (thumbs.get("medium") or {}).get("url")
        or f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
    )

    meta = VideoMetadata(
        platform="youtube",
        video_id=video_id,
        url=f"https://www.youtube.com/watch?v={video_id}",
        title=snippet.get("title", ""),
        author=snippet.get("channelTitle", ""),
        category="YouTube Video",
        cover_url=cover,
        duration_sec=_parse_iso8601_duration(content.get("duration", "")),
        views=int(stats.get("viewCount", 0) or 0),
        likes=int(stats.get("likeCount", 0) or 0),
        comments_count=int(stats.get("commentCount", 0) or 0),
        description=snippet.get("description", "") or "",
    )

    valid_comments: List[Dict[str, object]] = []
    try:
        c_resp = requests.get(
            "https://www.googleapis.com/youtube/v3/commentThreads",
            params={
                "part": "snippet",
                "videoId": video_id,
                "order": "relevance",
                "maxResults": 100,
                "textFormat": "plainText",
                "key": api_key,
            },
            proxies=proxies,
            timeout=12,
        )
        if c_resp.status_code == 200:
            seen = set()
            for th in (c_resp.json() or {}).get("items") or []:
                top = ((th.get("snippet") or {}).get("topLevelComment") or {}).get("snippet") or {}
                txt = str(top.get("textDisplay") or "").replace("\n", " ").strip()
                like_cnt = int(top.get("likeCount", 0) or 0)
                if txt and txt not in seen and len(txt) >= 5:
                    seen.add(txt)
                    valid_comments.append({"text": txt, "likes": like_cnt})
    except Exception:
        pass

    return meta, valid_comments


def _build_fallback_transcript(meta: VideoMetadata, comments_text: str) -> str:
    """
    Synthesize a rich context transcript when a video has no accessible subtitles
    so one-click analysis NEVER blocks the user.
    """
    parts = [
        "【无官方字幕 · 系统已自动聚合标题、简介、弹幕与热评进入快速审计模式】",
        f"视频标题：{meta.title or '未知'}",
    ]
    if meta.author:
        parts.append(f"频道/UP主：{meta.author}")
    if meta.category:
        parts.append(f"分区/类型：{meta.category}")
    if meta.description:
        parts.append(f"\n【原视频完整简介与章节信息】\n{meta.description.strip()[:2500]}")
    if meta.danmaku_timeline:
        top_peaks = sorted(meta.danmaku_timeline, key=lambda p: p.count, reverse=True)[:6]
        peak_lines = [
            f"[{p.label}]（{p.count}条弹幕）{' / '.join(p.sample_texts[:3])}"
            for p in top_peaks
            if p.count > 0
        ]
        if peak_lines:
            parts.append("\n【真实观众弹幕高能波峰实录】\n" + "\n".join(peak_lines))
    if comments_text:
        parts.append("\n【受众核心反馈摘录（用于反推剧情高潮与爽点）】\n" + comments_text[:2800])
    return "\n".join(parts)


def build_data_summary_text(meta: VideoMetadata, metrics) -> str:
    """Create the formatted basic data block shown in the UI and sent to Dify."""
    parts = [metrics.to_prompt_block(meta)]
    if meta.description:
        desc_trimmed = meta.description.strip()[:1200]
        parts.append(f"\n【视频简介】\n{desc_trimmed}")
    return "\n".join(parts)


def fetch_video_bundle(
    url: str,
    cookie_path: Optional[str] = None,
    bilibili_cookie: Optional[str] = None,
    youtube_api_key: Optional[str] = None,
    proxy_url: Optional[str] = None,
    supadata_api_key: Optional[str] = None,
) -> FetchedVideoData:
    """
    One-click video bundle fetcher supporting:
    - Messy copied share text URL extraction
    - Persistent cookies.txt / BILIBILI_COOKIE auto-loading
    - Bilibili full stats + AI subtitle auto-fetch + danmaku peaks + multi-page replies
    - YouTube Data API v3 fast path OR yt-dlp + dual-channel timestamped subtitles
    - Zero-block fallback transcript mode when captions are unavailable
    """
    clean_url = extract_video_url(url)
    if not clean_url:
        return FetchedVideoData(success=False, message="请先粘贴有效的 YouTube 或 Bilibili 视频链接 / 分享文案。")

    platform = detect_platform(clean_url)
    effective_cookie_path = cookie_path or get_persisted_cookie_path()
    proxies = _build_proxies(proxy_url)
    warnings: List[str] = []
    valid_comments: List[Dict[str, object]] = []
    transcript_text = ""
    used_fallback_transcript = False

    try:
        if platform == "bilibili":
            headers = dict(_DEFAULT_HEADERS)
            cookie_header = (bilibili_cookie or "").strip() or _parse_cookie_file_to_header(
                effective_cookie_path, domain_filter="bilibili"
            )
            if cookie_header:
                headers["Cookie"] = cookie_header

            bvid, resolved_url = _resolve_bvid(clean_url, headers)
            if not bvid:
                return FetchedVideoData(success=False, message="未能识别到有效的 Bilibili BV 号，请检查粘贴的链接。")

            info_resp = requests.get(
                f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}",
                headers=headers,
                timeout=12,
            )
            info_resp.raise_for_status()
            info_json = info_resp.json()
            if info_json.get("code") != 0:
                return FetchedVideoData(
                    success=False,
                    message=f"B站基础数据接口返回错误：{info_json.get('message', '未知错误')}",
                )

            data = info_json["data"]
            stat = data.get("stat", {})
            aid = int(data.get("aid") or 0)
            cid = int(data.get("cid") or 0)
            cover = data.get("pic", "")
            if cover.startswith("http://"):
                cover = "https://" + cover[len("http://"):]

            meta = VideoMetadata(
                platform="bilibili",
                video_id=bvid,
                url=resolved_url,
                title=data.get("title", ""),
                author=(data.get("owner") or {}).get("name", ""),
                category=data.get("tname", ""),
                cover_url=cover,
                duration_sec=int(data.get("duration", 0) or 0),
                views=int(stat.get("view", 0) or 0),
                likes=int(stat.get("like", 0) or 0),
                comments_count=int(stat.get("reply", 0) or 0),
                coins=int(stat.get("coin", 0) or 0),
                favorites=int(stat.get("favorite", 0) or 0),
                shares=int(stat.get("share", 0) or 0),
                danmaku_count=int(stat.get("danmaku", 0) or 0),
                description=data.get("desc", "") or "",
            )

            # 1) Fetch Bilibili public danmaku peaks
            meta.danmaku_timeline = _fetch_bilibili_danmaku_peaks(cid, meta.duration_sec, headers)

            # 2) Attempt Bilibili official / AI subtitle auto-fetch
            transcript_text, sub_lang = _fetch_bilibili_ai_subtitle(aid, cid, headers)
            if not transcript_text:
                if not cookie_header:
                    warnings.append("未配置 B站 Cookie，无法直拉 B站官方 AI 字幕；已自动启用「简介+弹幕波峰+热评」快速审计模式（可在侧边栏一次配置永久复用）。")
                else:
                    warnings.append("该 B站视频暂无官方 AI 字幕，已自动启用「简介+弹幕波峰+热评」快速审计模式。")

            # 3) Fetch multi-page hot comments
            seen_texts = set()
            next_cursor = 0
            for page_idx in range(3):
                try:
                    reply_url = (
                        f"https://api.bilibili.com/x/v2/reply/main"
                        f"?next={next_cursor}&type=1&oid={aid}&mode=3&ps=20"
                    )
                    r_resp = requests.get(reply_url, headers=headers, timeout=10)
                    r_json = r_resp.json()
                    if r_json.get("code") != 0:
                        if page_idx == 0:
                            warnings.append(
                                f"B站热评接口受风控限制（{r_json.get('message', '需配置 Cookie')}），建议在侧边栏一次配置 B站 Cookie。"
                            )
                        break
                    r_data = r_json.get("data") or {}
                    replies = r_data.get("replies") or []
                    if not replies:
                        break
                    for r in replies:
                        text = (r.get("content", {}).get("message") or "").replace("\n", " ").strip()
                        like_cnt = int(r.get("like", 0) or 0)
                        if (
                            text
                            and text not in seen_texts
                            and "回复 @" not in text
                            and "回复@" not in text
                            and len(text) >= 5
                        ):
                            seen_texts.add(text)
                            valid_comments.append({"text": text, "likes": like_cnt})

                    cursor = r_data.get("cursor") or {}
                    if cursor.get("is_end"):
                        break
                    next_cursor = cursor.get("next", next_cursor + 1)
                except Exception:
                    break

        else:
            video_id = _extract_youtube_video_id(clean_url)
            ytdlp_info: Optional[Dict[str, Any]] = None

            def _fetch_yt_meta_and_comments() -> Tuple[VideoMetadata, List[Dict[str, object]], Optional[Dict[str, Any]]]:
                # Fast anti-bot-free path via official YouTube Data API v3 (~1s)
                if youtube_api_key and youtube_api_key.strip() and video_id:
                    m_obj, c_list = _fetch_youtube_via_official_api(
                        video_id, youtube_api_key.strip(), proxies=proxies
                    )
                    return m_obj, c_list, None

                # Ultra-fast slim yt-dlp config:
                # 1) Proper DICT extractor_args (fixes bug where list format ignored max_comments!)
                # 2) max_comments=['60','60','0','0'] -> Top 60 parent comments ONLY, 0 nested replies!
                # 3) player_skip=['js','configs'] + disable DASH/HLS -> skips 2MB player JS deciphering!
                ydl_opts: Dict[str, Any] = {
                    "quiet": True,
                    "skip_download": True,
                    "extract_flat": False,
                    "getcomments": True,
                    "youtube_include_dash_manifest": False,
                    "youtube_include_hls_manifest": False,
                    "extractor_args": {
                        "youtube": {
                            "comment_sort": ["top"],
                            "max_comments": ["60", "60", "0", "0"],
                            "player_skip": ["js", "configs"],
                        }
                    },
                    "ignore_no_formats_error": True,
                    "no_warnings": True,
                    "socket_timeout": 10,
                    "retries": 1,
                }
                if effective_cookie_path and os.path.exists(effective_cookie_path):
                    ydl_opts["cookiefile"] = effective_cookie_path
                if proxy_url and proxy_url.strip():
                    ydl_opts["proxy"] = proxy_url.strip()

                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(clean_url, download=False)

                vid = info.get("id", video_id or "")
                categories = info.get("categories") or []
                m_obj = VideoMetadata(
                    platform="youtube",
                    video_id=vid,
                    url=info.get("webpage_url") or clean_url,
                    title=info.get("title", ""),
                    author=info.get("uploader") or info.get("channel") or "",
                    category=", ".join(categories) if categories else "",
                    cover_url=info.get("thumbnail", ""),
                    duration_sec=int(info.get("duration", 0) or 0),
                    views=int(info.get("view_count", 0) or 0),
                    likes=int(info.get("like_count", 0) or 0),
                    comments_count=int(info.get("comment_count", 0) or 0),
                    description=info.get("description", "") or "",
                )

                c_list: List[Dict[str, object]] = []
                seen_texts = set()
                for c in info.get("comments") or []:
                    text = (c.get("text") or "").replace("\n", " ").strip()
                    try:
                        like_cnt = int(c.get("like_count") or 0)
                    except (TypeError, ValueError):
                        like_cnt = 0
                    if (
                        text
                        and text not in seen_texts
                        and "回复 @" not in text
                        and "回复@" not in text
                        and len(text) >= 5
                    ):
                        seen_texts.add(text)
                        c_list.append({"text": text, "likes": like_cnt})
                return m_obj, c_list, info

            # Run Subtitle Fetch (Supadata / youtube-transcript-api) IN PARALLEL with Metadata + Top Comments!
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                meta_future = pool.submit(_fetch_yt_meta_and_comments)
                sub_future = (
                    pool.submit(
                        _fetch_youtube_transcript_with_timestamps,
                        video_id,
                        clean_url,
                        None,
                        effective_cookie_path,
                        proxies,
                        supadata_api_key,
                    )
                    if video_id
                    else None
                )
                meta, valid_comments, ytdlp_info = meta_future.result()
                if sub_future is not None:
                    transcript_text, sub_warn = sub_future.result()
                else:
                    transcript_text, sub_warn = "", None

            # Fallback to yt-dlp caption JSON3 ONLY if parallel Channel 0/1 returned empty
            if not transcript_text and meta.video_id and ytdlp_info:
                transcript_text, sub_warn = _fetch_youtube_transcript_with_timestamps(
                    meta.video_id,
                    clean_url=clean_url,
                    ytdlp_info=ytdlp_info,
                    cookie_path=effective_cookie_path,
                    proxies=proxies,
                    supadata_api_key=None,
                )
            if not transcript_text and sub_warn:
                warnings.append(sub_warn)

        # Compute deterministic metrics & sort top comments
        metrics = compute_metrics(meta)
        valid_comments.sort(key=lambda x: int(x["likes"]), reverse=True)
        comments_lines = [
            f"{i + 1}. [👍赞: {c['likes']}] {c['text']}"
            for i, c in enumerate(valid_comments[:100])
        ]
        comments_text = "\n".join(comments_lines)
        data_text = build_data_summary_text(meta, metrics)

        # Never block one-click flow if subtitles are missing
        if not transcript_text.strip():
            transcript_text = _build_fallback_transcript(meta, comments_text)
            used_fallback_transcript = True

        sub_status = "含自动字幕" if not used_fallback_transcript else "无字幕降级模式"
        return FetchedVideoData(
            success=True,
            message=f"成功解析 {meta.platform.upper()} 元数据、{len(comments_lines)} 条高赞热评（{sub_status}）。",
            metadata=meta,
            metrics=metrics,
            data_text=data_text,
            transcript_text=transcript_text,
            comments_text=comments_text,
            warnings=warnings,
            used_fallback_transcript=used_fallback_transcript,
        )

    except Exception as e:
        err_msg = str(e)
        hint = "（若是 YouTube 连接超时或风控，请在左侧「抓取与 Cookie 配置」填入本地代理或 YouTube Data API Key，或保存一次 cookies.txt）"
        return FetchedVideoData(
            success=False,
            message=f"抓取失败：{err_msg} {hint}",
        )
