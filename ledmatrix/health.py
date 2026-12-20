"""How the device and the app are doing: network, temperature, load, memory, disk,
uptime, and which screens' data is failing. Used by the status screen and the web page.

Pi-specific readings (CPU temperature, memory) come from /sys and /proc; on other
computers those just show as unknown.
"""

from __future__ import annotations

import os
import shutil
import socket
import time
from datetime import datetime
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent


def local_ip() -> str:
    """This device's address on the home network (no traffic is actually sent)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def internet_ok(timeout: float = 2.0) -> bool:
    try:
        socket.create_connection(("1.1.1.1", 443), timeout=timeout).close()
        return True
    except OSError:
        return False


def cpu_temp() -> float | None:
    """Celsius, on a Raspberry Pi."""
    try:
        return int(Path("/sys/class/thermal/thermal_zone0/temp").read_text()) / 1000
    except (OSError, ValueError):
        return None


def cpu_load() -> float | None:
    """Average load over the last minute, as % of all cores."""
    try:
        return os.getloadavg()[0] / (os.cpu_count() or 1) * 100
    except (AttributeError, OSError):
        return None


def memory_used() -> float | None:
    """% of RAM in use."""
    try:
        info = {line.split(":")[0]: int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()}
        return 100 * (1 - info["MemAvailable"] / info["MemTotal"])
    except (OSError, KeyError, ValueError, IndexError):
        return None


def disk_used() -> float:
    usage = shutil.disk_usage(PROJECT)
    return 100 * usage.used / usage.total


def system_uptime() -> float | None:
    try:
        return float(Path("/proc/uptime").read_text().split()[0])
    except (OSError, ValueError):
        return None


def duration(seconds: float | None) -> str:
    """93784 -> '1D 2H'."""
    if seconds is None:
        return "?"
    m = int(seconds // 60)
    d, h, m = m // 1440, m // 60 % 24, m % 60
    return f"{d}D {h}H" if d else (f"{h}H {m}M" if h else f"{m}M")


def screen_status(app) -> list[dict]:
    """One row per data screen: its name, whether its data is OK, the error if not."""
    rows = []
    for s in getattr(app, "screens", []):
        if s.refresh_interval <= 0 or not s.entry:
            continue
        err = s.last_error
        rows.append({
            "screen": s.entry,
            "active": s.active(),
            "ok": err is None,
            "error": f"{type(err).__name__}: {err}"[:120] if err else "",
            "updated": s.last_update.strftime("%H:%M:%S") if s.last_update else "",
        })
    return rows


_throttle_cache: tuple[float, int | None] = (-1e9, None)


def throttled() -> int | None:
    """The Pi's power and heat warning flags (vcgencmd get_throttled), or None off a Pi.
    1 = under-voltage now, 0x10000 = under-voltage since it started; 4/0x40000 = slowed
    down (heat or power)."""
    global _throttle_cache
    now = time.monotonic()
    if now - _throttle_cache[0] < 30:
        return _throttle_cache[1]
    value = None
    try:
        import subprocess

        out = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=3)
        if out.returncode == 0 and "=" in out.stdout:
            value = int(out.stdout.strip().split("=")[1], 16)
    except (OSError, ValueError, subprocess.SubprocessError):
        value = None
    _throttle_cache = (now, value)
    return value


def power_note(flags: int | None) -> str:
    if flags is None:
        return ""
    if flags & 0x1:
        return "Too little power right now"
    if flags & 0x10000:
        return "Power dipped since it started"
    if flags & 0x40004:
        return "Slowed down (heat or power)"
    return "OK"


def snapshot(app=None, web_url: str = "", internet: bool | None = None) -> dict:
    from . import crashlog

    screens = screen_status(app) if app else []
    failing = [r for r in screens if r["active"] and not r["ok"]]
    temp = cpu_temp()
    power = power_note(throttled())
    return {
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "web_url": web_url,
        "ip": local_ip(),
        "internet": internet_ok() if internet is None else internet,
        "cpu_temp": temp,
        "cpu_load": cpu_load(),
        "memory": memory_used(),
        "disk": disk_used(),
        "app_uptime": duration(time.time() - app.started) if app else "?",
        "system_uptime": duration(system_uptime()),
        "fps": round(getattr(app, "measured_fps", 0.0), 1) if app else 0,
        "dim": getattr(getattr(app, "display", None), "dim", 1.0),
        "screens": screens,
        "failing": failing,
        "power": power,
        "problem": crashlog.recent_problem(),
        "ok": not failing and (temp is None or temp < 75) and power in ("", "OK"),
    }
