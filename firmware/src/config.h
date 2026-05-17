// config.h — compile-time constants for obol firmware
#pragma once

// ---- Identity ----
#define OBOL_FW_VERSION  "1.2.2"
#define OBOL_HW          "core2-for-aws"

// ---- Hardware pins (Core2 for AWS specific) ----
#define PIN_SK6812_RING         25
#define NUM_LEDS_RING           10
#define I2C_ADDR_ATECC608B      0x35

// ---- BLE ----
#define BLE_DEVICE_NAME_PREFIX  "obol"
#define OBOL_SVC_UUID         "6f626f6c-0001-4001-8001-636861726f6e"
#define OBOL_CHAR_USAGE_UUID  "6f626f6c-0002-4001-8001-7573616765bb"
#define OBOL_CHAR_CONFIG_UUID "6f626f6c-0003-4001-8001-636f6e666967"
#define OBOL_CHAR_INFO_UUID   "6f626f6c-0004-4001-8001-696e666f0bbb"

// ---- HID chord IDs ----
enum HidChord {
  HID_CHORD_SPACE = 1,
  HID_CHORD_SHIFT_TAB,
  HID_CHORD_CMD_ESC,
  HID_CHORD_CMD_DOT,
};

// ---- UI ----
#define SCREEN_W                320
#define SCREEN_H                240
#define SCREEN_COUNT            5

enum Screen {
  SCREEN_TOTAL = 0,
  SCREEN_PER_KEY,
  SCREEN_TODAY,
  SCREEN_MAX_SUB,
  SCREEN_STATUS,
};

// ---- Ring thresholds (percent of monthly budget) ----
#define RING_WARN_AT            0.50f
#define RING_ALERT_AT           0.80f
