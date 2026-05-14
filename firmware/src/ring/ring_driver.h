// ring_driver.h — SK6812 × 10 ring driver
//
// AWS-edition specific. Behind BOARD_HAS_AWS_LEDS — if compiling for the
// vanilla Core2, this driver compiles to no-ops.

#pragma once
#include "state.h"

namespace RingDriver {
  void init();
  void tick(const DeviceState &state);  // called at ~60Hz from ring_task
}
