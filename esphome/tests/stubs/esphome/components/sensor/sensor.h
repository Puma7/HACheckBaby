#pragma once

#include "esphome/core/component.h"

namespace esphome::sensor {
using Sensor = TestEntity<float>;
}
#define SUB_SENSOR(name) TEST_ENTITY(name, sensor, Sensor)
