#!/usr/bin/env bash
set -euo pipefail

image_reference="${1:?Usage: scripts/smoke-runtime.sh <image-reference>}"
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
expected_python_version="$(jq -er --arg series "${2:-}" 'if $series == "" then .[0].python_version else .[] | select(.series == $series) | .python_version end' "${repo_root}/image-variants.json")"

docker run --rm --network none --env EXPECTED_ODOO_SERIES="${2:-}" --env EXPECTED_PYTHON_VERSION="${expected_python_version}" --entrypoint /bin/bash "${image_reference}" -lc '
set -euo pipefail
if [[ "$1" == runtime ]]; then
  for package in build-essential libc6-dev linux-libc-dev; do
    if [[ "$(dpkg-query -W -f="\${db:Status-Status}" "${package}" 2>/dev/null)" == installed ]]; then
      echo "Unexpected runtime package: ${package}" >&2
      exit 1
    fi
  done
  for compiler in cc gcc c++ g++; do
    if command -v "${compiler}"; then
      echo "Unexpected runtime compiler: ${compiler}" >&2
      exit 1
    fi
  done
  test ! -e /usr/include/linux
fi
test -x /odoo/odoo-bin
test -x /usr/local/bin/uv
test -x /usr/local/bin/odoo-python-sync.sh
test -x /usr/local/bin/odoo-fetch-addons.sh
test -x /usr/bin/pg_restore
test -d /venv
test -d /opt/project
test -d /opt/project/addons
test -d /opt/extra_addons
test -d /opt/launchplane/addons
test -f /opt/launchplane/addons/launchplane_runtime_health/__manifest__.py
case "${EXPECTED_ODOO_SERIES}" in
  20.0)
    test -f /opt/launchplane/addons/muk_web_theme/__manifest__.py
    test -f /opt/launchplane/addons/document_page/__manifest__.py
    test -f /opt/launchplane/addons/document_page_approval/__manifest__.py
    test -f /opt/launchplane/addons/web_dark_mode/__manifest__.py
    test -f /opt/launchplane/addons/project_key/__manifest__.py
    test -f /opt/launchplane/addons/project_timeline/__manifest__.py
    test -f /opt/launchplane/addons/web_timeline/__manifest__.py
    test -f /opt/launchplane/addons/product_sequence/__manifest__.py
    test -f /opt/launchplane/addons/repair_timesheet/__manifest__.py
    test -f /opt/launchplane/addons/helpdesk_mgmt/__manifest__.py
    test -f /opt/launchplane/addons/auditlog/__manifest__.py
    test -f /opt/launchplane/addons/base_name_search_improved/__manifest__.py
    ;;
  19.0)
    test ! -e /opt/launchplane/addons/muk_web_theme
    test ! -e /opt/launchplane/addons/document_page
    test ! -e /opt/launchplane/addons/document_page_approval
    test ! -e /opt/launchplane/addons/web_dark_mode
    test ! -e /opt/launchplane/addons/project_key
    test ! -e /opt/launchplane/addons/project_timeline
    test ! -e /opt/launchplane/addons/web_timeline
    test ! -e /opt/launchplane/addons/product_sequence
    test ! -e /opt/launchplane/addons/repair_timesheet
    test ! -e /opt/launchplane/addons/helpdesk_mgmt
    test ! -e /opt/launchplane/addons/auditlog
    test ! -e /opt/launchplane/addons/base_name_search_improved
    ;;
esac
/venv/bin/python - <<"PY"
from importlib.util import cache_from_source
from pathlib import Path


def is_compiled(source: Path) -> bool:
    cached = Path(cache_from_source(source))
    status = source.stat()
    expected = int(status.st_mtime).to_bytes(4, "little") + status.st_size.to_bytes(4, "little")
    return cached.is_file() and cached.read_bytes()[8:16] == expected


sources = [
    source
    for root in ("/odoo", "/opt/launchplane/addons")
    for source in Path(root).rglob("*.py")
    if not {"test", "tests"} & set(source.parts)
]
stale = [str(source) for source in sources if not is_compiled(source)]
if stale or not sources:
    raise SystemExit(f"{len(stale)} of {len(sources)} Odoo files would be compiled at startup, such as {stale[:3]}")
PY
test ! -e /opt/launchplane/addons/muk_web_enterprise_theme
test -f /volumes/config/_generated.conf
/venv/bin/python - <<"PY"
from importlib import metadata
from pathlib import Path
import re
import subprocess

catalog = Path("/opt/launchplane/base-python-constraints.txt")
versions = {
    re.sub(r"[-_.]+", "-", distribution.metadata["Name"]).lower(): distribution.version
    for distribution in metadata.distributions()
}
expected = "".join(f"{name}=={version}\n" for name, version in sorted(versions.items()))
assert versions, "Base Python environment is empty"
assert catalog.read_text() == expected, "Base package catalog differs from /venv"
assert catalog.stat().st_uid == 0, "Base catalog must be root-owned"
assert catalog.stat().st_mode & 0o022 == 0, "Base catalog must not be writable by downstream users"
exported = subprocess.check_output(
    ["/venv/bin/python", "/usr/local/lib/odoo-python-sync.py", "export-base-constraints"], text=True
)
assert exported == expected, "Exported constraints differ from installed metadata"
PY
if [ -n "${EXPECTED_ODOO_SERIES}" ]; then
  PYTHONPATH=/odoo /venv/bin/python -c "import os; from odoo import release; assert \".\".join(map(str, release.version_info[:2])) == os.environ[\"EXPECTED_ODOO_SERIES\"], release.version"
fi
/venv/bin/python -c "import os, sys; assert sys.version_info[:3] == tuple(map(int, os.environ[\"EXPECTED_PYTHON_VERSION\"].split(\".\"))), sys.version"
/venv/bin/python -c "import _ldap, cairo, cryptography, gevent, OpenSSL, psycopg2, sass; from lxml import etree; from PIL import _imaging"
lessc --version
rtlcss --version
wkhtmltopdf --version
test ! -e /venv/bin/pip
/venv/bin/python -c "import importlib.util; assert importlib.util.find_spec(\"pip\") is None"
test ! -e /usr/share/python-wheels
/usr/bin/python3 -c "import importlib.util; assert importlib.util.find_spec(\"pip\") is None; assert importlib.util.find_spec(\"ensurepip\") is None"
base_python="$(/venv/bin/python -c "import sys; print(sys._base_executable)")"
case "${base_python}" in /opt/uv/python/*) ;; *) echo "Unexpected base interpreter: ${base_python}" >&2; exit 1 ;; esac
base_site_packages="$(env -u VIRTUAL_ENV "${base_python}" -c "import sysconfig; print(sysconfig.get_path(\"purelib\"))")"
base_scripts="$(env -u VIRTUAL_ENV "${base_python}" -c "import sysconfig; print(sysconfig.get_path(\"scripts\"))")"
base_stdlib="$(env -u VIRTUAL_ENV "${base_python}" -c "import sysconfig; print(sysconfig.get_path(\"stdlib\"))")"
for managed_path in "${base_site_packages}" "${base_scripts}" "${base_stdlib}"; do
  case "${managed_path}" in /opt/uv/python/*) ;; *) echo "Unexpected managed Python path: ${managed_path}" >&2; exit 1 ;; esac
  test -d "${managed_path}"
done
test -z "$(find "${base_site_packages}" -maxdepth 1 -name "pip-*.dist-info" -print -quit)"
test -z "$(find "${base_scripts}" -maxdepth 1 -name "pip*" -print -quit)"
test ! -e "${base_stdlib}/ensurepip"
env -u VIRTUAL_ENV "${base_python}" -c "import importlib.util; assert importlib.util.find_spec(\"pip\") is None; assert importlib.util.find_spec(\"ensurepip\") is None"
/odoo/odoo-bin --help >/dev/null
/odoo/odoo-bin shell --help >/dev/null
ODOO_SOURCE_BIN=/bin/true ODOO_WRAPPER_PYTHON=/bin/echo /odoo/odoo-bin --stop-after-init | grep -F -- "--load=base,web,launchplane_runtime_health" >/dev/null
' smoke-runtime "${3:-runtime}"

if [[ "${2:-}" == 20.0 && "${3:-runtime}" == runtime ]]; then
  bash "${repo_root}/scripts/smoke-websocket.sh" "${image_reference}"
fi

echo "runtime smoke checks passed: ${image_reference}"
