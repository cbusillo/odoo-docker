#!/usr/bin/env bash
set -euo pipefail

# The measured fast mirror first, then Ubuntu's own archive for when it is down.
mirrors=(https://mirror.math.princeton.edu/pub/ubuntu/ https://archive.ubuntu.com/ubuntu/)

if [ "${1:-}" = --choose ]; then
  for mirror in "${mirrors[@]}"; do
    if curl -fsS --max-time 20 --retry 2 -o /dev/null "${mirror}dists/noble/InRelease"; then
      break
    fi
  done
  echo "${mirror}"
  exit 0
fi

sed -E -i \
  -e "s|https?://archive[.]ubuntu[.]com/ubuntu/|${UBUNTU_MIRROR:-${mirrors[0]}}|g" \
  -e 's|http://security[.]ubuntu[.]com/ubuntu/|https://security.ubuntu.com/ubuntu/|g' \
  -e 's|http://ports[.]ubuntu[.]com/ubuntu-ports/|https://ports.ubuntu.com/ubuntu-ports/|g' \
  "${1:-/etc/apt/sources.list.d/ubuntu.sources}"
