#!/usr/bin/env python3
"""macOS 桌面端：数据源 / 单次验证 / 验证结果 / 所有数据源管理 / 设置 五页结构."""
from __future__ import annotations

import copy
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from types import SimpleNamespace
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))

from core import __version__ as APP_VERSION  # noqa: E402
from core.api import ApiServer  # noqa: E402
from core.config import DEFAULT_SETTINGS, Config  # noqa: E402
from core.engine import Engine  # noqa: E402
from core.checker import check_entry  # noqa: E402
from core.fetcher import decode_bytes  # noqa: E402
from core.groups import GroupCatalog, GroupOverrides, clean_group, group_label  # noqa: E402
from core.models import Entry  # noqa: E402
from core.parser import parse_auto  # noqa: E402
from core.sorting import SORT_MODE_LABELS, sort_channels  # noqa: E402
from core.writer import (  # noqa: E402
    build_channels, render_m3u, render_txt, rewrite_result_groups,
)

HELP_TEXT = """IPTV直播源测试（简易版）使用说明

页面按使用流程排列：数据源 → 单次验证 → 验证结果 → 所有数据源管理 → 设置。
界面统一采用白天主题，不随 macOS 深色 / 浅色外观切换。

1. 数据源
   · 顶部状态栏显示当前生效的「文件源 / 订阅源 / 输入源」数量与条数。
   · 每个模块标题右侧显示条数合计；文件源、订阅源列表里每项后面
     显示该源解析出的条数（文件源实时解析，订阅源为最近一次运行的统计，
     跑完一次更新后显示）。
   · 文件源：点「添加文件…」选本地 m3u/txt；添加、移除、清空后自动保存。
   · 订阅源：点「添加订阅源」在弹框里粘贴地址（每行一个，# 开头为注释），
     可点「粘贴内容」一次性替换、或 ⌘V 逐条追加；⌘↩ 或点蓝色「保存」
     即写入配置并生效，Esc 取消；移除、清空同样自动保存。
   · 输入源：用 ⌘V、右键「粘贴」或点「粘贴内容」按钮（用剪贴板替换整段），
     标题右侧会实时显示「N 行未保存」；必须点「保存输入数据」才生效。
   · 三个模块各自独立保存，互不影响；标题右侧显示各自数量。
   · 支持标准 M3U（tvg-name / group-title / 台标 / 自定义请求头）、
     TXT 的「分组,#genre#」+「频道名,地址」，以及每行一个纯 URL。
   · 同一频道多条地址可分行写，也可在同一行用 # 或 ; 分隔；仅当分隔符后
     紧跟 http(s):// 才拆成独立线路，URL 自身的查询参数分号与 # 片段保留。
   · 完整 M3U 频道列表会整体解析；只有「每行一个纯 URL」的订阅链接列表
     才会被展开抓取（最多 30 个地址）。
   · 只校验 http/https；mitv://、p3p:// 等协议会标为「已过滤」，
     显示在运行结果表格和 CSV 明细里，不会静默丢弃。

2. 单次验证
   · 顶部「有效源」显示当前生效的文件源 / 订阅源 / 输入源数量，「刷新」重读配置。
   · 「选择源检测」打开弹窗勾选源，并在弹窗内直接点「排重检测」或「全量检测」
     开始验证；勾选状态会保留，影响页面上的「排重检测」「全量检测」，
     未勾选或全选 = 检测全部源。弹窗可全选 / 清空 / 刷新源列表，
     页面只显示当前源范围提示，不再常驻勾选区。
   · 只检测选中源时，结果文件会合并保留未选中源的上次成功结果，不会丢频道。
   · 「排重检测」只检测「所有数据源管理」登记簿里没有的新地址，
     原来检测过的地址一律跳过；结果文件合并上次成功源写出。
   · 「全量检测」把范围内的所有地址重新检测一遍（包括测过的），点击后有二次确认。
   · 「停止」中断当前批次；进度、全部检测结果（含失败与已过滤）、日志在此查看。
   · 日志区「清空日志」只清窗口显示，不动磁盘日志；「复制全部」可整段拷出。
   · 流程：采集 → 频道名清洗去重 → 逐条 HTTP 流探测（延迟/速率/内容）
     → ffprobe 深度校验 → 按频道分组排序 → 写出结果。
   · 某次没解析出任何频道时会跳过写入，保留上一版 result 文件，避免被空结果覆盖。

3. 验证结果
   · 分「验证成功」「验证失败」两个子页（参考所有数据源管理页）：
     只显示本次单次验证的实测结果，不载入任何历史数据，重启或下次检测后清空。
     「验证成功」含「首次验证成功」「最新验证成功」两列；「验证失败」显示
     失败 / 已过滤源及失败原因。
   · 「打开输出目录」可直达 result 文件所在位置；排重检测 / 选择源检测合并
     上次成功结果只写入 result 文件，不回填到本页。
   · 搜索与排序对两个子页同时生效：范围可选「全部 / 频道 / 分组 / 地址 /
     分辨率 / 深度校验 / 来源 / 状态 / 失败原因」，关键词支持空格分隔多条件；
     点击表头可在正 / 倒序间切换，分辨率按宽×高数值排序。
   · 列表上方按钮与右键菜单（播放 / 复制 / 重测 / 删除、全选、行首勾选列）
     均按当前子页生效；失败页重测成功会自动移入「验证成功」，成功页重测失败
     则移入「验证失败」；播放只支持单条源，复制 / 重测 / 删除支持多条。
   · 「清空所有验证数据」需二次确认，一次清空成功 + 失败两个列表。
   · 双击行复制地址；「导出 ▾」仅在「验证成功」页可用，支持 M3U / TXT，
     格式与输出目录里的 result 文件一致。

4. 所有数据源管理
   · 汇总安装软件以来导入过的全部数据（按 URL 归并，同一地址只保存一条，
     跨运行累计），分三个子页：「验证成功」显示最新一次验证成功的数据，
     「验证失败」显示失败/已过滤/未验证的，「屏蔽数据源」显示被屏蔽的源。
   · 列包含「验证成功次数」「验证失败次数」（多次运行/重测累加）与最新状态、
     最近验证时间，所有表头点击都可在正向 / 倒序之间切换。
   · 不管重测成功还是失败，数据都不会被清除，只会累加成功次数、失败次数和
     最近验证时间；重测成功后条目会移到「验证成功」子页。
   · 重测时自动弹出「重测日志」窗口，实时显示每条源的检测结果（可用 / 不可用、
     延迟、速率、分辨率、失败原因）与进度，结束后给出汇总与耗时；
     可一键复制日志，关闭弹框不影响后台重测，同一时间只运行一个重测任务。
   · 旧版本运行过的历史成功源会从 result.json 自动回填（各计 1 次成功）。
   · 设计与验证结果页一致：搜索（全部/频道/分组/地址/来源/最新状态）、全选、
     播放、复制、重测、删除、行首勾选列、横向滚动与悬浮提示。
   · 右键菜单（验证成功页）：「更改分组…」可把勾选的多条源一起移动到已有
     分组，或输入新名字新建分组；弹窗按「分组名 / 数量」两列展示，表头可
     正 / 倒序排列，并可搜索分组名快速定位；同步更新管理页、验证结果、
     导出弹窗与 result.m3u / txt / json，且之后的重测 / 全量检测不会把
     手动分组改回去。
   · 顶部「分组名称管理」：集中管理全部分组名，提供「新建分组」「合并分组」
     「关键字替换」三个功能。搜索分组名后默认全选命中分组，单击任意行勾选 /
     取消且支持多选（「选」表头全选 / 清空当前结果）；
     列表显示各分组的成功 / 失败 / 屏蔽条数与合计，表头可正 / 倒序排列。
     新建的分组存入持久目录（含空分组，重启仍在，并可在「更改分组」里选用）；
     合并 = 把勾选分组的全部源统一改为目标分组名；关键字替换 = 对勾选分组名
     做查找替换（结果为空自动跳过）。改名同时作用于成功 / 失败 / 屏蔽全部数据，
     并同步持久覆盖、屏蔽快照、验证结果内存列表、导出弹窗与 result 输出文件。
   · 屏蔽数据源：验证成功 / 验证失败页右键「屏蔽」（上方按钮栏「屏蔽」同效），
     选中的源移入「屏蔽数据源」子页，不再参与导出、验证结果页也不显示；
     屏蔽页右键可播放 / 复制 / 重测 / 删除，还可「解除屏蔽」恢复到验证结果页。
   · 验证失败页（「验证结果」与「所有数据源管理」的失败子页均可）右键
     「添加到验证成功」：把选中的源移入验证成功，参与导出与验证成功列表
     （只改归类状态，不改写成功 / 失败次数，也不修改地址与分组）。
   · 数据保存在 config/all_entries.json，屏蔽清单另存 config/blocked.json
     （两份文件自动同步、启动互相校验恢复，写入均带 .bak 备份）；
     只有手动「删除」才会移除记录。
   · 分组名统一去掉 emoji 图标与标点，只保留文字 / 数字 / 字母
     （如「☘️浙江频道」→「浙江频道」），同名分组自动合并；启动时迁移历史数据并备份 .bak。
   · 「导出 ▾」弹窗只按分组选择内容：列表分「分组名 / 有效源（XX 条）」两列，
     点击表头可在正序 / 倒序间切换（有效源按条数数值排，分组名按名称排），
     支持搜索分组、全选 / 清空（只作用于当前过滤结果），点击行可勾选/取消，
     不再逐条列出频道，打开更快。弹窗列表排序用于分组浏览与勾选，
     导出文件内部的分组 / 台名顺序按「设置 → 导出与结果排序」统一排列。
     支持 TXT / M3U / M3U8 / JSON 四种格式，实时显示将导出条数。
     只导出验证成功的源，并依次受当前搜索结果、列表勾选行、分组选择限制；
     M3U 与 M3U8 内容相同（#EXTM3U），仅扩展名不同以兼容不同播放器。

5. 设置
   · 页面顶部「常用操作」里有打开日志目录、打开配置目录、使用说明。
   · 检测参数、深度校验、黑白名单、定时更新、本地 API 都在这里。
   · 「导出与结果排序」可切换「拼音 + 自然数 / 自然数 / 原顺序」，
     并填写置顶分组（一行一个）；未列出的分组按源条数降序，
     「未分组」始终最后。组内台名按拼音 + 自然数（CCTV-2 < CCTV-13），
     同台多条线路按深度校验、速率、延迟排序，TXT / M3U / M3U8 / JSON
     与每次检测结果统一生效。
   · 黑白名单每格一行一个条目（逗号不是分隔符），# 开头的行当注释忽略；
     排除关键词匹配频道名或地址，排除域名匹配 URL 的主机名，仅保留关键词留空不过滤。
   · 「启动 API / 停止 API」在设置页，启动后显示播放器可订阅的地址（可选中复制）。
   · 接口：/m3u、/txt、/json、/api/status、/health；默认只监听本机。
   · 定时更新需窗口保持打开；修改设置后点「保存设置」。

6. 目录结构（logs 与 output 平级，都在数据目录下）
   output/  result.m3u / result.txt / result.json（含首次/最新成功时间）、*.bak 备份；
   logs/    entries-*.csv（逐条明细）、run-*.log（运行日志）、launcher.log；
   config/  settings.json / sources.json / all_entries.json / group_overrides.json
            / groups_catalog.json（分组名称目录）/ blocked.json（屏蔽清单），
            关键状态写入均带 .bak 备份。

7. 合规提示
   工具只在本机对你提供的地址做可用性校验，不采集、不转发、不分发任何内容。
   请只使用自己有权限或合法订阅的直播源，勿用于公开传播未授权节目。
"""


def _fmt_entries(value) -> str:
    """条数展示：有值显示「N 条」，未统计显示「待运行统计」."""
    return f"{value} 条" if value is not None else "待运行统计"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"IPTV直播源测试 v{APP_VERSION}")
        self.geometry("1120x840")
        self.minsize(960, 620)
        self.resizable(True, True)
        self.config_obj = Config()
        # 手动「更改分组」的持久映射：解析/登记/验证结果/输出都以它为准
        self.group_overrides = GroupOverrides(self.config_obj.group_overrides_path)
        # 分组名称目录：持久保存新建 / 管理过的分组名（含空分组）
        self.group_catalog = GroupCatalog(self.config_obj.group_catalog_path)
        self.queue: queue.Queue = queue.Queue()
        self.engine: Engine | None = None
        self.results: list = []
        self.verified: list[dict] = []
        self.verified_rows: dict[str, dict] = {}
        # 验证失败 / 已过滤：仅本次运行，存在内存里，重启或下次检测后清空
        self.failed: list[dict] = []
        self.failed_rows: dict[str, dict] = {}
        self.verified_times: dict[str, dict] = {}
        self.verify_sort_col: str | None = None
        self.verify_sort_reverse = False
        self.failed_sort_col: str | None = None
        self.failed_sort_reverse = False
        self._search_job = None
        self._queue_job = None
        self._schedule_job = None
        # 所有数据源管理：安装以来导入过的全部数据的登记簿（按 URL 归并）
        self.all_records: dict[str, dict] = {}
        self.all_rows: dict[str, dict] = {}
        self.all_rows_bad: dict[str, dict] = {}
        self.all_rows_blocked: dict[str, dict] = {}
        self.all_sort_col: str | None = None
        self.all_sort_reverse = False
        self._all_search_job = None
        self._all_dirty = 0
        self.exp = None  # 所有数据源管理导出弹窗的控件状态
        self.retest_log = None  # 所有数据源管理重测日志弹窗的控件状态
        self._retest_running = False
        # 不可用分析：单次验证中按大分类实时统计失败说明
        self._fail_stats: dict[str, int] = {}
        self._fail_total = 0
        # 每个数据源的条数统计：运行后由引擎写入并持久化；本地文件另有实时解析缓存
        self.source_stats: dict = {}
        self._local_count_cache: dict = {}
        self._local_raw: list[str] = []
        self._subs_raw: list[str] = []
        self.last_run_at = datetime.now()
        self.last_daily_date = None
        self.api = ApiServer(self.config_obj, self.log)
        self._init_palette()
        self._build_style()
        self._set_window_icon()
        self._build_menu()
        self._build_tabs()
        self._build_statusbar()
        self._fit_window()
        self._load_source_stats()
        self._load_sources_to_ui()
        self._load_settings_to_ui()
        self._refresh_ffprobe_label()
        self._refresh_source_status()
        # 屏蔽标记与登记簿先载入；验证结果页只显示单次检测内容，启动不载入历史结果
        self._all_load_failed = False
        self._all_records_loaded = False
        self._blocked_list: dict[str, dict] = self._load_blocked_state()
        self._blocked_urls: set[str] = self._load_blocked_urls()
        self._load_all_records()
        self.verified_times = self._load_times_from_result()
        self.lbl_verify_hint.configure(
            text="验证结果仅显示本次单次验证的内容；点「排重检测」或「全量检测」开始",
            foreground=self.c["muted"],
        )
        self.notebook.select(self.tab_sources)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._queue_job = self.after(120, self._drain_queue)
        self._schedule_job = self.after(30_000, self._schedule_tick)
        self.log("info", f"数据目录：{self.config_obj.home}")
        self.log("info", "就绪。先在「数据源」页添加源，再到「单次验证」页点「排重检测」或「全量检测」。")
        if not self._has_any_source():
            self._note("当前没有生效的数据源，请先添加文件源或订阅源", warn=True)
        if self.config_obj.get("api_enabled"):
            self._toggle_api(start=True)

    # ---------- 界面骨架 ----------
    LIGHT_PALETTE = {
        "text_bg": "#ffffff", "text_fg": "#22221f", "caret": "#111111",
        "sel_bg": "#316ac5", "sel_fg": "#ffffff",
        "list_bg": "#ffffff", "list_fg": "#22221f",
        "muted": "#5f5e5a", "ok": "#0f6e56", "warn": "#a32d2d",
        "frame_fg": "#2c2c2a", "panel": "#ececec",
        "btn_bg": "#e4e4e1", "btn_fg": "#1d1d1b",
        "btn_active": "#d3d3cf", "accent_bg": "#2f6f9e",
        "accent_active": "#3a82b8", "accent_fg": "#ffffff",
        "border": "#c9c9c5", "head_bg": "#f6f6f4", "head_fg": "#2c2c2a",
        "tree_alt": "#f7f7f5", "tab_bg": "#e2e2de",
    }

    def _init_palette(self) -> None:
        """固定「白天主题」配色，不再跟随 macOS 深浅色外观.

        过去按系统外观在两套色板间切换，深色系统下页面、表格与弹窗
        会出现不同深浅的混搭。现在所有 tk 原生控件显式取这套浅色色值，
        ttk 样式在 _build_style() 里同样固定为浅色；打包版另由
        Info.plist 的 NSRequiresAquaSystemAppearance 让原生 aqua 控件
        也始终以浅色外观绘制。
        """
        self.dark = False
        self.c = dict(self.LIGHT_PALETTE)
        self.configure(background=self.c["panel"])
        # option database 兜底：后续新建的原生控件也拿到同一套配色
        options = (
            ("*Text.background", self.c["text_bg"]),
            ("*Text.foreground", self.c["text_fg"]),
            ("*Text.insertBackground", self.c["caret"]),
            ("*Text.selectBackground", self.c["sel_bg"]),
            ("*Text.selectForeground", self.c["sel_fg"]),
            ("*Listbox.background", self.c["list_bg"]),
            ("*Listbox.foreground", self.c["list_fg"]),
            ("*Listbox.selectBackground", self.c["sel_bg"]),
            ("*Listbox.selectForeground", self.c["sel_fg"]),
            ("*Entry.background", self.c["text_bg"]),
            ("*Entry.foreground", self.c["text_fg"]),
            ("*Entry.insertBackground", self.c["caret"]),
            ("*Entry.selectBackground", self.c["sel_bg"]),
            ("*Entry.selectForeground", self.c["sel_fg"]),
            ("*Canvas.background", self.c["panel"]),
            ("*Frame.background", self.c["panel"]),
            ("*Label.background", self.c["panel"]),
            ("*Label.foreground", self.c["text_fg"]),
            ("*Checkbutton.background", self.c["panel"]),
            ("*Checkbutton.foreground", self.c["text_fg"]),
            ("*Checkbutton.selectColor", self.c["text_bg"]),
            ("*Toplevel.background", self.c["panel"]),
            ("*Menu.background", self.c["head_bg"]),
            ("*Menu.foreground", self.c["text_fg"]),
            ("*Menu.activeBackground", self.c["sel_bg"]),
            ("*Menu.activeForeground", self.c["sel_fg"]),
        )
        for key, value in options:
            self.option_add(key, value)
        self._force_light_appearance(self)

    @staticmethod
    def _force_light_appearance(widget) -> None:
        """把 macOS 上的 Tk 窗口锁定为浅色 Aqua 外观.

        Tk 9 提供正式的 wm attributes -appearance，优先使用，避免旧版
        ::tk::unsupported::MacWindowStyle 在窗口未映射时改动原生窗口样式；
        老 Tk 回落到 MacWindowStyle，再失败则由显式色板与 Info.plist 兜底。
        """
        try:
            widget.update_idletasks()
            widget.wm_attributes("-appearance", "aqua")
            return
        except (tk.TclError, AttributeError, ValueError):
            pass
        try:
            widget.tk.call("::tk::unsupported::MacWindowStyle", "appearance",
                           str(widget), "aqua")
        except (tk.TclError, AttributeError, ValueError):
            pass

    def _light_toplevel(self, parent=None, **kwargs) -> tk.Toplevel:
        """所有弹窗统一：浅色背景 + 锁定白天外观."""
        win = tk.Toplevel(parent if parent is not None else self, **kwargs)
        win.configure(background=self.c["panel"])
        self._force_light_appearance(win)
        return win

    def _text_kwargs(self, **extra) -> dict:
        """所有 tk.Text 统一走这里，绝不再单独硬编码背景色."""
        base = {
            "background": self.c["text_bg"],
            "foreground": self.c["text_fg"],
            "insertbackground": self.c["caret"],
            "selectbackground": self.c["sel_bg"],
            "selectforeground": self.c["sel_fg"],
            "highlightthickness": 1,
            "highlightbackground": self.c["muted"],
            "highlightcolor": self.c["sel_bg"],
            "borderwidth": 0,
            "padx": 8,
            "pady": 6,
            "font": ("Menlo", 12),
            "undo": True,
            "maxundo": -1,
        }
        base.update(extra)
        return base

    def _bind_text_menu(self, widget: tk.Text, on_change=None) -> None:
        """右键菜单 + macOS 粘贴快捷键，确保一定能把内容贴进来."""
        menu = tk.Menu(widget, tearoff=0)

        def paste():
            self._paste_clipboard(widget)
            if on_change:
                on_change()

        menu.add_command(label="粘贴  ⌘V", command=paste)
        menu.add_command(label="全选  ⌘A", command=lambda: widget.tag_add("sel", "1.0", "end"))
        menu.add_command(label="清空", command=lambda: (widget.delete("1.0", "end"), on_change and on_change()))
        widget.bind("<Button-2>", lambda e: (menu.tk_popup(e.x_root, e.y_root), "break")[1])
        widget.bind("<Control-Button-1>", lambda e: (menu.tk_popup(e.x_root, e.y_root), "break")[1])
        widget.bind("<Command-v>", lambda e: (paste(), "break")[1])
        widget.bind("<Control-v>", lambda e: (paste(), "break")[1])
        if on_change:
            widget.bind("<<Paste>>", lambda e: self.after(80, on_change))
            widget.bind("<KeyRelease>", lambda e: on_change())

    def _paste_clipboard(self, widget: tk.Text, replace: bool = False) -> bool:
        try:
            data = self.clipboard_get()
        except tk.TclError:
            self.log("warn", "剪贴板为空或无法读取，请先在别处复制内容")
            return False
        if not data:
            return False
        if replace:
            widget.delete("1.0", "end")
            widget.insert("1.0", data)
            widget.mark_set("insert", "1.0")
        else:
            try:
                widget.delete("sel.first", "sel.last")
            except tk.TclError:
                pass
            widget.insert("insert", data)
        widget.see("insert")
        return True

    def _build_style(self) -> None:
        """ttk 样式同样固定为白天主题（浅底深字），不受系统深浅色影响."""
        style = ttk.Style(self)
        try:
            style.theme_use("aqua")
        except tk.TclError:
            pass
        c = self.c
        style.configure("TButton", padding=(10, 5))
        style.configure("Accent.TButton", padding=(10, 5))
        # 根样式：aqua 会忽略其中部分选项，但自绘元素与 clam 回退时都会用到
        try:
            style.configure(
                ".", background=c["panel"], foreground=c["text_fg"],
                bordercolor=c["border"], lightcolor=c["panel"],
                darkcolor=c["panel"], troughcolor=c["head_bg"],
                focuscolor=c["sel_bg"], selectbackground=c["sel_bg"],
                selectforeground=c["sel_fg"], insertcolor=c["caret"],
                fieldbackground=c["text_bg"],
            )
        except tk.TclError:
            pass
        fixed = {
            "TFrame": {"background": c["panel"]},
            "TLabel": {"background": c["panel"], "foreground": c["text_fg"]},
            "TLabelframe": {"background": c["panel"], "bordercolor": c["border"]},
            "TLabelframe.Label": {"background": c["panel"], "foreground": c["frame_fg"]},
            "TNotebook": {"background": c["panel"], "bordercolor": c["border"]},
            "TNotebook.Tab": {"background": c["tab_bg"], "foreground": c["text_fg"]},
            "TEntry": {"fieldbackground": c["text_bg"], "foreground": c["text_fg"],
                       "insertcolor": c["caret"], "bordercolor": c["border"]},
            "TCombobox": {"fieldbackground": c["text_bg"], "foreground": c["text_fg"],
                          "background": c["btn_bg"], "bordercolor": c["border"]},
            "TCheckbutton": {"background": c["panel"], "foreground": c["text_fg"],
                             "indicatorcolor": c["text_bg"]},
            "TRadiobutton": {"background": c["panel"], "foreground": c["text_fg"],
                             "indicatorcolor": c["text_bg"]},
            "Treeview": {"background": c["list_bg"], "fieldbackground": c["list_bg"],
                         "foreground": c["list_fg"], "bordercolor": c["border"]},
            "Treeview.Heading": {"background": c["head_bg"], "foreground": c["head_fg"],
                                 "bordercolor": c["border"]},
            "TSeparator": {"background": c["border"]},
            "TScrollbar": {"background": c["head_bg"], "troughcolor": c["panel"]},
        }
        for name, opts in fixed.items():
            try:
                style.configure(name, **opts)
            except tk.TclError:
                pass
        try:
            style.map("Treeview",
                      background=[("selected", c["sel_bg"])],
                      foreground=[("selected", c["sel_fg"])])
            style.map("TNotebook.Tab",
                      background=[("selected", c["panel"])],
                      foreground=[("selected", c["text_fg"])])
        except tk.TclError:
            pass
        style.configure("Module.TLabel", font=("Helvetica", 13, "bold"),
                        foreground=c["frame_fg"])

    def _build_menu(self) -> None:
        menubar = tk.Menu(self)
        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="打开输出目录", command=lambda: self._open_dir(self.config_obj.output_dir))
        file_menu.add_command(label="打开日志目录", command=lambda: self._open_dir(self.config_obj.logs_dir))
        file_menu.add_command(label="打开配置目录", command=lambda: self._open_dir(self.config_obj.config_dir))
        file_menu.add_separator()
        file_menu.add_command(label="退出", command=self._on_close)
        menubar.add_cascade(label="文件", menu=file_menu)
        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label="使用说明", command=self._show_help)
        help_menu.add_command(label="关于", command=lambda: messagebox.showinfo(
            "关于", f"IPTV直播源测试 · 简易版 v{APP_VERSION}\n采集 / 校验 / 测速 / 分组 / M3U·TXT·API 输出"))
        menubar.add_cascade(label="帮助", menu=help_menu)
        self.configure(menu=menubar)

    def _export_button(self, parent, label: str) -> ttk.Button:
        """普通按钮 + 弹出菜单，避开 macOS 上原生下拉按钮的兼容问题."""
        button = ttk.Button(parent, text=label)
        menu = tk.Menu(button, tearoff=0)
        menu.add_command(label="导出为 M3U 播放列表…", command=lambda: self._export_verified("m3u"))
        menu.add_command(label="导出为 TXT 文本…", command=lambda: self._export_verified("txt"))

        def show_menu():
            try:
                menu.tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())
            finally:
                menu.grab_release()

        button.configure(command=show_menu)
        return button

    def _set_window_icon(self) -> None:
        """命令行直接启动时也尽量用上应用图标（.app 启动由 Info.plist 提供）."""
        icon = Path(__file__).resolve().parent / "assets" / "icon.png"
        if not icon.is_file():
            return
        try:
            self._icon_image = tk.PhotoImage(file=str(icon))
            self.iconphoto(True, self._icon_image)
        except (tk.TclError, OSError):
            pass

    def _fit_window(self) -> None:
        """按内容需求开窗，但留出菜单栏 / Dock / 标题栏空间，保证窗口可拖动与缩放."""
        self.update_idletasks()
        need_w = max(self.winfo_reqwidth() + 28, 1120)
        need_h = max(self.winfo_reqheight() + 28, 800)
        # macOS 需额外预留菜单栏、Dock 与标题栏高度；若窗口（含 minsize）
        # 超出可用工作区，窗口会被系统卡在边缘无法拖动
        avail_w = max(960, self.winfo_screenwidth() - 160)
        avail_h = max(620, self.winfo_screenheight() - 180)
        width = min(need_w, avail_w)
        height = min(need_h, avail_h)
        x = max(40, (self.winfo_screenwidth() - width) // 2)
        y = 60
        self.geometry(f"{width}x{height}+{x}+{y}")
        # minsize 必须严格小于可用工作区，否则 macOS 会将窗口锁死无法移动
        self.minsize(min(960, width), min(620, height))
        self.resizable(True, True)
        self._force_light_appearance(self)

    def _build_tabs(self) -> None:
        self.notebook = ttk.Notebook(self, padding=(10, 6))
        self.notebook.pack(fill="both", expand=True)
        self.tab_sources = ttk.Frame(self.notebook)
        self.tab_run = ttk.Frame(self.notebook)
        self.tab_verify = ttk.Frame(self.notebook)
        self.tab_all = ttk.Frame(self.notebook)
        self.tab_settings = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_sources, text="  数据源  ")
        self.notebook.add(self.tab_run, text="  单次验证  ")
        self.notebook.add(self.tab_verify, text="  验证结果  ")
        self.notebook.add(self.tab_all, text="  所有数据源管理  ")
        self.notebook.add(self.tab_settings, text="  设置  ")
        self._build_sources_tab()
        self._build_run_tab()
        self._build_verify_tab()
        self._build_all_tab()
        self._build_settings_tab()

    # ---------- 数据源页 ----------
    def _build_sources_tab(self) -> None:
        container = ttk.Frame(self.tab_sources, padding=10)
        container.pack(fill="both", expand=True)
        container.columnconfigure(0, weight=1)
        container.columnconfigure(1, weight=1)
        container.rowconfigure(2, weight=1)

        status = ttk.Labelframe(container, padding=(12, 10))
        status.grid(row=0, column=0, columnspan=2, sticky="we", pady=(0, 10))
        self.lbl_source_counts = ttk.Label(status, text="", font=("Helvetica", 13))
        self.lbl_source_counts.pack(side="left")
        ttk.Button(status, text="刷新", command=self._refresh_source_status).pack(side="right")

        local = ttk.Labelframe(container, padding=8)
        local.grid(row=1, column=0, sticky="nsew", padx=(0, 6), pady=(0, 8))
        head = ttk.Frame(local)
        head.pack(side="top", fill="x", pady=(0, 6))
        ttk.Label(head, text="文件源", style="Module.TLabel").pack(side="left")
        self.lbl_local_count = ttk.Label(head, text="0 个", foreground=self.c["ok"])
        self.lbl_local_count.pack(side="right")
        btns = ttk.Frame(local, padding=(0, 8, 0, 0))
        btns.pack(side="bottom", fill="x")
        ttk.Button(btns, text="添加文件…", command=self._add_local_files).pack(side="left")
        ttk.Button(btns, text="移除选中",
                   command=lambda: self._remove_and_save(self.list_local, "local")).pack(side="left", padx=6)
        ttk.Button(btns, text="清空",
                   command=lambda: self._clear_and_save(self.list_local, "local")).pack(side="left")
        body = ttk.Frame(local)
        body.pack(side="top", fill="both", expand=True)
        self.list_local = tk.Listbox(body, height=7, activestyle="dotbox")
        local_sb = ttk.Scrollbar(body, orient="vertical", command=self.list_local.yview)
        self.list_local.configure(yscrollcommand=local_sb.set)
        self.list_local.pack(side="left", fill="both", expand=True)
        local_sb.pack(side="left", fill="y")

        subs = ttk.Labelframe(container, padding=8)
        subs.grid(row=1, column=1, sticky="nsew", padx=(6, 0), pady=(0, 8))
        head2 = ttk.Frame(subs)
        head2.pack(side="top", fill="x", pady=(0, 6))
        ttk.Label(head2, text="订阅源", style="Module.TLabel").pack(side="left")
        self.lbl_subs_count = ttk.Label(head2, text="0 个", foreground=self.c["ok"])
        self.lbl_subs_count.pack(side="right")
        btns2 = ttk.Frame(subs, padding=(0, 8, 0, 0))
        btns2.pack(side="bottom", fill="x")
        ttk.Button(btns2, text="添加订阅源", style="Accent.TButton",
                   command=self._paste_subscribe).pack(side="left")
        ttk.Button(btns2, text="移除选中",
                   command=lambda: self._remove_and_save(self.list_subs, "sub")).pack(side="left", padx=6)
        ttk.Button(btns2, text="清空",
                   command=lambda: self._clear_and_save(self.list_subs, "sub")).pack(side="left")
        body2 = ttk.Frame(subs)
        body2.pack(side="top", fill="both", expand=True)
        self.list_subs = tk.Listbox(body2, height=7, activestyle="dotbox")
        subs_sb = ttk.Scrollbar(body2, orient="vertical", command=self.list_subs.yview)
        self.list_subs.configure(yscrollcommand=subs_sb.set)
        self.list_subs.pack(side="left", fill="both", expand=True)
        subs_sb.pack(side="left", fill="y")

        raw = ttk.Labelframe(container, padding=8)
        raw.grid(row=2, column=0, columnspan=2, sticky="nsew")
        head3 = ttk.Frame(raw)
        head3.pack(side="top", fill="x", pady=(0, 6))
        ttk.Label(head3, text="输入源", style="Module.TLabel").pack(side="left")
        self.lbl_raw_count = ttk.Label(head3, text="0 条已保存", foreground=self.c["ok"])
        self.lbl_raw_count.pack(side="right")
        raw_footer = ttk.Frame(raw, padding=(0, 8, 0, 0))
        raw_footer.pack(side="bottom", fill="x")
        ttk.Button(raw_footer, text="保存输入数据", style="Accent.TButton",
                   command=self._save_raw_sources).pack(side="left")
        ttk.Button(raw_footer, text="粘贴内容", command=self._paste_raw).pack(side="left", padx=(8, 0))
        ttk.Button(raw_footer, text="清空输入", command=self._clear_raw).pack(side="left", padx=(6, 0))
        raw_body = ttk.Frame(raw)
        raw_body.pack(side="top", fill="both", expand=True)
        self.txt_raw = tk.Text(raw_body, **self._text_kwargs(height=7, wrap="none"))
        raw_v = ttk.Scrollbar(raw_body, orient="vertical", command=self.txt_raw.yview)
        raw_h = ttk.Scrollbar(raw_body, orient="horizontal", command=self.txt_raw.xview)
        self.txt_raw.configure(yscrollcommand=raw_v.set, xscrollcommand=raw_h.set)
        self.txt_raw.grid(row=0, column=0, sticky="nsew")
        raw_v.grid(row=0, column=1, sticky="ns")
        raw_h.grid(row=1, column=0, sticky="ew")
        raw_body.rowconfigure(0, weight=1)
        raw_body.columnconfigure(0, weight=1)
        self._bind_text_menu(self.txt_raw, self._raw_input_changed)

        self.lbl_source_hint = ttk.Label(container, text="", foreground=self.c["ok"])
        self.lbl_source_hint.grid(row=3, column=0, columnspan=2, sticky="w", pady=(8, 0))

    # ---------- 通用模块样式（与数据源页一致） ----------
    def _h_scrollbar(self, parent, command) -> ttk.Scrollbar:
        """与白天主题一致的横向滚动条；列宽固定后 xview 有真实范围，滑块可拖动."""
        return ttk.Scrollbar(parent, orient="horizontal", command=command)

    def _bind_tree_tooltip(self, tree: ttk.Treeview) -> None:
        """鼠标悬停显示单元格完整内容，解决长地址/来源被列宽截断看不全."""
        state = {"win": None, "label": None, "key": None}

        def hide(_event=None):
            if state["win"] is not None:
                state["win"].withdraw()
            state["key"] = None

        def show(event):
            row = tree.identify_row(event.y)
            col = tree.identify_column(event.x)
            if not row or not col or col == "#0":
                hide()
                return
            try:
                value = str(tree.item(row, "values")[int(col[1:]) - 1])
            except (ValueError, IndexError, tk.TclError):
                hide()
                return
            key = (row, col)
            if state["key"] == key:
                return
            state["key"] = key
            if len(value) < 22 or value == "-":
                hide()
                return
            if state["win"] is None:
                win = self._light_toplevel(tree)
                win.configure(background=self.c["text_bg"])
                win.overrideredirect(True)
                try:
                    win.attributes("-topmost", True)
                except tk.TclError:
                    pass
                label = tk.Label(
                    win, justify="left", wraplength=620,
                    background=self.c["text_bg"], foreground=self.c["text_fg"],
                    font=("Menlo", 11), padx=8, pady=6, relief="solid", borderwidth=1,
                )
                label.pack()
                state["win"], state["label"] = win, label
            state["label"].configure(text=value)
            x = max(0, min(event.x_root + 16, self.winfo_screenwidth() - 660))
            y = max(0, min(event.y_root + 18, self.winfo_screenheight() - 140))
            state["win"].geometry(f"+{int(x)}+{int(y)}")
            state["win"].deiconify()
            state["win"].lift()

        tree.bind("<Motion>", show, add="+")
        tree.bind("<Leave>", hide, add="+")

    # ---------- 运行页 ----------
    def _build_run_tab(self) -> None:
        outer = ttk.Frame(self.tab_run, padding=10)
        outer.pack(fill="both", expand=True)

        # 顶部「有效源」：只统计已写入配置、真正生效的源
        valid, valid_body, self.lbl_valid_state = self._module(outer, "有效源", "0 个")
        valid.pack(side="top", fill="x", pady=(0, 8))
        self.lbl_valid_counts = ttk.Label(
            valid_body,
            text="文件源 0 个    ·    订阅源 0 个    ·    输入源 0 条",
            font=("Helvetica", 12),
        )
        self.lbl_valid_counts.pack(side="left")
        ttk.Button(valid_body, text="刷新",
                   command=self._refresh_valid_sources).pack(side="right")

        runmod, run_body, self.lbl_run_state = self._module(outer, "单次验证", "就绪")
        self.runmod = runmod
        runmod.pack(side="top", fill="x", pady=(0, 8))
        # 排重检测在前、全量检测在后；全量检测点击后需二次确认
        self.btn_incr = ttk.Button(run_body, text="排重检测",
                                   command=lambda: self._start_run("incremental"))
        self.btn_incr.pack(side="left")
        self.btn_start = ttk.Button(run_body, text="全量检测", style="Accent.TButton",
                                    command=lambda: self._start_run("full"))
        self.btn_start.pack(side="left", padx=(8, 0))
        self.btn_pick = ttk.Button(run_body, text="选择源检测",
                                   command=self._open_source_picker)
        self.btn_pick.pack(side="left", padx=(8, 0))
        self.btn_stop = ttk.Button(run_body, text="停止", command=self._stop_run,
                                   state="disabled")
        self.btn_stop.pack(side="left", padx=(8, 0))
        # 源范围提示（点击可打开源选择弹窗），勾选区本身不在页面常驻展示
        self.lbl_src_scope = ttk.Label(
            run_body, text="源范围：全部", foreground=self.c["muted"], cursor="hand2")
        self.lbl_src_scope.pack(side="left", padx=(12, 0))
        self.lbl_src_scope.bind("<Button-1>", lambda _e: self._open_source_picker())
        self.lbl_stats = ttk.Label(run_body, text="尚未运行", font=("Helvetica", 12))
        self.lbl_stats.pack(side="left", padx=(18, 0))
        self.progress = ttk.Progressbar(run_body, mode="determinate", maximum=1)
        self.progress.pack(side="right", fill="x", expand=True, padx=(16, 0))

        # 选择源检测：勾选状态保存在弹窗中，勾选区不在页面常驻展示
        self.src_pick_vars: dict[str, tk.BooleanVar] = {}
        self._src_pick_win = None
        self._src_pick_inner = None
        self.lbl_src_pick_state = None
        self._refresh_source_picker()

        # 不可用分析：把检测说明按大分类实时统计，运行时可直观了解失败构成
        ana, ana_body, self.lbl_fail_state = self._module(outer, "不可用分析", "不可用 0 条")
        ana.pack(side="top", fill="x", pady=(0, 8))
        self.lbl_fail_stats = ttk.Label(
            ana_body, text="暂无数据，运行后按分类实时统计",
            font=("Helvetica", 12), wraplength=900, justify="left",
        )
        self.lbl_fail_stats.pack(side="left", fill="x", expand=True)
        ttk.Button(ana_body, text="清零",
                   command=self._reset_fail_stats).pack(side="right")

        panes = ttk.PanedWindow(outer, orient="vertical")
        panes.pack(side="top", fill="both", expand=True)

        table_frame, table_body, self.lbl_result_state = self._module(
            panes, "检测结果", "0 条")
        columns = ("status", "name", "group", "url", "delay", "speed", "res", "deep", "reason")
        headings = {
            "status": ("状态", 80), "name": ("频道", 150), "group": ("分组", 110),
            "url": ("地址", 420), "delay": ("延迟 ms", 90), "speed": ("速率 KB/s", 105),
            "res": ("分辨率", 105), "deep": ("深度校验", 95), "reason": ("说明", 300),
        }
        # 关闭尺寸传播：固定列宽不再把整个窗口撑到 1800px，横向滚动条仍然可用
        inner = ttk.Frame(table_body, width=960, height=260)
        inner.pack(fill="both", expand=True)
        inner.grid_propagate(False)
        inner.pack_propagate(False)
        self.tree = ttk.Treeview(inner, columns=columns, show="headings", height=11)
        for col, (title, width) in headings.items():
            self.tree.heading(col, text=title)
            self.tree.column(col, width=width, minwidth=width, anchor="w", stretch=False)
        vsb = ttk.Scrollbar(inner, orient="vertical", command=self.tree.yview)
        hsb = self._h_scrollbar(inner, self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        inner.rowconfigure(0, weight=1)
        inner.columnconfigure(0, weight=1)
        self.tree.tag_configure("ok", foreground=self.c["ok"])
        self.tree.tag_configure("bad", foreground=self.c["warn"])
        self.tree.bind("<Double-1>", self._copy_selected_url)
        self._bind_tree_tooltip(self.tree)
        panes.add(table_frame, weight=3)

        log_frame, log_body, self.lbl_log_state = self._module(panes, "运行日志", "0 行")
        log_head = ttk.Frame(log_body)
        log_head.pack(fill="x", pady=(0, 4))
        ttk.Button(log_head, text="清空日志", command=self._clear_log).pack(side="right")
        ttk.Button(log_head, text="复制全部", command=self._copy_log).pack(side="right", padx=(0, 6))
        log_text_frame = ttk.Frame(log_body)
        log_text_frame.pack(fill="both", expand=True)
        self.log_text = tk.Text(log_text_frame, **self._text_kwargs(
            height=8, wrap="word", font=("Menlo", 11)))
        log_scroll = ttk.Scrollbar(log_text_frame, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=log_scroll.set, state="disabled")
        self.log_text.tag_configure("info", foreground=self.c["text_fg"])
        self.log_text.tag_configure("warn", foreground=self.c["warn"])
        self.log_text.tag_configure("error", foreground=self.c["warn"])
        self.log_text.pack(side="left", fill="both", expand=True)
        log_scroll.pack(side="right", fill="y")
        panes.add(log_frame, weight=1)

    # ---------- 验证源管理页 ----------
    def _bind_entry_menu(self, entry) -> None:
        """搜索框右键 / ⌘V 粘贴，保证一定能把关键词贴进来."""
        menu = tk.Menu(entry, tearoff=0)

        def paste():
            try:
                data = self.clipboard_get()
            except tk.TclError:
                return
            try:
                entry.delete("sel.first", "sel.last")
            except tk.TclError:
                pass
            entry.insert("insert", data)

        menu.add_command(label="粘贴  ⌘V", command=paste)
        menu.add_command(label="全选  ⌘A", command=lambda: entry.select_range(0, "end"))
        entry.bind("<Button-2>", lambda e: (menu.tk_popup(e.x_root, e.y_root), "break")[1])
        entry.bind("<Control-Button-1>",
                   lambda e: (menu.tk_popup(e.x_root, e.y_root), "break")[1])
        entry.bind("<Command-v>", lambda e: (paste(), "break")[1])
        entry.bind("<Control-v>", lambda e: (paste(), "break")[1])

    def _build_verify_tab(self) -> None:
        outer = ttk.Frame(self.tab_verify, padding=10)
        outer.pack(fill="both", expand=True)
        head = ttk.Frame(outer)
        head.pack(fill="x", pady=(0, 8))
        ttk.Label(head, text="验证结果", style="Module.TLabel").pack(side="left")
        self.lbl_verified_count = ttk.Label(head, text="0 条", foreground=self.c["ok"])
        self.lbl_verified_count.pack(side="left", padx=10)
        self.btn_verify_export = self._export_button(head, "导出 ▾")
        self.btn_verify_export.pack(side="right")
        ttk.Button(head, text="打开输出目录",
                   command=lambda: self._open_dir(self.config_obj.output_dir)).pack(
            side="right", padx=(0, 8))

        # 搜索模块：与数据源页一致的大标题 + 右上角绿色命中状态
        search, search_body, self.lbl_search_state = self._module(
            outer, "搜索", "命中 0 / 0 条")
        search.pack(side="top", fill="x", pady=(0, 8))
        self.var_verify_search = tk.StringVar()
        self.var_verify_search.trace_add("write", self._on_verify_search_changed)
        self.var_verify_field = tk.StringVar(value="全部")
        # 右侧按钮先占位，左侧输入框再 expand，避免按钮被挤没
        ttk.Button(search_body, text="清空所有验证数据",
                   command=self._clear_verified_data).pack(side="right")
        ttk.Button(search_body, text="清空搜索",
                   command=self._clear_verify_search).pack(side="right", padx=(0, 8))
        ttk.Label(search_body, text="范围").pack(side="left", padx=(0, 6))
        field_box = ttk.Combobox(
            search_body, textvariable=self.var_verify_field, width=9,
            values=("全部", "频道", "分组", "地址", "分辨率", "深度校验", "来源",
                    "状态", "失败原因"),
            state="readonly",
        )
        field_box.pack(side="left")
        field_box.bind(
            "<<ComboboxSelected>>", lambda *_: self._rebuild_verified_tree()
        )
        ttk.Label(search_body, text="关键词").pack(side="left", padx=(12, 8))
        # 原生 tk.Entry 显式配色，固定白天主题下输入框始终白底深字
        search_entry = tk.Entry(
            search_body, textvariable=self.var_verify_search,
            background=self.c["text_bg"], foreground=self.c["text_fg"],
            insertbackground=self.c["caret"],
            selectbackground=self.c["sel_bg"], selectforeground=self.c["sel_fg"],
            highlightthickness=1, highlightbackground=self.c["muted"],
            highlightcolor=self.c["sel_bg"], relief="flat", borderwidth=0,
            font=("Menlo", 12),
        )
        search_entry.pack(side="left", fill="x", expand=True, ipady=4,
                          padx=(0, 12))
        self._bind_entry_menu(search_entry)
        # KeyRelease 兜底：中文输入法组词期间 StringVar 的 trace 可能不触发
        search_entry.bind("<KeyRelease>", lambda *_: self._on_verify_search_changed())

        # 列表上方操作按钮栏：与右键菜单同一套逻辑
        bar = ttk.Frame(outer)
        bar.pack(side="top", fill="x", pady=(0, 6))
        self.btn_select_all = ttk.Button(
            bar, text="全选", command=self._toggle_select_all_verified)
        self.btn_select_all.pack(side="left")
        self.btn_play_row = ttk.Button(
            bar, text="播放", command=self._play_verified, state="disabled")
        self.btn_play_row.pack(side="left", padx=(8, 0))
        ttk.Button(bar, text="复制",
                   command=self._copy_verified_clipboard).pack(side="left", padx=(8, 0))
        ttk.Button(bar, text="重测",
                   command=self._retest_verified).pack(side="left", padx=(8, 0))
        ttk.Button(bar, text="删除",
                   command=self._delete_verified_rows).pack(side="left", padx=(8, 0))
        self.lbl_selected_state = ttk.Label(bar, text="未选中", foreground=self.c["ok"])
        self.lbl_selected_state.pack(side="right")

        # 两个子页：验证成功（持久）/ 验证失败（仅本次运行，不持久化）
        self.verify_sub = ttk.Notebook(outer)
        self.verify_sub.pack(fill="both", expand=True)
        self.verify_ok_tab = ttk.Frame(self.verify_sub)
        self.verify_bad_tab = ttk.Frame(self.verify_sub)
        self.verify_sub.add(self.verify_ok_tab, text="  验证成功  ")
        self.verify_sub.add(self.verify_bad_tab, text="  验证失败  ")
        self._verify_headings = {
            "sel": ("选", 44), "name": ("频道", 160), "group": ("分组", 120),
            "url": ("地址", 520),
            "delay": ("延迟 ms", 95), "speed": ("速率 KB/s", 110),
            "res": ("分辨率", 110), "deep": ("深度校验", 100), "source": ("来源", 220),
            "first_at": ("首次验证成功", 175), "last_at": ("最新验证成功", 175),
        }
        self._failed_headings = {
            "sel": ("选", 44), "name": ("频道", 160), "group": ("分组", 120),
            "url": ("地址", 520), "status": ("状态", 90),
            "reason": ("失败原因", 300), "source": ("来源", 220),
            "last_at": ("最近验证时间", 175),
        }
        self.tree_verified = self._build_verify_tree(
            self.verify_ok_tab, self._verify_headings)
        self.tree_failed = self._build_verify_tree(
            self.verify_bad_tab, self._failed_headings)
        self.verify_sub.bind(
            "<<NotebookTabChanged>>", lambda _e: self._on_verify_sub_changed())
        self._rebuild_verified_tree()

        footer = ttk.Frame(outer, padding=(0, 8, 0, 0))
        footer.pack(fill="x")
        self.lbl_verify_hint = ttk.Label(
            footer, text="失败列表仅显示本次运行结果；导出按当前搜索结果",
            foreground=self.c["ok"],
        )
        self.lbl_verify_hint.pack(side="left")

    def _build_verify_tree(self, parent, headings: dict) -> ttk.Treeview:
        """构建验证成功/失败共用的表格骨架（固定列宽 + 横向滚动 + 表头排序）."""
        frame = ttk.Frame(parent, padding=4)
        frame.pack(fill="both", expand=True)
        inner = ttk.Frame(frame, width=980, height=400)
        inner.pack(fill="both", expand=True)
        inner.grid_propagate(False)
        inner.pack_propagate(False)
        tree = ttk.Treeview(inner, columns=tuple(headings), show="headings", height=16)
        for col, (title, width) in headings.items():
            # 固定列宽（stretch=False）才会产生真实横向范围，滚动条才能拖动
            anchor = "center" if col == "sel" else "w"
            tree.column(col, width=width, minwidth=width,
                        anchor=anchor, stretch=False)
            if col == "sel":
                # 点「选」表头 = 全选/取消全选
                tree.heading(col, text=title,
                             command=lambda t=tree: self._toggle_select_all_verified(t))
            else:
                tree.heading(
                    col, text=title,
                    command=lambda c=col, t=tree: self._sort_verified(c, t),
                )
        vsb = ttk.Scrollbar(inner, orient="vertical", command=tree.yview)
        hsb = self._h_scrollbar(inner, tree.xview)
        tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        inner.rowconfigure(0, weight=1)
        inner.columnconfigure(0, weight=1)
        tree.tag_configure("ok", foreground=self.c["ok"])
        tree.tag_configure("bad", foreground=self.c["warn"])
        tree.bind("<Double-1>", self._copy_verified_url)
        # 点击行首「选」列切换勾选；勾选状态 = 行选中状态
        tree.bind("<Button-1>", lambda e, t=tree: self._on_verify_click(e, t), add="+")
        tree.bind("<<TreeviewSelect>>",
                  lambda _e, t=tree: self._on_verify_selection_changed(t), add="+")
        # macOS 右键是 Button-2，其它平台是 Button-3；两个都绑
        tree.bind("<Button-2>", self._show_verified_menu)
        tree.bind("<Button-3>", self._show_verified_menu)
        self._bind_tree_tooltip(tree)
        return tree

    # ---------- 设置页 ----------
    def _module(self, parent, title: str, status: str = ""):
        """与数据源页保持一致：模块大标题在左、绿色状态在右，不写灰色说明小字."""
        frame = ttk.Labelframe(parent, padding=8)
        head = ttk.Frame(frame)
        head.pack(side="top", fill="x", pady=(0, 8))
        ttk.Label(head, text=title, style="Module.TLabel").pack(side="left")
        state = ttk.Label(head, text=status, foreground=self.c["ok"])
        state.pack(side="right")
        body = ttk.Frame(frame)
        body.pack(side="top", fill="both", expand=True)
        return frame, body, state

    def _build_settings_tab(self) -> None:
        # 滚动容器：模块增多或窗口较小时内容不被 grid 挤压（按钮高度保持完整）
        canvas = tk.Canvas(self.tab_settings, background=self.c["panel"],
                           highlightthickness=0, bd=0)
        vbar = ttk.Scrollbar(self.tab_settings, orient="vertical",
                             command=canvas.yview)
        canvas.configure(yscrollcommand=vbar.set)
        vbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        outer = ttk.Frame(canvas, padding=8)
        outer_win = canvas.create_window((0, 0), window=outer, anchor="nw")

        def _sync_canvas(_event=None) -> None:
            canvas.configure(scrollregion=canvas.bbox("all"))

        def _on_canvas_resize(event) -> None:
            canvas.itemconfigure(outer_win, width=event.width)
            _sync_canvas()

        def _on_wheel(event) -> None:
            canvas.yview_scroll(-int(event.delta / 120), "units")

        canvas.bind("<Configure>", _on_canvas_resize)
        outer.bind("<Configure>", _sync_canvas)
        canvas.bind("<MouseWheel>", _on_wheel)
        outer.bind("<MouseWheel>", _on_wheel)
        outer.columnconfigure(0, weight=1)
        outer.columnconfigure(1, weight=1)
        outer.rowconfigure(1, weight=0)
        outer.rowconfigure(2, weight=0)
        outer.rowconfigure(3, weight=0)

        # 常用操作：原「打开输出目录」已移到验证源管理页，这里换成打开日志目录
        tools, tools_body, self.lbl_ffprobe = self._module(outer, "常用操作")
        tools.grid(row=0, column=0, columnspan=2, sticky="we", pady=(0, 8))
        ttk.Button(tools_body, text="打开日志目录",
                   command=lambda: self._open_dir(self.config_obj.logs_dir)).pack(side="left")
        ttk.Button(tools_body, text="打开配置目录",
                   command=lambda: self._open_dir(self.config_obj.config_dir)).pack(side="left", padx=8)
        ttk.Button(tools_body, text="使用说明", command=self._show_help).pack(side="left")

        left, left_body, self.lbl_param_state = self._module(outer, "检测参数")
        left.grid(row=1, column=0, sticky="nsew", padx=(0, 6))
        left_body.columnconfigure(1, weight=1)
        self.var_concurrency = tk.StringVar()
        self.var_connect_timeout = tk.StringVar()
        self.var_read_timeout = tk.StringVar()
        self.var_probe_seconds = tk.StringVar()
        self.var_min_speed = tk.StringVar()
        self.var_max_per_channel = tk.StringVar()
        self.var_ua = tk.StringVar()
        rows = [
            ("并发数", self.var_concurrency),
            ("连接超时 (秒)", self.var_connect_timeout),
            ("读取超时 (秒)", self.var_read_timeout),
            ("单源探测时长 (秒)", self.var_probe_seconds),
            ("最小速率 (KB/s)", self.var_min_speed),
            ("每频道保留源数", self.var_max_per_channel),
            ("User-Agent", self.var_ua),
        ]
        for index, (label, var) in enumerate(rows):
            ttk.Label(left_body, text=label).grid(row=index, column=0, sticky="w", pady=5)
            ttk.Entry(left_body, textvariable=var, width=34).grid(
                row=index, column=1, sticky="we", pady=5, padx=6)

        deep, deep_body, self.lbl_deep_state = self._module(outer, "深度校验与过滤")
        deep.grid(row=2, column=0, sticky="nsew", padx=(0, 6), pady=(8, 0))
        self.var_ffprobe = tk.BooleanVar()
        self.var_ffprobe_strict = tk.BooleanVar()
        self.var_ffprobe_path = tk.StringVar()
        ttk.Checkbutton(deep_body, text="启用 ffprobe 深度校验",
                        variable=self.var_ffprobe).pack(anchor="w")
        ttk.Checkbutton(deep_body, text="严格模式",
                        variable=self.var_ffprobe_strict).pack(anchor="w", pady=(4, 6))
        ttk.Entry(deep_body, textvariable=self.var_ffprobe_path,
                  state="readonly").pack(fill="x", pady=(0, 6))
        ttk.Button(deep_body, text="重新检测 ffprobe",
                   command=self._refresh_ffprobe_label).pack(anchor="w")

        right_top, filters_body, self.lbl_filter_state = self._module(
            outer, "黑白名单 / 去重")
        right_top.grid(row=1, column=1, sticky="nsew", padx=(6, 0))
        self.var_dedupe = tk.BooleanVar()
        ttk.Checkbutton(filters_body, text="按 URL 全局去重",
                        variable=self.var_dedupe).pack(anchor="w", pady=(0, 6))
        for caption, attr in (
            ("排除关键词（一行一个，# 开头的行忽略）", "txt_black_kw"),
            ("排除域名（一行一个，如 example.com）", "txt_black_host"),
            ("仅保留关键词（一行一个，留空不过滤）", "txt_white_kw"),
        ):
            ttk.Label(filters_body, text=caption).pack(anchor="w", pady=(6, 0))
            widget = tk.Text(filters_body, **self._text_kwargs(
                height=3, wrap="word", font=("Menlo", 11)))
            widget.pack(fill="x", pady=(2, 0))
            self._bind_text_menu(widget)
            setattr(self, attr, widget)

        right_bottom, api_body, self.lbl_api_state = self._module(
            outer, "本地 API 与定时更新", "未启动")
        right_bottom.grid(row=2, column=1, sticky="nsew", padx=(6, 0), pady=(8, 0))
        self.lbl_api_state.configure(foreground=self.c["warn"])
        self.var_api_enabled = tk.BooleanVar()
        self.var_api_host = tk.StringVar()
        self.var_api_port = tk.StringVar()
        self.var_api_url = tk.StringVar()
        self.var_schedule = tk.BooleanVar()
        self.var_schedule_mode = tk.StringVar()
        self.var_schedule_hours = tk.StringVar()
        self.var_schedule_time = tk.StringVar()
        ttk.Checkbutton(api_body, text="启动程序时自动开启 API",
                        variable=self.var_api_enabled).pack(anchor="w", pady=(0, 6))
        self.btn_api = ttk.Button(api_body, text="启动 API", command=self._toggle_api)
        self.btn_api.pack(anchor="w", pady=(0, 6))
        self.var_api_url.set(self.api.display_url)
        ttk.Entry(api_body, textvariable=self.var_api_url, state="readonly").pack(
            fill="x", pady=(0, 6))
        line = ttk.Frame(api_body)
        line.pack(fill="x", pady=2)
        ttk.Label(line, text="监听主机").pack(side="left")
        ttk.Combobox(line, textvariable=self.var_api_host, width=14,
                     values=["127.0.0.1", "0.0.0.0"], state="readonly").pack(side="left", padx=6)
        ttk.Label(line, text="端口").pack(side="left", padx=(10, 0))
        ttk.Entry(line, textvariable=self.var_api_port, width=8).pack(side="left", padx=6)
        ttk.Checkbutton(api_body, text="启用定时自动更新",
                        variable=self.var_schedule).pack(anchor="w", pady=(8, 4))
        line2 = ttk.Frame(api_body)
        line2.pack(fill="x", pady=2)
        ttk.Label(line2, text="模式").pack(side="left")
        ttk.Combobox(line2, textvariable=self.var_schedule_mode, width=10,
                     values=["interval", "daily"], state="readonly").pack(side="left", padx=6)
        ttk.Label(line2, text="间隔小时").pack(side="left", padx=(8, 0))
        ttk.Entry(line2, textvariable=self.var_schedule_hours, width=6).pack(side="left", padx=4)
        ttk.Label(line2, text="或每天").pack(side="left", padx=(8, 0))
        ttk.Entry(line2, textvariable=self.var_schedule_time, width=8).pack(side="left", padx=4)

        sort_mod, sort_body, self.lbl_sort_state = self._module(
            outer, "导出与结果排序")
        sort_mod.grid(row=3, column=0, columnspan=2, sticky="we",
                      padx=(0, 6), pady=(8, 0))
        sort_line = ttk.Frame(sort_body)
        sort_line.pack(fill="x", pady=(0, 6))
        ttk.Label(sort_line, text="排序方式").pack(side="left")
        self.var_sort_mode = tk.StringVar()
        ttk.Combobox(sort_line, textvariable=self.var_sort_mode,
                     values=list(SORT_MODE_LABELS.values()), state="readonly",
                     width=24).pack(side="left", padx=8)
        ttk.Label(sort_line, text="置顶分组（一行一个，其余按条数降序，未分组最后）",
                  foreground=self.c["muted"]).pack(side="left")
        self.txt_group_priority = tk.Text(sort_body, **self._text_kwargs(
            height=3, wrap="word", font=("Helvetica", 11)))
        self.txt_group_priority.pack(fill="x")
        self._bind_text_menu(self.txt_group_priority)

        footer = ttk.Frame(outer, padding=(10, 8))
        footer.grid(row=4, column=0, columnspan=2, sticky="we")
        ttk.Button(footer, text="保存设置", style="Accent.TButton",
                   command=self._save_settings).pack(side="left")
        ttk.Button(footer, text="恢复默认", command=self._restore_defaults).pack(side="left", padx=8)
        self.lbl_settings_hint = ttk.Label(footer, text="", foreground=self.c["ok"])
        self.lbl_settings_hint.pack(side="right")

    def _build_statusbar(self) -> None:
        bar = ttk.Frame(self, padding=(12, 4, 12, 8))
        bar.pack(fill="x")
        self.lbl_status = ttk.Label(bar, text="", foreground=self.c["muted"])
        self.lbl_status.pack(side="left")
        ttk.Label(bar, text="请仅使用合法授权的源",
                  foreground=self.c["muted"]).pack(side="right")
        self._refresh_statusbar()

    # ---------- 日志与队列 ----------
    def log(self, level: str, message: str) -> None:
        self.queue.put(("log", level, message))

    def _append_log(self, level: str, message: str) -> None:
        self.log_text.configure(state="normal")
        self.log_text.insert("end", f"[{time.strftime('%H:%M:%S')}] {message}\n", level)
        lines = int(self.log_text.index("end").split(".")[0])
        if lines > 600:
            self.log_text.delete("1.0", "150.0")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")
        self.lbl_log_state.configure(
            text=f"{max(0, int(self.log_text.index('end').split('.')[0]) - 1)} 行",
            foreground=self.c["ok"],
        )

    def _clear_log(self) -> None:
        """清空窗口里的日志显示（磁盘日志文件保持不动）."""
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")
        self.lbl_log_state.configure(text="0 行", foreground=self.c["ok"])

    def _copy_log(self) -> None:
        text = self.log_text.get("1.0", "end").rstrip()
        if not text:
            self.log("warn", "日志为空，没有可复制的内容")
            return
        self.clipboard_clear()
        self.clipboard_append(text)
        self.log("info", f"已复制 {len(text.splitlines())} 行日志到剪贴板")

    def _on_progress(self, done: int, total: int, ok: int, failed: int, label: str) -> None:
        self.queue.put(("progress", done, total, ok, failed, label))

    # ---------- 不可用分析（说明大分类实时统计） ----------
    @staticmethod
    def _classify_reason(text: str) -> str:
        """把失败说明归入大分类，便于一眼看出失败构成."""
        raw = (text or "").strip()
        if not raw or raw == "-":
            return "未给出说明"
        if raw.startswith("[已过滤]"):
            return "规则过滤"
        low = raw.casefold()
        if raw.startswith("HTTP "):
            return "HTTP 错误（404/403/5xx）"
        if ("深度校验" in low or "ffprobe" in low):
            return "深度校验失败"
        if "超时" in low or "timed out" in low or "timeout" in low:
            return "连接或读取超时"
        if ("连接" in low or "connection" in low
                or "ssl" in low or "certificate" in low
                or "getaddrinfo" in low or "name or service not known" in low
                or "temporary failure" in low or "network" in low
                or "broken pipe" in low or "reset by peer" in low
                or "disconnected" in low or "refused" in low):
            return "连接失败 / 被断开"
        if ("无效" in low or "分片" in low or "格式" in low or "空" in low
                or "过少" in low or "网页" in low or "错误内容" in low
                or "非媒体" in low or "invalid" in low):
            return "格式 / 内容无效"
        if "检测异常" in low or "error" in low or "exception" in low:
            return "检测异常"
        return "其他"

    def _reset_fail_stats(self) -> None:
        self._fail_stats.clear()
        self._fail_total = 0
        self.lbl_fail_state.configure(text="不可用 0 条")
        self.lbl_fail_stats.configure(text="暂无数据，运行后按分类实时统计")

    def _update_fail_stats(self, reason_text: str) -> None:
        """检测结果里每出现一条不可用/已过滤说明，就累加对应大分类并刷新显示."""
        cat = self._classify_reason(reason_text)
        self._fail_stats[cat] = self._fail_stats.get(cat, 0) + 1
        self._fail_total += 1
        parts = [f"{name} {count} 条"
                 for name, count in sorted(self._fail_stats.items(),
                                           key=lambda kv: (-kv[1], kv[0]))]
        self.lbl_fail_state.configure(text=f"不可用 {self._fail_total} 条")
        self.lbl_fail_stats.configure(
            text="    ·    ".join(parts) if parts else "暂无数据",
            foreground=self.c["text_fg"],
        )

    def _on_entry(self, result) -> None:
        self.queue.put(("entry", result))

    def _drain_queue(self) -> None:
        try:
            for _ in range(400):
                item = self.queue.get_nowait()
                kind = item[0]
                if kind == "log":
                    self._append_log(item[1], item[2])
                elif kind == "progress":
                    _, done, total, ok, failed, label = item
                    self.progress.configure(maximum=max(total, 1), value=done)
                    self.lbl_stats.configure(
                        text=f"进度 {done}/{total}   可用 {ok}   不可用 {failed}   当前：{label}"
                    )
                    self.lbl_result_state.configure(
                        text=f"{done}/{total} 条", foreground=self.c["ok"]
                    )
                elif kind == "entry":
                    self._insert_result(item[1])
                elif kind == "finish":
                    self._on_finish(item[1])
                elif kind == "retest_done":
                    self._rebuild_verified_tree()
                    self.lbl_verify_hint.configure(
                        text="重测完成，列表已按最新结果刷新", foreground=self.c["ok"]
                    )
                elif kind == "all_result":
                    result = item[1]
                    self._record_check(result.entry, ok=bool(result.ok),
                                       reason=result.reason or "")
                elif kind == "retest_log":
                    text, level, done, total, ok, fail = item[1:7]
                    self._append_retest_log(text, level)
                    self._update_retest_log_header(done, total, ok, fail)
                elif kind == "retest_stage":
                    state = self._retest_log_alive()
                    if state:
                        state["lbl"].configure(text=item[1], foreground=self.c["ok"])
                elif kind == "all_done":
                    stats = item[1] if len(item) > 1 and isinstance(item[1], dict) else {}
                    self._rebuild_all_trees()
                    self._save_all_records()
                    self._retest_running = False
                    self._finish_retest_log(stats)
                    self.log("info", "重测完成，所有数据源管理页已按最新结果刷新")
        except queue.Empty:
            pass
        self._queue_job = self.after(120, self._drain_queue)

    def _insert_result(self, result) -> None:
        self.results.append(result)
        entry = result.entry
        filtered = result.reason.startswith("[已过滤]")
        status = ("已过滤" if filtered
                  else "可用" if result.ok else "不可用")
        # 不可用分析：非可用结果实时累加大分类统计
        if not result.ok:
            self._update_fail_stats(result.note or result.reason or "-")
        # 登记/更新到「所有数据源管理」（安装以来导入过的全部数据）
        self._record_check(entry, ok=bool(result.ok),
                           reason=result.reason or "", filtered=filtered)
        self.tree.insert(
            "", "end",
            values=(
                status,
                entry.name,
                entry.group or "-",
                entry.url,
                f"{result.delay_ms:.0f}" if result.delay_ms else "-",
                f"{result.speed_kbs:.1f}" if result.speed_kbs else "-",
                result.resolution or "-",
                "通过" if result.deep_ok else ("未完成" if result.note else "-"),
                result.note or result.reason or "-",
            ),
            tags=("ok" if result.ok else "bad",),
        )
        if result.ok:
            self._add_verified({
                "name": entry.name,
                "group": entry.group,
                "logo": entry.logo,
                "url": entry.url,
                "headers": dict(entry.headers or {}),
                "delay_ms": result.delay_ms,
                "speed_kbs": result.speed_kbs,
                "resolution": result.resolution,
                "deep_ok": result.deep_ok,
                "source": entry.source,
            })
        else:
            self._add_failed(result, filtered=filtered)

    # ---------- 验证源管理 ----------
    def _load_times_from_result(self) -> dict:
        """从上次 result.json 取回每个地址首次/最新验证成功时间."""
        times: dict = {}
        try:
            data = json.loads(
                (self.config_obj.output_dir / "result.json").read_text(encoding="utf-8")
            )
            for channel in data.get("channels", []) or []:
                for source in channel.get("sources", []) or []:
                    url = source.get("url") or ""
                    first = source.get("first_ok_at") or source.get("last_ok_at")
                    last = source.get("last_ok_at") or first
                    if url and first:
                        times[url] = {"first": first, "last": last}
        except Exception:
            pass
        return times

    def _normalize_verified(self, record: dict, from_disk: bool = False) -> dict:
        """补齐首次验证成功时间 / 最新验证成功时间；分组名统一去掉图标 / 符号."""
        rec = dict(record)
        rec["group"] = self.group_overrides.apply(rec.get("url") or "", rec.get("group"))
        url = rec.get("url") or ""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if from_disk:
            first = rec.get("first_ok_at") or rec.get("last_ok_at") or ""
            last = rec.get("last_ok_at") or first
        else:
            prev = self.verified_times.get(url) or {}
            first = prev.get("first") or now
            last = now
        rec["first_ok_at"] = first
        rec["last_ok_at"] = last
        if first:
            self.verified_times[url] = {"first": first, "last": last}
        return rec

    def _verified_values(self, record: dict) -> tuple:
        return (
            record.get("name") or "-",
            group_label(record.get("group")),
            record.get("url") or "-",
            f"{record.get('delay_ms', 0):.0f}" if record.get("delay_ms") else "-",
            f"{record.get('speed_kbs', 0):.1f}" if record.get("speed_kbs") else "-",
            record.get("resolution") or "-",
            "通过" if record.get("deep_ok") else "未完成",
            record.get("source") or "-",
            record.get("first_ok_at") or "-",
            record.get("last_ok_at") or "-",
        )

    def _insert_verified_row(self, record: dict, tree=None, rows=None) -> str:
        tree = tree or self.tree_verified
        rows = rows if rows is not None else self.verified_rows
        iid = tree.insert(
            "", "end", values=("☐",) + self._verified_values(record), tags=("ok",)
        )
        rows[iid] = record
        return iid

    def _failed_values(self, record: dict) -> tuple:
        return (
            record.get("name") or "-",
            group_label(record.get("group")),
            record.get("url") or "-",
            record.get("status") or "失败",
            record.get("reason") or "-",
            record.get("source") or "-",
            record.get("last_at") or "-",
        )

    def _insert_failed_row(self, record: dict) -> str:
        iid = self.tree_failed.insert(
            "", "end", values=("☐",) + self._failed_values(record), tags=("bad",)
        )
        self.failed_rows[iid] = record
        return iid

    def _add_verified(self, record: dict) -> None:
        """运行中实时新增一条可用源；结束后会统一重排一次.

        屏蔽源不进入验证结果页：只更新登记簿状态，不加入 verified。
        """
        url = record.get("url") or ""
        if url in (getattr(self, "_blocked_urls", None) or set()):
            return
        rec = self._normalize_verified(record)
        self.verified.append(rec)
        if self._verify_matches(rec, self._verify_terms()):
            self._insert_verified_row(rec)
        self._update_verify_count()

    def _add_failed(self, result, filtered: bool = False) -> None:
        """运行中实时新增一条失败/已过滤源（仅本次运行，不持久化）."""
        url = result.entry.url
        if not url or url in (getattr(self, "_blocked_urls", None) or set()):
            return
        rec = {
            "name": result.entry.name or "",
            "group": self.group_overrides.apply(url, result.entry.group),
            "url": url,
            "source": result.entry.source or "",
            "headers": dict(result.entry.headers or {}),
            "delay_ms": result.delay_ms,
            "speed_kbs": result.speed_kbs,
            "resolution": result.resolution or "",
            "deep_ok": bool(result.deep_ok),
            "status": "已过滤" if filtered else "失败",
            "reason": result.note or result.reason or "-",
            "last_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        self.failed.append(rec)
        if self._verify_matches(rec, self._verify_terms()):
            self._insert_failed_row(rec)
        self._update_verify_count()

    def _clear_verified(self, persist: bool = False) -> None:
        """清空本次验证结果（成功+失败）；单次验证结果不持久化."""
        self.verified.clear()
        self.verified_rows.clear()
        self.tree_verified.delete(*self.tree_verified.get_children())
        self.failed.clear()
        self.failed_rows.clear()
        self.tree_failed.delete(*self.tree_failed.get_children())
        self._update_verify_count()

    def _set_verified_records(self, records: list[dict], hint: str) -> None:
        # 屏蔽源不恢复到验证结果页
        blocked = getattr(self, "_blocked_urls", None) or set()
        records = [r for r in records if (r.get("url") or "") not in blocked]
        self.verified = [self._normalize_verified(r, from_disk=True) for r in records]
        self._rebuild_verified_tree()
        self.lbl_verify_hint.configure(text=hint, foreground=self.c["ok"])

    # ---------- 搜索 / 排序 ----------
    # 搜索范围下拉框对应的记录字段；None 表示全部字段
    VERIFY_FIELD_KEYS = {
        "全部": None,
        "频道": ("name",),
        "分组": ("group",),
        "地址": ("url",),
        "分辨率": ("resolution",),
        "深度校验": ("deep",),
        "来源": ("source",),
        "状态": ("status",),
        "失败原因": ("reason",),
    }
    VERIFY_ALL_FIELDS = (
        "name", "group", "url", "resolution", "deep", "source", "status", "reason"
    )

    def _verify_field(self) -> str:
        getter = getattr(self, "var_verify_field", None)
        return getter.get() if getter else "全部"

    def _verify_terms(self) -> list[str]:
        return (self.var_verify_search.get() or "").strip().casefold().split()

    def _verify_matches(self, record: dict, terms: list[str]) -> bool:
        if not terms:
            return True
        keys = self.VERIFY_FIELD_KEYS.get(self._verify_field()) or self.VERIFY_ALL_FIELDS
        values = []
        for key in keys:
            if key == "deep":
                values.append("通过" if record.get("deep_ok") else "未完成")
            else:
                values.append(str(record.get(key) or ""))
        haystack = " ".join(values).casefold()
        return all(term in haystack for term in terms)

    def _on_verify_search_changed(self, *_args) -> None:
        if self._search_job:
            try:
                self.after_cancel(self._search_job)
            except (tk.TclError, ValueError):
                pass
        self._search_job = self.after(160, self._rebuild_verified_tree)

    def _clear_verify_search(self) -> None:
        self.var_verify_search.set("")
        self._rebuild_verified_tree()

    @staticmethod
    def _resolution_key(text) -> tuple[int, int]:
        """分辨率按宽x高数值排序（1920x1080 > 1280x720 > 720x540），无值排最后由 reverse 控制."""
        match = re.match(r"\s*(\d+)\s*[xX×*]\s*(\d+)", str(text or ""))
        if match:
            return (int(match.group(1)), int(match.group(2)))
        return (0, 0)

    def _verified_sort_value(self, record: dict, col: str):
        if col == "delay":
            return float(record.get("delay_ms") or 0)
        if col == "speed":
            return float(record.get("speed_kbs") or 0)
        if col == "res":
            return self._resolution_key(record.get("resolution"))
        if col == "deep":
            return 1 if record.get("deep_ok") else 0
        if col == "first_at":
            return str(record.get("first_ok_at") or "")
        if col == "last_at":
            return str(record.get("last_ok_at") or "")
        return str(record.get(col) or "").casefold()

    def _failed_sort_value(self, record: dict, col: str):
        if col == "last_at":
            return str(record.get("last_at") or "")
        return str(record.get(col) or "").casefold()

    def _active_verify_index(self) -> int:
        if not hasattr(self, "verify_sub"):
            return 0
        try:
            return self.verify_sub.index(self.verify_sub.select())
        except (tk.TclError, ValueError):
            return 0

    def _active_verify_tree(self) -> ttk.Treeview:
        return self.tree_failed if self._active_verify_index() == 1 else self.tree_verified

    def _on_verify_sub_changed(self) -> None:
        """切换成功 / 失败子页时同步按钮栏状态与导出可用性."""
        failed = self._active_verify_index() == 1
        if getattr(self, "btn_verify_export", None):
            self.btn_verify_export.configure(state="disabled" if failed else "normal")
        self._on_verify_selection_changed(self._active_verify_tree())

    def _sort_verified(self, col: str, tree=None) -> None:
        tree = tree or self.tree_verified
        failed = tree is getattr(self, "tree_failed", None)
        col_var = "failed_sort_col" if failed else "verify_sort_col"
        rev_var = "failed_sort_reverse" if failed else "verify_sort_reverse"
        if getattr(self, col_var) == col:
            setattr(self, rev_var, not getattr(self, rev_var))
        else:
            setattr(self, col_var, col)
            setattr(self, rev_var, False)
        self._rebuild_verified_tree()

    def _update_heading_arrows(self, tree=None) -> None:
        tree = tree or self.tree_verified
        failed = tree is getattr(self, "tree_failed", None)
        headings = self._failed_headings if failed else self._verify_headings
        sort_col = self.failed_sort_col if failed else self.verify_sort_col
        reverse = self.failed_sort_reverse if failed else self.verify_sort_reverse
        for col, (title, _width) in headings.items():
            arrow = " ▼" if (col == sort_col and reverse) else (
                " ▲" if col == sort_col else "")
            tree.heading(col, text=title + arrow)

    def _rebuild_one_verify_tree(self, tree: ttk.Treeview, rows: dict,
                                 records: list[dict], sort_col: str | None,
                                 reverse: bool, value_fn) -> int:
        if sort_col:
            try:
                records.sort(key=lambda r: value_fn(r, sort_col), reverse=reverse)
            except (TypeError, ValueError):
                pass
        selected_urls = {
            rows[i].get("url") for i in tree.selection() if i in rows
        }
        tree.delete(*tree.get_children())
        rows.clear()
        for record in records:
            iid = self._insert_verified_row(record, tree=tree, rows=rows) if (
                tree is self.tree_verified) else self._insert_failed_row(record)
            if record.get("url") in selected_urls:
                tree.selection_add(iid)
        self._update_heading_arrows(tree)
        return len(records)

    def _rebuild_verified_tree(self) -> None:
        """按当前搜索词重建两个子页，并各自应用排序；保留各自勾选."""
        if self._search_job:
            try:
                self.after_cancel(self._search_job)
            except (tk.TclError, ValueError):
                pass
        self._search_job = None
        terms = self._verify_terms()
        ok_recs = [r for r in self.verified if self._verify_matches(r, terms)]
        bad_recs = [r for r in self.failed if self._verify_matches(r, terms)]
        self._rebuild_one_verify_tree(
            self.tree_verified, self.verified_rows, ok_recs,
            self.verify_sort_col, self.verify_sort_reverse, self._verified_sort_value,
        )
        self._rebuild_one_verify_tree(
            self.tree_failed, self.failed_rows, bad_recs,
            self.failed_sort_col, self.failed_sort_reverse, self._failed_sort_value,
        )
        self.verify_sub.tab(0, text=f"  验证成功（{len(ok_recs)}）  ")
        self.verify_sub.tab(1, text=f"  验证失败（{len(bad_recs)}）  ")
        self._update_verify_count()
        self._on_verify_selection_changed(self._active_verify_tree())

    def _update_verify_count(self, visible: int | None = None) -> None:
        """顶部与搜索模块显示两个子页的合计命中数."""
        ok_vis = len(self.tree_verified.get_children())
        bad_vis = len(self.tree_failed.get_children())
        visible = ok_vis + bad_vis if visible is None else visible
        total = len(self.verified) + len(self.failed)
        label = f"{visible} 条" if visible == total else f"{visible} / {total} 条"
        self.lbl_verified_count.configure(text=label, foreground=self.c["ok"])
        self.lbl_search_state.configure(
            text=f"命中 {visible} / {total} 条", foreground=self.c["ok"]
        )

    # ---------- 清空验证数据（二次确认） ----------
    def _clear_verified_data(self) -> None:
        total = len(self.verified) + len(self.failed)
        if total == 0:
            messagebox.showinfo("清空验证数据", "当前没有可清空的验证数据。")
            return
        visible = [
            self.verified_rows[i] for i in self.tree_verified.get_children()
            if i in self.verified_rows
        ] + [
            self.failed_rows[i] for i in self.tree_failed.get_children()
            if i in self.failed_rows
        ]
        filtered = len(visible) < total
        panel = self.c["panel"]

        dialog = self._light_toplevel(self)
        dialog.title("清空验证数据")
        dialog.geometry("620x235")
        dialog.minsize(540, 215)
        dialog.transient(self)
        dialog.configure(background=panel)

        header = tk.Frame(dialog, background=panel)
        header.pack(fill="x", padx=18, pady=(18, 8))
        tk.Label(header, text="确定要清空验证数据吗？", background=panel,
                 foreground=self.c["text_fg"],
                 font=("Helvetica", 14, "bold")).pack(side="left")

        info = tk.Frame(dialog, background=panel)
        info.pack(fill="both", expand=True, padx=18, pady=(0, 6))
        for line in (
            f"当前搜索结果 {len(visible)} 条，全部验证数据 {total} 条"
            f"（成功 {len(self.verified)} / 失败 {len(self.failed)}）。",
            "清空会同时作用于成功与失败两个列表；本页只显示本次单次验证结果。",
            "清空后如需再次查看，可重新运行「排重检测」或「全量检测」。",
        ):
            tk.Label(info, text=line, background=panel, foreground=self.c["text_fg"],
                     anchor="w", justify="left",
                     font=("Helvetica", 12)).pack(fill="x", pady=2)

        # 底部按钮区先占位，保证窗口再小也能完整看到
        footer = tk.Frame(dialog, background=panel)
        footer.pack(side="bottom", fill="x", padx=18, pady=(8, 16))

        def close() -> None:
            dialog.grab_release()
            dialog.destroy()

        def apply_clear(scope: str) -> None:
            if scope == "all":
                removed = total
                self.verified.clear()
                self.failed.clear()
            else:
                removed = len(visible)
                remove_ids = {id(r) for r in visible}
                self.verified = [r for r in self.verified if id(r) not in remove_ids]
                self.failed = [r for r in self.failed if id(r) not in remove_ids]
            self.var_verify_search.set("")
            self._rebuild_verified_tree()
            message = f"已清空 {removed} 条验证数据"
            self.lbl_verify_hint.configure(text=message, foreground=self.c["ok"])
            self.log("info", message)
            close()

        self._flat_button(footer, "取消", close).pack(side="right")
        self._flat_button(footer, f"清空全部（{total} 条）",
                          lambda: apply_clear("all")).pack(side="right", padx=(0, 10))
        if filtered:
            self._flat_button(footer, f"仅清空当前结果（{len(visible)} 条）",
                              lambda: apply_clear("visible"), accent=True).pack(
                side="right", padx=(0, 10))
        else:
            self._flat_button(footer, "确定清空", lambda: apply_clear("all"),
                              accent=True).pack(side="right", padx=(0, 10))
        dialog.bind("<Escape>", lambda _e: close())
        dialog.grab_set()

    def _copy_verified_url(self, event) -> None:
        tree = getattr(event, "widget", self.tree_verified)
        row = tree.identify_row(event.y)
        if not row:
            return
        values = tree.item(row, "values")
        if len(values) > 2:
            self.clipboard_clear()
            self.clipboard_append(values[2])
            self.log("info", f"已复制地址：{values[2]}")

    # ---------- 验证结果右键 / 按钮栏：按当前子页生效 ----------
    def _selected_verified_records(self, tree=None) -> list[dict]:
        tree = tree or self._active_verify_tree()
        rows = self.failed_rows if tree is self.tree_failed else self.verified_rows
        return [rows[i] for i in tree.selection() if i in rows]

    def _on_verify_click(self, event, tree=None) -> str | None:
        """点击行首「选」列 = 勾选/取消该行；勾选即行选中."""
        tree = tree or self._active_verify_tree()
        if tree.identify_region(event.x, event.y) != "cell":
            return None
        if tree.identify_column(event.x) != "#1":
            return None
        row = tree.identify_row(event.y)
        if not row:
            return None
        if row in tree.selection():
            tree.selection_remove(row)
        else:
            tree.selection_add(row)
        return "break"

    def _on_verify_selection_changed(self, tree=None) -> None:
        tree = tree or self._active_verify_tree()
        self._sync_check_column(tree)
        rows = tree.get_children()
        selected = tree.selection()
        if getattr(self, "btn_play_row", None):
            self.btn_play_row.configure(
                state="normal" if len(selected) == 1 else "disabled")
        if getattr(self, "lbl_selected_state", None):
            self.lbl_selected_state.configure(
                text=f"已选 {len(selected)} 条" if selected else "未选中")
        if getattr(self, "btn_select_all", None):
            self.btn_select_all.configure(
                text="取消全选" if rows and len(selected) >= len(rows) else "全选")

    def _sync_check_column(self, tree=None) -> None:
        """行首勾选框与行选中状态保持一致（☑/☐）."""
        tree = tree or self._active_verify_tree()
        selected = set(tree.selection())
        for iid in tree.get_children():
            mark = "☑" if iid in selected else "☐"
            if tree.set(iid, "sel") != mark:
                tree.set(iid, "sel", mark)

    def _toggle_select_all_verified(self, tree=None) -> None:
        """全选/取消全选（只作用于当前子页当前搜索结果里的可见行）."""
        tree = tree or self._active_verify_tree()
        rows = tree.get_children()
        if not rows:
            return
        if len(tree.selection()) >= len(rows):
            tree.selection_remove(tree.selection())
        else:
            tree.selection_set(rows)

    def _show_verified_menu(self, event) -> None:
        # 右键可能来自未选中的子页：先切到实际点击的子页再弹菜单
        widget = getattr(event, "widget", None)
        if widget is getattr(self, "tree_failed", None):
            self.verify_sub.select(self.verify_bad_tab)
        elif widget is getattr(self, "tree_verified", None):
            self.verify_sub.select(self.verify_ok_tab)
        tree = self._active_verify_tree()
        row = tree.identify_row(event.y)
        if row and row not in tree.selection():
            tree.selection_set(row)
        if not tree.selection():
            return
        menu = tk.Menu(
            self, tearoff=0,
            background=self.c["panel"], foreground=self.c["text_fg"],
            activebackground=self.c["sel_bg"], activeforeground=self.c["sel_fg"],
            relief="flat", borderwidth=1, font=("Helvetica", 13),
        )
        menu.add_command(label="播放", command=self._play_verified)
        menu.add_command(label="复制", command=self._copy_verified_clipboard)
        menu.add_command(label="重测", command=self._retest_verified)
        if self._active_verify_index() == 1:
            menu.add_command(label="添加到验证成功",
                             command=self._promote_failed_to_verified)
        menu.add_separator()
        menu.add_command(label="删除", command=self._delete_verified_rows)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _copy_verified_clipboard(self) -> None:
        records = self._selected_verified_records()
        urls = [r.get("url") or "" for r in records if r.get("url")]
        if not urls:
            return
        self.clipboard_clear()
        self.clipboard_append("\n".join(urls))
        self.log("info", f"已复制 {len(urls)} 条地址")

    def _play_verified(self) -> None:
        records = self._selected_verified_records()
        if not records:
            return
        if len(records) > 1:
            self.log("warn", "播放一次只支持一条源；多条源请用「复制」或「重测」")
            self.lbl_verify_hint.configure(
                text="播放仅支持单条源，请减少选中数量", foreground=self.c["warn"]
            )
            return
        url = records[0].get("url") or ""
        if not url:
            return
        try:
            subprocess.Popen(["open", url])
            self.log("info", f"已调用系统默认播放器打开：{records[0].get('name') or url}")
        except Exception as exc:
            self.log("warn", f"播放失败：{exc}")

    def _delete_verified_rows(self) -> None:
        records = self._selected_verified_records()
        if not records:
            return
        remove_ids = {id(r) for r in records}
        failed_tab = self._active_verify_index() == 1
        if failed_tab:
            self.failed = [r for r in self.failed if id(r) not in remove_ids]
        else:
            self.verified = [r for r in self.verified if id(r) not in remove_ids]
        self._rebuild_verified_tree()
        message = f"已删除 {len(records)} 条验证数据"
        self.lbl_verify_hint.configure(text=message, foreground=self.c["ok"])
        self.log("info", message)

    def _retest_verified(self) -> None:
        """右键「重测」：成功页重测失败移入失败页；失败页重测成功移入成功页."""
        records = self._selected_verified_records()
        if not records:
            return
        from_failed = self._active_verify_index() == 1
        settings = self.config_obj.settings
        ffprobe_bin = (self.config_obj.ffprobe_bin()
                       if settings.get("ffprobe_enabled") else "")
        self.log("info", f"开始重测 {len(records)} 条源…")

        def worker():
            for rec in records:
                entry = Entry(
                    name=rec.get("name") or "", url=rec.get("url") or "",
                    group=self.group_overrides.apply(
                        rec.get("url") or "", rec.get("group")),
                    source=rec.get("source") or "retest",
                    logo=rec.get("logo") or "",
                    headers=rec.get("headers") or {},
                )
                try:
                    result = check_entry(entry, settings, ffprobe_bin)
                except Exception as exc:
                    self.queue.put(("log", "warn", f"重测出错 {entry.url}：{exc}"))
                    continue
                now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                if result.ok:
                    first = (self.verified_times.get(entry.url) or {}).get("first") or now
                    if from_failed:
                        self.failed = [r for r in self.failed if r is not rec]
                        ok_rec = self._normalize_verified({
                            "name": entry.name, "group": entry.group,
                            "logo": rec.get("logo") or "",
                            "url": entry.url, "headers": dict(entry.headers or {}),
                            "delay_ms": result.delay_ms, "speed_kbs": result.speed_kbs,
                            "resolution": result.resolution or "",
                            "deep_ok": bool(result.deep_ok),
                            "source": rec.get("source") or "",
                            "first_ok_at": first, "last_ok_at": now,
                        }, from_disk=True)
                        if entry.url not in (getattr(self, "_blocked_urls", None) or set()):
                            self.verified.append(ok_rec)
                    else:
                        rec.update({
                            "delay_ms": result.delay_ms,
                            "speed_kbs": result.speed_kbs,
                            "resolution": result.resolution or "",
                            "deep_ok": bool(result.deep_ok),
                            "last_ok_at": now,
                        })
                    self.verified_times[entry.url] = {"first": first, "last": now}
                    # 同步登记到「所有数据源管理」的成功次数
                    self.queue.put(("all_result", result))
                    self.queue.put(("log", "info",
                                    f"重测可用：{entry.name or entry.url}"
                                    f"（延迟 {result.delay_ms:.0f}ms）"))
                else:
                    reason = result.note or result.reason or "无数据"
                    if from_failed:
                        rec.update({
                            "status": "失败", "reason": reason,
                            "delay_ms": result.delay_ms,
                            "speed_kbs": result.speed_kbs,
                            "resolution": result.resolution or "",
                            "deep_ok": bool(result.deep_ok), "last_at": now,
                        })
                    else:
                        self.verified = [r for r in self.verified if r is not rec]
                        if entry.url not in (getattr(self, "_blocked_urls", None) or set()):
                            self.failed.append({
                                "name": entry.name, "group": entry.group,
                                "url": entry.url,
                                "source": rec.get("source") or "",
                                "headers": dict(entry.headers or {}),
                                "delay_ms": result.delay_ms,
                                "speed_kbs": result.speed_kbs,
                                "resolution": result.resolution or "",
                                "deep_ok": bool(result.deep_ok),
                                "status": "失败", "reason": reason, "last_at": now,
                            })
                    # 失败次数与最新状态同样登记
                    self.queue.put(("all_result", result))
                    self.queue.put(("log", "warn",
                                    f"重测不可用：{entry.name or entry.url}（{reason}）"))
            self.queue.put(("retest_done",))

        threading.Thread(target=worker, daemon=True).start()

    def _selected_verified_or_all(self) -> list[dict]:
        """导出只基于当前搜索结果；有选中行时导出所选."""
        selected = self.tree_verified.selection()
        if selected:
            return [self.verified_rows[i] for i in selected if i in self.verified_rows]
        return [
            self.verified_rows[i] for i in self.tree_verified.get_children()
            if i in self.verified_rows
        ]

    def _render_verified(self, records: list[dict], fmt: str) -> str:
        """复用 writer 的 m3u/txt 渲染，保证与 result 文件格式一致."""
        views = []
        for item in records:
            entry = SimpleNamespace(
                name=item.get("name") or "未命名频道",
                url=item.get("url") or "",
                group=group_label(self.group_overrides.apply(
                    item.get("url") or "", item.get("group"))),
                logo=item.get("logo") or "",
                headers=item.get("headers") or {},
                key="",
                source=item.get("source") or "",
            )
            views.append(SimpleNamespace(
                entry=entry,
                ok=True,
                deep_ok=bool(item.get("deep_ok")),
                speed_kbs=float(item.get("speed_kbs") or 0),
                delay_ms=float(item.get("delay_ms") or 0),
            ))
        channels = sort_channels(
            build_channels(views, {"min_speed_kbs": 0, "max_per_channel": 0}),
            self.config_obj.settings,
        )
        if fmt == "m3u":
            return render_m3u(channels)
        return render_txt(channels, datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

    def _export_verified(self, fmt: str) -> None:
        if self._active_verify_index() == 1:
            hint = "失败列表不提供导出，请切换到「验证成功」子页"
            self.lbl_verify_hint.configure(text=hint, foreground=self.c["warn"])
            self.log("warn", f"导出取消：{hint}")
            return
        records = self._selected_verified_or_all()
        if not records:
            hint = ("当前搜索结果为空，没有可导出的可用源" if self._verify_terms()
                    else "没有可导出的可用源")
            self.lbl_verify_hint.configure(text=hint, foreground=self.c["warn"])
            self.log("warn", f"导出取消：{hint}")
            return
        ext = ".m3u" if fmt == "m3u" else ".txt"
        default_name = f"iptv-verified-{datetime.now():%Y%m%d-%H%M%S}{ext}"
        path = filedialog.asksaveasfilename(
            title=f"导出验证成功的源为 {ext.upper()}",
            defaultextension=ext,
            initialfile=default_name,
            initialdir=str(self.config_obj.output_dir),
            filetypes=[("M3U 播放列表" if fmt == "m3u" else "TXT 文本", f"*{ext}")],
        )
        if not path:
            return
        try:
            content = self._render_verified(records, fmt)
            Path(path).write_text(content, encoding="utf-8")
            scope = "当前搜索结果" if self._verify_terms() else "全部验证数据"
            message = f"已导出 {len(records)} 条可用源（{scope}）：{path}"
            self.lbl_verify_hint.configure(text=message, foreground=self.c["ok"])
            self.log("info", message)
        except OSError as exc:
            self.lbl_verify_hint.configure(text="导出失败", foreground=self.c["warn"])
            messagebox.showerror("导出失败", str(exc))

    # ---------- 所有数据源管理 ----------
    # 安装软件以来导入过的全部数据：按 URL 归并，记录验证成功/失败次数
    ALL_FIELD_KEYS = {
        "全部": None,
        "频道": ("name",),
        "分组": ("group",),
        "地址": ("url",),
        "来源": ("source",),
        "最新状态": ("status",),
    }

    def _all_state_path(self) -> Path:
        return self.config_obj.config_dir / "all_entries.json"

    def _blocked_state_path(self) -> Path:
        return self.config_obj.config_dir / "blocked.json"

    def _atomic_write_json(self, path: Path, payload: dict) -> None:
        """原子写 JSON：先保留上一版 .bak，再写临时文件并 os.replace.

        过去直接 write_text 覆盖大文件，一旦中途退出/写入中断文件会损坏，
        下次启动时读不到记录，就会连带把屏蔽标记一起清掉。
        """
        tmp = path.with_name(path.name + ".tmp")
        try:
            if path.is_file():
                shutil.copy2(path, path.with_name(path.name + ".bak"))
            tmp.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            os.replace(tmp, path)
        except OSError as exc:
            self.log("warn", f"保存 {path.name} 失败：{exc}")
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            raise

    def _read_json_with_backup(self, path: Path, label: str) -> dict | None:
        """读 JSON；主文件损坏时自动用 .bak 恢复，返回 None 表示两者都不可用."""
        for candidate in (path, path.with_name(path.name + ".bak")):
            if not candidate.is_file():
                continue
            try:
                data = json.loads(candidate.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    if candidate is not path:
                        self._atomic_write_json(path, data)
                        self.log("warn", f"{label}损坏，已从 {candidate.name} 恢复")
                    return data
            except (OSError, ValueError):
                continue
        return None

    def _backup_before_migration(self, path: Path) -> None:
        """历史分组名迁移前留一份原文件（.bak），避免清洗写回无法回退."""
        try:
            shutil.copy2(path, path.with_name(path.name + ".bak"))
        except OSError as exc:
            self.log("warn", f"备份 {path.name} 失败：{exc}")

    def _load_blocked_state(self) -> dict[str, dict]:
        """读取独立屏蔽清单 config/blocked.json（损坏时回退 .bak）."""
        path = self._blocked_state_path()
        data = self._read_json_with_backup(path, "屏蔽清单")
        if data is None:
            if path.is_file():
                try:
                    path.rename(path.with_name(path.name + ".broken"))
                except OSError:
                    pass
            return {}
        raw = data.get("blocked") or {}
        if not isinstance(raw, dict):
            return {}
        out: dict[str, dict] = {}
        for url, item in raw.items():
            if not url:
                continue
            info = item if isinstance(item, dict) else {}
            snap = info.get("snapshot")
            out[url] = {
                "blocked_at": info.get("blocked_at") or "",
                "snapshot": dict(snap) if isinstance(snap, dict) else None,
            }
        return out

    def _save_blocked_state(self) -> None:
        """把当前屏蔽源独立落盘，作为屏蔽状态的权威来源."""
        if (getattr(self, "_all_load_failed", False)
                or not getattr(self, "_all_records_loaded", False)):
            return
        blocked: dict[str, dict] = {}
        for url, rec in self.all_records.items():
            if not url or not rec.get("blocked"):
                continue
            prior = self._blocked_list.get(url) or {}
            snap = rec.get("blocked_snapshot")
            blocked[url] = {
                "blocked_at": rec.get("blocked_at") or prior.get("blocked_at") or "",
                "snapshot": (dict(snap) if isinstance(snap, dict)
                             else prior.get("snapshot")),
            }
        self._blocked_list = blocked
        self._atomic_write_json(
            self._blocked_state_path(),
            {
                "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "blocked": blocked,
            },
        )

    def _merge_blocked_state(self) -> None:
        """启动自愈：屏蔽清单与登记簿双向合并，任一侧丢失都能恢复."""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        changed = 0
        for url, info in self._blocked_list.items():
            rec = self.all_records.get(url)
            if rec is None:
                snap = info.get("snapshot") or {}
                rec = {
                    "name": snap.get("name") or "",
                    "group": self.group_overrides.apply(url, snap.get("group") or ""),
                    "url": url,
                    "source": snap.get("source") or "",
                    "headers": dict(snap.get("headers") or {}),
                    "ok_count": 0, "fail_count": 0,
                    "last_status": "未验证", "last_at": "", "last_reason": "",
                    "first_seen": info.get("blocked_at") or now,
                }
                self.all_records[url] = rec
                changed += 1
            if not rec.get("blocked"):
                rec["blocked"] = True
                changed += 1
            if not rec.get("blocked_snapshot") and isinstance(info.get("snapshot"), dict):
                rec["blocked_snapshot"] = dict(info["snapshot"])
                changed += 1
            if info.get("blocked_at") and not rec.get("blocked_at"):
                rec["blocked_at"] = info["blocked_at"]
        for url, rec in self.all_records.items():
            if rec.get("blocked") and url not in self._blocked_list:
                self._blocked_list[url] = {
                    "blocked_at": rec.get("blocked_at") or now,
                    "snapshot": (dict(rec["blocked_snapshot"])
                                 if isinstance(rec.get("blocked_snapshot"), dict)
                                 else None),
                }
                changed += 1
        self._blocked_urls = {u for u, r in self.all_records.items() if r.get("blocked")}
        if changed:
            self._save_all_records()
            self.log("info", f"已校验并同步屏蔽清单（{len(self._blocked_urls)} 条）")

    def _load_all_records(self) -> None:
        path = self._all_state_path()
        data = self._read_json_with_backup(path, "所有数据源登记簿")
        if data is None:
            # 关键保护：登记簿读不全时绝不用空表/残表写回覆盖磁盘，
            # 否则屏蔽标记和全部历史统计会被一次性清空。
            self._all_load_failed = True
            self.log("warn", "所有数据源登记簿与备份均不可用，已暂停写入以保护历史数据")
            return
        try:
            dirty = 0
            for rec in data.get("records") or []:
                url = rec.get("url") or ""
                if not url:
                    continue
                cleaned = self.group_overrides.apply(url, rec.get("group"))
                if cleaned != (rec.get("group") or ""):
                    rec["group"] = cleaned
                    dirty += 1
                self.all_records[url] = rec
            self._all_records_loaded = True
            if dirty:
                self._backup_before_migration(path)
                self._save_all_records()
                self.log("info", f"已整理 {dirty} 条记录的分组名"
                                 f"（去掉图标 / 符号，同名分组已合并），"
                                 f"原文件备份为 {path.name}.bak")
            self._merge_blocked_state()
            self._sync_all_from_result()
            self._rebuild_all_trees()
            self.log("info", f"已载入历史数据记录 {len(self.all_records)} 条"
                             f"（屏蔽 {len(self._blocked_urls)} 条）")
        except Exception as exc:
            self._all_load_failed = True
            self.log("warn", f"读取所有数据源记录失败：{exc}")

    def _save_all_records(self) -> None:
        if (getattr(self, "_all_load_failed", False)
                or not getattr(self, "_all_records_loaded", False)):
            self.log("warn", "登记簿未完整载入，已跳过保存以保护现有数据")
            return
        try:
            self._atomic_write_json(
                self._all_state_path(),
                {
                    "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "records": list(self.all_records.values()),
                },
            )
            self._all_dirty = 0
            self._save_blocked_state()
        except OSError:
            pass

    def _sync_all_from_result(self) -> None:
        """把 result.json 里的历史成功源并入登记簿（只补缺失的 URL，不重复计数）.

        旧版本运行没有累计次数，这里给历史成功源补上 1 次成功作为起点；
        本次运行实时计过数的 URL 已在登记簿里，不会重复累加。
        """
        path = self.config_obj.output_dir / "result.json"
        if not path.is_file():
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return
        updated_at = data.get("updated_at") or ""
        added = 0
        for channel in data.get("channels", []) or []:
            for source in channel.get("sources", []) or []:
                if source.get("ok") is False:
                    continue
                url = source.get("url") or ""
                if not url or url in self.all_records:
                    continue
                last_at = source.get("last_ok_at") or updated_at
                self.all_records[url] = {
                    "name": channel.get("name") or "",
                    "group": self.group_overrides.apply(url, channel.get("group")),
                    "url": url,
                    "source": source.get("source") or "",
                    "headers": source.get("headers") or {},
                    "ok_count": 1, "fail_count": 0,
                    "last_status": "成功",
                    "last_at": last_at or updated_at,
                    "last_reason": "",
                    "first_seen": source.get("first_ok_at") or updated_at,
                }
                added += 1
        if added:
            self._save_all_records()
            self._rebuild_all_trees()
            self.log("info", f"已从历史结果回填 {added} 条数据记录（各计 1 次成功）")

    def _record_check(self, entry, ok: bool, reason: str = "",
                      filtered: bool = False) -> None:
        """登记/更新一条数据的验证情况；同一 URL 多次导入会归并计数."""
        url = entry.url
        if not url:
            return
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        rec = self.all_records.get(url)
        if rec is None:
            rec = {
                "name": entry.name or "",
                "group": self.group_overrides.apply(url, entry.group),
                "url": url, "source": entry.source or "",
                "headers": dict(entry.headers or {}),
                "ok_count": 0, "fail_count": 0,
                "last_status": "", "last_at": now, "last_reason": "",
                "first_seen": now,
            }
            self.all_records[url] = rec
        else:
            if entry.name:
                rec["name"] = entry.name
            if entry.group:
                rec["group"] = self.group_overrides.apply(url, entry.group)
            if entry.source:
                rec["source"] = entry.source
            if entry.headers and not rec.get("headers"):
                rec["headers"] = dict(entry.headers)
        if filtered:
            rec["last_status"] = "已过滤"
            rec["last_reason"] = reason
            rec["last_at"] = now
        elif ok:
            rec["ok_count"] = int(rec.get("ok_count") or 0) + 1
            rec["last_status"] = "成功"
            rec["last_reason"] = ""
            rec["last_at"] = now
        else:
            rec["fail_count"] = int(rec.get("fail_count") or 0) + 1
            rec["last_status"] = "失败"
            rec["last_reason"] = reason
            rec["last_at"] = now
        self._all_dirty += 1
        if self._all_dirty >= 100:
            self._save_all_records()

    def _all_values(self, rec: dict) -> tuple:
        return (
            rec.get("name") or "-",
            group_label(rec.get("group")),
            rec.get("url") or "-",
            str(rec.get("ok_count") or 0),
            str(rec.get("fail_count") or 0),
            rec.get("last_status") or "未验证",
            rec.get("last_at") or "-",
            rec.get("source") or "-",
        )

    # ---------- 屏蔽数据源 ----------
    @staticmethod
    def _is_blocked(rec: dict) -> bool:
        return bool(rec.get("blocked"))

    def _load_blocked_urls(self) -> set[str]:
        """启动时读取屏蔽地址集合：独立清单与登记簿取并集（供验证结果页提前过滤）."""
        urls: set[str] = set((self._blocked_list or {}).keys())
        path = self._all_state_path()
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                for rec in data.get("records") or []:
                    if rec.get("blocked") and rec.get("url"):
                        urls.add(rec["url"])
            except Exception:
                pass
        return urls

    def _blocked_snapshot(self, url: str) -> dict | None:
        """取登记簿里屏蔽时保存的验证结果快照，解除屏蔽时恢复到验证结果页."""
        rec = self.all_records.get(url) or {}
        snap = rec.get("blocked_snapshot")
        return dict(snap) if isinstance(snap, dict) else None

    def _find_verified(self, url: str) -> dict | None:
        return next((r for r in self.verified if r.get("url") == url), None)

    def _block_records(self, records: list[dict]) -> int:
        """屏蔽选中源：打标记 + 存验证结果快照 + 从验证结果页移除."""
        urls = [r.get("url") for r in records if r.get("url")]
        if not urls:
            return 0
        url_set = set(urls)
        restored = 0
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        for url in url_set:
            rec = self.all_records.get(url)
            if rec is None:
                # 验证结果页里可能存在登记簿尚未收录的地址，补建后再屏蔽，
                # 避免「点了屏蔽却没落盘、重启后消失」
                src = self._find_verified(url) or {}
                rec = {
                    "name": src.get("name") or "",
                    "group": self.group_overrides.apply(url, src.get("group") or ""),
                    "url": url,
                    "source": src.get("source") or "",
                    "headers": dict(src.get("headers") or {}),
                    "ok_count": 0, "fail_count": 0,
                    "last_status": "未验证", "last_at": "", "last_reason": "",
                    "first_seen": now,
                }
                self.all_records[url] = rec
            # 若该源在验证结果页，保存完整快照供解除屏蔽时恢复
            verified = self._find_verified(url)
            if verified is not None:
                rec["blocked_snapshot"] = dict(verified)
                restored += 1
            elif isinstance(rec.get("blocked_snapshot"), dict):
                pass  # 已屏蔽过，保留原快照
            else:
                # 失败页的源没有验证结果快照，用登记簿字段构造一份
                rec["blocked_snapshot"] = {
                    "name": rec.get("name") or "", "group": rec.get("group") or "",
                    "url": url, "source": rec.get("source") or "",
                    "headers": dict(rec.get("headers") or {}),
                    "first_ok_at": rec.get("first_seen") or "",
                    "last_ok_at": rec.get("last_at") or "",
                }
            rec["blocked"] = True
            rec["blocked_at"] = now
            self._blocked_urls.add(url)
        # 屏蔽源可能只在失败页（restored=0），两页都要按 URL 清理
        ok_before, bad_before = len(self.verified), len(self.failed)
        self.verified = [r for r in self.verified if r.get("url") not in url_set]
        self.failed = [r for r in self.failed if r.get("url") not in url_set]
        if len(self.verified) != ok_before or len(self.failed) != bad_before:
            self._rebuild_verified_tree()
        self._save_all_records()
        self._rebuild_all_trees()
        self._refresh_export_after_group_change()
        return len(url_set)

    def _unblock_records(self, records: list[dict]) -> int:
        """解除屏蔽：清标记，并把快照恢复到验证结果页（去重）."""
        urls = [r.get("url") for r in records if r.get("url")]
        if not urls:
            return 0
        restored: list[dict] = []
        for url in dict.fromkeys(urls):
            rec = self.all_records.get(url)
            if rec is None:
                continue
            rec.pop("blocked", None)
            rec.pop("blocked_at", None)
            self._blocked_urls.discard(url)
            snap = rec.pop("blocked_snapshot", None)
            if isinstance(snap, dict) and snap.get("url") == url:
                if not self._find_verified(url):
                    restored.append(self._normalize_verified(snap, from_disk=True))
        if restored:
            restored_urls = {r.get("url") for r in restored}
            self.failed = [r for r in self.failed if r.get("url") not in restored_urls]
            self.verified.extend(restored)
            self._rebuild_verified_tree()
        self._save_all_records()
        self._rebuild_all_trees()
        self._refresh_export_after_group_change()
        return len(urls)

    # ---------- 验证失败 → 验证成功（右键手动添加） ----------
    def _promote_failed_record(self, rec: dict) -> dict | None:
        """把一条失败记录转换为验证成功记录（补首次/最新成功时间）."""
        url = rec.get("url") or ""
        if not url or url in (getattr(self, "_blocked_urls", None) or set()):
            return None
        item = {
            "name": rec.get("name") or "",
            "group": self.group_overrides.apply(url, rec.get("group")),
            "url": url,
            "headers": dict(rec.get("headers") or {}),
            "delay_ms": rec.get("delay_ms") or 0,
            "speed_kbs": rec.get("speed_kbs") or 0,
            "resolution": rec.get("resolution") or "",
            "deep_ok": bool(rec.get("deep_ok")),
            "source": rec.get("source") or "",
        }
        return self._normalize_verified(item)

    def _mark_all_success(self, items: list[dict], now: str) -> int:
        """登记簿里把这些 URL 标记为验证成功；只改状态，不伪造验证次数."""
        changed = 0
        for item in items:
            url = item.get("url") or ""
            if not url:
                continue
            rec = self.all_records.get(url)
            if rec is None:
                self.all_records[url] = {
                    "name": item.get("name") or "",
                    "group": self.group_overrides.apply(url, item.get("group")),
                    "url": url, "source": item.get("source") or "",
                    "headers": dict(item.get("headers") or {}),
                    "ok_count": 0, "fail_count": 0,
                    "last_status": "成功", "last_at": now, "last_reason": "",
                    "last_ok_at": now, "first_ok_at": now, "first_seen": now,
                }
                changed += 1
                continue
            if self._is_blocked(rec) or rec.get("last_status") == "成功":
                continue
            rec["last_status"] = "成功"
            rec["last_reason"] = ""
            rec["last_at"] = now
            rec["last_ok_at"] = now
            if not rec.get("first_ok_at"):
                rec["first_ok_at"] = rec.get("first_seen") or now
            changed += 1
        return changed

    def _move_failed_urls_to_verified(self, urls: set[str]) -> int:
        """把验证结果页失败列表中同 URL 的记录移入成功列表."""
        targets = [r for r in self.failed if (r.get("url") or "") in urls]
        if not targets:
            return 0
        ids = {id(r) for r in targets}
        self.failed = [r for r in self.failed if id(r) not in ids]
        moved = 0
        for rec in targets:
            item = self._promote_failed_record(rec)
            if item is not None:
                self.verified.append(item)
                moved += 1
        return moved

    def _promote_failed_to_verified(self) -> None:
        """验证结果·失败页右键「添加到验证成功」：选中的源移到成功页."""
        if self._active_verify_index() != 1:
            return
        records = self._selected_verified_records()
        if not records:
            return
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        moved: list[dict] = []
        moved_ids: set[int] = set()
        for rec in records:
            item = self._promote_failed_record(rec)
            if item is not None:
                moved.append(item)
                moved_ids.add(id(rec))
        if not moved:
            return
        self.failed = [r for r in self.failed if id(r) not in moved_ids]
        self.verified.extend(moved)
        changed_all = self._mark_all_success(moved, now)
        self._rebuild_verified_tree()
        if changed_all:
            self._save_all_records()
            self._rebuild_all_trees()
            self._refresh_export_after_group_change()
        self.lbl_verify_hint.configure(
            text=f"已将 {len(moved)} 条源添加到验证成功", foreground=self.c["ok"])
        self.log("info", f"已将 {len(moved)} 条验证失败源添加到验证成功")

    def _promote_all_selected_to_success(self) -> None:
        """所有数据源管理·验证失败页右键「添加到验证成功」."""
        tree = self._active_all_tree()
        if tree is not getattr(self, "tree_all_bad", None):
            return
        records = self._selected_all_records()
        targets = [r for r in records
                   if (r.get("url") or "") and r.get("last_status") != "成功"
                   and not self._is_blocked(r)]
        if not targets:
            return
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        urls = {r.get("url") or "" for r in targets}
        changed = self._mark_all_success(targets, now)
        moved_verify = self._move_failed_urls_to_verified(urls)
        self._save_all_records()
        self._rebuild_all_trees()
        if moved_verify:
            self._rebuild_verified_tree()
        self._refresh_export_after_group_change()
        self.lbl_all_hint.configure(
            text=f"已将 {changed} 条源添加到验证成功", foreground=self.c["ok"])
        self.log("info", f"已从验证失败添加 {changed} 条源到验证成功")

    def _build_all_tab(self) -> None:
        outer = ttk.Frame(self.tab_all, padding=10)
        outer.pack(fill="both", expand=True)
        head = ttk.Frame(outer)
        head.pack(fill="x", pady=(0, 8))
        ttk.Label(head, text="所有数据源管理", style="Module.TLabel").pack(side="left")
        self.lbl_all_count = ttk.Label(head, text="0 条", foreground=self.c["ok"])
        self.lbl_all_count.pack(side="left", padx=10)
        ttk.Button(head, text="导出 ▾", style="Accent.TButton",
                   command=self._open_all_export).pack(side="right")
        ttk.Button(head, text="分组名称管理",
                   command=self._open_group_manager).pack(side="right", padx=(0, 8))

        # 搜索模块：与验证结果页一致
        search, search_body, self.lbl_all_search_state = self._module(
            outer, "搜索", "命中 0 / 0 条")
        search.pack(side="top", fill="x", pady=(0, 8))
        self.var_all_search = tk.StringVar()
        self.var_all_search.trace_add("write", self._on_all_search_changed)
        self.var_all_field = tk.StringVar(value="全部")
        ttk.Button(search_body, text="清空搜索",
                   command=self._clear_all_search).pack(side="right")
        ttk.Label(search_body, text="范围").pack(side="left", padx=(0, 6))
        field_box = ttk.Combobox(
            search_body, textvariable=self.var_all_field, width=9,
            values=("全部", "频道", "分组", "地址", "来源", "最新状态"),
            state="readonly",
        )
        field_box.pack(side="left")
        field_box.bind("<<ComboboxSelected>>", lambda *_: self._rebuild_all_trees())
        ttk.Label(search_body, text="关键词").pack(side="left", padx=(12, 8))
        all_entry = tk.Entry(
            search_body, textvariable=self.var_all_search,
            background=self.c["text_bg"], foreground=self.c["text_fg"],
            insertbackground=self.c["caret"],
            selectbackground=self.c["sel_bg"], selectforeground=self.c["sel_fg"],
            highlightthickness=1, highlightbackground=self.c["muted"],
            highlightcolor=self.c["sel_bg"], relief="flat", borderwidth=0,
            font=("Menlo", 12),
        )
        all_entry.pack(side="left", fill="x", expand=True, ipady=4, padx=(0, 12))
        self._bind_entry_menu(all_entry)
        all_entry.bind("<KeyRelease>", lambda *_: self._on_all_search_changed())

        # 列表上方操作按钮栏
        bar = ttk.Frame(outer)
        bar.pack(side="top", fill="x", pady=(0, 6))
        self.btn_all_select = ttk.Button(
            bar, text="全选", command=self._toggle_select_all_all)
        self.btn_all_select.pack(side="left")
        self.btn_all_play = ttk.Button(
            bar, text="播放", command=self._play_all, state="disabled")
        self.btn_all_play.pack(side="left", padx=(8, 0))
        ttk.Button(bar, text="复制",
                   command=self._copy_all_clipboard).pack(side="left", padx=(8, 0))
        ttk.Button(bar, text="重测",
                   command=self._retest_all).pack(side="left", padx=(8, 0))
        self.btn_all_block = ttk.Button(
            bar, text="屏蔽", command=self._block_selected_all)
        self.btn_all_block.pack(side="left", padx=(8, 0))
        self.lbl_all_selected = ttk.Label(bar, text="未选中", foreground=self.c["ok"])
        self.lbl_all_selected.pack(side="right")

        # 底部提示先按 side=bottom 占位，避免列表区把提示挤出可视范围
        footer = ttk.Frame(outer, padding=(0, 8, 0, 0))
        footer.pack(side="bottom", fill="x")
        self.lbl_all_hint = ttk.Label(
            footer, text="数据按 URL 归并；点击表头可正/倒序排序；「导出 ▾」按分组选择内容",
            foreground=self.c["ok"],
        )
        self.lbl_all_hint.pack(side="left")

        # 三个子页：验证成功 / 验证失败 / 屏蔽数据源
        self.all_sub = ttk.Notebook(outer)
        self.all_sub.pack(fill="both", expand=True)
        self.all_ok_tab = ttk.Frame(self.all_sub)
        self.all_bad_tab = ttk.Frame(self.all_sub)
        self.all_blocked_tab = ttk.Frame(self.all_sub)
        self.all_sub.add(self.all_ok_tab, text="  验证成功  ")
        self.all_sub.add(self.all_bad_tab, text="  验证失败  ")
        self.all_sub.add(self.all_blocked_tab, text="  屏蔽数据源  ")
        self._all_headings = {
            "sel": ("选", 44), "name": ("频道", 160), "group": ("分组", 120),
            "url": ("地址", 520), "ok_count": ("验证成功次数", 120),
            "fail_count": ("验证失败次数", 120), "status": ("最新状态", 95),
            "last_at": ("最近验证时间", 175), "source": ("来源", 210),
        }
        self.tree_all_ok = self._build_all_tree(self.all_ok_tab)
        self.tree_all_bad = self._build_all_tree(self.all_bad_tab)
        self.tree_all_blocked = self._build_all_tree(self.all_blocked_tab)
        # 切换子页时刷新按钮文案 / 可用状态（播放单选限制、全选文案）
        self.all_sub.bind(
            "<<NotebookTabChanged>>",
            lambda _e: self._on_all_sub_changed(),
        )
        self._rebuild_all_trees()

    def _build_all_tree(self, parent) -> ttk.Treeview:
        frame = ttk.Frame(parent, padding=(6, 6))
        frame.pack(fill="both", expand=True)
        inner = ttk.Frame(frame, width=980, height=400)
        inner.pack(fill="both", expand=True)
        inner.grid_propagate(False)
        inner.pack_propagate(False)
        columns = tuple(self._all_headings)
        tree = ttk.Treeview(inner, columns=columns, show="headings", height=15)
        for col, (title, width) in self._all_headings.items():
            anchor = "center" if col == "sel" else "w"
            tree.column(col, width=width, minwidth=width, anchor=anchor,
                        stretch=False)
            if col == "sel":
                tree.heading(col, text=title, command=self._toggle_select_all_all)
            else:
                tree.heading(col, text=title,
                             command=lambda c=col: self._sort_all(c))
        vsb = ttk.Scrollbar(inner, orient="vertical", command=tree.yview)
        hsb = self._h_scrollbar(inner, tree.xview)
        tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        inner.rowconfigure(0, weight=1)
        inner.columnconfigure(0, weight=1)
        tree.tag_configure("ok", foreground=self.c["ok"])
        tree.tag_configure("bad", foreground=self.c["warn"])
        tree.bind("<Button-1>", lambda e: self._on_all_click(e, tree), add="+")
        tree.bind("<<TreeviewSelect>>",
                  lambda _e: self._on_all_selection_changed(tree), add="+")
        tree.bind("<Button-2>", self._show_all_menu)
        tree.bind("<Button-3>", self._show_all_menu)
        tree.bind("<Double-1>", self._copy_all_url)
        self._bind_tree_tooltip(tree)
        return tree

    def _active_all_index(self) -> int:
        if not hasattr(self, "all_sub"):
            return 0
        try:
            return self.all_sub.index(self.all_sub.select())
        except (tk.TclError, ValueError):
            return 0

    def _active_all_tree(self) -> ttk.Treeview:
        idx = self._active_all_index()
        if idx == 1:
            return self.tree_all_bad
        if idx == 2:
            return self.tree_all_blocked
        return self.tree_all_ok

    def _on_all_sub_changed(self) -> None:
        """切换子页时同步按钮栏「屏蔽 / 删除」文案与选中状态."""
        if not hasattr(self, "btn_all_block"):
            return
        blocked = self._active_all_index() == 2
        self.btn_all_block.configure(
            text="删除" if blocked else "屏蔽",
            command=self._delete_all_rows if blocked else self._block_selected_all)
        self._on_all_selection_changed(self._active_all_tree())

    def _on_all_search_changed(self, *_args) -> None:
        if self._all_search_job:
            try:
                self.after_cancel(self._all_search_job)
            except (tk.TclError, ValueError):
                pass
        self._all_search_job = self.after(160, self._rebuild_all_trees)

    def _clear_all_search(self) -> None:
        self.var_all_search.set("")
        self._rebuild_all_trees()

    def _all_terms(self) -> list[str]:
        return (self.var_all_search.get() or "").strip().casefold().split()

    def _all_matches(self, rec: dict, terms: list[str]) -> bool:
        if not terms:
            return True
        keys = self.ALL_FIELD_KEYS.get(self.var_all_field.get()) or (
            "name", "group", "url", "source", "status"
        )
        values = []
        for key in keys:
            if key == "status":
                values.append(rec.get("last_status") or "未验证")
            elif key == "group":
                values.append(group_label(rec.get("group")))
            else:
                values.append(str(rec.get(key) or ""))
        haystack = " ".join(values).casefold()
        return all(term in haystack for term in terms)

    def _all_sort_value(self, rec: dict, col: str):
        if col == "ok_count":
            return int(rec.get("ok_count") or 0)
        if col == "fail_count":
            return int(rec.get("fail_count") or 0)
        if col == "status":
            # 表头键为 status，实际字段是 last_status
            return str(rec.get("last_status") or "未验证").casefold()
        if col == "last_at":
            return str(rec.get("last_at") or "")
        return str(rec.get(col) or "").casefold()

    def _sort_all(self, col: str) -> None:
        if self.all_sort_col == col:
            self.all_sort_reverse = not self.all_sort_reverse
        else:
            self.all_sort_col = col
            self.all_sort_reverse = False
        self._rebuild_all_trees()

    def _fill_all_tree(self, tree: ttk.Treeview, rows: dict,
                       records: list[dict]) -> None:
        selected_urls = {rows[i].get("url") for i in tree.selection()
                         if i in rows}
        tree.delete(*tree.get_children())
        rows.clear()
        for rec in records:
            tag = "ok" if rec.get("last_status") == "成功" else "bad"
            iid = tree.insert("", "end",
                              values=("☐",) + self._all_values(rec), tags=(tag,))
            rows[iid] = rec
            if rec.get("url") in selected_urls:
                tree.selection_add(iid)
        self._sync_all_check(tree)

    def _rebuild_all_trees(self) -> None:
        """按搜索词与排序重建三个子页；屏蔽源只出现在「屏蔽数据源」页."""
        if self._all_search_job:
            try:
                self.after_cancel(self._all_search_job)
            except (tk.TclError, ValueError):
                pass
        self._all_search_job = None
        terms = self._all_terms()
        ok_recs: list[dict] = []
        bad_recs: list[dict] = []
        blocked_recs: list[dict] = []
        for rec in self.all_records.values():
            if not self._all_matches(rec, terms):
                continue
            if self._is_blocked(rec):
                blocked_recs.append(rec)
            elif rec.get("last_status") == "成功":
                ok_recs.append(rec)
            else:
                bad_recs.append(rec)
        for recs in (ok_recs, bad_recs, blocked_recs):
            if self.all_sort_col:
                try:
                    recs.sort(key=lambda r: self._all_sort_value(r, self.all_sort_col),
                              reverse=self.all_sort_reverse)
                except (TypeError, ValueError):
                    pass
        self._fill_all_tree(self.tree_all_ok, self.all_rows, ok_recs)
        self._fill_all_tree(self.tree_all_bad, self.all_rows_bad, bad_recs)
        if hasattr(self, "tree_all_blocked"):
            self._fill_all_tree(self.tree_all_blocked, self.all_rows_blocked,
                                blocked_recs)
        for tree in (self.tree_all_ok, self.tree_all_bad,
                     getattr(self, "tree_all_blocked", self.tree_all_ok)):
            for col, (title, _width) in self._all_headings.items():
                arrow = ""
                if col == self.all_sort_col:
                    arrow = " ▼" if self.all_sort_reverse else " ▲"
                tree.heading(col, text=title + arrow)
        self.all_sub.tab(0, text=f"  验证成功（{len(ok_recs)}）  ")
        self.all_sub.tab(1, text=f"  验证失败（{len(bad_recs)}）  ")
        self.all_sub.tab(2, text=f"  屏蔽数据源（{len(blocked_recs)}）  ")
        total = len(self.all_records)
        visible = len(ok_recs) + len(bad_recs) + len(blocked_recs)
        label = f"{visible} 条" if visible == total else f"{visible} / {total} 条"
        self.lbl_all_count.configure(text=label, foreground=self.c["ok"])
        self.lbl_all_search_state.configure(
            text=f"命中 {visible} / {total} 条", foreground=self.c["ok"])

    # ---------- 所有数据源管理 · 导出 ----------
    EXPORT_FORMATS = {
        "TXT 文本": "txt",
        "M3U 播放列表": "m3u",
        "M3U8 播放列表": "m3u8",
        "JSON 数据": "json",
    }
    EXPORT_EXT = {
        "txt": ".txt", "m3u": ".m3u", "m3u8": ".m3u8", "json": ".json",
    }

    def _export_candidates(self) -> list[dict]:
        """导出基础范围：仅验证成功 + 当前搜索结果 + 列表勾选行优先."""
        recs = [r for r in self.all_records.values()
                if r.get("last_status") == "成功" and not self._is_blocked(r)]
        terms = self._all_terms()
        if terms:
            recs = [r for r in recs if self._all_matches(r, terms)]
        picked: set[str] = set()
        for tree, rows in ((self.tree_all_ok, self.all_rows),
                           (self.tree_all_bad, self.all_rows_bad)):
            for iid in tree.selection():
                rec = rows.get(iid)
                if rec and rec.get("url"):
                    picked.add(rec["url"])
        if picked:
            recs = [r for r in recs if r.get("url") in picked]
        return recs

    @staticmethod
    def _export_group_of(rec: dict) -> str:
        """分组键：清洗掉图标 / 符号后的名字，空分组统一为「未分组」."""
        return group_label(rec.get("group"))

    def _open_all_export(self) -> None:
        exp = getattr(self, "exp", None)
        if exp and exp["win"].winfo_exists():
            exp["win"].lift()
            return
        base = self._export_candidates()
        if not base:
            hint = ("当前范围内没有可导出的源（仅导出验证成功的数据，"
                    "并受搜索结果与勾选行限制）")
            self.lbl_all_hint.configure(text=hint, foreground=self.c["warn"])
            self.log("warn", f"导出取消：{hint}")
            return

        win = self._light_toplevel(self)
        win.title("导出所有数据源")
        win.transient(self)
        win.minsize(700, 520)
        w, h = 780, 600
        x = max(0, self.winfo_rootx() + (self.winfo_width() - w) // 2)
        y = max(0, self.winfo_rooty() + (self.winfo_height() - h) // 2)
        win.geometry(f"{w}x{h}+{x}+{y}")
        self.exp = {
            "win": win, "base": base, "by_group": {}, "group_order": [],
            "group_labels": {}, "groups": {}, "visible": [],
            "search": tk.StringVar(), "search_job": None,
            "tree": None, "sort_col": "count", "sort_rev": True,
            "fmt": tk.StringVar(value=getattr(self, "_export_fmt_last", "TXT 文本")),
        }
        win.protocol("WM_DELETE_WINDOW", self._close_all_export)

        top = ttk.Frame(win, padding=(12, 10, 12, 6))
        top.pack(fill="x")
        ttk.Label(top, text="导出所有数据源 · 按分组选择内容",
                  style="Module.TLabel").pack(side="left")
        self.exp["top_state"] = ttk.Label(top, text="", foreground=self.c["ok"])
        self.exp["top_state"].pack(side="right")
        ttk.Label(
            win,
            text="导出范围：验证成功的源 → 当前搜索结果 → 列表中勾选的行（有勾选时）→ 下方分组选择",
            foreground=self.c["muted"], wraplength=750, justify="left",
        ).pack(fill="x", padx=12, pady=(0, 6))

        mid = ttk.Frame(win, padding=(12, 0))
        mid.pack(fill="both", expand=True)
        self._export_group_panel(mid)

        bottom = ttk.Frame(win, padding=(12, 10))
        bottom.pack(fill="x")
        ttk.Label(bottom, text="格式").pack(side="left")
        fmt_box = ttk.Combobox(
            bottom, textvariable=self.exp["fmt"], width=16, state="readonly",
            values=tuple(self.EXPORT_FORMATS),
        )
        fmt_box.pack(side="left", padx=(6, 16))
        self.exp["count"] = ttk.Label(bottom, text="", foreground=self.c["ok"])
        self.exp["count"].pack(side="left")
        ttk.Button(bottom, text="导出…", style="Accent.TButton",
                   command=self._do_all_export).pack(side="right")
        ttk.Button(bottom, text="取消",
                   command=self._close_all_export).pack(side="right", padx=(0, 8))

        self._export_build_index()
        self._refresh_export_groups()
        win.lift()

    EXPORT_GROUP_COLUMNS = {
        "sel": ("选", 44),
        "group": ("分组名", 420),
        "count": ("有效源", 130),
    }

    def _export_group_panel(self, parent) -> None:
        """分组列表：分组名 / 有效源两列，点击表头可正序倒序排列."""
        frame = ttk.Labelframe(
            parent, text="分组（不选 = 全部分组；点击表头可正 / 倒序排列）",
            padding=6)
        frame.pack(fill="both", expand=True)
        head = ttk.Frame(frame)
        head.pack(fill="x", pady=(0, 6))
        ttk.Label(head, text="搜索分组").pack(side="left")
        search_entry = tk.Entry(
            head, textvariable=self.exp["search"], width=20,
            background=self.c["text_bg"], foreground=self.c["text_fg"],
            insertbackground=self.c["caret"],
            selectbackground=self.c["sel_bg"], selectforeground=self.c["sel_fg"],
            highlightthickness=1, highlightbackground=self.c["muted"],
            highlightcolor=self.c["sel_bg"], relief="flat", borderwidth=0,
            font=("Menlo", 12),
        )
        search_entry.pack(side="left", padx=(6, 12), ipady=3)
        self._bind_entry_menu(search_entry)
        self.exp["search"].trace_add("write", self._on_export_search_changed)
        ttk.Button(head, text="全选",
                   command=lambda: self._set_all_export_picks(True)).pack(side="left")
        ttk.Button(head, text="清空",
                   command=lambda: self._set_all_export_picks(False)).pack(
                       side="left", padx=(8, 0))
        self.exp["group_state"] = ttk.Label(head, text="", foreground=self.c["ok"])
        self.exp["group_state"].pack(side="right")

        body = ttk.Frame(frame)
        body.pack(fill="both", expand=True)
        tree = ttk.Treeview(
            body, columns=tuple(self.EXPORT_GROUP_COLUMNS),
            show="headings", height=15)
        for col, (title, width) in self.EXPORT_GROUP_COLUMNS.items():
            anchor = "center" if col == "sel" else "w"
            tree.column(col, width=width, minwidth=width, anchor=anchor,
                        stretch=(col == "group"))
            if col == "sel":
                tree.heading(col, text=title,
                             command=self._toggle_all_export_picks)
            else:
                tree.heading(col, text=title,
                             command=lambda c=col: self._sort_export_groups(c))
        vsb = ttk.Scrollbar(body, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        tree.bind("<Button-1>", self._on_export_row_click, add="+")
        self.exp["tree"] = tree
        self._export_update_headings()

    def _export_update_headings(self) -> None:
        """在当前排序列的表头显示 ▲ 正序 / ▼ 倒序."""
        exp = getattr(self, "exp", None)
        if not exp or exp["tree"] is None:
            return
        tree = exp["tree"]
        for col, (title, _w) in self.EXPORT_GROUP_COLUMNS.items():
            arrow = ""
            if col == exp["sort_col"]:
                arrow = " ▼" if exp["sort_rev"] else " ▲"
            tree.heading(col, text=title + arrow)

    def _export_sorted_groups(self, groups: list[str]) -> list[str]:
        """按当前表头排序键排列分组；条数为数值排序，分组名按文本排序."""
        exp = self.exp
        by = exp["by_group"]
        ordered = sorted(groups, key=lambda g: g.casefold())
        if exp["sort_col"] == "count":
            return sorted(ordered, key=lambda g: len(by.get(g, ())),
                          reverse=exp["sort_rev"])
        return ordered[::-1] if exp["sort_rev"] else ordered

    def _sort_export_groups(self, col: str) -> None:
        exp = getattr(self, "exp", None)
        if not exp or exp["tree"] is None or col not in ("group", "count"):
            return
        if exp["sort_col"] == col:
            exp["sort_rev"] = not exp["sort_rev"]
        else:
            exp["sort_col"] = col
            # 条数首次点击倒序（多 → 少），分组名首次点击正序
            exp["sort_rev"] = (col == "count")
        self._export_update_headings()
        self._refresh_export_groups()

    def _on_export_row_click(self, event) -> str | None:
        """点击任意单元格 = 勾选 / 取消该分组."""
        exp = getattr(self, "exp", None)
        if not exp or exp["tree"] is None:
            return None
        tree = exp["tree"]
        # identify_row 在表头区域返回空，天然避开排序表头
        iid = tree.identify_row(event.y)
        if not iid:
            return None
        group = tree.set(iid, "group")
        var = exp["groups"].get(group)
        if var is not None:
            var.set(not var.get())
            self._sync_export_checks()
            self._on_export_groups_changed()
        return "break"

    def _sync_export_checks(self) -> None:
        exp = self.exp
        tree = exp["tree"]
        if tree is None:
            return
        for iid in tree.get_children():
            group = tree.set(iid, "group")
            mark = "☑" if exp["groups"].get(group) and exp["groups"][group].get() else "☐"
            if tree.set(iid, "sel") != mark:
                tree.set(iid, "sel", mark)

    def _toggle_all_export_picks(self) -> None:
        visible = self.exp["visible"]
        picked = sum(1 for g in visible
                     if self.exp["groups"].get(g)
                     and self.exp["groups"][g].get())
        self._set_all_export_picks(picked < len(visible))

    def _export_build_index(self) -> None:
        """一次性建立 分组 → 记录 索引，勾选时不再遍历全量数据."""
        exp = self.exp
        by: dict[str, list[dict]] = {}
        for rec in exp["base"]:
            by.setdefault(self._export_group_of(rec), []).append(rec)
        exp["by_group"] = by
        exp["group_order"] = sorted(
            by, key=lambda g: (-len(by[g]), g.casefold()))
        exp["group_labels"] = {g: f"{g}   ({len(rs)} 条)" for g, rs in by.items()}
        # 全部预先建好勾选变量：搜索过滤隐藏的分组也能保留勾选状态
        for group in by:
            exp["groups"].setdefault(group, tk.BooleanVar(value=False))
        exp["top_state"].configure(
            text=f"可选 {len(exp['base'])} 条 · {len(by)} 个分组",
            foreground=self.c["ok"])

    def _on_export_search_changed(self, *_args) -> None:
        exp = getattr(self, "exp", None)
        if not exp:
            return
        if exp["search_job"]:
            try:
                self.after_cancel(exp["search_job"])
            except (tk.TclError, ValueError):
                pass
        exp["search_job"] = self.after(160, self._refresh_export_groups)

    def _refresh_export_groups(self) -> None:
        """按搜索词与当前表头排序重建两列分组列表；勾选状态保留."""
        exp = getattr(self, "exp", None)
        if not exp or not exp["win"].winfo_exists():
            return
        exp["search_job"] = None
        term = (exp["search"].get() or "").strip().casefold()
        visible = [g for g in exp["group_order"]
                   if not term or term in g.casefold()]
        ordered = self._export_sorted_groups(visible)
        exp["visible"] = ordered
        tree = exp["tree"]
        tree.delete(*tree.get_children())
        for group in ordered:
            tree.insert("", "end", values=(
                "☐", group, f"{len(exp['by_group'][group])} 条"))
        self._sync_export_checks()
        self._on_export_groups_changed()

    def _on_export_groups_changed(self) -> None:
        exp = self.exp
        self._sync_export_checks()
        total = len(exp["groups"])
        picked = sum(1 for v in exp["groups"].values() if v.get())
        text = (f"已选 {picked} / {total} 个分组"
                if picked else f"全部 {total} 个分组")
        if len(exp["visible"]) != total:
            text += f"（当前显示 {len(exp['visible'])} 个）"
        exp["group_state"].configure(text=text, foreground=self.c["ok"])
        self._export_update_count()

    def _set_all_export_picks(self, value: bool) -> None:
        """全选 / 清空只作用于当前搜索过滤出来的分组."""
        for group in self.exp["visible"]:
            var = self.exp["groups"].get(group)
            if var is not None:
                var.set(value)
        self._on_export_groups_changed()

    def _export_selected_records(self) -> list[dict]:
        """基础范围 + 分组选择（未勾选 = 全部）；用索引合并，不遍历全量."""
        exp = getattr(self, "exp", None)
        if not exp or not exp["win"].winfo_exists():
            return []
        groups = {k for k, v in exp["groups"].items() if v.get()}
        # 未勾选 = 全部分组；导出顺序始终跟随当前列表排序
        selected = groups or set(exp["by_group"])
        out: list[dict] = []
        for group in self._export_sorted_groups(list(exp["by_group"])):
            if group in selected:
                out.extend(exp["by_group"].get(group, ()))
        return out

    def _export_update_count(self) -> None:
        n = len(self._export_selected_records())
        self.exp["count"].configure(
            text=f"将导出 {n} 条可用源",
            foreground=self.c["ok"] if n else self.c["warn"])

    def _render_all_export(self, records: list[dict], fmt: str) -> str:
        """四格式复用同一排序与渲染，顺序完全一致."""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        views = []
        for r in records:
            name = (r.get("name") or "未命名频道").strip() or "未命名频道"
            group = group_label(self.group_overrides.apply(
                r.get("url") or "", r.get("group")))
            entry = SimpleNamespace(
                name=name, url=r.get("url") or "", group=group, logo="",
                headers=r.get("headers") or {}, key=f"{group}\x1f{name}",
                source=r.get("source") or "", _record=r,
            )
            views.append(SimpleNamespace(
                entry=entry, ok=True,
                deep_ok=bool(r.get("deep_ok")),
                speed_kbs=float(r.get("speed_kbs") or 0),
                delay_ms=float(r.get("delay_ms") or 0),
            ))
        channels = sort_channels(
            build_channels(views, {"min_speed_kbs": 0, "max_per_channel": 0}),
            self.config_obj.settings,
        )
        if fmt == "json":
            entries = []
            for channel in channels:
                for source in channel["sources"]:
                    r = source.entry._record
                    entries.append({
                        "name": channel["name"],
                        "group": channel["group"],
                        "url": r.get("url") or "",
                        "source": r.get("source") or "",
                        "headers": r.get("headers") or {},
                        "ok_count": int(r.get("ok_count") or 0),
                        "fail_count": int(r.get("fail_count") or 0),
                        "last_status": r.get("last_status") or "",
                        "last_at": r.get("last_at") or "",
                        "first_ok_at": r.get("first_ok_at") or r.get("first_seen") or "",
                        "last_ok_at": r.get("last_ok_at") or r.get("last_at") or "",
                    })
            payload = {
                "updated_at": now,
                "total": len(entries),
                "entries": entries,
            }
            return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        if fmt in ("m3u", "m3u8"):
            return render_m3u(channels)
        return render_txt(channels, now)

    def _do_all_export(self) -> None:
        records = self._export_selected_records()
        if not records:
            messagebox.showwarning(
                "无内容可导出", "当前分组选择下没有可导出的源。",
                parent=self.exp["win"])
            return
        fmt_label = self.exp["fmt"].get()
        fmt = self.EXPORT_FORMATS.get(fmt_label, "txt")
        self._export_fmt_last = fmt_label
        ext = self.EXPORT_EXT[fmt]
        default = f"iptv-all-{datetime.now():%Y%m%d-%H%M%S}{ext}"
        path = filedialog.asksaveasfilename(
            parent=self.exp["win"],
            title=f"导出为 {fmt_label}",
            defaultextension=ext,
            initialfile=default,
            initialdir=str(self.config_obj.output_dir),
            filetypes=[(fmt_label, f"*{ext}")],
        )
        if not path:
            return
        try:
            Path(path).write_text(
                self._render_all_export(records, fmt), encoding="utf-8")
        except OSError as exc:
            messagebox.showerror("导出失败", str(exc), parent=self.exp["win"])
            return
        message = f"已导出 {len(records)} 条验证成功的源（{fmt_label}）：{path}"
        self.lbl_all_hint.configure(text=message, foreground=self.c["ok"])
        self.log("info", message)
        self._close_all_export()

    def _close_all_export(self) -> None:
        exp = getattr(self, "exp", None)
        if exp:
            if exp["search_job"]:
                try:
                    self.after_cancel(exp["search_job"])
                except (tk.TclError, ValueError):
                    pass
            if exp["win"].winfo_exists():
                exp["win"].destroy()
        self.exp = None

    def _on_all_click(self, event, tree) -> str | None:
        """点击行首「选」列 = 勾选/取消该行."""
        if tree.identify_region(event.x, event.y) != "cell":
            return None
        if tree.identify_column(event.x) != "#1":
            return None
        row = tree.identify_row(event.y)
        if not row:
            return None
        if row in tree.selection():
            tree.selection_remove(row)
        else:
            tree.selection_add(row)
        return "break"

    def _sync_all_check(self, tree: ttk.Treeview) -> None:
        selected = set(tree.selection())
        for iid in tree.get_children():
            mark = "☑" if iid in selected else "☐"
            if tree.set(iid, "sel") != mark:
                tree.set(iid, "sel", mark)

    def _on_all_selection_changed(self, tree: ttk.Treeview) -> None:
        self._sync_all_check(tree)
        selected = tree.selection()
        if getattr(self, "btn_all_play", None):
            self.btn_all_play.configure(
                state="normal" if len(selected) == 1 else "disabled")
        if getattr(self, "lbl_all_selected", None):
            self.lbl_all_selected.configure(
                text=f"已选 {len(selected)} 条" if selected else "未选中")
        if getattr(self, "btn_all_select", None):
            rows = tree.get_children()
            self.btn_all_select.configure(
                text="取消全选" if rows and len(selected) >= len(rows) else "全选")

    def _toggle_select_all_all(self) -> None:
        tree = self._active_all_tree()
        rows = tree.get_children()
        if not rows:
            return
        if len(tree.selection()) >= len(rows):
            tree.selection_remove(tree.selection())
        else:
            tree.selection_set(rows)

    def _selected_all_records(self) -> list[dict]:
        tree = self._active_all_tree()
        if tree is self.tree_all_ok:
            rows = self.all_rows
        elif tree is getattr(self, "tree_all_blocked", None):
            rows = self.all_rows_blocked
        else:
            rows = self.all_rows_bad
        return [rows[i] for i in tree.selection() if i in rows]

    def _copy_all_url(self, event) -> None:
        tree = self._active_all_tree()
        row = tree.identify_row(event.y)
        if not row:
            return
        values = tree.item(row, "values")
        if len(values) > 2:
            self.clipboard_clear()
            self.clipboard_append(values[2])
            self.log("info", f"已复制地址：{values[2]}")

    def _copy_all_clipboard(self) -> None:
        records = self._selected_all_records()
        urls = [r.get("url") or "" for r in records if r.get("url")]
        if not urls:
            return
        self.clipboard_clear()
        self.clipboard_append("\n".join(urls))
        self.log("info", f"已复制 {len(urls)} 条地址")

    def _play_all(self) -> None:
        records = self._selected_all_records()
        if not records:
            return
        if len(records) > 1:
            self.log("warn", "播放一次只支持一条源；多条源请用「复制」或「重测」")
            return
        url = records[0].get("url") or ""
        if not url:
            return
        try:
            subprocess.Popen(["open", url])
            self.log("info", f"已调用系统默认播放器打开：{records[0].get('name') or url}")
        except Exception as exc:
            self.log("warn", f"播放失败：{exc}")

    def _block_selected_all(self) -> None:
        """把选中的成功 / 失败源屏蔽，移入「屏蔽数据源」子页."""
        records = self._selected_all_records()
        if not records:
            return
        if not messagebox.askyesno(
                "确认屏蔽",
                f"确定屏蔽选中的 {len(records)} 条源吗？\n"
                "屏蔽后不再参与导出、验证结果页也不显示，可在「屏蔽数据源」页解除屏蔽或删除。"):
            return
        count = self._block_records(records)
        self.lbl_all_hint.configure(
            text=f"已屏蔽 {count} 条源，可在「屏蔽数据源」页解除屏蔽或删除",
            foreground=self.c["ok"])
        self.log("info", f"已屏蔽 {count} 条源")

    def _unblock_selected_all(self) -> None:
        """解除屏蔽，恢复到验证成功 / 失败页；有快照的回到验证结果页."""
        records = self._selected_all_records()
        if not records:
            return
        if not messagebox.askyesno(
                "确认解除屏蔽",
                f"确定解除屏蔽选中的 {len(records)} 条源吗？\n"
                "解除后重新参与导出，并回到验证结果页。"):
            return
        count = self._unblock_records(records)
        self.lbl_all_hint.configure(text=f"已解除屏蔽 {count} 条源",
                                    foreground=self.c["ok"])
        self.log("info", f"已解除屏蔽 {count} 条源")

    def _delete_all_rows(self) -> None:
        records = self._selected_all_records()
        if not records:
            return
        if not messagebox.askyesno(
                "确认删除",
                f"确定从所有数据中删除选中的 {len(records)} 条吗？\n"
                "（删除后，下次运行如果重新导入会再次出现）"):
            return
        urls = {r.get("url") for r in records}
        for url in urls:
            self.all_records.pop(url or "", None)
            self._blocked_urls.discard(url or "")
            self._blocked_list.pop(url or "", None)
        self.verified = [r for r in self.verified if r.get("url") not in urls]
        self.failed = [r for r in self.failed if r.get("url") not in urls]
        self._rebuild_verified_tree()
        self._rebuild_all_trees()
        self._save_all_records()
        self._refresh_export_after_group_change()
        self.log("info", f"已删除 {len(records)} 条数据记录")

    # ---------- 重测日志弹窗（所有数据源管理） ----------
    @staticmethod
    def _url_host(url: str) -> str:
        try:
            return urlparse(url).hostname or ""
        except ValueError:
            return ""

    def _retest_log_alive(self) -> dict | None:
        state = getattr(self, "retest_log", None)
        if not state:
            return None
        try:
            if state["win"].winfo_exists():
                return state
        except tk.TclError:
            pass
        self.retest_log = None
        return None

    def _open_retest_log(self, total: int) -> dict:
        """打开（或复用）重测日志弹窗：实时显示每条重测结果."""
        state = self._retest_log_alive()
        if state:
            state["text"].configure(state="normal")
            state["text"].delete("1.0", "end")
            state["text"].configure(state="disabled")
            state["total"] = total
            state["lbl"].configure(
                text=f"正在重测 0/{total} 条…", foreground=self.c["ok"])
            state["win"].lift()
            state["win"].focus_set()
            return state

        win = self._light_toplevel(self)
        win.title("重测日志")
        win.transient(self)
        win.minsize(620, 340)
        w, h = 800, 480
        x = max(0, self.winfo_rootx() + (self.winfo_width() - w) // 2)
        y = max(0, self.winfo_rooty() + (self.winfo_height() - h) // 2)
        win.geometry(f"{w}x{h}+{x}+{y}")

        head = ttk.Frame(win, padding=(14, 12, 14, 4))
        head.pack(fill="x")
        ttk.Label(head, text="重测日志", style="Module.TLabel").pack(side="left")
        lbl = ttk.Label(head, text=f"正在重测 0/{total} 条…",
                        foreground=self.c["ok"])
        lbl.pack(side="right")

        body = ttk.Frame(win, padding=(14, 4, 14, 8))
        text = tk.Text(body, **self._text_kwargs(
            wrap="word", font=("Menlo", 11), state="disabled", height=10))
        vsb = ttk.Scrollbar(body, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
        text.tag_configure("ok", foreground=self.c["ok"])
        text.tag_configure("warn", foreground=self.c["warn"])
        text.tag_configure("muted", foreground=self.c["muted"])
        text.tag_configure("info", foreground=self.c["text_fg"])

        foot = ttk.Frame(win, padding=(14, 0, 14, 12))
        ttk.Button(foot, text="复制日志", command=self._copy_retest_log).pack(side="left")
        ttk.Button(foot, text="关闭", command=self._close_retest_log).pack(side="right")
        ttk.Label(foot, text="重测进行中可实时查看，关闭弹框不影响后台重测",
                  foreground=self.c["muted"]).pack(side="left", padx=(10, 0))
        # 底部按钮先占位，窗口缩小或日志行数较多时不会被日志区挤出
        foot.pack(side="bottom", fill="x")
        body.pack(fill="both", expand=True)

        state = {"win": win, "text": text, "lbl": lbl, "total": total}
        self.retest_log = state
        win.protocol("WM_DELETE_WINDOW", self._close_retest_log)
        return state

    def _append_retest_log(self, line: str, level: str = "info") -> None:
        state = self._retest_log_alive()
        if not state:
            return
        widget = state["text"]
        tag = level if level in ("ok", "warn", "muted", "info") else "info"
        widget.configure(state="normal")
        widget.insert("end", line + "\n", tag)
        # 只保留最近 2000 行，长时间批量重测不占用过多内存
        line_count = int(widget.index("end-1c").split(".")[0])
        if line_count > 2000:
            widget.delete("1.0", f"{line_count - 2000}.0")
        widget.configure(state="disabled")
        widget.see("end")

    def _update_retest_log_header(self, done: int, total: int,
                                  ok: int, fail: int) -> None:
        state = self._retest_log_alive()
        if not state:
            return
        state["lbl"].configure(
            text=f"正在重测 {done}/{total} 条 · 可用 {ok} · 不可用 {fail}",
            foreground=self.c["ok"])

    def _finish_retest_log(self, stats: dict) -> None:
        state = self._retest_log_alive()
        if not state:
            return
        total = int(stats.get("total") or state.get("total") or 0)
        ok = int(stats.get("ok") or 0)
        fail = int(stats.get("fail") or 0)
        errors = int(stats.get("errors") or 0)
        elapsed = float(stats.get("elapsed") or 0)
        parts = [f"重测完成：共 {total} 条", f"可用 {ok}", f"不可用 {fail}"]
        if errors:
            parts.append(f"出错 {errors}")
        parts.append(f"耗时 {elapsed:.1f} 秒")
        summary = " · ".join(parts)
        state["lbl"].configure(text=summary, foreground=self.c["ok"])
        self._append_retest_log("—— " + "，".join(parts) + " ——", "muted")

    def _copy_retest_log(self) -> None:
        state = self._retest_log_alive()
        if not state:
            return
        content = state["text"].get("1.0", "end").strip()
        if not content:
            return
        self.clipboard_clear()
        self.clipboard_append(content)
        self.log("info", "已复制重测日志到剪贴板")

    def _close_retest_log(self) -> None:
        state = getattr(self, "retest_log", None)
        if state:
            try:
                if state["win"].winfo_exists():
                    state["win"].destroy()
            except tk.TclError:
                pass
        self.retest_log = None

    def _retest_all(self) -> None:
        records = self._selected_all_records()
        if not records:
            return
        if self._retest_running:
            messagebox.showwarning(
                "重测进行中", "上一条重测任务还在进行，请等待完成后再试。", parent=self)
            return
        self._retest_running = True
        total = len(records)
        settings = self.config_obj.settings
        ffprobe_bin = (self.config_obj.ffprobe_bin()
                       if settings.get("ffprobe_enabled") else "")
        self._open_retest_log(total)
        started = time.perf_counter()
        self._append_retest_log(
            f"[{time.strftime('%H:%M:%S')}] 开始重测 {total} 条数据源"
            + ("（含 ffprobe 深度校验）" if ffprobe_bin else "（未启用深度校验）"),
            "muted")
        self.log("info", f"开始重测 {total} 条数据源…")

        def worker():
            ok = fail = errors = 0
            for index, rec in enumerate(records, 1):
                entry = Entry(
                    name=rec.get("name") or "", url=rec.get("url") or "",
                    group=self.group_overrides.apply(
                        rec.get("url") or "", rec.get("group")),
                    source=rec.get("source") or "retest",
                    headers=rec.get("headers") or {},
                )
                host = self._url_host(entry.url)
                name = (rec.get("name") or "").strip() or host or "未命名"
                self.queue.put(("retest_stage",
                                f"正在检测 {index}/{total}：{name}"
                                f"（可用 {ok} · 不可用 {fail}）"))
                stamp = time.strftime("%H:%M:%S")
                try:
                    result = check_entry(entry, settings, ffprobe_bin)
                except Exception as exc:
                    errors += 1
                    self.queue.put((
                        "retest_log",
                        f"[{stamp}] {index}/{total}  出错    {name}    {exc}    {host}",
                        "warn", index, total, ok, fail + errors))
                    continue
                # 成功/失败次数与最新状态在主线程里统一登记
                self.queue.put(("all_result", result))
                if result.ok:
                    ok += 1
                    metrics = [f"延迟 {result.delay_ms:.0f} ms",
                               f"速率 {result.speed_kbs:.1f} KB/s"]
                    if result.resolution:
                        metrics.append(result.resolution)
                    if result.deep_ok:
                        metrics.append("深度校验通过")
                    tail = f"    {host}" if host else ""
                    self.queue.put((
                        "retest_log",
                        f"[{stamp}] {index}/{total}  可用    {name}"
                        f"    {' · '.join(metrics)}{tail}",
                        "ok", index, total, ok, fail))
                else:
                    fail += 1
                    reason = (result.note or result.reason or "不可用").replace("\n", " ")
                    tail = f"    {host}" if host else ""
                    self.queue.put((
                        "retest_log",
                        f"[{stamp}] {index}/{total}  不可用  {name}    {reason}{tail}",
                        "warn", index, total, ok, fail))
            self.queue.put(("all_done", {
                "total": total, "ok": ok, "fail": fail, "errors": errors,
                "elapsed": time.perf_counter() - started,
            }))

        threading.Thread(target=worker, daemon=True).start()

    def _show_all_menu(self, event) -> None:
        # 右键事件可能来自未选中的子页；先切到实际被点击的子页，
        # 避免菜单与「屏蔽 / 删除 / 解除屏蔽」命令作用到错误的表格上。
        widget = getattr(event, "widget", None)
        if widget is getattr(self, "tree_all_ok", None):
            self.all_sub.select(self.all_ok_tab)
        elif widget is getattr(self, "tree_all_bad", None):
            self.all_sub.select(self.all_bad_tab)
        elif widget is getattr(self, "tree_all_blocked", None):
            self.all_sub.select(self.all_blocked_tab)
        tree = self._active_all_tree()
        row = tree.identify_row(event.y)
        if row and row not in tree.selection():
            tree.selection_set(row)
        if not tree.selection():
            return
        menu = tk.Menu(
            self, tearoff=0,
            background=self.c["panel"], foreground=self.c["text_fg"],
            activebackground=self.c["sel_bg"], activeforeground=self.c["sel_fg"],
            relief="flat", borderwidth=1, font=("Helvetica", 13),
        )
        menu.add_command(label="播放", command=self._play_all)
        menu.add_command(label="复制", command=self._copy_all_clipboard)
        menu.add_command(label="重测", command=self._retest_all)
        if tree is self.tree_all_ok:
            menu.add_command(label="更改分组…", command=self._open_change_group)
        elif tree is getattr(self, "tree_all_bad", None):
            menu.add_command(label="添加到验证成功",
                             command=self._promote_all_selected_to_success)
        menu.add_separator()
        if tree is getattr(self, "tree_all_blocked", None):
            # 屏蔽页：这里是真正删除，并额外提供解除屏蔽
            menu.add_command(label="解除屏蔽", command=self._unblock_selected_all)
            menu.add_command(label="删除", command=self._delete_all_rows)
        else:
            # 成功 / 失败页：删除改为屏蔽，源移入「屏蔽数据源」子页
            menu.add_command(label="屏蔽", command=self._block_selected_all)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _refresh_export_after_group_change(self) -> None:
        """导出弹窗已打开时，按新分组重建索引并保留原有勾选."""
        exp = getattr(self, "exp", None)
        if not exp or not exp["win"].winfo_exists():
            return
        prior = {g: var.get() for g, var in exp["groups"].items()}
        exp["base"] = self._export_candidates()
        self._export_build_index()
        for group, var in exp["groups"].items():
            if group in prior:
                var.set(prior[group])
        self._refresh_export_groups()
        self._export_update_count()

    # ---------- 分组名称管理 ----------
    def _group_manager_stats(self) -> dict[str, dict[str, int]]:
        """统计每个分组的成功 / 失败 / 屏蔽条数；分组全集 = 目录 ∪ 覆盖表 ∪ 登记簿."""
        stats: dict[str, dict[str, int]] = {}

        def slot(name: str) -> dict[str, int]:
            return stats.setdefault(name, {"ok": 0, "bad": 0, "blocked": 0,
                                           "total": 0})

        for label in self.group_catalog.names():
            slot(label)
        for label in self.group_overrides.groups():
            slot(label)
        for rec in self.all_records.values():
            label = group_label(rec.get("group"))
            item = slot(label)
            if self._is_blocked(rec):
                item["blocked"] += 1
            elif rec.get("last_status") == "成功":
                item["ok"] += 1
            else:
                item["bad"] += 1
            item["total"] += 1
        return stats

    def _apply_group_rename(self, mapping: dict[str, str]) -> dict[str, int]:
        """把旧分组名批量改为新分组名，全链路同步；返回影响条数.

        mapping: 显示分组名（「未分组」代表空分组）→ clean_group 后的新名。
        同步范围：group_overrides 持久覆盖、all_entries 登记簿、blocked.json
        屏蔽快照、验证结果页成功/失败内存列表、输出文件 result.json/m3u/txt、
        分组目录与导出弹窗索引。
        """
        if not mapping:
            return {"urls": 0, "output": 0}
        url_groups: dict[str, str] = {}
        for url, rec in self.all_records.items():
            new = mapping.get(group_label(rec.get("group")))
            if new is None:
                continue
            rec["group"] = new
            snap = rec.get("blocked_snapshot")
            if isinstance(snap, dict) and snap.get("group"):
                snap["group"] = new
            url_groups[url] = new
        if not url_groups:
            return {"urls": 0, "output": 0}
        self.group_overrides.set_many(url_groups)
        for url, new in url_groups.items():
            info = self._blocked_list.get(url)
            if isinstance(info, dict) and isinstance(info.get("snapshot"), dict):
                info["snapshot"]["group"] = new
        self._save_blocked_state()
        for rec in self.verified + self.failed:
            new = mapping.get(group_label(rec.get("group")))
            if new is not None:
                rec["group"] = new
        self.group_catalog.add(*set(mapping.values()))
        output_changed = rewrite_result_groups(
            self.config_obj, url_groups, self.log)
        self._save_all_records()
        self._rebuild_all_trees()
        self._rebuild_verified_tree()
        self._refresh_export_after_group_change()
        return {"urls": len(url_groups), "output": output_changed}

    def _open_group_manager(self) -> None:
        """分组名称管理：新建分组名、合并分组、分组名关键字替换."""
        dialog = self._light_toplevel(self)
        dialog.title("分组名称管理")
        dialog.geometry("720x680")
        dialog.minsize(620, 560)
        dialog.transient(self)
        dialog.grab_set()

        head = ttk.Frame(dialog, padding=(16, 14, 16, 4))
        head.pack(fill="x")
        ttk.Label(head, text="分组名称管理", style="Module.TLabel").pack(side="left")
        ttk.Label(head, text="同步作用于成功 / 失败 / 屏蔽全部数据",
                  foreground=self.c["ok"]).pack(side="right")

        search_bar = ttk.Frame(dialog, padding=(16, 2, 16, 4))
        search_bar.pack(fill="x")
        ttk.Label(search_bar, text="搜索分组名").pack(side="left")
        var_search = tk.StringVar()
        search_entry = tk.Entry(
            search_bar, textvariable=var_search,
            background=self.c["text_bg"], foreground=self.c["text_fg"],
            insertbackground=self.c["caret"],
            selectbackground=self.c["sel_bg"], selectforeground=self.c["sel_fg"],
            highlightthickness=1, highlightbackground=self.c["muted"],
            relief="flat", borderwidth=0, font=("Helvetica", 12),
        )
        search_entry.pack(side="left", fill="x", expand=True, padx=(8, 8), ipady=4)
        self._bind_entry_menu(search_entry)
        ttk.Button(search_bar, text="清空搜索",
                   command=lambda: var_search.set("")).pack(side="right")
        ttk.Label(dialog,
                  text="搜索后默认全选命中分组，单击任意行勾选 / 取消（支持多选）；"
                       "「选」表头可全选 / 清空当前结果",
                  foreground=self.c["muted"]).pack(fill="x", padx=16)

        body = ttk.Frame(dialog, padding=(16, 8))
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)
        columns = ("sel", "group", "count", "detail")
        tree = ttk.Treeview(
            body, columns=columns, show="headings", height=12,
            selectmode="extended")
        widths = {"sel": 44, "group": 220, "count": 84, "detail": 300}
        for col in columns:
            tree.column(col, width=widths[col], minwidth=widths[col],
                        anchor="center" if col in ("sel", "count") else "w",
                        stretch=(col == "detail"))
        vsb = ttk.Scrollbar(body, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        tree.tag_configure("empty", foreground=self.c["muted"])

        st = {"sort_col": "count", "sort_rev": True, "visible": [], "job": None,
              "picked": set(), "syncing": False, "anchor": ""}
        stats_box: dict[str, dict[str, int]] = {}

        def _update_headings() -> None:
            for col, title in (("sel", "选"), ("group", "分组名"),
                               ("count", "数量"), ("detail", "数据分布")):
                arrow = ""
                if col == st["sort_col"]:
                    arrow = " ▼" if st["sort_rev"] else " ▲"
                tree.heading(col, text=title + arrow,
                             command=(_toggle_all if col == "sel"
                                      else lambda c=col: _sort_by(c)))

        def _sorted(visible: list[str]) -> list[str]:
            ordered = sorted(visible, key=lambda g: g.casefold())
            if st["sort_col"] == "count":
                return sorted(ordered, key=lambda g: stats_box.get(g, {}).get("total", 0),
                              reverse=st["sort_rev"])
            return ordered[::-1] if st["sort_rev"] else ordered

        def _sync_checks() -> None:
            """以 picked 为唯一勾选来源，同步 ☑/☐、原生多选高亮与统计文案."""
            picked = {g for g in st["picked"] if g in st["visible"]}
            st["picked"] = picked
            for iid in tree.get_children():
                mark = "☑" if iid in picked else "☐"
                if tree.set(iid, "sel") != mark:
                    tree.set(iid, "sel", mark)
            st["syncing"] = True
            try:
                want = tuple(g for g in st["visible"] if g in picked)
                if tree.selection() != want:
                    tree.selection_set(want)
            finally:
                st["syncing"] = False
            lbl_sel.configure(text=f"已选 {len(picked)} 个分组 · 命中 {len(st['visible'])} 个"
                                   f" · 共 {len(stats_box)} 个分组")
            for label in sel_labels:
                label.configure(text=f"当前勾选 {len(picked)} 个分组")

        def _refresh(reset_picks: bool = False) -> None:
            st["job"] = None
            stats_box.clear()
            stats_box.update(self._group_manager_stats())
            term = (var_search.get() or "").strip().casefold()
            visible = [g for g in stats_box if not term or term in g.casefold()]
            st["visible"] = _sorted(visible)
            tree.delete(*tree.get_children())
            for group in st["visible"]:
                item = stats_box[group]
                tree.insert(
                    "", "end", iid=group,
                    values=("☐", group, f"{item['total']} 条",
                            f"成功 {item['ok']} / 失败 {item['bad']}"
                            f" / 屏蔽 {item['blocked']}"),
                    tags=("empty",) if item["total"] == 0 else (),
                )
            if reset_picks:
                st["picked"] = set(st["visible"])
            else:
                st["picked"] = {g for g in st["picked"] if g in st["visible"]}
            _update_headings()
            _sync_checks()
            combo.configure(values=list(stats_box))

        def _sort_by(col: str) -> None:
            if st["sort_col"] == col:
                st["sort_rev"] = not st["sort_rev"]
            else:
                st["sort_col"] = col
                st["sort_rev"] = (col == "count")
            _refresh()

        def _toggle_all() -> None:
            if not st["visible"]:
                return
            if len(st["picked"]) >= len(st["visible"]):
                st["picked"] = set()
            else:
                st["picked"] = set(st["visible"])
            _sync_checks()

        def _toggle_row(group: str) -> None:
            if group not in st["visible"]:
                return
            if group in st["picked"]:
                st["picked"].discard(group)
            else:
                st["picked"].add(group)
            st["anchor"] = group
            _sync_checks()

        def _on_row_click(event: tk.Event) -> str | None:
            """单击行直接切换勾选，不清除其他已勾选分组（支持多选）."""
            group = tree.identify_row(event.y)
            if not group:
                return None
            _toggle_row(group)
            return "break"

        def _on_space(_event: tk.Event) -> str:
            group = tree.focus() or st["anchor"]
            if group:
                _toggle_row(group)
            return "break"

        def _on_arrow(event: tk.Event) -> str:
            """方向键只移动焦点，不改动已勾选的多选集合."""
            rows = st["visible"]
            if not rows:
                return "break"
            cur = tree.focus() or st["anchor"]
            step = 1 if event.keysym == "Down" else -1
            idx = rows.index(cur) if cur in rows else (0 if step > 0 else len(rows) - 1)
            nxt = rows[min(len(rows) - 1, max(0, idx + step))]
            tree.focus(nxt)
            st["anchor"] = nxt
            return "break"

        def _on_search(*_args) -> None:
            if st["job"]:
                try:
                    self.after_cancel(st["job"])
                except (tk.TclError, ValueError):
                    pass
            st["job"] = self.after(160, lambda: _refresh(reset_picks=True))

        tree.bind("<Button-1>", _on_row_click)
        tree.bind("<space>", _on_space)
        tree.bind("<Up>", _on_arrow)
        tree.bind("<Down>", _on_arrow)
        tree.bind("<<TreeviewSelect>>",
                  lambda _e: None if st["syncing"] else _sync_checks())
        var_search.trace_add("write", _on_search)

        sel_bar = ttk.Frame(dialog, padding=(16, 2))
        sel_bar.pack(fill="x")
        lbl_sel = ttk.Label(sel_bar, text="", foreground=self.c["ok"])
        lbl_sel.pack(side="left")
        sel_labels: list[ttk.Label] = []
        state = ttk.Label(sel_bar, text="", foreground=self.c["ok"])
        state.pack(side="right")

        tabs = ttk.Notebook(dialog, padding=(16, 6))
        tabs.pack(fill="x")

        # 功能 1：新建分组名
        new_tab = ttk.Frame(tabs, padding=12)
        tabs.add(new_tab, text="  新建分组  ")
        ttk.Label(new_tab, text="新分组名").pack(side="left")
        var_new = tk.StringVar()
        new_entry = tk.Entry(
            new_tab, textvariable=var_new,
            background=self.c["text_bg"], foreground=self.c["text_fg"],
            insertbackground=self.c["caret"],
            selectbackground=self.c["sel_bg"], selectforeground=self.c["sel_fg"],
            highlightthickness=1, highlightbackground=self.c["muted"],
            relief="flat", borderwidth=0, font=("Helvetica", 12),
        )
        new_entry.pack(side="left", fill="x", expand=True, padx=(8, 8), ipady=4)
        self._bind_entry_menu(new_entry)
        lbl_new_sel = ttk.Label(new_tab, text="", foreground=self.c["muted"])
        sel_labels.append(lbl_new_sel)
        ttk.Button(new_tab, text="新建分组",
                   command=lambda: _do_create()).pack(side="right")

        # 功能 2：合并分组
        merge_tab = ttk.Frame(tabs, padding=12)
        tabs.add(merge_tab, text="  合并分组  ")
        ttk.Label(merge_tab, text="目标分组名").pack(side="left")
        var_target = tk.StringVar()
        combo = ttk.Combobox(merge_tab, textvariable=var_target, width=18)
        combo.pack(side="left", padx=(8, 8))
        lbl_merge_sel = ttk.Label(merge_tab, text="", foreground=self.c["muted"])
        sel_labels.append(lbl_merge_sel)
        ttk.Button(merge_tab, text="确认合并", style="Accent.TButton",
                   command=lambda: _do_merge()).pack(side="right")

        # 功能 3：分组名关键字替换
        repl_tab = ttk.Frame(tabs, padding=12)
        tabs.add(repl_tab, text="  关键字替换  ")
        ttk.Label(repl_tab, text="查找").pack(side="left")
        var_find = tk.StringVar()
        find_entry = tk.Entry(
            repl_tab, textvariable=var_find, width=14,
            background=self.c["text_bg"], foreground=self.c["text_fg"],
            insertbackground=self.c["caret"],
            selectbackground=self.c["sel_bg"], selectforeground=self.c["sel_fg"],
            highlightthickness=1, highlightbackground=self.c["muted"],
            relief="flat", borderwidth=0, font=("Helvetica", 12),
        )
        find_entry.pack(side="left", padx=(6, 10), ipady=4)
        self._bind_entry_menu(find_entry)
        ttk.Label(repl_tab, text="替换为").pack(side="left")
        var_repl = tk.StringVar()
        repl_entry = tk.Entry(
            repl_tab, textvariable=var_repl, width=14,
            background=self.c["text_bg"], foreground=self.c["text_fg"],
            insertbackground=self.c["caret"],
            selectbackground=self.c["sel_bg"], selectforeground=self.c["sel_fg"],
            highlightthickness=1, highlightbackground=self.c["muted"],
            relief="flat", borderwidth=0, font=("Helvetica", 12),
        )
        repl_entry.pack(side="left", padx=(6, 8), ipady=4)
        self._bind_entry_menu(repl_entry)
        lbl_repl_sel = ttk.Label(repl_tab, text="", foreground=self.c["muted"])
        sel_labels.append(lbl_repl_sel)
        ttk.Button(repl_tab, text="确认替换", style="Accent.TButton",
                   command=lambda: _do_replace()).pack(side="right")

        ttk.Label(dialog,
                  text="新建的分组会持久保存；合并 / 替换会对勾选分组内的全部源生效，"
                       "并同步输出文件；「未分组」代表没有分组名的源。",
                  foreground=self.c["muted"]).pack(fill="x", padx=16, pady=(4, 0))

        def _report(action: str, result: dict[str, int], groups: int) -> None:
            msg = (f"{action} {groups} 个分组，修改 {result['urls']} 条源"
                   + (f"；输出文件同步 {result['output']} 条"
                      if result["output"] else ""))
            state.configure(text=msg, foreground=self.c["ok"])
            self.lbl_all_hint.configure(text=msg, foreground=self.c["ok"])
            self.log("info", msg)

        def _do_create() -> None:
            group = clean_group(var_new.get())
            if not group:
                state.configure(text="请输入新分组名", foreground=self.c["warn"])
                return
            added = self.group_catalog.add(group)
            var_new.set("")
            _refresh()
            state.configure(
                text=(f"已新建分组「{group}」" if added
                      else f"分组「{group}」已存在"),
                foreground=self.c["ok"],
            )

        def _do_merge() -> None:
            target = clean_group(var_target.get())
            if not target:
                state.configure(text="请填写或选择目标分组名",
                                foreground=self.c["warn"])
                return
            picked = [g for g in st["visible"] if g in st["picked"]]
            if not picked:
                state.configure(text="请先勾选要合并的分组",
                                foreground=self.c["warn"])
                return
            mapping = {g: target for g in picked}
            result = self._apply_group_rename(mapping)
            _refresh()
            _report("已合并", result, len(picked))

        def _do_replace() -> None:
            find = var_find.get()
            if not find:
                state.configure(text="请输入要查找的关键字",
                                foreground=self.c["warn"])
                return
            repl = var_repl.get()
            picked = [g for g in st["visible"] if g in st["picked"]]
            if not picked:
                state.configure(text="请先勾选要替换的分组",
                                foreground=self.c["warn"])
                return
            mapping: dict[str, str] = {}
            skipped = 0
            for old in picked:
                new = clean_group(old.replace(find, repl))
                if new and new != old:
                    mapping[old] = new
                elif not new:
                    skipped += 1
            if not mapping:
                state.configure(
                    text="勾选的分组名中没有可替换的关键字"
                         + ("（替换结果为空已跳过）" if skipped else ""),
                    foreground=self.c["warn"],
                )
                return
            result = self._apply_group_rename(mapping)
            _refresh()
            _report("已替换", result, len(mapping))
            if skipped:
                state.configure(text=state.cget("text") + f"；{skipped} 个分组结果为空已跳过",
                                foreground=self.c["warn"])

        def finish() -> None:
            if st["job"]:
                try:
                    self.after_cancel(st["job"])
                except (tk.TclError, ValueError):
                    pass
            dialog.grab_release()
            dialog.destroy()

        footer = ttk.Frame(dialog, padding=(16, 10))
        footer.pack(fill="x")
        ttk.Button(footer, text="关闭", command=finish).pack(side="right")

        dialog.protocol("WM_DELETE_WINDOW", finish)
        dialog.bind("<Escape>", lambda _e: finish())
        new_entry.bind("<Return>", lambda _e: _do_create())
        combo.bind("<Return>", lambda _e: _do_merge())
        find_entry.bind("<Return>", lambda _e: _do_replace())
        repl_entry.bind("<Return>", lambda _e: _do_replace())
        _refresh(reset_picks=True)
        search_entry.focus_set()

    def _open_change_group(self) -> None:
        """把「验证成功」页选中的源移动到已有分组或新分组，并持久保留."""
        records = [r for r in self._selected_all_records()
                   if r.get("last_status") == "成功"]
        if not records:
            messagebox.showinfo(
                "更改分组", "请先在「验证成功」子页选中要修改的源。", parent=self)
            return
        urls = [r.get("url") for r in records if r.get("url")]
        if not urls:
            return

        # 每个分组当前登记的源条数（登记簿为准），供「数量」列显示与排序
        counts: dict[str, int] = {}
        for rec in self.all_records.values():
            label = group_label(rec.get("group"))
            if label != "未分组":
                counts[label] = counts.get(label, 0) + 1
        for label in self.group_overrides.groups():
            counts.setdefault(label, 0)
        for label in self.group_catalog.names():
            counts.setdefault(label, 0)
        groups = list(counts)
        current = group_label(records[0].get("group"))

        dialog = self._light_toplevel(self)
        dialog.title("更改分组")
        dialog.geometry("560x540")
        dialog.minsize(480, 420)
        dialog.transient(self)
        dialog.grab_set()
        head = ttk.Frame(dialog, padding=(16, 14, 16, 6))
        head.pack(fill="x")
        ttk.Label(head, text="更改分组", style="Module.TLabel").pack(side="left")
        ttk.Label(head, text=f"已选 {len(records)} 条验证成功的源",
                  foreground=self.c["ok"]).pack(side="right")

        search_bar = ttk.Frame(dialog, padding=(16, 2, 16, 4))
        search_bar.pack(fill="x")
        ttk.Label(search_bar, text="搜索分组").pack(side="left")
        var_search = tk.StringVar()
        search_entry = tk.Entry(
            search_bar, textvariable=var_search,
            background=self.c["text_bg"], foreground=self.c["text_fg"],
            insertbackground=self.c["caret"],
            selectbackground=self.c["sel_bg"], selectforeground=self.c["sel_fg"],
            highlightthickness=1, highlightbackground=self.c["muted"],
            relief="flat", borderwidth=0, font=("Helvetica", 12),
        )
        search_entry.pack(side="left", fill="x", expand=True, padx=(8, 0), ipady=4)
        self._bind_entry_menu(search_entry)
        ttk.Label(dialog, text="点击「分组名 / 数量」表头可正 / 倒序排列；选中分组后确定，或在下方输入新分组名",
                  foreground=self.c["muted"]).pack(fill="x", padx=16)

        body = ttk.Frame(dialog, padding=(16, 8))
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)
        tree = ttk.Treeview(
            body, columns=("group", "count"), show="headings", height=13,
            selectmode="browse")
        tree.column("group", width=330, minwidth=140, anchor="w", stretch=True)
        tree.column("count", width=110, minwidth=90, anchor="center", stretch=False)
        vsb = ttk.Scrollbar(body, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")

        st = {"sort_col": "count", "sort_rev": True, "picked": current,
              "visible": [], "job": None}

        def _update_headings() -> None:
            for col, title in (("group", "分组名"), ("count", "数量")):
                arrow = ""
                if col == st["sort_col"]:
                    arrow = " ▼" if st["sort_rev"] else " ▲"
                tree.heading(col, text=title + arrow)

        def _sorted(visible: list[str]) -> list[str]:
            ordered = sorted(visible, key=lambda g: g.casefold())
            if st["sort_col"] == "count":
                return sorted(ordered, key=lambda g: counts.get(g, 0),
                              reverse=st["sort_rev"])
            return ordered[::-1] if st["sort_rev"] else ordered

        def _refresh() -> None:
            st["job"] = None
            term = (var_search.get() or "").strip().casefold()
            visible = [g for g in groups if not term or term in g.casefold()]
            st["visible"] = _sorted(visible)
            tree.delete(*tree.get_children())
            for group in st["visible"]:
                tree.insert("", "end", iid=group,
                            values=(group, f"{counts.get(group, 0)} 条"))
            if st["picked"] in st["visible"]:
                tree.selection_set(st["picked"])

        def _sort_by(col: str) -> None:
            if st["sort_col"] == col:
                st["sort_rev"] = not st["sort_rev"]
            else:
                st["sort_col"] = col
                # 数量首次点击倒序（多 → 少），分组名首次点击正序
                st["sort_rev"] = (col == "count")
            _update_headings()
            _refresh()

        def _on_search(*_args) -> None:
            if st["job"]:
                try:
                    self.after_cancel(st["job"])
                except (tk.TclError, ValueError):
                    pass
            st["job"] = self.after(160, _refresh)

        def _on_select(_event) -> None:
            sel = tree.selection()
            if sel:
                st["picked"] = sel[0]

        tree.heading("group", text="分组名", command=lambda: _sort_by("group"))
        tree.heading("count", text="数量", command=lambda: _sort_by("count"))
        tree.bind("<<TreeviewSelect>>", _on_select)
        var_search.trace_add("write", _on_search)
        _update_headings()
        _refresh()

        form = ttk.Frame(dialog, padding=(16, 4))
        form.pack(fill="x")
        ttk.Label(form, text="新分组名").pack(side="left")
        var_new = tk.StringVar()
        entry = tk.Entry(
            form, textvariable=var_new,
            background=self.c["text_bg"], foreground=self.c["text_fg"],
            insertbackground=self.c["caret"],
            selectbackground=self.c["sel_bg"], selectforeground=self.c["sel_fg"],
            highlightthickness=1, highlightbackground=self.c["muted"],
            relief="flat", borderwidth=0, font=("Helvetica", 12),
        )
        entry.pack(side="left", fill="x", expand=True, padx=(8, 0), ipady=4)
        ttk.Label(dialog, text="输入名字即新建（图标 / 标点会自动去掉）；留空则用上方选中的分组",
                  foreground=self.c["muted"]).pack(fill="x", padx=16)

        footer = ttk.Frame(dialog, padding=(16, 12))
        footer.pack(fill="x")
        state = ttk.Label(footer, text="", foreground=self.c["ok"])
        state.pack(side="left")
        ttk.Button(footer, text="取消", command=lambda: finish(False)).pack(side="right")
        ttk.Button(footer, text="确定", style="Accent.TButton",
                   command=lambda: finish(True)).pack(side="right", padx=(0, 8))

        def finish(save: bool) -> None:
            if save:
                typed = var_new.get().strip()
                if typed:
                    target = typed
                else:
                    target = st["picked"] if st["picked"] in st["visible"] else ""
                group = clean_group(target)
                if not group:
                    state.configure(text="请选择分组或输入新分组名", foreground=self.c["warn"])
                    return
                self.group_overrides.set(urls, group)
                url_set = set(urls)
                for url in urls:
                    rec = self.all_records.get(url)
                    if rec is not None:
                        rec["group"] = group
                for rec in self.verified:
                    if rec.get("url") in url_set:
                        rec["group"] = group
                changed = rewrite_result_groups(
                    self.config_obj, {url: group for url in urls}, self.log)
                self._save_all_records()
                self._rebuild_all_trees()
                self._rebuild_verified_tree()
                self._refresh_export_after_group_change()
                message = f"已将 {len(urls)} 条源移动到「{group}」"
                if changed:
                    message += f"；输出文件同步更新 {changed} 条"
                self.lbl_all_hint.configure(text=message, foreground=self.c["ok"])
                self.log("info", message)
            dialog.grab_release()
            dialog.destroy()

        dialog.protocol("WM_DELETE_WINDOW", lambda: finish(False))
        dialog.bind("<Escape>", lambda _e: finish(False))
        entry.bind("<Return>", lambda _e: finish(True))
        search_entry.bind("<Return>", lambda _e: finish(True))
        tree.bind("<Double-Button-1>", lambda _e: finish(True))
        entry.focus_set()

    # ---------- 选择源检测 ----------
    def _source_options(self) -> list[tuple[str, str]]:
        """[(显示名, 源标签)]，标签与 fetcher.collect 的 source 完全一致."""
        cfg = self.config_obj
        opts: list[tuple[str, str]] = []
        for item in cfg.sources.get("local_files", []) or []:
            path = cfg.local_path(str(item))
            opts.append((f"文件源  {path}", f"local:{path}"))
        for url in cfg.sources.get("subscribe_urls", []) or []:
            url = str(url).strip()
            if url:
                opts.append((f"订阅源  {url}", f"subscribe:{url}"))
        if str(cfg.sources.get("raw_text") or "").strip():
            opts.append(("输入源  粘贴内容", "raw"))
        return opts

    def _refresh_source_picker(self) -> None:
        """同步源勾选状态；若选择弹窗打开，则重建其中的勾选列表."""
        opts = self._source_options()
        keys = {key for _, key in opts}
        for key in list(self.src_pick_vars):
            if key not in keys:
                del self.src_pick_vars[key]
        for _label, key in opts:
            if key not in self.src_pick_vars:
                self.src_pick_vars[key] = tk.BooleanVar(value=False)
        inner = getattr(self, "_src_pick_inner", None)
        if inner is not None and inner.winfo_exists():
            for child in inner.winfo_children():
                child.destroy()
            if not opts:
                ttk.Label(inner, text="暂无数据源，请先在「数据源」页添加",
                          foreground=self.c["muted"]).pack(anchor="w", pady=4)
            for label, key in opts:
                cb = tk.Checkbutton(
                    inner, text=label, variable=self.src_pick_vars[key],
                    command=self._on_source_pick_changed,
                    background=self.c["text_bg"], foreground=self.c["text_fg"],
                    activebackground=self.c["text_bg"], activeforeground=self.c["text_fg"],
                    selectcolor=self.c["text_bg"], highlightthickness=0,
                    anchor="w", font=("Menlo", 11),
                )
                cb.pack(fill="x", padx=(2, 0), pady=1)
        self._on_source_pick_changed()

    def _on_source_pick_changed(self, *_args) -> None:
        total = len(self.src_pick_vars)
        picked_keys = [key for key, var in self.src_pick_vars.items() if var.get()]
        picked = len(picked_keys)
        limited = 0 < picked < total
        if not limited:
            text = f"未选择 = 检测全部 {total} 个源" if picked == 0 else f"已全选 {total} 个源 = 检测全部源"
            scope = f"源范围：全部 {total} 个" if total else "源范围：暂无源"
            scope_color = self.c["muted"]
        else:
            names = {"local:": "文件源", "subscribe:": "订阅源", "raw": "输入源"}
            covered = set()
            for key in picked_keys:
                covered.add("raw" if key == "raw" else key.split(":", 1)[0] + ":")
            missing = [label for prefix, label in names.items() if prefix not in covered]
            text = f"已选 {picked} / {total} 个源" + (
                f" · 不含{'/'.join(missing)}" if missing else "")
            scope = f"源范围：已选 {picked}/{total}（点此修改）"
            scope_color = self.c["warn"]
        if hasattr(self, "lbl_src_scope"):
            self.lbl_src_scope.configure(text=scope, foreground=scope_color)
        state = getattr(self, "lbl_src_pick_state", None)
        if state is not None and state.winfo_exists():
            state.configure(text=text, foreground=scope_color if limited else self.c["ok"])

    def _set_all_source_picks(self, value: bool) -> None:
        for var in self.src_pick_vars.values():
            var.set(value)
        self._on_source_pick_changed()

    def _open_source_picker(self) -> None:
        """弹出「选择源检测」窗口；勾选后直接在弹窗内发起排重/全量检测."""
        if self.engine and self.engine.running:
            return
        win = getattr(self, "_src_pick_win", None)
        if win is not None and win.winfo_exists():
            win.lift()
            win.focus_force()
            return
        self._refresh_source_picker()
        dialog = self._light_toplevel(self)
        dialog.title("选择源检测")
        dialog.geometry("780x520")
        dialog.minsize(620, 420)
        dialog.transient(self)
        dialog.grab_set()
        self._src_pick_win = dialog

        head = ttk.Frame(dialog, padding=(16, 12, 16, 6))
        head.pack(fill="x")
        ttk.Label(head, text="选择源检测", style="Module.TLabel").pack(side="left")
        self.lbl_src_pick_state = ttk.Label(head, text="", foreground=self.c["ok"])
        self.lbl_src_pick_state.pack(side="right")

        bar = ttk.Frame(dialog, padding=(16, 4))
        bar.pack(fill="x")
        ttk.Button(bar, text="全选",
                   command=lambda: self._set_all_source_picks(True)).pack(side="left")
        ttk.Button(bar, text="清空",
                   command=lambda: self._set_all_source_picks(False)).pack(side="left", padx=(8, 0))
        ttk.Button(bar, text="刷新源列表",
                   command=self._refresh_source_picker).pack(side="left", padx=(8, 0))

        body = ttk.Frame(dialog, padding=(16, 8))
        body.pack(fill="both", expand=True)
        canvas = tk.Canvas(
            body, background=self.c["text_bg"], highlightthickness=0)
        vsb = ttk.Scrollbar(body, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas)
        inner.bind("<Configure>",
                   lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=vsb.set)
        canvas.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self._src_pick_inner = inner
        self._refresh_source_picker()

        ttk.Label(
            dialog,
            text="勾选后点下方按钮立即开始检测；未勾选或全选 = 检测全部源。"
                 "勾选状态会保留，页面上的「排重检测 / 全量检测」同样按此范围执行。",
            foreground=self.c["muted"], wraplength=730, justify="left",
        ).pack(fill="x", padx=16, pady=(0, 4))

        footer = ttk.Frame(dialog, padding=(16, 10))
        footer.pack(fill="x")
        ttk.Button(footer, text="取消", command=lambda: finish(None)).pack(side="right")
        ttk.Button(footer, text="全量检测", style="Accent.TButton",
                   command=lambda: finish("full")).pack(side="right", padx=(0, 8))
        ttk.Button(footer, text="排重检测",
                   command=lambda: finish("incremental")).pack(side="right", padx=(0, 8))

        def finish(mode: str | None) -> None:
            try:
                dialog.grab_release()
            except tk.TclError:
                pass
            self._src_pick_win = None
            self._src_pick_inner = None
            self.lbl_src_pick_state = None
            dialog.destroy()
            if mode:
                self._start_run(mode)

        dialog.protocol("WM_DELETE_WINDOW", lambda: finish(None))
        dialog.bind("<Escape>", lambda _e: finish(None))
        dialog.focus_force()

    def _selected_source_keys(self) -> set[str] | None:
        """勾选了部分源时返回标签集合；未勾/全勾都视为检测全部源."""
        opts = self._source_options()
        keys = [key for _, key in opts]
        picked = {key for key in keys
                  if key in self.src_pick_vars and self.src_pick_vars[key].get()}
        return picked if 0 < len(picked) < len(keys) else None

    # ---------- 运行控制 ----------
    def _start_run(self, mode: str = "full") -> None:
        if self.engine and self.engine.running:
            return
        # 选择源检测：勾选了部分源时，本次只采集/检测这些源
        only = self._selected_source_keys()
        scope = f"选中的 {len(only)} 个源" if only else "全部数据源"
        if mode == "full":
            if not messagebox.askyesno(
                    "全量检测",
                    f"全量检测会把{scope}里的所有地址重新检测一次"
                    "（包括已经检测过的数据），耗时较长。\n\n确定继续吗？"):
                return
        self._run_mode = mode
        self._run_only_sources = only
        self.tree.delete(*self.tree.get_children())
        self.results.clear()
        self._clear_verified()
        self._reset_fail_stats()
        self.progress.configure(value=0, maximum=1)
        self.btn_start.configure(state="disabled")
        self.btn_incr.configure(state="disabled")
        self.btn_pick.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        if mode == "incremental":
            self.lbl_stats.configure(text=f"排重检测：正在采集{scope}…")
            self.lbl_run_state.configure(text="排重检测中", foreground=self.c["ok"])
        else:
            self.lbl_stats.configure(text=f"全量检测：正在采集{scope}…")
            self.lbl_run_state.configure(text="全量检测中", foreground=self.c["ok"])
        self.lbl_result_state.configure(text="采集中…", foreground=self.c["ok"])
        self.engine = Engine(
            self.config_obj,
            on_log=self.log,
            on_progress=self._on_progress,
            on_entry=self._on_entry,
            # 排重检测：只测全局登记簿里没有的新地址（原来检测过的跳过）
            skip_urls=(set(self.all_records.keys())
                       if mode == "incremental" else None),
            # 选择源检测：结果文件合并保留未选中源的上次成功结果
            merge_previous=(mode == "incremental" or only is not None),
            only_sources=only,
        )

        def worker():
            summary = self.engine.run()
            self.queue.put(("finish", summary))

        threading.Thread(target=worker, daemon=True).start()

    def _stop_run(self) -> None:
        if self.engine:
            self.engine.stop()
        self.btn_stop.configure(state="disabled")

    def _on_finish(self, summary) -> None:
        self.btn_start.configure(state="normal")
        self.btn_incr.configure(state="normal")
        self.btn_pick.configure(state="normal")
        self.btn_stop.configure(state="disabled")
        self.last_run_at = datetime.now()
        self.api.set_summary(summary)
        incremental = getattr(self, "_run_mode", "full") == "incremental"
        # 记录本次运行每个数据源的解析条数，供数据源页展示
        counts = dict(getattr(self.engine, "source_counts", {}) or {})
        if counts:
            self.source_stats.update(counts)
            self._save_source_stats()
            self.log("info", "各数据源解析条数："
                     + "、".join(
                         f"{k.split(':', 1)[-1]} {v} 条"
                         for k, v in sorted(counts.items(), key=lambda x: -x[1])[:8]))
            self._refresh_source_status()
        prefix = "排重检测完成" if incremental else "全量检测完成"
        only = getattr(self, "_run_only_sources", None)
        if only:
            prefix += f"（选中的 {len(only)} 个源）"
        text = (f"{prefix}：{summary.channels} 个频道 / 可用 {summary.ok} 条 / "
                f"不可用 {summary.failed} 条 / 已过滤 {summary.filters_removed} 条 / "
                f"耗时 {summary.duration_s} 秒")
        if summary.error:
            text += f"（{summary.error}）"
        self.lbl_stats.configure(text=text)
        self.lbl_run_state.configure(text="已完成", foreground=self.c["ok"])
        self.lbl_result_state.configure(text=f"{len(self.results)} 条", foreground=self.c["ok"])
        # 验证结果页只显示本次实测的成功/失败源；
        # 排重检测 / 选择源检测合并写出只影响 output/result 文件，不回填历史结果
        self._rebuild_verified_tree()
        self._sync_all_from_result()
        self._save_all_records()
        self._rebuild_all_trees()
        self.lbl_verify_hint.configure(
            text=(f"本次运行：验证成功 {len(self.verified)} 条 / "
                  f"验证失败 {len(self.failed)} 条（失败仅本次运行，不持久化）；"
                  f"导出按当前搜索结果"),
            foreground=self.c["ok"],
        )
        self._refresh_statusbar()

    def _schedule_tick(self) -> None:
        try:
            settings = self.config_obj.settings
            if settings.get("schedule_enabled") and not (self.engine and self.engine.running):
                now = datetime.now()
                due = False
                if settings.get("schedule_mode") == "daily":
                    raw = str(settings.get("schedule_daily_time") or "03:00")
                    try:
                        hour, minute = [int(x) for x in raw.strip().split(":")[:2]]
                    except ValueError:
                        hour, minute = 3, 0
                    if now.hour == hour and now.minute == minute and self.last_daily_date != now.date():
                        self.last_daily_date = now.date()
                        due = True
                else:
                    hours = max(0.1, float(settings.get("schedule_interval_hours") or 12))
                    if (now - self.last_run_at).total_seconds() >= hours * 3600:
                        due = True
                if due:
                    self.log("info", "定时任务触发，开始自动更新")
                    self._start_run()
        except Exception as exc:
            self.log("warn", f"定时检查出错：{exc}")
        self._schedule_job = self.after(30_000, self._schedule_tick)

    # ---------- API ----------
    def _toggle_api(self, start: bool | None = None) -> None:
        if self.api.running and start is not True:
            self.api.stop()
        else:
            ok, message = self.api.start()
            if not ok:
                messagebox.showwarning("API 启动失败", message)
            else:
                self.log("info", f"播放器订阅地址：{message}")
        running = self.api.running
        self.btn_api.configure(text="停止 API" if running else "启动 API")
        self.var_api_url.set(self.api.display_url)
        self.lbl_api_state.configure(
            text="运行中" if running else "未启动",
            foreground=self.c["ok"] if running else self.c["warn"],
        )
        self._refresh_statusbar()

    def _copy_selected_url(self, event) -> None:
        row = self.tree.identify_row(event.y)
        if not row:
            return
        values = self.tree.item(row, "values")
        if len(values) > 3:
            self.clipboard_clear()
            self.clipboard_append(values[3])
            self.log("info", f"已复制地址：{values[3]}")

    # ---------- 数据源 ----------
    def _load_sources_to_ui(self) -> None:
        self._local_raw = [str(item) for item in
                           (self.config_obj.sources.get("local_files") or [])]
        self._subs_raw = [str(item) for item in
                          (self.config_obj.sources.get("subscribe_urls") or [])]
        self._render_source_lists()
        self.txt_raw.delete("1.0", "end")
        self.txt_raw.insert("1.0", str(self.config_obj.sources.get("raw_text") or ""))

    def _has_any_source(self) -> bool:
        s = self.config_obj.sources
        return bool(
            (s.get("local_files") or [])
            or (s.get("subscribe_urls") or [])
            or str(s.get("raw_text") or "").strip()
        )

    def _note(self, text: str, warn: bool = False) -> None:
        self.lbl_source_hint.configure(
            text=text, foreground=self.c["warn"] if warn else self.c["ok"]
        )

    def _source_stats_path(self) -> Path:
        return self.config_obj.config_dir / "source_counts.json"

    def _load_source_stats(self) -> None:
        try:
            path = self._source_stats_path()
            if path.is_file():
                data = json.loads(path.read_text(encoding="utf-8"))
                self.source_stats = dict(data.get("counts") or {})
        except Exception:
            self.source_stats = {}

    def _save_source_stats(self) -> None:
        try:
            self._source_stats_path().write_text(
                json.dumps(
                    {
                        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "counts": self.source_stats,
                    },
                    ensure_ascii=False, indent=2,
                ),
                encoding="utf-8",
            )
        except OSError as exc:
            self.log("warn", f"保存数据源条数统计失败：{exc}")

    def _local_entry_count(self, path: str) -> int | None:
        """本地文件源实时解析条数（按 mtime+大小缓存，避免重复解析大文件）."""
        try:
            real = Path(self.config_obj.local_path(str(path)))
            stat = real.stat()
            key = str(real)
            cached = self._local_count_cache.get(key)
            if cached and cached[0] == stat.st_mtime and cached[1] == stat.st_size:
                return cached[2]
            count = len(parse_auto(decode_bytes(real.read_bytes()), "local"))
            self._local_count_cache[key] = (stat.st_mtime, stat.st_size, count)
            return count
        except Exception:
            return None

    def _sub_entry_count(self, url: str) -> int | None:
        """订阅源条数来自最近一次运行的逐源统计."""
        value = self.source_stats.get(f"subscribe:{url}")
        try:
            return int(value) if value is not None else None
        except (TypeError, ValueError):
            return None

    def _source_totals(self) -> tuple[int | None, int | None]:
        """文件源 / 订阅源的条数合计；无法统计时为 None."""
        s = self.config_obj.sources
        local_counts = [self._local_entry_count(p) for p in (s.get("local_files") or [])]
        local_total = (sum(c for c in local_counts if c is not None)
                       if any(c is not None for c in local_counts) else None)
        sub_counts = [self._sub_entry_count(u) for u in (s.get("subscribe_urls") or [])]
        sub_total = (sum(c for c in sub_counts if c is not None)
                     if any(c is not None for c in sub_counts) else None)
        return local_total, sub_total

    def _refresh_source_status(self) -> None:
        """状态栏只显示已写入配置（真正生效）的数量与每个来源的条数."""
        s = self.config_obj.sources
        files = list(s.get("local_files") or [])
        subs = list(s.get("subscribe_urls") or [])
        raw = str(s.get("raw_text") or "")
        try:
            raw_count = len(parse_auto(raw, "raw"))
        except Exception:
            raw_count = 0
        local_total, sub_total = self._source_totals()
        counts = (
            f"文件源 {len(files)} 个/{_fmt_entries(local_total)}"
            f"    ·    订阅源 {len(subs)} 个/{_fmt_entries(sub_total)}"
            f"    ·    输入源 {raw_count} 条"
        )
        self.lbl_source_counts.configure(text=counts)
        self.lbl_valid_counts.configure(text=counts)
        total_entries = sum(x for x in (local_total, sub_total, raw_count)
                            if x is not None)
        self.lbl_valid_state.configure(
            text=f"共 {len(files) + len(subs) + raw_count} 个/{total_entries} 条",
            foreground=self.c["ok"],
        )
        self.lbl_local_count.configure(
            text=f"{len(files)} 个/{_fmt_entries(local_total)}")
        self.lbl_subs_count.configure(
            text=f"{len(subs)} 个/{_fmt_entries(sub_total)}")
        self._saved_raw_count = raw_count
        self._render_source_lists()
        self._raw_input_changed()
        return raw_count

    def _render_source_lists(self) -> None:
        """列表按「原始值 + 条数」渲染；原始值保存在 _local_raw/_subs_raw."""
        local_labels = []
        for item in self._local_raw:
            count = self._local_entry_count(item)
            local_labels.append(
                f"{item}    （{count} 条）" if count is not None
                else f"{item}    （无法读取）")
        sub_labels = []
        for item in self._subs_raw:
            count = self._sub_entry_count(item)
            sub_labels.append(
                f"{item}    （{count} 条）" if count is not None
                else f"{item}    （运行后统计）")
        if tuple(self.list_local.get(0, "end")) == tuple(local_labels) and \
                tuple(self.list_subs.get(0, "end")) == tuple(sub_labels):
            return  # 显示内容没变就不重绘，避免丢掉用户当前选中
        selection_local = self.list_local.curselection()
        selection_subs = self.list_subs.curselection()
        self.list_local.delete(0, "end")
        for label in local_labels:
            self.list_local.insert("end", label)
        self.list_subs.delete(0, "end")
        for label in sub_labels:
            self.list_subs.insert("end", label)
        for index in selection_local:
            if index < self.list_local.size():
                self.list_local.selection_set(index)
        for index in selection_subs:
            if index < self.list_subs.size():
                self.list_subs.selection_set(index)

    def _refresh_valid_sources(self) -> None:
        """运行页「有效源」刷新按钮：重读已保存的配置并给出日志反馈."""
        self._refresh_source_status()
        self.log("info", f"有效源已刷新：{self.lbl_valid_counts.cget('text')}")

    def _raw_input_changed(self, _event=None) -> None:
        """输入源实时反馈：粘贴后立刻看到行数，避免误以为没贴进去."""
        current = self.txt_raw.get("1.0", "end").rstrip()
        saved = str(self.config_obj.sources.get("raw_text") or "").rstrip()
        if current == saved:
            self.lbl_raw_count.configure(
                text=f"{getattr(self, '_saved_raw_count', 0)} 条已保存",
                foreground=self.c["ok"],
            )
            return
        lines = len([line for line in current.splitlines() if line.strip()])
        self.lbl_raw_count.configure(
            text=f"{lines} 行未保存", foreground=self.c["warn"])

    def _paste_raw(self) -> None:
        if self._paste_clipboard(self.txt_raw, replace=True):
            self._raw_input_changed()
            self._note("已用剪贴板内容替换输入框，请点「保存输入数据」写入配置")

    def _clear_raw(self) -> None:
        self.txt_raw.delete("1.0", "end")
        self._raw_input_changed()
        self._note("输入框已清空，点「保存输入数据」才会写入配置")

    def _save_file_sources(self) -> None:
        self.config_obj.sources["local_files"] = list(self._local_raw)
        self.config_obj.save_sources()
        self._refresh_source_status()

    def _save_sub_sources(self) -> None:
        self.config_obj.sources["subscribe_urls"] = list(self._subs_raw)
        self.config_obj.save_sources()
        self._refresh_source_status()

    def _save_raw_sources(self) -> None:
        self.config_obj.sources["raw_text"] = self.txt_raw.get("1.0", "end").rstrip() + "\n"
        self.config_obj.save_sources()
        count = self._refresh_source_status()
        self._note(f"输入源已保存：当前 {count} 条")
        self.log("info", f"输入源已保存：{count} 条")
        if not self._has_any_source():
            self._note("当前没有生效的数据源，运行会得到 0 条结果", warn=True)

    def _add_local_files(self) -> None:
        paths = filedialog.askopenfilenames(
            title="选择本地播放列表",
            filetypes=[("播放列表", "*.m3u *.m3u8 *.txt"), ("所有文件", "*.*")],
        )
        added = 0
        for path in paths:
            if path not in self._local_raw:
                self._local_raw.append(path)
                added += 1
        if added:
            self._save_file_sources()
            self._note(f"文件源已自动保存：新增 {added} 个，当前 {len(self._local_raw)} 个")
            self.log("info", f"文件源已自动保存：新增 {added} 个，当前 {len(self._local_raw)} 个")
        else:
            self._note("没有添加新文件（可能已存在）", warn=True)

    def _apply_subscription_text(self, raw: str) -> int:
        """把弹框内容写入列表并立即保存，返回新增数量."""
        added = 0
        for line in raw.splitlines():
            line = line.strip()
            if not line or line.startswith("#") or line in self._subs_raw:
                continue
            self._subs_raw.append(line)
            added += 1
        self._save_sub_sources()
        self.log("info", f"订阅源已保存：新增 {added} 个，当前共 {len(self._subs_raw)} 个")
        return added

    def _flat_button(self, parent, label: str, command, accent: bool = False) -> tk.Label:
        """自绘按钮.

        用显式配色的 Label 做按钮，保证白天主题下弹窗里的按钮文字清晰，
        并且强调主操作。
        """
        bg = self.c["accent_bg"] if accent else self.c["btn_bg"]
        fg = self.c["accent_fg"] if accent else self.c["btn_fg"]
        active = self.c["accent_active"] if accent else self.c["btn_active"]
        button = tk.Label(
            parent, text=label, background=bg, foreground=fg,
            padx=18, pady=8, relief="flat", borderwidth=0,
            highlightthickness=1, highlightbackground=self.c["muted"],
            font=("Helvetica", 13, "bold" if accent else "normal"),
            cursor="pointinghand", takefocus=0,
        )
        button.bind("<Button-1>", lambda _e: command())
        button.bind("<Enter>", lambda _e: button.configure(background=active))
        button.bind("<Leave>", lambda _e: button.configure(background=bg))
        return button

    def _paste_subscribe(self) -> None:
        dialog = self._light_toplevel(self)
        dialog.title("添加订阅源")
        dialog.geometry("720x440")
        dialog.minsize(580, 360)
        dialog.transient(self)
        panel = self.c["panel"]
        dialog.configure(background=panel)

        header = tk.Frame(dialog, background=panel)
        header.pack(fill="x", padx=14, pady=(14, 8))
        tk.Label(header, text="每行一个订阅地址（# 开头为注释，会自动去重）",
                 background=panel, foreground=self.c["text_fg"],
                 font=("Helvetica", 13, "bold")).pack(side="left")
        counter = tk.Label(header, text="已输入 0 个地址", background=panel,
                           foreground=self.c["muted"])
        counter.pack(side="right")

        # 关键：底部按钮区先占位，文本框再 expand，内容再多也不会把按钮挤出窗口
        footer = tk.Frame(dialog, background=panel)
        footer.pack(side="bottom", fill="x", padx=14, pady=(8, 14))
        tk.Label(footer, text="⌘V 粘贴   ·   ⌘↩ 保存   ·   Esc 取消",
                 background=panel, foreground=self.c["muted"]).pack(side="left")

        text = tk.Text(dialog, **self._text_kwargs(height=12, wrap="none"))
        text.pack(fill="both", expand=True, padx=14, pady=(0, 2))

        def refresh(_event=None):
            lines = [
                line for line in text.get("1.0", "end").splitlines()
                if line.strip() and not line.strip().startswith("#")
            ]
            counter.configure(text=f"已输入 {len(lines)} 个地址")

        def close():
            dialog.grab_release()
            dialog.destroy()

        def confirm():
            added = self._apply_subscription_text(text.get("1.0", "end"))
            self._note(f"订阅源已保存：新增 {added} 个")
            close()

        self._flat_button(footer, "取消", close).pack(side="right")
        self._flat_button(footer, "保存  ⌘↩", confirm, accent=True).pack(
            side="right", padx=(0, 10))
        self._flat_button(
            footer, "粘贴内容",
            lambda: (self._paste_clipboard(text, replace=True), refresh()),
        ).pack(side="right", padx=(0, 10))

        self._bind_text_menu(text, refresh)
        text.bind("<Command-Return>", lambda _e: (confirm(), "break")[1])
        text.bind("<Control-Return>", lambda _e: (confirm(), "break")[1])
        dialog.bind("<Escape>", lambda _e: close())
        text.focus_set()
        dialog.grab_set()

    def _remove_and_save(self, widget: tk.Listbox, kind: str) -> None:
        selected = widget.curselection()
        if not selected:
            self._note("请先选中要移除的项", warn=True)
            return
        for index in reversed(selected):
            widget.delete(index)
            if kind == "local":
                del self._local_raw[index]
            else:
                del self._subs_raw[index]
        if kind == "local":
            self._save_file_sources()
        else:
            self._save_sub_sources()
        label = "文件源" if kind == "local" else "订阅源"
        self._note(f"{label}已自动保存：移除 {len(selected)} 个")
        self.log("info", f"{label}已自动保存：移除 {len(selected)} 个，当前 {widget.size()} 个")

    def _clear_and_save(self, widget: tk.Listbox, kind: str) -> None:
        label = "文件源" if kind == "local" else "订阅源"
        if widget.size() == 0:
            self._note(f"{label}本来就是空的", warn=True)
            return
        if not messagebox.askyesno("确认清空", f"确定清空全部{label}吗？此操作会立即保存。"):
            return
        widget.delete(0, "end")
        if kind == "local":
            self._local_raw.clear()
            self._save_file_sources()
        else:
            self._subs_raw.clear()
            self._save_sub_sources()
        self._note(f"{label}已清空并自动保存")
        self.log("warn", f"{label}已清空并自动保存")

    # ---------- 设置 ----------
    def _text_lines(self, widget: tk.Text) -> list[str]:
        return [
            line.strip()
            for line in widget.get("1.0", "end").splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]

    def _load_settings_to_ui(self) -> None:
        s = self.config_obj.settings
        self.var_concurrency.set(str(s.get("concurrency", 10)))
        self.var_connect_timeout.set(str(s.get("connect_timeout", 8)))
        self.var_read_timeout.set(str(s.get("read_timeout", 12)))
        self.var_probe_seconds.set(str(s.get("probe_seconds", 3)))
        self.var_min_speed.set(str(s.get("min_speed_kbs", 0)))
        self.var_max_per_channel.set(str(s.get("max_per_channel", 0)))
        self.var_ua.set(str(s.get("user_agent") or ""))
        self.var_ffprobe.set(bool(s.get("ffprobe_enabled", True)))
        self.var_ffprobe_strict.set(bool(s.get("ffprobe_strict", False)))
        self.var_dedupe.set(bool(s.get("dedupe", True)))
        self.var_api_enabled.set(bool(s.get("api_enabled", False)))
        self.var_api_host.set(str(s.get("api_host") or "127.0.0.1"))
        self.var_api_port.set(str(s.get("api_port", 8787)))
        self.var_schedule.set(bool(s.get("schedule_enabled", False)))
        self.var_schedule_mode.set(str(s.get("schedule_mode") or "interval"))
        self.var_schedule_hours.set(str(s.get("schedule_interval_hours", 12)))
        self.var_schedule_time.set(str(s.get("schedule_daily_time") or "03:00"))
        mode = str(s.get("export_sort_mode") or "pinyin")
        self.var_sort_mode.set(SORT_MODE_LABELS.get(mode, SORT_MODE_LABELS["pinyin"]))
        priority = s.get("group_priority")
        if priority is None:
            priority = DEFAULT_SETTINGS["group_priority"]
        if isinstance(priority, str):
            priority = [line for line in priority.splitlines()]
        self.txt_group_priority.delete("1.0", "end")
        self.txt_group_priority.insert("1.0", "\n".join(str(x) for x in (priority or [])))
        for widget, key in (
            (self.txt_black_kw, "blacklist_keywords"),
            (self.txt_black_host, "blacklist_hosts"),
            (self.txt_white_kw, "whitelist_keywords"),
        ):
            widget.delete("1.0", "end")
            widget.insert("1.0", "\n".join(str(x) for x in (s.get(key) or [])))
        self._refresh_settings_status()

    def _refresh_settings_status(self, feedback: str = "") -> None:
        """模块右上角的绿色状态，参考数据源页的数量状态设计."""
        s = self.config_obj.settings
        self.lbl_param_state.configure(
            text=f"并发 {s.get('concurrency', 10)} · 探测 {s.get('probe_seconds', 3)} 秒",
            foreground=self.c["ok"],
        )
        self.lbl_deep_state.configure(
            text="深度校验 {} · 严格模式 {}".format(
                "开" if s.get("ffprobe_enabled") else "关",
                "开" if s.get("ffprobe_strict") else "关",
            ),
            foreground=self.c["ok"],
        )
        self.lbl_filter_state.configure(
            text="排除 {} · 域名 {} · 保留 {}".format(
                len(s.get("blacklist_keywords") or []),
                len(s.get("blacklist_hosts") or []),
                len(s.get("whitelist_keywords") or []),
            ),
            foreground=self.c["ok"],
        )
        mode = str(s.get("export_sort_mode") or "pinyin")
        self.lbl_sort_state.configure(
            text="{} · 置顶 {} 个分组".format(
                SORT_MODE_LABELS.get(mode, SORT_MODE_LABELS["pinyin"]),
                len(s.get("group_priority") or []),
            ),
            foreground=self.c["ok"],
        )
        if feedback:
            self.lbl_settings_hint.configure(text=feedback, foreground=self.c["ok"])

    def _save_settings(self) -> None:
        s = self.config_obj.settings
        try:
            s["concurrency"] = max(1, int(self.var_concurrency.get()))
            s["connect_timeout"] = max(1.0, float(self.var_connect_timeout.get()))
            s["read_timeout"] = max(1.0, float(self.var_read_timeout.get()))
            s["probe_seconds"] = max(0.5, float(self.var_probe_seconds.get()))
            s["min_speed_kbs"] = max(0.0, float(self.var_min_speed.get()))
            s["max_per_channel"] = max(0, int(self.var_max_per_channel.get()))
            s["api_port"] = int(self.var_api_port.get())
        except ValueError as exc:
            messagebox.showwarning("设置无效", f"数值格式有误：{exc}")
            return
        s["user_agent"] = self.var_ua.get().strip()
        s["ffprobe_enabled"] = self.var_ffprobe.get()
        s["ffprobe_strict"] = self.var_ffprobe_strict.get()
        s["dedupe"] = self.var_dedupe.get()
        s["api_enabled"] = self.var_api_enabled.get()
        s["api_host"] = self.var_api_host.get()
        s["schedule_enabled"] = self.var_schedule.get()
        s["schedule_mode"] = self.var_schedule_mode.get()
        try:
            s["schedule_interval_hours"] = max(0.1, float(self.var_schedule_hours.get()))
        except ValueError:
            s["schedule_interval_hours"] = 12
        s["schedule_daily_time"] = self.var_schedule_time.get().strip()
        s["blacklist_keywords"] = self._text_lines(self.txt_black_kw)
        s["blacklist_hosts"] = self._text_lines(self.txt_black_host)
        s["whitelist_keywords"] = self._text_lines(self.txt_white_kw)
        label = self.var_sort_mode.get()
        s["export_sort_mode"] = next(
            (key for key, text in SORT_MODE_LABELS.items() if text == label), "pinyin")
        s["group_priority"] = self._text_lines(self.txt_group_priority)
        self.config_obj.save_settings()
        self.api.host = s["api_host"]
        self.api.port = s["api_port"]
        self.var_api_url.set(self.api.display_url)
        self._refresh_statusbar()
        self._refresh_settings_status("设置已保存")
        self.log("info", "设置已保存（API 端口等改动需重启服务生效）")

    def _restore_defaults(self) -> None:
        if not messagebox.askyesno("恢复默认", "确定要把所有设置恢复为默认值吗？数据源不会被改动。"):
            return
        self.config_obj.settings = copy.deepcopy(DEFAULT_SETTINGS)
        self.config_obj.save_settings()
        self._load_settings_to_ui()
        self._refresh_settings_status("设置已恢复默认")
        self.log("info", "设置已恢复默认")

    def _refresh_ffprobe_label(self) -> None:
        binary = self.config_obj.ffprobe_bin()
        if binary:
            self.lbl_ffprobe.configure(text="ffprobe 已就绪", foreground=self.c["ok"])
            self.var_ffprobe_path.set(f"检测到：{binary}")
        else:
            self.lbl_ffprobe.configure(text="ffprobe 未找到", foreground=self.c["warn"])
            self.var_ffprobe_path.set("未找到 ffprobe，自动降级为纯 HTTP 探测")

    # ---------- 杂项 ----------
    def _refresh_statusbar(self) -> None:
        api_state = f"API {self.api.display_url}" if self.api.running else "API 未启动"
        home = str(self.config_obj.home).replace(str(Path.home()), "~", 1)
        self.lbl_status.configure(text=f"数据目录 {home}   |   {api_state}")

    def _open_dir(self, path: Path) -> None:
        try:
            subprocess.Popen(["open", str(path)])
        except OSError as exc:
            self.log("warn", f"打开目录失败：{exc}")

    def _show_help(self) -> None:
        dialog = self._light_toplevel(self)
        dialog.title("使用说明")
        dialog.geometry("680x600")
        text = tk.Text(dialog, **self._text_kwargs(
            wrap="word", padx=16, pady=12, font=("Menlo", 12)))
        scroll = ttk.Scrollbar(dialog, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=scroll.set)
        text.insert("1.0", HELP_TEXT)
        text.configure(state="disabled")
        text.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

    def _on_close(self) -> None:
        if self.engine and self.engine.running:
            if not messagebox.askyesno("正在运行", "更新任务还在进行，确定要退出吗？"):
                return
            self.engine.stop()
        # 取消尚未触发的定时器，避免窗口关闭后 Tk 报「invalid command name」
        for job in (self._queue_job, self._schedule_job, self._search_job):
            if job:
                try:
                    self.after_cancel(job)
                except (tk.TclError, ValueError):
                    pass
        self.api.stop()
        self.destroy()


def main() -> int:
    app = App()
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
