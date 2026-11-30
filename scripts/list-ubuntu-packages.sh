#!/usr/bin/env bash
set -euo pipefail

dpkg-query -W -f='${db:Status-Status}\t${Package}\t${Architecture}\t${Version}\n' |
  awk -F '\t' '$1 == "installed" {print $2 "\t" $3 "\t" $4}' |
  LC_ALL=C sort
