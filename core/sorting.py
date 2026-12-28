"""结果与导出排序：分组优先级 + 中文拼音自然数 + 同台线路质量.

排序规则由 settings 控制：
  export_sort_mode: pinyin（默认，中文按拼音、数字按数值）/ natural / original
  group_priority:   置顶分组名列表（按先后顺序输出）
未列入优先级的分组按源条数降序，再按名称排；「未分组」始终排最后。
"""
from __future__ import annotations

import contextlib
import locale
import re

from .groups import clean_group, group_label
from .parser import channel_key

SORT_MODES = ("pinyin", "natural", "original")
SORT_MODE_LABELS = {
    "pinyin": "拼音 + 自然数（推荐）",
    "natural": "自然数 / 字母",
    "original": "原顺序（按数据源顺序）",
}
DEFAULT_GROUP_PRIORITY = [
    "央视频道", "卫视频道", "港澳台", "体育频道", "儿童频道", "国际台",
]

_NUM_RE = re.compile(r"(\d+)")
_KEY_CACHE: dict[tuple[bool, str], tuple] = {}


@contextlib.contextmanager
def _collation(pinyin: bool):
    """临时启用 zh_CN 排序规则（拼音），退出时恢复，避免影响全局."""
    old = locale.setlocale(locale.LC_COLLATE)
    ok = False
    if pinyin:
        try:
            locale.setlocale(locale.LC_COLLATE, "zh_CN.UTF-8")
            ok = True
        except locale.Error:
            locale.setlocale(locale.LC_COLLATE, old)
    try:
        yield ok
    finally:
        if ok:
            locale.setlocale(locale.LC_COLLATE, old)


def _tokens(text: str, zh: bool) -> tuple:
    """把字符串拆成「文本 / 数字」段：数字按数值比较，中文按拼音（zh=True）."""
    cache_key = (zh, text)
    hit = _KEY_CACHE.get(cache_key)
    if hit is not None:
        return hit
    tokens = []
    for part in _NUM_RE.split(text.casefold()):
        if not part:
            continue
        if part.isdigit():
            tokens.append((0, int(part), b""))
        else:
            tokens.append((1, 0, locale.strxfrm(part) if zh else part))
    value = tuple(tokens) or ((1, 0, b"" if zh else ""),)
    _KEY_CACHE[cache_key] = value
    return value


def name_sort_key(name: str, zh: bool = True) -> tuple:
    """频道名排序键：归一化后按拼音自然数，原名仅作同键时的次序."""
    raw = (name or "").strip()
    return (_tokens(channel_key(raw) or raw.casefold(), zh), _tokens(raw.casefold(), zh))


def priority_groups(settings: dict | None = None) -> list[str]:
    """用户置顶的分组顺序（清洗、去重、保序）."""
    raw = (settings or {}).get("group_priority")
    if raw is None:
        raw = DEFAULT_GROUP_PRIORITY
    if isinstance(raw, str):
        raw = [line for line in raw.splitlines()]
    seen: set[str] = set()
    out: list[str] = []
    for name in raw or []:
        cleaned = clean_group(str(name))
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            out.append(cleaned)
    return out


def group_sort_key(group: str, priority: list[str], counts: dict, zh: bool = True) -> tuple:
    """分组排序键：置顶组 → 条数降序 → 名称；未分组最后."""
    label = group_label(group)
    if label == "未分组":
        return (3, 0, 0, name_sort_key(label, zh))
    if label in priority:
        return (0, priority.index(label), 0, name_sort_key(label, zh))
    return (2, 0, -int(counts.get(label, 0) or 0), name_sort_key(label, zh))


def sort_groups(groups, settings: dict | None = None, counts: dict | None = None) -> list[str]:
    """按当前设置给分组名列表排序."""
    mode = (settings or {}).get("export_sort_mode", "pinyin")
    if mode == "original":
        return list(groups)
    zh = mode == "pinyin"
    priority = priority_groups(settings)
    counts = counts or {}
    with _collation(zh) as ok:
        use_zh = zh and ok
        return sorted(
            groups,
            key=lambda g: group_sort_key(g, priority, counts, use_zh),
        )


def _field(obj, name: str, default=None):
    return obj.get(name, default) if isinstance(obj, dict) else getattr(obj, name, default)


def sort_channels(channels: list[dict], settings: dict | None = None,
                  group_counts: dict | None = None) -> list[dict]:
    """统一给输出频道排序：分组顺序 → 组内台名 → 同台线路质量.

    不改变入参；mode=original 时原样返回。
    """
    channels = list(channels or [])
    mode = (settings or {}).get("export_sort_mode", "pinyin")
    if mode == "original" or not channels:
        return channels
    zh = mode == "pinyin"
    priority = priority_groups(settings)
    counts: dict[str, int] = dict(group_counts or {})
    if not group_counts:
        for channel in channels:
            group = group_label(_field(channel, "group"))
            counts[group] = counts.get(group, 0) + len(_field(channel, "sources") or ())
    with _collation(zh) as ok:
        use_zh = zh and ok
        buckets: dict[str, list[dict]] = {}
        for channel in channels:
            group = group_label(_field(channel, "group"))
            buckets.setdefault(group, []).append(channel)
        out: list[dict] = []
        for group in sorted(buckets,
                            key=lambda g: group_sort_key(g, priority, counts, use_zh)):
            ordered = sorted(
                buckets[group],
                key=lambda c: name_sort_key(_field(c, "name") or "", use_zh),
            )
            for channel in ordered:
                sources = sorted(
                    _field(channel, "sources") or (),
                    key=lambda r: (
                        bool(_field(r, "deep_ok")),
                        float(_field(r, "speed_kbs") or 0),
                        -float(_field(r, "delay_ms") or 0),
                    ),
                    reverse=True,
                )
                item = dict(channel)
                item["sources"] = sources
                out.append(item)
        return out
