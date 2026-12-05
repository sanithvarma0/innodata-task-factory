"""Settings and repository profiles."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = Path(__file__).resolve().parent / "templates"
WORK = Path(os.environ.get("TF_WORK_DIR", ROOT / "work"))


def load_dotenv(path: Path = ROOT / ".env") -> None:
    """Minimal .env loader (KEY=VALUE lines); never overrides real env vars."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass
class Profile:
    name: str
    repo_url: str
    base_ref: str
    license: str
    language: str
    source_dirs: list[str]
    tests_dir: str
    feature_test_prefix: str
    docs_for_ideation: list[str]
    workdir: str
    test_command: str
    dockerfile: str
    path: Path = field(default=Path())

    @classmethod
    def load(cls, path: str | Path) -> "Profile":
        path = Path(path)
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        return cls(path=path, **data)


@dataclass
class Settings:
    """LLM and run settings, all overridable through environment variables."""

    model_smart: str = os.environ.get("TF_MODEL_SMART", "gpt-5.5")
    model_fast: str = os.environ.get("TF_MODEL_FAST", "gpt-5.4-mini")
    embed_model: str = os.environ.get("TF_EMBED_MODEL", "text-embedding-3-small")
    budget_usd: float = float(os.environ.get("TF_BUDGET_USD", "20"))
    max_repair_rounds: int = int(os.environ.get("TF_MAX_REPAIR_ROUNDS", "3"))
    parallel: int = int(os.environ.get("TF_PARALLEL", "3"))
    min_feature_tests: int = int(os.environ.get("TF_MIN_FEATURE_TESTS", "5"))
