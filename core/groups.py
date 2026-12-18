"""分组名归一化：去掉 emoji / 图标 / 标点，只保留文字、数字、字母与必要空格.

数据源里的 group-title 常带装饰图标（☘️、📡、🪁…）或分隔符（·、/、括号），
会让同一分组被拆成多份（「浙江频道」与「☘️浙江频道」）。统一在解析入口清洗，
历史数据在载入时迁移一次，后续分组选择、列表显示、导出文件都只用清洗后的名字。
"""
from __future__ import annotations

import re
import unicodedata

_CJK_RANGES = (
    (0x3400, 0x9FFF),  # CJK 扩展 A / 汉字
    (0x3040, 0x30FF),  # 日文假名
    (0xAC00, 0xD7AF),  # 韩文
    (0xF900, 0xFAFF),  # 兼容汉字
)


def _is_cjk(ch: str) -> bool:
    cp = ord(ch)
    return any(lo <= cp <= hi for lo, hi in _CJK_RANGES)


def clean_group(name: str | None) -> str:
    """☘️浙江频道→浙江频道；🌊港·澳·台→港澳台；VOD Movies (EN)→VOD Movies EN.

    非「字母 / 数字 / 空格」的字符（emoji、变体选择符、标点、控制符）一律当分隔符；
    中文/日文/韩文之间的分隔空格再去掉，避免「港 澳 台」这种断裂写法。
    """
    raw = (name or "").strip()
    if not raw:
        return ""
    kept = []
    for ch in raw:
        category = unicodedata.category(ch)[0]
        kept.append(ch if (category in ("L", "N") or ch == " ") else " ")
    text = re.sub(r" +", " ", "".join(kept)).strip()
    # 两侧都是 CJK 文字的空格删除，反复处理直到稳定（"港 澳 台" → "港澳台"）
    while " " in text:
        merged = []
        changed = False
        for i, ch in enumerate(text):
            if (ch == " " and 0 < i < len(text) - 1
                    and _is_cjk(text[i - 1]) and _is_cjk(text[i + 1])):
                changed = True
                continue
            merged.append(ch)
        new_text = "".join(merged)
        if not changed or new_text == text:
            break
        text = new_text
    return text


def group_label(name: str | None, fallback: str = "未分组") -> str:
    """显示用：空分组统一兜底."""
    return clean_group(name) or fallback
