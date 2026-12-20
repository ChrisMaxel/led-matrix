"""Spotify "now playing" through the Spotify Web API.

One-time setup (see README > Spotify):
  1. Create an app at https://developer.spotify.com/dashboard with the redirect
     URI  http://127.0.0.1:8888/callback  and put its client id/secret in config.toml.
  2. Run  python -m ledmatrix.sources.spotify  and log in. This saves a token to
     assets/cache/spotify_token.json, which is refreshed automatically after that.
     (On a Pi over SSH, add --paste and paste the address the browser ends up on.)
"""

from __future__ import annotations

import base64
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

AUTH_URL = "https://accounts.spotify.com/authorize"
TOKEN_URL = "https://accounts.spotify.com/api/token"
# Playback state: the current song plus which device it's playing on.
NOW_URL = "https://api.spotify.com/v1/me/player?additional_types=track,episode"
REDIRECT_URI = "http://127.0.0.1:8888/callback"
SCOPE = "user-read-currently-playing user-read-playback-state"
TOKEN_FILE = Path(__file__).resolve().parents[2] / "assets" / "cache" / "spotify_token.json"


@dataclass
class NowPlaying:
    title: str
    artist: str
    art_id: str            # stable id for caching the album art
    art_url: str
    duration_ms: int
    progress_ms: int
    is_playing: bool
    fetched_at: float      # time.monotonic() when this was read
    device: str = ""       # e.g. "Kitchen", "Living Room TV"

    def progress_now(self) -> int:
        """Playback position now, counting time since the last check."""
        ms = self.progress_ms
        if self.is_playing:
            ms += int((time.monotonic() - self.fetched_at) * 1000)
        return min(ms, self.duration_ms)


class SpotifyClient:
    def __init__(self, client_id: str, client_secret: str, token_file: Path = TOKEN_FILE):
        self.client_id = client_id
        self.client_secret = client_secret
        self.token_file = token_file
        self._access = ""
        self._expires = 0.0

    def authorized(self) -> bool:
        return bool(self.client_id and self.client_secret and self._refresh_token())

    def _refresh_token(self) -> str:
        if not self.token_file.exists():
            return ""
        return json.loads(self.token_file.read_text()).get("refresh_token", "")

    def _token_request(self, form: dict) -> dict:
        basic = base64.b64encode(f"{self.client_id}:{self.client_secret}".encode()).decode()
        req = urllib.request.Request(TOKEN_URL, data=urllib.parse.urlencode(form).encode(),
                                     headers={"Authorization": f"Basic {basic}",
                                              "Content-Type": "application/x-www-form-urlencoded"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.load(resp)

    def _save(self, token: dict) -> None:
        """Keep the refresh token (Spotify sometimes sends a new one)."""
        refresh = token.get("refresh_token") or self._refresh_token()
        self.token_file.parent.mkdir(parents=True, exist_ok=True)
        self.token_file.write_text(json.dumps({"refresh_token": refresh}))

    def _access_token(self) -> str:
        if self._access and time.time() < self._expires - 60:
            return self._access
        token = self._token_request({"grant_type": "refresh_token", "refresh_token": self._refresh_token()})
        if token.get("refresh_token"):
            self._save(token)
        self._access = token["access_token"]
        self._expires = time.time() + int(token.get("expires_in", 3600))
        return self._access

    def now_playing(self) -> NowPlaying | None:
        """What's playing on your account right now, or None if nothing is."""
        req = urllib.request.Request(NOW_URL, headers={"Authorization": f"Bearer {self._access_token()}"})
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                if resp.status == 204:
                    return None
                body = resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 401:          # token revoked or expired early: refresh next time
                self._access = ""
            raise
        if not body:
            return None
        data = json.loads(body)
        item = data.get("item")
        if not item:
            return None  # e.g. a private session or an ad
        if item.get("type") == "episode":
            artist = (item.get("show") or {}).get("name", "")
            images = item.get("images") or (item.get("show") or {}).get("images") or []
            art_id = (item.get("show") or {}).get("id", item.get("id", ""))
        else:
            artist = ", ".join(a.get("name", "") for a in item.get("artists", [])[:2])
            album = item.get("album") or {}
            images = album.get("images") or []
            art_id = album.get("id", "")
        smallest = min(images, key=lambda i: i.get("width") or 9999) if images else {}
        return NowPlaying(
            title=item.get("name", ""),
            artist=artist,
            art_id=art_id,
            art_url=smallest.get("url", ""),
            duration_ms=int(item.get("duration_ms") or 0),
            progress_ms=int(data.get("progress_ms") or 0),
            is_playing=bool(data.get("is_playing")),
            fetched_at=time.monotonic(),
            device=(data.get("device") or {}).get("name", ""),
        )


def authorize(client_id: str, client_secret: str, paste: bool = False) -> None:
    """Log in once in a browser and save a refresh token."""
    url = AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": client_id, "response_type": "code",
        "redirect_uri": REDIRECT_URI, "scope": SCOPE})
    print("Open this address and log in to Spotify:\n\n  " + url + "\n")
    if paste:
        print("After you approve, the browser will try to open 127.0.0.1 and fail.")
        redirected = input("Paste the full address from the browser's address bar here: ").strip()
        code = urllib.parse.parse_qs(urllib.parse.urlparse(redirected).query).get("code", [""])[0]
    else:
        code = _wait_for_code(url)
    if not code:
        sys.exit("No authorization code received.")
    client = SpotifyClient(client_id, client_secret)
    client._save(client._token_request({"grant_type": "authorization_code", "code": code,
                                        "redirect_uri": REDIRECT_URI}))
    print(f"Done. Token saved to {TOKEN_FILE}")


def _wait_for_code(url: str) -> str:
    """Catch Spotify's redirect on http://127.0.0.1:8888/callback."""
    import webbrowser
    from http.server import BaseHTTPRequestHandler, HTTPServer

    result = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 (http.server naming)
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            result["code"] = query.get("code", [""])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"Spotify connected. You can close this tab.")

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 8888), Handler)
    webbrowser.open(url)
    while "code" not in result:
        server.handle_request()
    server.server_close()
    return result["code"]


if __name__ == "__main__":
    from .. import config

    cfg = config.load().get("spotify", {})
    if not cfg.get("client_id") or not cfg.get("client_secret"):
        sys.exit("Put client_id and client_secret under [spotify] in config.toml first.")
    authorize(cfg["client_id"], cfg["client_secret"], paste="--paste" in sys.argv)
