#!/usr/bin/env bash
set -euo pipefail

usage="Usage: scripts/smoke-db-upgrade.sh <baseline-image> <candidate-image>"
baseline_image="${1:?${usage}}"
candidate_image="${2:?${usage}}"
fixture_dir="$(cd "$(dirname "$0")/fixtures/upgrade_view" && pwd)"

suffix="${RANDOM:-0}-$$"
network_name="odoo-db-upgrade-${suffix}"
postgres_container="${network_name}-postgres"
postgres_image="postgres:17-trixie@sha256:97fb53376be3e4fb1a8a61421daa69dcc3bf2fa39bda3259f5245f9a455af1a9"
db_name="odoo_upgrade_${suffix//[^[:alnum:]]/_}"
db_user="odoo"
db_password="synthetic-upgrade-smoke-password"

cleanup() {
	docker rm -fv "${postgres_container}" >/dev/null 2>&1 || true
	docker network rm "${network_name}" >/dev/null 2>&1 || true
}
trap cleanup EXIT

# Run a script in an image with the fixture addon unpacked beside its addons.
run_odoo() {
	local image="$1"
	local script="$2"
	COPYFILE_DISABLE=1 tar -C "${fixture_dir}" -cf - . | docker run --rm -i \
		--network "${network_name}" \
		-e ODOO_DB_HOST="${postgres_container}" \
		-e ODOO_DB_PORT=5432 \
		-e ODOO_DB_USER="${db_user}" \
		-e ODOO_DB_PASSWORD="${db_password}" \
		-e PGHOST="${postgres_container}" \
		-e PGUSER="${db_user}" \
		-e PGPASSWORD="${db_password}" \
		--entrypoint /bin/bash \
		"${image}" -eo pipefail -c "
mkdir -p /tmp/fixture-addons
tar -x -C /tmp/fixture-addons
addons_path=\"\${ODOO_ADDONS_PATH},/tmp/fixture-addons\"
${script}"
}

docker image inspect "${baseline_image}" >/dev/null 2>&1 || docker pull --quiet "${baseline_image}" >/dev/null
docker image inspect --format 'Upgrade smoke baseline: {{.Id}} {{json .RepoDigests}}' "${baseline_image}"
docker network create --internal "${network_name}" >/dev/null
docker run -d \
	--name "${postgres_container}" \
	--network "${network_name}" \
	-e POSTGRES_DB=postgres \
	-e POSTGRES_USER="${db_user}" \
	-e POSTGRES_PASSWORD="${db_password}" \
	"${postgres_image}" >/dev/null

# Build the existing database the way a product has it: Website plus every
# image-owned addon the candidate still ships, installed by the image products
# run today. A product uninstalls a retired addon before it takes the new
# image; smoke-runtime.sh catches one dropped by accident. The fixture addon
# depends only on base, so it loads before Website, and gains its view in the
# upgrade below.
candidate_addons="$(docker run --rm --entrypoint ls "${candidate_image}" /opt/launchplane/addons | LC_ALL=C sort)"
run_odoo "${baseline_image}" "
retired=\$(LC_ALL=C comm -23 <(ls /opt/launchplane/addons | LC_ALL=C sort) <(printf '%s\n' '${candidate_addons}') | paste -sd, -)
echo \"Addons this image retires: \${retired:-none}\"
for _ in {1..60}; do pg_isready -q -d postgres && break; sleep 1; done
pg_isready -d postgres
printf '<odoo/>\n' > /tmp/fixture-addons/upgrade_view_fixture/views/ir_model.xml
modules=website,upgrade_view_fixture,\$(LC_ALL=C comm -12 <(ls /opt/launchplane/addons | LC_ALL=C sort) <(printf '%s\n' '${candidate_addons}') | paste -sd, -)
odoo-bin -d '${db_name}' --addons-path=\"\${addons_path}\" --init \"\${modules}\" --without-demo \
  --http-interface=127.0.0.1 --stop-after-init --log-level=warn
"

# Upgrade the fixture alone, then the fixture and the installed image-owned
# addons, without base, as a product's release update does when a new image
# changes them.
run_odoo "${candidate_image}" "
q() { psql -d '${db_name}' -Atc \"\$1\"; }
# Fail an update as Odoo's runbot fails an upgrade build: on an ERROR or
# CRITICAL line, or a traceback not logged at WARNING. Odoo logs half-loaded
# modules as errors and still exits 0.
update() {
  odoo-bin -d '${db_name}' --addons-path=\"\${addons_path}\" --update \"\$1\" \
    --http-interface=127.0.0.1 --stop-after-init --log-level=warn 2>&1 | tee /tmp/update.log
  awk '
    /^[0-9-]+ [0-9:,]+ [0-9]+ [A-Z]+ / { level = \$4 }
    /^[0-9-]+ [0-9:,]+ [0-9]+ (ERROR|CRITICAL) / { bad = 1 }
    /^Traceback \(most recent call last\):/ && level != \"WARNING\" { bad = 1 }
    END { exit bad }
  ' /tmp/update.log || { echo \"Odoo logged an error while updating \$1\" >&2; exit 1; }
}
not_null() { q \"select attnotnull from pg_attribute where attrelid = 'ir_ui_view'::regclass and attname = 'visibility'\"; }
installed=\$(q \"select count(*) from ir_module_module where state = 'installed' and name in ('website', 'upgrade_view_fixture')\")
fixture_views=\$(q \"select count(*) from ir_model_data where module = 'upgrade_view_fixture' and model = 'ir.ui.view'\")
if [[ \"\${installed}\" != 2 || \"\${fixture_views}\" != 0 || \"\$(not_null)\" != t ]]; then
  echo 'Expected Website and the fixture installed, no fixture view, and NOT NULL visibility' >&2
  exit 1
fi
update upgrade_view_fixture
shipped=\$(ls /opt/launchplane/addons | paste -sd, -)
modules=\$(q \"select string_agg(name, ',' order by name) from ir_module_module where state = 'installed' and name = any(string_to_array('upgrade_view_fixture,\${shipped}', ','))\")
echo \"Upgrading \${modules}\"
update \"\${modules}\"
pending=\$(q \"select string_agg(name || ' ' || state, ', ' order by name) from ir_module_module where state in ('to install', 'to upgrade', 'to remove')\")
if [[ -n \"\${pending}\" ]]; then
  echo \"Modules left half-changed: \${pending}\" >&2
  exit 1
fi
test \"\$(q \"select count(*) from ir_model_data where module = 'upgrade_view_fixture' and name = 'view_ir_model_form'\")\" = 1
test \"\$(not_null)\" = t
test \"\$(q 'select count(*) from ir_ui_view where visibility is null')\" = 0
"

echo "existing-database upgrade smoke passed: ${baseline_image} -> ${candidate_image}"
