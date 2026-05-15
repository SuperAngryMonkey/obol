#include "state.h"
#include <string.h>

DeviceState g_state;

void state_init(DeviceState &s) {
  memset(&s, 0, sizeof(s));
  s.ring_brightness = 32;
  s.screen_brightness = 128;
  s.screen_timeout_s = 30;
  s.ble_connected = false;
  s.last_push_ms = 0;
  s.api.valid = false;
  s.api.n_keys = 0;
  s.api.budget_monthly_usd = 20.0f;   // default; daemon overrides via config
  s.max_sub.valid = false;
  strcpy(s.max_sub.subscription_type, "max");
}
