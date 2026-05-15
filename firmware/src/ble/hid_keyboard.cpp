// hid_keyboard.cpp — NimBLE HID keyboard, sends chords to host
//
// NimBLE-Arduino ships a BleKeyboard-style API via the HIDDevice helper.
// We expose three chord IDs and translate each to a sequence of HID usage
// codes with appropriate modifiers.

#include "hid_keyboard.h"
#include <NimBLEDevice.h>
#include <NimBLEHIDDevice.h>

namespace HidKeyboard {

static NimBLEHIDDevice *hid = nullptr;
static NimBLECharacteristic *input_kbd = nullptr;
static bool connected = false;

// HID report descriptor — standard 8-byte boot keyboard
static const uint8_t REPORT_MAP[] = {
  0x05, 0x01,        // Usage Page (Generic Desktop)
  0x09, 0x06,        // Usage (Keyboard)
  0xA1, 0x01,        // Collection (Application)
  0x85, 0x01,        //   Report ID (1)
  0x05, 0x07,        //   Usage Page (Key Codes)
  0x19, 0xE0,        //   Usage Minimum (224)
  0x29, 0xE7,        //   Usage Maximum (231)
  0x15, 0x00,        //   Logical Minimum (0)
  0x25, 0x01,        //   Logical Maximum (1)
  0x75, 0x01,        //   Report Size (1)
  0x95, 0x08,        //   Report Count (8)
  0x81, 0x02,        //   Input (Data, Variable, Absolute) — modifiers
  0x95, 0x01,        //   Report Count (1)
  0x75, 0x08,        //   Report Size (8)
  0x81, 0x01,        //   Input (Constant) — reserved
  0x95, 0x06,        //   Report Count (6)
  0x75, 0x08,        //   Report Size (8)
  0x15, 0x00,        //   Logical Minimum (0)
  0x25, 0x65,        //   Logical Maximum (101)
  0x05, 0x07,        //   Usage Page (Key Codes)
  0x19, 0x00,        //   Usage Minimum (0)
  0x29, 0x65,        //   Usage Maximum (101)
  0x81, 0x00,        //   Input (Data, Array)
  0xC0               // End Collection
};

class ServerCb : public NimBLEServerCallbacks {
  void onConnect(NimBLEServer *) override { connected = true; }
  void onDisconnect(NimBLEServer *) override {
    connected = false;
    NimBLEDevice::startAdvertising();
  }
};

void begin(const char *device_name) {
  NimBLEDevice::init(device_name);
  NimBLEDevice::setMTU(517);   // max ATT MTU — supports our ~588-byte payloads
                               // split into two writes if needed by daemon
  NimBLEDevice::setSecurityAuth(true, true, true);  // bond, MITM, SC
  NimBLEDevice::setSecurityIOCap(BLE_HS_IO_NO_INPUT_OUTPUT);

  NimBLEServer *server = NimBLEDevice::createServer();
  server->setCallbacks(new ServerCb());

  hid = new NimBLEHIDDevice(server);
  hid->manufacturer()->setValue("800 Pound Gorilla");
  hid->pnp(0x02, 0x05ac, 0x820a, 0x0210);   // generic Apple-like
  hid->hidInfo(0x00, 0x01);

  input_kbd = hid->inputReport(1);
  hid->reportMap((uint8_t *)REPORT_MAP, sizeof(REPORT_MAP));
  hid->startServices();

  NimBLEAdvertising *adv = NimBLEDevice::getAdvertising();
  adv->setAppearance(HID_KEYBOARD);
  adv->addServiceUUID(hid->hidService()->getUUID());
}

static void send_key(uint8_t modifier, uint8_t key) {
  if (!connected || !input_kbd) return;
  uint8_t report[8] = {modifier, 0, key, 0, 0, 0, 0, 0};
  input_kbd->setValue(report, 8);
  input_kbd->notify();
  delay(5);
  uint8_t release[8] = {0};
  input_kbd->setValue(release, 8);
  input_kbd->notify();
}

// HID usage codes
#define HID_KEY_SPACE        0x2C
#define HID_KEY_TAB          0x2B
#define HID_KEY_ESCAPE       0x29
#define HID_KEY_PERIOD       0x37
#define HID_MOD_LSHIFT       0x02
#define HID_MOD_LGUI         0x08      // Cmd on Mac

void sendChord(HidChord chord) {
  switch (chord) {
    case HID_CHORD_SPACE:
      send_key(0, HID_KEY_SPACE);
      break;
    case HID_CHORD_SHIFT_TAB:
      send_key(HID_MOD_LSHIFT, HID_KEY_TAB);
      break;
    case HID_CHORD_CMD_ESC:
      send_key(HID_MOD_LGUI, HID_KEY_ESCAPE);
      break;
    case HID_CHORD_CMD_DOT:
      send_key(HID_MOD_LGUI, HID_KEY_PERIOD);
      break;
  }
}

bool isConnected() { return connected; }

} // namespace HidKeyboard
