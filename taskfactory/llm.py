"""Thin OpenAI wrapper: JSON-mode chat calls, on-disk cache, cost ledger, budget guard.

The cache makes reruns reproducible and free: the same prompt to the same model
returns the stored response. Delete work/llm_cache to force fresh generations.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from pathlib import Path

from openai import OpenAI

from .config import WORK

# Approximate USD per 1M tokens (input, output). Estimates only - override with
# TF_PRICE_<MODEL>="in,out" (model name upper-cased, '-' and '.' -> '_').
DEFAULT_PRICES = {
    "gpt-5.5": (5.0, 30.0),
    "gpt-5.4": (2.5, 15.0),
    "gpt-5.4-mini": (0.75, 4.5),
    "gpt-5-mini": (0.25, 2.0),
    "text-embedding-3-small": (0.02, 0.0),
}


class BudgetExceeded(RuntimeError):
    pass


class LLM:
    def __init__(self, budget_usd: float):
        self.client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY") or os.environ.get("LLM_API_KEY"),
                             timeout=float(os.environ.get("TF_LLM_TIMEOUT", "900")), max_retries=0)
        self.budget_usd = budget_usd
        self.cache_dir = WORK / "llm_cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.ledger_path = WORK / "llm_ledger.jsonl"
        self._lock = threading.Lock()

    # -- accounting ---------------------------------------------------------
    @staticmethod
    def price(model: str) -> tuple[float, float]:
        env = os.environ.get("TF_PRICE_" + model.upper().replace("-", "_").replace(".", "_"))
        if env:
            a, b = env.split(",")
            return float(a), float(b)
        for key in sorted(DEFAULT_PRICES, key=len, reverse=True):
            if model.startswith(key):
                return DEFAULT_PRICES[key]
        return (5.0, 30.0)

    def spent(self) -> float:
        if not self.ledger_path.exists():
            return 0.0
        total = 0.0
        for line in self.ledger_path.read_text(encoding="utf-8").splitlines():
            try:
                total += json.loads(line)["cost_usd"]
            except (ValueError, KeyError):
                continue
        return total

    def _record(self, model: str, purpose: str, tin: int, tout: int, seconds: float) -> None:
        pin, pout = self.price(model)
        cost = tin / 1e6 * pin + tout / 1e6 * pout
        entry = {"ts": time.time(), "model": model, "purpose": purpose, "input_tokens": tin,
                 "output_tokens": tout, "cost_usd": round(cost, 5), "seconds": round(seconds, 1)}
        with self._lock:
            with self.ledger_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")

    # -- calls ----------------------------------------------------------------
    def json_call(self, model: str, system: str, user: str, purpose: str,
                  reasoning: str = "medium", retries: int = 3) -> dict:
        key = hashlib.sha256(json.dumps([model, system, user, reasoning]).encode()).hexdigest()
        cached = self.cache_dir / f"{key}.json"
        if cached.exists():
            return json.loads(cached.read_text(encoding="utf-8"))
        if self.spent() >= self.budget_usd:
            raise BudgetExceeded(f"LLM budget of ${self.budget_usd:.2f} reached")
        last_err: Exception | None = None
        for attempt in range(retries):
            started = time.time()
            try:
                kwargs = dict(
                    model=model,
                    messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                    response_format={"type": "json_object"},
                )
                if model.startswith(("gpt-5", "o")):
                    kwargs["reasoning_effort"] = reasoning
                resp = self.client.chat.completions.create(**kwargs)
                usage = resp.usage
                self._record(model, purpose, usage.prompt_tokens, usage.completion_tokens, time.time() - started)
                data = json.loads(resp.choices[0].message.content or "{}")
                cached.write_text(json.dumps(data, indent=1), encoding="utf-8")
                return data
            except json.JSONDecodeError as err:
                last_err = err
            except Exception as err:  # network / rate limit
                last_err = err
                time.sleep(5 * (attempt + 1))
        raise RuntimeError(f"LLM call failed for {purpose}: {last_err}")

    def embed(self, texts: list[str], model: str) -> list[list[float]]:
        key = hashlib.sha256(json.dumps([model, texts]).encode()).hexdigest()
        cached = self.cache_dir / f"emb_{key}.json"
        if cached.exists():
            return json.loads(cached.read_text())
        started = time.time()
        resp = self.client.embeddings.create(model=model, input=texts)
        self._record(model, "embed", resp.usage.prompt_tokens, 0, time.time() - started)
        vectors = [d.embedding for d in resp.data]
        cached.write_text(json.dumps(vectors))
        return vectors
