# Bench prototypes for camera and radar hardware

[Deutsch](README.de.md) · [Hardware guide](../../docs/en/hardware.md)

> **Bench only.** Never use these prints in a nursery, on or above a cot. This includes the post clamp, rod, wall bracket and clips. The former installation diagram, fastener list and placement presets are withdrawn. Earlier exports have known interferences. Retire them.

**Keep devices, adapters, batteries and the entire cable route at least 1 m from every part of the cot and out of reach.** Attach nothing to the cot. Use independent supports that cannot fall into it. If the sensing geometry conflicts with these limits, omit the sensor. [CPSC / JPMA](https://www.cpsc.gov/s3fs-public/5066.pdf) warns of strangulation from monitor cords.

## Scope of the models

| File | Bench use and limits |
|---|---|
| [01](01_crib_corner_clamp.scad) | Test post only. Measure pads, both jaw gaps, screw sweep and nut access. The old 30 mm screw specification is withdrawn. Reject any exposed threaded ends. |
| [02](02_wall_corner_bracket.scad), [03](03_rod_top_head.scad) | Single head by default. Optional dual head uses 86 mm pivot spacing. This only addresses empty plate envelopes. |
| [04](04_mr60bha2_radar_cradle.scad) | Nominal PCB and enclosure pockets. Verify connectors, retention, antenna clearance, vibration and radar response. |
| [05](05_universal_camera_mount.scad) | Measure the particular camera and its fasteners. Stream compatibility says nothing about fit. |
| [06](06_cable_clip.scad) | One cable only. The 6.2 mm pocket cannot contain two round 3.5 mm cables. Do not force a cable through the 3.2 mm throat. |

Use an isolated bench with inert loads. Inspect ends, insertion paths, fastener engagement and both orientations across the full tilt range, including tolerance extremes. Include the actual payload envelopes and cable bend radius. Check for pinch, slipping, strain, vibration, creep, breakage and falling parts before applying power. These physical checks are outstanding. No load or retention rating is available.

## Geometry checks

From the repository root, run `python3 hardware/3d-prints/check_geometry.py` for nominal dimension checks. Run `bash hardware/3d-prints/build_stls.sh --check` with OpenSCAD for mesh checks. Omit `--check` to export into `dist/`. The script limits each selected export to 180 mm per axis, including separate jaws for the smallest and largest presets. Combined layouts may exceed that limit. Export `part="outer_body"` and `part="inner_jaw"` separately. Check slicer margins, supports and actual printable area for every variant. Mesh checks cannot establish mechanical or electrical safety.

## Power and outage behavior

With working audio and the breathing-movement alert off (default), a lost optional radar can cause only an INFO entry (`vital_sensor`) with no push or local alarm. In radar-only mode or with the alert enabled, a detected outage while monitoring is active counts as a monitoring failure. Delivery depends on HA, the configured channels and power. Test a disconnection and recovery on the bench. Keep a separate audio monitor.

A power bank can shut down unexpectedly. Check the actual load, runtime and automatic cutoff independently. Never place a battery above a cot.

## Camera connections

| Model | Local RTSP / ONVIF |
|---|---|
| Reolink E1 / E320 / E321 | Requires Reolink Home Hub or NVR. |
| Reolink E1 Pro / E330 | Standalone support. Check firmware and enable the required stream. |

Check the exact revision for Ethernet and test local video and audio in Frigate. See [Reolink](https://support.reolink.com/articles/900000617826-Which-Reolink-Products-Support-CGI-RTSP-ONVIF/).
