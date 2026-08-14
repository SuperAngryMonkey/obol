// obol — main.cpp v0.2 (per-key cost dashboard)
//
// Boot:
//   1. M5Unified
//   2. NimBLE composite (HID + obol GATT)
//   3. FastLED ring task on core 0
//   4. UI render loop on core 1 with swipe detection

#include <Arduino.h>
#include <M5Unified.h>
#include <NimBLEDevice.h>

#include "config.h"
#include "ui/ui.h"
#include "ble/obol_service.h"
#include "ble/hid_keyboard.h"
#include "ring/ring_driver.h"
#include "state.h"

static void ring_task(void *arg) {
  (void)arg;
  RingDriver::init();
  TickType_t last = xTaskGetTickCount();
  while (true) {
    RingDriver::tick(g_state);
    vTaskDelayUntil(&last, pdMS_TO_TICKS(16));
  }
}

// Swipe detection
static int swipe_start_x = -1;
static int swipe_start_y = -1;
static uint32_t swipe_start_ms = 0;
static bool swipe_active = false;

#define SWIPE_MIN_DX     60
#define SWIPE_MAX_DY     40
#define SWIPE_MAX_MS     800

static void handle_touch() {
  auto t = M5.Touch.getDetail();
  if (t.isPressed()) {
    if (!swipe_active) {
      swipe_start_x = t.x;
      swipe_start_y = t.y;
      swipe_start_ms = millis();
      swipe_active = true;
    }
  } else if (swipe_active) {
    swipe_active = false;
    int dx = t.x - swipe_start_x;
    int dy = t.y - swipe_start_y;
    uint32_t dt = millis() - swipe_start_ms;
    if (dt < SWIPE_MAX_MS && abs(dy) < SWIPE_MAX_DY && abs(dx) >= SWIPE_MIN_DX) {
      Screen cur = ui_current_screen();
      if (dx < 0 && cur < SCREEN_COUNT - 1) {
        ui_show_screen((Screen)(cur + 1));
      } else if (dx > 0 && cur > 0) {
        ui_show_screen((Screen)(cur - 1));
      }
    }
  }
}

void setup() {
  auto cfg = M5.config();
  cfg.serial_baudrate = 115200;
  cfg.led_brightness = 0;
  cfg.clear_display = true;
  cfg.output_power = true;
  M5.begin(cfg);
  M5.Display.setBrightness(128);
  M5.Display.setRotation(1);

  Serial.println("[boot] obol v" OBOL_FW_VERSION " starting");
  Serial.printf("[boot] free heap: %u, free psram: %u\n",
                (unsigned)ESP.getFreeHeap(), (unsigned)ESP.getFreePsram());

  state_init(g_state);

  ui_init();
  ui_show_screen(SCREEN_TOTAL);

  NimBLEDevice::init("obol");
  NimBLEDevice::setMTU(517);
  NimBLEDevice::setSecurityAuth(false, false, false);
  NimBLEDevice::setSecurityIOCap(0x03);
  ObolService::begin();
  NimBLEDevice::startAdvertising();
  Serial.println("[boot] BLE advertising");

  xTaskCreatePinnedToCore(ring_task, "ring", 4096, NULL, 2, NULL, 0);

  Serial.println("[boot] ready");
}

void loop() {
  M5.update();

  // if (M5.BtnA.wasPressed()) HidKeyboard::sendChord(HID_CHORD_SPACE);
  // if (M5.BtnB.wasPressed()) HidKeyboard::sendChord(HID_CHORD_SHIFT_TAB);
  // if (M5.BtnC.wasPressed()) HidKeyboard::sendChord(HID_CHORD_CMD_ESC);

  handle_touch();

  static uint32_t last_render = 0;
  uint32_t now = millis();
  if (now - last_render >= 100) {     // 10 FPS is plenty for a number display
    last_render = now;
    ui_render();
  }

  delay(5);
}
