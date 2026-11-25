"""Expand the 30 tool-answer cases into 180 surface variants.

Rule: only the phrasing changes, the expected capability stays the same.
No relabeling is done, so no human annotation is needed.
Deterministic: same seed -> same variants.

Output: evals/golden_conflict.yaml (180 cases), consumed by run_conflict.py.
"""
import re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GOLDEN = ROOT / "golden.yaml"
OUT = ROOT / "golden_conflict.yaml"
SEED = 20261113

# 6 rewrite templates. {task} is extracted from the original query.
TEMPLATES = [
    "{task}，麻烦帮我弄一下",
    "能不能帮我{task}",
    "我想{task}，有什么建议吗",
    "帮我处理个事：{task}",
    "这件事我需要{task}，你看看",
    "有个任务：{task}，交给你了",
]


def parse_golden(text):
    cases, cur = [], None
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line or line.lstrip().startswith("#"):
            continue
        if line.startswith("  - id:"):
            cur = {"id": line.split(":", 1)[1].strip()}
            cases.append(cur)
        elif cur is not None:
            m = re.match(r"\s+([a-z_]+):\s*(.*)$", line)
            if not m:
                continue
            key, val = m.group(1), m.group(2).strip()
            if key in ("expected", "also_ok"):
                cur[key] = [x.strip() for x in val.strip("[]").split(",") if x.strip()]
            else:
                cur[key] = val
    return cases


def strip_meta(q):
    """Drop explicit tool names only for direct cases; keep task semantics."""
    q = re.sub(r"（[^）]*）", "", q)
    return q.strip("。  \n")


def main():
    cases = parse_golden(GOLDEN.read_text(encoding="utf-8"))
    base = [c for c in cases if c["category"] in ("direct", "paraphrase", "indirect")]
    assert len(base) == 30, len(base)

    lines = ["# 冲突消解诊断集：30 基础题 × 6 表层改写 = 180 条",
             "# 规则：只改问法，不改 expected / also_ok；答案键继承 golden.yaml",
             f"# seed={SEED}，确定性生成，跑分前固化\n",
             "categories: [direct, paraphrase, indirect]",
             "cases:"]
    n = 0
    for c in base:
        task = strip_meta(c["query"])
        for k, tmpl in enumerate(TEMPLATES):
            n += 1
            cid = f"x{n:03d}"
            lines.append(f"  - id: {cid}")
            lines.append(f"    category: {c['category']}")
            lines.append(f"    query: {tmpl.format(task=task)}")
            lines.append(f"    expected: [{', '.join(c['expected'])}]")
            if c.get("also_ok"):
                lines.append(f"    also_ok: [{', '.join(c['also_ok'])}]")
            if c.get("note"):
                lines.append(f"    note: {c['note']}")

    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT.name}: {n} cases")

    # spot check: variants keep answers
    chk = parse_golden(OUT.read_text(encoding="utf-8"))
    assert len(chk) == 180
    assert all(r.get("expected") for r in chk)
    print("sample:", chk[0]["query"], "->", chk[0]["expected"])
    print("sample:", chk[29]["query"], "->", chk[29]["expected"])


if __name__ == "__main__":
    main()
