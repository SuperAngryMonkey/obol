"""Rate card for Anthropic models — USD per million tokens.

Update when Anthropic changes prices. Keep in one file so the daemon has
one source of truth.

Source of truth: Anthropic pricing page (rates verified May 2026).
"""
from __future__ import annotations


# Pricing per 1,000,000 tokens (input, output) in USD
# Standard tier, 0-200k context, non-batch, non-cached.
RATES = {
    # Opus family
    "claude-opus-4-7":           (5.0,  25.0),
    "claude-opus-4-6":           (15.0, 75.0),
    "claude-opus-4":             (15.0, 75.0),

    # Sonnet family
    "claude-sonnet-4-6":         (3.0,  15.0),
    "claude-sonnet-4-5":         (3.0,  15.0),
    "claude-sonnet-4-20250514":  (3.0,  15.0),
    "claude-sonnet-4":           (3.0,  15.0),

    # Haiku family
    "claude-haiku-4-5-20251001": (1.0,  5.0),
    "claude-haiku-4-5":          (1.0,  5.0),
    "claude-haiku-4":            (0.8,  4.0),
}

# Conservative fallback if a model isn't in the table (assume Sonnet rates)
FALLBACK_RATE = (3.0, 15.0)


def cost_for(model: str | None, in_tokens: int, out_tokens: int) -> float:
    """Compute USD cost for a given (model, in, out) trio.

    Cache reads, batch, and 1M-context surcharges are NOT modeled — the
    overwhelming majority of usage is standard tier. If you need precision
    for a workload that uses caching heavily, expand this.
    """
    rate_in, rate_out = RATES.get(model or "", FALLBACK_RATE)
    return (in_tokens / 1_000_000.0) * rate_in + \
           (out_tokens / 1_000_000.0) * rate_out
