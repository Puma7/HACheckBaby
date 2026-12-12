#pragma once

#include <cstddef>
#include <cstdint>
#include <deque>

namespace esphome::uart {
struct UARTComponent {
  size_t get_rx_buffer_size() const { return 1024; }
};

class UARTDevice {
 public:
  std::deque<uint8_t> bytes;
  size_t available() const { return bytes.size(); }
  bool read_byte(uint8_t *byte) {
    if (bytes.empty()) return false;
    *byte = bytes.front();
    bytes.pop_front();
    return true;
  }

 protected:
  UARTComponent uart_;
  UARTComponent *parent_ = &uart_;
};
}  // namespace esphome::uart
