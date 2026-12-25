// Host test for the update guard: when a new controller image may stay.
#include "update_guard.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <initializer_list>

using namespace checkbaby_mr60bha2_update;

namespace {

void check(bool condition, const char *expr, int line) {
  if (!condition) {
    std::fprintf(stderr, "FAIL line %d: %s\n", line, expr);
    std::exit(1);
  }
}
#define CHECK(expr) check((expr), #expr, __LINE__)

const GuardConfig kCfg{60000, 600000, 20, 30000};

// Drive the guard every 2 s like the hub does. Returns the first non-WAIT
// action and the time it happened, or WAIT if none happened before `until`.
struct Run {
  Action action{Action::WAIT};
  uint32_t at_ms{0};
};

template<typename Api, typename Frames> Run drive(UpdateGuard &guard, uint32_t until, Api api, Frames frames) {
  for (uint32_t t = 0; t <= until; t += 2000) {
    const Action a = guard.step(t, api(t), frames(t));
    if (a != Action::WAIT) return {a, t};
  }
  return {};
}

void test_healthy_update_is_kept() {
  UpdateGuard g;
  g.begin(Boot::PENDING, kCfg);
  CHECK(std::strcmp(g.status(), "Checking new firmware") == 0);
  // HA connects at 20 s, radar frames arrive from the start.
  const Run r = drive(g, 700000, [](uint32_t t) { return t >= 20000; }, [](uint32_t t) { return t / 500; });
  CHECK(r.action == Action::CONFIRM);
  CHECK(r.at_ms == 60000);  // Never before the minimum uptime.
  CHECK(g.failure() == nullptr);
  CHECK(std::strcmp(g.status(), "Update confirmed") == 0);
  // Reports exactly once.
  CHECK(g.step(r.at_ms + 2000, true, 1000) == Action::WAIT);
}

void test_late_home_assistant_waits_for_hold() {
  UpdateGuard g;
  g.begin(Boot::PENDING, kCfg);
  const Run r = drive(g, 700000, [](uint32_t t) { return t >= 100000; }, [](uint32_t) { return 500u; });
  CHECK(r.action == Action::CONFIRM);
  CHECK(r.at_ms == 130000);
}

void test_flapping_connection_restarts_hold() {
  UpdateGuard g;
  g.begin(Boot::PENDING, kCfg);
  // Connected, but drops for one sample every 20 s: never 30 s in one piece.
  const Run r = drive(g, 700000, [](uint32_t t) { return t % 20000 != 0; }, [](uint32_t) { return 500u; });
  CHECK(r.action == Action::ROLL_BACK);
  CHECK(r.at_ms == 600000);
  CHECK(std::strcmp(g.failure(), "no stable Home Assistant connection") == 0);
  CHECK(std::strcmp(g.status(), "Rolling back") == 0);
}

void test_no_radar_rolls_back() {
  UpdateGuard g;
  g.begin(Boot::PENDING, kCfg);
  const Run r = drive(g, 700000, [](uint32_t) { return true; }, [](uint32_t) { return 19u; });
  CHECK(r.action == Action::ROLL_BACK);
  CHECK(r.at_ms == 600000);
  CHECK(std::strcmp(g.failure(), "no radar data") == 0);
}

void test_nothing_works_rolls_back() {
  UpdateGuard g;
  g.begin(Boot::PENDING, kCfg);
  const Run r = drive(g, 700000, [](uint32_t) { return false; }, [](uint32_t) { return 0u; });
  CHECK(r.action == Action::ROLL_BACK);
  CHECK(std::strcmp(g.failure(), "no radar data and no Home Assistant connection") == 0);
  CHECK(g.step(700000, true, 1000) == Action::WAIT);
}

void test_ordinary_boots_confirm_after_uptime_only() {
  for (Boot boot : {Boot::NORMAL, Boot::ROLLED_BACK, Boot::NO_ROLLBACK}) {
    UpdateGuard g;
    g.begin(boot, kCfg);
    // No HA, no radar: an ordinary boot must not loop or roll back.
    const Run r = drive(g, 700000, [](uint32_t) { return false; }, [](uint32_t) { return 0u; });
    CHECK(r.action == Action::CONFIRM);
    CHECK(r.at_ms == 60000);
  }
  UpdateGuard g;
  g.begin(Boot::ROLLED_BACK, kCfg);
  CHECK(std::strcmp(g.status(), "Last update rolled back") == 0);
  g.begin(Boot::NO_ROLLBACK, kCfg);
  CHECK(std::strcmp(g.status(), "Updated without rollback protection") == 0);
  g.begin(Boot::NORMAL, kCfg);
  CHECK(std::strcmp(g.status(), "Ready") == 0);
}

void test_config_validation() {
  CHECK(kCfg.valid());
  CHECK(GuardConfig{}.valid());
  CHECK(!(GuardConfig{60000, 80000, 20, 30000}.valid()));
  CHECK(!(GuardConfig{60000, 600000, 0, 30000}.valid()));
  CHECK(!(GuardConfig{0, 600000, 20, 30000}.valid()));
  CHECK((GuardConfig{60000, 90000, 20, 30000}.valid()));
  CHECK(!(GuardConfig{4294967295U, 600000, 20, 30000}.valid()));  // the sum would wrap to 29999
}

}  // namespace

int main() {
  test_healthy_update_is_kept();
  test_late_home_assistant_waits_for_hold();
  test_flapping_connection_restarts_hold();
  test_no_radar_rolls_back();
  test_nothing_works_rolls_back();
  test_ordinary_boots_confirm_after_uptime_only();
  test_config_validation();
  std::puts("update guard tests passed");
  return 0;
}
