// config.h — compile-time constants for cyranometer firmware
#pragma once

// ---- Identity ----
#define CYRANOMETER_FW_VERSION  "0.2.0"
#define CYRANOMETER_HW          "core2-for-aws"

// ---- Hardware pins (Core2 for AWS specific) ----
#define PIN_SK6812_RING         25
#define NUM_LEDS_RING           10
#define I2C_ADDR_ATECC608B      0x35

// ---- BLE ----
#define BLE_DEVICE_NAME_PREFIX  "cyranometer"
#define CYRANO_SVC_UUID         "6379616E-6F6D-6574-6572-637972616E6F"
#define CYRANO_CHAR_USAGE_UUID  "6379616E-6F6D-6574-6572-7573616765BB"
#define CYRANO_CHAR_CONFIG_UUID "6379616E-6F6D-6574-6572-636F6E66BBBB"
#define CYRANO_CHAR_INFO_UUID   "6379616E-6F6D-6574-6572-696E666FBBBB"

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
#define SCREEN_COUNT            4

enum Screen {
  SCREEN_TOTAL = 0,
  SCREEN_PER_KEY,
  SCREEN_TODAY,
  SCREEN_STATUS,
};

// ---- Ring thresholds (percent of monthly budget) ----
#define RING_WARN_AT            0.50f
#define RING_ALERT_AT           0.80f
