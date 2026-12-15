#pragma once
namespace esphome {
// Track requests, not processor throughput or scheduler latency.
class HighFrequencyLoopRequester {
 public:
  inline static unsigned active = 0;
  void start() {
    if (!running_) ++active;
    running_ = true;
  }
  void stop() {
    if (running_) --active;
    running_ = false;
  }
 private:
  bool running_{false};
};
}  // namespace esphome
