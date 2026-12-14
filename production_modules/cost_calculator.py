"""
Thread-safe token cost calculation and session-level cost tracking.
"""

import threading
from dataclasses import dataclass
import tiktoken

PRICING: dict[str, dict[str, float]] = {
    "openrouter/free": {"input": 0.0, "output": 0.0},
    "gpt-4o-mini": {"input": 0.00015, "output": 0.00060},
    "gpt-4o": {"input": 0.005, "output": 0.015},
}


@dataclass
class CostInfo:
    model: str
    input_tokens: int
    output_tokens: int
    input_cost_usd: float
    output_cost_usd: float
    total_cost_usd: float


class SessionCostTracker:
    """Thread-safe accumulator across concurrent requests."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._total_input_tokens = 0
        self._total_output_tokens = 0
        self._total_cost_usd = 0.0
        self._call_count = 0

    def record(self, cost_info: CostInfo) -> None:
        with self._lock:
            self._total_input_tokens += cost_info.input_tokens
            self._total_output_tokens += cost_info.output_tokens
            self._total_cost_usd += cost_info.total_cost_usd
            self._call_count += 1

    @property
    def summary(self) -> dict:
        with self._lock:
            return {
                "calls": self._call_count,
                "total_input_tokens": self._total_input_tokens,
                "total_output_tokens": self._total_output_tokens,
                "total_cost_usd": round(self._total_cost_usd, 6),
            }


session_tracker = SessionCostTracker()


def count_tokens(text: str, model: str = "openrouter/free") -> int:
    try:
        encoding = tiktoken.encoding_for_model(model)
    except KeyError:
        encoding = tiktoken.get_encoding("cl100k_base")
    return len(encoding.encode(text))


def calculate_cost(
    model: str,
    input_tokens: int,
    output_tokens: int,
    record_to_session: bool = True,
) -> CostInfo:
    if model.endswith(":free"):
        pricing = {"input": 0.0, "output": 0.0}
    else:
        pricing = PRICING.get(model, {"input": 0.0, "output": 0.0})

    input_cost = (input_tokens / 1000) * pricing["input"]
    output_cost = (output_tokens / 1000) * pricing["output"]
    total = input_cost + output_cost

    info = CostInfo(
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        input_cost_usd=round(input_cost, 6),
        output_cost_usd=round(output_cost, 6),
        total_cost_usd=round(total, 6),
    )

    if record_to_session:
        session_tracker.record(info)

    return info
