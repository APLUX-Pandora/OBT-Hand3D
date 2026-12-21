#!/bin/bash
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
cc -O2 -Wall -Wextra "$DIR/read_results.c" \
  $(pkg-config --cflags --libs gstreamer-1.0) \
  -o "$DIR/read_results"
echo "Built $DIR/read_results"
