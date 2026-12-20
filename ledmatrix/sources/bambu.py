"""Bambu Lab printer status over the printer's local MQTT connection.

Needs: pip install paho-mqtt, plus the printer's IP address, serial number and
LAN access code (on the printer: Settings > LAN Only / Network). On current
firmware the printer must be in LAN Only Mode with Developer Mode on for this
to connect (see README > Bambu printer).
"""

from __future__ import annotations

import importlib.util
import json
import ssl
import threading
import time
from dataclasses import dataclass


def available() -> bool:
    return importlib.util.find_spec("paho") is not None


@dataclass
class PrintStatus:
    state: str              # IDLE, PREPARE, RUNNING, PAUSE, FINISH, FAILED
    percent: int
    remaining_min: int
    job: str
    layer: int
    total_layers: int
    filament: str           # e.g. "PLA"
    filament_color: tuple[int, int, int] | None


def _merge(into: dict, new: dict) -> None:
    """P1/A1 printers send only what changed, so fold each report into the last."""
    for k, v in new.items():
        if isinstance(v, dict) and isinstance(into.get(k), dict):
            _merge(into[k], v)
        else:
            into[k] = v


def _color(hex_rgba: str) -> tuple[int, int, int] | None:
    try:
        return int(hex_rgba[0:2], 16), int(hex_rgba[2:4], 16), int(hex_rgba[4:6], 16)
    except (TypeError, ValueError):
        return None


class BambuPrinter:
    PORT = 8883
    FULL_STATUS_EVERY = 300.0   # seconds; ask for everything now and then, in case we missed a change

    def __init__(self, host: str, serial: str, access_code: str):
        self.host = host
        self.serial = serial
        self.access_code = access_code
        self.connected = False
        self.last_report = 0.0
        self._state: dict = {}
        self._lock = threading.Lock()
        self._client = None
        self._last_full = 0.0

    def connect(self) -> None:
        import paho.mqtt.client as mqtt

        try:
            client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        except AttributeError:        # paho-mqtt 1.x
            client = mqtt.Client()
        client.username_pw_set("bblp", self.access_code)
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE   # the printer uses a self-signed certificate
        client.tls_set_context(ctx)
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message
        client.connect(self.host, self.PORT, keepalive=60)
        client.loop_start()
        self._client = client

    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        failed = reason_code.is_failure if hasattr(reason_code, "is_failure") else reason_code != 0
        if failed:  # usually a wrong access code, or Developer Mode is off
            return
        self.connected = True
        client.subscribe(f"device/{self.serial}/report")
        self.request_full_status()

    def _on_disconnect(self, client, userdata, *args):
        self.connected = False

    def _on_message(self, client, userdata, msg):
        try:
            report = json.loads(msg.payload).get("print")
        except (ValueError, AttributeError):
            return
        if isinstance(report, dict):
            with self._lock:
                _merge(self._state, report)
            self.last_report = time.time()

    def request_full_status(self) -> None:
        if self._client is not None:
            self._last_full = time.monotonic()
            self._client.publish(f"device/{self.serial}/request", json.dumps(
                {"pushing": {"sequence_id": "0", "command": "pushall", "version": 1, "push_target": 1}}))

    def poll(self) -> None:
        """Connect if needed and keep the status fresh. Safe to call often."""
        if self._client is None:
            self.connect()
        elif self.connected and time.monotonic() - self._last_full > self.FULL_STATUS_EVERY:
            self.request_full_status()

    def status(self) -> PrintStatus | None:
        with self._lock:
            s = json.loads(json.dumps(self._state))  # a private copy
        if "gcode_state" not in s:
            return None
        filament, color = "", None
        ams = s.get("ams") or {}
        tray_now = str(ams.get("tray_now", "255"))
        tray = None
        if tray_now.isdigit() and int(tray_now) < 254:          # a slot in an AMS / AMS lite
            unit, slot = divmod(int(tray_now), 4)
            units = ams.get("ams") or []
            if unit < len(units):
                trays = units[unit].get("tray") or []
                tray = next((t for t in trays if str(t.get("id")) == str(slot)), None)
        if tray is None:
            tray = s.get("vt_tray")                              # the external spool
        if isinstance(tray, dict):
            filament, color = tray.get("tray_type", ""), _color(tray.get("tray_color", ""))
        return PrintStatus(
            state=str(s.get("gcode_state", "IDLE")).upper(),
            percent=int(s.get("mc_percent") or 0),
            remaining_min=int(s.get("mc_remaining_time") or 0),
            job=s.get("subtask_name") or s.get("gcode_file") or "",
            layer=int(s.get("layer_num") or 0),
            total_layers=int(s.get("total_layer_num") or 0),
            filament=filament,
            filament_color=color,
        )
