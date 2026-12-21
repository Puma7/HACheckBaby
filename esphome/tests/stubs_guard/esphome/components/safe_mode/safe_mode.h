#pragma once

namespace esphome::safe_mode {
struct SafeModeComponent {
  unsigned marks = 0;
  void mark_successful() { ++marks; }
};
}  // namespace esphome::safe_mode
