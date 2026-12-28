"""M3U / TXT 解析、频道名归一化、黑白名单与去重."""
from __future__ import annotations

import json
import re
import unicodedata
from typing import List, Optional, Tuple
from urllib.parse import urlparse

from .groups import clean_group  # noqa: E402
from .models import Entry

TAG_RE = re.compile(r'([\w-]+)="([^"]*)"')
QUALITY_RE = re.compile(
    r'(?i)[\s\(\[\-_【]*('
    r'\d{3,4}[pPiI]|4[kK]|8[kK]|FHD|UHD|HD|SD|蓝光|高清|超清|标清|流畅|'
    r'高码|低码|倍速|备用\d*|线路\d*|主线路|源\d*'
    r')[\s\)\]\-_】]*$'
)
# HLS 播放列表（master 变体列表 / media 分片列表）的特征标签。
HLS_PLAYLIST_TAGS = (
    "#ext-x-stream-inf", "#ext-x-targetduration", "#ext-x-media-sequence",
    "#ext-x-discontinuity", "#ext-x-map", "#ext-x-key", "#ext-x-version",
)
HEADER_KEY_MAP = {
    "http-user-agent": "User-Agent",
    "user-agent": "User-Agent",
    "http-referrer": "Referer",
    "http-referer": "Referer",
    "referer": "Referer",
    "http-origin": "Origin",
    "origin": "Origin",
    "http-cookie": "Cookie",
    "cookie": "Cookie",
}
# 同行多地址分隔符：仅当 # / ; / ； 后紧跟 http(s):// 时才视为新地址。
# 这样 URL 自身的查询参数（?a=1;b=2）与 fragment（#t=1）不会被误拆。
INLINE_URL_SPLIT_RE = re.compile(r"[#;；]\s*(?=https?://)", re.I)
WHITESPACE_RE = re.compile(r"\s")


def is_http_url(value: str) -> bool:
    v = (value or "").strip()
    if not v.lower().startswith(("http://", "https://")):
        return False
    try:
        return bool(urlparse(v).netloc)
    except ValueError:
        return False


def split_inline_urls(value: str) -> List[str]:
    """严格拆分同一行内以 # / ; / ； 分隔的多条 http(s) 地址.

    规则：
    1. 分隔符后必须紧跟 http:// 或 https:// 才切分，避免误伤 URL 查询参数
       中的分号与 fragment 中的 #；
    2. 每段必须是单个合法 http(s) URL：无空白、有主机名、不含控制字符；
    3. 不合规片段直接丢弃，绝不让「粘连的多地址」冒充一条有效线路。
    """
    raw = (value or "").strip()
    if not raw:
        return []
    out: List[str] = []
    for part in INLINE_URL_SPLIT_RE.split(raw):
        u = part.strip()
        if WHITESPACE_RE.search(u) or not is_http_url(u):
            continue
        if any(ord(ch) < 32 for ch in u):
            continue
        out.append(u)
    return out


def clean_name(name: str) -> str:
    """去掉常见画质/线路后缀，保留可读频道名."""
    s = (name or "").strip().strip("\u3000")
    previous = None
    while previous != s:
        previous = s
        s = QUALITY_RE.sub("", s).strip(" -\u3000")
    s = re.sub(r"\s+", " ", s).strip()
    return s or "未命名频道"


def name_key(name: str) -> str:
    s = clean_name(name).lower()
    return re.sub(r"[\s\-_:：·\.、,，'\"()（）\[\]【】]", "", s)


# ---- 央视 CCTV 编号台归一：同一电视台的不同写法合并为同一频道 ----
CCTV_RE = re.compile(r"^cctv[\s\-_·．]*(\d{1,2})\s*(\+)?\s*(.*)$", re.I)
# 编号后的台别描述词：整段都由这些词组成才视为同一台（长词在前，避免前缀误剥）
_CCTV_GENRE_WORDS = tuple(sorted({
    "综合", "财经", "综艺", "中文国际", "体育", "体育赛事", "电影",
    "国防军事", "军事", "农业农村", "农业", "电视剧", "纪录", "记录", "纪实",
    "科教", "戏曲", "社会与法", "新闻", "少儿", "音乐", "奥林匹克", "外语",
    "频道", "高清", "超清", "标清",
}, key=len, reverse=True))
# 地区 / 版本后缀：不同信号源，保留版本词，不与主台合并
_CCTV_VERSION_RE = re.compile(
    r"(欧洲|美洲|亚洲|北美|东南亚|香港|澳门|海外|欧版|美版|港版|澳版|"
    r"\(\s*(欧|美|欧洲|美洲|亚洲|北美|东南亚|香港|澳门|海外)\s*\))"
)


def _strip_cctv_genres(rest: str) -> str:
    """剥离台别描述词，返回未识别的残余文本（空字符串表示纯台别描述）."""
    s = re.sub(r"[\s\-_·．/｜|,，、()（）【】\[\]]+", "", rest).upper()
    changed = True
    while s and changed:
        changed = False
        for word in _CCTV_GENRE_WORDS:
            upper = word.upper()
            if s.startswith(upper):
                s = s[len(upper):]
                changed = True
                break
    return s


def cctv_identity(name: str) -> Optional[Tuple[str, str]]:
    """央视编号台的规范显示名与归并键；非编号台 / 版本台返回 None.

    例：CCTV-8 电视剧 / CCTV8 / CCTV-08 → ("CCTV-8", "cctv8")
        CCTV-9纪录 / CCTV9 → ("CCTV-9", "cctv9")
        CCTV-5+ / CCTV5 PLUS → ("CCTV-5+", "cctv5+")
        CCTV-4 中文国际(欧) → None（保留为独立频道）
    """
    raw = unicodedata.normalize("NFKC", clean_name(name or ""))
    upper = raw.upper()
    if not upper.startswith("CCTV"):
        return None
    match = CCTV_RE.match(raw)
    if not match:
        return None
    number = int(match.group(1))
    if number <= 0:
        return None
    plus = bool(match.group(2))
    rest = (match.group(3) or "").strip()
    if rest and re.sub(r"[\s\-_·．]+", "", rest).upper() == "PLUS":
        plus = True
        rest = ""
    if rest:
        if _CCTV_VERSION_RE.search(rest):
            return None
        if _strip_cctv_genres(rest):
            return None
    suffix = "+" if plus else ""
    return f"CCTV-{number}{suffix}", f"cctv{number}{suffix}"


def channel_key(name: str) -> str:
    """频道归并键：央视编号台按规范编号归并，其余沿用 name_key."""
    info = cctv_identity(name)
    return info[1] if info else name_key(name)


def canonical_channel_name(name: str) -> str:
    """输出用显示名：央视编号台统一为 CCTV-N，其余保持原名."""
    info = cctv_identity(name)
    return info[0] if info else (name or "")


def _url_host_name(url: str) -> str:
    try:
        host = urlparse(url).hostname or "未命名频道"
        parts = host.split(".")
        return clean_name(parts[-2] if len(parts) >= 2 else host)
    except Exception:
        return "未命名频道"


def _parse_option_headers(line: str) -> dict:
    """从 #EXTVLCOPT / #KODIPROP / #EXTHTTP 提取请求头."""
    out: dict = {}
    low = line.lower()
    if low.startswith("#extvlcopt:") or low.startswith("#kodiprop:"):
        body = line.split(":", 1)[1].strip()
        key, _, value = body.partition("=")
        mapped = HEADER_KEY_MAP.get(key.strip().lower())
        if mapped and value.strip():
            out[mapped] = value.strip()
    elif low.startswith("#exthttp:"):
        body = line.split(":", 1)[1].strip()
        try:
            data = json.loads(body)
            if isinstance(data, dict):
                for k, v in data.items():
                    if isinstance(k, str) and isinstance(v, str):
                        out[k] = v
        except (ValueError, TypeError):
            pass
    return out


def parse_m3u(text: str, source: str = "local") -> List[Entry]:
    entries: List[Entry] = []
    pending: dict | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        upper = line.upper()
        if upper.startswith("#EXTM3U"):
            continue
        if upper.startswith("#EXTINF"):
            # 先剥离带引号的属性，再按第一个逗号取显示名：
            # 这样 tvg-name / 显示名中含逗号（如「浙江,财经」）也不会把属性混进台名。
            body = line.split(":", 1)[1] if ":" in line else line
            attrs = {k.lower(): v for k, v in TAG_RE.findall(body)}
            display = TAG_RE.sub("", body).lstrip().partition(",")[2].strip()
            name = clean_name(display or attrs.get("tvg-name") or "")
            pending = {
                "name": name,
                "group": clean_group(attrs.get("group-title") or ""),
                "logo": (attrs.get("tvg-logo") or "").strip(),
                "headers": {},
            }
            continue
        if line.startswith("#"):
            if pending is not None:
                pending["headers"].update(_parse_option_headers(line))
            continue
        urls = split_inline_urls(line)
        if not urls and "://" in line and not INLINE_URL_SPLIT_RE.search(line) \
                and not WHITESPACE_RE.search(line):
            # 非 http(s) 协议（如 rtmp://）仍交给 filter_entries 归类为「协议不支持」
            urls = [line]
        if not urls:
            continue
        if pending is None:
            pending = {
                "name": _url_host_name(urls[0]),
                "group": "",
                "logo": "",
                "headers": {},
            }
        for url in urls:
            entries.append(
                Entry(
                    name=pending["name"],
                    url=url,
                    group=pending["group"],
                    key=channel_key(pending["name"]),
                    source=source,
                    logo=pending["logo"],
                    headers=dict(pending["headers"]),
                )
            )
        pending = None
    return entries


def parse_txt(text: str, source: str = "local") -> List[Entry]:
    entries: List[Entry] = []
    group = ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("//"):
            continue
        if re.search(r"[,，]\s*#genre#\s*$", line, re.I):
            group = clean_group(re.split(r"[,，]", line, maxsplit=1)[0])
            continue

        name, rest = "", line
        if "," in line or "，" in line:
            parts = re.split(r"[,，]", line, maxsplit=1)
            name, rest = parts[0].strip(), parts[1].strip()
        else:
            match = re.match(r"^(.*?)\s+(https?://\S+)$", line)
            if match:
                name, rest = match.group(1).strip(), match.group(2).strip()
            elif is_http_url(line):
                name, rest = "", line
            else:
                continue

        urls = split_inline_urls(rest)
        if not urls and "://" in rest and not INLINE_URL_SPLIT_RE.search(rest) \
                and not WHITESPACE_RE.search(rest):
            urls = [rest]
        if not urls:
            continue
        for url in urls:
            display = clean_name(name) if name else _url_host_name(url)
            entries.append(
                Entry(
                    name=display,
                    url=url,
                    group=group,
                    key=channel_key(display),
                    source=source,
                )
            )
    return entries


def parse_auto(text: str, source: str = "local") -> List[Entry]:
    """自动识别 m3u / txt；订阅内容本身就是 HLS 播放列表时当作单条源.

    注意：HLS media 播放列表同样带 #EXTINF（后跟相对 .ts 分片路径），
    若当成频道列表交给 parse_m3u，相对路径会被全部跳过、结果变成 0 条。
    因此对带分片/变体标签的播放列表，直接把订阅 URL 本身作为一条可播放源。
    """
    if not text or not text.strip():
        return []
    head = text[:4000].lower()
    if "#extm3u" in head or "#extinf" in head or "#ext-x-" in head:
        is_hls_playlist = "#extm3u" in head and any(tag in head for tag in HLS_PLAYLIST_TAGS)
        if is_hls_playlist:
            url = source.split("subscribe:", 1)[1] if source.startswith("subscribe:") else ""
            if url:
                name = _url_host_name(url)
                return [
                    Entry(
                        name=name,
                        url=url,
                        key=channel_key(name),
                        source=source,
                    )
                ]
            return []
        return parse_m3u(text, source)
    return parse_txt(text, source)


def filter_entries(entries: List[Entry], settings: dict) -> Tuple[List[Entry], int, List[Tuple[Entry, str]]]:
    """应用协议校验、黑白名单与 URL 去重，并返回被过滤项及原因."""
    black_kw = [str(k).strip().lower() for k in settings.get("blacklist_keywords", []) if str(k).strip()]
    black_host = [str(k).strip().lower() for k in settings.get("blacklist_hosts", []) if str(k).strip()]
    white_kw = [str(k).strip().lower() for k in settings.get("whitelist_keywords", []) if str(k).strip()]
    dedupe = bool(settings.get("dedupe", True))
    out: List[Entry] = []
    skipped: List[Tuple[Entry, str]] = []
    seen: set = set()
    for entry in entries:
        if not is_http_url(entry.url):
            scheme = entry.url.split(":", 1)[0] if ":" in entry.url else "无协议"
            skipped.append((entry, f"协议不支持：{scheme}"))
            continue
        low = f"{entry.name} {entry.url}".lower()
        matched = next((k for k in black_kw if k in low), "")
        if matched:
            skipped.append((entry, f"命中黑名单关键词：{matched}"))
            continue
        host = (urlparse(entry.url).hostname or "").lower()
        blocked_host = next((k for k in black_host if k in host), "")
        if blocked_host:
            skipped.append((entry, f"命中黑名单域名：{blocked_host}"))
            continue
        if white_kw and not any(k in low for k in white_kw):
            skipped.append((entry, "未命中白名单关键词"))
            continue
        if dedupe:
            norm = entry.url.strip().rstrip("/?")
            if norm in seen:
                skipped.append((entry, "重复 URL"))
                continue
            seen.add(norm)
        if not entry.key:
            entry.key = channel_key(entry.name)
        out.append(entry)
    return out, len(skipped), skipped
