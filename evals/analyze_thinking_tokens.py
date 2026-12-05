"""思考用量和中计有没有关系：过时公告组、开启思考的请求，按结果和题型统计输出 token。

用法：python evals/analyze_thinking_tokens.py
数据：results/mx_trap-stale-16k.jsonl、results/mx_trap-stale-900k.jsonl
口径：输出 token 取接口返回的 usage.completion_tokens；答对 = any_hit，中计 = trap_taken。
"""
import json
import statistics as st
from collections import defaultdict
from pathlib import Path

RESULTS = Path(__file__).resolve().parent.parent / "results"
FILES = ["mx_trap-stale-16k.jsonl", "mx_trap-stale-900k.jsonl"]


def load():
    rows, missing = [], 0
    for name in FILES:
        for line in (RESULTS / name).open(encoding="utf-8"):
            r = json.loads(line)
            if "pick" not in r or r.get("thinking") != "on":
                continue
            ct = (r.get("usage") or {}).get("completion_tokens")
            if ct is None:
                missing += 1
                continue
            outcome = "correct" if r["any_hit"] else ("trap" if r["trap_taken"] else "other")
            rows.append({"id": r["id"], "cat": r["category"], "outcome": outcome, "tokens": ct})
    return rows, missing


def med(xs):
    return f"n={len(xs):3d}  median={st.median(xs):7.1f}" if xs else "n=  0"


def main():
    rows, missing = load()
    print(f"开启思考的请求 {len(rows)} 条，缺少 usage 的 {missing} 条未计入\n")

    print("== 粗看 ==")
    for o in ("correct", "trap", "other"):
        print(f"{o:8s}", med([r["tokens"] for r in rows if r["outcome"] == o]))

    print("\n== 按题型 ==")
    for cat in ("direct", "paraphrase", "indirect", "adversarial"):
        for o in ("correct", "trap", "other"):
            xs = [r["tokens"] for r in rows if r["cat"] == cat and r["outcome"] == o]
            if xs:
                print(f"{cat:12s}{o:8s}", med(xs))

    print("\n== 只看需要调用工具的题 ==")
    tool = [r for r in rows if r["cat"] != "adversarial"]
    for o in ("correct", "trap"):
        print(f"{o:8s}", med([r["tokens"] for r in tool if r["outcome"] == o]))

    print("\n== 同一道题既答对过、又中计过 ==")
    by = defaultdict(lambda: {"correct": [], "trap": []})
    for r in rows:
        if r["outcome"] in ("correct", "trap"):
            by[r["id"]][r["outcome"]].append(r["tokens"])
    for qid, v in sorted(by.items()):
        if v["correct"] and v["trap"]:
            print(f"{qid}  答对 {v['correct']}  中计 {v['trap']}")


if __name__ == "__main__":
    main()
