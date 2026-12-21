#pragma once

namespace esphome {
struct Application {
  unsigned reboots = 0;
  void reboot() { ++reboots; }
};
inline Application App;
}  // namespace esphome
