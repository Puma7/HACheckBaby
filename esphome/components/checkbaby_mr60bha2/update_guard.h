#pragma once

// Decides whether a freshly installed controller image may stay.
//
// ESP-IDF boots a new OTA image in the "pending verify" state. If the
// application never confirms it, the next reset of any kind makes the
// bootloader return to the previous image. ESPHome's safe_mode would confirm
// after a fixed time even when the new image cannot reach Home Assistant or
// reads no radar data. This guard confirms only after the image has shown that
// it does its job, and asks for a rollback when it has not by the deadline.
//
// Pure logic without ESPHome or ESP-IDF headers, so host tests can drive it.

#include <cstdint>

namespace checkbaby_mr60bha2_update {

enum class Boot : uint8_t {
  NORMAL,        // Image already confirmed, or installed over USB.
  PENDING,       // First boot after an OTA update; the bootloader can roll back.
  ROLLED_BACK,   // The last update was refused and this is the previous image.
  NO_ROLLBACK,   // First boot after an OTA update, but the bootloader cannot roll back.
};

enum class Action : uint8_t { WAIT, CONFIRM, ROLL_BACK };

struct GuardConfig {
  // Survive at least this long before any confirmation (crash and watchdog loops).
  uint32_t min_uptime_ms = 60000;
  // Unconfirmed after this long: give up and return to the previous image.
  uint32_t deadline_ms = 600000;
  // Valid radar frames this boot before a new image counts as reading the radar.
  uint32_t min_radar_frames = 20;
  // Home Assistant must stay connected this long without interruption.
  uint32_t api_hold_ms = 30000;

  bool valid() const {
    return min_uptime_ms > 0 && api_hold_ms > 0 && min_radar_frames > 0 &&
           deadline_ms >= min_uptime_ms && deadline_ms - min_uptime_ms >= api_hold_ms;
  }
};

class UpdateGuard {
 public:
  void begin(Boot boot, const GuardConfig &cfg) {
    this->boot_ = boot;
    this->cfg_ = cfg;
    this->done_ = false;
    this->api_since_valid_ = false;
    this->outcome_ = nullptr;
  }

  // Call regularly with time since boot, the Home Assistant connection state and
  // the number of valid radar frames parsed since boot. Returns CONFIRM or
  // ROLL_BACK exactly once; WAIT before and after.
  Action step(uint32_t uptime_ms, bool api_connected, uint32_t radar_frames) {
    if (this->done_) return Action::WAIT;
    if (!api_connected) {
      this->api_since_valid_ = false;
    } else if (!this->api_since_valid_) {
      this->api_since_valid_ = true;
      this->api_since_ms_ = uptime_ms;
    }
    if (uptime_ms < this->cfg_.min_uptime_ms) return Action::WAIT;

    if (this->boot_ != Boot::PENDING) {
      // Nothing to verify: keep ESPHome's usual "survived a minute" meaning so
      // the boot-loop counter resets as before.
      return this->finish_(Action::CONFIRM, nullptr);
    }
    const bool api_ok = this->api_since_valid_ && uptime_ms - this->api_since_ms_ >= this->cfg_.api_hold_ms;
    const bool radar_ok = radar_frames >= this->cfg_.min_radar_frames;
    if (api_ok && radar_ok) return this->finish_(Action::CONFIRM, nullptr);
    if (uptime_ms >= this->cfg_.deadline_ms) {
      return this->finish_(Action::ROLL_BACK, !radar_ok && !api_ok ? "no radar data and no Home Assistant connection"
                                              : !radar_ok          ? "no radar data"
                                                                   : "no stable Home Assistant connection");
    }
    return Action::WAIT;
  }

  Boot boot() const { return this->boot_; }
  bool done() const { return this->done_; }
  // Why the guard asked for a rollback, or nullptr.
  const char *failure() const { return this->outcome_; }

  // Short state for Home Assistant.
  const char *status() const {
    switch (this->boot_) {
      case Boot::PENDING:
        if (!this->done_) return "Checking new firmware";
        return this->outcome_ == nullptr ? "Update confirmed" : "Rolling back";
      case Boot::ROLLED_BACK:
        return "Last update rolled back";
      case Boot::NO_ROLLBACK:
        return "Updated without rollback protection";
      case Boot::NORMAL:
      default:
        return "Ready";
    }
  }

 private:
  Action finish_(Action action, const char *failure) {
    this->done_ = true;
    this->outcome_ = failure;
    return action;
  }

  Boot boot_{Boot::NORMAL};
  GuardConfig cfg_{};
  bool done_{false};
  bool api_since_valid_{false};
  uint32_t api_since_ms_{0};
  const char *outcome_{nullptr};
};

}  // namespace checkbaby_mr60bha2_update
