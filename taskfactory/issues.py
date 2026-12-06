"""Real-world grounding: feature requests from the upstream issue tracker.

Ideas can be anchored to real GitHub issues that users filed against the repository
and that are still unresolved (open, or closed as "not planned"). Each grounded task
records the issue it comes from, so its realism can be checked by anyone.

Issues are fetched once with the GitHub CLI (or the public REST API as a fallback) and
cached in work/issues/. A snapshot of the candidates used is saved to the evidence folder.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import urllib.request
from pathlib import Path

from .config import WORK, Profile

# Labels that never describe an implementable library feature.
SKIP_LABELS = {"docs", "typing", "tests", "invalid", "rejected ai", "duplicate", "question"}


def _slug(profile: Profile) -> str:
    url = profile.repo_url.removesuffix(".git").rstrip("/")
    return "/".join(url.split("/")[-2:])


def _fetch_gh(repo: str) -> list[dict]:
    fields = "number,title,body,labels,state,stateReason,url"
    out = []
    for state in ("open", "closed"):
        proc = subprocess.run(["gh", "issue", "list", "-R", repo, "--state", state, "--limit", "500",
                               "--json", fields], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", check=True)
        out += json.loads(proc.stdout or "[]")
    return out


def _fetch_rest(repo: str) -> list[dict]:
    out = []
    for page in range(1, 11):
        url = f"https://api.github.com/repos/{repo}/issues?state=all&per_page=100&page={page}"
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "taskfactory"})) as r:
            batch = json.loads(r.read())
        if not batch:
            break
        for it in batch:
            if "pull_request" in it:
                continue
            out.append({"number": it["number"], "title": it["title"], "body": it.get("body") or "",
                        "labels": [{"name": label["name"]} for label in it.get("labels", [])],
                        "state": it["state"].upper(), "stateReason": (it.get("state_reason") or "").upper(),
                        "url": it["html_url"]})
    return out


def fetch_issues(profile: Profile, refresh: bool = False) -> list[dict]:
    cache = WORK / "issues" / f"{profile.name}.json"
    if cache.exists() and not refresh:
        return json.loads(cache.read_text(encoding="utf-8"))
    repo = _slug(profile)
    issues = _fetch_gh(repo) if shutil.which("gh") else _fetch_rest(repo)
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(issues, indent=1, ensure_ascii=False), encoding="utf-8")
    return issues


def candidate_issues(profile: Profile, limit: int = 120) -> list[dict]:
    """Unresolved issues that could describe a library feature (open or closed as not planned)."""
    keep = []
    for it in fetch_issues(profile):
        labels = {label["name"].lower() for label in it.get("labels", [])}
        if labels & SKIP_LABELS:
            continue
        state, reason = it.get("state", "").upper(), (it.get("stateReason") or "").upper()
        if state == "CLOSED" and reason != "NOT_PLANNED":
            continue  # completed (already implemented upstream) or duplicate
        keep.append({"number": it["number"], "title": it["title"], "url": it["url"],
                     "state": "open" if state == "OPEN" else "closed-not-planned",
                     "labels": sorted(labels), "body": (it.get("body") or "")[:1200]})
    keep.sort(key=lambda i: (i["state"] != "open", -i["number"]))
    return keep[:limit]


def prompt_block(issues: list[dict]) -> str:
    parts = []
    for it in issues:
        body = " ".join(it["body"].split())[:700]
        parts.append(f'<issue number="{it["number"]}" state="{it["state"]}" labels="{",".join(it["labels"])}">\n'
                     f'{it["title"]}\n{body}\n</issue>')
    return "\n".join(parts)


def save_snapshot(issues: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    slim = [{k: it[k] for k in ("number", "title", "url", "state", "labels")} for it in issues]
    path.write_text(json.dumps(slim, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
