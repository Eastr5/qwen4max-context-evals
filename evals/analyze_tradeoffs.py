#!/usr/bin/env python3
"""Latency, output-token overhead, and prompt-cache tradeoff analysis.

Reads raw JSONL archives under `results/` directly so every number in
`docs/report.md` and `README.md` is reproducible with one command.

Usage:
  python evals/analyze_tradeoffs.py
"""
import json
import statistics as st
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"

GROUPS = [
    ("Clean 16K (memory, r=3)", "run_20261114T030622Z_mem16k.jsonl"),
    ("Clean 64K (memory)", "mx_mem-64k.jsonl"),
    ("Clean 256K (memory)", "mx_mem-256k.jsonl"),
    ("Clean 512K (memory)", "mx_mem-512k.jsonl"),
    ("Clean 900K (memory)", "mx_mem-900k.jsonl"),
    ("Trap-Stale 16K (r=3)", "mx_trap-stale-16k.jsonl"),
    ("Trap-Stale 900K", "mx_trap-stale-900k.jsonl"),
    ("DS41F Clean 16K", "xmodel_ds41f_mem-16k.jsonl"),
    ("DS41F Trap-Stale 16K", "xmodel_ds41f_trap-stale-16k.jsonl"),
    ("DS41F Clean 256K", "xmodel_ds41f_mem-256k.jsonl"),
    ("DS41F Trap-Stale 256K", "xmodel_ds41f_trap-stale-256k.jsonl"),
]


def pct(sorted_vals, q):
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, int(len(sorted_vals) * q))
    return sorted_vals[idx]


def summarize_file(path: Path):
    rows = []
    for line in path.open(encoding="utf-8"):
        r = json.loads(line)
        if r.get("type") == "case" and not r.get("error"):
            rows.append(r)
    out = {}
    for th in ("off", "on"):
        sub = [r for r in rows if r.get("thinking") == th]
        if not sub:
            continue
        lats = sorted(r["latency_s"] for r in sub)
        cts = [(r.get("usage") or {}).get("completion_tokens") for r in sub]
        cts = [c for c in cts if c is not None]
        pts = [(r.get("usage") or {}).get("prompt_tokens") or 0 for r in sub]
        cached = [((r.get("usage") or {}).get("prompt_tokens_details") or {}).get("cached_tokens") or 0 for r in sub]
        pt_sum = sum(pts)
        cache_rate = (sum(cached) / pt_sum) if pt_sum else 0.0
        out[th] = {
            "n": len(sub),
            "top1": sum(r["top1"] for r in sub) / len(sub),
            "taken": sum(r["trap_taken"] for r in sub) / len(sub),
            "p50_s": st.median(lats),
            "p95_s": pct(lats, 0.95),
            "comp_med": st.median(cts) if cts else 0.0,
            "comp_mean": (sum(cts) / len(cts)) if cts else 0.0,
            "cache_rate": cache_rate,
            "prompt_M": pt_sum / 1e6,
        }
    return out


def main():
    print(f"{'Group':26s} | {'Think':5s} | {'N':3s} | {'Top1':6s} | {'P50(s)':6s} | {'P95(s)':6s} | {'OutTok(med)':11s} | {'Cache%':6s}")
    print("-" * 92)
    for label, fn in GROUPS:
        p = RESULTS / fn
        if not p.exists():
            continue
        s = summarize_file(p)
        for th in ("off", "on"):
            if th not in s:
                continue
            m = s[th]
            print(f"{label:26s} | {th:5s} | {m['n']:3d} | {m['top1']:5.1%} | "
                  f"{m['p50_s']:6.1f} | {m['p95_s']:6.1f} | {m['comp_med']:11.0f} | {m['cache_rate']:5.1%}")
        if "off" in s and "on" in s:
            lat_x = s["on"]["p50_s"] / max(0.01, s["off"]["p50_s"])
            tok_x = s["on"]["comp_med"] / max(1.0, s["off"]["comp_med"])
            d_acc = (s["on"]["top1"] - s["off"]["top1"]) * 100
            print(f"  -> delta (on vs off): Top1 {d_acc:+.1f}pt | P50 latency {lat_x:.1f}x | median output tokens {tok_x:.0f}x")
    print("\n== Multi-message vs One-shot Cache Check (64K & 256K) ==")
    for label, fn in [
        ("64K oneshot", "mx_mem-64k.jsonl"),
        ("64K multimsg", "mx_mem-64k-mm.jsonl"),
        ("256K oneshot", "mx_mem-256k.jsonl"),
        ("256K multimsg", "mx_mem-256k-mm.jsonl"),
    ]:
        p = RESULTS / fn
        if not p.exists():
            continue
        s = summarize_file(p)
        for th in ("off", "on"):
            m = s[th]
            print(f"  {label:14s} t={th:3s}: Top1={m['top1']:5.1%} P50={m['p50_s']:5.1f}s OutMed={m['comp_med']:6.0f} Cache={m['cache_rate']:5.1%}")


if __name__ == "__main__":
    main()
