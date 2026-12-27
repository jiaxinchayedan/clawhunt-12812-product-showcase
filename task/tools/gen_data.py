#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 02-inputs/colorways.csv 与 03-reference/src/scene-data.js。

用法（在 task/ 目录下）：
    python tools/gen_data.py                 # 写到 task/ 下
    python tools/gen_data.py --out <目录>    # 写到 <目录>/02-inputs/colorways.csv
                                             # 与 <目录>/03-reference/src/scene-data.js

固定种子与取值范围
------------------
下面「取值范围」一节的每一项都会影响生成结果；除种子外，改动任何一项都要同步改
01-brief/需求原文.md 与 04-rubric/rubric.md 里写死的口径。随机数只用
random.Random(SEED).random()，不依赖 shuffle / sample / randint，
所以同一个种子在不同 Python 版本上生成的文件逐字节相同。

    种子        SEED = 12812
    行数        3 行（三个配色），按容量从小到大排，colorway_id 依次 cw-01、cw-02、cw-03
    高度        height_mm    180–240 的整数
    直径        diameter_mm  66–78 的整数
    填充率      fill         0.60–0.68，保留两位小数
    容量        capacity_ml  = round10(pi * (diameter_mm/2)^2 * height_mm * fill / 1000)
                             取 10 的倍数，必须落在 350–800
    杯身颜色    body_hex     色相取所属色系的窗口，饱和度 0.38–0.58，明度 0.40–0.54
    杯盖颜色    lid_hex      色相取所属色系的窗口，饱和度 0.08–0.18，明度 0.16–0.24
    密封圈颜色  ring_hex     色相取所属色系的撞色窗口，饱和度 0.55–0.75，明度 0.52–0.62
    配色名称    name         = 色系词 + "·" + 意象词；意象词从 3 个里不重复抽 3 个，顺序由种子决定

三个色系按行顺序固定：澄蓝（色相 200–216，撞色 20–40）、
陶橙（色相 16–30，撞色 190–210）、蕨绿（色相 140–160，撞色 35–50）。

配色名称、颜色与尺寸全部是虚构的，不对应任何真实产品或品牌。
"""

import argparse
import colorsys
import json
import math
import random
import sys
from pathlib import Path

SEED = 12812
ROW_COUNT = 3

# ---- 取值范围 -------------------------------------------------------------
HEIGHT_MM_RANGE = (180, 240)
DIAMETER_MM_RANGE = (66, 78)
FILL_RANGE = (0.60, 0.68)
CAPACITY_ML_RANGE = (350, 800)
CAPACITY_STEP_ML = 10

BODY_SAT_RANGE = (0.38, 0.58)
BODY_LIGHT_RANGE = (0.40, 0.54)
LID_SAT_RANGE = (0.08, 0.18)
LID_LIGHT_RANGE = (0.16, 0.24)
RING_SAT_RANGE = (0.55, 0.75)
RING_LIGHT_RANGE = (0.52, 0.62)

FAMILIES = [
    {"tone": "澄蓝", "body_hue_deg": (200, 216), "ring_hue_deg": (20, 40)},
    {"tone": "陶橙", "body_hue_deg": (16, 30), "ring_hue_deg": (190, 210)},
    {"tone": "蕨绿", "body_hue_deg": (140, 160), "ring_hue_deg": (35, 50)},
]
MOTIFS = ["雨后", "霜降", "汐光"]

FIELDS = [
    "colorway_id",
    "name",
    "body_hex",
    "lid_hex",
    "ring_hex",
    "height_mm",
    "diameter_mm",
    "capacity_ml",
]

CSV_REL = Path("02-inputs") / "colorways.csv"
JS_REL = Path("03-reference") / "src" / "scene-data.js"


def draw_int(rng, lo, hi):
    """闭区间 [lo, hi] 里的整数，只用 random()。"""
    return min(lo + int(rng.random() * (hi - lo + 1)), hi)


def draw_float(rng, lo, hi, digits=2):
    """闭区间 [lo, hi] 里的小数，四舍五入到 digits 位。"""
    return round(lo + rng.random() * (hi - lo), digits)


def hsl_hex(hue_deg, sat, light):
    """HSL（度、0–1、0–1）转 #rrggbb。"""
    r, g, b = colorsys.hls_to_rgb((hue_deg % 360) / 360.0, light, sat)
    return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))


def build_colorways():
    rng = random.Random(SEED)

    # 1) 先抽三组尺寸，换算容量，再按容量从小到大排序。
    sizes = []
    for _ in range(ROW_COUNT):
        height_mm = draw_int(rng, *HEIGHT_MM_RANGE)
        diameter_mm = draw_int(rng, *DIAMETER_MM_RANGE)
        fill = draw_float(rng, *FILL_RANGE)
        volume_ml = math.pi * (diameter_mm / 2.0) ** 2 * height_mm * fill / 1000.0
        capacity_ml = int(round(volume_ml / CAPACITY_STEP_ML)) * CAPACITY_STEP_ML
        if not CAPACITY_ML_RANGE[0] <= capacity_ml <= CAPACITY_ML_RANGE[1]:
            raise ValueError("容量 %d mL 超出取值范围 %s" % (capacity_ml, CAPACITY_ML_RANGE))
        sizes.append((capacity_ml, height_mm, diameter_mm))
    sizes.sort()

    # 2) 意象词：不放回抽取（Fisher–Yates，只用 random()）。
    motifs = list(MOTIFS)
    for i in range(len(motifs) - 1, 0, -1):
        j = int(rng.random() * (i + 1))
        motifs[i], motifs[j] = motifs[j], motifs[i]

    # 3) 每行依次抽名称与三处颜色。
    rows = []
    for index, (capacity_ml, height_mm, diameter_mm) in enumerate(sizes):
        family = FAMILIES[index]
        name = family["tone"] + "·" + motifs[index]
        body_hue = draw_int(rng, *family["body_hue_deg"])
        body_hex = hsl_hex(body_hue, draw_float(rng, *BODY_SAT_RANGE), draw_float(rng, *BODY_LIGHT_RANGE))
        lid_hue = draw_int(rng, *family["body_hue_deg"])
        lid_hex = hsl_hex(lid_hue, draw_float(rng, *LID_SAT_RANGE), draw_float(rng, *LID_LIGHT_RANGE))
        ring_hue = draw_int(rng, *family["ring_hue_deg"])
        ring_hex = hsl_hex(ring_hue, draw_float(rng, *RING_SAT_RANGE), draw_float(rng, *RING_LIGHT_RANGE))
        rows.append(
            {
                "colorway_id": "cw-%02d" % (index + 1),
                "name": name,
                "body_hex": body_hex,
                "lid_hex": lid_hex,
                "ring_hex": ring_hex,
                "height_mm": height_mm,
                "diameter_mm": diameter_mm,
                "capacity_ml": capacity_ml,
            }
        )

    if len({row["name"] for row in rows}) != ROW_COUNT:
        raise ValueError("配色名称出现重复")
    return rows


def render_csv(rows):
    lines = [",".join(FIELDS)]
    for row in rows:
        lines.append(",".join(str(row[field]) for field in FIELDS))
    return "\n".join(lines) + "\n"


def render_js(rows):
    data = {"seed": SEED, "fields": FIELDS, "colorways": rows}
    body = json.dumps(data, ensure_ascii=False, indent=2)
    header = (
        "/* 自动生成：tools/gen_data.py（固定种子 %d）。请勿手改；\n"
        " * 要改数据，请改脚本里的种子或取值范围后重新运行。\n"
        " * 配色名称、颜色与尺寸均为虚构，不对应任何真实产品或品牌。 */\n" % SEED
    )
    return header + "window.SHOWCASE_DATA = " + body + ";\n"


def write_text(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", newline="\n")
        except Exception:
            pass

    parser = argparse.ArgumentParser(description="生成 colorways.csv 与 scene-data.js（固定种子 %d）" % SEED)
    parser.add_argument(
        "--out",
        default=None,
        help="输出根目录，默认是 task/（脚本所在目录的上一级）",
    )
    args = parser.parse_args(argv)

    root = Path(args.out).resolve() if args.out else Path(__file__).resolve().parent.parent
    rows = build_colorways()
    write_text(root / CSV_REL, render_csv(rows))
    write_text(root / JS_REL, render_js(rows))
    for row in rows:
        print(
            "%s %s %s %s %s %dmm %dmm %dmL"
            % (
                row["colorway_id"],
                row["name"],
                row["body_hex"],
                row["lid_hex"],
                row["ring_hex"],
                row["height_mm"],
                row["diameter_mm"],
                row["capacity_ml"],
            )
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
