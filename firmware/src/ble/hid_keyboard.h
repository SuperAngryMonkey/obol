// hid_keyboard.h — BLE HID keyboard role
//
// Sends key chords on button presses. macOS recognizes us as a generic
// keyboard and processes the shortcuts in whatever has focus.

#pragma once
#include <Arduino.h>
#include "config.h"

namespace HidKeyboard {
  void begin(const char *device_name);
  void sendChord(HidChord chord);
  bool isConnected();
}
