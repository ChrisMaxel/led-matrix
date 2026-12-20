"""A virtual pet that lives on the panel: a pixel dog (or cat) that walks back and forth,
sleeps at night, gets hungry and bored, and that you feed, play with and pat from the
web page's Play page (http://<the Pi>:8080/play) on your phone.

Its state is kept in state/pet.json next to config.toml (git never uploads it), so it
remembers how long it's been since you fed it, even across restarts.
"""

from __future__ import annotations

import json
import math
import random
import threading
import time
from datetime import datetime

from PIL import Image, ImageDraw

from ...canvas import Frame
from ...config import ROOT
from ...fonts import FONT_3X5, FONT_5X7
from ..base import AnimatedScreen
from .sprites import Particles, flip, is_night, paste, scale, sky_colors, sprite, text, vgradient

STATE_PATH = ROOT / "state" / "pet.json"
_lock = threading.Lock()

HUNGER_PER_HOUR = (11.0, 3.0)      # awake, asleep (100 = starving)
BOREDOM_PER_HOUR = (8.0, 1.5)      # happiness lost per hour
SHOW_ACTION = 45.0                 # seconds an action shows on the panel after you tap it


# -- the pet's state -----------------------------------------------------------------------

def _hour(now: datetime) -> float:
    return now.hour + now.minute / 60


def asleep(cfg_pet: dict, now: datetime | None = None) -> bool:
    now = now or datetime.now()
    bed, wake = _clock(cfg_pet.get("bedtime", "21:30")), _clock(cfg_pet.get("wake_up", "07:00"))
    h = _hour(now)
    return (h >= bed or h < wake) if bed > wake else bed <= h < wake


def _clock(value: str) -> float:
    try:
        hh, _, mm = str(value).partition(":")
        return int(hh) + int(mm or 0) / 60
    except ValueError:
        return 0.0


def load(cfg_pet: dict | None = None) -> dict:
    """The pet's state, brought up to now (hunger and boredom grow while you're away)."""
    cfg_pet = cfg_pet or {}
    with _lock:
        try:
            state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            state = {"hunger": 20.0, "happy": 80.0, "born": time.time(), "updated": time.time(),
                     "action": "", "action_at": 0.0, "fed": 0, "played": 0, "patted": 0}
        now = time.time()
        hours = max(0.0, min(72.0, (now - state.get("updated", now)) / 3600))
        sleeping = asleep(cfg_pet)
        state["hunger"] = min(100.0, state["hunger"] + hours * HUNGER_PER_HOUR[sleeping])
        state["happy"] = max(0.0, state["happy"] - hours * BOREDOM_PER_HOUR[sleeping])
        state["updated"] = now
        return state


def save(state: dict) -> None:
    with _lock:
        STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = STATE_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(state), encoding="utf-8")
        tmp.replace(STATE_PATH)


def act(action: str, cfg_pet: dict | None = None) -> dict:
    """Feed, play or pat. Returns the new state and what the pet thought of it."""
    state = load(cfg_pet)
    note = ""
    if action == "feed":
        if state["hunger"] < 8:
            note = "Not hungry right now."
            state["happy"] = max(0.0, state["happy"] - 2)
        else:
            state["hunger"] = max(0.0, state["hunger"] - 45)
            state["happy"] = min(100.0, state["happy"] + 5)
            state["fed"] = state.get("fed", 0) + 1
            note = "Yum!"
    elif action == "play":
        state["happy"] = min(100.0, state["happy"] + 30)
        state["hunger"] = min(100.0, state["hunger"] + 3)
        state["played"] = state.get("played", 0) + 1
        note = "Fetch!"
    elif action == "pat":
        state["happy"] = min(100.0, state["happy"] + 12)
        state["patted"] = state.get("patted", 0) + 1
        note = "Tail wags."
    else:
        raise ValueError("unknown action")
    state["action"], state["action_at"] = action, time.time()
    save(state)
    return {**summary(state, cfg_pet), "note": note}


def mood(state: dict, sleeping: bool) -> str:
    if sleeping:
        return "SLEEPING"
    if state["hunger"] >= 70:
        return "STARVING" if state["hunger"] >= 90 else "HUNGRY"
    if state["happy"] < 30:
        return "BORED"
    if state["happy"] >= 75 and state["hunger"] < 40:
        return "HAPPY"
    return "OK"


def summary(state: dict, cfg_pet: dict | None = None) -> dict:
    cfg_pet = cfg_pet or {}
    sleeping = asleep(cfg_pet)
    return {"name": cfg_pet.get("name") or "Pixel", "kind": cfg_pet.get("kind", "dog"),
            "hunger": round(state["hunger"]), "happy": round(state["happy"]),
            "mood": mood(state, sleeping).title(), "asleep": sleeping,
            "age_days": int((time.time() - state.get("born", time.time())) // 86400),
            "fed": state.get("fed", 0), "played": state.get("played", 0), "patted": state.get("patted", 0)}


# -- pixel art ------------------------------------------------------------------------------

def _pet_art(kind: str) -> dict[str, list[Image.Image]]:
    """Right-facing frames: walk (2), sit, eat, sleep, jump."""
    if kind == "cat":
        pal = {"b": (230, 140, 50), "d": (170, 90, 30), "w": (255, 240, 220), "e": (60, 220, 90),
               "n": (255, 120, 150)}
        head = ["........d.d.", ".......bbbbb", "t......bebeb", "t......bbnbb"]
        body = ["tbbbbbbbbbb.", ".bbbbbbbbb.."]
    else:
        pal = {"b": (200, 140, 80), "d": (120, 75, 35), "w": (255, 240, 220), "e": (30, 30, 30),
               "n": (40, 30, 30)}
        head = [".......dd...", ".......bbbb.", "t......bebbn", ".t.....bbbb."]
        body = [".tbbbbbbbbd.", "..bbbbbbbb.."]
    walk1 = head + body + ["..b.b..b.b..", ".b...b..b.b."]
    walk2 = head + body + ["...bb...bb..", "...b....b..."]
    sit = [r for r in head] + [".tbbbbbbb...", "..bbbbbbbb..", "..bb.bbbbb..", "..bb..b.b..."]
    eat = ["............", ".......dd...", "t......bbbb.", ".tbbbbbbbebb", "..bbbbbbbbbn",
           "..bbbbbbbb..", "..b.b..b.b..", "..b.b..b.b.."]
    sleep = ["............", "............", "............", "............", ".......dd...",
             "..bbbbbbbbb.", "tbbbbbbbbbbb", "dbbbbbbbbbbb"]
    jump = head + [".tbbbbbbbbd.", "..bbbbbbbb..", ".b........b.", "b..........b"]
    make = lambda rows: _double(sprite(rows, pal))
    return {"walk": [make(walk1), make(walk2)], "sit": [make(sit)], "eat": [make(eat)],
            "sleep": [make(sleep)], "jump": [make(jump)]}


def _double(img: Image.Image) -> Image.Image:
    return img.resize((img.width * 2, img.height * 2), Image.NEAREST)


HEART = sprite([".r.r.", "rrrrr", "rrrrr", ".rrr.", "..r.."], {"r": (255, 60, 90)})
BONE = sprite(["w...w", ".www.", "w...w"], {"w": (240, 230, 210)})
BOWL = _double(sprite(["bbbbbbb", ".bbbbb."], {"b": (60, 120, 255)}))
FOOD = _double(sprite(["..fff..", ".fffff."], {"f": (160, 90, 40)}))
BALL = sprite([".g.", "ggg", ".g."], {"g": (190, 255, 40)})


class PetScreen(AnimatedScreen):
    fun = True
    fps = 24.0
    hold = 14.0

    def __init__(self, cfg_pet: dict):
        super().__init__()
        self.cfg_pet = dict(cfg_pet)
        self.name = (self.cfg_pet.get("name") or "Pixel").upper()[:10]
        self.art = _pet_art(self.cfg_pet.get("kind", "dog"))
        self.rng = random.Random()
        self.state = load(self.cfg_pet)
        self.refresh_interval = 60.0

    def update_data(self) -> None:
        state = load(self.cfg_pet)
        save(state)
        self.state = state

    def start(self) -> None:
        self.state = load(self.cfg_pet)
        w = self.panel_width
        self.home_x = 3                                  # dog house on the left
        self.bowl_x = 33
        self.x = float(self.rng.randint(55, max(56, w - 90)))
        self.face = 1
        self.goal = self.x
        self.pause = 1.0
        self.mode = "wander"
        self.t = 0.0
        self.fx = Particles()
        self.ball: list[float] | None = None
        self.bubble = ""
        self.bubble_t = 0.0
        self.hearts: list[list[float]] = []
        self.sleeping = asleep(self.cfg_pet)
        since = time.time() - self.state.get("action_at", 0)
        self.action = self.state.get("action", "") if since < SHOW_ACTION else ""
        self.scene = self._scene()
        if self.action == "feed":
            self.mode, self.goal = "to_bowl", self.bowl_x + 12
        elif self.action == "play":
            self.mode = "fetch"
            self.ball = [self.x, 10.0, 70.0 * (1 if self.x < w / 2 else -1), -40.0]
        elif self.action == "pat":
            self.mode, self.pause = "loved", 4.0
        elif self.sleeping:
            self.mode, self.x = "sleep", float(self.home_x + 30)
        elif self.state["hunger"] >= 70:
            self.mode, self.goal = "hungry", self.bowl_x + 12

    def _scene(self) -> Image.Image:
        w = self.panel_width
        hour = datetime.now().hour + datetime.now().minute / 60
        top, horizon = sky_colors(hour)
        img = vgradient(w, 32, top, horizon)
        d = ImageDraw.Draw(img)
        night = is_night(hour)
        if night:
            for _ in range(w // 6):
                d.point((self.rng.randrange(w), self.rng.randrange(18)), fill=(160, 160, 210))
            d.ellipse([w // 2, 2, w // 2 + 6, 8], fill=(240, 235, 200))
        k = 0.4 if night else 1.0
        d.rectangle([0, 27, w - 1, 31], fill=scale((40, 150, 50), k))
        for x in range(0, w, 3):
            d.point((x, 26), fill=scale((60, 190, 70), k))
        # dog house
        hx = self.home_x
        d.polygon([(hx - 2, 12), (hx + 13, 2), (hx + 28, 12)], fill=scale((190, 40, 40), k))
        d.rectangle([hx, 12, hx + 26, 26], fill=scale((170, 110, 60), k))
        for yy in range(15, 26, 3):
            d.line([(hx + 1, yy), (hx + 25, yy)], fill=scale((140, 85, 45), k))
        d.rectangle([hx + 8, 17, hx + 18, 26], fill=(10, 5, 0))
        d.pieslice([hx + 8, 13, hx + 18, 22], 180, 360, fill=(10, 5, 0))
        paste(img, BOWL, self.bowl_x, 23)
        if self.state["hunger"] < 50 or self.action == "feed":
            paste(img, FOOD, self.bowl_x, 19)
        return img

    # -- every frame --------------------------------------------------------------------------

    def render(self, dt: float) -> Frame:
        self.t += dt
        self._think(dt)
        self.fx.step(dt)
        for h in self.hearts:
            h[1] -= dt * 6
            h[2] -= dt
        self.hearts = [h for h in self.hearts if h[2] > 0]
        return Frame(self.panel_width, 32, self._draw().tobytes())

    def _say(self, words: str, seconds: float = 2.0):
        self.bubble, self.bubble_t = words, seconds

    def _think(self, dt: float):
        w, r = self.panel_width, self.rng
        self.bubble_t = max(0.0, self.bubble_t - dt)
        hungry = self.state["hunger"] >= 70
        if self.mode == "sleep":
            return
        if self.mode in ("to_bowl", "hungry") and abs(self.x - self.goal) < 1.5:
            if self.mode == "to_bowl":
                self.mode, self.pause = "eat", 5.0
            else:
                self.mode, self.pause = "beg", 3.0
                self._say("FOOD?", 3.0)
        if self.mode == "eat":
            self.pause -= dt
            if r.random() < dt * 3:
                self.hearts.append([self.x + 12, 8.0, 1.2])
            if self.pause <= 0:
                self.mode, self.goal, self.pause = "wander", self.x, 0.5
                self._say("YUM!", 1.5)
            return
        if self.mode == "beg":
            self.pause -= dt
            if self.pause <= 0:
                self.mode, self.goal = "wander", r.uniform(55, max(56, w - 90))
            return
        if self.mode == "loved":
            self.pause -= dt
            if r.random() < dt * 4:
                self.hearts.append([self.x + r.uniform(0, 20), 8.0, 1.4])
            if self.pause <= 0:
                self.mode = "wander"
            return
        if self.mode == "fetch" and self.ball:
            b = self.ball
            b[3] += 90 * dt
            b[0] += b[2] * dt
            b[1] += b[3] * dt
            if b[1] >= 23:
                b[1], b[3], b[2] = 23.0, -b[3] * 0.55, b[2] * 0.8
            if b[0] < 2 or b[0] > w - 4:
                b[2] = -b[2]
            self.goal = b[0] - 12
            if abs(self.x - self.goal) < 3 and b[1] > 16:
                self.ball, self.mode = None, "wander"
                self.fx.burst(r, self.x + 12, 16, 10, [(255, 255, 120), (190, 255, 40)], 25, 0.6, 20)
                self._say("GOT IT!", 1.8)
        if self.mode == "wander":
            if abs(self.x - self.goal) < 1:
                self.pause -= dt
                if self.pause <= 0:
                    self.goal = r.uniform(50, max(51, w - (90 if w >= 160 else 26)))
                    self.pause = r.uniform(1.0, 3.0)
                    if r.random() < 0.25 and not hungry:
                        self._say(r.choice(["WOOF!", "ARF!", "HI!"]) if self.cfg_pet.get("kind") != "cat"
                                  else r.choice(["MEOW", "PURR", "MRRP"]), 1.6)
        speed = 9.0 if hungry else (26.0 if self.mode == "fetch" else 14.0)
        if abs(self.goal - self.x) >= 1:
            step = max(-speed * dt, min(speed * dt, self.goal - self.x))
            self.x += step
            self.face = 1 if step > 0 else -1

    def _pose(self) -> Image.Image:
        if self.mode == "sleep":
            img = self.art["sleep"][0]
        elif self.mode == "eat":
            img = self.art["eat"][0] if int(self.t * 4) % 2 else self.art["sit"][0]
        elif self.mode == "fetch" and self.ball and abs(self.x - self.goal) < 14 and self.ball[1] < 18:
            img = self.art["jump"][0]
        elif abs(self.goal - self.x) >= 1:
            img = self.art["walk"][int(self.t * (5 if self.state["hunger"] >= 70 else 8)) % 2]
        else:
            img = self.art["sit"][0]
        return img if self.face > 0 else flip(img)

    def _draw(self) -> Image.Image:
        w = self.panel_width
        img = self.scene.copy()
        d = ImageDraw.Draw(img)
        pose = self._pose()
        y = 27 - pose.height
        jump = 0
        if self.mode == "fetch" and self.ball and abs(self.x - self.goal) < 14 and self.ball[1] < 18:
            jump = -6
        paste(img, pose, self.x, y + jump)
        if self.mode == "sleep":
            for k in range(3):
                phase = (self.t * 0.6 + k / 3) % 1
                text(d, "Z" if k % 2 else "z", round(self.x + 20 + phase * 8), round(10 - phase * 9),
                     scale((160, 180, 255), 1 - phase), FONT_5X7)
        if self.ball:
            paste(img, BALL, self.ball[0], self.ball[1])
        for x, hy, life in self.hearts:
            paste(img, HEART, x, hy)
        self.fx.draw(d)
        if self.bubble_t > 0 and self.bubble:
            tw = FONT_3X5.text_width(self.bubble)
            bx = max(1, min(w - tw - 5, round(self.x) + (24 if self.face > 0 else -tw - 4)))
            d.rectangle([bx, 3, bx + tw + 3, 10], fill=(245, 245, 245))
            text(d, self.bubble, bx + 2, 4, (20, 20, 20), FONT_3X5)
        elif self.mode in ("hungry", "beg") and int(self.t * 2) % 2 == 0:
            paste(img, BONE, round(self.x) + (26 if self.face > 0 else -8), 4)
        self._status(img, d)
        return img

    def _status(self, img, d):
        """Name, food and happiness meters at the right end (or a corner on a small panel)."""
        w = self.panel_width
        if w < 160:
            return
        x = w - 62
        d.rectangle([x - 3, 0, w - 1, 25], fill=(0, 0, 0))
        text(d, self.name, x, 1, (255, 230, 120), FONT_5X7)
        full = 5 - math.ceil(self.state["hunger"] / 20)
        happy = math.ceil(self.state["happy"] / 20)
        paste(img, BONE, x, 11)
        for k in range(5):
            d.rectangle([x + 8 + k * 5, 11, x + 11 + k * 5, 13],
                        fill=(240, 200, 120) if k < full else (50, 45, 40))
        paste(img, HEART, x, 17)
        for k in range(5):
            d.rectangle([x + 8 + k * 5, 18, x + 11 + k * 5, 20],
                        fill=(255, 70, 100) if k < happy else (55, 35, 40))
