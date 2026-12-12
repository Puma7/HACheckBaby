#pragma once

#include <cstdint>

namespace esphome {
inline uint32_t test_time_ms = 0;
inline uint32_t millis() { return test_time_ms; }
inline uint32_t micros() { return test_time_ms * 1000U; }
}  // namespace esphome
