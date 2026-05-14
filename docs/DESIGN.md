# DESIGN

## Palette

Inherited from the Heimdall/PRECIOUS/watchmen monkey-theme. Dark cyberpunk,
IBM Plex Mono for data, Bebas Neue for headers.

```
--bg              #0a0a0c    near black, slight blue
--bg-elevated     #14141a    panels
--ink             #e6e6e0    primary text, warm white
--ink-dim         #8a8a82    secondary text
--accent          #ff6a00    monkey orange, headings
--ok              #4ecdc4    teal, healthy state
--warn            #ffd166    amber, mid burn
--alert           #ef476f    pink-red, near limit
--flame-core      #fff3a6    candle flame center
--flame-edge      #ffb347    candle flame edge
--smoke           #4a4a52    cooled, post-limit
```

## Screen 1 — Panache (the candle)

320×240. Black background, candle centered, small Bebas Neue label below
showing the active source ("SUBSCRIPTION" or "API").

Candle is a 64×96 px sprite, scaled 2× on screen. Five frame sets, each
4-frame loop:

1. **Steady** — tall flame, gentle 4-frame sway. 0–40% burn / 0–50% budget.
2. **Lean** — flame angles ~15°, sway frequency doubles, occasional
   ember pixel drifts up. 40–70% / 50–75%.
3. **Embers** — flame shorter, embers shower every 1–2 seconds. 70–90% / 75–90%.
4. **Gutter** — flame is a stub, sputtering, two frames of dark. 90–100% / 90–100%.
5. **Smoke** — wisp curling from a black wick. Limit hit. Stays until reset.

When the window resets (subscription) or the user dismisses (API), play a
**relight** transition: spark fades in, flame grows over ~1s back to Steady.

Sprite frame data lives in `firmware/src/sprite/candle_frames.h` as
`PROGMEM` 4-bit indexed arrays. Palette is 16 entries, declared once.

## Screen 2 — Subscription stats

```
┌──────────────────────────────────────┐
│ SUBSCRIPTION              ◐ 02:47:12 │  ← Bebas Neue header, time-to-reset
│                                      │
│   872,400 / 1,200,000 tokens         │  ← Plex Mono numerals
│   ▰▰▰▰▰▰▰▰▰▰▱▱▱▱▱  72%               │  ← gauge bar
│                                      │
│   BURN     2,140 tok/min             │
│   VALUE    $4.87 notional            │
│   MODEL    sonnet 4.6 (89%)          │
│                                      │
│   ▁▂▃▅▆▇▆▅▃▂▁▂▃ last 60 min          │  ← sparkline
└──────────────────────────────────────┘
```

Gauge bar uses `--ok` / `--warn` / `--alert` thresholds matching the candle
state.

## Screen 3 — API stats

```
┌──────────────────────────────────────┐
│ API                        MAY 1-14  │  ← header, billing window
│                                      │
│   $187.42                            │  ← Plex Mono big
│   month to date                      │
│   ▰▰▰▰▰▰▰▰▰▱▱▱▱▱▱  62% of $300        │
│                                      │
│   TODAY    $12.04                    │
│   BURN     $1.50 / hour              │
│   TOP      opus 4.7 ($94)            │
│   PROJ     $402 month-end ●          │  ← red dot if over budget
└──────────────────────────────────────┘
```

Projection is naive linear extrapolation: `mtd / days_elapsed * days_in_month`.
Good enough.

## Screen 4 — Pairing / status

```
┌──────────────────────────────────────┐
│ STATUS                               │
│                                      │
│   BLE         ● paired               │
│   HOST        Ghost-MacStudio        │
│   DAEMON      ● connected            │
│   LAST PUSH   2s ago                 │
│                                      │
│   FW          0.1.0                  │
│   UPTIME      4h 12m                 │
│                                      │
│   ┌──────────┐  ┌──────────┐         │
│   │ REPAIR   │  │ FACTORY  │         │
│   └──────────┘  └──────────┘         │
└──────────────────────────────────────┘
```

REPAIR = clear current bond, restart advertising.
FACTORY = nuke NVS, requires 3-second hold to confirm.

## Screen navigation

Swipe left/right between screens 1–4. Three dots at the bottom show position.
Auto-return to Screen 1 after 30s of no touch input (configurable).

## Buttons (BtnA / BtnB / BtnC)

Three cap-touch zones below the screen. Regardless of which screen is showing:

| Button | Press            | Long-press (1s)            |
|--------|------------------|----------------------------|
| BtnA   | Space            | (reserved)                 |
| BtnB   | Shift+Tab        | Cmd+. (alt interrupt)      |
| BtnC   | Cmd+Esc          | Toggle ring source (sub/api) |

Long-press on BtnB on Screen 4 = clear pairing (with confirm).

## LED ring (SK6812 × 10, GPIO 25)

The 10 LEDs are arranged around the bezel. Indexing: 0 = top-center, going
clockwise.

**Modes:**

- **Subscription burn** (default) — N LEDs lit, where N = ceil(window_pct
  × 10). Hue: green (`--ok`) at 0–40%, amber (`--warn`) at 40–75%, red
  (`--alert`) at 75–100%. At 100%, all 10 red, breathing pulse at 0.5 Hz.
- **API burn** — same logic but pct = mtd_spend / monthly_budget.
- **BLE-only** — solid dim teal, single LED chasing at 12 o'clock when
  daemon push received in the last 5s.
- **Pairing** — slow blue chase, full ring sweep at 0.5 Hz.
- **Off** — for night mode or user preference.

Brightness: 32/255 default. AXP192 USB-loss detection drops it to 8/255.

## Animation budget

LVGL on M5GFX at 320×240 RGB565 is comfortable at 30 FPS. Candle sprite
swaps frames at 8 FPS — slow on purpose, the candle should feel patient.
Ring updates at 60 Hz. Gauges and numerals update on each BLE push (every
2s).
