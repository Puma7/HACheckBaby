## Summary

<!-- Briefly describe what changed and why (in English). -->

## Safety & Quality Checklist

- [ ] Deterministic alerts are never suppressed or downgraded by AI; missing/unusable sources are never reported as "all fine".
- [ ] Non-medical wording preserved ("breathing-movement hint", never "breathing monitoring" or "SIDS protection").
- [ ] Privacy mode respected; no footage, photos, or audio of real children (and no proprietary `.bin` firmware files) committed.
- [ ] Bilingual docs updated together (`EN` first, `DE` translation in sync) and translations regenerated via `scripts/gen_strings.py` if strings changed.
- [ ] Local checks passed (`pytest`, `mypy`, `pyright`, and if applicable C++/Rust DSP tests, `hardware/3d-prints/build_stls.sh --check`, or `lab/check_lab.py`).
