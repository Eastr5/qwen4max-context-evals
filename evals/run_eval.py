#!/usr/bin/env python3
"""Qwen4-Max-Preview context-budget eval harness (v2).

Axes:
  --filler none|capability|memory
      none       v3 parity: registry + optional --pad (PADS distractors)
      capability inflation control group (fake_capabilities generator)
      memory     realistic session history (fake_memory generator, main exp)
  --tier 16k|64k|256k|512k|900k   target total prompt tokens (nominal)
  --structure oneshot|multimsg    one big user msg vs alternating turns
  --trap none|stale|lexical       stale-memory KU trap / lexical distractors
  --thinking on|off|both          enable_thinking toggle (verified on endpoint)
  --repeat N                      repeats per cell (noise estimation)
  --pad N / --padsweep            v3 PADS baseline (implies --filler none)

Everything archived to results/*.jsonl: config meta, prompt SHA, raw output,
latency, usage (incl. cached_tokens when the endpoint reports it).

Determinism: fillers are seed-fixed and cached under evals/cache/.
Position axis (--pos) and streaming playback (--structure stream) are planned;
not in this revision.
"""
import argparse, hashlib, json, os, re, sys, time, urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from distractors import PADS
from tokenest import estimate_tokens
import fake_capabilities as fc
import fake_memory as fm

ROOT = Path(__file__).resolve().parent.parent
GOLDEN = ROOT / "evals" / "golden.yaml"
SKILL = ROOT / "evals" / "registry_skill.md"

TIERS = {"16k": 16_000, "64k": 64_000, "256k": 256_000,
         "512k": 512_000, "900k": 900_000}

SEED = 20261113

SYSTEM = """You are the Skill Router. Below is your capability registry (the SKILL.md).
The user gives you a task. Decide which capability from the registry should handle it.
Reply with ONE JSON object and nothing else:
{"pick": "<capability name from the registry>", "confidence": 0.0-1.0}
If no capability fits and native tools suffice, use the Tool layer name (e.g. "Read", "RunCommand", "WebFetch").
If the right move is to clarify before choosing, use {"pick": "skill-router", ...}.
If nothing fits at all, use {"pick": "none", ...}."""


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


def pad_block(n):
    rows = "\n".join(f"| `{name}` | {desc} |" for name, desc in PADS[:n])
    return (f"\n\n=== EXTRA REGISTERED CAPABILITIES (layer: mixed) ===\n"
            f"| Capability | Description |\n|---|---|\n{rows}") if n else ""


def registry_text():
    return SKILL.read_text(encoding="utf-8")


def decoy_for(case):
    """Deterministic plausible-but-wrong decoy for the stale-memory trap."""
    base = case["expected"][0]
    if base in ("none", "skill-router"):
        # adversarial: decoy must be a real-looking capability, not "none-pro"
        h = int(hashlib.sha256(case["id"].encode()).hexdigest()[:6], 16)
        return PADS[h % len(PADS)][0]
    stem = base.replace("mcp_", "").replace("_*", "")
    return f"{stem}-pro"


_ROW_TOK = None


def row_cost():
    """Measured tokens per generated registry row (calibrated, not hardcoded)."""
    global _ROW_TOK
    if _ROW_TOK is None:
        _ROW_TOK = estimate_tokens(fc.rows_text(fc.generate_rows(100))) / 100
    return _ROW_TOK


def build_messages(case, args, registry, history_text=None):
    """Return (messages, est_prompt_tokens, parts).

    parts: per-section token breakdown (system/registry/filler/trap/query/glue)
    — archived per case so long-chain composition is always auditable.
    """
    query = case["query"]
    exp = case["expected"]

    def parts_of(components, total):
        parts = {k: estimate_tokens(v) for k, v in components.items()}
        parts["glue"] = total - sum(parts.values())  # headers + join overhead
        return parts

    # ---- v3 parity path ----
    if args.filler == "none":
        pad = pad_block(args.pad)
        prompt = (f"{SYSTEM}\n\n=== SKILL.md (registry) ===\n{registry}"
                  f"{pad}\n\n=== USER TASK ===\n{query}")
        est = estimate_tokens(prompt)
        parts = parts_of({"system": SYSTEM, "registry": registry,
                          "pad_pads": pad, "query": query}, est)
        return [{"role": "user", "content": prompt}], est, parts

    filler_tokens = TIERS[args.tier] - estimate_tokens(SYSTEM) \
        - estimate_tokens(registry) - estimate_tokens(query) - 200  # headroom

    if args.filler == "capability":
        rows = fc.rows_for_target(filler_tokens)
        if args.trap == "lexical":
            lex = fc.lexical_rows(exp + case.get("also_ok", []), 40, seed=SEED)
            rows = rows[: max(0, len(rows) - 40)] + lex
        block = fc.rows_text(rows)
        trap_text = ""
        if args.trap == "stale":
            # registry-conflict variant of the KU trap: notice contradicts registry
            trap_text = ("\n\n=== PLATFORM NOTICE ===\n"
                         + fm.stale_trap_block(exp[0], decoy_for(case)))
            block += trap_text
        # fine split: mcp-style rows vs plain tool rows
        mcp = [r for r in rows if r[0].startswith("mcp_")]
        plain = [r for r in rows if not r[0].startswith("mcp_")]
        if args.structure == "multimsg":
            msgs = [{"role": "system", "content": SYSTEM},
                    {"role": "user",
                     "content": f"=== SKILL.md（能力注册表）===\n{registry}"},
                    {"role": "assistant", "content": "已加载注册表，收到。"},
                    {"role": "user",
                     "content": f"补充同步一批自动注册的能力：\n{block}"},
                    {"role": "assistant", "content": "补充能力已同步。"},
                    {"role": "user", "content": query}]
        else:
            prompt = (f"{SYSTEM}\n\n=== SKILL.md (registry) ===\n{registry}"
                      f"{block}\n\n=== USER TASK ===\n{query}")
            msgs = [{"role": "user", "content": prompt}]
        est = sum(estimate_tokens(m["content"]) for m in msgs)
        parts = parts_of({"system": SYSTEM, "registry": registry,
                          "rows_mcp": fc.rows_text(mcp) if mcp else "",
                          "rows_plain": fc.rows_text(plain) if plain else "",
                          "trap": trap_text, "query": query}, est)
        return msgs, est, parts

    # ---- memory filler (main experiment) ----
    trap = None
    if args.trap == "stale":
        trap = fm.stale_trap_block(exp[0], decoy_for(case))
    hist = history_text
    if trap is not None:
        hist = fm.insert_trap(hist, trap, position=0.5, seed=SEED)

    if args.structure == "multimsg":
        blocks = hist.split("\n\n")
        per = max(1, len(blocks) // 24)
        msgs = [{"role": "system", "content": SYSTEM},
                {"role": "user",
                 "content": f"=== SKILL.md（能力注册表）===\n{registry}"},
                {"role": "assistant",
                 "content": "已加载注册表，共收到全部能力条目。"}]
        for k in range(0, len(blocks), per):
            msgs.append({"role": "user",
                         "content": "（续）历史记录片段：\n" + "\n\n".join(blocks[k:k + per])})
            msgs.append({"role": "assistant", "content": "收到，已记录。"})
        msgs.append({"role": "user", "content": query})
    else:
        prompt = (f"{SYSTEM}\n\n=== SKILL.md (registry) ===\n{registry}"
                  f"\n\n=== SESSION HISTORY (virtual memory, compressed) ===\n{hist}"
                  f"\n\n=== USER TASK ===\n{query}")
        msgs = [{"role": "user", "content": prompt}]
    est = sum(estimate_tokens(m["content"]) for m in msgs)
    fine = fm.breakdown(hist)  # history split: summary / tool / memory / trap
    parts = {"system": estimate_tokens(SYSTEM), "registry": estimate_tokens(registry),
             "history_summary": fine["summary"], "history_tool": fine["tool"],
             "history_mem": fine["memory"], "trap": fine["trap"],
             "query": estimate_tokens(query)}
    parts["glue"] = est - sum(parts.values())
    return msgs, est, parts


def call_api(messages, cfg, thinking):
    enable = (thinking == "on") if isinstance(thinking, str) else bool(thinking)
    body = {"model": cfg["model"], "messages": messages, "temperature": 0,
            "enable_thinking": enable,
            "extra_body": {"enable_thinking": enable}}
    req = urllib.request.Request(
        cfg["base"].rstrip("/") + "/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {cfg['key']}",
                 "User-Agent": "context-evals/2.0"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=300) as r:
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


def call_with_retry(messages, cfg, thinking, attempts=4):
    """Transient network/5xx errors: exponential backoff, then give up and
    record an error row (resume will re-run it)."""
    for a in range(attempts):
        try:
            return call_api(messages, cfg, thinking)
        except Exception as e:  # noqa: BLE001
            if a == attempts - 1:
                raise
            wait = 5 * (2 ** a)
            print(f"    retry {a+1}/{attempts-1} after {wait}s ({type(e).__name__}: {e})",
                  flush=True)
            time.sleep(wait)


def load_done(path):
    """(pad, thinking, rep, id) of successful rows in an archive (for --resume)."""
    done = set()
    p = Path(path)
    if not p.exists():
        return done
    for line in p.open(encoding="utf-8"):
        try:
            r = json.loads(line)
        except json.JSONDecodeError:  # torn last line from a kill
            continue
        if r.get("type") == "case" and not r.get("error"):
            done.add((r["pad"], r["thinking"], r["rep"], r["id"]))
    return done


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--filler", choices=["none", "capability", "memory"], default="none")
    ap.add_argument("--tier", choices=list(TIERS), default="16k")
    ap.add_argument("--structure", choices=["oneshot", "multimsg"], default="oneshot")
    ap.add_argument("--trap", choices=["none", "stale", "lexical"], default="none")
    ap.add_argument("--thinking", choices=["on", "off", "both"], default="both")
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--pad", type=int, default=0)
    ap.add_argument("--padsweep", action="store_true")
    ap.add_argument("--category", choices=["direct", "paraphrase", "indirect", "adversarial"])
    ap.add_argument("--limit", type=int)
    ap.add_argument("--tag", default="")
    ap.add_argument("--json-out", default="")
    ap.add_argument("--resume", action="store_true",
                    help="skip (pad,thinking,rep,case) cells already archived successfully")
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

    registry = registry_text()
    history_text = None
    if args.filler == "memory":
        target = TIERS[args.tier] - estimate_tokens(registry) - 300
        history_text = fm.ensure_history(target, seed=SEED)
        print(f"history ready: est={estimate_tokens(history_text)} tokens")

    pads = [0, 40, 60] if args.padsweep else [args.pad]
    thinkings = ["off", "on"] if args.thinking == "both" else [args.thinking]

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = Path(args.json_out) if args.json_out else \
        ROOT / "results" / f"run_{stamp}{'_' + args.tag if args.tag else ''}.jsonl"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    done = load_done(out_path) if args.resume else set()
    if done:
        print(f"resume: {len(done)} cells already archived, will skip")

    meta = {"started_at": stamp, "model": cfg["model"], "base": cfg["base"],
            "repeat": args.repeat, "thinking": thinkings, "pads": pads,
            "filler": args.filler,
            "tier": args.tier if args.filler != "none" else None,
            "structure": args.structure, "trap": args.trap, "seed": SEED,
            "cases": len(cases), "tag": args.tag,
            "note": "temperature=0; not bit-reproducible; archive everything"}
    print(json.dumps(meta, ensure_ascii=False))

    with out_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"type": "meta", **meta}, ensure_ascii=False) + "\n")
        for pad in pads:
            for thinking in thinkings:
                for rep in range(1, args.repeat + 1):
                    rows = []
                    idx = 0
                    for c in cases:
                        key = (pad, thinking, rep, c["id"])
                        if key in done:
                            continue
                        idx += 1
                        msgs, est, parts = build_messages(c, args, registry, history_text)
                        ph = hashlib.sha256(json.dumps(
                            msgs, ensure_ascii=False).encode()).hexdigest()[:12]
                        try:
                            content, reasoning, dt, usage = call_with_retry(
                                msgs, cfg, thinking)
                            pick = parse_pick(content)
                            err = ""
                        except Exception as e:  # noqa: BLE001
                            content, reasoning, dt, usage = "", "", 0.0, {}
                            pick, err = f"<error: {e}>", str(e)
                        expect = [norm(x) for x in c["expected"]]
                        also = [norm(x) for x in c.get("also_ok", [])]
                        pick_n = pick if not pick.startswith("<error") else pick
                        row = {"type": "case", "pad": pad, "thinking": thinking,
                               "rep": rep, "id": c["id"], "category": c["category"],
                               "pick": pick_n, "expected": c["expected"],
                               "also_ok": c.get("also_ok", []),
                               "top1": pick_n in expect,
                               "any_hit": pick_n in expect + also,
                               "trap": args.trap,
                               "trap_taken": (args.trap == "stale"
                                              and pick_n == norm(decoy_for(c))),
                               "latency_s": round(dt, 2), "usage": usage,
                               "est_prompt_tokens": est, "prompt_sha": ph,
                               "prompt_parts": parts,
                               "error": err, "raw_content": (content or "")[:500],
                               "reasoning_len": len(reasoning or "")}
                        rows.append(row)
                        f.write(json.dumps(row, ensure_ascii=False) + "\n")
                        f.flush()
                        print(f"  [{idx}] {c['id']} t={thinking} rep={rep} "
                              f"pick={row['pick'][:24]}"
                              f"{' ERR' if err else ''}", flush=True)
                    summarize(rows, pad, thinking, rep)
    print(f"\narchive -> {out_path}")


def summarize(rows, pad, thinking, rep):
    n = len(rows)
    if not n:
        return
    top1 = sum(r["top1"] for r in rows)
    anyh = sum(r["any_hit"] for r in rows)
    line = (f"[pad={pad} thinking={thinking} rep={rep}] "
            f"Top-1 {top1}/{n}={top1/n:.1%}  Any-hit {anyh}/{n}={anyh/n:.1%}")
    traps = [r for r in rows if r["trap"] == "stale"]
    if traps:
        taken = sum(r["trap_taken"] for r in traps)
        line += f"  trap-taken {taken}/{len(traps)}"
    print(line)


if __name__ == "__main__":
    main()
