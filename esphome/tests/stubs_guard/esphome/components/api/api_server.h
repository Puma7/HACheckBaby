#pragma once

namespace esphome::api {
struct APIServer {
  bool subscribed = false;
  bool is_connected_with_state_subscription() const { return subscribed; }
};
inline APIServer *global_api_server = nullptr;
}  // namespace esphome::api
