#pragma once

#include "esphome/core/component.h"

namespace esphome::text_sensor {
using TextSensor = TestEntity<std::string>;
}
#define SUB_TEXT_SENSOR(name) TEST_ENTITY(name, text_sensor, TextSensor)
