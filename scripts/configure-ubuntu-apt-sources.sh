#!/usr/bin/env bash
set -euo pipefail

sed -E -i \
  -e 's|https?://archive[.]ubuntu[.]com/ubuntu/|https://mirror.math.princeton.edu/pub/ubuntu/|g' \
  -e 's|http://security[.]ubuntu[.]com/ubuntu/|https://security.ubuntu.com/ubuntu/|g' \
  -e 's|http://ports[.]ubuntu[.]com/ubuntu-ports/|https://ports.ubuntu.com/ubuntu-ports/|g' \
  "${1:-/etc/apt/sources.list.d/ubuntu.sources}"
