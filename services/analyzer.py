from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests

from services.metrics import clean_srt_content, extract_fallback_keywords
from services.models import AnalysisResult, ComputedMetrics, HotTitleItem, VideoMetadata
from services.niche import build_niche_prompt_addon


def build_cache_key(
    platform: str,
    template_name: str,
    data_text: str,
    transcript: str,
    comments: str,
    niche_keys: Optional[List[str]] = None,
) -> str:
    niches_sig = ",".join(sorted(niche_keys or []))
    raw = f"{platform}|{template_name}|{niches_sig}|{data_text[:800]}|{transcript[:3000]}|{comments[:2000]}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _extract_json_block(full_text: str) -> Tuple[str, Optional[Dict[str, Any]]]:
    """
    Resiliently extract the visualization JSON block from LLM markdown output,
    stripping the trailing `### 💻 05 ...` section header and JSON code fence.
    """
    json_data: Optional[Dict[str, Any]] = None
    cleaned = full_text or ""

    # Pattern 1: fenced ```json ... ``` or ``` ... ```
    patterns = [
        r"```json\s*\r?\n?(.*?)\r?\n?```",
        r"```\s*\r?\n?(\{[\s\S]*?\"radar_chart\"[\s\S]*?\})\r?\n?```",
    ]
    matched_span = None
    for pat in patterns:
        m = re.search(pat, cleaned, re.DOTALL | re.IGNORECASE)
        if m:
            candidate = m.group(1).strip()
            # Fix minor trailing commas before } or ]
            candidate_fixed = re.sub(r",\s*([}\]])", r"\1", candidate)
            try:
                parsed = json.loads(candidate_fixed)
                if isinstance(parsed, dict):
                    json_data = parsed
                    matched_span = m.span()
                    break
            except json.JSONDecodeError:
                continue

    if matched_span:
        cleaned = (cleaned[: matched_span[0]] + cleaned[matched_span[1] :]).strip()
    elif json_data is None:
        # Pattern 2: Unfenced raw JSON object containing radar_chart near the end
        m_raw = re.search(r'(\{\s*"radar_chart"[\s\S]*\})\s*$', cleaned)
        if m_raw:
            candidate_fixed = re.sub(r",\s*([}\]])", r"\1", m_raw.group(1).strip())
            try:
                parsed = json.loads(candidate_fixed)
                if isinstance(parsed, dict):
                    json_data = parsed
                    cleaned = cleaned[: m_raw.start()].strip()
            except json.JSONDecodeError:
                pass

    # Strip leftover section 05 heading (e.g., "### 💻 05 数据可视化大屏...")
    cleaned = re.sub(
        r"\n*#{1,4}\s*💻?\s*05[^\n]*数据可视化[^\n]*\s*$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    ).strip()

    return cleaned, json_data


def _validate_viz_payload(
    json_data: Optional[Dict[str, Any]], comments_text: str, transcript_text: str
) -> Tuple[Dict[str, Any], Dict[str, int], bool]:
    """Validate radar_chart & word_cloud; provide safe deterministic fallback if missing."""
    used_fallback = False
    radar: Optional[Dict[str, Any]] = None
    keywords: Optional[Dict[str, int]] = None

    if isinstance(json_data, dict):
        rc = json_data.get("radar_chart")
        if isinstance(rc, dict):
            dims = rc.get("dimensions")
            scores = rc.get("scores")
            if (
                isinstance(dims, list)
                and isinstance(scores, list)
                and len(dims) >= 3
                and len(dims) == len(scores)
            ):
                safe_scores = []
                for s in scores:
                    try:
                        val = max(0, min(100, int(round(float(s)))))
                    except (TypeError, ValueError):
                        val = 50
                    safe_scores.append(val)
                radar = {"dimensions": [str(d) for d in dims], "scores": safe_scores}

        wc = json_data.get("word_cloud")
        raw_kw = wc.get("keywords") if isinstance(wc, dict) else (wc if isinstance(wc, dict) else None)
        if isinstance(raw_kw, dict) and len(raw_kw) >= 3:
            cleaned_kw: Dict[str, int] = {}
            for k, v in raw_kw.items():
                try:
                    cleaned_kw[str(k).strip()] = max(10, min(100, int(round(float(v)))))
                except (TypeError, ValueError):
                    continue
            if cleaned_kw:
                keywords = cleaned_kw

    if radar is None:
        used_fallback = True
        radar = {
            "dimensions": ["爽感冲击力", "情绪共鸣度", "叙事节奏感", "话题争议度", "切片重构潜力"],
            "scores": [78, 74, 70, 68, 82],
        }

    if keywords is None:
        used_fallback = True
        keywords = extract_fallback_keywords(comments_text, transcript_text)

    return radar, keywords, used_fallback


def split_report_sections(markdown_text: str) -> Dict[str, str]:
    """
    Split the 4-part Mobiliteee audit report into structured tabs:
    keys: "01", "02", "03", "04" (empty dict if format deviates significantly).
    """
    sections: Dict[str, str] = {}
    if not markdown_text:
        return sections

    # Match headings like "### 📊 01 ..." or "📊 01 ..."
    header_pat = re.compile(
        r"(?m)^(?:#{1,4}\s*)?(?:📊|🧠|⚠️|🔄)?\s*(0[1-4])\s+[^\n]+$"
    )
    matches = list(header_pat.finditer(markdown_text))
    if not matches:
        return sections

    for idx, m in enumerate(matches):
        sec_num = m.group(1)
        start = m.start()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(markdown_text)
        body = markdown_text[start:end].strip()
        # Normalize plain-line section headers into proper Markdown H3
        if not body.startswith("#"):
            first_nl = body.find("\n")
            if first_nl != -1:
                body = f"### {body[:first_nl].strip()}\n\n{body[first_nl + 1:].strip()}"
            else:
                body = f"### {body}"
        sections[sec_num] = body

    return sections


def extract_recommended_titles(section_04: str) -> List[str]:
    """Extract reconstructed viral titles from Section 04 for one-click copy cards."""
    if not section_04:
        return []
    titles: List[str] = []
    # Capture lines containing 【...】 followed by quoted or colon-delimited titles
    for line in section_04.splitlines():
        clean_line = line.strip().lstrip("-*0123456789. ")
        if "【" in clean_line and "】" in clean_line and ("：" in clean_line or ":" in clean_line):
            # Ignore generic section bullet headers like "**本土爆款标题重构**"
            if "重构" in clean_line[:12] or "黄金" in clean_line[:12]:
                continue
            titles.append(clean_line.replace("**", "").strip())
    return titles[:5]


def _pick_keywords_for_title(title_text: str, angle: str, word_cloud: Dict[str, int]) -> List[str]:
    """Pick 3-4 focused keywords for a title by matching word_cloud + title nouns."""
    picked: List[str] = []
    # 1. Prefer high-weight words from word_cloud that appear in the title
    sorted_wc = [w for w, _ in sorted(word_cloud.items(), key=lambda kv: kv[1], reverse=True)]
    for w in sorted_wc:
        if w in title_text and w not in picked:
            picked.append(w)
        if len(picked) >= 3:
            break

    # 2. Extract quoted terms / bracketed concepts / strong 2-5 char tokens from the title
    quoted = re.findall(r"[‘'“\"《]([^’'”\"》]{2,10})[’'”\"》]", title_text)
    for q in quoted:
        q_clean = q.strip()
        if q_clean and q_clean not in picked:
            picked.append(q_clean)
        if len(picked) >= 4:
            break

    # 3. Pad with angle & top word_cloud keywords so every row always has 3-4 crisp tags
    if angle and len(angle) <= 8 and angle not in picked and len(picked) < 4:
        picked.append(angle.rstrip("型"))
    for w in sorted_wc:
        if len(picked) >= 4:
            break
        if w not in picked:
            picked.append(w)

    return picked[:4]


def build_hot_titles_board(
    json_data: Optional[Dict[str, Any]],
    extracted_titles: List[str],
    word_cloud: Dict[str, int],
) -> List[HotTitleItem]:
    """
    Parse structured `hot_titles` from LLM JSON; if absent (e.g. legacy Dify workflow),
    automatically synthesize a ranked Weibo Hot Search list from Section 04 titles + keywords.
    """
    default_tags = ["爆", "沸", "热", "热", "新"]
    default_scores = [98, 94, 90, 86, 82]

    parsed_items: List[HotTitleItem] = []
    if isinstance(json_data, dict) and isinstance(json_data.get("hot_titles"), list):
        for idx, raw in enumerate(json_data["hot_titles"][:6]):
            if not isinstance(raw, dict):
                continue
            title_str = str(raw.get("title") or "").strip().strip("“”\"'")
            if not title_str:
                continue
            angle = str(raw.get("angle") or "爆款选题").strip()
            raw_kws = raw.get("keywords")
            kws = [str(k).strip().lstrip("#") for k in raw_kws if str(k).strip()] if isinstance(raw_kws, list) else []
            if len(kws) < 2:
                kws = _pick_keywords_for_title(title_str, angle, word_cloud)
            tag = str(raw.get("tag") or default_tags[min(idx, len(default_tags) - 1)]).strip()
            if tag not in ("爆", "沸", "热", "新", "荐"):
                tag = default_tags[min(idx, len(default_tags) - 1)]
            try:
                score = max(60, min(100, int(round(float(raw.get("heat_score", default_scores[min(idx, 4)]))))))
            except (TypeError, ValueError):
                score = default_scores[min(idx, len(default_scores) - 1)]
            parsed_items.append(
                HotTitleItem(
                    rank=idx + 1,
                    title=title_str,
                    angle=angle,
                    keywords=kws[:4],
                    tag=tag,
                    heat_score=score,
                )
            )
        if parsed_items:
            parsed_items.sort(key=lambda x: x.heat_score, reverse=True)
            for i, item in enumerate(parsed_items):
                item.rank = i + 1
            return parsed_items

    # Fallback synthesis from Section 04 Markdown titles
    synthesized: List[HotTitleItem] = []
    for idx, line in enumerate(extracted_titles[:5]):
        angle_match = re.search(r"【([^】]+)】", line)
        angle = angle_match.group(1).strip() if angle_match else "二创选题"
        # Strip leading 【...】： and surrounding quotes/parenthetical notes
        clean_t = re.sub(r"^【[^】]+】\s*[：:]?\s*", "", line).strip()
        clean_t = re.sub(r"[（(][^）)]*[）)]\s*$", "", clean_t).strip().strip("“”\"'")
        if not clean_t:
            clean_t = line
        synthesized.append(
            HotTitleItem(
                rank=idx + 1,
                title=clean_t,
                angle=angle,
                keywords=_pick_keywords_for_title(clean_t, angle, word_cloud),
                tag=default_tags[min(idx, len(default_tags) - 1)],
                heat_score=default_scores[min(idx, len(default_scores) - 1)],
            )
        )
    return synthesized


def run_dify_analysis(
    api_key: str,
    video_data: str,
    transcript: str,
    comments: str,
    system_prompt: str,
    metadata: VideoMetadata,
    metrics: ComputedMetrics,
    template_name: str,
    dify_base_url: str = "https://api.dify.ai/v1",
    api_mode: str = "chat_streaming",  # "chat_streaming" | "chat_blocking" | "workflow" | "deepseek_direct"
    on_chunk: Optional[Callable[[str], None]] = None,
    timeout: int = 120,
    proxy_url: Optional[str] = None,
    niche_keys: Optional[List[str]] = None,
) -> AnalysisResult:
    """
    Call Dify Chat/Workflow API or direct DeepSeek OpenAI-compatible API with timeout,
    niche factor prompt injection, resilient JSON parsing, section splitting, and fallback charts.
    """
    if not api_key or not api_key.strip():
        raise ValueError("未配置有效 API Key，请在本地运行环境配置或于侧边栏高级设置中临时填入。")

    base = dify_base_url.rstrip("/")
    headers = {
        "Authorization": f"Bearer {api_key.strip()}",
        "Content-Type": "application/json",
    }
    proxies = {"http": proxy_url.strip(), "https": proxy_url.strip()} if (proxy_url and proxy_url.strip()) else None

    safe_transcript = clean_srt_content(transcript, max_chars=18000)
    safe_comments = (comments or "")[:12000]
    safe_data = (video_data or "")[:6000]
    final_prompt = system_prompt + build_niche_prompt_addon(niche_keys or [])

    inputs_payload = {
        "video_data": safe_data,
        "transcript": safe_transcript,
        "comments": safe_comments,
    }

    full_response = ""

    if api_mode == "deepseek_direct":
        ds_url = f"{base}/chat/completions" if "deepseek" in base else "https://api.deepseek.com/chat/completions"
        user_content = (
            f"【视频基础数据】\n{safe_data}\n\n"
            f"【视频文案/字幕】\n{safe_transcript}\n\n"
            f"【核心评论区样本】\n{safe_comments}"
        )
        payload = {
            "model": "deepseek-chat",
            "messages": [
                {"role": "system", "content": final_prompt},
                {"role": "user", "content": user_content},
            ],
            "stream": True,
            "temperature": 0.7,
        }
        with requests.post(ds_url, headers=headers, json=payload, stream=True, proxies=proxies, timeout=timeout) as resp:
            if resp.status_code >= 400:
                raise RuntimeError(f"DeepSeek API 请求失败 (HTTP {resp.status_code}): {resp.text[:260]}")
            chunks: List[str] = []
            for raw_line in resp.iter_lines(decode_unicode=True):
                if not raw_line or not raw_line.startswith("data:"):
                    continue
                json_part = raw_line[5:].strip()
                if not json_part or json_part == "[DONE]":
                    continue
                try:
                    event = json.loads(json_part)
                except json.JSONDecodeError:
                    continue
                delta = ((event.get("choices") or [{}])[0].get("delta") or {}).get("content") or ""
                if delta:
                    chunks.append(delta)
                    if on_chunk:
                        on_chunk("".join(chunks))
            full_response = "".join(chunks)
    elif api_mode == "workflow":
        url = f"{base}/workflows/run"
        payload = {
            "inputs": {**inputs_payload, "system_prompt": final_prompt},
            "response_mode": "blocking",
            "user": "mobiliteee_betube_v3",
        }
        resp = requests.post(url, headers=headers, json=payload, proxies=proxies, timeout=timeout)
        if resp.status_code >= 400:
            raise RuntimeError(f"Dify Workflow API 错误 (HTTP {resp.status_code}): {resp.text[:300]}")
        data = resp.json()
        outputs = (data.get("data") or {}).get("outputs") or {}
        full_response = (
            outputs.get("text")
            or outputs.get("report")
            or outputs.get("answer")
            or json.dumps(outputs, ensure_ascii=False)
        )
    elif api_mode == "chat_streaming":
        url = f"{base}/chat-messages"
        payload = {
            "inputs": inputs_payload,
            "query": final_prompt,
            "response_mode": "streaming",
            "user": "mobiliteee_betube_v3",
        }
        with requests.post(url, headers=headers, json=payload, stream=True, proxies=proxies, timeout=timeout) as resp:
            if resp.status_code >= 400:
                raise RuntimeError(f"Dify API 请求失败 (HTTP {resp.status_code}): {resp.text[:300]}")
            chunks = []
            for raw_line in resp.iter_lines(decode_unicode=True):
                if not raw_line or not raw_line.startswith("data:"):
                    continue
                json_part = raw_line[5:].strip()
                if not json_part:
                    continue
                try:
                    event = json.loads(json_part)
                except json.JSONDecodeError:
                    continue
                evt_type = event.get("event")
                if evt_type in ("message", "agent_message"):
                    delta = event.get("answer", "")
                    if delta:
                        chunks.append(delta)
                        if on_chunk:
                            on_chunk("".join(chunks))
                elif evt_type == "error":
                    raise RuntimeError(f"Dify 执行异常：{event.get('message', '未知流式错误')}")
            full_response = "".join(chunks)
    else:
        url = f"{base}/chat-messages"
        payload = {
            "inputs": inputs_payload,
            "query": final_prompt,
            "response_mode": "blocking",
            "user": "mobiliteee_betube_v3",
        }
        resp = requests.post(url, headers=headers, json=payload, proxies=proxies, timeout=timeout)
        if resp.status_code >= 400:
            raise RuntimeError(f"Dify API 请求失败 (HTTP {resp.status_code}): {resp.text[:300]}")
        result_json = resp.json()
        if "code" in result_json and "answer" not in result_json:
            raise RuntimeError(f"Dify 返回错误：{result_json.get('message', result_json)}")
        full_response = result_json.get("answer", "")

    if not full_response.strip():
        raise RuntimeError("Dify 返回了空内容，请检查工作流配置或 API 额度。")

    cleaned_md, raw_json = _extract_json_block(full_response)
    radar, word_cloud, used_fallback = _validate_viz_payload(raw_json, safe_comments, safe_transcript)
    sections = split_report_sections(cleaned_md)
    extracted_titles = extract_recommended_titles(sections.get("04", cleaned_md))
    hot_titles = build_hot_titles_board(raw_json, extracted_titles, word_cloud)

    return AnalysisResult(
        id=uuid.uuid4().hex[:8],
        created_at=datetime.now().strftime("%H:%M:%S"),
        platform=metadata.platform,
        template_name=template_name,
        metadata=metadata,
        metrics=metrics,
        raw_markdown=cleaned_md,
        sections=sections,
        radar_chart=radar,
        word_cloud=word_cloud,
        extracted_titles=extracted_titles,
        hot_titles=hot_titles,
        used_fallback_viz=used_fallback,
        is_demo=False,
        cached=False,
    )
