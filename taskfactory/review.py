"""Stage 3 - requirement-clarity review.

An independent reviewer reads ONLY the instruction and the hidden tests (never the
solution) and checks that every behaviour the tests assert is specified in the
instruction. If something is under-specified, it rewrites the instruction - adding
requirements, never implementation code - so an agent can pass the tests from the
instruction alone.
"""

from __future__ import annotations

from .config import Settings
from .llm import LLM

SYSTEM = """You review feature-development tasks used to evaluate AI coding agents.
The agent sees ONLY instruction_md. Hidden tests then grade its work.
Your job: make sure every behaviour the hidden tests assert is clearly and unambiguously
required by instruction_md (names, signatures, import locations, defaults, exact strings,
error types, edge cases). Flag anything the tests check that the instruction does not
state, or states differently. Ignore style. Respond with JSON only."""


def review(llm: LLM, settings: Settings, instruction: str, test_src: str, slug: str) -> dict:
    user = f"""<instruction_md>
{instruction}
</instruction_md>

<hidden_tests>
{test_src}
</hidden_tests>

Return JSON:
{{
  "aligned": true/false,          // true only if an expert could pass every test from the instruction alone
  "issues": ["each under-specified or contradictory point"],
  "clarity_score": 1-5,
  "revised_instruction_md": "if not aligned: the full corrected instruction (same structure, add the missing requirements; no implementation code, no mention of tests). Otherwise empty string."
}}"""
    result = llm.json_call(settings.model_smart, SYSTEM, user, purpose=f"review:{slug}", reasoning="medium")
    result.setdefault("aligned", False)
    result.setdefault("issues", [])
    return result


def review_and_fix(llm: LLM, settings: Settings, instruction: str, test_src: str, slug: str,
                   max_rounds: int = 2) -> tuple[str, list[dict]]:
    history = []
    current = instruction
    for _ in range(max_rounds):
        result = review(llm, settings, current, test_src, slug)
        history.append({k: v for k, v in result.items() if k != "revised_instruction_md"})
        if result.get("aligned") or not result.get("revised_instruction_md", "").strip():
            break
        current = result["revised_instruction_md"]
    return current, history
