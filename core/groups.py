"""分组名归一化：去掉 emoji / 图标 / 标点，只保留文字、数字、字母与必要空格.

数据源里的 group-title 常带装饰图标（☘️、📡、🪁…）或分隔符（·、/、括号），
会让同一分组被拆成多份（「浙江频道」与「☘️浙江频道」）。统一在解析入口清洗，
历史数据在载入时迁移一次，后续分组选择、列表显示、导出文件都只用清洗后的名字。
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path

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


class GroupOverrides:
    """手动改过的分组：URL → 分组名，落盘后跨检测 / 重启一直保留.

    数据源解析出来的分组会被 clean_group 清洗，但每次全量检测 / 重测都会用
    源文件里的分组覆盖登记簿；用户手动改过的分组记在这张表里，解析、登记、
    验证结果、导出与输出文件都优先取这里的值。
    """

    def __init__(self, path: Path):
        self.path = Path(path)
        self.data: dict[str, str] = {}
        self.load()

    def load(self) -> None:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            raw = payload.get("overrides") or {}
            self.data = {}
            for url, group in raw.items():
                cleaned = clean_group(str(group))
                if url and cleaned:
                    self.data[str(url)] = cleaned
        except (OSError, ValueError, TypeError):
            self.data = {}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(
                {
                    "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "overrides": self.data,
                },
                ensure_ascii=False, indent=2,
            ),
            encoding="utf-8",
        )

    def get(self, url: str) -> str | None:
        return self.data.get(url)

    def apply(self, url: str, group: str | None) -> str:
        """手动分组优先，否则用清洗后的原始分组."""
        return self.get(url) or clean_group(group)

    def set(self, urls, group: str) -> int:
        cleaned = clean_group(group)
        if not cleaned:
            return 0
        targets = {str(url) for url in urls if url}
        for url in targets:
            self.data[url] = cleaned
        if targets:
            self.save()
        return len(targets)

    def groups(self) -> list[str]:
        return sorted(set(self.data.values()), key=str.casefold)

    def remove(self, url: str) -> bool:
        if url not in self.data:
            return False
        self.data.pop(url, None)
        self.save()
        return True
