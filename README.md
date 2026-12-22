# LED Matrix Info Display

Shows content like sports scores, weather and stocks on an RGB LED matrix panel.
All screens scroll past side by side as one continuous ticker. It also includes a
terminal simulator, so you can develop without the hardware. What to buy for the
real thing: [HARDWARE.md](HARDWARE.md).

## Run it

```
git clone https://github.com/ChrisMaxel/led-matrix.git
cd led-matrix
pip install -r requirements.txt
python run.py --display terminal           # the simulator, in this terminal
```

```
python run.py                              # run with the settings in config.toml
python run.py --list                       # every screen you can use
python run.py --screens weather,stocks     # try other screens without changing config.toml
python run.py --display terminal           # simulator, even if config.toml says rgbmatrix
python run.py --seconds 10                 # quit after 10 seconds
python run.py --no-web                     # without the settings web page
python run.py --no-boot                    # skip the start-up screen
python run.py --panels 2                   # a 2-panel display (128 wide), whatever config.toml says
```

To try one screen by itself (it doesn't change config.toml), see [Try a screen](#try-a-screen).

Press **Ctrl+C** to quit. The terminal simulator runs at 30 frames a second
(terminals can't draw faster); the real panel runs at `fps`. Needs Python 3.11+.
`pip install -r requirements.txt` adds Pillow (logos and pictures; the pixel art,
race, pet, radar and Packers scoreboard need it), tomlkit (saving from the web page),
the calendar libraries and tzdata (time zones for the world clocks on Windows).

**All settings live in `config.toml`:** which screens show and when, the panel,
brightness and dim times, and each screen's own settings. Change them from the **web page**
(below) or edit the file; either way the display picks up the change within a
second.

**config.toml is yours and stays on your device.** It holds your API keys, addresses,
calendars and the web page's password, so git ignores it: it's never uploaded, and
updates never touch it. The first time the app runs it makes config.toml from
`config.example.toml`, the safe example that ships with the code. When an update adds
a screen or setting to the example, run `python -m ledmatrix.config_update` (or
double-click **update-config.bat** on Windows) to copy just the new parts into your
config.toml; it never changes anything you've set, and a screen you deleted stays
deleted. The Pi does this by itself after every update.

## Web page

While the app runs, open **http://\<the Pi's address\>:8080** on a phone or computer
on your home network (the status screen shows the exact address). From there you can:

- turn screens on and off, put them in order, and give each one the days and times
  it shows (as many times a day as you like) and its own scroll speed
- open a screen to change its own settings right there: weather cities (found by
  "City, ST" or ZIP code), stock tickers, traffic routes, how many Steam games,
  calendars, college games, pixel-art animations, and so on
- dim the panel with a slider (it changes right away), and set times to dim it or
  turn it off, like overnight
- change the scroll speed and the gap between screens
- set the page's password and port, and whether the Wi-Fi setup network may start
- edit config.toml directly if you like (it's checked before saving): the number of
  panels, the start-up screen and the Pi's panel hardware are set only there
- watch a live preview of the panel, flash a test alert, and restart the app

Each section folds up like a section of config.toml (click its heading); the page
opens with only Screens open. Clicking the status badge at the top opens Status.

Changes collect in a **Save changes** bar at the bottom (Ctrl+S works too). The page
follows config.toml: save the file in VS Code and the page updates within two seconds.
If you have unsaved changes on the page when that happens, it says so instead of
throwing them away.

Only devices on your home network can open it; requests from anywhere else, or
from other websites, are refused. To also require a password, set one in the Web page
section, or `pin` under `[web]` (any text, e.g. `pin = "pick-something"`).

## Start-up screen

When the app starts, the panel shows **LED MATRIX** with a small byline and a loading
bar, centered between two little chip logos whose pins light up and whose LEDs then
cycle through the rainbow (on a single panel there's only room for the text). On the Pi the bar follows the Wi-Fi connection first ("CONNECTING TO WI-FI", up to 30
seconds), then each screen's first data ("LOADING WEATHER"), then "GETTING READY"
while every screen's picture is drawn, so the scrolling is smooth from the start (up
to 45 seconds in all). When it's done it shows the web page's address for a few
seconds and the ticker starts. If there's no Wi-Fi it hands over to
the Wi-Fi setup steps (below). It's never fully dark, even during an "off" dim time,
so whoever plugs it in can see it working. Turn it off with `boot_screen = false`
under `[display]` in config.toml. Code: `ledmatrix/boot.py`.

## Wi-Fi (Raspberry Pi)

The web page's **Wi-Fi** section lists nearby networks, joins one, and forgets saved
ones. If the Pi can't join a saved network after starting (a new home, a new router), it
starts its own open Wi-Fi network, **LED-Matrix-Setup**, and the panel shows the steps:
join it from a phone, open **http://10.42.0.1:8080**, pick the home network and type its
password. How soon: 10 seconds when no network is saved at all, 45 seconds when a scan
shows none of the saved ones nearby, and 90 seconds otherwise (one is nearby but slow). If the password is wrong, the setup network comes back
within a minute. While nobody uses the setup page it looks for saved networks again
every 10 minutes (the power came back before the router did, say).

Forgetting the network in use switches straight to the setup network, which is how to
prepare it as a gift. It uses NetworkManager (`nmcli`), which Raspberry Pi OS Bookworm
and newer use, and `dnsmasq-base`. Turn it off with `setup_network = false` under
`[wifi]`. Code: `ledmatrix/wifi.py`.

## Schedules and dimming

Each `[[screens]]` entry in config.toml (or each screen on the web page) can say when
it shows:

```toml
[[screens]]
name = "convenience/traffic:work"
days = "weekdays"        # "daily", "weekdays", "weekends", or ["mon", "wed"]
start = "06:00"          # 24-hour clock; an end before the start runs past midnight
end = "09:30"
```

Several times a day, on the same days:

```toml
days = "weekdays"
times = ["06:00-09:30", "16:00-18:30"]
```

Or each time with its own days:

```toml
times = [
    {days = "weekdays", start = "16:00", end = "21:00"},
    {days = ["sat"], start = "08:00", end = "12:00"},
]
```

Outside its times a screen takes no space and doesn't fetch any data (saving API
requests). A commute screen, say, can show only on weekday mornings.

**Dimming:** the web page's **Display** section has a slider for the normal
brightness (`brightness` under `[hardware]`) and a list of times to dim the panel or
turn it off. In config.toml they're under `[display]`:

```toml
dim_schedule = [
    {days = "daily", start = "23:00", end = "06:00", brightness = 0},     # off overnight
    {days = "weekdays", start = "21:00", end = "23:00", brightness = 15},
]
```

`brightness` is 1–100, or 0 for off; `days` works as above. When two times overlap,
the darker one wins, and a dim time never makes the panel brighter than normal. Older
config files with `night_start`, `night_end` and `night_brightness` still work; saving
from the Display section turns them into a `dim_schedule`.

## Live games and alerts

- **Live games:** while the Packers or Brewers are playing, a compact live score
  shows between every other screen, and when they score the whole panel flashes
  TOUCHDOWN! / FIELD GOAL! / HOME RUN! / RUN SCORES! in team colors for a few seconds.
- **Severe weather:** `convenience/alerts` checks the National Weather Service for the
  first weather city every 2 minutes. A new warning flashes across the panel, then
  shows as a red banner between every screen until it expires. Which alerts count:
  `min_severity` under `[alerts]` (Severe by default: warnings, not advisories).
  Hidden when there are none, so it's safe to leave on.
- **Status:** `general/status` shows whether everything is working: the web page's
  address, internet, CPU temperature and load, memory, disk, uptime, frame rate, and
  which screens' data is failing. Handy while setting up.

A single screen that fits on the panel is shown still instead of scrolling. A screen
with nothing to show (no red-zone game, no news today, nothing playing on Spotify)
takes up no space.

## Screens

| Category | Screen | Shows |
|---|---|---|
| general | `general/text` | A message from config.toml |
| general | `general/worldmap` | World map with day and night (and city lights), home marked |
| general | `general/bible` | Bible App verse of the day |
| general | `general/status` | Device health: web address, internet, CPU, memory, failing data |
| general | `general/clocks` | World clocks: the cities you pick, with day/night and the day there |
| general | `general/daily` | Daily learning: word, quote, flag, history, sports history, trivia, a phrase to learn |
| general | `general/launches` | Upcoming rocket launches with a live T-minus countdown and a pixel rocket |
| general | `general/updates` | This project's latest changes on GitHub, and whether this device has them yet |
| convenience | `convenience/weather` | Per city: now (temp + feels like, UV, air quality), today's high/low, forecast in 3-hour steps (Open-Meteo); `weather:naples` for one city |
| convenience | `convenience/traffic` | Live drive time per route (TomTom); `traffic:work` for one route |
| convenience | `convenience/calendar` | Your Google calendars, next 7 days, grouped by day |
| convenience | `convenience/radar` | Weather radar: the last hour or so of rain and snow looping over a map of your area |
| convenience | `convenience/alerts` | Severe weather warnings (National Weather Service); hidden when none |
| finance | `finance/stocks` | Price and day change with company logos (Yahoo Finance) |
| finance | `finance/gainers`, `losers`, `most-active`, `market-cap` | Today's top 16 movers (or biggest companies), each with its logo |
| finance | `finance/crypto` | Top coins (or yours) with logos, 24-hour change and a 7-day chart (CoinGecko) |
| art | `art/farm`, `art/city`... | Pixel-art scenes and animations, each a screen of its own: a farm, a lake cabin, a garden, a campfire, a road trip, a cozy window, a football stadium and a lighthouse that follow the real weather; fireworks, the deep sea, an aquarium, a city skyline, mountains, arcade games and more |
| fun | `fun/pixelart` | The Pixel art mix: takes turns through the pixel-art scenes you tick |
| fun | `fun/breaks` | Pixel art between screens: a short scene between the other screens, from the ones you tick, on its own schedule |
| fun | `fun/pet` | A dog (or cat) that comes by between screens and does a trick: ball, frisbee, squirrel, snack, newspaper |
| fun | `fun/train` | A little steam train that rolls through between screens |
| fun | `fun/race` | A 6-lane horse (or rubber duck) race with a random winner; pick a color first |
| entertainment | `entertainment/spotify` | Now playing with album art, progress and the device; hidden when nothing plays |
| entertainment | `entertainment/steam` | Top games on sale: icon, rating, Steam-style price tag |
| sports/football | `sports/football/packers-live` | Packers live scoreboard: an 8-bit stadium board with the score, clock, down and distance |
| sports/football | `sports/football/packers` | Last/live score, top performers, next game, odds, injuries |
| sports/football | `sports/football/packers-news` | Packers headlines from the last 24 hours: headline, author, summary |
| sports/football | `sports/football/playoffs` | NFC playoff picture with playoff odds |
| sports/football | `sports/football/playoffs-afc` | The same for the AFC |
| sports/football | `sports/football/redzone` | Live games with a team inside the 20; hidden when none |
| sports/football | `sports/football/nfl-scores` | Every NFL game this week; live ones show the drive on a mini field, down and distance, and who's likely to win |
| sports/football | `sports/football/college` | This week's Top 25 games: rank, logo, record, score or kickoff |
| sports/baseball | `sports/baseball/brewers` | Season record + standing, last/live game with the series, next game |
| sports | `sports/basketball` | Today's NBA, WNBA and college games (one screen per league); `sports/basketball:nba` for one |
| sports | `sports/tennis` | Grand Slam (or every ATP/WTA) matches: headshots with flags, set scores |

Short names work too (`weather`, `packers`, ...). Set a screen's scroll speed on
the web page, with `speed` on its `[[screens]]` entry, or under `[speeds]`.

## Weather

Three lines:

```
NAPLES        46° FL 40°  |  HI 49°   |   3P    46°
[  icon  ]    UV 0        |  [==|==]  |  [icon] 94%     <- chance of rain/snow
[  icon  ]    AQI 26      |  LO 36°   |  [icon] UV 0
```

FL is "feels like". The bar between high and low marks where the temperature is
now. UV and air quality are colored by their official scales (green = good).
Forecast times are orange while the sun is up and purple after dark. Set how many
forecast blocks to show with `SLOT_COUNT` in `ledmatrix/screens/convenience/weather.py`.

- **More cities:** copy a `[[weather.cities]]` block in `config.toml`. Each city is
  its own screen; `weather:naples` picks one. `forecast = false` shows just the
  current conditions, handy for a second city.

## Traffic

Each route in `config.toml` gets its own screen, in three rows next to its logo and
a mini map: the title (e.g. WORK), a traffic bar plus the distance, and the
delay. The drive time is shown big, colored green / yellow / red by traffic, with
"MIN" under it.

- **Add a route:** copy a `[[traffic.routes]]` block in `config.toml`, then change
  the name, title, addresses, color and icon.
- **Map:** the dot in the route's color is home (the start), the white dot is the
  destination.
- **Logos:** each route opens with its logo at full height: a built-in icon
  (briefcase, heart, house, car, star, building, school, cart, dumbbell), any word to
  find an emoji (`tennis`, `tennis#2` for the next match), `site:company.com` for a
  website's own icon, or a PNG you drop in `assets/my-icons/` (see Icons below).
- **Live data:** needs a free TomTom API key (https://developer.tomtom.com). Put it
  in `config.toml` or the `TOMTOM_API_KEY` environment variable. Without a key,
  the route just says it needs one.
- **Colors:** TomTom pinpoints only incidents and jams, so the route is tinted by
  its overall status, with reported jams drawn on top where they are. The delay is
  the current drive time minus the drive time on empty roads.

## Calendar

Uses each Google calendar's private iCal address, so there's no Google Cloud
project or login to set up:

1. Open calendar.google.com > **Settings** (gear) > click your calendar on the left
   > **Integrate calendar** > copy **Secret address in iCal format**.
2. Add it to `config.toml` (one block per calendar, each with its own color):
   ```toml
   [[calendar.calendars]]
   name = "Family"
   url = "https://calendar.google.com/calendar/ical/.../basic.ics"
   color = "00c8ff"
   ```
3. `pip install icalendar recurring-ical-events` (expands repeating events).

Each day shows its name and date, then its events down the three rows: all-day
events first as filled chips in the calendar's color (like Google Calendar), then
timed events with their start time. When there's room (say, one timed event that
day), a timed event shows its title with the time underneath, to save width. More
than three events continue in a second column.

The secret address works like a password: anyone with it can read that calendar.
If it ever leaks, use **Reset** next to it in Google Calendar. (Google also has an
official Python API, `google-api-python-client`. It needs a Cloud project and an
OAuth login, which the iCal address avoids.)

## Spotify

Shows what's playing on your account and on which device; the screen disappears
when nothing is playing or it's paused.

1. Go to https://developer.spotify.com/dashboard and **Create app**. Any name; set
   the redirect URI to `http://127.0.0.1:8888/callback` and pick **Web API**.
   Spotify requires the account that owns the app to have Premium.
2. Copy the app's **Client ID** and **Client secret** into `config.toml` under
   `[spotify]`.
3. Run `python -m ledmatrix.sources.spotify` and log in when the browser opens.
   This saves `assets/cache/spotify_token.json`; it's refreshed automatically after
   that. Keep that file private.

On the Pi over SSH, run it with `--paste` and paste the address the browser ends up
on, or run step 3 on your PC and copy the token file to the Pi.

## Steam

The top games in Steam's Specials, no key needed. Each shows the game's icon, its
review rating (Steam's blue for positive, tan for mixed, orange for negative) and a
price tag in Steam's colors: green discount, struck-through original price, sale
price. Set how many with `count` under `[steam]`.

## World map

The whole world in day and night: the sunlit side in color (NASA Blue Marble), the
night side dark with city lights, and a soft twilight band between them that moves
through the day. A red dot marks home (the first weather city) and a yellow dot
shows where the sun is straight overhead. Settings under `[worldmap]`. Needs Pillow.

## Bible verse of the day

The Bible App's verse of the day next to a brown leather Bible with a gold cross:
the reference in gold on top, the whole verse on one line underneath. The Bible App doesn't have a public API, so
this reads its verse-of-the-day page; if that ever stops working, BibleGateway's
free verse of the day is used instead. Use your own logo with `icon` under `[bible]`.

## Stocks

List your tickers in `config.toml`:

```toml
[stocks]
tickers = ["AAPL", "MSFT", "NVDA", "^GSPC", "BTC-USD"]
refresh_minutes = 15
```

Each stock shows its logo next to three lines: the symbol, the day's change (green ▲ /
red ▼) and the price. Prices come from Yahoo Finance (free, no key, delayed up to
~15 minutes). Logos are looked up automatically and cached in `assets/logos/stocks/`;
black logos (like Apple's) are drawn white so they show up on LEDs. Indexes have
friendly names built in (`^GSPC` shows as S&P 500). Use `[stocks.names]` to rename a
symbol and `[stocks.logos]` to use your own PNG from `assets/icons/`.

## Sports

| Screen | Shows |
|---|---|
| `packers-live` | An 8-bit stadium scoreboard with chasing marquee lights: 7-segment scores, the quarter and a red game clock, down and distance (red in the red zone), who has the ball, timeouts left, the last play scrolling by, and fireworks when the Packers score. Between games it counts down to the next kickoff; after one it shows the final. `only_live` under `[scoreboard]` hides it between games |
| `nfl-scores` | Every NFL game this week, live ones first (`[nfl_scores]`). A live game shows a mini field (the offense always heading right; end zones in team colors, the red zone tinted): where the drive started, where the ball is, the line to gain, plus down and distance, the drive so far ("8 PLAYS 61 YDS 4:12") and the win probability. Finals and upcoming games are two short lines |
| `basketball` | NBA, WNBA, men's and women's college: turn leagues on and off under `[basketball]` |
| `tennis` | The Grand Slams (or every ATP and WTA event: `grand_slams_only = false` under `[tennis]`): live matches first, each with both players' photos and flags. Players ESPN has no photo of get a big flag |
| `packers` | Last/live score, top performers with headshots, next game, win probability (ESPN FPI), DraftKings line and moneylines, both teams' injury reports |
| `packers-news` | Packers headlines from the last 24 hours (`max_age_hours` under `[news]`) with author and summary |
| `playoffs`, `playoffs-afc` | Division leaders, wild cards, and teams in the hunt, each with ESPN FPI playoff odds (Packers underlined) |
| `redzone` | Every live NFL game with a team inside the 20; takes no space when there are none |
| `college` | Top 25 games this week: live first, then finals, then upcoming. Settings under `[college]` |
| `brewers` | Record and standing, last (or live) game, next game. In the off-season, last season's final game and record |

The team screens (`packers`, `brewers`) share `ledmatrix/screens/sports/team.py`, so
another team is one line in `registry.py`, e.g.
`TeamScreen("basketball", "nba", "mil", "BUCKS", leaders=False, preview=False, record=True)`.

## Market movers and crypto

`finance/gainers`, `finance/losers`, `finance/most-active` and `finance/market-cap` each
show today's top 16 US stocks in that list (Yahoo Finance's ready-made screens), with
logos, the change and the price (the market value for `market-cap`). How many: `count`
under `[movers]`.

`finance/crypto` shows the biggest coins by market value (`top = 3` under `[crypto]`,
leaving out coins pinned to the dollar), or the ones you list (`mode = "pick"`,
`coins = ["BTC", "ETH", "DOGE"]`), each with its logo, the 24-hour change and a little
7-day chart (CoinGecko, no key). The stocks screen also takes crypto (`BTC-USD`), but
without logos or charts.

## Pixel art, the dog, the train and the race

**Pixel art:** every scene and animation below is a screen of its own: `art/farm`,
`art/city`, `art/aquarium`... (on the web page: Add screen › Pixel art). Each has its own
days and times, speed and settings. Each time one comes around, it scrolls in out of the
dark (or behind a matching strip: bubbles before the aquarium, embers before the fire),
the ticker stops while it plays, and it scrolls out the same way.

**The Pixel art mix** (`fun/pixelart`) takes turns through the ones you tick under
`[pixelart]`, and fills the fun-only times (below).

**Pixel art between screens** (`fun/breaks`) puts a short scene (8 seconds, `seconds`)
between the other screens, after every `every` screens, a different one each time from
the ones you tick under `[breaks]`. Give it days and times like any screen (When it
shows), e.g. only on weekend mornings.

**Weather scenes:** the farm, lake cabin, garden, campfire, road trip, cozy window,
football stadium and lighthouse follow the real weather at the first weather city
(Open-Meteo, checked every 15 minutes): rain, snow, fog and thunderstorms, clouds drifting
with the wind, the sun, or the moon in its real phase, the season's colors, day and night.
Each can also be set to one look on its own screen: a hot summer day, spring, fall, a cold
winter, cloudy, rain, snow, a thunderstorm or fog (`farm_look`), and day, sunset or night
(`farm_time`).

| Weather scene | |
|---|---|
| Farm | A red barn and silo, the farmhouse, a windmill turning with the wind, cows out in good weather, a tractor in summer and fall, chimney smoke when it's cold |
| Lake cabin | The far shore's trees mirrored in the water, the sun's or moon's path, a canoe and a loon in summer, rings from raindrops; frozen over in a cold winter, with an ice-fishing shack and a skater |
| Garden | A white picket fence: tulips in spring, sunflowers, bees and butterflies in summer, pumpkins and falling leaves in fall, a snowman and a cardinal at the feeder in winter; puddles in the rain, the sprinkler on a hot day, solar lights and fireflies at night |
| Campfire | A crackling fire with sparks, two campers roasting a marshmallow (it catches fire) and playing guitar, in the tent when it rains; an owl, shooting stars, fireflies |
| Road trip | A station wagon on the highway: hills, trees and telephone poles rushing past, cars the other way, a sign for home (the first weather city), headlights after dark |
| Cozy window | Inside looking out: rain running down the glass, frost in the corners when it's freezing, a sunbeam on a sunny day; a cat napping on the sill, a steaming mug, the lamp on after dark, the real time on the clock, lights in December |
| Football stadium | The crowd doing the wave, camera flashes, light towers, a play on the field and fireworks on a touchdown; snow and rain falling through the lights. Pick the home team's colors (`stadium_colors`) |
| Lighthouse | Waves (bigger in the wind) breaking on the rocks, a ship and gulls by day, the beam sweeping round after dark and in fog and storms |

| Scene or animation | |
|---|---|
| Fireworks | A show over the water: peonies, rings, golden willows, strobes, crossettes, mirrored in the water; red, white and blue on the Fourth of July, gold and HAPPY NEW YEAR at New Year |
| Deep sea | Glowing jellyfish drifting up, an anglerfish and its lure, a little submarine with a searchlight, plankton, tube worms, a whale far off |
| Aquarium | Fish of several kinds, swaying plants, bubbles from a treasure chest, a shark (the fish scatter) or a submarine now and then. At night the water darkens, fish doze, jellyfish glow |
| Fireplace | A crackling fire in a brick fireplace |
| Game of Life | Conway's Game of Life across the whole panel, with rainbow trails |
| Falling code | Green characters raining down |
| Lava lamp | Glowing blobs that drift, merge and split |
| City skyline | A city drifting by: windows coming on and off, blinking towers, traffic. Its look (`city_style`): neon, retro night (moon, shooting stars), sunset, rainy night, or a different one each time |
| Mountains | Three ranges sliding past, snowy peaks; blue sky by day, a sunset in the evening, stars at night; birds |
| Beach sunset | The sun setting over the ocean, a golden path on the water, waves, palm trees, a sailboat, gulls |
| Desert night | A huge moon, a sky full of stars, mesas, saguaro cacti, shooting stars, a tumbleweed |
| Snowy village | Snow falling on a village at night: warm windows, chimney smoke, snowy pines; a sleigh crosses the moon in December |
| Northern lights | Curtains of green and pink rippling over a pine forest, reflected in a lake |
| Synthwave | A striped 80s sun sinking behind neon mountains, a glowing grid rushing toward you |
| Robot runner | An arcade attract mode: a little robot runs, jumps crates, spikes and gaps, bounces on critters and grabs coins |
| Space battle | Two starfighter squadrons dogfighting with lasers and explosions |
| Alien march | Rows of aliens marching down while a cannon picks them off |
| Corner bounce | A logo bouncing off the edges, changing color at each wall; an exact corner hit sets off a celebration |
| Your GIFs | Put `.gif` files in `assets/my-gifs/` (git never uploads it) or list links under `gif_links`; tick "Your GIFs" |

- **How long:** `seconds` for all, or `<name>_seconds` for one (e.g. `aquarium_seconds = 40`),
  up to an hour.
- **Keep one up for a while:** on the Play page, pick an animation (or all of them taking
  turns) and 5 minutes to 2 hours, or until you stop it. The ticker waits, then carries on.
- **Between screens too:** turn on Pixel art between screens (`fun/breaks`, above).
- **Fun-only times:** `fun_times` (days and times) shows only the fun screens then.
- To see one: `python run.py --screens art/fire` (names: aquarium, fire, life, code, lava,
  city, mountains, beach, desert, winter, aurora, synthwave, farm, lake, garden, campfire,
  roadtrip, window, stadium, lighthouse, fireworks, deepsea, runner, space, aliens, bounce,
  gifs). A weather scene in any weather: add `--weather snow --time night` (weather:
  summer, spring, fall, winter, cloudy, rain, snow, storm, fog; time: day, sunset, night).

**The dog** (`fun/pet`) comes by between screens (after every `every` screens) and
scrolls along with the ticker, doing a trick each time: chasing a ball, leaping for a
frisbee, barking a squirrel up a tree, chasing a butterfly, a snack at mealtimes, the
newspaper in the morning, asleep in its bed at night (`bedtime`, `wake_up`). `kind =
"cat"` for a cat.

**The train** (`fun/train`) rolls through between screens (after every `every`
screens): smoke puffing, wheels turning, holiday cars in December, cargo the rest of
the year, and your own banner car (`banner` under `[train]`).

**The race** (`fun/race`): 4 lanes (`runners`, up to 6), each a color and a number. When
it comes on, everyone has `pick_seconds` to pick, then the gun goes; the winner is random
every time. Horses, rubber ducks, or both taking turns (`animal` under `[race]`).

Every screen has its own days and times (**When it shows** on the web page), the fun
ones too: for example the dog only on weekdays.

**The Play page** (`http://<the Pi>:8080/play`, or the 🎮 button on the settings page):
keep a pixel-art animation up for a while, pick the dog's next trick (ball, frisbee,
squirrel, treat), start a race, or send the train through. Each one comes onto the panel
right away.

## Daily learning, clocks, launches, updates, radar

- **Daily learning** (`general/daily`): tick the topics under `[daily]`; each scrolls by as
  its own screen with its own speed (`word_speed`, `quote_speed`...). Word of the day
  (Merriam-Webster; a built-in list if it can't be reached), a quote, a flag (flagcdn),
  this day in history and in sports (Wikipedia), a trivia question with the answer at
  the end (Open Trivia DB), and a phrase in Spanish, French, German, Italian or
  Portuguese (`language`).
- **World clocks** (`general/clocks`): add clocks with a name and a time zone.
- **Space launches** (`general/launches`): the next 3 launches (`count`) by the companies
  or agencies under `providers` (blank = all), with their logos (and the customer's,
  e.g. NASA on a SpaceX launch), a live T-minus clock and where it launches from
  (Launch Library 2; its list is kept for 20 minutes, as it allows 15 checks an hour).
- **Software updates** (`general/updates`): what changed lately (what's been pushed to
  GitHub) and whether this device has it yet: INSTALLS TONIGHT, then INSTALLED after
  the nightly update. Hidden when nothing changed in the last `days`, unless `always`
  is on ("software up to date").
- **Weather radar** (`convenience/radar`): rain and snow over the last hour or so,
  looping over a dark map around the first weather city, with your spot blinking.
  `area` is close, region or wide (free radar stops at zoom level 7, about 200 miles
  across on 5 panels).

## Try a screen

Each of these runs just that screen in the simulator, without the start-up screen and
without changing config.toml (Ctrl+C to stop):

```
python run.py --display terminal --no-boot --screens sports/football/packers-live
python run.py --display terminal --no-boot --screens sports/football/nfl-scores
python run.py --display terminal --no-boot --screens sports/basketball
python run.py --display terminal --no-boot --screens sports/tennis
python run.py --display terminal --no-boot --screens finance/gainers
python run.py --display terminal --no-boot --screens finance/losers
python run.py --display terminal --no-boot --screens finance/market-cap
python run.py --display terminal --no-boot --screens finance/crypto
python run.py --display terminal --no-boot --screens general/clocks
python run.py --display terminal --no-boot --screens general/daily
python run.py --display terminal --no-boot --screens general/daily:trivia
python run.py --display terminal --no-boot --screens general/launches
python run.py --display terminal --no-boot --screens general/updates
python run.py --display terminal --no-boot --screens convenience/radar
python run.py --display terminal --no-boot --screens fun/pixelart
python run.py --display terminal --no-boot --screens art/aquarium
python run.py --display terminal --no-boot --screens art/farm --weather snow --time night
python run.py --display terminal --no-boot --screens general/clocks,general/daily:word,fun/breaks
python run.py --display terminal --no-boot --screens fun/race
python run.py --display terminal --no-boot --screens general/clocks,fun/pet:frisbee,general/daily:word,fun/train
```

The dog and the train come between other screens, so the last line shows them with a
few others (`fun/pet:ball`, `:frisbee`, `:squirrel` or `:treat` picks its first trick).
Tennis only has matches during the Grand Slams (or set `grand_slams_only = false`). The web page runs too
(http://localhost:8080; the Play page is /play).

## Logos and pictures

Team logos and player headshots come from ESPN, company logos from Financial Modeling
Prep, album art from Spotify, game icons from Steam.
- **Logos** are shown full height (30×30; 12×12 on RedZone). College logos that are
  solid black (Iowa, Wake Forest) switch to ESPN's version for dark backgrounds.
  Every pixel is snapped to the logo's own colors so edges stay crisp, then made
  LED-friendly: dark colors lifted, black outlines dropped.
- **Headshots** are cropped tight to the face, smoothed, and kept at 30×30.
- **Your own NFL logos:** drop PNGs in `assets/custom-logos/nfl/` (file names are
  listed in the README there). They aren't used yet; they're kept separate so we can
  review them first.
- **Your own college logos:** PNGs in `assets/custom-logos/college/` replace ESPN's,
  named by the abbreviation the screen shows (`osu.png` is a hand-drawn Ohio State
  block O).

Everything is cached in `assets/` and downloads automatically when missing, so none
of it is part of the code on GitHub. If you change how images are processed, bump
`VERSION` in `ledmatrix/logos.py` to regenerate them. To pre-generate all 32 NFL logos:

```
python -m ledmatrix.logos nfl        # 30x30
python -m ledmatrix.logos nfl 12     # 12x12 for RedZone
```

## Icons

A traffic route's icon, the Bible screen's, and `[stocks.logos]` take any of these,
and the web page previews each one with **◀ ▶** buttons to step through the matches:

| Icon | What you get |
|---|---|
| `briefcase`, `house`, `car`, `heart`, `star`, `building`, `school`, `cart`, `dumbbell` | a built-in icon, drawn in the route's color |
| `tennis`, `coffee`, `pizza` | the best-matching emoji, downloaded once |
| `tennis#2`, `tennis#3` | the 2nd, 3rd... match, when the first isn't the one |
| `site:company.com` | that website's own icon (`#2`, `#3` try other sources) |
| `my-company` | `assets/my-icons/my-company.png`: your own picture |

Put company logos, photos and anything else personal in **`assets/my-icons/`**: git
ignores that folder, so they never go to GitHub. `assets/icons/` is for pictures that
ship with the code. Emoji art is [Twemoji](https://github.com/jdecked/twemoji)
(CC-BY 4.0), found with the [emojibase](https://emojibase.dev) keyword index (MIT),
both from the jsDelivr CDN; website icons come from Google's or DuckDuckGo's favicon
service. Code: `ledmatrix/sources/iconsearch.py`.

Other free sources the screens use (no keys): radar from [RainViewer](https://www.rainviewer.com)
over maps by [CARTO](https://carto.com) (map data © OpenStreetMap contributors), coin
prices from [CoinGecko](https://www.coingecko.com), launches from
[The Space Devs](https://thespacedevs.com) Launch Library 2, trivia from
[Open Trivia DB](https://opentdb.com) (CC BY-SA 4.0), the word of the day from
Merriam-Webster, "on this day" from Wikipedia, flags from [flagcdn](https://flagcdn.com),
and scores, logos and player photos from ESPN.

## Fonts

Text uses BDF bitmap fonts from `assets/fonts/` (the format rpi-rgb-led-matrix uses):

| Font | Size | Used for |
|---|---|---|
| `FONT_TEXT` (7x14B) | 10-pixel capitals | Two-line layouts |
| `FONT_MEDIUM` (7x13B) | 9-pixel capitals | Three-line layouts (weather, traffic, stocks, news, calendar, Spotify, Steam) |
| `FONT_BIG` (TeX Gyre, thickened) | 19-pixel capitals | Drive time, conference, plain text |
| `FONT_5X7`, `FONT_3X5` | small | Tags and labels |

Draw at `TWO_LINES`, `THREE_LINES`, `CENTER_Y` or `BIG_Y` (from `ledmatrix/fonts.py`)
and capitals come out centered. Swap a font by pointing its line in `fonts.py` at
another `.bdf` file.

## Raspberry Pi

For a Raspberry Pi 3 or 4 with an Adafruit RGB Matrix HAT or Bonnet, or a SEENGREAT
adapter, on Raspberry Pi OS (Bookworm or newer). Commands run on the Pi, over SSH or
with a keyboard.

1. **Set up the Pi.** Flash **Raspberry Pi OS Lite (64-bit)** with Raspberry Pi
   Imager. In its settings, set a username, Wi-Fi and enable SSH.
2. **Get the code:**
   ```
   sudo apt update
   sudo apt install -y git
   git clone https://github.com/ChrisMaxel/led-matrix.git ~/stock-sports-screen
   ```
3. **Install build tools and Python packages:**
   ```
   sudo apt install -y build-essential cmake python3-dev python3-venv cython3 python3-pil dnsmasq-base
   cd ~/stock-sports-screen
   python3 -m venv --system-site-packages .venv
   .venv/bin/pip install -r requirements.txt
   ```
4. **Build and install the LED library** into that environment:
   ```
   git clone https://github.com/hzeller/rpi-rgb-led-matrix.git ~/rpi-rgb-led-matrix
   cd ~/rpi-rgb-led-matrix
   ~/stock-sports-screen/.venv/bin/pip install .
   ```
5. **Turn off the Pi's sound**, which uses the same hardware timer as the panel:
   ```
   echo "blacklist snd_bcm2835" | sudo tee /etc/modprobe.d/blacklist-rgb-matrix.conf
   sudo sed -i 's/^dtparam=audio=on/dtparam=audio=off/' /boot/firmware/config.txt
   sudo reboot
   ```
6. **Test it.** The library needs root for exact timing, so run the environment's
   Python with sudo:
   ```
   cd ~/stock-sports-screen
   sudo .venv/bin/python run.py --display rgbmatrix --screens text,status --seconds 30
   ```
   If nothing lights up, set `panel_type = "FM6126A"` under `[hardware]`. If the
   picture has glitches (sparkling, garbled or shifted pixels), raise `gpio_slowdown`
   (a Pi 4 usually needs 3 or 4; a Pi 3 works at 1 or 2, and lower refreshes faster).
   Visible flicker is fixed by the Bonnet's PWM mod (HARDWARE.md), not by this setting.
   Power the panels from their own 5 V supply, not from the Pi.

   For the steadiest picture, give the panel a CPU core of its own: add ` isolcpus=3`
   to the end of the single line in `/boot/firmware/cmdline.txt` and reboot.
7. **Start it on boot, and keep it up to date:**
   ```
   cd ~/stock-sports-screen
   sudo ./deploy/install.sh
   ```
   That installs two things (their files are in `deploy/`):
   - **ledmatrix.service** runs the ticker from boot. It doesn't wait for the
     network, so the start-up screen shows within seconds even with no Wi-Fi yet.
     `journalctl -u ledmatrix -f` shows its output.
   - **ledmatrix-update.timer** checks GitHub every night around 4 AM. If there's
     a newer version it downloads it, adds any new settings to config.toml, and
     restarts the ticker. `journalctl -u ledmatrix-update` shows what it did.

## Error log

The app keeps its own log of problems in `state/ledmatrix.log` (git never uploads it):
each start (with the version it's running), errors in any screen with the details, a
run that ended without shutting down properly (a crash, the power cut), the Pi's power
dipping, and even crashes inside Python or a library (in `state/crash-detail.log`). A
problem in one screen never stops the ticker: that screen just shows its last picture.

Read it on the web page (Status > **Error log**; the latest problem of the last day
shows there too, along with the Pi's power), or on the Pi:

```
cat ~/stock-sports-screen/state/ledmatrix.log
journalctl -u ledmatrix -n 100            # what the service printed
vcgencmd get_throttled                    # anything but 0x0: the power dipped
```

## Reaching the Pi from somewhere else

On its own, the Pi can only be reached from the network it's on. To reach it at
another house (to update it now, restart it, change settings), install
[Tailscale](https://tailscale.com) (free for personal use) on the Pi and on your PC.
It makes a private network just between your own devices, through the internet; nothing
is opened up on the router. Easiest while the Pi is still on your own Wi-Fi:

1. On the Pi (over SSH):

   ```
   curl -fsSL https://tailscale.com/install.sh | sh
   sudo tailscale up --ssh --hostname ledmatrix
   sudo tailscale set --auto-update
   ```

   `tailscale up` prints a link: open it and sign in (Google, Microsoft, GitHub...).
2. On the PC: install Tailscale from https://tailscale.com/download and sign in with the
   same account.
3. At https://login.tailscale.com/admin/machines, open the Pi's **...** menu and choose
   **Disable key expiry**, so it never needs signing in again.

Then, from anywhere:

```
ssh pi@ledmatrix                                          # a shell on the Pi
ssh pi@ledmatrix "sudo ~/stock-sports-screen/deploy/update.sh"   # update now
ssh pi@ledmatrix "sudo systemctl restart ledmatrix"       # restart the ticker
ssh pi@ledmatrix "journalctl -u ledmatrix -n 50"          # what it's been doing
```

and the settings page is at http://ledmatrix:8080 (Tailscale's addresses count as
home, so the page lets them in; keep a password on it). **update-pi.bat** tries
`ledmatrix.local` first and then `ledmatrix` over Tailscale. The Pi only shares itself:
nothing else on the other network can be reached.

## Updates

Make changes on your computer, test them in the simulator, then push them to GitHub.
Every Pi running the ticker picks them up overnight. To update one right away, run
`sudo ~/stock-sports-screen/deploy/update.sh` on it, or double-click **update-pi.bat**
on a Windows PC on the same network.

- Updates never touch `config.toml`, `assets/my-icons/`, `assets/my-gifs/`, the pet
  (`state/`) or the download caches.
- New screens and settings in `config.example.toml` are added to config.toml
  (turned off or on, as the example has them); nothing you've set changes. Screens
  that were taken out (the 3D printer, the simulated red zone) are removed.
- Changes made to the code on the Pi itself are replaced by GitHub's version, so
  make them on your computer and push them.
- If a new version needs another Python package, adding it to `requirements.txt`
  is enough: the update installs it.

## Layout

```
run.py                      starts everything (python run.py --help)
config.example.toml         the example settings that ship with the code
config.toml                 your settings, made from the example (private: git ignores it)
update-config.bat           adds new settings from the example to config.toml (Windows)
update-pi.bat               tells the Pi to update from GitHub now (Windows)
requirements.txt            optional Python packages
HARDWARE.md                 what to buy
deploy/                     the Pi's services: install.sh, update.sh, nightly update timer
assets/icons/               icons that ship with the code (PNG)
assets/my-icons/            your own icons and logos (private: git ignores it)
assets/my-gifs/             your own GIFs for the pixel-art screen (private)
state/                      the error log, the dog's next trick from the Play page (private)
assets/custom-logos/        your own team logos (nfl/ for review, college/ in use)
assets/maps/                NASA day and night world images
assets/fonts/               BDF bitmap fonts
ledmatrix/
  canvas.py                 RGB pixel buffer, text drawing, blitting
  fonts.py                  BDF font loader, the fonts and line positions screens use
  daily_lists.py            quotes, words and phrases for the Daily learning screen
  icons.py                  small pixel-art weather + built-in route icons
  weather_icons.py          large color weather icons (sun, moon, clouds, rain...)
  drawn_logos.py            pixel-art logos: Spotify, Steam, Bible, calendar
  colors.py                 color helpers (brighten dark team colors for LEDs)
  logos.py                  download/shrink logos, headshots, photos, custom icons
  config.py                 loads config.toml (made from config.example.toml the first time)
  config_update.py          adds new screens and settings from the example to config.toml
  settings.py               panel settings, the dim schedule; saves changes to config.toml (keeps comments)
  schedule.py               days and times a screen shows
  controller.py             start-up screen, builds screens from config.toml, reloads on changes, dimming
  app.py                    frame loop + Ticker (scrolling, schedules, live scores, alerts)
  boot.py                   start-up screen: LED MATRIX, chip logos and loading bar
  logo.py                   the chip logo (also the web page's icon)
  alerts.py                 full-panel flashing alerts
  crashlog.py               the error log (state/ledmatrix.log), crash catching
  health.py                 device and data health (status screen, web page)
  wifi.py                   Wi-Fi on the Pi: join/forget networks, the setup network
  web/
    server.py               the settings web page's server (home network only)
    fields.py               each screen's settings on the page, and how they're checked
    index.html              the page itself
    play.html               the Play page: feed the pet, start a race
  sources/
    espn.py                 ESPN: scores, records, leaders, odds, injuries, news, playoff odds
    tomtom.py               TomTom: geocoding + live-traffic routes
    yahoo.py                Yahoo Finance: stock quotes, market movers; company logo URLs
    ical.py                 calendar events from iCal feeds (Google Calendar)
    spotify.py              Spotify now playing + one-time login
    steam.py                Steam specials, review scores, game icons
    bible.py                verse of the day (Bible App, BibleGateway backup)
    iconsearch.py           icons by name: emoji (Twemoji) and website icons
    crypto.py               CoinGecko: coin prices, logos, 7-day prices
    daily.py                word of the day, on this day, trivia, flags
    launches.py             Launch Library 2: upcoming rocket launches
    radar.py                RainViewer radar tiles over a CARTO map
    github.py               this project's recent changes on GitHub
    nws.py                  National Weather Service alerts
    geocode.py              "City, ST" or ZIP -> latitude/longitude
  displays/
    terminal.py             terminal simulator (ANSI true color)
    rgbmatrix_display.py    real HUB75 panel via rpi-rgb-led-matrix
  screens/
    base.py                 Screen and AnimatedScreen base classes: subclass these for new content
    registry.py             every screen name, by category, and its settings
    general/
      text.py               plain text
      worldmap.py           day/night world map
      bible.py              verse of the day
      status.py             device health
      wifi_setup.py         Wi-Fi setup steps, shown while the setup network runs
      clocks.py             world clocks
      daily.py              daily learning cards
      launches.py           rocket launches with countdowns
      updates.py            software updates from GitHub
    convenience/
      weather.py            current weather + 3-hour forecast (Open-Meteo)
      traffic.py            live drive time + traffic-colored route map (TomTom)
      calendar.py           this week's events, grouped by day
      radar.py              animated weather radar
      alerts.py             severe weather banner
    finance/
      stocks.py             stock price + day change with company logos
      movers.py             top gainers, losers, most active, biggest companies
      crypto.py             coins with logos and 7-day charts
    entertainment/
      spotify.py            now playing
      steam.py              top games on sale
    sports/
      team.py               any team: record, last/live score, performers, next game, odds
      news.py               a team's latest news (ESPN)
      league_assets.py      shared team colors, logos, headshots
      scores.py             every game in a league (NFL, basketball, college football)
      tennis.py             tennis matches with headshots and flags
      football/
        scoreboard.py       Packers live scoreboard (8-bit, animated)
        redzone.py          every game with a team inside the 20 + mini field
        playoffs.py         conference playoff picture with playoff odds
        college.py          Top 25 scoreboard
    fun/
      sprites.py            pixel-art helpers and the Animation base class
      pixelart.py           the pixel-art screens (each scene on its own, and the mix)
      sky.py                the real weather, sun and moon for the weather scenes
      outdoors.py           farm, lake cabin, garden, campfire, road trip (under the real sky)
      places.py             cozy window, football stadium, lighthouse, fireworks, deep sea
      generative.py         Game of Life, falling code, fireplace, lava lamp
      scenes.py             aquarium, city skyline, train
      arcade.py             robot runner, space battle, alien march, corner bounce
      gifs.py               your own GIFs
      race.py               horse / duck race
      scapes.py             mountains, beach, desert, snowy village, northern lights, synthwave
      transitions.py        the strips before and after each animation (bubbles, embers...)
      pet.py                the dog that comes by between screens
      train.py              the train that rolls through between screens
```

## Adding a screen

Subclass `Screen` and implement `draw(canvas) -> width`. Draw your content starting
at x=0 and return how wide it is. It can be wider than the panel. Put the file in
the matching category folder, then add it to `CATALOG` in
`ledmatrix/screens/registry.py`.

Screens that need live data set `refresh_interval` and implement `update_data()`.
The app calls `update_data()` in a background thread, so slow network calls never
freeze the display.
