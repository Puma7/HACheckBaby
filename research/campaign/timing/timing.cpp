// Host-only timing experiment. Link the actual ESPHome adapter separately.
#include "checkbaby_mr60bha2.h"
#include "esphome/core/hal.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <sstream>
#include <string>
#include <vector>

using namespace checkbaby_mr60bha2_dsp;
using esphome::sensor::Sensor;

namespace {
using U32 = uint32_t;
constexpr U32 DURATION_MS = 40000;

struct Trial {
  std::string scene;
  U32 hz, publish_ms, cost_us;
  bool all;
};

void require(bool ok, const Trial &trial, U32 t, const char *why) {
  if (ok) return;
  std::fprintf(stderr, "%s %uHz %ums %uus %s at %ums: %s\n", trial.scene.c_str(), trial.hz,
               trial.publish_ms, trial.cost_us, trial.all ? "All" : "A", t, why);
  std::exit(1);
}

struct Probe : esphome::checkbaby_mr60bha2::CheckBabyMR60BHA2Component {
  // Read counters at the observation boundary, even between sensor updates.
  bool pending() const { return sweep_.busy(); }
  U32 discards() const { return uart_discard_events_; }
  U32 deadlines() const { return research_drops_; }
};

struct Rig {
  Probe hub;
  Sensor breath, heart, beat, distance, phase_rate, amplitude, snr, id, lab_a;
  esphome::text_sensor::TextSensor status, source, quality, position, record;
  esphome::binary_sensor::BinarySensor bed, motion;

  explicit Rig(U32 publish_ms) {
    hub.set_publish_interval_ms(publish_ms);
    hub.set_breath_rate_sensor(&breath);
    hub.set_heart_rate_sensor(&heart);
    hub.set_heartbeat_sensor(&beat);
    hub.set_distance_sensor(&distance);
    hub.set_phase_rate_sensor(&phase_rate);
    hub.set_phase_amplitude_sensor(&amplitude);
    hub.set_phase_snr_sensor(&snr);
    hub.set_vital_status_text_sensor(&status);
    hub.set_source_text_sensor(&source);
    hub.set_quality_text_sensor(&quality);
    hub.set_position_source_text_sensor(&position);
    hub.set_in_bed_binary_sensor(&bed);
    hub.set_motion_binary_sensor(&motion);
    hub.set_research_record_text_sensor(&record);
    hub.set_research_id_sensor(&id);
    hub.set_research_a_sensor(&lab_a);
  }

  void service(U32 time_ms, U32 cost_us) {
    esphome::start_pass(time_ms, cost_us);
    hub.loop();
  }
};

bool equal(float x, float y) { return x == y || (std::isnan(x) && std::isnan(y)); }
template<typename T> bool equal(const T &x, const T &y) { return x == y; }

template<typename T> bool same(const esphome::TestEntity<T> &a, const esphome::TestEntity<T> &b) {
  return a.publications == b.publications && a.has_state() == b.has_state() && equal(a.state, b.state);
}

bool live_matches(const Rig &a, const Rig &b) {
  return same(a.beat, b.beat) && same(a.breath, b.breath) && same(a.heart, b.heart) &&
         same(a.bed, b.bed) && same(a.motion, b.motion) && same(a.status, b.status) &&
         same(a.source, b.source) && same(a.quality, b.quality) && same(a.position, b.position) &&
         same(a.distance, b.distance) && same(a.phase_rate, b.phase_rate) &&
         same(a.amplitude, b.amplitude) && same(a.snr, b.snr) && a.hub.discards() == b.hub.discards();
}

void put_f32(uint8_t *p, float value) {
  U32 bits;
  std::memcpy(&bits, &value, sizeof(bits));
  for (int i = 0; i < 4; ++i) p[i] = uint8_t(bits >> (8 * i));
}

template<size_t N> void queue(Probe &hub, uint16_t type, const uint8_t (&d)[N]) {
  const uint8_t header[] = {FRAME_SOF, 0, 1, 0, N, uint8_t(type >> 8), uint8_t(type)};
  for (auto b : header) hub.bytes.push_back(b);
  hub.bytes.push_back(calc_checksum(header, sizeof(header)));
  for (auto b : d) hub.bytes.push_back(b);
  hub.bytes.push_back(calc_checksum(d, N));
}

void sample(Probe &hub, U32 acquired_ms) {
  uint8_t distance[8] = {1}, phase[12]{};
  put_f32(distance + 4, 70);
  put_f32(phase, 0.6f * std::sin(kTwoPi * 0.707f * acquired_ms / 1000));
  queue(hub, FRAME_DISTANCE, distance);
  queue(hub, FRAME_PHASE, phase);
}

// The input generator and service clock are independent. The real parser only
// sees the service timestamp, even if several samples arrived between passes.
struct Schedule {
  U32 step_ms, next_sample_ms, seed = 49;
  U32 last_rx_ms = 0, batches = 0;
  explicit Schedule(U32 hz) : step_ms(1000 / hz), next_sample_ms(step_ms) {}

  U32 next_gap(const std::string &scene, U32 t) {
    if (scene == "sample_only") return step_ms;
    if (scene == "service40") return 40;
    if (scene == "jitter") {
      seed = seed * 1664525U + 1013904223U;
      return 6 + (seed >> 16) % 19;
    }
    if (t == 22400) {
      if (scene == "gap249") return 249;
      if (scene == "gap250") return 250;
      if (scene == "gap500") return 500;
    }
    return 10;
  }

  void feed(Probe &hub, const std::string &scene, U32 t) {
    if (scene == "batch200" && t % 200) return;
    unsigned count = 0;
    for (; next_sample_ms <= t; next_sample_ms += step_ms) {
      if (scene == "silence" && next_sample_ms > 22400 && next_sample_ms < 25000) continue;
      sample(hub, next_sample_ms);
      last_rx_ms = t;
      ++count;
    }
    if (count > 1) ++batches;
    if (t == 22410 && scene == "rx895") hub.bytes.resize(895, 0);
    if (t == 22410 && scene == "rx896") hub.bytes.resize(896, 0);
  }
};

U32 percentile95(std::vector<U32> values) {
  if (values.empty()) return 0;
  std::sort(values.begin(), values.end());
  return values[(values.size() * 95 - 1) / 100];
}

struct Stats {
  U32 passes = 0, periodic = 0, starts = 0, kept = 0, max_gap = 0;
  U32 last_publication = 0, snapshot_rx = 0, last_id = 0, max_age = 0;
  U32 last_periodic = 0, max_periodic_gap = 0, max_kept_ms = 0;
  std::vector<U32> delays;

  void check_record(const Rig &on, const Trial &trial, U32 t, U32 origin) {
    std::istringstream input(on.record.state);
    std::vector<std::string> fields;
    for (std::string value; std::getline(input, value, ',');) fields.push_back(value);
    require(fields.size() == 19 && fields[0] == "v1", trial, t, "malformed record");
    const auto id = std::stoul(fields[1]);
    const auto end = std::llround(std::stod(fields[2]) * 1000);
    require(id > last_id && id == on.beat.state && id == on.id.state, trial, t, "stale or duplicate ID");
    require(end == int64_t(origin) + snapshot_rx, trial, t, "wrong sample endpoint");
    require(on.status.state == "periodic" && on.lab_a.state == on.breath.state &&
            std::fabs(std::stof(fields[10]) - on.breath.state) < 0.001f, trial, t, "wrong live pair");
    const U32 completed_ms = esphome::millis() - origin;
    require(completed_ms - last_publication < trial.publish_ms, trial, t, "late record published");
    last_id = static_cast<U32>(id);
    delays.push_back(completed_ms - last_publication);
    max_age = std::max(max_age, completed_ms - snapshot_rx);
  }
};

void run(const Trial &trial) {
  const auto &s = trial.scene;
  // Wrap inside a long run, after valid windows have appeared.
  U32 origin = 0;
  if (s == "ms_wrap") origin = UINT32_MAX - 23000;
  if (s == "us_wrap") origin = UINT32_MAX / 1000 - 22010;
  Rig off(trial.publish_ms), on(trial.publish_ms);
  on.hub.set_research_mode(trial.all ? "All" : "A");
  Schedule schedule(trial.hz);
  Stats stats;
  for (U32 t = 0; t <= DURATION_MS;) {
    const auto previous_batches = schedule.batches;
    schedule.feed(off.hub, s, t);
    on.hub.bytes = off.hub.bytes;
    const bool retaining = on.record.state != "waiting" && on.id.state != on.beat.state;
    const auto previous_beat = on.beat.publications;
    const auto previous_record = on.record.publications;
    const auto previous_discards = on.hub.discards();
    const auto previous_misses = on.hub.deadlines();
    // Independent of the adapter clock and its discard/reset order.
    const bool due = on.hub.pending() && t - stats.last_publication >= trial.publish_ms;
    off.service(origin + t, trial.cost_us);
    on.service(origin + t, trial.cost_us);
    ++stats.passes;
    require(live_matches(off, on), trial, t, "live path changed");
    require(!off.hub.available() && !on.hub.available(), trial, t, "unprocessed bytes");
    if (retaining) stats.max_kept_ms = std::max(stats.max_kept_ms, t - stats.last_publication);
    if (on.beat.publications != previous_beat) {
      stats.last_publication = t;
      stats.snapshot_rx = schedule.last_rx_ms;
      if (on.status.state == "periodic") {
        stats.max_periodic_gap = std::max(stats.max_periodic_gap, t - stats.last_periodic);
        stats.last_periodic = t;
        ++stats.periodic;
      }
      if (on.hub.pending()) ++stats.starts;
      if (on.record.state != "waiting") ++stats.kept;
    }
    const bool discarded = on.hub.discards() != previous_discards;
    if (discarded) {
      require(on.hub.deadlines() - previous_misses == (due ? 1U : 0U),
              trial, t, "incorrect deadline accounting at UART discard");
    }
    if (discarded || schedule.batches != previous_batches || t - schedule.last_rx_ms > 300) {
      require(!on.hub.pending() && on.record.state == "waiting" && std::isnan(on.id.state) &&
              std::isnan(on.lab_a.state), trial, t, "record survived invalid input");
    }
    if (on.record.state != "waiting") {
      if (on.record.publications != previous_record) stats.check_record(on, trial, t, origin);
      require(on.id.state == on.beat.state || on.hub.pending(), trial, t, "orphan previous ID");
    }
    const auto gap = schedule.next_gap(s, t);
    require(esphome::elapsed_us < gap * 1000U, trial, t, "synthetic service overlaps next pass");
    if (t + gap <= DURATION_MS) stats.max_gap = std::max(stats.max_gap, gap);
    t += gap;
  }

  const U32 finished = U32(stats.delays.size());
  const U32 misses = on.hub.deadlines();
  const U32 pending = on.hub.pending();
  const U32 discards = on.hub.discards();
  const U32 expected_discards = s == "gap250" || s == "gap500" || s == "rx896";
  require(discards == expected_discards, trial, DURATION_MS, "discard boundary changed");
  require(finished + misses + pending <= stats.starts, trial, DURATION_MS, "unpaired work");
  const U32 cancelled = stats.starts - finished - misses - pending;
  if (s == "batch200") {
    require(schedule.batches && !stats.periodic && !stats.starts, trial, DURATION_MS, "burst accepted");
  } else if (s == "steady" && trial.publish_ms == 2000) {
    require(finished >= 10 && !misses && !cancelled, trial, DURATION_MS, "steady run failed");
  }
  if (s == "sample_only" && trial.hz == 10 && trial.all && trial.publish_ms == 500) {
    require(misses && !finished, trial, DURATION_MS, "expected deadline pressure missing");
  }
  if (s == "ms_wrap" && trial.publish_ms == 2000 && !trial.cost_us) {
    require(stats.last_id > 13 && !misses, trial, DURATION_MS, "millis rollover interrupted output");
  }
  stats.max_periodic_gap = std::max(stats.max_periodic_gap, DURATION_MS - stats.last_periodic);
  std::printf("%s,%u,%u,%u,%s,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u\n",
              s.c_str(), trial.hz, trial.publish_ms, trial.cost_us, trial.all ? "All" : "A",
              stats.passes, stats.max_gap, schedule.batches, discards, on.beat.publications,
              stats.periodic, stats.starts, finished, misses, cancelled, pending, stats.kept,
              percentile95(stats.delays), stats.max_age, stats.max_periodic_gap, stats.max_kept_ms);
}
}  // namespace

int main(int argc, char **) {
  const bool quick = argc > 1;
  std::puts("scene,hz,publish_ms,read_us,mode,passes,max_gap_ms,batches,discards,live,periodic,"
            "started,records,missed,cancelled,pending,retained,p95_delay_ms,max_age_ms,"
            "max_periodic_gap_ms,max_retained_ms");
  for (const char *scene : {"steady", "jitter", "service40", "sample_only", "batch200", "gap249",
                            "gap250", "gap500", "rx895", "rx896", "silence", "ms_wrap", "us_wrap"}) {
    for (U32 hz : {10, 25}) {
      for (U32 publish : {500, 2000, 3000}) {
        for (U32 cost : {0, 400}) {
          for (bool all : {false, true}) {
            if (quick && !(all && ((hz == 10 && publish == 500 && cost == 400) ||
                                   (hz == 25 && publish == 2000 && cost == 0)))) continue;
            run({scene, hz, publish, cost, all});
          }
        }
      }
    }
  }
}
