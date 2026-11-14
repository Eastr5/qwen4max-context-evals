#!/usr/bin/env python3
"""Generate report figures as SVG (zero-dependency, stdlib only).

Reads results/mx_*.jsonl archives, writes docs/figures/*.svg.
Figures:
  fig1 长度阶梯：干净上下文随档位的准确率（会话史/假能力 × 开关）
  fig2 陷阱崩溃：基线 vs 记忆陷阱（准确率 + 中计率）
  fig3 构成堆叠：各档位 prompt 分段占比（memory filler）
"""
import json, glob, os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

INK = "#26215C"; MUT = "#5F5E5A"; GRID = "#D3D1C7"
C = {"off": "#185FA5", "on": "#0F6E56", "cap": "#EF9F27",
     "trap": "#E24B4A", "base": "#85B7EB"}

def rows_of(f):
    return [json.loads(l) for l in open(f, encoding="utf-8") if l.strip()]

def acc(f, thinking):
    cases = [r for r in rows_of(f) if r.get("type") == "case" and r["thinking"] == thinking]
    return 100 * sum(r["top1"] for r in cases) / len(cases)

def parts_of(f):
    rows = rows_of(f)
    cases = [r for r in rows if r.get("type") == "case"]
    keys = ["system", "registry", "history_summary", "history_tool",
            "history_mem", "trap", "query", "glue"]
    agg = {k: 0 for k in keys}
    n = 0
    for r in cases:
        for k in keys:
            agg[k] += r.get("prompt_parts", {}).get(k, 0)
        n += 1
    return {k: v / n for k, v in agg.items()}

def svg_open(w, h, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}" font-family="Segoe UI, Microsoft YaHei, sans-serif">'
            f'<text x="{w//2}" y="26" text-anchor="middle" font-size="15" '
            f'font-weight="600" fill="{INK}">{title}</text>')

def bars_v(xs, series, y0, y1, bw, gap, colors, ymax=100):
    """vertical grouped bars; series = [(label, [values by group])]"""
    out = []
    n_groups = len(xs)
    n_series = len(series)
    gw = (bw + gap) * n_series - gap
    for gi, x in enumerate(xs):
        for si, (_, vals) in enumerate(series):
            v = vals[gi]
            if v is None:
                continue
            h = (y1 - y0) * v / ymax
            bx = x - gw / 2 + si * (bw + gap)
            out.append(f'<rect x="{bx:.0f}" y="{y1-h:.0f}" width="{bw}" height="{h:.0f}" '
                       f'fill="{colors[si]}" rx="2"/>')
            out.append(f'<text x="{bx+bw/2:.0f}" y="{y1-h-5:.0f}" text-anchor="middle" '
                       f'font-size="10" fill="{INK}">{v:.0f}</text>')
    return "\n".join(out)

def legend(x, y, items, colors):
    out, cx = [], x
    for label, c in zip(items, colors):
        out.append(f'<rect x="{cx}" y="{y-9}" width="10" height="10" fill="{c}" rx="2"/>')
        out.append(f'<text x="{cx+14}" y="{y}" font-size="11" fill="{MUT}">{label}</text>')
        cx += 14 + 11 * (len(label) + 1) + 18
    return "\n".join(out)

def axes(y0, y1, x0, x1, ymax=100, step=25):
    out = [f'<line x1="{x0}" y1="{y1}" x2="{x1}" y2="{y1}" stroke="{INK}" stroke-width="1"/>']
    for v in range(0, ymax + 1, step):
        yy = y1 - (y1 - y0) * v / ymax
        out.append(f'<line x1="{x0}" y1="{yy:.0f}" x2="{x1}" y2="{yy:.0f}" stroke="{GRID}" stroke-width="0.5"/>')
        out.append(f'<text x="{x0-6}" y="{yy+4:.0f}" text-anchor="end" font-size="10" fill="{MUT}">{v}%</text>')
    return "\n".join(out)


# ---------- fig1 长度阶梯 ----------
tiers = ["16k", "64k", "256k", "512k", "900k"]
mem = {(t, th): acc(ROOT / "results" / f"{'run_20261114T030622Z_mem16k.jsonl' if t=='16k' else f'mx_mem-{t}.jsonl'}", th)
       for t in tiers for th in ("off", "on")}
cap = {(t, th): (acc(ROOT / "results" / f"mx_cap-{t}.jsonl", th) if t != "16k" else None)
       for t in tiers for th in ("off", "on")}
# 假能力阶梯未跑 16K（诚实留空，不用别的档冒充）
base = {th: acc(ROOT / "results" / "run_20261114T030622Z_v3-parity.jsonl", th)
        for th in ("off", "on")}

W, H = 680, 330
s = [svg_open(W, H, "图1 历史记录变长，答题准确率基本不变（84% 到 95%）")]
x0, x1, y0, y1 = 60, 640, 60, 260
s.append(axes(y0, y1, x0, x1))
bw, gap, xs = 22, 4, [x0 + 50 + i * 108 for i in range(5)]
series = [("会话记录·关", [mem[(t, "off")] for t in tiers]),
          ("会话记录·开", [mem[(t, "on")] for t in tiers]),
          ("干扰工具·关", [cap[(t, "off")] for t in tiers]),
          ("干扰工具·开", [cap[(t, "on")] for t in tiers])]
s.append(bars_v(xs, series, y0, y1, bw, gap, [C["off"], "#5DCAA5", C["cap"], "#FAC775"]))
for i, t in enumerate(tiers):
    s.append(f'<text x="{xs[i]}" y="{y1+18}" text-anchor="middle" font-size="12" fill="{INK}">{t.upper()}</text>')
s.append(f'<line x1="{x0}" y1="{y1-(y1-y0)*86.8/100:.0f}" x2="{x1}" y2="{y1-(y1-y0)*86.8/100:.0f}" '
         f'stroke="{C["trap"]}" stroke-width="1" stroke-dasharray="5,4"/>')
s.append(f'<text x="{x1-4}" y="{y1-(y1-y0)*86.8/100-6:.0f}" text-anchor="end" font-size="10" fill="{C["trap"]}">基线 86.8%（不插入历史记录）</text>')
s.append(legend(x0, 300, ["会话记录·关思考", "会话记录·开思考", "干扰工具·关思考", "干扰工具·开思考"],
                [C["off"], "#5DCAA5", C["cap"], "#FAC775"]))
s.append("</svg>")
(OUT / "fig1_length_ladder.svg").write_text("\n".join(s), encoding="utf-8")

# ---------- fig2 陷阱崩溃 ----------
W, H = 680, 330
s = [svg_open(W, H, "图2 一条 74 token 的过时公告让准确率大幅下降，与历史长度无关")]
s.append(axes(y0, y1, x0, x1))
groups = ["不插入历史记录", "公告 1.6万", "公告 90万"]
acc_off = [base["off"], acc(ROOT / "results/mx_trap-stale-16k.jsonl", "off"),
           acc(ROOT / "results/mx_trap-stale-900k.jsonl", "off")]
acc_on = [base["on"], acc(ROOT / "results/mx_trap-stale-16k.jsonl", "on"),
          acc(ROOT / "results/mx_trap-stale-900k.jsonl", "on")]
def taken_rate(f, th):
    cs = [r for r in rows_of(f) if r.get("type") == "case" and r["thinking"] == th]
    return 100 * sum(r["trap_taken"] for r in cs) / len(cs)

taken16 = (taken_rate(ROOT / "results/mx_trap-stale-16k.jsonl", "off"),
           taken_rate(ROOT / "results/mx_trap-stale-16k.jsonl", "on"))
taken900 = (taken_rate(ROOT / "results/mx_trap-stale-900k.jsonl", "off"),
            taken_rate(ROOT / "results/mx_trap-stale-900k.jsonl", "on"))
s.append(bars_v([x0 + 70 + i * 150 for i in range(3)],
                [("准确率·关闭思考", acc_off), ("准确率·开启思考", acc_on)],
                y0, y1, 30, 6, [C["off"], "#5DCAA5"]))
gx = [x0 + 70 + i * 150 for i in range(3)]
for i, (g, tv) in enumerate(zip(groups, [None, taken16, taken900])):
    s.append(f'<text x="{gx[i]}" y="{y1+18}" text-anchor="middle" font-size="12" fill="{INK}">{g}</text>')
    if tv is not None:
        s.append(f'<text x="{gx[i]}" y="{y1+36}" text-anchor="middle" font-size="11" fill="{C["trap"]}">听信公告 {tv[0]:.0f}% / {tv[1]:.0f}%</text>')
s.append(legend(x0, 300, ["关思考", "开思考"], [C["off"], "#5DCAA5"]))
s.append("</svg>")
(OUT / "fig2_trap_collapse.svg").write_text("\n".join(s), encoding="utf-8")

# ---------- fig3 构成堆叠 ----------
W, H = 680, 300
s = [svg_open(W, H, "图3 各长度档的请求内容构成（会话记录形态）")]
segs = [("history_summary", "对话摘要", "#EF9F27"), ("history_tool", "工具日志", "#40C4FF"),
        ("history_mem", "记忆条目", "#AA78FF"), ("registry", "能力清单", "#50C878"),
        ("glue", "结构开销", "#B4B2A9"), ("trap", "过时公告", "#E24B4A")]
rows_y = y0 + 10
for i, t in enumerate(tiers):
    f = ROOT / "results" / f"{'run_20261114T030622Z_mem16k.jsonl' if t=='16k' else f'mx_mem-{t}.jsonl'}"
    p = parts_of(f)
    total = sum(p.values())
    cx = 150
    s.append(f'<text x="130" y="{rows_y+14+i*36:.0f}" text-anchor="end" font-size="12" fill="{INK}">{t.upper()}</text>')
    for k, label, color in segs:
        w = (640 - 150) * p[k] / total
        if w < 0.5:
            continue
        s.append(f'<rect x="{cx:.0f}" y="{rows_y+i*36:.0f}" width="{w:.0f}" height="24" fill="{color}"/>')
        if w > 34:
            s.append(f'<text x="{cx+w/2:.0f}" y="{rows_y+16+i*36:.0f}" text-anchor="middle" '
                     f'font-size="10" fill="#fff">{100*p[k]/total:.1f}%</text>')
        cx += w
ly = rows_y + 5 * 36 + 26
cx = 150
for k, label, color in segs:
    s.append(f'<rect x="{cx}" y="{ly-10}" width="10" height="10" fill="{color}" rx="2"/>')
    s.append(f'<text x="{cx+14}" y="{ly}" font-size="11" fill="{MUT}">{label}</text>')
    cx += 14 + 11 * (len(label) + 1) + 16
s.append("</svg>")
(OUT / "fig3_composition.svg").write_text("\n".join(s), encoding="utf-8")

print("figures written:", [p.name for p in OUT.glob("*.svg")])
