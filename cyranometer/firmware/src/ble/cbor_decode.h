#pragma once
#include <stddef.h>
#include <stdint.h>
#include "state.h"

bool cbor_decode_usage(const uint8_t *buf, size_t len, DeviceState &state);
bool cbor_decode_config(const uint8_t *buf, size_t len, DeviceState &state);
size_t cbor_encode_info(uint8_t *out, size_t cap, const DeviceState &state);
