#!/usr/bin/env bash
# Optional helper around a standard out-of-tree Zephyr build.
#
# Preferred, from a Zephyr 4.5 west workspace that includes this
# application (and the tflite-micro module; see docs/flashing.md):
#
#   cd edgeproof-bounds
#   west build -b nucleo_h723zg .
#   west flash
#
# This script prefers `west` when a workspace is already configured.
# If west is not available for this tree, it falls back to CMake
# against ZEPHYR_BASE. Box-local paths are used only as last-resort
# fallbacks when those directories exist and the user has not set the
# corresponding variables.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# Last-resort fallbacks for this machine only, if the user has not set them.
if [[ -z "${ZEPHYR_BASE:-}" && -d /workspace/zephyr ]]; then
  export ZEPHYR_BASE=/workspace/zephyr
fi
if [[ -z "${ZEPHYR_SDK_INSTALL_DIR:-}" && -d /workspace/zephyr-sdk ]]; then
  export ZEPHYR_SDK_INSTALL_DIR=/workspace/zephyr-sdk
fi
# The SDK hosttools dtc on some machines has a non-relocated dynamic linker.
if [[ -z "${DTC:-}" && -x /usr/bin/dtc ]]; then
  export DTC=/usr/bin/dtc
fi

OUT="${BUILD_DIR:-${ROOT}/build}"
if [[ "${CLEAN:-}" == "1" ]]; then
  rm -rf "${OUT}"
fi
mkdir -p "${OUT}"

# Extra CMake arguments (DTC, Python) if set.
CMAKE_EXTRA=()
if [[ -n "${DTC:-}" ]]; then
  CMAKE_EXTRA+=(-DDTC="${DTC}")
fi
if [[ -n "${Python3_EXECUTABLE:-}" ]]; then
  CMAKE_EXTRA+=(-DPython3_EXECUTABLE="${Python3_EXECUTABLE}" -DPython_EXECUTABLE="${Python3_EXECUTABLE}")
elif [[ -n "${PY_Z:-}" ]]; then
  CMAKE_EXTRA+=(-DPython3_EXECUTABLE="${PY_Z}" -DPython_EXECUTABLE="${PY_Z}")
elif [[ -x /workspace/zvenv/bin/python ]]; then
  CMAKE_EXTRA+=(-DPython3_EXECUTABLE=/workspace/zvenv/bin/python -DPython_EXECUTABLE=/workspace/zvenv/bin/python)
fi

west_ok=0
if command -v west >/dev/null 2>&1; then
  if WEST_TOP="$(west topdir 2>/dev/null)"; then
    # Only use west when this application sits inside the workspace it found.
    case "${ROOT}" in
      "${WEST_TOP}"|"${WEST_TOP}"/*) west_ok=1 ;;
    esac
  fi
fi

if [[ "${west_ok}" == "1" && -z "${FORCE_CMAKE:-}" ]]; then
  echo "west workspace: $(west topdir)"
  echo "ZEPHYR_BASE=${ZEPHYR_BASE:-$(west config --local zephyr.base 2>/dev/null || true)}"
  west build -b nucleo_h723zg "${ROOT}" -d "${OUT}" -- "${CMAKE_EXTRA[@]+"${CMAKE_EXTRA[@]}"}"
else
  if [[ -z "${ZEPHYR_BASE:-}" ]]; then
    echo "ZEPHYR_BASE is not set and no west workspace contains this app." >&2
    echo "Use:  west build -b nucleo_h723zg .   from a Zephyr 4.5 workspace," >&2
    echo "or export ZEPHYR_BASE and retry." >&2
    exit 1
  fi
  if [[ -z "${ZEPHYR_MODULES:-}" ]]; then
    # Discover a typical west-workspace modules layout, then a box fallback.
    candidates=()
    if [[ -n "${WEST_TOP:-}" ]]; then
      candidates+=("${WEST_TOP}")
    fi
    if [[ -d "${ZEPHYR_BASE}/../modules" ]]; then
      candidates+=("$(cd "${ZEPHYR_BASE}/.." && pwd)")
    fi
    if [[ -d /workspace/modules ]]; then
      candidates+=(/workspace)
    fi
    mods=()
    for ws in "${candidates[@]}"; do
      for rel in modules/hal/stm32 modules/hal/cmsis_6 modules/hal/cmsis \
                 modules/lib/tflite-micro modules/lib/cmsis-nn modules/lib/cmsis-dsp \
                 optional/modules/lib/tflite-micro; do
        if [[ -d "${ws}/${rel}" ]]; then
          mods+=("${ws}/${rel}")
        fi
      done
      if ((${#mods[@]})); then
        break
      fi
    done
    if ((${#mods[@]})); then
      # Deduplicate tflite-micro if both official and fallback paths exist: prefer first found.
      IFS=';'
      export ZEPHYR_MODULES="${mods[*]}"
      unset IFS
    fi
  fi
  echo "ZEPHYR_BASE=${ZEPHYR_BASE}"
  echo "ZEPHYR_MODULES=${ZEPHYR_MODULES:-}"
  CMAKE_BIN="${CMAKE:-cmake}"
  cmake_args=(
    -GNinja
    -B "${OUT}"
    -S "${ROOT}"
    -DBOARD=nucleo_h723zg
    -DZEPHYR_BASE="${ZEPHYR_BASE}"
  )
  if [[ -n "${ZEPHYR_SDK_INSTALL_DIR:-}" ]]; then
    cmake_args+=(-DZEPHYR_SDK_INSTALL_DIR="${ZEPHYR_SDK_INSTALL_DIR}")
  fi
  if [[ -n "${ZEPHYR_MODULES:-}" ]]; then
    cmake_args+=(-DZEPHYR_MODULES="${ZEPHYR_MODULES}")
  fi
  cmake_args+=("${CMAKE_EXTRA[@]+"${CMAKE_EXTRA[@]}"}")
  "${CMAKE_BIN}" "${cmake_args[@]}"
  "${CMAKE_BIN}" --build "${OUT}"
fi

echo
echo "image: ${OUT}/zephyr/zephyr.bin"
if [[ -f "${OUT}/zephyr/zephyr.stat" ]]; then
  echo "----- zephyr.stat -----"
  cat "${OUT}/zephyr/zephyr.stat"
fi
ls -l "${OUT}/zephyr/zephyr."{elf,bin,hex,stat} 2>/dev/null || true
