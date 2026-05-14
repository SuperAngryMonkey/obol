// ring_driver.cpp — SK6812 × 10 ring, driven by total API budget burn

#include "ring_driver.h"
#include "config.h"

#ifdef BOARD_HAS_AWS_LEDS
  #include <FastLED.h>
  static CRGB leds[NUM_LEDS_RING];
#endif

namespace RingDriver {

void init() {
#ifdef BOARD_HAS_AWS_LEDS
  FastLED.addLeds<SK6812, PIN_SK6812_RING, GRB>(leds, NUM_LEDS_RING);
  FastLED.setBrightness(32);
  FastLED.clear(true);
#endif
}

#ifdef BOARD_HAS_AWS_LEDS

static CRGB hue_for_pct(float pct) {
  if (pct >= RING_ALERT_AT) return CRGB(0xef, 0x47, 0x6f);
  if (pct >= RING_WARN_AT)  return CRGB(0xff, 0xd1, 0x66);
  return CRGB(0x4e, 0xcd, 0xc4);
}

static void render_meter(float pct) {
  uint8_t lit = (uint8_t)ceilf(pct * NUM_LEDS_RING);
  if (lit > NUM_LEDS_RING) lit = NUM_LEDS_RING;
  CRGB col = hue_for_pct(pct);

  uint8_t bright = 32;
  if (pct >= 1.0f) {
    float phase = (float)(millis() % 2000) / 2000.0f;
    float pulse = 0.5f + 0.5f * sinf(phase * 2.0f * 3.14159f);
    bright = (uint8_t)(16 + 48 * pulse);
  }

  FastLED.setBrightness(bright);
  for (int i = 0; i < NUM_LEDS_RING; i++) {
    leds[i] = (i < lit) ? col : CRGB::Black;
  }
  FastLED.show();
}

static void render_pairing_chase() {
  uint8_t pos = (millis() / 100) % NUM_LEDS_RING;
  for (int i = 0; i < NUM_LEDS_RING; i++) {
    leds[i] = (i == pos) ? CRGB(0x47, 0x9b, 0xff) : CRGB::Black;
  }
  FastLED.setBrightness(24);
  FastLED.show();
}

void tick(const DeviceState &state) {
  if (!state.ble_connected) {
    render_pairing_chase();
    return;
  }
  if (!state.api.valid) {
    // Connected but no data — single LED at 12 o'clock breathing
    float phase = (float)(millis() % 2000) / 2000.0f;
    float pulse = 0.5f + 0.5f * sinf(phase * 2.0f * 3.14159f);
    for (int i = 0; i < NUM_LEDS_RING; i++) leds[i] = CRGB::Black;
    leds[0] = CRGB(0x8a, 0x8a, 0x82);
    FastLED.setBrightness((uint8_t)(8 + 16 * pulse));
    FastLED.show();
    return;
  }
  render_meter(state.api.budget_pct);
}

#else
void tick(const DeviceState &state) { (void)state; }
#endif

} // namespace RingDriver
