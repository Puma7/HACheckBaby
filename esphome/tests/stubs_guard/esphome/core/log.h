#pragma once

#include <cstdio>
#include <string>

// Keeps what dump_config() writes, so that a test can read it.
inline std::string test_config_log;

#define ESP_LOGCONFIG(tag, ...) \
  do { \
    (void) (tag); \
    char line[256]; \
    std::snprintf(line, sizeof(line), __VA_ARGS__); \
    test_config_log += line; \
  } while (false)
#define LOG_BINARY_SENSOR(...) ((void) 0)
#define LOG_SENSOR(...) ((void) 0)
#define LOG_TEXT_SENSOR(...) ((void) 0)
#define ESP_LOGI(tag, ...) ((void) (tag))
#define ESP_LOGE(tag, ...) ((void) (tag))
