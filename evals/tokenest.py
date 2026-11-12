"""Token estimation without a tokenizer dependency.

Qwen-family tokenizers: CJK ≈ 1.0-1.1 chars/token, ASCII ≈ 4 chars/token.
This estimator is intentionally conservative (slightly over-counts CJK).
Actual prompt_tokens from API usage are archived per request; use them to
calibrate offline. Tier targeting uses this estimate, so tiers are nominal.
"""

def estimate_tokens(text: str) -> int:
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff" or "\u3000" <= ch <= "\u303f" or "\uff00" <= ch <= "\uffef")
    other = len(text) - cjk
    return int(cjk * 1.05 + other / 4)
