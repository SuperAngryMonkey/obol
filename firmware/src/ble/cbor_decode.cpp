// cbor_decode.cpp — minimal CBOR decoder for the per-key cost payload
//
// Schema (v2):
// {
//   "v": 2,
//   "ts": 1731600000,
//   "api": {
//     "mtd_total_usd": 1.26,
//     "today_total_usd": 0.0,
//     "burn_per_hour_usd": 0.0,
//     "budget_monthly_usd": 20.0,
//     "budget_pct": 0.063,
//     "projection_usd": 2.78,
//     "over_budget": false,
//     "billing_period_start": "2026-05-01",
//     "billing_period_end": "2026-05-31",
//     "keys": [
//       {"name":"CyranoPi", "id":"01ibA5", "mtd":0.94, "today":0.00},
//       ...
//     ]
//   }
// }

#include "cbor_decode.h"
#include "config.h"
#include <string.h>
#include <Arduino.h>
#include <ESP.h>

namespace {

struct Reader {
  const uint8_t *p;
  const uint8_t *end;
  bool ok;
};

static bool read_u8(Reader &r, uint8_t &v) {
  if (r.p >= r.end) { r.ok = false; return false; }
  v = *r.p++; return true;
}
static bool read_u16(Reader &r, uint16_t &v) {
  if (r.p + 2 > r.end) { r.ok = false; return false; }
  v = ((uint16_t)r.p[0] << 8) | r.p[1]; r.p += 2; return true;
}
static bool read_u32(Reader &r, uint32_t &v) {
  if (r.p + 4 > r.end) { r.ok = false; return false; }
  v = ((uint32_t)r.p[0] << 24) | ((uint32_t)r.p[1] << 16) |
      ((uint32_t)r.p[2] << 8)  | r.p[3];
  r.p += 4; return true;
}
static bool read_u64(Reader &r, uint64_t &v) {
  if (r.p + 8 > r.end) { r.ok = false; return false; }
  v = 0;
  for (int i = 0; i < 8; i++) v = (v << 8) | r.p[i];
  r.p += 8; return true;
}

static bool read_head(Reader &r, uint8_t &major, uint64_t &val) {
  uint8_t b;
  if (!read_u8(r, b)) return false;
  major = b >> 5;
  uint8_t info = b & 0x1f;
  if (info < 24) { val = info; return true; }
  if (info == 24) { uint8_t v; if (!read_u8(r, v)) return false; val = v; return true; }
  if (info == 25) { uint16_t v; if (!read_u16(r, v)) return false; val = v; return true; }
  if (info == 26) { uint32_t v; if (!read_u32(r, v)) return false; val = v; return true; }
  if (info == 27) { uint64_t v; if (!read_u64(r, v)) return false; val = v; return true; }
  r.ok = false; return false;
}

static bool read_float(Reader &r, double &out) {
  auto save = r.p;
  uint8_t major; uint64_t val;
  if (!read_head(r, major, val)) return false;
  if (major != 7) { r.p = save; return false; }
  uint8_t info = *save & 0x1f;
  if (info == 26) {
    uint32_t u = (uint32_t)val;
    float f; memcpy(&f, &u, 4);
    out = f; return true;
  } else if (info == 27) {
    uint64_t u = val;
    double d; memcpy(&d, &u, 8);
    out = d; return true;
  }
  return false;
}

static bool read_text(Reader &r, char *dst, size_t dstsz) {
  uint8_t major; uint64_t val;
  if (!read_head(r, major, val)) return false;
  if (major != 3) return false;
  size_t n = (size_t)val;
  if (r.p + n > r.end) { r.ok = false; return false; }
  size_t copy = (n < dstsz - 1) ? n : (dstsz - 1);
  memcpy(dst, r.p, copy);
  dst[copy] = '\0';
  r.p += n;
  return true;
}

static bool read_uint(Reader &r, uint64_t &out) {
  uint8_t major; uint64_t val;
  if (!read_head(r, major, val)) return false;
  if (major != 0) return false;
  out = val; return true;
}

static bool read_number(Reader &r, double &out) {
  auto save = r.p;
  uint8_t major; uint64_t val;
  if (!read_head(r, major, val)) return false;
  if (major == 0) { out = (double)val; return true; }
  if (major == 1) { out = -1.0 - (double)val; return true; }
  if (major == 7) { r.p = save; return read_float(r, out); }
  return false;
}

static int read_bool_or_null(Reader &r) {
  if (r.p >= r.end) return -1;
  uint8_t b = *r.p;
  if (b == 0xf4) { r.p++; return 0; }
  if (b == 0xf5) { r.p++; return 1; }
  if (b == 0xf6) { r.p++; return -2; }
  return -1;
}

static bool skip_item(Reader &r) {
  uint8_t major; uint64_t val;
  auto save = r.p;
  if (!read_head(r, major, val)) return false;
  switch (major) {
    case 0: case 1: return true;
    case 2: case 3:
      if (r.p + val > r.end) return false;
      r.p += val; return true;
    case 4:
      for (uint64_t i = 0; i < val; i++) if (!skip_item(r)) return false;
      return true;
    case 5:
      for (uint64_t i = 0; i < val * 2; i++) if (!skip_item(r)) return false;
      return true;
    case 7: return true;
    default: r.p = save; return false;
  }
}

template <typename Fn>
static bool read_map(Reader &r, Fn key_handler) {
  uint8_t major; uint64_t val;
  if (!read_head(r, major, val)) return false;
  if (major != 5) return false;
  uint64_t n = val;
  for (uint64_t i = 0; i < n; i++) {
    char key[24];
    if (!read_text(r, key, sizeof(key))) return false;
    if (!key_handler(key, r)) {
      if (!skip_item(r)) return false;
    }
  }
  return true;
}

static bool read_key_entry(Reader &r, KeyEntry &k) {
  k.name[0] = '\0';
  k.id_suffix[0] = '\0';
  k.mtd_cost_usd = 0;
  k.today_cost_usd = 0;
  return read_map(r, [&](const char *key, Reader &rr) -> bool {
    if (strcmp(key, "name") == 0)  return read_text(rr, k.name, sizeof(k.name));
    if (strcmp(key, "id") == 0)    return read_text(rr, k.id_suffix, sizeof(k.id_suffix));
    if (strcmp(key, "mtd") == 0)   { double d; if (!read_number(rr, d)) return false; k.mtd_cost_usd = (float)d; return true; }
    if (strcmp(key, "today") == 0) { double d; if (!read_number(rr, d)) return false; k.today_cost_usd = (float)d; return true; }
    return false;
  });
}

} // namespace

bool cbor_decode_usage(const uint8_t *buf, size_t len, DeviceState &state) {
  Reader r = { buf, buf + len, true };
  return read_map(r, [&](const char *key, Reader &rr) -> bool {
    if (strcmp(key, "v") == 0)  { uint64_t v; return read_uint(rr, v); }
    if (strcmp(key, "ts") == 0) { uint64_t t; return read_uint(rr, t); }
    if (strcmp(key, "api") == 0) {
      if (rr.p < rr.end && *rr.p == 0xf6) { rr.p++; state.api.valid = false; return true; }
      bool ok = read_map(rr, [&](const char *k, Reader &rrr) -> bool {
        if (strcmp(k, "mtd_total_usd") == 0)        { double d; if (!read_number(rrr, d)) return false; state.api.mtd_total_usd = (float)d; return true; }
        if (strcmp(k, "today_total_usd") == 0)      { double d; if (!read_number(rrr, d)) return false; state.api.today_total_usd = (float)d; return true; }
        if (strcmp(k, "burn_per_hour_usd") == 0)    { double d; if (!read_number(rrr, d)) return false; state.api.burn_per_hour_usd = (float)d; return true; }
        if (strcmp(k, "budget_monthly_usd") == 0)   { double d; if (!read_number(rrr, d)) return false; state.api.budget_monthly_usd = (float)d; return true; }
        if (strcmp(k, "budget_pct") == 0)           { double d; if (!read_number(rrr, d)) return false; state.api.budget_pct = (float)d; return true; }
        if (strcmp(k, "projection_usd") == 0)       { double d; if (!read_number(rrr, d)) return false; state.api.projection_usd = (float)d; return true; }
        if (strcmp(k, "over_budget") == 0)          { int b = read_bool_or_null(rrr); if (b < 0) return false; state.api.over_budget = (b == 1); return true; }
        if (strcmp(k, "billing_period_start") == 0) { return read_text(rrr, state.api.billing_period_start, sizeof(state.api.billing_period_start)); }
        if (strcmp(k, "billing_period_end") == 0)   { return read_text(rrr, state.api.billing_period_end, sizeof(state.api.billing_period_end)); }
        if (strcmp(k, "keys") == 0) {
          uint8_t major; uint64_t val;
          if (!read_head(rrr, major, val)) return false;
          if (major != 4) return false;
          state.api.n_keys = 0;
          for (uint64_t i = 0; i < val && i < MAX_KEYS; i++) {
            if (!read_key_entry(rrr, state.api.keys[i])) return false;
            state.api.n_keys++;
          }
          for (uint64_t i = MAX_KEYS; i < val; i++) {
            if (!skip_item(rrr)) return false;
          }
          return true;
        }
        return false;
      });
      if (ok) state.api.valid = true;
      return ok;
    }
    if (strcmp(key, "max") == 0) {
      if (rr.p < rr.end && *rr.p == 0xf6) { rr.p++; state.max_sub.valid = false; return true; }
      bool ok = read_map(rr, [&](const char *k, Reader &rrr) -> bool {
        if (strcmp(k, "util_5h_pct") == 0)        { double d; if (!read_number(rrr, d)) return false; state.max_sub.util_5h_pct = (float)d; return true; }
        if (strcmp(k, "util_7d_pct") == 0)        { double d; if (!read_number(rrr, d)) return false; state.max_sub.util_7d_pct = (float)d; return true; }
        if (strcmp(k, "reset_5h_epoch") == 0)     { uint64_t v; if (!read_uint(rrr, v)) return false; state.max_sub.reset_5h_epoch = (uint32_t)v; return true; }
        if (strcmp(k, "reset_7d_epoch") == 0)     { uint64_t v; if (!read_uint(rrr, v)) return false; state.max_sub.reset_7d_epoch = (uint32_t)v; return true; }
        if (strcmp(k, "over_5h") == 0)            { int b = read_bool_or_null(rrr); if (b < 0) return false; state.max_sub.over_5h = (b == 1); return true; }
        if (strcmp(k, "over_7d") == 0)            { int b = read_bool_or_null(rrr); if (b < 0) return false; state.max_sub.over_7d = (b == 1); return true; }
        if (strcmp(k, "subscription_type") == 0)  { return read_text(rrr, state.max_sub.subscription_type, sizeof(state.max_sub.subscription_type)); }
        return false;
      });
      if (ok) state.max_sub.valid = true;
      return ok;
    }
    return false;
  });
}

bool cbor_decode_config(const uint8_t *buf, size_t len, DeviceState &state) {
  Reader r = { buf, buf + len, true };
  return read_map(r, [&](const char *key, Reader &rr) -> bool {
    if (strcmp(key, "ring_brightness") == 0) {
      uint64_t v; if (!read_uint(rr, v)) return false;
      state.ring_brightness = (uint8_t)v; return true;
    }
    if (strcmp(key, "screen_brightness") == 0) {
      uint64_t v; if (!read_uint(rr, v)) return false;
      state.screen_brightness = (uint8_t)v; return true;
    }
    if (strcmp(key, "screen_timeout_s") == 0) {
      uint64_t v; if (!read_uint(rr, v)) return false;
      state.screen_timeout_s = (uint16_t)v; return true;
    }
    return false;
  });
}

// ---- Encoder for /info read ----
static size_t write_head(uint8_t *p, uint8_t major, uint64_t val) {
  if (val < 24) { *p = (major << 5) | (uint8_t)val; return 1; }
  if (val < 256) { p[0] = (major << 5) | 24; p[1] = (uint8_t)val; return 2; }
  if (val < 65536) {
    p[0] = (major << 5) | 25;
    p[1] = (uint8_t)(val >> 8); p[2] = (uint8_t)val; return 3;
  }
  if (val < 0x100000000ULL) {
    p[0] = (major << 5) | 26;
    for (int i = 0; i < 4; i++) p[1 + i] = (uint8_t)(val >> (24 - 8 * i));
    return 5;
  }
  p[0] = (major << 5) | 27;
  for (int i = 0; i < 8; i++) p[1 + i] = (uint8_t)(val >> (56 - 8 * i));
  return 9;
}

static size_t write_text(uint8_t *p, const char *s) {
  size_t n = strlen(s);
  size_t hl = write_head(p, 3, n);
  memcpy(p + hl, s, n);
  return hl + n;
}

size_t cbor_encode_info(uint8_t *out, size_t cap, const DeviceState &state) {
  (void)cap;
  uint8_t *p = out;
  p += write_head(p, 5, 7);

  p += write_text(p, "v");        p += write_head(p, 0, 2);
  p += write_text(p, "fw");       p += write_text(p, OBOL_FW_VERSION);
  p += write_text(p, "hw");       p += write_text(p, OBOL_HW);
  p += write_text(p, "uptime_s"); p += write_head(p, 0, millis() / 1000);
  p += write_text(p, "on_usb");   *p++ = 0xf5;
  p += write_text(p, "free_heap"); p += write_head(p, 0, ESP.getFreeHeap());
  p += write_text(p, "ble_paired_count"); p += write_head(p, 0, 1);

  return (size_t)(p - out);
}
