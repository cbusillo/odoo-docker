#!/usr/bin/env bash
set -euo pipefail

usage="Usage: scripts/smoke-db-upgrade.sh <baseline-image> <candidate-image>"
baseline_image="${1:?${usage}}"
candidate_image="${2:?${usage}}"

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

run_odoo() {
	local image="$1"
	shift
	docker run --rm \
		--network "${network_name}" \
		-e ODOO_DB_HOST="${postgres_container}" \
		-e ODOO_DB_PORT=5432 \
		-e ODOO_DB_USER="${db_user}" \
		-e ODOO_DB_PASSWORD="${db_password}" \
		-e PGHOST="${postgres_container}" \
		-e PGUSER="${db_user}" \
		-e PGPASSWORD="${db_password}" \
		--entrypoint /bin/bash \
		"${image}" -ec "$@"
}

docker pull --quiet "${baseline_image}" >/dev/null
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
# image-owned addon, installed by the image products run today.
run_odoo "${baseline_image}" "
until pg_isready -q -d postgres; do sleep 1; done
modules=website,\$(ls /opt/launchplane/addons | paste -sd, -)
odoo-bin -d '${db_name}' --init \"\${modules}\" --without-demo \
  --http-interface=127.0.0.1 --stop-after-init --log-level=warn
"

# Upgrade only the installed image-owned addons, without base, as a product's
# release update does when a new image changes them.
run_odoo "${candidate_image}" "
shipped=\$(ls /opt/launchplane/addons | paste -sd, -)
modules=\$(psql -d '${db_name}' -Atc \"select string_agg(name, ',' order by name) from ir_module_module where state = 'installed' and name = any(string_to_array('\${shipped}', ','))\")
echo \"Upgrading \${modules}\"
odoo-bin -d '${db_name}' --update \"\${modules}\" \
  --http-interface=127.0.0.1 --stop-after-init --log-level=warn
"

echo "existing-database upgrade smoke passed: ${baseline_image} -> ${candidate_image}"
