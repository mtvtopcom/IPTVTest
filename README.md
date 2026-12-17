# IPTVTest · IPTV 直播源测试 / 直播源自动更新工具（macOS 桌面版）

[![Release v1.0.9](https://img.shields.io/badge/Release-v1.0.9-blue)](https://github.com/mtvtopcom/IPTVTest/releases/latest)
[![Platform macOS](https://img.shields.io/badge/platform-macOS-lightgrey)](https://github.com/mtvtopcom/IPTVTest/releases/latest)
[![Python 3](https://img.shields.io/badge/Python-3%20(tkinter)-green)](https://www.python.org/)
[![M3U / TXT / API](https://img.shields.io/badge/output-M3U%20%7C%20TXT%20%7C%20API-orange)](https://github.com/mtvtopcom/IPTVTest#功能特性)

一款 macOS 桌面版 **IPTV 直播源检测与自动更新工具**：自动采集订阅源 / 本地 M3U / 粘贴源 → 解析频道 → HTTP 流探测 + ffmpeg（ffprobe）深度校验测速 → 生成可直接播放的直播源列表，输出 M3U / TXT / JSON，并提供本地 API 订阅地址。

参考 [Guovin/iptv-api](https://github.com/Guovin/iptv-api) 的思路做了简化重写，纯 Python 3 标准库（tkinter GUI），无需第三方依赖；打包版内置静态 ffmpeg / ffprobe。适合需要 **直播源有效性检测、m3u8 校验、直播源测速、IPTV 播放列表整理、失效源清理** 的个人用户。

## 界面截图

**数据源**：文件源 / 订阅源 / 输入源，实时显示各源条数

![数据源页](docs/screenshots/01-sources.png)

**单次运行**：排重更新、全量更新，以及实时「不可用分析」分类统计

![单次运行页](docs/screenshots/02-single-run.png)

**验证结果**：搜索、全列排序、批量重测、按结果导出

![验证结果页](docs/screenshots/03-verify-results.png)

**所有数据源管理**：安装以来导入过的全部数据，验证成功 / 验证失败双子页

![所有数据源管理页](docs/screenshots/04-all-sources.png)

**设置**：检测参数、深度校验、黑白名单、定时更新、本地 API

![设置页](docs/screenshots/05-settings.png)

## 功能特性

- **数据源管理**：文件源（M3U/TXT）、订阅源（自动展开链接列表子订阅）、输入源（粘贴文本），实时显示每个源解析出的条数
- **单次运行**：
  - **排重更新**：只检测「所有数据源管理」中没有的地址，已测过的自动跳过，速度快
  - **全量更新**：对所有源重新完整检测一遍（带二次确认）
  - **不可用分析**：按大分类（HTTP 错误 / 连接超时 / 连接失败 / 格式内容无效 / 规则过滤 / 深度校验失败…）实时统计失败构成
- **验证结果**：本次运行验证成功的源，支持按字段搜索（频道/分组/地址/分辨率/深度校验/来源）、全列正倒序、全选 / 播放 / 复制 / 批量重测 / 删除、按搜索结果导出 M3U / TXT / CSV
- **所有数据源管理**：安装以来导入过的全部数据（按 URL 归并，同址只存一条），分「验证成功 / 验证失败」两个子页，累计成功次数、失败次数、最新状态与最近验证时间；重测只累加不清空
- **输出格式**：`result.m3u`、`result.txt`、`result.json`；内置本地 API（`/m3u` `/txt` `/json` `/api/status`）可直接被播放器或其它设备订阅
- **深度校验**：HTTP 流探测之外，用 ffprobe 抓取分片解析真实分辨率、编码等信息；同时统计延迟、速率

## 快速开始

```bash
# 源码直接运行（macOS，需 tkinter，可用 python.org 官方安装包）
python3 gui.py

# 命令行无界面运行
python3 cli.py

# 自测
python3 selftest.py --deep

# 打包成 .app
bash build_app.sh
```

或直接到 [Releases 页面](https://github.com/mtvtopcom/IPTVTest/releases/latest) 下载 `IPTVTest-macOS-1.0.9.zip`，解压得到 `IPTV直播源测试.app`（内置 ffmpeg，无需 Python 环境）。首次启动若被系统拦截，在「系统设置 → 隐私与安全性」中允许打开。

数据目录：源码运行时为项目目录下的 `config/`、`output/`、`logs/`；打包版为 `~/Library/Application Support/IPTVUpdater/`。可用环境变量 `IPTV_HOME` 重定向。

## 版本号规则

采用 `1.X.X` 语义化版本，主版本固定为 `1`：

- 次版本（第二位）：一批成体系的功能更新，例如 `1.1.0`
- 补丁号（第三位）：小迭代与修复，例如 `1.0.9` → `1.0.10`
- 不再因为一次小改动就跳一个小版本；历史 `v1.N` 已统一折算为 `v1.0.N`

## 目录结构

```
iptv-tool/
├── gui.py            # tkinter 图形界面入口
├── cli.py            # 命令行入口（无界面运行）
├── core/             # 采集 / 解析 / 校验 / 引擎 / 输出 / 本地 API，含 __version__
├── selftest.py       # 自测脚本（python3 selftest.py [--deep]）
├── build_app.sh      # 打包 macOS .app 脚本
├── docs/screenshots/ # 界面截图
├── assets/           # 应用图标（AppIcon.icns、icon.png）
└── bin/              # 静态 ffmpeg / ffprobe（打包时注入，不入库）
```

## 适用场景与关键词

IPTV 直播源检测、直播源自动更新、直播源有效性校验、失效源清理、m3u8 检测、M3U 播放列表生成与整理、直播源测速、频道分组去重、ffprobe 深度校验、HLS 分片探测、黑白名单过滤、定时更新、本地 API 订阅、macOS IPTV 工具、Guovin/iptv-api 简易版。

English keywords: IPTV checker, IPTV playlist validator, m3u8 / HLS stream checker, live TV stream tester, M3U playlist generator, dead link cleanup, stream speed test, ffmpeg ffprobe probe, macOS desktop app, Python tkinter GUI.

> 工具只在本机对你提供的地址做可用性校验，不采集、不转发、不分发任何内容。

## 更新日志

> 历史版本号已按 `1.X.X` 规则统一折算（`v1.N` → `v1.0.N`），每次修改都会在此记录。

### 2026-12-17（v1.0.9）
- **发布**：按 `1.X.X` 规则统一版本号（原 `v1.9` → `v1.0.9`），重建 Release 与安装包；Info.plist、窗口标题、关于弹框同步显示版本号
- **优化**：GitHub About 加入关键词描述与 topics，README 增加界面截图与搜索关键词，提升可发现性
- **清理**：移除未被引用的冗余图标素材（`AppIcon.iconset/`、`icon-source.png`、`logo.jpg`）
- **修复**：不可用分析文字与「清零」按钮重叠；启动日志里的旧按钮名改为「排重更新 / 全量更新」
- 修复：「所有数据源管理」点击「最新状态」表头排序无效（字段名映射错误）
- 改名：「运行」页更名为「单次运行」
- 新增：单次运行页「不可用分析」模块，把失败说明按大分类实时统计并按数量降序展示，可一键清零

### 2026-11-12（v1.0.8）
- 所有数据源管理：重测后的成功/失败结果会计入历史次数（同一条数据按 URL 归并只存一条）
- 「开始更新」改为「全量更新」，点击后二次确认；新增「排重更新」，只测登记簿中没有的数据
- 任何方式的测速都不会清空所有数据源管理，只累加成功/失败次数与最新验证时间

### 2026-11-12（v1.0.7）
- 新增「所有数据源管理」页：安装以来导入过的全部数据，分验证成功/验证失败两个子页，新增验证成功次数、验证失败次数列，支持全列正倒序
- 「验证源管理」更名为「验证结果」
- 数据源页：文件源/订阅源/输入源标题后显示当前条数，每个源后显示该源解析条数

### 2026-11-12（v1.0.6）
- 黑名单/白名单设置中写明分隔符（一行一个）
- 数据源页条数统计展示优化

### 2026-11-12（v1.0.5）
- 右键菜单改为列表上方按钮栏：全选 / 播放 / 复制 / 重测 / 删除
- 列表新增行首「选」勾选列；选中多条时「播放」置灰；「重测」支持批量

### 2026-11-12（v1.0.4）
- 搜索支持按字段过滤（范围下拉：频道/分组/地址/分辨率/深度校验/来源）
- 修复分辨率列排序逻辑（按高×宽数值排序）
- 列表右键菜单：删除 / 重测 / 播放 / 复制

### 2026-11-11（v1.0.3）
- 验证结果页：搜索、按搜索结果导出、清空所有验证数据（二次确认）
- 表头全部支持正/倒序；新增横向滚动条；新增首次/最新验证成功时间列
- 运行页模块样式对齐数据源页；顶部新增「有效源」模块（文件源/订阅源/输入源数量 + 刷新）

### 2026-11-11（v1.0.2）
- 日志目录 `logs` 上移至与 `output` 同级
- 「打开输出目录」移到验证结果页；设置页原位置改为「打开日志目录」
- 设置页各模块说明样式对齐数据源页

### 2026-11-11（v1.0.0）
- 首个版本：数据源 / 运行 / 验证结果 / 设置四大模块
- M3U / TXT / 链接列表自动识别解析，链接列表父→子自动展开
- HTTP 探测 + ffprobe 深度校验（HLS 分片本地探测），分辨率 / 延迟 / 速率统计
- 结果输出 M3U / TXT / JSON / CSV 与本地 API；macOS `.app` 打包脚本与自测脚本

## 免责声明

本项目仅用于个人学习与自用直播源管理，请勿用于商业用途；所检测的直播源版权归原站所有，请只使用自己有权限或合法订阅的源。
