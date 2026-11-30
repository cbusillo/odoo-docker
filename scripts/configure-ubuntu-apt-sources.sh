#!/usr/bin/env bash
set -euo pipefail

snapshot_url="${1-}"
sources_file="${2:-/etc/apt/sources.list.d/ubuntu.sources}"

sources="$(awk -v snapshot_url="${snapshot_url}" '
  BEGIN { RS = ""; ORS = "\n\n" }
  {
    gsub(/http:\/\/archive[.]ubuntu[.]com\/ubuntu\//, "https://archive.ubuntu.com/ubuntu/")
    gsub(/http:\/\/security[.]ubuntu[.]com\/ubuntu\//, "https://security.ubuntu.com/ubuntu/")
    gsub(/http:\/\/ports[.]ubuntu[.]com\/ubuntu-ports\//, "https://ports.ubuntu.com/ubuntu-ports/")
    if (snapshot_url == "" || $0 !~ /(^|\n)Suites:/) {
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
    if (!sub(/https:\/\/((archive|security)[.]ubuntu[.]com\/ubuntu\/|ports[.]ubuntu[.]com\/ubuntu-ports\/)/, snapshot_url)) exit 1
    has_snapshot = 1
    print
  }
  END { if (snapshot_url != "" && !(has_release && has_snapshot)) exit 1 }
' "${sources_file}")"
printf '%s\n' "${sources}" > "${sources_file}"
