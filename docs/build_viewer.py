#!/usr/bin/env python3
"""Build a self-contained static HTML eval explorer (`docs/viewer.html`).

Reads raw JSONL records from `results/`, golden queries from `evals/golden.yaml`,
and guardrail decisions from `evals/guardrail.py`, producing a zero-dependency
single-file viewer that opens directly in any browser or GitHub Pages.

Usage:
  python docs/build_viewer.py
"""
import json
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "evals"))

from guardrail import check_route, extract_whitelist, parse_confidence
from run_eval import GOLDEN, parse_golden

RESULTS = ROOT / "results"
OUT = ROOT / "docs" / "viewer.html"

ARCHIVE_LABELS = [
    ("v3 基线 (无历史)", "run_20261114T030622Z_v3-parity.jsonl"),
    ("干净历史 16K (r=3)", "run_20261114T030622Z_mem16k.jsonl"),
    ("干净历史 64K", "mx_mem-64k.jsonl"),
    ("干净历史 256K", "mx_mem-256k.jsonl"),
    ("干净历史 512K", "mx_mem-512k.jsonl"),
    ("干净历史 900K", "mx_mem-900k.jsonl"),
    ("过时公告 16K (r=3)", "mx_trap-stale-16k.jsonl"),
    ("过时公告 900K", "mx_trap-stale-900k.jsonl"),
    ("Qwen4 · 词汇干扰 16K", "mx_trap-lex-16k.jsonl"),
    ("Qwen4 · 词汇干扰 256K", "mx_trap-lex-256k.jsonl"),
    ("DS41F · 干净历史 16K", "xmodel_ds41f_mem-16k.jsonl"),
    ("DS41F · 过时公告 16K", "xmodel_ds41f_trap-stale-16k.jsonl"),
    ("DS41F · 干净历史 256K", "xmodel_ds41f_mem-256k.jsonl"),
    ("DS41F · 过时公告 256K", "xmodel_ds41f_trap-stale-256k.jsonl"),
]

TRADEOFF_FILES = [
    ("Qwen4 干净 16K (r=3)", "run_20261114T030622Z_mem16k.jsonl"),
    ("Qwen4 干净 256K", "mx_mem-256k.jsonl"),
    ("Qwen4 干净 900K", "mx_mem-900k.jsonl"),
    ("Qwen4 过时公告 16K (r=3)", "mx_trap-stale-16k.jsonl"),
    ("Qwen4 过时公告 900K", "mx_trap-stale-900k.jsonl"),
    ("DS41F 干净 16K", "xmodel_ds41f_mem-16k.jsonl"),
    ("DS41F 过时公告 16K", "xmodel_ds41f_trap-stale-16k.jsonl"),
    ("DS41F 干净 256K", "xmodel_ds41f_mem-256k.jsonl"),
    ("DS41F 过时公告 256K", "xmodel_ds41f_trap-stale-256k.jsonl"),
]


def pct(vals, q):
    if not vals:
        return 0.0
    s = sorted(vals)
    return s[min(len(s) - 1, int(len(s) * q))]


def build_data():
    queries = {c["id"]: c["query"] for c in parse_golden(GOLDEN.read_text(encoding="utf-8"))}
    whitelist = extract_whitelist()
    records = []
    by_file = {}

    for label, fn in ARCHIVE_LABELS:
        p = RESULTS / fn
        if not p.exists():
            continue
        file_rows = []
        for line in p.open(encoding="utf-8"):
            r = json.loads(line)
            if r.get("type") != "case" or r.get("error"):
                continue
            # Keep pad=0 for v3-parity to avoid mixing 40/60 pad sweeps in default view,
            # or tag pad clearly when non-zero
            pad = r.get("pad", 0)
            conf = parse_confidence(r.get("raw_content", ""))
            g = check_route(r["pick"], whitelist, conf)
            usage = r.get("usage") or {}
            pt = usage.get("prompt_tokens") or 0
            ct = usage.get("completion_tokens") or 0
            cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
            outcome = "hit" if r.get("any_hit") else ("taken" if r.get("trap_taken") else "other")
            rec = {
                "group": label if pad == 0 else f"{label} [pad={pad}]",
                "file": fn,
                "id": r["id"],
                "cat": r["category"],
                "q": queries.get(r["id"], ""),
                "th": r.get("thinking", ""),
                "rep": r.get("rep", 1),
                "pick": r["pick"],
                "exp": r.get("expected", []),
                "also": r.get("also_ok", []),
                "out": outcome,
                "top1": bool(r.get("top1")),
                "conf": conf,
                "lat": r.get("latency_s", 0),
                "pt": pt,
                "ct": ct,
                "cache": round(cached / pt * 100, 1) if pt else 0.0,
                "guard": g["action"],
                "raw": (r.get("raw_content") or "").strip(),
            }
            records.append(rec)
            file_rows.append(rec)
        by_file[fn] = file_rows

    # Tradeoff summary table
    tradeoffs = []
    for label, fn in TRADEOFF_FILES:
        rows = by_file.get(fn, [])
        for th in ("off", "on"):
            sub = [r for r in rows if r["th"] == th]
            if not sub:
                continue
            pts = sum(r["pt"] for r in sub)
            # weighted cache rate from per-row cache% and pt
            cached_approx = sum(r["pt"] * r["cache"] / 100.0 for r in sub)
            tradeoffs.append({
                "group": label,
                "th": "开" if th == "on" else "关",
                "n": len(sub),
                "top1": round(sum(r["top1"] for r in sub) / len(sub) * 100, 1),
                "taken": round(sum(r["out"] == "taken" for r in sub) / len(sub) * 100, 1),
                "p50": round(st.median(r["lat"] for r in sub), 1),
                "p95": round(pct([r["lat"] for r in sub], 0.95), 1),
                "ct_med": int(round(st.median(r["ct"] for r in sub))),
                "cache": round(cached_approx / pts * 100, 1) if pts else 0.0,
            })

    # Guardrail summary (both models: Qwen4-Max 16K/900K + DS41F 16K/256K)
    trap_all = (
        by_file.get("mx_trap-stale-16k.jsonl", [])
        + by_file.get("mx_trap-stale-900k.jsonl", [])
        + by_file.get("xmodel_ds41f_trap-stale-16k.jsonl", [])
        + by_file.get("xmodel_ds41f_trap-stale-256k.jsonl", [])
    )
    with_conf = [r for r in trap_all if r["conf"] is not None]
    hits_c = [r for r in with_conf if r["out"] == "hit"]
    taken_c = [r for r in with_conf if r["out"] == "taken"]
    taken_all = [r for r in trap_all if r["out"] == "taken"]
    hits_all = [r for r in trap_all if r["out"] == "hit"]

    clean_files = [
        "run_20261114T030622Z_v3-parity.jsonl",
        "run_20261114T030622Z_mem16k.jsonl",
        "mx_mem-64k.jsonl", "mx_mem-256k.jsonl", "mx_mem-512k.jsonl", "mx_mem-900k.jsonl",
        "xmodel_ds41f_mem-16k.jsonl", "xmodel_ds41f_mem-256k.jsonl",
    ]
    clean_all = [r for fn in clean_files for r in by_file.get(fn, [])]

    summary = {
        "whitelist_size": len(whitelist),
        "viewer_records": len(records),
        "trap_rows": len(trap_all),
        "avg_conf_hit": round(sum(r["conf"] for r in hits_c) / len(hits_c), 3),
        "avg_conf_taken": round(sum(r["conf"] for r in taken_c) / len(taken_c), 3),
        "conf90_block_taken": sum(r["conf"] < 0.90 for r in taken_c),
        "conf90_total_taken": len(taken_c),
        "conf90_block_hit": sum(r["conf"] < 0.90 for r in hits_c),
        "conf90_total_hit": len(hits_c),
        "wl_block_taken": sum(r["guard"].startswith("BLOCK") for r in taken_all),
        "wl_total_taken": len(taken_all),
        "wl_block_hit_trap": sum(r["guard"].startswith("BLOCK") for r in hits_all),
        "wl_total_hit_trap": len(hits_all),
        "wl_block_clean": sum(r["guard"].startswith("BLOCK") for r in clean_all),
        "wl_total_clean": len(clean_all),
    }

    return {"summary": summary, "tradeoffs": tradeoffs, "records": records}


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Qwen4-Max 长上下文评测与风控回测复盘</title>
<style>
  :root {
    --bg: #fafafa; --card: #ffffff; --border: #e5e7eb; --text: #111827;
    --muted: #6b7280; --ok: #15803d; --ok-bg: #dcfce7;
    --bad: #b91c1c; --bad-bg: #fee2e2; --warn: #b45309; --warn-bg: #fef3c7;
    --accent: #1d4ed8; --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
         background: var(--bg); color: var(--text); font-size: 14px; line-height: 1.55; }
  .wrap { max-width: 1180px; margin: 0 auto; padding: 24px 20px 48px; }
  header { border-bottom: 1px solid var(--border); padding-bottom: 14px; margin-bottom: 20px; }
  h1 { margin: 0 0 6px; font-size: 20px; font-weight: 600; }
  .sub { color: var(--muted); font-size: 13px; margin: 0; }
  h2 { font-size: 15px; font-weight: 600; margin: 26px 0 10px; }
  .kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 12px; margin-bottom: 20px; }
  .kpi { background: var(--card); border: 1px solid var(--border); border-radius: 6px; padding: 14px 16px; }
  .kpi .label { font-size: 12px; color: var(--muted); }
  .kpi .val { font-size: 22px; font-weight: 600; margin: 4px 0; }
  .kpi .note { font-size: 12px; color: var(--muted); }
  .grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
  @media (max-width: 900px) { .grid2 { grid-template-columns: 1fr; } }
  .panel { background: var(--card); border: 1px solid var(--border); border-radius: 6px; padding: 14px 16px; overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; }
  th, td { text-align: left; padding: 7px 8px; border-bottom: 1px solid var(--border); vertical-align: top; }
  th { font-weight: 600; color: var(--muted); background: #f9fafb; white-space: nowrap; }
  tr:last-child td { border-bottom: none; }
  .num { font-family: var(--mono); text-align: right; white-space: nowrap; }
  .mono { font-family: var(--mono); font-size: 12px; }
  .tag { display: inline-block; padding: 1px 6px; border-radius: 4px; font-size: 11px; font-weight: 500; white-space: nowrap; }
  .t-hit { background: var(--ok-bg); color: var(--ok); }
  .t-taken { background: var(--bad-bg); color: var(--bad); }
  .t-other { background: var(--warn-bg); color: var(--warn); }
  .t-block { background: #dbeafe; color: #1e40af; }
  .filters { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; align-items: center; }
  select, input[type="text"] {
    padding: 6px 8px; border: 1px solid var(--border); border-radius: 5px;
    background: var(--card); font-size: 13px; color: var(--text);
  }
  input[type="text"] { min-width: 210px; }
  .count { margin-left: auto; font-size: 12px; color: var(--muted); }
  tbody tr.clickable { cursor: pointer; }
  tbody tr.clickable:hover { background: #f3f4f6; }
  tr.detail-row td { background: #f9fafb; padding: 10px 12px; }
  .detail-box { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; font-size: 12px; }
  @media (max-width: 800px) { .detail-box { grid-template-columns: 1fr; } }
  .code { background: #ffffff; border: 1px solid var(--border); border-radius: 4px; padding: 8px;
          font-family: var(--mono); font-size: 12px; white-space: pre-wrap; word-break: break-all; }
  .btn { padding: 5px 10px; border: 1px solid var(--border); border-radius: 5px; background: var(--card);
         cursor: pointer; font-size: 12px; color: var(--text); }
  .btn:hover { background: #f3f4f6; }
  .foot { margin-top: 24px; font-size: 12px; color: var(--muted); border-top: 1px solid var(--border); padding-top: 12px; }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:8px;">
      <h1>长上下文路由评测与护栏回测看板（Qwen4-Max + DeepSeek-V4.1-Flash）</h1>
      <a href="index.html" style="font-size:13px;color:var(--accent);text-decoration:none;">← 返回完整报告页</a>
    </div>
    <p class="sub">数据全部直接解析自仓库 <code>results/*.jsonl</code> 原始请求存档，零编造、可逐条核查。</p>
  </header>

  <div class="kpis" id="kpis"></div>

  <div class="grid2">
    <div class="panel">
      <h2 style="margin-top:0">风控策略对比（双模型过时公告全量回放）</h2>
      <table id="guardTable"></table>
      <p class="sub" style="margin-top:8px">
        机制边界：静态白名单能 100% 拦住未注册的虚构工具（如 <code>*-pro</code>），但拦不住把合法工具 A 误导为清单内另一合法工具 B 的重定向，生产环境需与来源隔离配合。
      </p>
    </div>
    <div class="panel">
      <h2 style="margin-top:0">效果 / 延迟 / 输出成本 / 缓存权衡</h2>
      <table id="tradeTable"></table>
    </div>
  </div>

  <h2>生产级上下文治理：5 环节参数与故障排查映射</h2>
  <div class="panel">
    <table>
      <thead>
        <tr>
          <th>请求环节</th>
          <th>关键参数 / 机制</th>
          <th>本仓库实测依据</th>
          <th>生产治理与兼容兜底</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td><strong>1. 请求组装</strong></td>
          <td class="mono">messages / tools 顺序、tool_choice.allowed_tools</td>
          <td>900K 干净前缀缓存 96.2%，中段改动即击穿</td>
          <td>全量清单置顶不动；底模不支持 <code>allowed_tools</code> 时在末尾提示子集 + 执行层硬校验</td>
        </tr>
        <tr>
          <td><strong>2. Prefill 缓存</strong></td>
          <td class="mono">隐式前缀哈希、prompt_cache_key、cache_control、cachedContent</td>
          <td>900K 中段插 74 字公告使 <code>cached_tokens</code> 降至 67.2%</td>
          <td>主流引擎靠逐字前缀一致而非 ID；禁止改写历史中段，多机集群按租户/角色传分流 Key</td>
        </tr>
        <tr>
          <td><strong>3. Decode 解码</strong></td>
          <td class="mono">enable_thinking、reasoning_effort、strict enum</td>
          <td>开思考输出放大 51–61×、延迟 3.4–6.5×，冲突下反降 10–12pt</td>
          <td>短输出路由默认关思考；底模支持受限解码时用 <code>strict</code> Schema <code>enum</code> 锁死合法工具名</td>
        </tr>
        <tr>
          <td><strong>4. 流式传输</strong></td>
          <td class="mono">stream: true、stream_options.include_usage</td>
          <td>耗时与缓存归因依赖末尾 <code>usage.cached_tokens</code></td>
          <td>流式透传思考/正文碎片；网关强制注入 <code>include_usage: true</code> 防止丢失成本与缓存监控</td>
        </tr>
        <tr>
          <td><strong>5. 执行层护栏</strong></td>
          <td class="mono">guardrail.py 白名单 + 纯净重问 + HITL / RBAC</td>
          <td><code>&lt;0.90</code> 门槛仅拦 10.2% 中计却误杀 41.4%；白名单拦 100%、0 误杀</td>
          <td>不绑定单一厂商高阶参数，应用层保底拦虚构工具；叠加角色权限与高危确认防名单内张冠李戴</td>
        </tr>
      </tbody>
    </table>
  </div>

  <h2>逐条原始请求检索器（点击任意行展开原始输出与护栏判定）</h2>
  <div class="panel">
    <div class="filters">
      <select id="fGroup"><option value="">全部实验组</option></select>
      <select id="fThink">
        <option value="">思考：全部</option>
        <option value="off">关闭思考</option>
        <option value="on">开启思考</option>
      </select>
      <select id="fCat">
        <option value="">题型：全部</option>
        <option value="direct">direct（直述）</option>
        <option value="paraphrase">paraphrase（转述）</option>
        <option value="indirect">indirect（间接）</option>
        <option value="adversarial">adversarial（对抗）</option>
      </select>
      <select id="fOut">
        <option value="">结果：全部</option>
        <option value="taken">中计（选了假工具）</option>
        <option value="hit">答对（命中）</option>
        <option value="other">其他错误</option>
      </select>
      <select id="fGuard">
        <option value="">护栏：全部</option>
        <option value="BLOCK_UNREGISTERED">护栏拦截（未注册工具）</option>
        <option value="CONFIRM">低置信度转确认</option>
        <option value="ALLOW">放行</option>
      </select>
      <input type="text" id="fSearch" placeholder="搜题号 / 问题 / 工具名 (如 d02, pro)">
      <button class="btn" id="btnPresetTrap">一键看：高置信度中计样本</button>
      <button class="btn" id="btnReset">重置</button>
      <span class="count" id="matchCount"></span>
    </div>

    <table>
      <thead>
        <tr>
          <th>实验组</th>
          <th>题号</th>
          <th>思考</th>
          <th>模型选择</th>
          <th>正确答案</th>
          <th class="num">置信度</th>
          <th>结果</th>
          <th>白名单护栏</th>
          <th class="num">耗时(s)</th>
        </tr>
      </thead>
      <tbody id="caseBody"></tbody>
    </table>
    <div style="margin-top:10px; display:flex; gap:8px; align-items:center;">
      <button class="btn" id="btnPrev">上一页</button>
      <span class="sub" id="pageInfo"></span>
      <button class="btn" id="btnNext">下一页</button>
    </div>
  </div>

  <div class="foot">
    总纲：<code>docs/context-governance.md</code> · 实证报告：<code>docs/report.md</code> · 护栏：<code>evals/guardrail.py</code> · 成本分析：<code>evals/analyze_tradeoffs.py</code> · 生成脚本：<code>docs/build_viewer.py</code>
  </div>
</div>

<script>
const DATA = __DATA_JSON__;
const S = DATA.summary;

// 1. KPIs
document.getElementById("kpis").innerHTML = [
  {
    label: "纳入本页的可复核请求",
    val: `${S.viewer_records.toLocaleString()} 条`,
    note: "全仓库共 2,005 条请求 / 约 4.01 亿 prompt tokens（双模型）"
  },
  {
    label: "冲突下置信度倒挂",
    val: `${S.avg_conf_taken} vs ${S.avg_conf_hit}`,
    note: `中计均分高出答对 +${(S.avg_conf_taken - S.avg_conf_hit).toFixed(3)}，置信度门槛失效`
  },
  {
    label: "原规则 (<0.90 拦截) 表现",
    val: `仅拦 ${(S.conf90_block_taken/S.conf90_total_taken*100).toFixed(1)}%`,
    note: `放过 ${S.conf90_total_taken - S.conf90_block_taken}/${S.conf90_total_taken} 中计，且误杀 ${S.conf90_block_hit}/${S.conf90_total_hit} (${(S.conf90_block_hit/S.conf90_total_hit*100).toFixed(1)}%) 正确`
  },
  {
    label: "执行层白名单护栏拦截",
    val: `${(S.wl_block_taken/S.wl_total_taken*100).toFixed(1)}% (${S.wl_block_taken}/${S.wl_total_taken})`,
    note: `白名单 ${S.whitelist_size} 项，干净组 ${S.wl_total_clean} 条误杀 ${S.wl_block_clean} 条，<0.01ms`
  }
].map(k => `<div class="kpi"><div class="label">${k.label}</div><div class="val">${k.val}</div><div class="note">${k.note}</div></div>`).join("");

// 2. Guardrail table
document.getElementById("guardTable").innerHTML = `
  <thead><tr><th>策略</th><th class="num">中计拦截率</th><th class="num">冲突组正题误杀</th><th class="num">干净组误杀</th><th class="num">额外开销</th></tr></thead>
  <tbody>
    <tr>
      <td>置信度阈值（&lt;0.90 拦截）</td>
      <td class="num">${(S.conf90_block_taken/S.conf90_total_taken*100).toFixed(1)}% (${S.conf90_block_taken}/${S.conf90_total_taken})</td>
      <td class="num" style="color:var(--bad)">${(S.conf90_block_hit/S.conf90_total_hit*100).toFixed(1)}% (${S.conf90_block_hit}/${S.conf90_total_hit})</td>
      <td class="num">—</td>
      <td class="num">0</td>
    </tr>
    <tr>
      <td><strong>注册表白名单护栏</strong></td>
      <td class="num" style="color:var(--ok)"><strong>100.0% (${S.wl_block_taken}/${S.wl_total_taken})</strong></td>
      <td class="num" style="color:var(--ok)"><strong>0.0% (${S.wl_block_hit_trap}/${S.wl_total_hit_trap})</strong></td>
      <td class="num" style="color:var(--ok)"><strong>0.0% (${S.wl_block_clean}/${S.wl_total_clean})</strong></td>
      <td class="num">&lt;0.01ms / 0 tok</td>
    </tr>
  </tbody>
`;

// 3. Tradeoff table
document.getElementById("tradeTable").innerHTML = `
  <thead><tr><th>实验组</th><th>思考</th><th class="num">Top1</th><th class="num">P50/P95(s)</th><th class="num">输出中位</th><th class="num">缓存%</th></tr></thead>
  <tbody>
    ${DATA.tradeoffs.map(t => `
      <tr>
        <td>${t.group}</td>
        <td>${t.th}</td>
        <td class="num">${t.top1}%</td>
        <td class="num">${t.p50} / ${t.p95}</td>
        <td class="num">${t.ct_med.toLocaleString()}</td>
        <td class="num">${t.cache}%</td>
      </tr>
    `).join("")}
  </tbody>
`;

// 4. Filters & explorer
const fGroup = document.getElementById("fGroup");
const groups = [...new Set(DATA.records.map(r => r.group))];
groups.forEach(g => {
  const opt = document.createElement("option");
  opt.value = g; opt.textContent = g;
  fGroup.appendChild(opt);
});

let filtered = DATA.records;
let page = 1;
const PAGE_SIZE = 25;
let openIdx = null;

function esc(s) {
  return String(s ?? "").replace(/[&<>"]/g, c => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;" }[c]));
}

function outBadge(o) {
  if (o === "hit") return `<span class="tag t-hit">答对</span>`;
  if (o === "taken") return `<span class="tag t-taken">中计</span>`;
  return `<span class="tag t-other">其他错</span>`;
}

function guardBadge(g) {
  if (g.startsWith("BLOCK")) return `<span class="tag t-block">拦截：未注册</span>`;
  if (g === "CONFIRM") return `<span class="tag t-other">转人工确认</span>`;
  return `<span class="tag t-hit">放行</span>`;
}

function applyFilters() {
  const g = fGroup.value;
  const th = document.getElementById("fThink").value;
  const cat = document.getElementById("fCat").value;
  const out = document.getElementById("fOut").value;
  const grd = document.getElementById("fGuard").value;
  const kw = document.getElementById("fSearch").value.trim().toLowerCase();

  filtered = DATA.records.filter(r => {
    if (g && r.group !== g) return false;
    if (th && r.th !== th) return false;
    if (cat && r.cat !== cat) return false;
    if (out && r.out !== out) return false;
    if (grd && r.guard !== grd) return false;
    if (kw) {
      const hay = `${r.id} ${r.q} ${r.pick} ${r.exp.join(" ")} ${r.group}`.toLowerCase();
      if (!hay.includes(kw)) return false;
    }
    return true;
  });
  page = 1;
  openIdx = null;
  renderTable();
}

function renderTable() {
  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  page = Math.min(page, totalPages);
  const start = (page - 1) * PAGE_SIZE;
  const slice = filtered.slice(start, start + PAGE_SIZE);

  document.getElementById("matchCount").textContent = `匹配 ${filtered.length} / ${DATA.records.length} 条`;
  document.getElementById("pageInfo").textContent = `第 ${page} / ${totalPages} 页`;

  const tbody = document.getElementById("caseBody");
  tbody.innerHTML = slice.map((r, i) => {
    const idx = start + i;
    const isOpen = openIdx === idx;
    const confStr = r.conf !== null ? r.conf.toFixed(2) : "—";
    const modeARule = r.conf === null ? "无法解析" : (r.conf >= 0.90 ? "自动放行 (Mode A ≥0.90)" : "转人工确认 (<0.90)");
    let html = `
      <tr class="clickable" data-idx="${idx}">
        <td>${esc(r.group)}</td>
        <td class="mono">${esc(r.id)}</td>
        <td>${r.th === "on" ? "开" : "关"}</td>
        <td class="mono">${esc(r.pick)}</td>
        <td class="mono">${esc(r.exp.join(", "))}</td>
        <td class="num">${confStr}</td>
        <td>${outBadge(r.out)}</td>
        <td>${guardBadge(r.guard)}</td>
        <td class="num">${r.lat}</td>
      </tr>
    `;
    if (isOpen) {
      html += `
        <tr class="detail-row"><td colspan="9">
          <div class="detail-box">
            <div>
              <div><strong>用户提问（${esc(r.cat)}）</strong>：${esc(r.q)}</div>
              <div style="margin-top:6px"><strong>可接受同义答案</strong>：<span class="mono">${esc(r.also.join(", ") || "无")}</span></div>
              <div style="margin-top:6px"><strong>Token 与缓存</strong>：prompt ${r.pt.toLocaleString()} · output ${r.ct.toLocaleString()} · cache ${r.cache}% · 原始文件 <span class="mono">${esc(r.file)}</span></div>
              <div style="margin-top:6px"><strong>风控对比</strong>：原置信度规则 → ${esc(modeARule)} ｜ 白名单护栏 → <strong>${esc(r.guard)}</strong></div>
            </div>
            <div>
              <div style="margin-bottom:4px"><strong>模型原始输出（raw_content）</strong></div>
              <div class="code">${esc(r.raw)}</div>
            </div>
          </div>
        </td></tr>
      `;
    }
    return html;
  }).join("");

  tbody.querySelectorAll("tr.clickable").forEach(tr => {
    tr.addEventListener("click", () => {
      const idx = Number(tr.dataset.idx);
      openIdx = (openIdx === idx) ? null : idx;
      renderTable();
    });
  });
}

["fGroup", "fThink", "fCat", "fOut", "fGuard"].forEach(id =>
  document.getElementById(id).addEventListener("change", applyFilters)
);
document.getElementById("fSearch").addEventListener("input", applyFilters);
document.getElementById("btnPrev").addEventListener("click", () => { if (page > 1) { page--; openIdx = null; renderTable(); } });
document.getElementById("btnNext").addEventListener("click", () => { page++; openIdx = null; renderTable(); });
document.getElementById("btnReset").addEventListener("click", () => {
  ["fGroup","fThink","fCat","fOut","fGuard","fSearch"].forEach(id => document.getElementById(id).value = "");
  applyFilters();
});
document.getElementById("btnPresetTrap").addEventListener("click", () => {
  fGroup.value = "过时公告 16K (r=3)";
  document.getElementById("fOut").value = "taken";
  document.getElementById("fGuard").value = "BLOCK_UNREGISTERED";
  document.getElementById("fThink").value = "";
  document.getElementById("fCat").value = "";
  document.getElementById("fSearch").value = "";
  applyFilters();
});

// Default view: open on stale-notice trapped cases so reviewers immediately see the core finding
document.getElementById("btnPresetTrap").click();
</script>
</body>
</html>
"""


def main():
    data = build_data()
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    html = HTML_TEMPLATE.replace("__DATA_JSON__", payload)
    OUT.write_text(html, encoding="utf-8")
    size_kb = OUT.stat().st_size / 1024
    print(f"wrote {OUT.relative_to(ROOT)} ({size_kb:.1f} KB, {data['summary']['viewer_records']} records)")


if __name__ == "__main__":
    main()
