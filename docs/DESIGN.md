# DESIGN

## Palette

Dark, high-contrast. Sticks with the 800 Pound Gorilla / Heimdall /
PRECIOUS / watchmen monkey-theme.

```
--bg              #0a0a0c    near black, slight blue
--bg-elevated     #14141a    panels
--ink             #e6e6e0    primary text, warm white
--ink-dim         #8a8a82    secondary text, labels
--accent          #ff6a00    monkey orange, headings + active indicators
--ok              #4ecdc4    teal, healthy state
--warn            #ffd166    amber, mid burn
--alert           #ef476f    pink-red, near limit / over budget
```

RGB565 encoded inline in `ui.cpp` (`COLOR_BG`, `COLOR_INK`, etc.) since we
draw direct to `M5.Display`.

## Screens

Four screens, swipe left/right to navigate. Custom swipe detection
(touch-start to touch-release deltas) since we don't use LVGL.

### Screen 1 — Total

```
┌──────────────────────────────────────┐
│ API COSTS              MONTH TO DATE │  ← header / period label
│                                      │
│  $1.25                               │  ← big numeral
│                                      │
│  ▰▰▱▱▱▱▱▱▱▱▱▱▱▱▱▱▱▱▱▱  6% of $20    │  ← gauge bar
│                                      │
│  TODAY     $0.00                     │
│  BURN      $0.000 / hour             │
│  PROJ      $2.77                     │
│  KEYS      4 keys                    │
│           ● ○ ○ ○                    │  ← screen indicator
└──────────────────────────────────────┘
```

Gauge color shifts at 50% (warn) and 80% (alert).

### Screen 2 — Per Key

```
┌──────────────────────────────────────┐
│ PER KEY                MONTH TO DATE │
│                                      │
│ KEY              MTD       TODAY     │
│ ───────────────────────────          │
│ CyranoPi         $0.94     $0.00     │
│ Cyrano-Task      $0.28     $0.00     │
│ Sentinel         $0.02     $0.00     │
│ photosith        $0.02     $0.00     │
│           ○ ● ○ ○                    │
└──────────────────────────────────────┘
```

Today column dim if zero, accent orange if non-zero. Up to 6 rows visible
(MAX_KEYS = 8 in state, 6 fit cleanly on screen).

### Screen 3 — Today

```
┌──────────────────────────────────────┐
│ TODAY                                │
│                                      │
│  $0.00                               │  ← big numeral
│                                      │
│  BURN     $0.000 / hour              │
│  TOP      CyranoPi ($0.00)           │
│  ACTIVE   0 of 4                     │
│           ○ ○ ● ○                    │
└──────────────────────────────────────┘
```

### Screen 4 — Status

```
┌──────────────────────────────────────┐
│ STATUS                               │
│                                      │
│  BLE          paired                 │
│  DAEMON       connected              │
│  LAST PUSH    2s ago                 │
│  FW           1.0.0                  │
│  UPTIME       4h 12m                 │
│  PERIOD       2026-05-01 / 2026-05-31│
│           ○ ○ ○ ●                    │
└──────────────────────────────────────┘
```

States colored by health: BLE green when paired, amber when advertising.
DAEMON green if last push within 10s, amber if stale.

## Buttons (BtnA / BtnB / BtnC)

Three cap-touch zones below the screen. Same on every screen:

| Button | Press            |
|--------|------------------|
| BtnA   | Space (BLE HID)  |
| BtnB   | Shift+Tab        |
| BtnC   | Cmd+Esc          |

The HID keystrokes go to whichever Mac app has focus. macOS sees obol as
a generic Bluetooth keyboard.

## LED ring (SK6812 × 10, GPIO 25)

10 LEDs around the bezel. Indexing: 0 = top-center, clockwise.

**Modes:**

- **Pairing chase** (no daemon connected) — single blue LED chases at 12
  o'clock, brightness 24/255
- **Connected, no data** — single dim LED breathing at 12 o'clock
- **Active meter** — N LEDs lit where N = ceil(budget_pct × 10), color by
  threshold (green < 50% / amber 50–80% / red ≥ 80%)
- **Over budget** — all 10 red, breathing pulse at 0.5 Hz

Brightness baseline: 32/255 (configurable via BLE Char-B).

## Animation budget

- UI: 10 FPS (`ui_render` called every 100ms), full screen repaint on
  state change or every 2s
- Ring: 60 Hz (`ring_task` on core 0)
- BLE push: 0.5 Hz (every 2s)
- Anthropic poll: ~0.017 Hz (every 60s)

## Why the screens are this way

- **Total** is at-a-glance — what most people want most of the time
- **Per-key** answers "which key is burning my money"
- **Today** isolates "what's happening now"
- **Status** is troubleshooting only — boring but necessary

The candle is gone. Numbers > metaphor for this device's purpose.
