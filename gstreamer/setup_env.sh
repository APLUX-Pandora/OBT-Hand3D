#!/usr/bin/env bash
# Source this file from the Demo root:
#   source gstreamer/setup_env.sh

_PHAND3D_GST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_PHAND3D_ROOT="$(cd "$_PHAND3D_GST_DIR/.." && pwd)"

export GST_PLUGIN_PATH="$_PHAND3D_GST_DIR/plugins${GST_PLUGIN_PATH:+:$GST_PLUGIN_PATH}"

_PHAND3D_LIB_DIRS="$_PHAND3D_ROOT/sdk/lib:$_PHAND3D_ROOT/sdk/lib/qnn248/host"
if [ -x "$_PHAND3D_ROOT/.venv/bin/python" ]; then
    _PHAND3D_RT_DIR="$("$_PHAND3D_ROOT/.venv/bin/python" -c "import pathlib, pandora_runtime; print(pathlib.Path(pandora_runtime.__file__).parent)" 2>/dev/null || true)"
    if [ -n "$_PHAND3D_RT_DIR" ]; then
        _PHAND3D_LIB_DIRS="$_PHAND3D_RT_DIR:$_PHAND3D_LIB_DIRS"
    fi
elif command -v python3 >/dev/null 2>&1; then
    _PHAND3D_RT_DIR="$(python3 -c "import pathlib, pandora_runtime; print(pathlib.Path(pandora_runtime.__file__).parent)" 2>/dev/null || true)"
    if [ -n "$_PHAND3D_RT_DIR" ]; then
        _PHAND3D_LIB_DIRS="$_PHAND3D_RT_DIR:$_PHAND3D_LIB_DIRS"
    fi
fi

export LD_LIBRARY_PATH="$_PHAND3D_LIB_DIRS${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
unset _PHAND3D_GST_DIR _PHAND3D_ROOT _PHAND3D_LIB_DIRS _PHAND3D_RT_DIR
