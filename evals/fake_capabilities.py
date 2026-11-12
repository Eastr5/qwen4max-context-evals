"""Programmatic plausible capability rows for registry-inflation experiments.

Design goals (per docs/benchmark.md & related-work.md):
- Deterministic: same n -> same rows (no RNG; index-driven composition).
- Plausible: same shape as real MCP/Skill registry rows (name + Chinese desc),
  so the model cannot spot them as filler (BABILong lesson: filler must come
  from a similar distribution).
- Distinct from evals/distractors.py PADS (which stay reserved for the
  v3-parity --pad baseline).

Usage:
  from fake_capabilities import generate_rows, rows_for_target
  rows = generate_rows(20000)
  text = rows_text(rows)
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tokenest import estimate_tokens

DOMAINS = [
    "crm", "billing", "video", "geo", "ledger", "calendar", "wiki", "ticket",
    "stock", "fleet", "payroll", "loan", "tenant", "clinic", "lab", "course",
    "museum", "farm", "hotel", "transit", "survey", "catalog", "warehouse",
    "printing", "catering", "veterinary", "tailor", "florist", "bakery",
    "solar", "seismic", "hydrology", "archaeology", "linguistics", "orchestra",
    "theater", "aquarium", "alpine", "maritime", "aerospace",
]
ACTIONS = [
    ("query", "查询"), ("sync", "同步"), ("lint", "检查"), ("plan", "规划"),
    ("draft", "草拟"), ("audit", "审计"), ("export", "导出"), ("merge", "合并"),
    ("track", "追踪"), ("forecast", "预测"), ("reconcile", "对账"), ("label", "打标"),
    ("schedule", "排期"), ("price", "定价"), ("review", "复核"), ("import", "导入"),
    ("notify", "通知"), ("archive", "归档"), ("score", "评分"), ("route", "分派"),
]
OBJECTS = [
    ("records", "存量记录"), ("leads", "线索"), ("orders", "订单"), ("assets", "资产"),
    ("events", "事件"), ("contracts", "合同"), ("invoices", "票据"), ("reports", "报表"),
    ("members", "成员"), ("inventory", "库存"), ("routes", "线路"), ("shifts", "班次"),
    ("budgets", "预算"), ("permits", "许可"), ("samples", "样本"), ("bookings", "预约"),
    ("shipments", "运单"), ("feedback", "反馈"), ("quotas", "配额"), ("deltas", "变更差异"),
]
QUALIFIERS = [
    ("", ""), ("-lite", "（轻量版）"), ("-pro", "（专业版）"), ("-legacy", "（旧版）"),
    ("-batch", "（批量模式）"), ("-live", "（实时通道）"),
]


def _name(i):
    d = DOMAINS[i % len(DOMAINS)]
    a = ACTIONS[(i // len(DOMAINS)) % len(ACTIONS)]
    o = OBJECTS[(i // (len(DOMAINS) * len(ACTIONS))) % len(OBJECTS)]
    q = QUALIFIERS[(i // (len(DOMAINS) * len(ACTIONS) * len(OBJECTS))) % len(QUALIFIERS)]
    style = i % 3
    if style == 0:
        return f"mcp_{d}-{a[0]}_{o[0]}{q[0]}_*", f"{o[1]}的{a[1]}与{a[1]}结果校验{q[1]}"
    if style == 1:
        return f"{d}-{a[0]}-{o[0]}{q[0]}", f"面向{d}业务的{o[1]}{a[1]}工具{q[1]}"
    return f"{a[0]}-{o[0]}-{d}{q[0]}", f"按规则{o[1]}执行{a[1]}，支持按域过滤{q[1]}"


def generate_rows(n):
    """First n unique (name, desc) rows. Capacity ~ 40*20*20*5 = 80,000."""
    seen, rows = set(), []
    i = 0
    while len(rows) < n and i < n * 3:
        name, desc = _name(i)
        i += 1
        if name in seen:
            continue
        seen.add(name)
        rows.append((name, desc))
    if len(rows) < n:
        raise ValueError(f"capacity exhausted at {len(rows)} rows")
    return rows


def rows_text(rows):
    body = "\n".join(f"| `{name}` | {desc} |" for name, desc in rows)
    return (f"\n\n=== EXTRA REGISTERED CAPABILITIES (layer: mixed, auto-synced) ===\n"
            f"| Capability | Description |\n|---|---|\n{body}")


def rows_for_target(target_tokens):
    """Rows whose joined-table token estimate ≈ target (±1%).

    Per-row token cost drifts with row composition at scale (24.5 at 100 rows
    vs 26.3 at 36k rows), so closed-form sizing is wrong; we calibrate by
    measuring the joined table and rescaling n, converging in <=3 passes.
    """
    n = max(1, int(target_tokens / 25.0))
    for _ in range(3):
        est = estimate_tokens(rows_text(generate_rows(n)))
        if abs(est - target_tokens) / max(1, target_tokens) <= 0.01:
            break
        n = max(1, int(n * target_tokens / est))
    return generate_rows(n)


def lexical_rows(base_names, n, seed=20261113):
    """Query-conditional distractors: rows that share lexical stems with the
    expected capability names (NoLiMa-inverse; tests distractor resistance
    when lexical shortcut exists toward wrong candidates)."""
    out = []
    for k in range(n):
        base = base_names[k % len(base_names)]
        stem = base.replace("mcp_", "").replace("_*", "")
        variant = ["plus", "helper", "wizard", "bridge", "relay"][k % 5]
        style = k % 2
        if style == 0:
            name = f"mcp_{stem}-{variant}_*"
        else:
            name = f"{stem}-{variant}"
        desc = f"{stem} 相关增强：兼容原 {stem} 的调用习惯，覆盖其全部场景"
        out.append((name, desc))
    return out


if __name__ == "__main__":
    import sys
    sys.path.insert(0, __file__.rsplit("/", 1)[0])
    from tokenest import estimate_tokens
    rows = generate_rows(100)
    t = rows_text(rows)
    print(f"100 rows -> {estimate_tokens(t)} tokens "
          f"(~{estimate_tokens(t)/100:.1f} tok/row)")
