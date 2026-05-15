// ui.cpp — per-key API cost dashboard
//
// Four screens, swipeable.

#include "ui.h"
#include <M5Unified.h>
#include <string.h>
#include <stdio.h>

#define COLOR_BG          0x0841
#define COLOR_BG_ELEV     0x10A3
#define COLOR_INK         0xE73C
#define COLOR_INK_DIM     0x8410
#define COLOR_ACCENT      0xFB40
#define COLOR_OK          0x4E79
#define COLOR_WARN        0xFE8C
#define COLOR_ALERT       0xEA2D

static Screen current = SCREEN_TOTAL;
static bool dirty = true;
static Screen last_drawn = (Screen)-1;
static uint32_t last_refresh = 0;

static void draw_total();
static void draw_per_key();
static void draw_today();
static void draw_max_sub();
static void draw_status();
static void draw_dot_indicator();

void ui_init() {
  M5.Display.fillScreen(COLOR_BG);
  dirty = true;
}

void ui_show_screen(Screen which) {
  if (which >= SCREEN_COUNT) return;
  current = which;
  dirty = true;
}

Screen ui_current_screen() { return current; }
void ui_mark_dirty() { dirty = true; }

void ui_render() {
  // Refresh whichever screen is up every 2s even if "not dirty", so the
  // numbers tick along as the daemon pushes updates.
  uint32_t now = millis();
  bool periodic = (now - last_refresh > 2000);
  bool full_repaint = dirty || (current != last_drawn) || periodic;

  if (!full_repaint) return;

  M5.Display.fillScreen(COLOR_BG);

  switch (current) {
    case SCREEN_TOTAL:    draw_total();    break;
    case SCREEN_PER_KEY:  draw_per_key();  break;
    case SCREEN_TODAY:    draw_today();    break;
    case SCREEN_MAX_SUB:  draw_max_sub();  break;
    case SCREEN_STATUS:   draw_status();   break;
    default: break;
  }

  draw_dot_indicator();
  last_drawn = current;
  dirty = false;
  last_refresh = now;
}

static void draw_dot_indicator() {
  const int cy = SCREEN_H - 10;
  const int spacing = 14;
  const int total_w = (SCREEN_COUNT - 1) * spacing;
  const int start_x = (SCREEN_W - total_w) / 2;
  for (int i = 0; i < SCREEN_COUNT; i++) {
    int x = start_x + i * spacing;
    if (i == current) M5.Display.fillCircle(x, cy, 3, COLOR_ACCENT);
    else              M5.Display.fillCircle(x, cy, 2, COLOR_INK_DIM);
  }
}

static uint16_t color_for_pct(float pct) {
  if (pct >= RING_ALERT_AT) return COLOR_ALERT;
  if (pct >= RING_WARN_AT)  return COLOR_WARN;
  return COLOR_OK;
}

static void draw_gauge(int x, int y, int w, int h, float pct) {
  if (pct < 0) pct = 0;
  if (pct > 1) pct = 1;
  uint16_t col = color_for_pct(pct);
  M5.Display.fillRect(x, y, w, h, COLOR_BG_ELEV);
  int fw = (int)(w * pct);
  M5.Display.fillRect(x, y, fw, h, col);
  M5.Display.drawRect(x, y, w, h, COLOR_INK_DIM);
}

static void label_value(int x, int y, const char *label,
                        const char *value, uint16_t value_color,
                        int label_w = 84) {
  M5.Display.setTextColor(COLOR_INK_DIM, COLOR_BG);
  M5.Display.setTextSize(1);
  M5.Display.setCursor(x, y);
  M5.Display.print(label);
  M5.Display.setTextColor(value_color, COLOR_BG);
  M5.Display.setCursor(x + label_w, y);
  M5.Display.print(value);
}

// =====================================================================
// Screen 1 — Total MTD
// =====================================================================
static void draw_total() {
  M5.Display.setTextColor(COLOR_ACCENT, COLOR_BG);
  M5.Display.setTextSize(2);
  M5.Display.setCursor(16, 10);
  M5.Display.print("API COSTS");

  M5.Display.setTextColor(COLOR_INK_DIM, COLOR_BG);
  M5.Display.setTextSize(1);
  M5.Display.setCursor(170, 16);
  M5.Display.print("MONTH TO DATE");

  if (!g_state.api.valid) {
    M5.Display.setTextColor(COLOR_INK_DIM, COLOR_BG);
    M5.Display.setTextSize(1);
    M5.Display.setCursor(16, 100);
    M5.Display.print("waiting for daemon...");
    return;
  }

  char buf[64];
  // Big total in the middle
  snprintf(buf, sizeof(buf), "$%.2f", g_state.api.mtd_total_usd);
  M5.Display.setTextColor(COLOR_INK, COLOR_BG);
  M5.Display.setTextSize(4);
  M5.Display.setCursor(16, 40);
  M5.Display.print(buf);

  // Gauge against budget
  draw_gauge(16, 90, 280, 12, g_state.api.budget_pct);
  snprintf(buf, sizeof(buf), "%d%% of $%.0f budget",
           (int)(g_state.api.budget_pct * 100),
           g_state.api.budget_monthly_usd);
  M5.Display.setTextColor(COLOR_INK_DIM, COLOR_BG);
  M5.Display.setTextSize(1);
  M5.Display.setCursor(16, 108);
  M5.Display.print(buf);

  // Stats below
  snprintf(buf, sizeof(buf), "$%.2f", g_state.api.today_total_usd);
  label_value(16, 138, "TODAY", buf, COLOR_INK);

  snprintf(buf, sizeof(buf), "$%.3f / hour", g_state.api.burn_per_hour_usd);
  label_value(16, 156, "BURN", buf, COLOR_INK);

  snprintf(buf, sizeof(buf), "$%.2f", g_state.api.projection_usd);
  uint16_t proj_col = g_state.api.over_budget ? COLOR_ALERT : COLOR_INK;
  label_value(16, 174, "PROJ", buf, proj_col);
  if (g_state.api.over_budget) {
    M5.Display.setTextColor(COLOR_ALERT, COLOR_BG);
    M5.Display.setCursor(16 + 84 + 60, 174);
    M5.Display.print("OVER");
  }

  snprintf(buf, sizeof(buf), "%u key%s",
           (unsigned)g_state.api.n_keys,
           g_state.api.n_keys == 1 ? "" : "s");
  label_value(16, 192, "KEYS", buf, COLOR_INK);
}

// =====================================================================
// Screen 2 — Per-Key list
// =====================================================================
static void draw_per_key() {
  M5.Display.setTextColor(COLOR_ACCENT, COLOR_BG);
  M5.Display.setTextSize(2);
  M5.Display.setCursor(16, 10);
  M5.Display.print("PER KEY");

  M5.Display.setTextColor(COLOR_INK_DIM, COLOR_BG);
  M5.Display.setTextSize(1);
  M5.Display.setCursor(170, 16);
  M5.Display.print("MONTH TO DATE");

  if (!g_state.api.valid || g_state.api.n_keys == 0) {
    M5.Display.setTextColor(COLOR_INK_DIM, COLOR_BG);
    M5.Display.setTextSize(1);
    M5.Display.setCursor(16, 60);
    M5.Display.print("no key data yet");
    return;
  }

  // Header row
  M5.Display.setTextColor(COLOR_INK_DIM, COLOR_BG);
  M5.Display.setTextSize(1);
  M5.Display.setCursor(16, 42);
  M5.Display.print("KEY");
  M5.Display.setCursor(180, 42);
  M5.Display.print("MTD");
  M5.Display.setCursor(240, 42);
  M5.Display.print("TODAY");
  M5.Display.drawFastHLine(16, 54, 288, COLOR_INK_DIM);

  // Rows — up to 6 visible (each row 24px tall)
  uint8_t n = g_state.api.n_keys;
  if (n > 6) n = 6;
  char buf[32];
  for (uint8_t i = 0; i < n; i++) {
    int y = 62 + i * 24;
    M5.Display.setTextColor(COLOR_INK, COLOR_BG);
    M5.Display.setTextSize(1);

    // Name (or id suffix if name is empty)
    const char *label = g_state.api.keys[i].name[0] ?
                          g_state.api.keys[i].name :
                          g_state.api.keys[i].id_suffix;
    M5.Display.setCursor(16, y);
    M5.Display.print(label);

    snprintf(buf, sizeof(buf), "$%.2f",
             g_state.api.keys[i].mtd_cost_usd);
    M5.Display.setCursor(180, y);
    M5.Display.print(buf);

    snprintf(buf, sizeof(buf), "$%.2f",
             g_state.api.keys[i].today_cost_usd);
    // Today column gets accent if non-zero
    if (g_state.api.keys[i].today_cost_usd > 0.001f) {
      M5.Display.setTextColor(COLOR_ACCENT, COLOR_BG);
    } else {
      M5.Display.setTextColor(COLOR_INK_DIM, COLOR_BG);
    }
    M5.Display.setCursor(240, y);
    M5.Display.print(buf);
  }
}

// =====================================================================
// Screen 3 — Today
// =====================================================================
static void draw_today() {
  M5.Display.setTextColor(COLOR_ACCENT, COLOR_BG);
  M5.Display.setTextSize(2);
  M5.Display.setCursor(16, 10);
  M5.Display.print("TODAY");

  if (!g_state.api.valid) {
    M5.Display.setTextColor(COLOR_INK_DIM, COLOR_BG);
    M5.Display.setTextSize(1);
    M5.Display.setCursor(16, 60);
    M5.Display.print("waiting for daemon...");
    return;
  }

  char buf[64];
  snprintf(buf, sizeof(buf), "$%.2f", g_state.api.today_total_usd);
  M5.Display.setTextColor(COLOR_INK, COLOR_BG);
  M5.Display.setTextSize(4);
  M5.Display.setCursor(16, 50);
  M5.Display.print(buf);

  snprintf(buf, sizeof(buf), "$%.3f / hour", g_state.api.burn_per_hour_usd);
  label_value(16, 110, "BURN", buf, COLOR_INK);

  // Top active key today
  const char *top_label = "none";
  float top_today = 0.0f;
  for (uint8_t i = 0; i < g_state.api.n_keys; i++) {
    if (g_state.api.keys[i].today_cost_usd > top_today) {
      top_today = g_state.api.keys[i].today_cost_usd;
      top_label = g_state.api.keys[i].name[0]
                    ? g_state.api.keys[i].name
                    : g_state.api.keys[i].id_suffix;
    }
  }
  snprintf(buf, sizeof(buf), "%s ($%.2f)", top_label, top_today);
  label_value(16, 130, "TOP", buf, COLOR_INK);

  // Active keys today (any with non-zero today_cost)
  uint8_t active = 0;
  for (uint8_t i = 0; i < g_state.api.n_keys; i++) {
    if (g_state.api.keys[i].today_cost_usd > 0.001f) active++;
  }
  snprintf(buf, sizeof(buf), "%u of %u", active, g_state.api.n_keys);
  label_value(16, 150, "ACTIVE", buf, COLOR_INK);
}

// =====================================================================
// Screen 4 — Max Subscription
// =====================================================================
static void draw_max_sub() {
  M5.Display.setTextColor(COLOR_ACCENT, COLOR_BG);
  M5.Display.setTextSize(2);
  M5.Display.setCursor(16, 10);
  M5.Display.print("MAX PLAN");

  M5.Display.setTextColor(COLOR_INK_DIM, COLOR_BG);
  M5.Display.setTextSize(1);
  M5.Display.setCursor(170, 16);
  M5.Display.print("5H WINDOW");

  if (!g_state.max_sub.valid) {
    M5.Display.setTextColor(COLOR_INK_DIM, COLOR_BG);
    M5.Display.setTextSize(1);
    M5.Display.setCursor(16, 100);
    M5.Display.print("waiting for daemon...");
    return;
  }

  char buf[64];
  // Big 5h percentage
  int pct5 = (int)(g_state.max_sub.util_5h_pct * 100.0f + 0.5f);
  snprintf(buf, sizeof(buf), "%d%%", pct5);
  uint16_t big_col = g_state.max_sub.over_5h ? COLOR_ALERT : COLOR_INK;
  M5.Display.setTextColor(big_col, COLOR_BG);
  M5.Display.setTextSize(5);
  M5.Display.setCursor(16, 38);
  M5.Display.print(buf);

  // Gauge for 5h
  draw_gauge(16, 100, 280, 14, g_state.max_sub.util_5h_pct);

  // 7d window if exposed
  if (g_state.max_sub.util_7d_pct > 0.0f) {
    int pct7 = (int)(g_state.max_sub.util_7d_pct * 100.0f + 0.5f);
    snprintf(buf, sizeof(buf), "%d%%", pct7);
    uint16_t col7 = g_state.max_sub.over_7d ? COLOR_ALERT : COLOR_INK;
    label_value(16, 130, "WEEKLY", buf, col7);
  }

  // Reset countdown
  if (g_state.max_sub.reset_5h_epoch > 0) {
    time_t now = time(NULL);
    uint32_t secs = (g_state.max_sub.reset_5h_epoch > (uint32_t)now)
                      ? (g_state.max_sub.reset_5h_epoch - (uint32_t)now)
                      : 0;
    if (secs) {
      uint32_t h = secs / 3600;
      uint32_t m = (secs % 3600) / 60;
      snprintf(buf, sizeof(buf), "%luh %lum",
               (unsigned long)h, (unsigned long)m);
    } else {
      snprintf(buf, sizeof(buf), "imminent");
    }
    label_value(16, 150, "RESETS", buf, COLOR_INK);
  }

  label_value(16, 170, "PLAN",
              g_state.max_sub.subscription_type[0]
                ? g_state.max_sub.subscription_type
                : "max",
              COLOR_INK);
  label_value(16, 190, "VIA", "Claude Code OAuth", COLOR_INK_DIM);
}


// =====================================================================
// Screen 5 — Status
// =====================================================================
static void draw_status() {
  M5.Display.setTextColor(COLOR_ACCENT, COLOR_BG);
  M5.Display.setTextSize(2);
  M5.Display.setCursor(16, 10);
  M5.Display.print("STATUS");

  char buf[64];

  const char *ble_str = g_state.ble_connected ? "paired" : "advertising";
  label_value(16, 50, "BLE", ble_str,
              g_state.ble_connected ? COLOR_OK : COLOR_WARN);

  if (g_state.last_push_ms == 0) {
    label_value(16, 70, "DAEMON", "waiting", COLOR_WARN);
    label_value(16, 90, "LAST PUSH", "—", COLOR_INK);
  } else {
    uint32_t age_ms = millis() - g_state.last_push_ms;
    bool fresh = age_ms < 10000;
    label_value(16, 70, "DAEMON", fresh ? "connected" : "stale",
                fresh ? COLOR_OK : COLOR_WARN);
    snprintf(buf, sizeof(buf), "%lus ago",
             (unsigned long)(age_ms / 1000));
    label_value(16, 90, "LAST PUSH", buf, COLOR_INK);
  }

  label_value(16, 120, "FW", OBOL_FW_VERSION, COLOR_INK);

  uint32_t up_s = millis() / 1000;
  snprintf(buf, sizeof(buf), "%luh %lum",
           (unsigned long)(up_s / 3600),
           (unsigned long)((up_s % 3600) / 60));
  label_value(16, 140, "UPTIME", buf, COLOR_INK);

  if (g_state.api.valid && g_state.api.billing_period_start[0]) {
    snprintf(buf, sizeof(buf), "%s / %s",
             g_state.api.billing_period_start,
             g_state.api.billing_period_end);
    label_value(16, 160, "PERIOD", buf, COLOR_INK);
  }
}
