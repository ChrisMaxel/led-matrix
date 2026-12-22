"""Automatic crash and error log: state/ledmatrix.log, next to config.toml (git never
uploads it). Read it on the web page (status card > Error log) or on the Pi with
`cat ~/stock-sports-screen/state/ledmatrix.log`.

It records:
  - each start, with the version it's running
  - when the last run ended without shutting down properly (a crash, the power cut,
    or a hard reset), with whatever it wrote last
  - errors in a screen (once a minute at most for the same one), with the details
  - anything that would have crashed it (uncaught errors in any thread), and even
    crashes inside Python itself or a library (a segfault), via faulthandler

It's kept small: past 256 KB it's renamed ledmatrix.log.1 and a new one starts.
"""

from __future__ import annotations

import faulthandler
import os
import sys
import threading
import time
import traceback
from datetime import datetime

from .config import ROOT

LOG = ROOT / "state" / "ledmatrix.log"
RUNNING = ROOT / "state" / "running"        # exists while the app runs; left behind = it didn't stop cleanly
MAX_BYTES = 256 * 1024
_lock = threading.Lock()
_fault_file = None


def _stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def write(text: str) -> None:
    """Add lines to the log (rotating it when it gets big)."""
    try:
        with _lock:
            LOG.parent.mkdir(parents=True, exist_ok=True)
            if LOG.exists() and LOG.stat().st_size > MAX_BYTES:
                os.replace(LOG, LOG.with_suffix(".log.1"))
            with open(LOG, "a", encoding="utf-8") as f:
                f.write(text if text.endswith("\n") else text + "\n")
    except OSError:
        pass                                   # a full or read-only card: carry on without the log


def error(what: str, exc: BaseException) -> None:
    details = "".join(traceback.format_exception(exc)).rstrip()
    write(f"{_stamp()}  ERROR while {what}: {type(exc).__name__}: {exc}\n{_indent(details)}")


def _indent(text: str) -> str:
    return "\n".join("    " + line for line in text.splitlines())


def _version() -> str:
    """The commit the code on disk is at. Read from the .git folder itself: git refuses a
    folder owned by another user, and on the Pi the ticker runs as root."""
    try:
        git = ROOT / ".git"
        head = (git / "HEAD").read_text(encoding="utf-8").strip()
        if not head.startswith("ref: "):
            return head[:7]                       # a detached checkout
        ref = head[5:]
        if (git / ref).exists():
            return (git / ref).read_text(encoding="utf-8").strip()[:7]
        for line in (git / "packed-refs").read_text(encoding="utf-8").splitlines():
            if line.endswith(" " + ref):
                return line[:7]
    except (OSError, ValueError):
        pass
    return "unknown"


def start() -> None:
    """Call once when the app starts: notes the start, an earlier crash, and catches
    anything that would crash it from now on."""
    global _fault_file
    try:
        if RUNNING.exists():
            since = datetime.fromtimestamp(RUNNING.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
            write(f"{_stamp()}  The last run (started {since}) ended without shutting down properly: "
                  "a crash, the power cut, or a hard reset. Anything it noticed is above.")
        RUNNING.parent.mkdir(parents=True, exist_ok=True)
        RUNNING.write_text(str(os.getpid()), encoding="utf-8")
    except OSError:
        pass
    write(f"{_stamp()}  Started (version {_version()}, Python {sys.version.split()[0]})")

    def hook(kind, exc_type, exc, tb):
        write(f"{_stamp()}  CRASH ({kind}): {exc_type.__name__}: {exc}\n"
              + _indent("".join(traceback.format_exception(exc_type, exc, tb)).rstrip()))

    previous = sys.excepthook

    def main_hook(exc_type, exc, tb):
        if not issubclass(exc_type, KeyboardInterrupt):
            hook("main", exc_type, exc, tb)
        previous(exc_type, exc, tb)

    sys.excepthook = main_hook
    threading.excepthook = lambda a: hook(f"thread {a.thread.name if a.thread else '?'}",
                                          a.exc_type, a.exc_value, a.exc_traceback)
    try:                                       # crashes inside Python or a library (segfaults)
        LOG.parent.mkdir(parents=True, exist_ok=True)
        _fault_file = open(LOG.with_name("crash-detail.log"), "a", encoding="utf-8")
        _fault_file.write(f"\n--- started {_stamp()} ---\n")
        _fault_file.flush()
        faulthandler.enable(_fault_file, all_threads=True)
    except OSError:
        pass


def stopped(reason: str = "stopped") -> None:
    """Call when the app shuts down normally (or restarts itself)."""
    write(f"{_stamp()}  {reason[:1].upper() + reason[1:]}")
    try:
        RUNNING.unlink()
    except OSError:
        pass


def tail(lines: int = 200) -> str:
    """The end of the log (and of the low-level crash detail, if it has anything)."""
    out = []
    for path in (LOG.with_suffix(".log.1"), LOG):
        try:
            out += path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
    text = "\n".join(out[-lines:])
    try:
        detail = LOG.with_name("crash-detail.log").read_text(encoding="utf-8", errors="replace")
        chunks = [c for c in detail.split("\n--- started ") if "Fatal Python error" in c or "Thread 0x" in c]
        if chunks:
            text += "\n\nLow-level crash detail (faulthandler):\n--- started " + chunks[-1][-4000:]
    except OSError:
        pass
    return text or "Nothing logged yet."


def recent_problem(hours: float = 24) -> str:
    """A one-line summary of the latest crash or error in the last day, for the status card."""
    try:
        lines = LOG.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    cutoff = time.time() - hours * 3600
    for line in reversed(lines):
        if ("ERROR" in line or "CRASH" in line or "without shutting down" in line) and line[:4].isdigit():
            try:
                when = datetime.strptime(line[:19], "%Y-%m-%d %H:%M:%S").timestamp()
            except ValueError:
                continue
            if when >= cutoff:
                return line[:200]
            break
    return ""
