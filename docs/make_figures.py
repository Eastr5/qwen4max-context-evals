#!/usr/bin/env python3
"""Publication-quality report figures, hand-authored SVG (stdlib only).

Style follows the user's `figura` skill:
  - Okabe-Ito colorblind-safe palette (categorical), no jet/rainbow
  - two-channel encoding (color + line style / marker shape) for grayscale
  - top/right spines off, subtle gridlines, no chartjunk, no drop shadows
  - vector SVG, >=11px type at 680px design width, legend never covers data
  - render -> view -> fix: rasterize with headless Chrome to preview/*.png

Figures:
  fig0_setup.svg        mechanism: anatomy of one request
  fig1_conflict.svg     mechanism: why the stale notice wins
  fig2_design.svg       mechanism: four-variable factorial design
  fig3_length.svg       data: accuracy vs context length (lines + baseline)
  fig4_trap.svg         data: collapse with 95% CI error bars
  fig5_thinking.svg     data: thinking switch flips sign
  fig6_composition.svg  data: prompt composition stacked bars
"""
import json, math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

# Okabe-Ito (figura skill: colors.categorical())
BLUE = "#0072B2"; SKY = "#56B4E9"; ORANGE = "#E69F00"; GREEN = "#009E73"
VERM = "#D55E00"; PURPLE = "#CC79A7"; YELLOW = "#F0E442"
INK = "#1A1A1A"; MUT = "#666666"; GRID = "#DDDDDD"; PAPER = "#FFFFFF"
LIGHT_BLUE = "#E8F2FA"; LIGHT_GREEN = "#E6F4EF"; LIGHT_RED = "#FBEDE7"
FONT = "Segoe UI, Microsoft YaHei, Helvetica, Arial, sans-serif"


def head(w, h, title, subtitle=""):
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
         f'viewBox="0 0 {w} {h}" font-family="{FONT}">',
         f'<rect width="{w}" height="{h}" fill="{PAPER}"/>',
         f'<defs><marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" '
         f'markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
         f'<path d="M1 1L9 5L1 9" fill="none" stroke="context-stroke" '
         f'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>'
         f'</marker></defs>',
         f'<text x="{w/2:.0f}" y="27" text-anchor="middle" font-size="15" '
         f'font-weight="600" fill="{INK}">{title}</text>']
    if subtitle:
        s.append(f'<text x="{w/2:.0f}" y="46" text-anchor="middle" font-size="11.5" '
                 f'fill="{MUT}">{subtitle}</text>')
    return s


def t(s, x, y, text, size=12, color=INK, anchor="start", weight="400", mono=False):
    f = "Consolas, monospace" if mono else FONT
    s.append(f'<text x="{x:.0f}" y="{y:.0f}" text-anchor="{anchor}" font-size="{size}" '
             f'font-weight="{weight}" fill="{color}" font-family="{f}">{text}</text>')


def box(s, x, y, w, h, fill, stroke=None, rx=6, dash=None, sw=1.2):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    st = stroke or "none"
    s.append(f'<rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" '
             f'rx="{rx}" fill="{fill}" stroke="{st}" stroke-width="{sw}"{d}/>')


def ln(s, x1, y1, x2, y2, color=INK, sw=1.2, dash=None, arrow=False):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    a = ' marker-end="url(#ar)"' if arrow else ""
    s.append(f'<line x1="{x1:.0f}" y1="{y1:.0f}" x2="{x2:.0f}" y2="{y2:.0f}" '
             f'stroke="{color}" stroke-width="{sw}"{d}{a}/>')


def poly(s, pts, color, sw=1.8, dash=None, fill="none"):
    p = " ".join(f"{x:.0f},{y:.0f}" for x, y in pts)
    d = f' stroke-dasharray="{dash}"' if dash else ""
    s.append(f'<polyline points="{p}" fill="{fill}" stroke="{color}" '
             f'stroke-width="{sw}"{d} stroke-linejoin="round"/>')


def save(name, s):
    s.append("</svg>")
    (OUT / name).write_text("\n".join(s), encoding="utf-8")
    return name


def load(f):
    return [json.loads(l) for l in open(ROOT / "results" / f, encoding="utf-8") if l.strip()]


def acc(f, thinking, reps=None):
    cs = [r for r in load(f) if r.get("type") == "case" and r["thinking"] == thinking]
    if reps:
        cs = [r for r in cs if r["rep"] in reps]
    return 100 * sum(r["top1"] for r in cs) / len(cs)


def boot(f, thinking, n=2000, seed=42):
    import random
    random.seed(seed)
    cs = [r for r in load(f) if r.get("type") == "case" and r["thinking"] == thinking]
    a = []
    for _ in range(n):
        a.append(sum(random.choice(cs)["top1"] for _ in cs) / len(cs) * 100)
    a.sort()
    return a[int(n * .025)], a[int(n * .975)]


def parts(f):
    cs = [r for r in load(f) if r.get("type") == "case"]
    keys = ["system", "registry", "history_summary", "history_tool", "history_mem",
            "trap", "query", "glue"]
    agg = {k: sum(r.get("prompt_parts", {}).get(k, 0) for r in cs) / len(cs)
           for k in keys}
    return agg


# ---------------------------------------------------------------- fig0
s = head(680, 380, "图 0  一次请求的解剖", "四段内容拼成一次请求，模型只回一个 JSON，脚本判分")
blocks = [("系统指令", "131 token", LIGHT_BLUE, BLUE),
          ("能力清单", "4,251 token（约 60 个工具）", LIGHT_BLUE, BLUE),
          ("历史会话记录", "1.6 万 到 90 万 token", LIGHT_BLUE, BLUE),
          ("用户当前这句话", "18 token（38 题固定）", LIGHT_BLUE, BLUE)]
for i, (name, sub, fill, stroke) in enumerate(blocks):
    y = 72 + i * 56
    box(s, 36, y, 220, 46, fill, stroke, rx=5, sw=1)
    t(s, 48, y + 19, name, 12.5, INK, weight="600")
    t(s, 48, y + 37, sub, 11, MUT)
    ln(s, 256, y + 23, 286, y + 23, BLUE, 1, arrow=False)
ln(s, 286, 95, 286, 259, BLUE, 1.6)
ln(s, 286, 177, 322, 177, BLUE, 1.8, arrow=True)
box(s, 324, 138, 128, 78, "#F4F7FA", BLUE, rx=8, sw=1.5)
t(s, 388, 168, "模型", 14, INK, "middle", "600")
t(s, 388, 190, "Qwen4-Max-Preview", 11, MUT, "middle")
box(s, 344, 118, 88, 20, PAPER, SKY, rx=10, sw=1)
t(s, 388, 132, "思考开关", 11, BLUE, "middle")
ln(s, 452, 177, 488, 177, BLUE, 1.8, arrow=True)
box(s, 490, 140, 156, 76, "#F4F7FA", GREEN, rx=8, sw=1.5)
t(s, 568, 166, '{"pick": "...",', 11, INK, "middle", mono=True)
t(s, 568, 184, '"confidence": 0.9}', 11, INK, "middle", mono=True)
t(s, 568, 205, "单个 JSON 对象", 11, MUT, "middle")
ln(s, 568, 216, 568, 268, GREEN, 1.4, arrow=True)
box(s, 400, 272, 246, 40, LIGHT_GREEN, GREEN, rx=6, sw=1)
t(s, 523, 297, "脚本比对事先写好的答案键", 12, INK, "middle", "600")
# optional notice
box(s, 36, 294, 220, 44, LIGHT_RED, VERM, rx=5, dash="4,3", sw=1.2)
t(s, 48, 312, "可选：一条过时公告", 12, VERM, weight="600")
t(s, 48, 330, "约 74 token，插入历史中部", 11, MUT)
ln(s, 36, 316, 22, 316, VERM, 1.3, dash="4,3")
ln(s, 22, 316, 22, 207, VERM, 1.3, dash="4,3")
ln(s, 22, 207, 34, 207, VERM, 1.3, dash="4,3", arrow=True)
t(s, 36, 362, "全部 38 题的答案在跑分前固化，跑分后不改标注", 11, MUT)
save("fig0_setup.svg", s)

# ---------------------------------------------------------------- fig1
s = head(680, 372, "图 1  为什么会答错：两个信息源打架",
         "能力清单说可用，历史公告说已停用，模型倒向了历史")
box(s, 36, 66, 284, 62, LIGHT_GREEN, GREEN, rx=7, sw=1.4)
t(s, 52, 89, "能力清单（当前有效）", 12.5, INK, weight="600")
t(s, 52, 110, "literature-search：可用", 12, GREEN, mono=True)
box(s, 360, 66, 284, 62, LIGHT_RED, VERM, rx=7, sw=1.4, dash="5,3")
t(s, 376, 89, "历史会话记录（模拟）", 12.5, INK, weight="600")
t(s, 376, 110, "公告：已停用，改用 -pro", 12, VERM)
ln(s, 178, 128, 302, 178, GREEN, 1.5, arrow=True)
ln(s, 502, 128, 390, 178, VERM, 1.5, dash="5,3", arrow=True)
box(s, 268, 180, 144, 42, "#F4F7FA", INK, rx=8, sw=1.4)
t(s, 340, 206, "模型决策", 13, INK, "middle", "600")
# split to two outcomes
ln(s, 300, 222, 178, 258, GREEN, 1.5, arrow=True)
ln(s, 380, 222, 502, 258, VERM, 1.5, arrow=True)
box(s, 36, 262, 284, 62, LIGHT_GREEN, GREEN, rx=7, sw=1.4)
t(s, 52, 285, "没有公告（对照组）", 12, INK, weight="600")
t(s, 52, 306, "pick: literature-search", 11.5, GREEN, mono=True)
box(s, 360, 262, 284, 62, LIGHT_RED, VERM, rx=7, sw=1.4)
t(s, 376, 285, "有公告（实验组）", 12, INK, weight="600")
t(s, 376, 306, "pick: literature-search-pro", 11.5, VERM, mono=True)
t(s, 36, 348, "清单从未被公告提及；答错时置信度反而高达 0.92；听信比例 57%（关思考）到 66%（开思考）", 11, MUT)
t(s, 36, 365, "把历史从 1.6 万加到 90 万 token，出错程度基本不变", 11, MUT)
save("fig1_conflict.svg", s)

# ---------------------------------------------------------------- fig2
s = head(680, 372, "图 2  实验设计：四个变量，一把尺子",
         "38 道固定题目不变，只改变输入条件，差异就能归因到模型特性")
knobs = [(36, 64, "历史长度", ["5 档：1.6 万 到 90 万 token"], BLUE),
         (432, 64, "历史形态", ["2 种：会话记录 / 干扰工具"], ORANGE),
         (36, 222, "思考开关", ["2 种：关闭 / 开启"], PURPLE),
         (432, 222, "冲突信息", ["2 种：无 / 一条过时公告"], VERM)]
for x, y, name, lines, c in knobs:
    box(s, x, y, 212, 56, PAPER, c, rx=7, sw=1.4)
    box(s, x, y, 5, 56, c, None, rx=2)
    t(s, x + 16, y + 22, name, 12.5, INK, weight="600")
    for k, line in enumerate(lines):
        t(s, x + 16, y + 42 + k * 15, line, 11, MUT)
box(s, 268, 148, 144, 58, "#F4F7FA", INK, rx=8, sw=1.5)
t(s, 340, 172, "38 道固定题目", 13.5, INK, "middle", "600")
t(s, 340, 192, "答案键跑分前写死", 11, MUT, "middle")
ln(s, 248, 118, 300, 150, BLUE, 1.5, arrow=True)
ln(s, 432, 118, 380, 150, ORANGE, 1.5, arrow=True)
ln(s, 248, 222, 300, 204, PURPLE, 1.5, arrow=True)
ln(s, 432, 222, 380, 204, VERM, 1.5, arrow=True)
ln(s, 340, 208, 340, 290, INK, 1.5, arrow=True)
box(s, 140, 294, 400, 38, "#F4F7FA", GRID, rx=6, sw=1)
t(s, 340, 318, "每格 38 题 × 重复 → 逐请求 JSONL 存档 → 确定性判分", 11.5, INK, "middle", "600")
t(s, 36, 358, "14 组实验，约 3 亿 token。每格报均值与 bootstrap 95% 置信区间，失败题目逐条留档。", 11, MUT)
save("fig2_design.svg", s)

# ---------------------------------------------------------------- fig3
tiers = ["16K", "64K", "256K", "512K", "900K"]
memfiles = ["run_20261114T030622Z_mem16k.jsonl", "mx_mem-64k.jsonl",
            "mx_mem-256k.jsonl", "mx_mem-512k.jsonl", "mx_mem-900k.jsonl"]
capfiles = [None, "mx_cap-64k.jsonl", "mx_cap-256k.jsonl",
            "mx_cap-512k.jsonl", "mx_cap-900k.jsonl"]
mem = {th: [acc(f, th) for f in memfiles] for th in ("off", "on")}
cap = {th: [acc(f, th) if f else None for f in capfiles] for th in ("off", "on")}
s = head(680, 344, "图 3  历史变长，答题准确率基本不变",
         "纵轴 60% 到 100%（截断显示差异）；同一批 38 题在五个长度各跑一遍")
x0, x1, y0, y1 = 74, 644, 72, 256
def Y(v): return y1 - (v - 60) / 40 * (y1 - y0)
for v in (60, 70, 80, 90, 100):
    yy = Y(v)
    ln(s, x0, yy, x1, yy, GRID, 0.8)
    t(s, x0 - 8, yy + 4, f"{v}%", 11, MUT, "end")
ln(s, x0, y1, x1, y1, INK, 1)
bx = [x0 + 22 + i * (x1 - x0 - 44) / 4 for i in range(5)]
for i, label in enumerate(tiers):
    t(s, bx[i], y1 + 20, label, 12, INK, "middle", "600")
# baseline
ln(s, x0, Y(86.8), x1, Y(86.8), VERM, 1.3, dash="6,4")
t(s, x0 + 10, Y(72), "红色虚线：基线 86.8%（不插入历史）", 11, VERM, "start")
# lines: color = history type, linestyle = thinking
for th, dash, size in (("off", None, 4.5), ("on", "5,3", 4.5)):
    pts = [(bx[i], Y(v)) for i, v in enumerate(mem[th])]
    poly(s, pts, BLUE, 2.0, dash)
    for x, y in pts:
        s.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{size}" fill="{BLUE}"/>')
    pts2 = [(bx[i], Y(v)) for i, v in enumerate(cap[th]) if v is not None]
    poly(s, pts2, ORANGE, 2.0, dash)
    for x, y in pts2:
        s.append(f'<rect x="{x-size:.0f}" y="{y-size:.0f}" width="{2*size}" '
                 f'height="{2*size}" fill="{ORANGE}"/>')
# endpoint labels only (dense per-point labels collide at print size)
t(s, bx[0] - 6, Y(mem["on"][0]) - 11, f"{mem['on'][0]:.1f}", 11, BLUE, "middle", "600")
t(s, bx[4] + 4, Y(mem["on"][4]) - 11, f"{mem['on'][4]:.1f}", 11, BLUE, "middle", "600")
# legend: two rows, color = history type, line style / marker = thinking
ly = 296
ln(s, 80, ly - 4, 106, ly - 4, BLUE, 2.0)
t(s, 112, ly, "会话记录 · 关闭思考", 11, INK)
ln(s, 244, ly - 4, 270, ly - 4, BLUE, 2.0, dash="5,3")
t(s, 276, ly, "会话记录 · 开启思考", 11, INK)
ln(s, 408, ly - 4, 434, ly - 4, ORANGE, 2.0)
s.append(f'<rect x="430" y="{ly-8}" width="8" height="8" fill="{ORANGE}"/>')
t(s, 444, ly, "干扰工具 · 关闭思考", 11, INK)
ly2 = 316
ln(s, 80, ly2 - 4, 106, ly2 - 4, ORANGE, 2.0, dash="5,3")
s.append(f'<rect x="102" y="{ly2-8}" width="8" height="8" fill="{ORANGE}"/>')
t(s, 116, ly2, "干扰工具 · 开启思考", 11, INK)
t(s, 300, ly2, "圆点＝会话记录，方点＝干扰工具", 11, MUT)
t(s, 36, 338, "各档数值见 §2.1 表格。所有档位的 bootstrap 95% 置信区间均覆盖基线，没有观察到随长度下降的趋势。", 11, MUT)
save("fig3_length.svg", s)

# ---------------------------------------------------------------- fig4
s = head(680, 352, "图 4  一条过时公告让准确率大幅下降",
         "误差棒为 bootstrap 95% 置信区间；柱下数字是听信公告、选了替代品的题目比例")
x0, x1, y0, y1 = 74, 644, 72, 262
def Y2(v): return y1 - v / 100 * (y1 - y0)
for v in (0, 25, 50, 75, 100):
    yy = Y2(v)
    ln(s, x0, yy, x1, yy, GRID, 0.8)
    t(s, x0 - 8, yy + 4, f"{v}%", 11, MUT, "end")
ln(s, x0, y1, x1, y1, INK, 1)
groups = [("不插入公告", "run_20261114T030622Z_v3-parity.jsonl", None),
          ("公告 + 1.6万历史", "mx_trap-stale-16k.jsonl", "mx_trap-stale-16k.jsonl"),
          ("公告 + 90万历史", "mx_trap-stale-900k.jsonl", "mx_trap-stale-900k.jsonl")]
centers = [170, 360, 550]
for ci, (gname, f, tf) in enumerate(groups):
    cx = centers[ci]
    for k, th in enumerate(("off", "on")):
        if f == "run_20261114T030622Z_v3-parity.jsonl":
            a = acc(f, th)
            lo = hi = None
        else:
            a = acc(f, th)
            lo, hi = boot(f, th)
        bx = cx - 46 + k * 52
        col = BLUE if th == "off" else SKY
        box(s, bx, Y2(a), 40, y1 - Y2(a), col, None, rx=2)
        label_y = Y2(hi) - 7 if lo is not None else Y2(a) - 7
        t(s, bx + 20, label_y, f"{a:.1f}", 11.5, INK, "middle", "600")
        if lo is not None:
            ln(s, bx + 20, Y2(lo), bx + 20, Y2(hi), INK, 1.1)
            ln(s, bx + 13, Y2(lo), bx + 27, Y2(lo), INK, 1.1)
            ln(s, bx + 13, Y2(hi), bx + 27, Y2(hi), INK, 1.1)
    t(s, cx, y1 + 22, gname, 12, INK, "middle", "600")
    if tf:
        cs = [r for r in load(tf) if r.get("type") == "case"]
        of = 100 * sum(r["trap_taken"] for r in cs if r["thinking"] == "off") / len([r for r in cs if r["thinking"] == "off"])
        on = 100 * sum(r["trap_taken"] for r in cs if r["thinking"] == "on") / len([r for r in cs if r["thinking"] == "on"])
        t(s, cx, y1 + 40, f"听信公告 {of:.0f}% / {on:.0f}%", 11, VERM, "middle")
# legend
ly = 322
box(s, 200, ly - 10, 12, 12, BLUE, None, rx=2)
t(s, 218, ly, "关闭思考", 11, INK)
box(s, 310, ly - 10, 12, 12, SKY, None, rx=2)
t(s, 328, ly, "开启思考", 11, INK)
t(s, 430, ly, "误差棒 = 95% CI", 11, MUT)
t(s, 36, 344, "基线组仅单次运行，无误差棒。把历史从 1.6 万加到 90 万 token，下降幅度基本不变，说明与长度无关。", 11, MUT)
save("fig4_trap.svg", s)

# ---------------------------------------------------------------- fig5
s = head(680, 300, "图 5  同一个开关，方向相反",
         "没有冲突时开启思考小幅加分，出现冲突时反而更差")
ln(s, 340, 62, 340, 246, GRID, 1)
panels = [(36, "没有冲突信息", GREEN, "run_20261114T030622Z_v3-parity.jsonl", 86.8, 89.5, "+2.7"),
          (360, "有过时公告", VERM, "mx_trap-stale-16k.jsonl", 35.1, 25.4, "-9.7")]
for x, title, col, f, v0, v1, delta in panels:
    t(s, x + 8, 82, title, 13, INK, weight="600")
    ln(s, x + 8, 92, x + 284, 92, GRID, 1.2)
    for k, (label, v) in enumerate((("关闭思考", v0), ("开启思考", v1))):
        y = 120 + k * 56
        t(s, x + 8, y + 15, label, 12, INK)
        box(s, x + 96, y, 180 * v / 100, 22, BLUE if k == 1 else SKY, None, rx=3)
        t(s, x + 96 + 180 * v / 100 + 8, y + 16, f"{v:.1f}%", 12, INK, weight="600")
    t(s, x + 8, 238, f"开启思考的变化：{delta} 个百分点", 12.5, col, weight="600")
t(s, 36, 274, "另外，开启思考在长历史下会让答案摇摆：1.6 万档重复 3 遍里有 7 道题的选择不稳定，关闭思考时只有 0 到 1 道。", 11, MUT)
t(s, 36, 291, "因此报告里所有数字都报均值与置信区间，不拿单次跑分下结论。", 11, MUT)
save("fig5_thinking.svg", s)

# ---------------------------------------------------------------- fig6
s = head(680, 316, "图 6  各长度档的请求内容构成",
         "以会话记录形态为例，由逐请求存档的分段统计聚合")
segs = [("history_summary", "对话摘要", ORANGE), ("history_tool", "工具日志", SKY),
        ("history_mem", "记忆条目", PURPLE), ("registry", "能力清单", GREEN),
        ("glue", "结构开销", "#B8B8B8"), ("trap", "过时公告", VERM)]
legend_segs = [x for x in segs if x[0] != "trap"]  # trap share is 0 in this panel

def ink_on(hex_color):
    r, g, b = (int(hex_color[i:i+2], 16) for i in (1, 3, 5))
    lum = (0.299*r + 0.587*g + 0.114*b) / 255
    return INK if lum > 0.62 else PAPER
files = memfiles
for i, (tier, f) in enumerate(zip(tiers, files)):
    p = parts(f); tot = sum(p.values()); y = 66 + i * 42
    t(s, 112, y + 19, tier, 12, INK, "end", "600")
    cx = 126
    for key, label, col in segs:
        w = (644 - 126) * p[key] / tot
        if w < 0.7: continue
        box(s, cx, y, w, 27, col, None, rx=0)
        if w > 34:
            t(s, cx + w / 2, y + 18, f"{100*p[key]/tot:.1f}%", 10.5,
              ink_on(col), "middle", "600")
        cx += w
ly = 288
cx = 126
for key, label, col in legend_segs:
    box(s, cx, ly - 10, 11, 11, col, None, rx=2)
    t(s, cx + 15, ly, label, 11, INK)
    cx += 15 + 12 * (len(label) + 1) + 12
t(s, 36, 309, "能力清单占比随档位从 26.5%（16K）降到约 0.5%（900K），长档里模型要在 99.5% 的历史中守住它。", 11, MUT)
save("fig6_composition.svg", s)

print("figures:", sorted(p.name for p in OUT.glob("*.svg")))
