#pragma once

#include "esphome/core/component.h"

namespace esphome::binary_sensor {
using BinarySensor = TestEntity<bool>;
}
#define SUB_BINARY_SENSOR(name) TEST_ENTITY(name, binary_sensor, BinarySensor)
