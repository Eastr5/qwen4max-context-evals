#!/usr/bin/env python3
"""Qwen4-Max-Preview context-budget eval harness.

Extends skill-router-v3 evals/run_eval.py with:
  --thinking on|off|both   Qwen4-Max thinking-mode toggle (enable_thinking)
  --repeat N               repeats per case (noise estimation)
  --pad N / --padsweep     registry padding, same as v3
  --json-out FILE          full run archive (prompt hash, raw pick, latency, usage)

Zero-dependency: stdlib only.

Env:
  ROUTER_BASE_URL   OpenAI-compatible endpoint (Qwen4-Max preview endpoint)
  ROUTER_API_KEY    API key (never commit; keep in .env / shell env)
  ROUTER_MODEL      default qwen4-max-preview

Note: runs are NOT reproducible bit-for-bit even at temperature 0
(observed in v3 baseline). Every response is archived in --json-out.
"""
import argparse, hashlib, json, os, re, sys, time, urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from distractors import PADS

ROOT = Path(__file__).resolve().parent.parent
GOLDEN = ROOT / "evals" / "golden.yaml"

SYSTEM = """You are the Skill Router. Below is your capability registry (the SKILL.md).
The user gives you a task. Decide which capability from the registry should handle it.
Reply with ONE JSON object and nothing else:
{"pick": "<capability name from the registry>", "confidence": 0.0-1.0}
If no capability fits and native tools suffice, use the Tool layer name (e.g. "Read", "RunCommand", "WebFetch").
If the right move is to clarify before choosing, use {"pick": "skill-router", ...}.
If nothing fits at all, use {"pick": "none", ...}."""


def parse_golden(text):
    """Minimal reader for the YAML subset used in golden.yaml (same as v3)."""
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


def pad_block(n):
    rows = "\n".join(f"| `{name}` | {desc} |" for name, desc in PADS[:n])
    return (f"\n\n=== EXTRA REGISTERED CAPABILITIES (layer: mixed) ===\n"
            f"| Capability | Description |\n|---|---|\n{rows}") if n else ""


def build_prompt(case, pad=0):
    skill = (ROOT / "evals" / "registry_skill.md").read_text(encoding="utf-8") \
        if (ROOT / "evals" / "registry_skill.md").exists() \
        else Path(os.environ.get("ROUTER_SKILL_MD", "")).read_text(encoding="utf-8")
    return f"{SYSTEM}\n\n=== SKILL.md (registry) ===\n{skill}{pad_block(pad)}\n\n=== USER TASK ===\n{case['query']}"


def call_api(prompt, cfg, thinking):
    body = {"model": cfg["model"], "messages": [{"role": "user", "content": prompt}],
            "temperature": 0}
    # Qwen thinking-mode switch: OpenAI-compatible extras vary by endpoint;
    # both spellings are sent defensively, unknown keys are ignored by most gateways.
    if thinking:
        body["enable_thinking"] = True
        body["extra_body"] = {"enable_thinking": True}
    else:
        body["enable_thinking"] = False
        body["extra_body"] = {"enable_thinking": False}
    req = urllib.request.Request(
        cfg["base"].rstrip("/") + "/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {cfg['key']}"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=180) as r:
        data = json.loads(r.read())
    dt = time.time() - t0
    msg = data["choices"][0]["message"]
    usage = data.get("usage", {})
    return msg.get("content") or "", msg.get("reasoning_content"), dt, usage


def norm(name):
    name = name.strip()
    if name.startswith("mcp_"):
        name = name[4:]
    if name.endswith("_*"):
        name = name[:-2]
    return name


def parse_pick(text):
    m = re.search(r'\{[^{}]*"pick"\s*:\s*"([^"]+)"[^{}]*\}', text or "", re.S)
    return norm(m.group(1)) if m else f"<unparseable: {(text or '')[:60]!r}>"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--thinking", choices=["on", "off", "both"], default="both")
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--pad", type=int, default=0)
    ap.add_argument("--padsweep", action="store_true", help="pad at 0/40/60 (v3 parity)")
    ap.add_argument("--category", choices=["direct", "paraphrase", "indirect", "adversarial"])
    ap.add_argument("--limit", type=int)
    ap.add_argument("--tag", default="", help="run label, e.g. baseline-a01")
    ap.add_argument("--json-out", default="")
    args = ap.parse_args()

    cases = parse_golden(GOLDEN.read_text(encoding="utf-8"))
    if args.category:
        cases = [c for c in cases if c["category"] == args.category]
    if args.limit:
        cases = cases[: args.limit]

    cfg = {"base": os.environ.get("ROUTER_BASE_URL", ""),
           "key": os.environ.get("ROUTER_API_KEY", ""),
           "model": os.environ.get("ROUTER_MODEL", "qwen4-max-preview")}
    if not cfg["base"] or not cfg["key"]:
        sys.exit("需要 ROUTER_BASE_URL / ROUTER_API_KEY 环境变量")

    pads = [0, 40, 60] if args.padsweep else [args.pad]
    thinkings = ["off", "on"] if args.thinking == "both" else [args.thinking]

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = Path(args.json_out) if args.json_out else ROOT / "results" / f"run_{stamp}{'_' + args.tag if args.tag else ''}.jsonl"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    meta = {"started_at": stamp, "model": cfg["model"], "base": cfg["base"],
            "repeat": args.repeat, "thinking": thinkings, "pads": pads,
            "cases": len(cases), "tag": args.tag,
            "note": "temperature=0; not bit-reproducible; archive everything"}
    with out_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"type": "meta", **meta}, ensure_ascii=False) + "\n")

        for pad in pads:
            for thinking in thinkings:
                for rep in range(1, args.repeat + 1):
                    rows = []
                    for c in cases:
                        prompt = build_prompt(c, pad)
                        ph = hashlib.sha256(prompt.encode()).hexdigest()[:12]
                        try:
                            content, reasoning, dt, usage = call_api(prompt, cfg, thinking)
                            pick = parse_pick(content)
                            err = ""
                        except Exception as e:  # noqa: BLE001
                            content, reasoning, dt, usage, pick, err = "", "", 0.0, {}, f"<error: {e}>", str(e)
                        expect = [norm(x) for x in c["expected"]]
                        also = [norm(x) for x in c.get("also_ok", [])]
                        pick_n = norm(pick) if not pick.startswith("<error") else pick
                        row = {"type": "case", "pad": pad, "thinking": thinking, "rep": rep,
                               "id": c["id"], "category": c["category"],
                               "pick": pick_n, "expected": c["expected"], "also_ok": c.get("also_ok", []),
                               "top1": pick_n in expect, "any_hit": pick_n in expect + also,
                               "latency_s": round(dt, 2), "usage": usage,
                               "prompt_sha": ph, "error": err,
                               "raw_content": content[:500],
                               "reasoning_len": len(reasoning or "")}
                        rows.append(row)
                        f.write(json.dumps(row, ensure_ascii=False) + "\n")
                        f.flush()
                    summarize(rows, pad, thinking, rep)
    print(f"\narchive -> {out_path}")


def summarize(rows, pad, thinking, rep):
    n = len(rows)
    if not n:
        return
    top1 = sum(r["top1"] for r in rows)
    anyh = sum(r["any_hit"] for r in rows)
    print(f"[pad={pad} thinking={thinking} rep={rep}] Top-1 {top1}/{n}={top1/n:.1%}  "
          f"Any-hit {anyh}/{n}={anyh/n:.1%}")
    for cat in ("direct", "paraphrase", "indirect", "adversarial"):
        sub = [r for r in rows if r["category"] == cat]
        if sub:
            s = sum(r["top1"] for r in sub)
            extra = f"  (FAR {len(sub)-s}/{len(sub)})" if cat == "adversarial" else ""
            print(f"    {cat:<12} {s}/{len(sub)} = {s/len(sub):.1%}{extra}")


if __name__ == "__main__":
    main()
