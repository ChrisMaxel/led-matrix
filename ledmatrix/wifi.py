"""Wi-Fi on the Raspberry Pi: the network it's on, networks nearby, joining one, and a
setup network for when it can't join any.

Raspberry Pi OS (Bookworm and newer) runs Wi-Fi through NetworkManager, so this drives
its command-line tool, nmcli. Changing networks needs root, which the app has on the Pi.
On any other computer everything reports "not available" and the web page hides the
Wi-Fi controls, so this never touches a PC's or laptop's own network.

The setup network: when the Pi can't connect (a new home, a new router, a changed
password), it starts its own open Wi-Fi network, SETUP_SSID. A phone joins it and opens
http://10.42.0.1:<port> to pick the home network. If joining fails, the setup network
comes back so they can try again. How long it waits first:
  - no saved networks at all (a gift's first start-up):     NOTHING_SAVED_GRACE
  - saved networks, but a scan shows none of them nearby:   NOT_NEARBY_GRACE
  - otherwise (one is nearby, or can't tell):                OFFLINE_GRACE
"""

from __future__ import annotations

import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

SETUP_SSID = "LED-Matrix-Setup"
SETUP_CONNECTION = "ledmatrix-setup"   # NetworkManager's name for the setup network
SETUP_ADDRESS = "10.42.0.1"            # NetworkManager's own address on a shared network

CHECK_EVERY = 5.0       # seconds between connection checks
OFFLINE_GRACE = 90.0    # seconds without a connection before starting the setup network
NOTHING_SAVED_GRACE = 10.0   # ... when no Wi-Fi network is saved at all
NOT_NEARBY_GRACE = 45.0      # ... when none of the saved ones shows up in a scan
NEARBY_LOOK_EVERY = 15.0     # seconds between those scans while offline
RETRY_AFTER = 600.0     # seconds nobody used the setup page before looking for saved networks again
RETRY_FOR = 45.0        # seconds to give saved networks to connect on such a retry


class WifiError(Exception):
    pass


_busy = threading.Lock()       # held while joining, forgetting or switching networks
_mode: str | None = None       # "connected", "wired", "setup", "offline", "connecting"; None = not watching
_connecting = ""               # the network being joined right now
_last_error = ""               # why the last join failed, for the page and the panel
_setup_started = 0.0           # time.monotonic() the setup network last came up
_last_visit = 0.0              # time.monotonic() someone last used the page over the setup network
_scan_cache: list[dict] = []   # networks seen just before the setup network started
_supported: bool | None = None
_device = ""


# -- talking to NetworkManager -----------------------------------------------------

def _run(args: list[str], timeout: float = 30) -> str:
    try:
        r = subprocess.run(["nmcli", *args], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise WifiError("the network didn't answer in time")
    except OSError as exc:
        raise WifiError(str(exc))
    if r.returncode != 0:
        raise WifiError((r.stderr or r.stdout).strip() or f"nmcli failed ({r.returncode})")
    return r.stdout


def split_fields(line: str) -> list[str]:
    """One line of `nmcli -t` output. Fields are separated by ':'; a ':' or '\\' inside
    a field (a network called "Home:2", say) comes escaped with a backslash."""
    fields, cur, escaped = [], [], False
    for ch in line:
        if escaped:
            cur.append(ch)
            escaped = False
        elif ch == "\\":
            escaped = True
        elif ch == ":":
            fields.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    fields.append("".join(cur))
    return fields


def _rows(out: str, count: int) -> list[list[str]]:
    rows = []
    for line in out.splitlines():
        if line.strip():
            f = split_fields(line)
            rows.append((f + [""] * count)[:count])
    return rows


def friendly(message: str) -> str:
    """nmcli's error, in words someone setting up a gift would understand."""
    m = message.lower()
    if "secrets were required" in m or "no secrets" in m or "802-1x" in m:
        return "the password was wrong"
    if "no network with ssid" in m:
        return "couldn't find that network. Check the name, or move the ticker closer to the router"
    if "psk" in m and "invalid" in m:
        return "Wi-Fi passwords are 8 to 63 characters"
    if "timeout" in m or "timed out" in m or "didn't answer" in m:
        return "the network didn't answer in time"
    return message.removeprefix("Error: ").strip()


def supported() -> bool:
    """True on a Raspberry Pi with NetworkManager and a Wi-Fi chip."""
    global _supported, _device
    if _supported is None:
        _supported = False
        try:
            model = Path("/proc/device-tree/model").read_text(errors="ignore")
        except OSError:
            model = ""
        if sys.platform.startswith("linux") and "Raspberry Pi" in model and shutil.which("nmcli"):
            for attempt in range(5):         # NetworkManager may still be starting up
                try:
                    wifi = [d for d in _devices() if d["type"] == "wifi"]
                    if wifi:
                        _device, _supported = wifi[0]["device"], True
                    break
                except WifiError:
                    time.sleep(1)
    return _supported


def _devices() -> list[dict]:
    out = _run(["-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device"])
    return [{"device": d, "type": t, "state": s, "connection": c} for d, t, s, c in _rows(out, 4)]


def detect_mode() -> str:
    devices = _devices()
    wifi = next((d for d in devices if d["device"] == _device), None)
    if wifi and wifi["state"].startswith("connected") and wifi["connection"] == SETUP_CONNECTION:
        return "setup"
    if any(d["type"] == "ethernet" and d["state"].startswith("connected") for d in devices):
        return "wired"
    if wifi and wifi["state"].startswith("connected"):
        return "connected"
    if wifi and wifi["state"].startswith("connecting"):
        return "connecting"
    return "offline"


def scan(rescan: bool = True) -> list[dict]:
    """Networks in range, strongest first, one entry per name."""
    def listing(fresh: bool) -> str:
        return _run(["-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY,CHAN", "device", "wifi", "list",
                     "--rescan", "yes" if fresh else "no", "ifname", _device], timeout=25)
    try:
        out = listing(rescan)
    except WifiError:
        if not rescan:
            raise
        out = listing(False)      # can't scan right now (the setup network is up): use what it saw last
    best: dict[str, dict] = {}
    for in_use, ssid, signal, security, chan in _rows(out, 5):
        if not ssid or ssid == SETUP_SSID:
            continue                                  # hidden networks have no name to show
        try:
            strength, channel = int(signal or 0), int(chan or 0)
        except ValueError:
            strength, channel = 0, 0
        net = {"ssid": ssid, "signal": strength, "secure": security.strip() not in ("", "--"),
               "band": "5 GHz" if channel > 14 else "2.4 GHz", "in_use": in_use.strip() == "*"}
        old = best.get(ssid)
        if old is None or net["signal"] > old["signal"] or net["in_use"]:
            net["in_use"] = net["in_use"] or bool(old and old["in_use"])
            best[ssid] = net
    return sorted(best.values(), key=lambda n: (not n["in_use"], -n["signal"]))


def saved() -> list[dict]:
    """Wi-Fi networks the Pi remembers (not counting its own setup network)."""
    out = _run(["-t", "-f", "NAME,UUID,TYPE,DEVICE", "connection", "show"])
    nets = []
    for name, uuid, kind, device in _rows(out, 4):
        if kind not in ("802-11-wireless", "wifi") or name == SETUP_CONNECTION:
            continue
        props = {}
        try:
            lines = _run(["-t", "-f", "802-11-wireless.ssid,802-11-wireless.hidden",
                          "connection", "show", "uuid", uuid])
            for line in lines.splitlines():
                key, _, value = line.partition(":")
                props[key.strip()] = value.replace("\\:", ":").replace("\\\\", "\\")
        except WifiError:
            pass
        ssid = props.get("802-11-wireless.ssid", "")
        hidden = props.get("802-11-wireless.hidden", "").strip().lower() in ("yes", "true")
        nets.append({"name": name, "uuid": uuid, "ssid": ssid or name, "active": bool(device), "hidden": hidden})
    return nets


def _grace() -> float:
    """How long to wait offline before starting the setup network (see the top of this file)."""
    nets = saved()
    if not nets:
        return NOTHING_SAVED_GRACE
    if any(n["hidden"] for n in nets):
        return OFFLINE_GRACE                 # hidden networks don't show in scans
    try:
        nearby = {n["ssid"] for n in scan(rescan=True)}
    except WifiError:
        return OFFLINE_GRACE                 # can't scan right now (busy connecting): can't tell
    return OFFLINE_GRACE if nearby & {n["ssid"] for n in nets} else NOT_NEARBY_GRACE


def _signal_now() -> tuple[str, int]:
    for n in scan(rescan=False):
        if n["in_use"]:
            return n["ssid"], n["signal"]
    return "", 0


def _delete_profiles(ssid: str) -> None:
    for net in saved():
        if net["ssid"] == ssid:
            try:
                _run(["connection", "delete", "uuid", net["uuid"]])
            except WifiError:
                pass


def _wait_connected(seconds: float) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        time.sleep(3)
        try:
            if detect_mode() in ("connected", "wired"):
                return True
        except WifiError:
            pass
    return False


# -- the setup network ----------------------------------------------------------------

def start_setup() -> None:
    """Turn the Pi's Wi-Fi into the open setup network. Call with _busy held."""
    global _scan_cache, _setup_started, _mode
    try:
        _scan_cache = scan(rescan=True)      # the list to offer, while the radio can still scan
    except WifiError:
        pass
    try:
        _run(["connection", "delete", "id", SETUP_CONNECTION])
    except WifiError:
        pass                                 # it didn't exist yet
    _run(["connection", "add", "type", "wifi", "ifname", _device, "con-name", SETUP_CONNECTION,
          "autoconnect", "no", "ssid", SETUP_SSID, "802-11-wireless.mode", "ap",
          "802-11-wireless.band", "bg", "ipv4.method", "shared", "ipv6.method", "disabled"])
    _run(["connection", "up", "id", SETUP_CONNECTION], timeout=40)
    _setup_started = time.monotonic()
    _mode = "setup"


def stop_setup() -> None:
    try:
        _run(["connection", "down", "id", SETUP_CONNECTION], timeout=20)
    except WifiError:
        pass


def note_visit() -> None:
    """Someone is using the page over the setup network: don't switch it off under them."""
    global _last_visit
    _last_visit = time.monotonic()


def _retry_saved() -> None:
    """The setup network has sat unused for a while: if a saved network may be in range
    (the power came back before the router did, say), give it a chance to connect."""
    global _mode
    nets = saved()
    if not nets:
        return
    try:
        visible = {n["ssid"] for n in scan(rescan=True)}
        if not visible & {n["ssid"] for n in nets}:
            return                           # scanned fine and none of them is around
    except WifiError:
        pass                                 # couldn't scan with the setup network up: just try
    with _busy:
        stop_setup()
        if _wait_connected(RETRY_FOR):
            _mode = detect_mode()
            return
        start_setup()


def _watch(stop: threading.Event) -> None:
    global _mode, _setup_started
    offline_since: float | None = None
    grace, next_look = OFFLINE_GRACE, 0.0
    first = True
    while first or not stop.wait(CHECK_EVERY):   # the first check right away (start-up screen)
        first = False
        if _busy.locked():
            continue
        try:
            mode = detect_mode()
            _mode = mode
            now = time.monotonic()
            if mode in ("connected", "wired"):
                offline_since = None
            elif mode == "setup":
                offline_since = None
                if now - max(_setup_started, _last_visit) >= RETRY_AFTER:
                    _setup_started = now     # next look in another RETRY_AFTER, whatever happens
                    _retry_saved()
            else:
                if offline_since is None:
                    offline_since, grace, next_look = now, OFFLINE_GRACE, now + NOTHING_SAVED_GRACE
                if now >= next_look:         # is a saved network even nearby?
                    grace, next_look = _grace(), now + NEARBY_LOOK_EVERY
                if now - offline_since >= grace:
                    with _busy:
                        start_setup()
                    offline_since = None
        except Exception:                    # never let a hiccup stop the watching
            continue


def start_watcher() -> threading.Event:
    """Check the connection every few seconds and start the setup network when needed."""
    stop = threading.Event()
    threading.Thread(target=_watch, args=(stop,), daemon=True, name="wifi").start()
    return stop


def mode() -> str | None:
    """The last connection state the watcher saw (no nmcli call), or None if not watching."""
    return _mode


# -- what the web page asks for ----------------------------------------------------------

def overview(rescan: bool = False) -> dict:
    if not supported():
        return {"available": False}
    m = "connecting" if _connecting else detect_mode()
    try:
        networks = scan(rescan=rescan)
    except WifiError:
        networks = []
    if not networks and m == "setup":
        networks = _scan_cache
    ssid, signal = ("", 0)
    if m == "connected":
        try:
            ssid, signal = _signal_now()
        except WifiError:
            pass
    try:
        remembered = saved()
    except WifiError:
        remembered = []
    return {
        "available": True,
        "mode": m,
        "ssid": ssid,
        "signal": signal,
        "connecting": _connecting,
        "last_error": _last_error,
        "hostname": socket.gethostname(),
        "setup_ssid": SETUP_SSID,
        "setup_address": SETUP_ADDRESS,
        "networks": networks,
        "saved": remembered,
    }


def panel_info() -> dict:
    """For the setup screen on the panel (no nmcli calls)."""
    short = ""
    if _last_error:
        short = "WRONG PASSWORD - TRY AGAIN" if "password was wrong" in _last_error else "COULDN'T JOIN - TRY AGAIN"
    return {"connecting": _connecting, "error": short, "ssid": SETUP_SSID, "address": SETUP_ADDRESS}


def _join(ssid: str, password: str, hidden: bool) -> None:
    global _connecting, _last_error, _mode
    with _busy:
        _connecting, _last_error = ssid, ""
        was_setup = _mode == "setup"
        try:
            time.sleep(2)                    # let the page get its answer before the network drops
            _delete_profiles(ssid)           # an old profile may hold an old password
            if was_setup:
                stop_setup()
                time.sleep(2)
            try:
                scan(rescan=True)            # so NetworkManager knows the network is there
            except WifiError:
                pass
            args = ["--wait", "45", "device", "wifi", "connect", ssid]
            if password:
                args += ["password", password]
            args += ["ifname", _device, "name", ssid]
            if hidden:
                args += ["hidden", "yes"]
            _run(args, timeout=60)
            _mode = "connected"
        except WifiError as exc:
            _last_error = f"Couldn't join {ssid}: {friendly(str(exc))}"
            try:
                _delete_profiles(ssid)       # don't keep retrying a wrong password
            except WifiError:
                pass
            if was_setup or not _wait_connected(30):
                try:
                    start_setup()
                except WifiError:
                    _mode = "offline"        # the watcher tries again
        finally:
            _connecting = ""


def start_join(ssid: str, password: str = "", hidden: bool = False) -> None:
    """Join a network in the background. The page's own connection may drop meanwhile."""
    if not supported():
        raise WifiError("Wi-Fi can only be changed on the Raspberry Pi")
    if _busy.locked():
        raise WifiError("the ticker is already changing networks. Wait a minute and try again")
    threading.Thread(target=_join, args=(ssid, password, hidden), daemon=True, name="wifi-join").start()


def _forget_active(uuid: str) -> None:
    with _busy:
        time.sleep(2)
        try:
            _run(["connection", "delete", "uuid", uuid])
        except WifiError:
            pass
        try:
            start_setup()
        except WifiError:
            pass


def forget(uuid: str) -> bool:
    """Forget a saved network. Forgetting the one in use disconnects and starts the
    setup network (returns True), handy for testing setup or before giving it away."""
    if not supported():
        raise WifiError("Wi-Fi can only be changed on the Raspberry Pi")
    net = next((n for n in saved() if n["uuid"] == uuid), None)
    if net is None:
        raise WifiError("that network isn't saved any more")
    if net["active"]:
        if _busy.locked():
            raise WifiError("the ticker is already changing networks. Wait a minute and try again")
        threading.Thread(target=_forget_active, args=(uuid,), daemon=True, name="wifi-forget").start()
        return True
    _run(["connection", "delete", "uuid", uuid])
    return False
