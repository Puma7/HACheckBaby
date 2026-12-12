#!/usr/bin/env bash
# Export bench prototypes and check individual meshes only. Never attach these parts to a cot.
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

echo "Bench prototypes only. No cot use. Mesh checks do not establish assembly or load safety."
python3 "$SCRIPT_DIR/check_geometry.py"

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

  # Verify binary/ASCII STL topology (watertight, orientable 2-manifold) and bounding box via Python
  python3 - "$stl" "$name" << 'PY'
from collections import Counter
import struct, sys

path, name = sys.argv[1], sys.argv[2]
with open(path, "rb") as fh:
    data = fh.read()
faces = []
if data[:5] == b"solid" and b"facet normal" in data[:1024]:
    verts = []
    for line in data.decode("ascii", errors="ignore").splitlines():
        s = line.strip()
        if s.startswith("vertex "):
            _, x, y, z = s.split()
            verts.append((round(float(x), 5), round(float(y), 5), round(float(z), 5)))
            if len(verts) == 3:
                faces.append(tuple(verts))
                verts = []
    assert not verts, f"{name}: truncated ASCII STL facet"
else:
    assert len(data) >= 84, f"{name}: truncated binary STL header"
    tris = struct.unpack("<I", data[80:84])[0]
    assert len(data) >= 84 + tris * 50, f"{name}: truncated binary STL"
    off = 84
    for _ in range(tris):
        f = struct.unpack("<12f", data[off:off+48])
        faces.append((
            (round(f[3], 5), round(f[4], 5), round(f[5], 5)),
            (round(f[6], 5), round(f[7], 5), round(f[8], 5)),
            (round(f[9], 5), round(f[10], 5), round(f[11], 5)),
        ))
        off += 50

assert len(faces) >= 100, f"{name}: unexpectedly low triangle count ({len(faces)})"

xs, ys, zs = [], [], []
directed_edges = Counter()
undirected_edges = Counter()
seen_faces = set()
for a, b, c in faces:
    for v in (a, b, c):
        xs.append(v[0]); ys.append(v[1]); zs.append(v[2])
    # Reject degenerate (zero-area or collapsed-vertex) and duplicate triangles
    assert a != b and b != c and c != a, f"{name}: degenerate face with repeated vertex {(a, b, c)}"
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    cx, cy, cz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    assert (cx * cx + cy * cy + cz * cz) > 1e-14, f"{name}: zero-area degenerate triangle {(a, b, c)}"
    canon_face = tuple(sorted((a, b, c)))
    assert canon_face not in seen_faces, f"{name}: duplicate triangle face"
    seen_faces.add(canon_face)
    for u, v in ((a, b), (b, c), (c, a)):
        directed_edges[(u, v)] += 1
        undirected_edges[(u, v) if u < v else (v, u)] += 1

bad_undirected = sum(1 for cnt in undirected_edges.values() if cnt != 2)
assert bad_undirected == 0, f"{name}: non-manifold or open mesh ({bad_undirected} edges with count != 2)"
bad_directed = sum(1 for (u, v), cnt in directed_edges.items() if cnt != 1 or directed_edges.get((v, u), 0) != 1)
assert bad_directed == 0, f"{name}: inconsistent face winding ({bad_directed} unpaired directed half-edges)"

dx, dy, dz = max(xs)-min(xs), max(ys)-min(ys), max(zs)-min(zs)
assert min(zs) >= -0.05, f"{name}: geometry dips below build plate Z=0 (min_z={min(zs):.2f})"
assert dx <= 180 and dy <= 180 and dz <= 180, f"{name}: exceeds small-bed print envelope ({dx:.1f}x{dy:.1f}x{dz:.1f})"
print(f"  OK {name}: {len(faces)} triangles (watertight 2-manifold), bbox={dx:.1f} x {dy:.1f} x {dz:.1f} mm, min_z={min(zs):.2f} mm")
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

# Large combined layouts must be exported as separate parts. Exercise both limits.
for part in inner_jaw outer_body; do
  build_one "01_max_$part" "01_crib_corner_clamp.scad" -D "part=\"$part\"" \
    -D post_x_mm=55 -D post_y_mm=55 -D pad_mm=3 -D wall_mm=8 -D rod_diameter_mm=26 \
    -D rod_clearance_mm=0.8 -D clamp_height_mm=60 -D socket_height_mm=70
  build_one "01_min_$part" "01_crib_corner_clamp.scad" -D "part=\"$part\"" \
    -D post_x_mm=18 -D post_y_mm=18 -D pad_mm=0 -D wall_mm=5 -D rod_diameter_mm=14 \
    -D rod_clearance_mm=0.2 -D clamp_height_mm=36 -D socket_height_mm=40
done
build_one "02_wall_single" "02_wall_corner_bracket.scad" -D 'enable_camera_arm=false'
build_one "03_rod_single" "03_rod_top_head.scad" -D 'enable_camera_arm=false'
echo "Individual prototype meshes checked. Assembly, load, RF and cable tests remain open."
