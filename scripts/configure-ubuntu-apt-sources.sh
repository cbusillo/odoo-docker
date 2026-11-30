#!/usr/bin/env bash
set -euo pipefail

snapshot_date="${1-}"
sources_file="${2:-/etc/apt/sources.list.d/ubuntu.sources}"
mirror_list=""
if [ -n "${snapshot_date}" ]; then
  if [[ ! "${snapshot_date}" =~ ^[0-9]{8}T[0-9]{6}Z$ ]]; then
    echo "Expected an Ubuntu Snapshot UTC timestamp" >&2
    exit 1
  fi
  mirror_list="${3:-/etc/apt}/odoo-ubuntu-${snapshot_date}.mirrors"
fi

sources="$(awk -v mirror_list="${mirror_list}" '
  BEGIN { RS = ""; ORS = "\n\n" }
  {
    gsub(/http:\/\/archive[.]ubuntu[.]com\/ubuntu\//, "https://archive.ubuntu.com/ubuntu/")
    gsub(/http:\/\/security[.]ubuntu[.]com\/ubuntu\//, "https://security.ubuntu.com/ubuntu/")
    gsub(/http:\/\/ports[.]ubuntu[.]com\/ubuntu-ports\//, "https://ports.ubuntu.com/ubuntu-ports/")
    if (mirror_list == "" || $0 !~ /(^|\n)Suites:/) {
      print
      next
    }
    if ($0 ~ /(^|\n)Suites: noble([ \t]|\n|$)/) {
      release = $0
      sub(/Suites: noble[^\n]*/, "Suites: noble", release)
      print release
      has_release = 1
      if (!sub(/Suites: noble[ \t]+/, "Suites: ")) next
    }
    if (!sub(/URIs: https:\/\/((archive|security)[.]ubuntu[.]com\/ubuntu\/|ports[.]ubuntu[.]com\/ubuntu-ports\/)/,
             "URIs: mirror+file:" mirror_list)) exit 1
    has_snapshot = 1
    print
  }
  END { if (mirror_list != "" && !(has_release && has_snapshot)) exit 1 }
' "${sources_file}")"
if [ -n "${mirror_list}" ]; then
  if grep -q '^URIs: .*ports[.]ubuntu[.]com/ubuntu-ports/' "${sources_file}"; then
    printf '%s\tpriority:1 type:deb\n' 'https://ports.ubuntu.com/ubuntu-ports/' > "${mirror_list}"
  else
    printf '%s\tpriority:1 type:deb\n%s\tpriority:2 type:deb\n' \
      'https://archive.ubuntu.com/ubuntu/' 'https://security.ubuntu.com/ubuntu/' > "${mirror_list}"
  fi
  printf 'https://snapshot.ubuntu.com/ubuntu/%s/\n' "${snapshot_date}" >> "${mirror_list}"
fi
printf '%s\n' "${sources}" > "${sources_file}"
