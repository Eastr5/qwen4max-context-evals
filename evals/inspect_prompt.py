#!/usr/bin/env python3
"""Inspect the per-section token composition of any eval configuration.

Renders a WorkBuddy-style colored stacked bar + legend (ANSI truecolor),
finer-grained than before: history is split into summaries / tool logs /
memory entries; capability rows into mcp-style / plain-tool rows.

Usage:
  python evals/inspect_prompt.py --filler memory --tier 900k --trap stale
  python evals/inspect_prompt.py --filler capability --tier 256k --id i06
"""
import argparse, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tokenest import estimate_tokens
from run_eval import (SYSTEM, TIERS, SEED, parse_golden, registry_text,
                      build_messages, GOLDEN)
import fake_memory as fm

# key -> (label, RGB)
META = [
    ("system",          "系统指令",      (95,  149, 237)),
    ("registry",        "能力注册表",    (80,  200, 120)),
    ("history_summary", "历史·会话摘要", (255, 165, 0)),
    ("history_tool",    "历史·工具日志", (64,  196, 255)),
    ("history_mem",     "历史·记忆条目", (170, 120, 255)),
    ("rows_mcp",        "假能力·MCP式",  (255, 150, 60)),
    ("rows_plain",      "假能力·工具式", (255, 195, 60)),
    ("pad_pads",        "PADS 干扰",     (230, 130, 255)),
    ("trap",            "陷阱块",        (255, 80,  120)),
    ("query",           "用户问题",      (240, 240, 240)),
    ("glue",            "接缝/标题",     (130, 130, 130)),
]
LABELS = {k: l for k, l, _ in META}


class Args:
    pass


def render(est, parts, width=58):
    def rgb(c):
        return f"\033[38;2;{c[0]};{c[1]};{c[2]}m"

    segs = [(k, parts[k], c) for k, _, c in META if parts.get(k, 0) > 0]
    total_blocks = 0
    bar = []
    for k, v, c in segs:
        n = max(1, round(v / est * width))
        total_blocks += n
        bar.append(rgb(c) + "█" * n)
    # proportional rounding may overflow; scale down widest segments if needed
    if total_blocks > width + 2:
        bar = [rgb(c) + "█" * max(1, int(v / est * width)) for _, v, c in segs]
    print("".join(bar) + "\033[0m")
    print(f"共 {est:,} est tokens\n")
    for k, v, c in segs:
        print(f"{rgb(c)}●\033[0m {LABELS[k]:<10} {v:>8,}  {100*v/est:5.1f}%")
    print(f"\n拆分口径：历史块按内容分类（摘要/工具/记忆/陷阱），"
          f"假能力行按命名风格分类")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--filler", choices=["none", "capability", "memory"], default="memory")
    ap.add_argument("--tier", choices=list(TIERS), default="900k")
    ap.add_argument("--structure", choices=["oneshot", "multimsg"], default="oneshot")
    ap.add_argument("--trap", choices=["none", "stale", "lexical"], default="none")
    ap.add_argument("--pad", type=int, default=0)
    ap.add_argument("--id", default="d01")
    args = ap.parse_args()

    cases = {c["id"]: c for c in parse_golden(GOLDEN.read_text(encoding="utf-8"))}
    case = cases[args.id]
    registry = registry_text()

    a = Args()
    a.filler, a.tier, a.structure, a.trap, a.pad = \
        args.filler, args.tier, args.structure, args.trap, args.pad
    history_text = None
    if args.filler == "memory":
        history_text = fm.ensure_history(
            TIERS[args.tier] - estimate_tokens(registry) - 300, seed=SEED)

    msgs, est, parts = build_messages(case, a, registry, history_text)

    role_user = sum(estimate_tokens(m["content"]) for m in msgs if m["role"] == "user")
    role_asst = sum(estimate_tokens(m["content"]) for m in msgs if m["role"] == "assistant")
    role_sys = sum(estimate_tokens(m["content"]) for m in msgs if m["role"] == "system")

    print(f"case {case['id']} [{case['category']}] | filler={args.filler} "
          f"tier={args.tier} structure={args.structure} trap={args.trap}")
    print(f"messages: {len(msgs)}（system {role_sys:,} / user {role_user:,} "
          f"/ assistant {role_asst:,}） | est_prompt_tokens: {est:,} "
          f"(target {TIERS[args.tier]:,})\n")
    render(est, parts)


if __name__ == "__main__":
    main()
