#pragma once

#include <cstdint>
#include <functional>
#include <string>
#include <vector>

namespace esphome {
namespace setup_priority {
constexpr float LATE = 0;
}

class Component {
 public:
  virtual ~Component() = default;
  virtual float get_setup_priority() const { return 0; }
  virtual void setup() {}
  virtual void dump_config() {}
  virtual void loop() {}
  void status_set_warning(const char *) { warning = true; }
  void status_clear_warning() { warning = false; }
  // Tests run pending timeouts themselves with run_timeouts().
  void set_timeout(const char *, uint32_t, std::function<void()> &&f) { timeouts.push_back(std::move(f)); }
  void run_timeouts() {
    auto pending = std::move(timeouts);
    timeouts.clear();
    for (auto &f : pending) f();
  }
  bool warning = false;
  std::vector<std::function<void()>> timeouts;
};

// Count publications, including repeated values. Do not model HA deduplication.
template<typename T> struct TestEntity {
  T state{};
  unsigned publications = 0;
  bool valid = false;
  bool has_state() const { return valid; }
  void invalidate_state() { valid = false; }
  void publish_state(const T &value) {
    state = value;
    ++publications;
    valid = true;
  }
};
}  // namespace esphome

#define TEST_ENTITY(name, kind, type)                                      \
 protected:                                                               \
  kind::type *name##_##kind##_ = nullptr;                                \
                                                                          \
 public:                                                                  \
  void set_##name##_##kind(kind::type *entity) { name##_##kind##_ = entity; }
