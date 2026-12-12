#pragma once

#include <cstdint>

// Read-driven synthetic clock. The service schedule is fixed externally for
// both adapters. A nonzero charge only stresses the real cooperative budget.
namespace esphome {
inline uint32_t service_ms = 0, read_cost_us = 0, elapsed_us = 0;

inline void start_pass(uint32_t ms, uint32_t cost_us) {
  service_ms = ms;
  read_cost_us = cost_us;
  elapsed_us = 0;
}

inline uint32_t millis() { return service_ms + elapsed_us / 1000U; }
inline uint32_t micros() {
  const uint32_t value = service_ms * 1000U + elapsed_us;
  elapsed_us += read_cost_us;
  return value;
}
}  // namespace esphome
