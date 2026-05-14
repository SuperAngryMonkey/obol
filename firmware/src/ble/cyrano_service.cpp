// cyrano_service.cpp — GATT service: receives usage, accepts config, exposes info

#include "cyrano_service.h"
#include "config.h"
#include "state.h"
#include "cbor_decode.h"
#include <NimBLEDevice.h>
#include <ESP.h>

namespace CyranoService {

static NimBLECharacteristic *char_usage = nullptr;
static NimBLECharacteristic *char_config = nullptr;
static NimBLECharacteristic *char_info = nullptr;

class UsageCb : public NimBLECharacteristicCallbacks {
  void onWrite(NimBLECharacteristic *c) override {
    std::string value = c->getValue();
    if (value.empty()) return;
    if (!cbor_decode_usage((const uint8_t *)value.data(), value.size(),
                            g_state)) {
      Serial.println("[ble] usage payload decode failed");
      return;
    }
    g_state.last_push_ms = millis();
    g_state.ble_connected = true;
  }
};

class ConfigCb : public NimBLECharacteristicCallbacks {
  void onWrite(NimBLECharacteristic *c) override {
    std::string value = c->getValue();
    if (value.empty()) return;
    cbor_decode_config((const uint8_t *)value.data(), value.size(),
                        g_state);
  }
};

class InfoCb : public NimBLECharacteristicCallbacks {
  void onRead(NimBLECharacteristic *c) override {
    uint8_t buf[128];
    size_t n = cbor_encode_info(buf, sizeof(buf), g_state);
    c->setValue(buf, n);
  }
};

void begin() {
  NimBLEServer *server = NimBLEDevice::createServer();
  NimBLEService *svc = server->createService(CYRANO_SVC_UUID);

  char_usage = svc->createCharacteristic(
      CYRANO_CHAR_USAGE_UUID,
      NIMBLE_PROPERTY::WRITE | NIMBLE_PROPERTY::WRITE_NR);
  char_usage->setCallbacks(new UsageCb());

  char_config = svc->createCharacteristic(
      CYRANO_CHAR_CONFIG_UUID, NIMBLE_PROPERTY::WRITE);
  char_config->setCallbacks(new ConfigCb());

  char_info = svc->createCharacteristic(
      CYRANO_CHAR_INFO_UUID, NIMBLE_PROPERTY::READ);
  char_info->setCallbacks(new InfoCb());

  svc->start();

  NimBLEAdvertising *adv = NimBLEDevice::getAdvertising();
  adv->addServiceUUID(CYRANO_SVC_UUID);
}

} // namespace CyranoService
