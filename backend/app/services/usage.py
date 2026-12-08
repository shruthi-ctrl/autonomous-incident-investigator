"""Token-cost estimates. Prices are USD per 1M tokens, read from PRICE_INPUT_PER_M / PRICE_OUTPUT_PER_M.
If either is unset the cost is None (never guessed)."""
from __future__ import annotations
import os


def prices_from_env() -> tuple[float, float] | None:
    try:
        return float(os.environ["PRICE_INPUT_PER_M"]), float(os.environ["PRICE_OUTPUT_PER_M"])
    except (KeyError, ValueError):
        return None


def estimate_cost(input_tokens: int, output_tokens: int, prices: tuple[float, float] | None = None) -> float | None:
    prices = prices or prices_from_env()
    if prices is None:
        return None
    return round(input_tokens * prices[0] / 1e6 + output_tokens * prices[1] / 1e6, 6)
