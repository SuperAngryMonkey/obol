// state.h — shared device state for per-API-key cost tracking
//
// Model:
//   - Up to MAX_KEYS API keys
//   - Each key has: short ID, display name, MTD cost in cents
//   - Plus totals: month-to-date total, today total, budget, burn rate
//
// Daemon pushes the full state every 2s over BLE.

#pragma once
#include <Arduino.h>
#include <atomic>

#define MAX_KEYS 8                // generous; you have 4 today
#define KEY_NAME_MAX 16           // display label like "CyranoPi"
#define KEY_ID_MAX 12             // last-N chars of apikey_01… for de-anonymized cases

struct KeyEntry {
  char name[KEY_NAME_MAX];        // "CyranoPi" etc. (set by daemon via config)
  char id_suffix[KEY_ID_MAX];     // last chars of api_key_id, fallback label
  float mtd_cost_usd;             // month-to-date total for this key
  float today_cost_usd;           // today only
  uint32_t last_seen_day;         // YYYYMMDD as int; 0 if never seen
};

struct ApiCostState {
  std::atomic<bool> valid{false};

  // Totals across all keys
  float mtd_total_usd;
  float today_total_usd;
  float burn_per_hour_usd;        // computed from today / hours-elapsed
  float budget_monthly_usd;
  float budget_pct;               // 0.0..1.0
  float projection_usd;           // mtd / days_elapsed * days_in_month
  bool  over_budget;

  // Per-key list (compact; only the first n_keys are populated)
  uint8_t n_keys;
  KeyEntry keys[MAX_KEYS];

  // Window metadata
  char billing_period_start[12];  // "2026-05-01"
  char billing_period_end[12];    // "2026-05-31"
};

struct MaxSubState {
  std::atomic<bool> valid{false};
  float util_5h_pct;              // 0.0..1.0
  float util_7d_pct;              // 0.0..1.0
  uint32_t reset_5h_epoch;        // unix seconds, 0 if unknown
  uint32_t reset_7d_epoch;
  bool over_5h;
  bool over_7d;
  char subscription_type[8];      // "max" / "pro" / etc.
};

struct DeviceState {
  ApiCostState api;
  MaxSubState  max_sub;
  uint32_t last_push_ms;
  bool ble_connected;
  uint8_t ring_brightness;
  uint8_t screen_brightness;
  uint16_t screen_timeout_s;
};

extern DeviceState g_state;

void state_init(DeviceState &s);
