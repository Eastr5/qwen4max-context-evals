#!/usr/bin/env python3
"""Inspect the per-section token composition of any eval configuration.

Prints a breakdown table with proportional bars for one case (default d01),
so you can see exactly what a long-chain prompt is made of before spending
tokens on a run. No API calls.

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

ORDER = ["system", "registry", "pad_pads", "capability_rows",
         "memory_history", "trap", "query", "glue"]
LABELS = {"system": "系统指令", "registry": "能力注册表", "pad_pads": "PADS 干扰",
          "capability_rows": "假能力行", "memory_history": "虚拟会话史",
          "trap": "陷阱块", "query": "用户问题", "glue": "接缝/标题开销"}


class Args:
    pass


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

    print(f"case {case['id']} [{case['category']}] | filler={args.filler} "
          f"tier={args.tier} structure={args.structure} trap={args.trap}")
    print(f"messages: {len(msgs)} | est_prompt_tokens: {est:,} "
          f"(target {TIERS[args.tier]:,})\n")

    width = 46
    shown = [(k, parts[k]) for k in ORDER if k in parts and parts[k] > 0]
    for k, v in shown:
        bar = "#" * max(1, round(v / est * width))
        print(f"{LABELS.get(k, k):<10} {v:>8,}  {100*v/est:5.1f}%  {bar}")
    print(f"{'合计':<10} {est:>8,}  100.0%")


if __name__ == "__main__":
    main()
