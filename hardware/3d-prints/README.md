# CheckBaby 3D-Printable Corner & Wall Mounting Kit (`hardware/3d-prints/`)

[Deutsche Fassung](README.de.md)

> **Not a medical device & child-safety notice.** This hardware kit mounts a breathing-movement hint radar (Seeed Studio MR60BHA2) and an optional nursery camera. Always follow safe-sleep guidelines (EN 716 / ASTM F1169 / CPSC): **never place loose cables, detachable small parts, or lithium-ion powerbanks inside or above the crib**, and switch from a crib-rail clamp to a rigid wall mount before a baby can grab or pull to stand (~5 months).

![CheckBaby 3D-Printable Corner & Wall Mounting Kit](../../docs/assets/hardware/3d-mount-kit-showcase.png)

This folder provides a **100% open-source, fully parametric OpenSCAD mounting system** so parents worldwide can print and assemble a rigid, RF-clean corner mount for any crib or co-sleeper (*Beistellbett*) on any small 3D printer (≥ 180 × 180 mm bed, **zero supports**).

---

## Why This Modular Architecture?

1. **Zero 60 GHz mount wobble:** At 60 GHz, **1 mm of bracket vibration equals ~144° of fake breathing phase**. Printing a tall 60 cm arm in plastic wobbles and snaps along layer lines. Instead, our crib-corner clamp holds a cheap, globally available **rigid round rod** (**20 mm** EU wooden dowel/aluminum tube, **16 mm** tube, or **19.05 mm = 3/4"** US dowel — ~€2 at any hardware store), while our **wall-corner bracket** bolts straight into the wall above the crib.
2. **Matches CheckBaby's rotated 2D crib zone (`bed_yaw_deg`):** Both mounts position the MR60BHA2 **50–80 cm above the mattress**, tilted **35–45° downward** and turned **30–35° diagonally into the crib** — matching CheckBaby's live **`Bed Zone Yaw`** control so parents sleeping next to a co-sleeper stay cleanly outside the crib zone.
3. **RF-clean 60 GHz aperture:** The MR60BHA2 cradle leaves the front of the 2T2R 60 GHz antenna **100% open** (no dielectric loss, beam distortion, or infill-grid phase shift) while bolting the module rigidly inside a 2-piece M3 clamshell that can never drop downward into the crib.
4. **Universal camera adapter:** The exact same M5 knuckle joint carries an optional elevated camera head cleanly **above** the radar (64–76 mm vertical clearance — never enters the 60 GHz beam!) that fits **Ubiquiti UniFi G3 / G4 / G6 Instant**, **TP-Link Tapo C110 / C120**, **Reolink E1 / E1 Pro**, and any **1/4"-20 tripod camera**.

---

## Choose Your Anchor Option (Safety First!)

| Setup | Parts to Print | Age Range & Safety |
|---|---|---|
| **Option A: Wall-Corner Bracket *(Safest — Recommended)*** | `02_wall_corner_bracket.scad` + `04_mr60bha2_radar_cradle.scad` (+ optional `05_universal_camera_mount.scad`) | **All ages (0–24+ months).** Screwed into the wall 60–80 cm above the crib corner — completely out of baby's reach even when standing. |
| **Option B: No-Drill Crib-Corner Post Clamp + Round Rod** | `01_crib_corner_clamp.scad` + `03_rod_top_head.scad` + `04_mr60bha2_radar_cradle.scad` + 4–6× `06_cable_clip.scad` (+ optional `05_universal_camera_mount.scad`) | **Newborns only (~0–5 months, before grabbing/pulling).** Clamps around the outside of a wooden crib corner post with captive outer M5 bolts; switch to Option A before the baby can reach the post! |

---

## Parts & Print Settings

All `.scad` files share tolerances and M5 GoPro-style knuckle joints from [`lib_joints.scad`](lib_joints.scad) and print flat on `Z = 0` with **zero supports**:

| File | Function | Key Customizer Parameters | Bounding Box (default) |
|---|---|---|---|
| [`01_crib_corner_clamp.scad`](01_crib_corner_clamp.scad) | 2-piece outer wooden corner-post clamp + vertical rod socket + outer cable groove | `post_x_mm` (`32`), `post_y_mm` (`32`), `pad_mm` (`1.5`), `rod_diameter_mm` (`20.0` / `16.0` / `19.05`) | `154 × 82 × 52 mm` |
| [`02_wall_corner_bracket.scad`](02_wall_corner_bracket.scad) | Rigid wall plate with built-in corner yaw + radar & optional upper camera M5 knuckles (76 mm spacing) | `corner_yaw_deg` (`35`), `mirror_right` (`false`/`true`), `enable_camera_arm` (`true`/`false`) | `63 × 134 × 54 mm` |
| [`03_rod_top_head.scad`](03_rod_top_head.scad) | M5 pinch-bolt collar for round rod (continuous 360° yaw lock) + radar & optional upper camera M5 knuckles (64 mm spacing) | `rod_diameter_mm` (`20.0`), `enable_camera_arm` (`true`/`false`) | `30 × 73 × 94 mm` |
| [`04_mr60bha2_radar_cradle.scad`](04_mr60bha2_radar_cradle.scad) | 2-piece M3-bolted RF-open cradle + rear 2-prong M5 knuckle + bottom USB-C cutout + zip-tie strain relief | `fit_mode`: `"bare_pcb"` (`30 × 48 mm` kit) or `"seeed_case"` (`35 × 54 × 22 mm` Printables #1326287 / MakerWorld #913668) | `118 × 55 × 26 mm` |
| [`05_universal_camera_mount.scad`](05_universal_camera_mount.scad) | Universal `58 × 58 mm` plate with central `1/4"-20` hole + perpendicular M3 slots (16–44 mm spacing) + rear USB-C notch | `plate_w` (`58`), `plate_h` (`58`) | `58 × 58 × 28 mm` |
| [`06_cable_clip.scad`](06_cable_clip.scad) | Snap-on external USB cable keeper clip for the vertical rod (print 4–6×) | `rod_diameter_mm` (`20.0`), `cable_channel_d` (`6.2`) | `26 × 36 × 14 mm` |

### Print Settings & 60 GHz RF Filament Rules

- **Material:** Plain non-metallic **PETG** (recommended for clamp/clip elasticity and warm-room stability) or **PLA**.
- **NEVER use for `04_mr60bha2_radar_cradle.scad`:** Carbon-fiber (CF), metal-filled, metallic/silk-glitter, glow-in-the-dark (metal-oxide), or conductive black filaments — they reflect or attenuate 60 GHz waves.
- **Radome note:** Our cradle keeps the front 100% open for zero loss. If you design a front dust cover later, use plain non-metallic PLA/PETG at **1.5 mm thickness** ($\approx \lambda_d / 2$ at 60 GHz for $\varepsilon_r \approx 2.8$) with **100% solid infill** (never honeycomb/gyroid infill across the antenna face).
- **Slicer settings:** `0.2 mm` layer height, `4` wall perimeters, `5` top/bottom layers, `25–30%` gyroid infill, **supports OFF**.

---

## Worldwide Hardware Bill of Materials (BOM)

All fasteners are standard metric hardware available globally:

- **For Option A (Wall Mount):**
  - 2–3× `4.0–4.5 mm` countersunk wall screws + wall anchors suitable for your wall type
  - 1× `M5 × 25 mm` bolt + `M5` **nyloc** locknut per head (radar = 1, radar + camera = 2)
  - 4× `M3 × 25 mm` bolts + 4× `M3` nyloc nuts (bare PCB cradle; use `M3 × 30 mm` for `seeed_case`)
- **Additional for Option B (Crib-Corner Rod Setup):**
  - 1× rigid round rod (`20 mm` EU wooden dowel/aluminum tube, `16 mm` tube, or `3/4"` = `19.05 mm` US dowel), cut to ~65–85 cm
  - 4× `M5 × 30 mm` bolts + 4× `M5` nyloc nuts (crib clamp outer ears) + 1× `M5 × 20 mm` bolt + `M5` nut (rod set screw)
  - 1× `M5 × 25 mm` bolt + `M5` nyloc nut (rod-top pinch collar)
  - Adhesive EVA foam or silicone anti-slip tape (`1.5 mm` thick) lining the wooden crib post faces
- **For Camera Adapter (`05_universal_camera_mount.scad`):**
  - 2× `M3 × 10 mm` bolts + 2× `M3` nyloc nuts (to bolt OEM camera wall plate onto the slots), **OR** 1× `1/4"-20 × 1/2"` tripod bolt
- **Cable Management:** small zip ties (for rear strain-relief slots) + adhesive wall cable trunking so zero cables ever hang within 1 m of the crib bars.

---

## Power Supply: USB Wall Adapter vs. Powerbank

The Seeed Studio MR60BHA2 kit (XIAO ESP32-C6 + 60 GHz radar) draws **~0.8 W active** (`~160 mA` at `5 V`, with short Wi-Fi/radar peaks up to ~300–500 mA).

| Supply Option | Pros | Watch-Outs & Safety Rules |
|---|---|---|
| **Certified 5 V / ≥ 1 A low-ripple USB-C wall adapter *(Recommended for nursery)*** | 24/7 maintenance-free; no unexpected 3 a.m. battery drain; low ripple (`≤ 50 mV` per ADT6101P spec) keeps 60 GHz phase SNR clean | Use a quality UL/CE-certified branded adapter (cheap no-name chargers with high switching noise degrade radar SNR). Route the 2–3 m USB-C cable strictly behind furniture, ≥ 1 m out of reach. |
| **USB Powerbank *(Portable / travel / no wall outlet nearby)*** | Ultra-clean DC (near-zero switching ripple); zero wall cord | **Runtime (radar only):** `10,000 mAh` (~37 Wh) ≈ **35–38 h (~3 nights)**; `20,000 mAh` (~74 Wh) ≈ **70–75 h (~6 nights)**. Adding a 3–5 W Wi-Fi camera cuts runtime to ~6–14 h. **Auto-shutoff test:** ~160 mA keeps most powerbanks awake, but test yours for 24 h first (some require "low-current mode"). **Watchdog:** if the battery hits 0% overnight, CheckBaby triggers a `vital_sensor` fault alert — recharge on a fixed schedule! **Placement:** keep lithium-ion powerbanks **outside** the crib on a shelf/floor, never over the mattress. |

---

## Compatible Cameras & Mounting Guide

Our universal camera head ([`05_universal_camera_mount.scad`](05_universal_camera_mount.scad)) works with almost any compact Wi-Fi/Ethernet camera that feeds Frigate over local RTSP:

| Camera | Approx. Price | Resolution / Night Vision / Audio | How It Mounts to `05_universal_camera_mount` | Local RTSP / Frigate Note |
|---|---|---|---|---|
| **Ubiquiti UniFi G3 Instant** *(discontinued classic)* | formerly ~€29 | 1080p, IR, 2-way audio, 78 g | Central `1/4"-20` tripod hole **or** OEM wall plate on M3 slots | Requires a **UniFi Protect Console** (UDM / Cloud Gateway Max / UNVR / Cloud Key) to enable RTSP(S). |
| **Ubiquiti UniFi G4 Instant** (`UVC-G4-INS`) | ~€99–115 | 2K, 6 m IR, 2-way audio, 125 g (`81.6×50×47.2 mm`), USB-C | Bolt included 2-screw OEM wall plate onto M3 slots (2× M3×10 + nyloc nuts), then click camera in | Requires **UniFi Protect Console** for RTSP(S). Great build quality if you already run UniFi! |
| **Ubiquiti UniFi G6 Instant** (`UVC-G6-INS`) | ~€179+ | 4K, IR, 2-way audio, USB-C | Same 2-screw OEM wall plate bolted onto M3 slots | Requires **UniFi Protect Console** for RTSP(S). |
| **TP-Link Tapo C110 / C120** *(best budget standalone)* | ~€25–35 | 2K, local RTSP + ONVIF, 2-way audio; **C120 has invisible 940 nm IR** (no red LED glow!) | Bolt included metal/plastic mounting plate onto M3 slots | **No console or cloud subscription needed** — enable local Camera Account in Tapo app, then block internet access in router. |
| **Reolink E1 / E1 Pro (E330)** *(best wired+Wi-Fi standalone)* | ~€35–55 | 3K 5MP (E1 Pro), 850 nm IR, 2-way audio, Wi-Fi + **RJ45 Ethernet** | Bolt included twist-lock mounting plate onto M3 slots | **No console or cloud needed** — enable RTSP (554) & ONVIF (8000) in the free Reolink desktop client. |

---

## Exporting STLs Locally (OpenSCAD)

1. **GUI (easiest for custom crib dimensions):** Open any `.scad` file in [OpenSCAD](https://openscad.org/) → open the **Customizer** panel (`Window → Customizer`) → adjust `post_x_mm`, `post_y_mm`, `rod_diameter_mm`, `corner_yaw_deg`, or `fit_mode` → press **F6 (Render)** → **Export as STL**.
2. **CLI batch export & geometry verification:**

```bash
# Export all 8 default STL files into hardware/3d-prints/dist/
./hardware/3d-prints/build_stls.sh

# Verify 0 warnings, watertight 2-manifold geometry, and small-bed fit without writing dist/
./hardware/3d-prints/build_stls.sh --check
```
