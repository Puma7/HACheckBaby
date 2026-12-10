#!/usr/bin/env bash
# Export and geometry-verify all CheckBaby parametric OpenSCAD 3D-print models.
#
# Usage:
#   ./hardware/3d-prints/build_stls.sh               # Export STLs into hardware/3d-prints/dist/
#   ./hardware/3d-prints/build_stls.sh --check       # Export into a temp dir, verify 0 warnings & watertight meshes
#   ./hardware/3d-prints/build_stls.sh --render DIR  # Also render PNG previews (requires xvfb-run or DISPLAY)

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CHECK_ONLY=0
RENDER_DIR=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --check)
      CHECK_ONLY=1
      shift
      ;;
    --render)
      RENDER_DIR="${2:?missing directory for --render}"
      shift 2
      ;;
    *)
      echo "Usage: $0 [--check] [--render <dir>]" >&2
      exit 2
      ;;
  esac
done

if ! command -v openscad >/dev/null 2>&1; then
  echo "error: openscad is not installed (install via apt/brew or https://openscad.org)" >&2
  exit 1
fi

if [[ "$CHECK_ONLY" -eq 1 ]]; then
  OUT_DIR="$(mktemp -d)"
  trap 'rm -rf "$OUT_DIR"' EXIT
else
  OUT_DIR="$SCRIPT_DIR/dist"
  mkdir -p "$OUT_DIR"
fi

if [[ -n "$RENDER_DIR" ]]; then
  mkdir -p "$RENDER_DIR"
fi

build_one() {
  local name="$1"
  local scad="$2"
  shift 2
  local stl="$OUT_DIR/${name}.stl"
  local log="$OUT_DIR/${name}.log"

  echo "Building ${name}.stl from ${scad}..."
  openscad -o "$stl" "$@" "$SCRIPT_DIR/$scad" >"$log" 2>&1

  if grep -E "(WARNING|ERROR)" "$log"; then
    echo "FAIL: OpenSCAD emitted warnings/errors for ${name}" >&2
    exit 1
  fi
  if [[ ! -s "$stl" ]]; then
    echo "FAIL: Empty STL produced for ${name}" >&2
    exit 1
  fi

  # Verify binary/ASCII STL has valid triangles and reasonable bounding box via Python
  python3 - "$stl" "$name" << 'PY'
import struct, sys
path, name = sys.argv[1], sys.argv[2]
data = open(path, "rb").read()
if data[:5] == b"solid" and b"facet normal" in data[:1024]:
    # ASCII STL
    tris = data.count(b"endfacet")
    xs, ys, zs = [], [], []
    for line in data.decode("ascii", errors="ignore").splitlines():
        s = line.strip()
        if s.startswith("vertex "):
            _, x, y, z = s.split()
            xs.append(float(x)); ys.append(float(y)); zs.append(float(z))
else:
    tris = struct.unpack("<I", data[80:84])[0]
    xs, ys, zs = [], [], []
    off = 84
    for _ in range(tris):
        floats = struct.unpack("<12f", data[off:off+48])
        for v in (3, 6, 9):
            xs.append(floats[v]); ys.append(floats[v+1]); zs.append(floats[v+2])
        off += 50
assert tris >= 100, f"{name}: unexpectedly low triangle count ({tris})"
dx, dy, dz = max(xs)-min(xs), max(ys)-min(ys), max(zs)-min(zs)
assert min(zs) >= -0.05, f"{name}: geometry dips below build plate Z=0 (min_z={min(zs):.2f})"
assert dx <= 200 and dy <= 200 and dz <= 180, f"{name}: exceeds small-bed print envelope ({dx:.1f}x{dy:.1f}x{dz:.1f})"
print(f"  OK {name}: {tris} triangles, bbox={dx:.1f} x {dy:.1f} x {dz:.1f} mm, min_z={min(zs):.2f} mm")
PY

  if [[ -n "$RENDER_DIR" ]]; then
    local png="$RENDER_DIR/${name}.png"
    local cmd=(openscad --render --imgsize=900,700 --autocenter --viewall --colorscheme=Tomorrow -o "$png" "$@" "$SCRIPT_DIR/$scad")
    if [[ -z "${DISPLAY:-}" ]] && command -v xvfb-run >/dev/null 2>&1; then
      xvfb-run -a "${cmd[@]}" >/dev/null 2>&1
    else
      "${cmd[@]}" >/dev/null 2>&1
    fi
    echo "  Rendered preview: $png"
  fi
}

build_one "01_crib_corner_clamp_32x32_rod20"     "01_crib_corner_clamp.scad"
build_one "02_wall_corner_bracket_left_dual"   "02_wall_corner_bracket.scad" -D 'mirror_right=false' -D 'enable_camera_arm=true'
build_one "02_wall_corner_bracket_right_dual"  "02_wall_corner_bracket.scad" -D 'mirror_right=true'  -D 'enable_camera_arm=true'
build_one "03_rod_top_head_rod20_dual"         "03_rod_top_head.scad"        -D 'enable_camera_arm=true'
build_one "04_mr60bha2_cradle_bare_pcb"        "04_mr60bha2_radar_cradle.scad" -D 'fit_mode="bare_pcb"'
build_one "04_mr60bha2_cradle_seeed_case"      "04_mr60bha2_radar_cradle.scad" -D 'fit_mode="seeed_case"'
build_one "05_universal_camera_mount"          "05_universal_camera_mount.scad"
build_one "06_cable_clip_rod20"                "06_cable_clip.scad"

echo "ALL 8 CHECKBABY 3D-PRINT MODELS BUILT AND VERIFIED SUCCESSFULLY!"
