# Contributing to CheckBaby

[Deutsche Fassung](CONTRIBUTING.de.md)

Thank you for helping make CheckBaby safer, simpler, and more reliable for parents everywhere!

## Repository Language Policy (English First, German Second)

- **Primary language:** English is the primary language of the repository (issues, pull requests, commit messages, code, comments, `README.md`, and `docs/en/`).
- **German translations:** User-facing documentation and UI strings are maintained in parallel in German (`README.de.md`, `docs/de/`, and `DE` tables in `scripts/gen_strings.py`). Please update both languages together whenever changing user-facing text.

## Safety Rules That Must Always Hold

Before modifying alert, sensor, AI, or radar behavior, read [`AGENTS.md`](AGENTS.md) and [`docs/development/audit-and-roadmap.md`](docs/development/audit-and-roadmap.md):

1. **AI never suppresses deterministic alerts:** An AI assessment may add context or raise an alert; it must never clear or downgrade a warning or critical alert from a deterministic source.
2. **Fail closed on missing data:** A missing, stale, or unusable source is never reported as "all fine" or "asleep".
3. **Critical alerts ignore cooldowns.**
4. **Strict privacy mode:** When privacy mode is on, no camera image is sent to any AI task, not even on manual request.
5. **Non-medical wording:** CheckBaby is **not a medical device**. Always say **"breathing-movement hint"** (German: *Atembewegungs-Hinweis*), never "breathing monitoring" or "SIDS protection".
6. **Never commit footage, photos, or audio of real children** (or proprietary vendor `.bin` radar firmware files).

## Running Checks Locally

```bash
# Python integration (strict mypy, pyright, 100% test coverage ratchet)
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
pytest --timeout=30
mypy custom_components/checkbaby/
pyright

# Regenerate translations after editing scripts/gen_strings.py (never edit JSON by hand)
python scripts/gen_strings.py custom_components/checkbaby

# C++17 MR60BHA2 DSP unit tests (with ASan/UBSan)
g++ -std=c++17 -Wall -Wextra -Werror -O2 -fsanitize=address,undefined \
  -I esphome/components/checkbaby_mr60bha2 esphome/tests/test_mr60bha2_dsp.cpp -o /tmp/test_mr60bha2_dsp && /tmp/test_mr60bha2_dsp

# Rust DSP workspace + C++/Rust conformance
cargo test --manifest-path firmware-rs/Cargo.toml --workspace --locked

# 3D-printable OpenSCAD mounts (requires OpenSCAD)
./hardware/3d-prints/build_stls.sh --check

# Real Home Assistant acceptance lab (~9 min, requires Python 3.14 & Mosquitto)
.venv-lab/bin/python lab/check_lab.py
```
