#!/usr/bin/env bash
# Full-matrix runner (stage 2). Assumes v3-parity + mem16k run elsewhere.
# Order: cheap tiers first, big tiers last. Every run archives to results/.
set -u
cd "$(dirname "$0")"
set -a; source .env; set +a

run() {
  tag="$1"; shift
  echo "=== $(date -u +%H:%M:%S) $tag: $* ==="
  # fixed archive per tag -> resume can skip already-completed cells
  python evals/run_eval.py "$@" --tag "$tag" --json-out "results/mx_${tag}.jsonl" --resume \
    || echo "FAILED: $tag"
}

# --- mid tiers: memory & capability ladders ---
for tier in 64k 256k; do
  run "mem-$tier"     --filler memory     --tier "$tier" --trap none --thinking both --repeat 1
  run "cap-$tier"     --filler capability --tier "$tier" --trap none --thinking both --repeat 1
done

# --- traps ---
run "trap-stale-16k"  --filler memory     --tier 16k  --trap stale   --thinking both --repeat 3
run "trap-stale-900k" --filler memory     --tier 900k --trap stale   --thinking both --repeat 1
run "trap-lex-16k"    --filler capability --tier 16k  --trap lexical --thinking both --repeat 1
run "trap-lex-256k"   --filler capability --tier 256k --trap lexical --thinking both --repeat 1

# --- structure: multimsg at two tiers ---
run "mem-64k-mm"  --filler memory --tier 64k  --structure multimsg --trap none --thinking both --repeat 1
run "mem-256k-mm" --filler memory --tier 256k --structure multimsg --trap none --thinking both --repeat 1

# --- big tiers last ---
run "mem-512k" --filler memory     --tier 512k --trap none --thinking both --repeat 1
run "mem-900k" --filler memory     --tier 900k --trap none --thinking both --repeat 1
run "cap-512k" --filler capability --tier 512k --trap none --thinking both --repeat 1
run "cap-900k" --filler capability --tier 900k --trap none --thinking both --repeat 1

echo "=== MATRIX DONE $(date -u +%H:%M:%S) ==="
