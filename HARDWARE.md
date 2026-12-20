# Hardware list

Five 64×32 panels in a row make a **320×32 display, about 37.8" × 3.8"**
(960 × 96 mm). The software works with any number of panels in a row: set how many
on the web page (Display > Panels).

Prices are rough US prices; check current listings.

## Buy

| Item | Qty | Why | ~Price |
|---|---|---|---|
| **Waveshare RGB Full-Color LED Matrix Panel, P3 (3 mm pitch), 64×32**, HUB75 | 5 | The display. Each comes with a ribbon cable, a power cable and four magnetic mounting screws. | $25–30 each |
| **Raspberry Pi 3 Model B / B+** or **Pi 4 Model B, 2 GB**, with its own 5 V USB power supply and a microSD card (16 GB or more) | 1 | Runs the software. A Pi 3 is enough: scrolling only copies finished pictures, and screens are redrawn in the background when their data changes. **Not a Pi 5**: the LED library this project uses doesn't support it yet. | $35–60 |
| **SEENGREAT RGB Matrix Adapter Board** (also sold as WatangTech) **or Adafruit RGB Matrix Bonnet** (#3211) | 1 | Connects the Pi to the panels. Tell the app which one on the web page (Display > LED panel hardware > Adapter board): SEENGREAT is `regular`, the Bonnet is `adafruit-hat`. The SEENGREAT board gives a steady picture with no modification. | $15–20 |
| **MEAN WELL LRS-150F-5** (5 V, 22 A, 110 W) | 1 | Powers the panels. Each panel draws up to 2.5 A at full white and full brightness, so five need 12.5 A; a scrolling ticker at brightness 70 uses far less. It works on any wall voltage (no switch to set) and has screw terminals for everything. | $25–35 |
| **AC power cord with a switch and fork terminals**, 3-prong, 18 AWG (e.g. DROK) | 1 | Wall power to the supply's L, N and ⏚ screws, and an on/off switch for the panels. | $10–15 |

## Nice to have

| Item | Why |
|---|---|
| **Smoked / dark gray transparent acrylic, 1/8" (3 mm)**, cut to about 38" × 4" | A diffuser in front of the panels: deeper blacks, softer dots, looks like a finished sign. |
| **Mounting: a steel flat bar** (1" × 1/8", about 38" long) **or a steel sheet** | The magnetic screws that come with the panels go into the M3 holes on the back and snap onto steel, holding the panels in a straight, rigid row with no tools. Magnets don't stick to aluminum. Alternatives: **3D-printed brackets**, or **aluminum flat bar** with **M3 screws** (M3 × 6–8 mm). |
| **A cover for the supply's screw terminals** (3D-printed, or a project box) | The L, N and ⏚ screws carry wall voltage whenever the cord is plugged in. |
| **Longer HUB75 ribbon cables (16-pin IDC, 20–30 cm)** | Only if the panels won't sit edge to edge. |

## Adding panels later

- **More panels in one row:** the same adapter board works; the LRS-150F-5 covers
  up to 8 panels at full white. A Pi 3 refreshes a longer chain a little more slowly;
  a Pi 4 has more headroom.
- **A second row (e.g. 320×64), or many panels:** an **Electrodragon RGB Matrix
  driver board** runs 3 chains in parallel, so more panels keep the same refresh rate.

## How it connects

```
          ribbon        ribbon        ribbon        ribbon        ribbon
[Pi + adapter] ─► [panel 1] ─► [panel 2] ─► [panel 3] ─► [panel 4] ─► [panel 5]
                  IN   OUT     IN   OUT     IN   OUT     IN   OUT     IN

[wall] ─► AC cord with switch ─► MEAN WELL  L N ⏚ │ −V −V +V +V ─► each panel's power cable
[USB supply] ─► the Pi's own power port   (the adapter board's power inputs stay empty)
```

- Each panel has an **IN** and an **OUT** connector, and arrows on the back that
  show which way data flows. Chain OUT to the next panel's IN. Seen from the front,
  panel 1 (the one wired to the Pi) is on the right.
- AC cord: black wire to **L**, white to **N**, green to **⏚** (go by the wire's
  color, not its fork's plastic sleeve). Keep it unplugged while wiring.
- Panel power cables: red to **+V**, black to **−V**. The supply has two of each,
  and a screw holds two forks, so up to four cables fit. Double-check polarity before
  plugging in: backwards can kill a panel.
- The panels' ground and the Pi's ground connect through the ribbon cable, so the
  separate supplies are fine.

## When it arrives

1. Follow **README > Raspberry Pi** to set up the Pi and install the LED library.
2. On the web page (or under `[display]` in config.toml) set the number of panels,
   the output to LED panels and the adapter board (SEENGREAT: `regular`), then
   restart the app.
3. Start at brightness 50 on the web page's Brightness card and raise it to taste.
   If pixels sparkle or look garbled, raise `gpio_slowdown` (a Pi 3 works at 1 or 2,
   a Pi 4 usually needs 3 or 4). If the panels stay dark, try `panel_type = "FM6126A"`.
