"""This project's recent changes on GitHub, and which version this device is running."""

from __future__ import annotations

import json
import ssl
import subprocess
import time
import urllib.request
from dataclasses import dataclass
from datetime import datetime

from ..config import ROOT

API = "https://api.github.com/repos/{repo}/commits?per_page={n}"
HEADERS = {"User-Agent": "ledmatrix-ticker", "Accept": "application/vnd.github+json"}


@dataclass
class Change:
    sha: str
    message: str         # the first line of the commit message
    when: datetime


def _tls():
    """Certificates to check GitHub against. Windows' own list can lack the root GitHub's
    certificate chains to (Windows fetches it only for its own programs), so the standard
    certifi list is used when it's installed (pip install certifi)."""
    try:
        import certifi
    except ImportError:
        return None
    return ssl.create_default_context(cafile=certifi.where())


def recent_changes(repo: str, n: int = 5) -> list[Change]:
    req = urllib.request.Request(API.format(repo=repo, n=max(1, min(20, n))), headers=HEADERS)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=20, context=_tls()) as resp:
                data = json.load(resp)
            break
        except OSError:
            if attempt == 2:
                raise
            time.sleep(0.5)
    out = []
    for c in data:
        commit = c.get("commit") or {}
        when = (commit.get("committer") or commit.get("author") or {}).get("date", "1970-01-01T00:00:00Z")
        out.append(Change(c.get("sha", ""), (commit.get("message") or "").splitlines()[0] if commit.get("message") else "",
                          datetime.fromisoformat(when.replace("Z", "+00:00"))))
    return out


def running_version() -> str:
    """The commit this copy of the code is at ("" if it isn't a git checkout)."""
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, timeout=5)
        return out.stdout.strip() if out.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""
