#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""验收脚本 · 便携保温杯展示台。

用法：在 task/ 下运行 python 04-rubric/check.py（从别的目录运行也可以，路径按脚本自身位置解析）。

每条判据一条断言，逐条打印 pass/fail 与实测值；任一条失败即非零退出。
判定环境：无头 Chromium（SwiftShader 软渲染），窗口 1440×900，设备像素比 1，file:// 与本地静态服务各跑一遍。

WebGL 上下文丢失的处理（详见 rubric.md 的「判定环境」）：
  check.py 用 add_init_script 在页面任何脚本之前登记 webglcontextlost 事件，并包住
  WEBGL_lose_context.loseContext，把「页面主动调用」标出来。
  - 页面主动造成的丢失：F5 直接判不达标，不重测。
  - 其它丢失：同一个浏览器进程里最多允许 1 次，且必须在首次加载后的启动窗口（2000 ms）内；
    出现后重载 1 次继续。启动窗口之后的丢失、或同一进程里的第二次丢失：F5 判不达标。
  F5 一行写明丢失次数、发生时刻（相对首次加载的毫秒数）、是否页面主动、重载次数；
  发生过重载的运行，输出与干净运行不同。

脚本不读时钟、不联网（本地静态服务只绑 127.0.0.1 的空闲端口）；干净运行的输出里不含端口、
临时目录路径与时刻，所以同一个仓库在任何目录下跑出来的输出逐字节相同。
"""

import colorsys
import csv
import hashlib
import io
import math
import re
import struct
import subprocess
import sys
import tempfile
import threading
import xml.etree.ElementTree as ET
import zlib
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def _use_utf8(stream):
    try:
        stream.reconfigure(encoding="utf-8", newline="\n")
    except Exception:
        pass


_use_utf8(sys.stdout)
_use_utf8(sys.stderr)

# ---- 路径 -------------------------------------------------------------------
RUBRIC_DIR = Path(__file__).resolve().parent
TASK_DIR = RUBRIC_DIR.parent
REPO_DIR = TASK_DIR.parent
BRIEF_PATH = TASK_DIR / "01-brief" / "需求原文.md"
INPUTS_DIR = TASK_DIR / "02-inputs"
REFERENCE_DIR = TASK_DIR / "03-reference"
CSV_PATH = INPUTS_DIR / "colorways.csv"
SVG_PATH = INPUTS_DIR / "参考图-布局.svg"
INDEX_PATH = REFERENCE_DIR / "index.html"
RUBRIC_PATH = RUBRIC_DIR / "rubric.md"
LICENSE_PATH = TASK_DIR / "05-licenses" / "来源与授权.md"
GEN_DATA_PATH = TASK_DIR / "tools" / "gen_data.py"

EXPECTED_FILES = [
    "README.md",
    ".gitattributes",
    "task/01-brief/需求原文.md",
    "task/02-inputs/colorways.csv",
    "task/02-inputs/参考图-布局.svg",
    "task/03-reference/index.html",
    "task/03-reference/src/scene-data.js",
    "task/03-reference/src/scene.js",
    "task/03-reference/vendor/three.min.js",
    "task/03-reference/vendor/THREE-LICENSE.txt",
    "task/03-reference/README.md",
    "task/04-rubric/rubric.md",
    "task/04-rubric/check.py",
    "task/05-licenses/来源与授权.md",
    "task/tools/gen_data.py",
]

# ---- 需求原文写死的数值（01-brief/需求原文.md）-------------------------------
VIEWPORT = {"width": 1440, "height": 900}
DEVICE_SCALE_FACTOR = 1
PANEL_WIDTH_PX = 320
CAMERA_AZIMUTH_DEG = 35.0
CAMERA_PITCH_DEG = 20.0
CAMERA_DISTANCE = 6.7
CAMERA_FOV_DEG = 35.0
PITCH_MIN_DEG = 5.0
PITCH_MAX_DEG = 80.0
DISTANCE_MIN = 3.2
DISTANCE_MAX = 10.0
ROTATE_DEG_PER_PX = 0.3
ZOOM_PER_100_WHEEL = 1.1
MESH_COUNT = 6
CSV_FIELDS = [
    "colorway_id",
    "name",
    "body_hex",
    "lid_hex",
    "ring_hex",
    "height_mm",
    "diameter_mm",
    "capacity_ml",
]
COLORWAY_IDS = ["cw-01", "cw-02", "cw-03"]
HEIGHT_RANGE = (180, 240)
DIAMETER_RANGE = (66, 78)
CAPACITY_RANGE = (350, 800)
HSL_TOLERANCE = 0.005            # 8 位取整造成的饱和度、明度偏差
HUE_TOLERANCE_DEG = 2.0          # 8 位取整造成的色相偏差
FAMILIES = [
    {"tone": "澄蓝", "body_hue_deg": (200, 216), "ring_hue_deg": (20, 40)},
    {"tone": "陶橙", "body_hue_deg": (16, 30), "ring_hue_deg": (190, 210)},
    {"tone": "蕨绿", "body_hue_deg": (140, 160), "ring_hue_deg": (35, 50)},
]
BODY_SAT_RANGE = (0.38, 0.58)
BODY_LIGHT_RANGE = (0.40, 0.54)
LID_SAT_RANGE = (0.08, 0.18)
LID_LIGHT_RANGE = (0.16, 0.24)
RING_SAT_RANGE = (0.55, 0.75)
RING_LIGHT_RANGE = (0.52, 0.62)
FIXED_COLORS = {"handle": "#2f3338", "base": "#3a3f46", "pedestal": "#a7afba"}
THREE_SHA256 = "8a5f7249903b54d30f79f708699d2fed2d6a1d0741a4cd41377d1f01bb5a2271"
THREE_REVISION = "149"
PART_ORDER = ["body", "lid", "ring", "handle", "base", "pedestal"]
EXPECTED_GEOMETRY = {
    "body": "LatheGeometry",
    "lid": "CylinderGeometry",
    "ring": "CylinderGeometry",
    "handle": "TorusGeometry",
    "base": "CylinderGeometry",
    "pedestal": "CylinderGeometry",
}
EXPECTED_LIGHTS = ["DirectionalLight", "DirectionalLight", "HemisphereLight"]
EXPECTED_R = ["R%d" % i for i in range(1, 8)]
EXPECTED_CRITERIA = ["V1", "V2", "V3", "F1", "F2", "F3", "F4", "F5", "Q1", "Q2", "Q3"]
CRITERION_TITLES = {
    "V1": "首屏布局",
    "V2": "六部件成像",
    "V3": "配色成像",
    "F1": "拖拽旋转",
    "F2": "滚轮缩放",
    "F3": "相机限位",
    "F4": "配色切换",
    "F5": "启动与构建说明",
    "Q1": "面板读数与网格数",
    "Q2": "数据由脚本生成",
    "Q3": "状态出口与相机真值一致",
}
# 需求原文里写死的数值与口径：(所在小节, 文本)。小节为 None 表示全文。
BRIEF_REQUIRED = [
    (None, "自拟委托，不是真实委托脱敏"),
    ("R3 轨道相机", "5°–80°"),
    ("R3 轨道相机", "3.2–10.0"),
    ("R3 轨道相机", "方位角 35°"),
    ("R3 轨道相机", "俯仰角 20°"),
    ("R3 轨道相机", "距离 6.7"),
    ("R3 轨道相机", "window.__SHOWCASE__"),
    ("R3 轨道相机", "cameraObject"),
    ("R3 轨道相机", "sceneObject"),
    ("R5 面板读数", "320 px"),
    ("输入素材", "12812"),
    ("输入素材", ",".join(CSV_FIELDS)),
]
AUTH_PHRASES = [
    "授权委托方用于 AI 模型训练与评测，允许改写加工",
    "样本仅供委托方评测与训练，不转售、不再分发",
]
TOPIC_TERMS = ["产品展示", "Visual Coding 3D 场景", "中等"]

# 像素级判据的阈值
DRAG_DIFF_THRESHOLD = 16          # 任一通道差超过它才算「变了」
DRAG_MIN_CHANGED_PIXELS = 20000   # 拖拽 200 px 后至少这么多像素要变
SILHOUETTE_BAND_PX = 20           # 量剪影高度的竖带半宽（CSS 像素）
SILHOUETTE_TOLERANCE = 0.03       # 剪影高度比值与 1/距离比值的允许偏差

# WebGL 上下文丢失
CONTEXT_STARTUP_WINDOW_MS = 2000
MAX_RELOADS = 1

# ---- 记录与输出 -------------------------------------------------------------
RESULTS = []
FAILURES = 0


def record(kind, cid, title, ok, measured):
    global FAILURES
    ok = bool(ok)
    if not ok:
        FAILURES += 1
    print("[%s %s] %s：%s｜%s" % (kind, cid, title, "PASS" if ok else "FAIL", measured), flush=True)
    RESULTS.append((kind, cid, title, ok, measured))


def first_line(exc):
    text = str(exc).strip()
    return text.splitlines()[0] if text else type(exc).__name__


def clean(text):
    """去掉输出里的随机端口，保证两次运行的输出逐字节相同。"""
    return re.sub(r"127\.0\.0\.1:\d+", "127.0.0.1", str(text))


def guarded(func, *args):
    """跑一条检查；抛异常就记成这一条失败，不让脚本整体崩掉。"""
    try:
        ok, measured = func(*args)
    except RetryContext:
        raise
    except Exception as exc:  # noqa: BLE001
        ok, measured = False, "异常 %s：%s" % (type(exc).__name__, first_line(exc))
    return bool(ok), clean(measured)


def read_text(path):
    try:
        return path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def wrap180(value):
    return ((value + 180.0) % 360.0) - 180.0


# ---- 文档解析 ---------------------------------------------------------------
def parse_brief_mapping(text):
    """需求原文里每个 R 小节末尾的「对应判据：」→ {R编号: [判据编号, ...]}。"""
    mapping = {}
    current = None
    for line in text.splitlines():
        stripped = line.strip()
        head = re.match(r"^#{2,4}\s*R(\d)\b", stripped)
        if head:
            current = "R" + head.group(1)
            mapping.setdefault(current, [])
            continue
        if re.match(r"^#{1,4}\s", stripped):
            current = None
            continue
        item = re.match(r"^-\s*对应判据[：:]\s*(.+?)\s*$", stripped)
        if item and current:
            mapping[current] = re.findall(r"[VFQ]\d", item.group(1))
    return mapping


def parse_rubric(text):
    """rubric.md → ({分组: [判据编号]}, {判据编号: (分组, 判据, 判定办法, 达标条件)}, {R编号: [判据编号]})。"""
    groups = {}
    criteria = {}
    mapping = {}
    group = None
    for line in text.splitlines():
        stripped = line.strip()
        head = re.match(r"^##\s*(视觉|功能|定量)\b", stripped)
        if head:
            group = head.group(1)
            groups.setdefault(group, [])
            continue
        if stripped.startswith("## "):
            group = None
            continue
        if not stripped.startswith("|"):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if group and len(cells) >= 4 and re.fullmatch(r"[VFQ]\d", cells[0]):
            criteria[cells[0]] = (group, cells[1], cells[2], cells[3])
            groups[group].append(cells[0])
            continue
        row = re.match(r"^\|\s*(R\d)\b[^|]*\|\s*([^|]+?)\s*\|$", stripped)
        if row:
            mapping[row.group(1)] = re.findall(r"[VFQ]\d", row.group(2))
    return groups, criteria, mapping


def extract_section(text, heading):
    """取「标题」到下一个同级或更高级标题之间的正文（包含它下面的子小节）。"""
    match = re.search(r"^(#{1,4})\s*%s\s*$" % re.escape(heading), text, re.M)
    if not match:
        return ""
    level = len(match.group(1))
    rest = text[match.end():]
    nxt = re.search(r"^#{1,%d}\s" % level, rest, re.M)
    return rest[: nxt.start()] if nxt else rest


def load_colorways():
    """读 colorways.csv → (行列表, 错误说明)。行里的三个尺寸转成整数。"""
    text = read_text(CSV_PATH)
    if text is None:
        return None, "colorways.csv 读不到"
    try:
        table = [row for row in csv.reader(io.StringIO(text, newline="")) if row]
    except csv.Error as exc:
        return None, "colorways.csv 解析失败：%s" % exc
    if not table:
        return None, "colorways.csv 是空的"
    if table[0] != CSV_FIELDS:
        return None, "colorways.csv 表头不是约定的 8 个字段"
    rows = []
    for raw in table[1:]:
        if len(raw) != len(CSV_FIELDS):
            return None, "colorways.csv 有行的字段数不是 8"
        row = dict(zip(CSV_FIELDS, raw))
        try:
            row["height_mm"] = int(row["height_mm"])
            row["diameter_mm"] = int(row["diameter_mm"])
            row["capacity_ml"] = int(row["capacity_ml"])
        except ValueError:
            return None, "colorways.csv 里的尺寸不是整数"
        rows.append(row)
    return rows, None


# ---- 结构检查（13 项）-------------------------------------------------------
def s01_files():
    missing = [rel for rel in EXPECTED_FILES if not (REPO_DIR / rel).is_file()]
    detail = "：" + "、".join(missing) if missing else ""
    return not missing, "清单 %d 个文件，缺 %d 个%s" % (len(EXPECTED_FILES), len(missing), detail)


def s02_four_parts():
    names = ["01-brief", "02-inputs", "03-reference", "04-rubric"]
    bad = []
    for name in names:
        folder = TASK_DIR / name
        if not folder.is_dir() or not any(folder.iterdir()):
            bad.append(name)
    return not bad, "四部分目录 %d/%d 在位且非空%s" % (
        len(names) - len(bad), len(names), "；缺 " + "、".join(bad) if bad else ""
    )


def s03_coverage():
    brief = read_text(BRIEF_PATH)
    rubric = read_text(RUBRIC_PATH)
    if brief is None or rubric is None:
        return False, "需求原文或 rubric.md 读不到"
    brief_map = parse_brief_mapping(brief)
    _groups, criteria, rubric_map = parse_rubric(rubric)
    problems = []
    for name in sorted(set(brief_map) | set(rubric_map)):
        if name not in EXPECTED_R:
            problems.append("出现 %s" % name)
    for name in EXPECTED_R:
        if name not in brief_map:
            problems.append("需求原文缺 %s" % name)
        elif not brief_map[name]:
            problems.append("需求原文 %s 没有对应判据" % name)
        if name not in rubric_map:
            problems.append("rubric 缺 %s" % name)
        elif brief_map.get(name) != rubric_map[name]:
            problems.append("%s 两边判据不一致" % name)
    for cid in EXPECTED_CRITERIA:
        if cid not in criteria:
            problems.append("rubric 缺判据 %s" % cid)
        elif not any(cid in ids for ids in rubric_map.values()):
            problems.append("判据 %s 没挂到任何 R" % cid)
    ok = not problems
    return ok, "需求原文 %d 条 R、rubric %d 条判据，双向覆盖%s" % (
        len([n for n in brief_map if n in EXPECTED_R]),
        len([c for c in criteria if c in EXPECTED_CRITERIA]),
        "一致" if ok else "，问题：" + "；".join(problems),
    )


def s04_groups():
    rubric = read_text(RUBRIC_PATH)
    if rubric is None:
        return False, "rubric.md 读不到"
    groups, criteria, _mapping = parse_rubric(rubric)
    want = {"视觉": ["V1", "V2", "V3"], "功能": ["F1", "F2", "F3", "F4", "F5"], "定量": ["Q1", "Q2", "Q3"]}
    groups_ok = all(groups.get(name) == ids for name, ids in want.items())
    bad = [
        cid
        for cid, (_group, name, how, condition) in criteria.items()
        if not name or not how or not condition or "是" not in condition or "否" not in condition
    ]
    ok = groups_ok and not bad
    return ok, "视觉 %d / 功能 %d / 定量 %d；缺判定办法或是/否条件 %d 条%s" % (
        len(groups.get("视觉", [])),
        len(groups.get("功能", [])),
        len(groups.get("定量", [])),
        len(bad),
        "：" + "、".join(bad) if bad else "",
    )


def s05_brief_values():
    brief = read_text(BRIEF_PATH)
    if brief is None:
        return False, "需求原文读不到"
    missing = []
    for heading, phrase in BRIEF_REQUIRED:
        scope = brief if heading is None else extract_section(brief, heading)
        if phrase not in scope:
            missing.append("%s：%s" % (heading or "全文", phrase))
    return not missing, "写死的数值与口径 %d/%d 项在位%s" % (
        len(BRIEF_REQUIRED) - len(missing),
        len(BRIEF_REQUIRED),
        "；缺 " + "、".join(missing) if missing else "",
    )


def s06_license_listing():
    doc = read_text(LICENSE_PATH)
    if doc is None:
        return False, "来源与授权.md 读不到"
    problems = []
    total = 0
    for folder in ("02-inputs", "03-reference"):
        base = TASK_DIR / folder
        if not base.is_dir():
            problems.append("缺目录 " + folder)
            continue
        for path in sorted(item for item in base.rglob("*") if item.is_file()):
            total += 1
            rel = path.relative_to(TASK_DIR).as_posix()
            lines = [line for line in doc.splitlines() if rel in line]
            if not lines:
                problems.append("未列出 " + rel)
            elif "vendor/" in rel and not any("0.149.0" in line and "MIT" in line for line in lines):
                problems.append(rel + " 没标版本 0.149.0 或 MIT")
    ok = not problems
    return ok, "02-inputs 与 03-reference 共 %d 个文件，逐项列出%s" % (
        total,
        "，第三方文件标了版本与许可证" if ok else "，问题：" + "；".join(problems),
    )


def s07_authorization():
    doc = read_text(LICENSE_PATH)
    if doc is None:
        return False, "来源与授权.md 读不到"
    missing = [phrase for phrase in AUTH_PHRASES if phrase not in doc]
    return not missing, "授权口径两句话 %d/2 在位%s" % (2 - len(missing), "；缺 " + "；".join(missing) if missing else "")


def s08_topic_title():
    brief = read_text(BRIEF_PATH)
    html = read_text(INDEX_PATH)
    if brief is None or html is None:
        return False, "需求原文或 index.html 读不到"
    section = extract_section(brief, "选题")
    title = re.search(r"<title>(.*?)</title>", html, re.S)
    title_text = title.group(1) if title else ""
    in_brief = [term for term in TOPIC_TERMS if term not in section]
    in_title = [term for term in TOPIC_TERMS if term not in title_text]
    ok = not in_brief and not in_title
    return ok, "场景、题型、难度三项：选题段缺 %d 项，页面标题缺 %d 项" % (len(in_brief), len(in_title))


def s09_vendor(runs):
    path = REFERENCE_DIR / "vendor" / "three.min.js"
    digest = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""
    hash_ok = digest == THREE_SHA256
    license_text = read_text(REFERENCE_DIR / "vendor" / "THREE-LICENSE.txt") or ""
    license_ok = "MIT License" in license_text and "three.js authors" in license_text
    revisions = [run.revision for run in runs]
    revision_ok = all(rev == THREE_REVISION for rev in revisions)
    ok = hash_ok and license_ok and revision_ok
    return ok, "three.min.js sha256 %s；许可证是 MIT 全文：%s；页面加载的 three.js 版本：%s" % (
        "一致" if hash_ok else "不一致",
        "是" if license_ok else "否",
        "、".join("未启动" if rev is None else "r" + str(rev) for rev in revisions),
    )


def s10_no_external():
    html = read_text(INDEX_PATH)
    script = read_text(REFERENCE_DIR / "src" / "scene.js")
    if html is None or script is None:
        return False, "index.html 或 scene.js 读不到"
    icon_ok = '<link rel="icon" href="data:,">' in html
    sources = re.findall(r"<script\b[^>]*\bsrc=\"([^\"]+)\"", html, re.I)
    module = bool(re.search(r"<script\b[^>]*\btype=\"module\"", html, re.I))
    bad_sources = [
        src
        for src in sources
        if re.match(r"^(?:[a-z][a-z0-9+.-]*:)?//", src, re.I) or not (REFERENCE_DIR / src).is_file()
    ]
    urls = len(re.findall(r"https?://", html)) + len(re.findall(r"https?://", script))
    ok = icon_ok and not module and not bad_sources and not urls and len(sources) == 3
    return ok, "经典脚本 %d 个（缺失或外链 %d 个），ES module %s，http(s) 链接 %d 处，图标 data: %s" % (
        len(sources),
        len(bad_sources),
        "有" if module else "无",
        urls,
        "在位" if icon_ok else "缺失",
    )


def s11_encoding():
    problems = []
    for rel in EXPECTED_FILES:
        path = REPO_DIR / rel
        if not path.is_file():
            problems.append(rel + " 缺失")
            continue
        data = path.read_bytes()
        if data.startswith(b"\xef\xbb\xbf"):
            problems.append(rel + " 有 BOM")
        if b"\r" in data:
            problems.append(rel + " 含 CR")
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            problems.append(rel + " 不是 UTF-8")
    ok = not problems
    return ok, "文本文件 %d 个，UTF-8 无 BOM、LF 换行%s" % (
        len(EXPECTED_FILES),
        "全部符合" if ok else "，问题：" + "；".join(problems),
    )


def s12_svg():
    text = read_text(SVG_PATH)
    if text is None:
        return False, "参考图-布局.svg 读不到"
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        return False, "XML 解析失败：%s" % exc
    body = text.replace('xmlns="http://www.w3.org/2000/svg"', "")
    external = len(re.findall(r"https?://", body)) + len(re.findall(r"<image\b", body)) + len(re.findall(r"\bhref=", body))
    texts = len(re.findall(r"<text\b", body))
    view_box = root.get("viewBox")
    ok = root.tag.endswith("svg") and view_box == "0 0 1440 900" and external == 0 and texts >= 10
    return ok, "viewBox=%s，外链 %d 处，文字标注 %d 条" % (view_box, external, texts)


def s13_gitattributes():
    text = read_text(REPO_DIR / ".gitattributes")
    if text is None:
        return False, ".gitattributes 读不到"
    base = "* text=auto eol=lf" in text
    binaries = len(re.findall(r"^\S+\s+binary\s*$", text, re.M))
    return base and binaries > 0, "「* text=auto eol=lf」%s，binary 后缀 %d 条" % ("在位" if base else "缺失", binaries)


# ---- PNG 解码与取样（只用标准库，不依赖 Pillow）------------------------------
def png_size(data):
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        raise ValueError("不是 PNG")
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def decode_png(data, max_row=None):
    """解码 8 位、RGB 或 RGBA、非隔行的 PNG，返回 (宽, 高, 通道数, 行列表)，只解到 max_row 行为止。"""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("不是 PNG")
    pos = 8
    width = height = channels = None
    idat = []
    while pos + 8 <= len(data):
        length = int.from_bytes(data[pos:pos + 4], "big")
        kind = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if kind == b"IHDR":
            width, height, depth, color_type, _comp, _filt, interlace = struct.unpack(">IIBBBBB", chunk)
            if depth != 8 or interlace != 0 or color_type not in (2, 6):
                raise ValueError("不支持的 PNG（位深 %d、颜色类型 %d、隔行 %d）" % (depth, color_type, interlace))
            channels = 3 if color_type == 2 else 4
        elif kind == b"IDAT":
            idat.append(chunk)
        elif kind == b"IEND":
            break
    if width is None or not idat:
        raise ValueError("PNG 缺 IHDR 或 IDAT")
    raw = zlib.decompress(b"".join(idat))
    stride = width * channels
    if len(raw) < height * (1 + stride):
        raise ValueError("PNG 数据不完整")
    last = height - 1 if max_row is None else min(max_row, height - 1)
    rows = []
    prev = bytes(stride)
    offset = 0
    for _ in range(last + 1):
        ftype = raw[offset]
        line = bytearray(raw[offset + 1:offset + 1 + stride])
        offset += 1 + stride
        if ftype == 1:
            for i in range(channels, stride):
                line[i] = (line[i] + line[i - channels]) & 0xFF
        elif ftype == 2:
            line = bytearray((a + b) & 0xFF for a, b in zip(line, prev))
        elif ftype == 3:
            for i in range(stride):
                left = line[i - channels] if i >= channels else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:
            for i in range(stride):
                a = line[i - channels] if i >= channels else 0
                b = prev[i]
                c = prev[i - channels] if i >= channels else 0
                p = a + b - c
                pa = abs(p - a)
                pb = abs(p - b)
                pc = abs(p - c)
                if pa <= pb and pa <= pc:
                    predictor = a
                elif pb <= pc:
                    predictor = b
                else:
                    predictor = c
                line[i] = (line[i] + predictor) & 0xFF
        elif ftype != 0:
            raise ValueError("未知的 PNG 过滤器 %d" % ftype)
        rows.append(line)
        prev = line
    return width, height, channels, rows


def pixel_at(rows, channels, x, y):
    base = x * channels
    row = rows[y]
    return (row[base], row[base + 1], row[base + 2])


def sample_pixels(png, points, scale):
    """对每个取样点（画布 CSS 像素，乘 scale 换算成位图像素）返回 5×5 邻域的平均 (r, g, b)；
    点在画布外返回 None。"""
    scaled = [(int(round(x * scale)), int(round(y * scale))) for x, y in points]
    max_y = max(y for _x, y in scaled)
    width, height, channels, rows = decode_png(png, max_row=max_y + 2)
    result = []
    for ix, iy in scaled:
        if ix < 0 or iy < 0 or ix >= width or iy >= height or iy >= len(rows):
            result.append(None)
            continue
        r = g = b = n = 0
        for yy in range(max(0, iy - 2), min(height, iy + 3)):
            row = rows[yy]
            for xx in range(max(0, ix - 2), min(width, ix + 3)):
                base = xx * channels
                r += row[base]
                g += row[base + 1]
                b += row[base + 2]
                n += 1
        result.append((r / n, g / n, b / n))
    return result


def changed_pixels(png_a, png_b, threshold):
    """两张同尺寸截图里，任一通道差超过 threshold 的像素数。"""
    width_a, height_a, channels_a, rows_a = decode_png(png_a)
    width_b, height_b, channels_b, rows_b = decode_png(png_b)
    if (width_a, height_a, channels_a) != (width_b, height_b, channels_b):
        raise ValueError("两张截图的尺寸不同")
    count = 0
    for row_a, row_b in zip(rows_a, rows_b):
        if row_a == row_b:
            continue
        for base in range(0, width_a * channels_a, channels_a):
            if (
                abs(row_a[base] - row_b[base]) > threshold
                or abs(row_a[base + 1] - row_b[base + 1]) > threshold
                or abs(row_a[base + 2] - row_b[base + 2]) > threshold
            ):
                count += 1
    return count


def luminance(pixel):
    return 0.2126 * pixel[0] + 0.7152 * pixel[1] + 0.0722 * pixel[2]


def silhouette_heights(png, scale, pedestal_point):
    """画布中央竖带（半宽 SILHOUETTE_BAND_PX）里量剪影高度，返回 (杯子高度, 整幅高度)，单位是位图像素。
    整幅剪影 = 最靠上到最靠下的非背景像素；杯子剪影 = 其中亮度低于展台台面取样色一半的像素
    （提环顶到底座底；展台台面、侧面和投影都比它亮，不计入）。"""
    width, height, channels, rows = decode_png(png)
    background = pixel_at(rows, channels, 2, 2)
    px = min(width - 1, max(0, int(round(pedestal_point[0] * scale))))
    py = min(height - 1, max(0, int(round(pedestal_point[1] * scale))))
    dark_limit = 0.5 * luminance(pixel_at(rows, channels, px, py))
    center = width // 2
    half = int(round(SILHOUETTE_BAND_PX * scale))
    columns = range(max(0, center - half), min(width, center + half + 1))
    full_top = full_bottom = cup_top = cup_bottom = None
    for y in range(height):
        row = rows[y]
        for x in columns:
            base = x * channels
            r = row[base]
            g = row[base + 1]
            b = row[base + 2]
            if max(abs(r - background[0]), abs(g - background[1]), abs(b - background[2])) <= 12:
                continue
            if full_top is None:
                full_top = y
            full_bottom = y
            if 0.2126 * r + 0.7152 * g + 0.0722 * b < dark_limit:
                if cup_top is None:
                    cup_top = y
                cup_bottom = y
    full = 0 if full_top is None else full_bottom - full_top + 1
    cup = 0 if cup_top is None else cup_bottom - cup_top + 1
    return cup, full


def hex_to_rgb(value):
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        raise ValueError("颜色 %r 不是 #rrggbb" % value)
    return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))


def hex_to_hsl(value):
    r, g, b = hex_to_rgb(value)
    h, l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    return h * 360.0, s, l


def rgb_distance(pixel, rgb):
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(pixel, rgb)))


def parse_measure(text):
    match = re.fullmatch(r"(\d+)\s*(?:mm|mL)", text.strip())
    return int(match.group(1)) if match else None


# ---- 页面操作 ---------------------------------------------------------------
OUTLET_JS = """() => {
  const s = window.__SHOWCASE__;
  return {
    camera: s.camera, limits: s.limits, colorwayId: s.colorwayId, meshCount: s.meshCount,
    parts: s.parts, lights: s.lights, materials: s.materials, readouts: s.readouts,
    canvas: s.canvas, renderer: s.renderer
  };
}"""

LAYOUT_JS = """() => {
  const de = document.documentElement;
  const c = document.getElementById('view').getBoundingClientRect();
  const p = document.getElementById('panel').getBoundingClientRect();
  return {
    scrollWidth: de.scrollWidth, innerWidth: window.innerWidth, innerHeight: window.innerHeight,
    canvas: [c.left, c.top, c.right, c.bottom], panel: [p.left, p.top, p.right, p.bottom],
    panelWidth: getComputedStyle(document.getElementById('panel')).width
  };
}"""

PANEL_JS = """() => ({
  name: document.getElementById('readout-name').textContent,
  height: document.getElementById('readout-height').textContent,
  diameter: document.getElementById('readout-diameter').textContent,
  capacity: document.getElementById('readout-capacity').textContent,
  pressed: Array.from(document.querySelectorAll('#colorway-buttons .colorway'))
    .map(b => [b.getAttribute('data-colorway-id'), b.getAttribute('aria-pressed')])
})"""

REAL_CAMERA_JS = """() => {
  const s = window.__SHOWCASE__;
  const cam = s.cameraObject;
  return {
    type: cam.type,
    position: cam.position.toArray(),
    target: s.targetObject.toArray(),
    matrixWorld: Array.from(cam.matrixWorld.elements),
    projectionMatrix: Array.from(cam.projectionMatrix.elements)
  };
}"""

REAL_SCENE_JS = """() => {
  const meshes = [];
  const lights = [];
  window.__SHOWCASE__.sceneObject.traverse((o) => {
    if (o.isMesh) {
      meshes.push({
        name: o.name,
        geometry: o.geometry.type,
        material: o.material.type,
        colorHex: '#' + o.material.color.getHexString()
      });
    }
    if (o.isLight) { lights.push({ type: o.type, intensity: o.intensity }); }
  });
  return { meshes: meshes, lights: lights };
}"""


def read_outlet(page):
    return page.evaluate(OUTLET_JS)


def read_panel(page):
    return page.evaluate(PANEL_JS)


def read_real_scene(page):
    return page.evaluate(REAL_SCENE_JS)


def camera_pose(real):
    """从真实相机对象的 position / matrixWorld / projectionMatrix 反算方位角、俯仰角、距离，
    并核对 matrixWorld 的平移、视线方向与视场角。"""
    px, py, pz = real["position"]
    tx, ty, tz = real["target"]
    vx, vy, vz = px - tx, py - ty, pz - tz
    distance = math.sqrt(vx * vx + vy * vy + vz * vz)
    pitch = math.degrees(math.asin(max(-1.0, min(1.0, vy / distance))))
    azimuth = math.degrees(math.atan2(vx, vz)) % 360.0
    m = real["matrixWorld"]
    p = real["projectionMatrix"]
    translation_ok = abs(m[12] - px) <= 1e-9 and abs(m[13] - py) <= 1e-9 and abs(m[14] - pz) <= 1e-9
    # 相机看向自己的 -Z：matrixWorld 第三列（+Z 轴）应与「目标→相机」方向一致，点积为 1 即视线对准目标
    facing = (m[8] * vx + m[9] * vy + m[10] * vz) / distance
    return {
        "type": real["type"],
        "azimuth": azimuth,
        "pitch": pitch,
        "distance": distance,
        "translation_ok": translation_ok,
        "facing": facing,
        "fov": 2.0 * math.degrees(math.atan(1.0 / p[5])),
        "aspect": p[5] / p[0],
    }


def read_real_camera(page):
    return camera_pose(page.evaluate(REAL_CAMERA_JS))


def frames_now(page):
    return page.evaluate("() => window.__SHOWCASE__.renderer.frames")


def wait_frames(page, before):
    """等动作之后的那一帧画完（状态出口的已渲染帧数超过动作之前的值）。"""
    if frames_now(page) > before:
        return
    page.wait_for_function("n => window.__SHOWCASE__.renderer.frames > n", arg=before)


def canvas_box(page):
    box = page.locator("#view").bounding_box()
    if not box:
        raise ValueError("画布 #view 不可见")
    return box["x"], box["y"], box["width"], box["height"]


def drag(page, x0, y0, x1, y1, steps=8):
    page.mouse.move(x0, y0)
    page.mouse.down()
    page.mouse.move(x1, y1, steps=steps)
    page.mouse.up()


def point_of(sample):
    return (sample["x"], sample["y"])


def canvas_scale(png, css_width):
    """位图像素与画布 CSS 像素的比值（设备像素比为 1 时是 1）。"""
    return png_size(png)[0] / float(css_width)


def canvas_png(page, run):
    context_checkpoint(page, run)
    return page.locator("#view").screenshot(type="png")


def pedestal_point(state):
    for part in state["parts"]:
        if part["id"] == "pedestal":
            return point_of(part["sample"])
    raise ValueError("状态出口的 parts 里没有展台")


def collect_colorways(page, run):
    """依次点三个配色按钮，各记一份出口状态、真实场景、面板文本和杯身取样色；最后回到第一个配色。"""
    try:
        buttons = page.locator("#colorway-buttons .colorway")
        count = buttons.count()
        for index in range(count):
            before = frames_now(page)
            buttons.nth(index).click()
            wait_frames(page, before)
            state = read_outlet(page)
            body = next((part for part in state["parts"] if part["id"] == "body"), None)
            pixel = None
            if body:
                png = canvas_png(page, run)
                scale = canvas_scale(png, state["canvas"]["width"])
                pixel = sample_pixels(png, [point_of(body["sample"])], scale)[0]
            run.colorways.append({
                "outlet": state,
                "scene": read_real_scene(page),
                "panel": read_panel(page),
                "body_pixel": pixel,
            })
        if count:
            before = frames_now(page)
            buttons.nth(0).click()
            wait_frames(page, before)
    except RetryContext:
        raise
    except Exception as exc:  # noqa: BLE001
        run.colorway_error = first_line(exc)


# ---- 判据探针（每条返回 (是否达标, 实测值)）----------------------------------
def probe_v1(page):
    info = page.evaluate(LAYOUT_JS)
    canvas = [int(round(v)) for v in info["canvas"]]
    panel = [int(round(v)) for v in info["panel"]]
    inner_w = info["innerWidth"]
    inner_h = info["innerHeight"]

    def inside(rect):
        return rect[0] >= 0 and rect[1] >= 0 and rect[2] <= inner_w and rect[3] <= inner_h

    disjoint = canvas[2] <= panel[0] or panel[2] <= canvas[0] or canvas[3] <= panel[1] or panel[3] <= canvas[1]
    width_ok = info["panelWidth"] == "%dpx" % PANEL_WIDTH_PX
    ok = info["scrollWidth"] <= inner_w and inside(canvas) and inside(panel) and disjoint and width_ok
    measured = "scrollWidth %d/%d，画布 [%d,%d–%d,%d]，面板 [%d,%d–%d,%d]，相交 %s，面板宽 %s" % (
        info["scrollWidth"], inner_w,
        canvas[0], canvas[1], canvas[2], canvas[3],
        panel[0], panel[1], panel[2], panel[3],
        "是" if not disjoint else "否",
        info["panelWidth"],
    )
    return ok, measured


def probe_v2(page, run, state):
    scene = read_real_scene(page)
    meshes = {mesh["name"]: mesh for mesh in scene["meshes"]}
    geometry_ok = len(scene["meshes"]) == MESH_COUNT and all(
        meshes.get(pid, {}).get("geometry") == kind for pid, kind in EXPECTED_GEOMETRY.items()
    )
    material_ok = all(mesh["material"] == "MeshStandardMaterial" for mesh in scene["meshes"])
    lights_ok = sorted(light["type"] for light in scene["lights"]) == EXPECTED_LIGHTS
    parts = {part["id"]: part for part in state["parts"]}
    body = parts.get("body", {})
    if any(pid not in parts for pid in PART_ORDER) or "sampleSideA" not in body or "sampleSideB" not in body:
        return False, "状态出口的 parts 缺部件或取样点"
    width = state["canvas"]["width"]
    height = state["canvas"]["height"]
    rect_ok = all(
        0 <= part["screenRect"]["left"]
        and 0 <= part["screenRect"]["top"]
        and part["screenRect"]["right"] <= width
        and part["screenRect"]["bottom"] <= height
        for part in state["parts"]
    )
    points = [(2, 2)] + [point_of(parts[pid]["sample"]) for pid in PART_ORDER]
    points += [point_of(body["sampleSideA"]), point_of(body["sampleSideB"])]
    png = canvas_png(page, run)
    pixels = sample_pixels(png, points, canvas_scale(png, width))
    background = pixels[0]
    if background is None or len(pixels) != len(points):
        return False, "画布取样失败"
    part_pixels = pixels[1:1 + len(PART_ORDER)]
    diffs = [max(abs(c - b) for c, b in zip(pixel, background)) if pixel else -1 for pixel in part_pixels]
    drawn = sum(1 for diff in diffs if diff >= 20)
    side_gap = abs(luminance(pixels[-2]) - luminance(pixels[-1]))
    ok = geometry_ok and material_ok and lights_ok and rect_ok and drawn == len(PART_ORDER) and side_gap >= 12
    measured = "真实场景网格 %d 个、几何体 %s、材质 %s、灯 %s，包围盒在画布内 %s，取样点非背景 %d/%d（最小通道差 %d），杯身两侧亮度差 %d" % (
        len(scene["meshes"]),
        "6/6" if geometry_ok else "不符",
        "6/6" if material_ok else "不符",
        "1 半球 + 2 平行" if lights_ok else "不符",
        "6/6" if rect_ok else "不符",
        drawn, len(PART_ORDER), min(diffs), int(round(side_gap)),
    )
    return ok, measured


def probe_v3(run, csv_rows):
    if csv_rows is None:
        return False, "colorways.csv 不可用"
    if run.colorway_error:
        return False, "配色切换步骤失败：" + run.colorway_error
    if len(run.colorways) != len(csv_rows):
        return False, "页面配色按钮 %d 个，CSV %d 行" % (len(run.colorways), len(csv_rows))
    targets = [hex_to_rgb(row["body_hex"]) for row in csv_rows]
    pieces = []
    ok = True
    for index, snapshot in enumerate(run.colorways):
        pixel = snapshot["body_pixel"]
        if pixel is None:
            ok = False
            pieces.append("%s 取样失败" % csv_rows[index]["colorway_id"])
            continue
        distances = [rgb_distance(pixel, target) for target in targets]
        hit = min(range(len(distances)), key=lambda i: distances[i]) == index
        ok = ok and hit
        pieces.append("%s 取样 (%d,%d,%d) %s" % (
            csv_rows[index]["colorway_id"],
            int(round(pixel[0])), int(round(pixel[1])), int(round(pixel[2])),
            "离本行 body_hex 最近" if hit else "不是离本行最近",
        ))
    return ok, "；".join(pieces)


def probe_f4(run, csv_rows):
    if csv_rows is None or len(csv_rows) < len(COLORWAY_IDS):
        return False, "colorways.csv 不足三行"
    if run.colorway_error or len(run.colorways) < len(csv_rows):
        return False, "配色切换步骤没跑完" + ("：" + run.colorway_error if run.colorway_error else "")
    pieces = []
    ok = True
    for index, snapshot in enumerate(run.colorways):
        row = csv_rows[index]
        colors = {mesh["name"]: mesh["colorHex"].lower() for mesh in snapshot["scene"]["meshes"]}
        switched = (
            colors.get("body") == row["body_hex"].lower()
            and colors.get("lid") == row["lid_hex"].lower()
            and colors.get("ring") == row["ring_hex"].lower()
        )
        fixed = all(colors.get(pid) == value for pid, value in FIXED_COLORS.items())
        pressed = {cid: value for cid, value in snapshot["panel"]["pressed"]}
        pressed_ok = (
            len(pressed) == len(csv_rows)
            and pressed.get(row["colorway_id"]) == "true"
            and all(value == "false" for cid, value in pressed.items() if cid != row["colorway_id"])
        )
        step_ok = switched and fixed and pressed_ok
        ok = ok and step_ok
        pieces.append("%s %s/%s/%s%s%s%s" % (
            row["colorway_id"], colors.get("body"), colors.get("lid"), colors.get("ring"),
            "" if fixed else "（固定色被改）",
            "" if pressed_ok else "（aria-pressed 不对）",
            "" if step_ok else "（不符）",
        ))
    return ok, "真实材质颜色 body/lid/ring：" + "；".join(pieces)


def probe_f5(page, run):
    context_checkpoint(page, run)
    renderer = read_outlet(page)["renderer"]
    webgl_ok = (not renderer["contextLost"]) and ("WebGL" in renderer["webglVersion"])
    final_losses = [item for item in run.losses if item["load"] == run.load]
    context_ok = webgl_ok and not run.context_fail and not final_losses
    ok = (
        context_ok
        and not run.console_errors
        and not run.page_errors
        and not run.external
        and not run.bad_responses
    )
    loss_text = "上下文丢失 %d 次" % len(run.losses)
    if run.losses:
        loss_text += "（" + "；".join(
            "第 %d 次加载后 %d ms，画布 %s，页面主动 %s" % (
                item["load"], item["t_rel"], item["canvas"], "是" if item["page"] else "否"
            )
            for item in run.losses
        ) + "）"
    reload_text = "重载 %d 次" % run.reloads
    if run.discarded:
        reload_text += "（被丢弃的加载：console error %d 条，未捕获异常 %d 条）" % (
            sum(item["console_errors"] for item in run.discarded),
            sum(item["page_errors"] for item in run.discarded),
        )
    measured = "%s，%s，%s，console error %d，未捕获异常 %d，外部请求 %d，失败响应 %d" % (
        renderer["webglVersion"], loss_text, reload_text,
        len(run.console_errors), len(run.page_errors), len(run.external), len(run.bad_responses),
    )
    if run.context_fail:
        measured += "；不达标：" + run.context_fail
    return ok, measured


def probe_f1(page, run):
    x, y, width, height = canvas_box(page)
    cx = x + width / 2
    cy = y + height / 2
    before = read_real_camera(page)
    before_png = canvas_png(page, run)
    frames = frames_now(page)
    drag(page, cx, cy, cx + 200, cy)
    wait_frames(page, frames)
    after = read_real_camera(page)
    after_png = canvas_png(page, run)
    run.png_after_drag = after_png
    delta = wrap180(after["azimuth"] - before["azimuth"])
    expected = -200 * ROTATE_DEG_PER_PX
    pitch_delta = after["pitch"] - before["pitch"]
    changed = changed_pixels(before_png, after_png, DRAG_DIFF_THRESHOLD)
    ok = (
        abs(delta - expected) <= 0.5
        and abs(pitch_delta) <= 0.01
        and changed >= DRAG_MIN_CHANGED_PIXELS
        and after["translation_ok"]
        and after["facing"] >= 1 - 1e-9
    )
    measured = "真实相机方位角 %.2f°→%.2f°（改变 %+.2f°，应为 %+.1f°），俯仰角改变 %+.3f°，画面变化像素 %d（下限 %d）" % (
        before["azimuth"], after["azimuth"], delta, expected, pitch_delta, changed, DRAG_MIN_CHANGED_PIXELS,
    )
    return ok, measured


def probe_f2(page, run):
    x, y, width, height = canvas_box(page)
    before_state = read_outlet(page)
    before = read_real_camera(page)
    before_png = run.png_after_drag if run.png_after_drag is not None else canvas_png(page, run)
    frames = frames_now(page)
    page.mouse.move(x + width / 2, y + height / 2)
    page.mouse.wheel(0, 300)
    wait_frames(page, frames)
    after_state = read_outlet(page)
    after = read_real_camera(page)
    after_png = canvas_png(page, run)
    ratio = after["distance"] / before["distance"]
    expected = ZOOM_PER_100_WHEEL ** 3
    still = abs(wrap180(after["azimuth"] - before["azimuth"])) <= 1e-6 and abs(after["pitch"] - before["pitch"]) <= 1e-6
    cup_before, full_before = silhouette_heights(
        before_png, canvas_scale(before_png, before_state["canvas"]["width"]), pedestal_point(before_state)
    )
    cup_after, full_after = silhouette_heights(
        after_png, canvas_scale(after_png, after_state["canvas"]["width"]), pedestal_point(after_state)
    )
    target = 1.0 / expected          # 需求原文写死的 1/1.331，不跟着实测距离走
    height_ratio = (cup_after / cup_before) if cup_before else 0.0
    deviation = (height_ratio - target) / target if target else -1.0
    ok = (
        abs(ratio - expected) <= 0.001
        and still
        and cup_before > 0
        and abs(deviation) <= SILHOUETTE_TOLERANCE
        and after["translation_ok"]
        and after["facing"] >= 1 - 1e-9
    )
    measured = "真实相机距离 %.3f→%.3f（×%.3f，应为 ×%.3f），方位角与俯仰角%s；杯子剪影高 %d→%d px（比值 %.3f，1/1.331 = %.3f，偏差 %+.1f%%）；连展台的整幅剪影 %d→%d px" % (
        before["distance"], after["distance"], ratio, expected, "不变" if still else "变了",
        cup_before, cup_after, height_ratio, target, deviation * 100.0, full_before, full_after,
    )
    return ok, measured


def probe_f3(page, run):
    x, y, width, height = canvas_box(page)
    cx = x + width / 2
    cy = y + height / 2
    pitches = []
    distances = []
    aligned = True

    def snapshot():
        nonlocal aligned
        camera = read_real_camera(page)
        pitches.append(camera["pitch"])
        distances.append(camera["distance"])
        aligned = aligned and camera["translation_ok"] and camera["facing"] >= 1 - 1e-9

    snapshot()
    for _ in range(5):
        frames = frames_now(page)
        drag(page, cx, cy - 300, cx, cy + 300, steps=6)
        wait_frames(page, frames)
        snapshot()
    for _ in range(5):
        frames = frames_now(page)
        drag(page, cx, cy + 300, cx, cy - 300, steps=6)
        wait_frames(page, frames)
        snapshot()
    page.mouse.move(cx, cy)
    for _ in range(20):
        frames = frames_now(page)
        page.mouse.wheel(0, 1000)
        wait_frames(page, frames)
        snapshot()
    for _ in range(30):
        frames = frames_now(page)
        page.mouse.wheel(0, -1000)
        wait_frames(page, frames)
        snapshot()

    tolerance = 1e-6
    out_of_bounds = sum(1 for p in pitches if p < PITCH_MIN_DEG - tolerance or p > PITCH_MAX_DEG + tolerance)
    out_of_bounds += sum(1 for d in distances if d < DISTANCE_MIN - tolerance or d > DISTANCE_MAX + tolerance)
    reached = (
        abs(max(pitches) - PITCH_MAX_DEG) <= tolerance
        and abs(min(pitches) - PITCH_MIN_DEG) <= tolerance
        and abs(max(distances) - DISTANCE_MAX) <= tolerance
        and abs(min(distances) - DISTANCE_MIN) <= tolerance
    )
    ok = out_of_bounds == 0 and reached and aligned
    measured = "真实相机俯仰角 %.1f°–%.1f°，距离 %.1f–%.1f，越界 %d 次，限位%s，视线%s" % (
        min(pitches), max(pitches), min(distances), max(distances), out_of_bounds,
        "到位" if reached else "没到", "始终对准目标" if aligned else "有偏离",
    )
    return ok, measured


def probe_q1(page, run, csv_rows):
    if csv_rows is None:
        return False, "colorways.csv 不可用"
    if run.colorway_error or not run.colorways:
        return False, "配色切换步骤失败" + ("：" + run.colorway_error if run.colorway_error else "")
    mesh_count = len(read_real_scene(page)["meshes"])
    ok = len(run.colorways) == len(csv_rows) and mesh_count == MESH_COUNT
    pieces = []
    for index, snapshot in enumerate(run.colorways):
        if index >= len(csv_rows):
            break
        row = csv_rows[index]
        panel = snapshot["panel"]
        row_ok = (
            panel["name"] == row["name"]
            and parse_measure(panel["height"]) == row["height_mm"]
            and parse_measure(panel["diameter"]) == row["diameter_mm"]
            and parse_measure(panel["capacity"]) == row["capacity_ml"]
        )
        ok = ok and row_ok
        pieces.append("%s %s %s / %s / %s%s" % (
            row["colorway_id"], panel["name"], panel["height"], panel["diameter"], panel["capacity"],
            "" if row_ok else "（与 CSV 不符）",
        ))
    return ok, "；".join(pieces) + "；真实场景网格数 %d" % mesh_count


def probe_q3(page, run):
    tolerance = 1e-6
    state = run.initial_state
    initial = run.initial_real
    camera = state["camera"]
    limits = state["limits"]
    initial_match = (
        abs(initial["distance"] - camera["distance"]) <= tolerance
        and abs(initial["pitch"] - camera["pitchDeg"]) <= tolerance
        and abs(wrap180(initial["azimuth"] - camera["azimuthDeg"])) <= tolerance
    )
    initial_pose = (
        abs(initial["azimuth"] - CAMERA_AZIMUTH_DEG) <= tolerance
        and abs(initial["pitch"] - CAMERA_PITCH_DEG) <= tolerance
        and abs(initial["distance"] - CAMERA_DISTANCE) <= tolerance
    )
    limits_ok = (
        limits["pitchMinDeg"] == PITCH_MIN_DEG
        and limits["pitchMaxDeg"] == PITCH_MAX_DEG
        and limits["distanceMin"] == DISTANCE_MIN
        and limits["distanceMax"] == DISTANCE_MAX
    )
    fields = page.evaluate(
        "() => { const s = window.__SHOWCASE__; try { s.meshCount = 99; s.colorwayId = 'x'; } catch (e) {}"
        " return [s.meshCount, s.colorwayId]; }"
    )
    fields_readonly = fields == [state["meshCount"], state["colorwayId"]]
    replaced = page.evaluate(
        "() => { const before = window.__SHOWCASE__; let threw = false;"
        " try { (function () { 'use strict'; window.__SHOWCASE__ = { fake: 1 }; })(); } catch (e) { threw = true; }"
        " return before === window.__SHOWCASE__; }"
    )
    # 拖拽、滚轮、限位都跑完之后，再核对一次：出口与真实相机仍要一致
    final_state = read_outlet(page)
    final = read_real_camera(page)
    final_camera = final_state["camera"]
    final_match = (
        abs(final["distance"] - final_camera["distance"]) <= tolerance
        and abs(final["pitch"] - final_camera["pitchDeg"]) <= tolerance
        and abs(wrap180(final["azimuth"] - final_camera["azimuthDeg"])) <= tolerance
    )
    matrix_ok = final["translation_ok"] and final["facing"] >= 1 - 1e-9
    aspect = final_state["canvas"]["width"] / final_state["canvas"]["height"]
    projection_ok = abs(final["fov"] - CAMERA_FOV_DEG) <= tolerance and abs(final["aspect"] - aspect) <= tolerance
    ok = (
        initial_match and initial_pose and limits_ok
        and final_match and matrix_ok and projection_ok
        and fields_readonly and replaced
    )
    measured = "初始：真实相机 %.2f°、%.2f°、%.3f，出口 %.2f°、%.2f°、%.3f；结束：真实相机 %.2f°、%.2f°、%.3f，出口 %.2f°、%.2f°、%.3f；视场角 %.1f°；视线%s；限位 %.1f°–%.1f°、%.1f–%.1f；字段%s，window.__SHOWCASE__ %s" % (
        initial["azimuth"], initial["pitch"], initial["distance"],
        camera["azimuthDeg"], camera["pitchDeg"], camera["distance"],
        final["azimuth"], final["pitch"], final["distance"],
        final_camera["azimuthDeg"], final_camera["pitchDeg"], final_camera["distance"],
        final["fov"],
        "对准目标" if matrix_ok else "没对准目标",
        limits["pitchMinDeg"], limits["pitchMaxDeg"], limits["distanceMin"], limits["distanceMax"],
        "只读" if fields_readonly else "可被改写",
        "不可替换" if replaced else "可被替换",
    )
    return ok, measured


def q2_data_generated():
    text = read_text(CSV_PATH)
    if text is None:
        return False, "colorways.csv 读不到"
    table = [row for row in csv.reader(io.StringIO(text, newline="")) if row]
    header = table[0] if table else []
    body = table[1:]
    problems = []
    format_problems = problems
    if header != CSV_FIELDS:
        problems.append("表头不符")
    if len(body) != len(COLORWAY_IDS):
        problems.append("数据行 %d 行" % len(body))
    if [row[0] for row in body if row] != COLORWAY_IDS:
        problems.append("colorway_id 不是依次 cw-01、cw-02、cw-03")
    for row in body:
        if len(row) != len(CSV_FIELDS):
            problems.append("有行的字段数不是 8")
            continue
        try:
            height = int(row[5])
            diameter = int(row[6])
            capacity = int(row[7])
        except ValueError:
            problems.append("尺寸不是整数")
            continue
        if not HEIGHT_RANGE[0] <= height <= HEIGHT_RANGE[1]:
            problems.append("高度 %d 越界" % height)
        if not DIAMETER_RANGE[0] <= diameter <= DIAMETER_RANGE[1]:
            problems.append("直径 %d 越界" % diameter)
        if not CAPACITY_RANGE[0] <= capacity <= CAPACITY_RANGE[1]:
            problems.append("容量 %d 越界" % capacity)
        for value in row[2:5]:
            if not re.fullmatch(r"#[0-9a-f]{6}", value):
                problems.append("颜色 %s 不是 #rrggbb" % value)
    hsl_problems = []
    for index, row in enumerate(body):
        if len(row) != len(CSV_FIELDS) or index >= len(FAMILIES):
            continue
        family = FAMILIES[index]
        specs = [
            ("杯身", row[2], family["body_hue_deg"], BODY_SAT_RANGE, BODY_LIGHT_RANGE),
            ("杯盖", row[3], family["body_hue_deg"], LID_SAT_RANGE, LID_LIGHT_RANGE),
            ("密封圈", row[4], family["ring_hue_deg"], RING_SAT_RANGE, RING_LIGHT_RANGE),
        ]
        for label, value, hue_range, sat_range, light_range in specs:
            if not re.fullmatch(r"#[0-9a-f]{6}", value):
                continue
            hue, sat, light = hex_to_hsl(value)
            if not hue_range[0] - HUE_TOLERANCE_DEG <= hue <= hue_range[1] + HUE_TOLERANCE_DEG:
                hsl_problems.append("%s %s 色相 %.1f°" % (row[0], label, hue))
            if not sat_range[0] - HSL_TOLERANCE <= sat <= sat_range[1] + HSL_TOLERANCE:
                hsl_problems.append("%s %s 饱和度 %.3f" % (row[0], label, sat))
            if not light_range[0] - HSL_TOLERANCE <= light <= light_range[1] + HSL_TOLERANCE:
                hsl_problems.append("%s %s 明度 %.4f" % (row[0], label, light))
    regen_problems = []
    regenerated = {}
    if not GEN_DATA_PATH.is_file():
        regen_problems.append("tools/gen_data.py 读不到")
    else:
        with tempfile.TemporaryDirectory(prefix="showcase-gen-") as tmp:
            proc = subprocess.run(
                [sys.executable, str(GEN_DATA_PATH), "--out", tmp],
                capture_output=True,
            )
            if proc.returncode != 0:
                regen_problems.append("生成脚本退出码 %d" % proc.returncode)
            else:
                for rel in ("02-inputs/colorways.csv", "03-reference/src/scene-data.js"):
                    repo_file = TASK_DIR / rel
                    new_file = Path(tmp) / rel
                    if not repo_file.is_file() or not new_file.is_file():
                        regen_problems.append(rel + " 读不到")
                    elif repo_file.read_bytes() != new_file.read_bytes():
                        regen_problems.append(rel + " 与重跑结果不一致")
                    else:
                        regenerated[rel] = hashlib.sha256(new_file.read_bytes()).hexdigest()[:12]
    problems = format_problems + hsl_problems + regen_problems
    ok = not problems
    measured = "表头%s，%d 行，字段与取值范围问题 %d 个，HSL 越界 %d 处；重跑比对：colorways.csv %s，scene-data.js %s" % (
        "逐字一致" if header == CSV_FIELDS else "不符",
        len(body),
        len(format_problems),
        len(hsl_problems),
        ("一致 " + regenerated["02-inputs/colorways.csv"]) if "02-inputs/colorways.csv" in regenerated else "不一致",
        ("一致 " + regenerated["03-reference/src/scene-data.js"]) if "03-reference/src/scene-data.js" in regenerated else "不一致",
    )
    if problems:
        measured += "；问题：" + "；".join(problems)
    return ok, measured


# ---- WebGL 上下文丢失的登记与规则 --------------------------------------------
CONTEXT_INIT_SCRIPT = """(() => {
  const state = { origin: performance.timeOrigin, losses: [], pendingPage: false };
  Object.defineProperty(window, '__CTX__', { value: state, writable: false, configurable: false });
  const wrap = (proto) => {
    if (!proto || typeof proto.getExtension !== 'function') { return; }
    const original = proto.getExtension;
    proto.getExtension = function (name) {
      const ext = original.call(this, name);
      if (name !== 'WEBGL_lose_context' || !ext || typeof ext.loseContext !== 'function') { return ext; }
      const lose = ext.loseContext;
      const marked = function () { state.pendingPage = true; return lose.apply(ext, arguments); };
      try { ext.loseContext = marked; } catch (error) { /* 只读，走下面的包装对象 */ }
      if (ext.loseContext === marked) { return ext; }
      return {
        loseContext: marked,
        restoreContext: function () { return ext.restoreContext.apply(ext, arguments); }
      };
    };
  };
  wrap(window.WebGLRenderingContext && window.WebGLRenderingContext.prototype);
  wrap(window.WebGL2RenderingContext && window.WebGL2RenderingContext.prototype);
  window.addEventListener('webglcontextlost', (event) => {
    const target = event.target;
    state.losses.push({
      t: Math.round(performance.now()),
      canvas: (target && (target.id || target.tagName)) || '?',
      page: state.pendingPage
    });
    state.pendingPage = false;
  }, true);
})()"""


class RetryContext(Exception):
    """允许的那一次上下文丢失：重载页面再测。"""


def collect_losses(page, run):
    data = page.evaluate("() => ({ origin: window.__CTX__.origin, losses: window.__CTX__.losses })")
    if run.first_origin is None:
        run.first_origin = data["origin"]
    for record in data["losses"][run.load_seen:]:
        run.losses.append({
            "load": run.load,
            "t_rel": int(round(data["origin"] - run.first_origin + record["t"])),
            "canvas": record["canvas"],
            "page": bool(record["page"]),
        })
    run.load_seen = len(data["losses"])


def context_verdict(run):
    """按规则给本进程里已发生的上下文丢失定性：ok / retry（重载一次）/ fail（F5 不达标）。"""
    losses = run.losses
    if not losses:
        return "ok", ""
    if any(item["page"] for item in losses):
        return "fail", "页面主动调用了 loseContext"
    if len(losses) > 1:
        return "fail", "同一浏览器进程里第 %d 次丢失" % len(losses)
    if losses[0]["load"] != run.load:
        return "ok", ""          # 那一次已用掉的重载额度属于前一次加载，本次加载没有新丢失
    if losses[0]["t_rel"] > CONTEXT_STARTUP_WINDOW_MS:
        return "fail", "丢失发生在启动窗口（%d ms）之后" % CONTEXT_STARTUP_WINDOW_MS
    return "retry", "启动窗口内的环境丢失"


def context_checkpoint(page, run):
    """登记新出现的上下文丢失；允许的那一次抛 RetryContext，其余违规记进 run.context_fail。"""
    collect_losses(page, run)
    verdict, reason = context_verdict(run)
    if verdict == "retry":
        raise RetryContext(reason)
    if verdict == "fail" and not run.context_fail:
        run.context_fail = reason


# ---- 浏览器运行 -------------------------------------------------------------
class Run:
    def __init__(self, mode):
        self.mode = mode
        self.label = "file://" if mode == "file" else "http"
        self.ready = False
        self.reason = "未启动"
        self.revision = None
        self.csv_rows = None
        self.console_errors = []
        self.page_errors = []
        self.external = []
        self.bad_responses = []
        self.colorways = []
        self.colorway_error = None
        self.results = {}
        self.png_after_drag = None
        self.initial_state = None
        self.initial_real = None
        # 上下文丢失
        self.load = 0
        self.load_seen = 0
        self.first_origin = None
        self.losses = []
        self.reloads = 0
        self.discarded = []
        self.context_fail = ""

    def reset_load(self):
        del self.console_errors[:]
        del self.page_errors[:]
        del self.external[:]
        del self.bad_responses[:]
        self.results.clear()
        self.colorways.clear()
        self.colorway_error = None
        self.revision = None
        self.png_after_drag = None
        self.initial_state = None
        self.initial_real = None
        self.load_seen = 0
        self.load += 1


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002 - 不往 stderr 写访问日志
        pass


def is_external(url, mode, origin):
    scheme = url.split(":", 1)[0].lower()
    if scheme in ("data", "blob", "about"):
        return False
    if mode == "file":
        return scheme != "file"
    return not url.startswith(origin)


READY_JS = "() => !!(window.__SHOWCASE__ && window.__SHOWCASE__.renderer.frames >= 1)"


def exercise_page(page, run):
    state = read_outlet(page)
    run.initial_state = state
    run.initial_real = read_real_camera(page)
    run.revision = state["renderer"]["threeRevision"]
    run.results["V1"] = guarded(probe_v1, page)
    run.results["V2"] = guarded(probe_v2, page, run, state)
    collect_colorways(page, run)
    run.results["V3"] = guarded(probe_v3, run, run.csv_rows)
    run.results["F4"] = guarded(probe_f4, run, run.csv_rows)
    run.results["Q1"] = guarded(probe_q1, page, run, run.csv_rows)
    run.results["F1"] = guarded(probe_f1, page, run)
    run.results["F2"] = guarded(probe_f2, page, run)
    run.results["F3"] = guarded(probe_f3, page, run)
    run.results["Q3"] = guarded(probe_q3, page, run)
    run.results["F5"] = guarded(probe_f5, page, run)


def run_browser(mode, csv_rows):
    run = Run(mode)
    run.csv_rows = csv_rows
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        run.reason = "未安装 Playwright（pip install playwright，再 playwright install chromium）"
        return run

    server = None
    origin = None
    if mode == "http":
        handler = partial(QuietHandler, directory=str(REFERENCE_DIR))
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        origin = "http://127.0.0.1:%d/" % server.server_address[1]
        threading.Thread(target=server.serve_forever, daemon=True).start()

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                headless=True,
                args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader"],
            )
            try:
                context = browser.new_context(
                    viewport=dict(VIEWPORT),
                    device_scale_factor=DEVICE_SCALE_FACTOR,
                )
                page = context.new_page()
                page.set_default_timeout(30000)
                page.add_init_script(CONTEXT_INIT_SCRIPT)
                page.on("console", lambda m: run.console_errors.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e: run.page_errors.append(str(e)))
                page.on("request", lambda r: run.external.append(r.url) if is_external(r.url, mode, origin) else None)
                page.on("response", lambda r: run.bad_responses.append(r.status) if r.status >= 400 else None)
                url = INDEX_PATH.as_uri() if mode == "file" else origin + "index.html"
                while True:
                    run.reset_load()
                    run.ready = False
                    try:
                        if run.load == 1:
                            page.goto(url, wait_until="load")
                        else:
                            page.reload(wait_until="load")
                        page.wait_for_function(READY_JS)
                        run.ready = True
                        run.reason = ""
                        exercise_page(page, run)
                    except RetryContext as exc:
                        run.discarded.append({
                            "reason": first_line(exc),
                            "console_errors": len(run.console_errors),
                            "page_errors": len(run.page_errors),
                        })
                        run.reloads += 1
                        if run.reloads > MAX_RELOADS:
                            run.context_fail = "重载之后再次丢失"
                            break
                        continue
                    except Exception as exc:  # noqa: BLE001
                        run.reason = clean("页面未就绪：" + first_line(exc))
                    break
            finally:
                browser.close()
    except Exception as exc:  # noqa: BLE001
        run.ready = False
        run.reason = clean("浏览器启动或运行失败：" + first_line(exc))
    finally:
        if server is not None:
            server.shutdown()
            server.server_close()
    return run


# ---- 汇总 -------------------------------------------------------------------
def readme_sections_ok():
    text = read_text(REFERENCE_DIR / "README.md") or ""
    return bool(re.search(r"^##\s*启动\s*$", text, re.M)) and bool(re.search(r"^##\s*构建说明\s*$", text, re.M))


def criterion(cid, runs):
    if cid == "Q2":
        ok, measured = guarded(q2_data_generated)
        record("判据", cid, CRITERION_TITLES[cid], ok, measured)
        return
    readme_ok = readme_sections_ok() if cid == "F5" else None
    pieces = []
    ok = True
    for run in runs:
        if not run.ready:
            pieces.append("%s：%s" % (run.label, run.reason))
            ok = False
            continue
        passed, measured = run.results.get(cid, (False, "未执行"))
        ok = ok and passed
        pieces.append("%s：%s" % (run.label, measured))
    if cid == "F5":
        ok = ok and readme_ok
        pieces.append("README「启动」「构建说明」两节：%s" % ("齐" if readme_ok else "缺"))
    record("判据", cid, CRITERION_TITLES[cid], ok, "；".join(pieces))


def main():
    csv_rows, _error = load_colorways()
    runs = [run_browser("file", csv_rows), run_browser("http", csv_rows)]

    structural = [
        ("S01", "文件清单齐全", s01_files, ()),
        ("S02", "四部分目录齐全", s02_four_parts, ()),
        ("S03", "R1–R7 与 rubric 双向覆盖", s03_coverage, ()),
        ("S04", "rubric 分组与是/否条件", s04_groups, ()),
        ("S05", "需求原文写死数值", s05_brief_values, ()),
        ("S06", "来源与授权逐项列出", s06_license_listing, ()),
        ("S07", "授权口径", s07_authorization, ()),
        ("S08", "选题段与页面标题一致", s08_topic_title, ()),
        ("S09", "第三方文件与 three.js 版本", s09_vendor, (runs,)),
        ("S10", "零外链与经典脚本", s10_no_external, ()),
        ("S11", "文本编码与换行", s11_encoding, ()),
        ("S12", "参考图 SVG", s12_svg, ()),
        ("S13", "仓库根 .gitattributes", s13_gitattributes, ()),
    ]
    for cid, title, func, args in structural:
        ok, measured = guarded(func, *args)
        record("结构", cid, title, ok, measured)

    for cid in EXPECTED_CRITERIA:
        criterion(cid, runs)

    structural_count = len(structural)
    criterion_count = len(EXPECTED_CRITERIA)
    print(
        "合计：结构检查 %d 项，判据 %d 条，断言 %d 次，失败 %d 项"
        % (structural_count, criterion_count, structural_count + criterion_count, FAILURES),
        flush=True,
    )
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
