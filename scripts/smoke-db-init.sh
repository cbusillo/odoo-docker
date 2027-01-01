#!/usr/bin/env bash
set -euo pipefail

repo_dir="$(cd "$(dirname "$0")/.." && pwd)"
fixture_dir="${repo_dir}/scripts/fixtures"
image_reference="${1:?Usage: scripts/smoke-db-init.sh <image-reference>}"

suffix="${RANDOM:-0}-$$"
network_name="odoo-db-smoke-${suffix}"
postgres_container="${network_name}-postgres"
odoo_container="${network_name}-odoo"
shell_container="${network_name}-shell"
db_name="odoo_smoke_${suffix//[^[:alnum:]]/_}"
audit_db_name="odoo_audit_${suffix//[^[:alnum:]]/_}"
health_db_name="odoo_health_${suffix//[^[:alnum:]]/_}"
db_user="odoo"
    community_modules="muk_web_theme document_page helpdesk_mgmt web_dark_mode base_name_search_improved"
db_password=$'synthetic smoke password $ # \\ \' " %'

cleanup() {
	docker rm -f "${odoo_container}" >/dev/null 2>&1 || true
	docker rm -f "${shell_container}" >/dev/null 2>&1 || true
	docker rm -fv "${postgres_container}" >/dev/null 2>&1 || true
	docker network rm "${network_name}" >/dev/null 2>&1 || true
}
trap cleanup EXIT

assert_password_absent_from_processes() {
	local container="$1"
	local listing
	listing="$(docker top "${container}" -eo pid,args)"
	if [[ "${listing}" == *"${db_password}"* ]] || \
		grep -Eq -- '(^|[[:space:]])(--db_password(=|[[:space:]]|$)|-w([^[:space:]]*|$))' <<<"${listing}"; then
		echo "Database password appeared in disposable-container process arguments" >&2
		return 1
	fi
	printf '%s\n' "${listing}"
}

docker network create --internal "${network_name}" >/dev/null

docker run -d \
	--name "${postgres_container}" \
	--network "${network_name}" \
	-e POSTGRES_DB=postgres \
	-e POSTGRES_USER="${db_user}" \
	-e POSTGRES_PASSWORD="${db_password}" \
	postgres:17-trixie@sha256:1b1eb5b6a5814539681da4115da7c68dba070af277f94e0a771b05d3b2ff4b3a >/dev/null
docker inspect --format 'Database-init smoke: {{.Id}} image: {{.Image}} mounts: {{json .Mounts}}' "${postgres_container}"

ready=false
for _ in {1..60}; do
	if docker run --rm \
		--network "${network_name}" \
		--entrypoint pg_isready \
		postgres:17-trixie@sha256:1b1eb5b6a5814539681da4115da7c68dba070af277f94e0a771b05d3b2ff4b3a \
		-h "${postgres_container}" \
		-U "${db_user}" \
		-d postgres >/dev/null 2>&1; then
		ready=true
		break
	fi
	sleep 1
done

if [[ "${ready}" != "true" ]]; then
	docker logs "${postgres_container}" >&2 || true
	echo "PostgreSQL did not become ready" >&2
	exit 1
fi

docker run --rm -i \
	--network "${network_name}" \
	-e ODOO_DB_HOST="${postgres_container}" \
	-e ODOO_DB_PORT=5432 \
	-e ODOO_DB_USER="${db_user}" \
	-e ODOO_DB_PASSWORD="${db_password}" \
	--entrypoint /bin/bash \
	"${image_reference}" -lc "
set -euo pipefail
init_modules=base,launchplane_runtime_health
test_tags=/base:TestImage,/base:TestIrAttachment.test_10_image_autoresize
# Install the image's community addons where present, so a pin that no longer
# loads on this Odoo source fails here.
for community_module in ${community_modules}; do
  if [[ -f /opt/launchplane/addons/\${community_module}/__manifest__.py ]]; then
    init_modules=\"\${init_modules},\${community_module}\"
  fi
done
if [[ -f /opt/launchplane/addons/helpdesk_mgmt/__manifest__.py ]]; then
  test_tags+=,/helpdesk_mgmt
fi
if [[ -f /opt/launchplane/addons/base_name_search_improved/__manifest__.py ]]; then
  test_tags+=,/base_name_search_improved
fi
if [[ -f /opt/launchplane/addons/product_sequence/__manifest__.py ]]; then
  init_modules+=,product
fi
# Check that the environment password still overrides a stale config value.
printf '[options]\ndb_password = stale-config-password\n' > /volumes/config/_generated.conf
odoo-bin \
  -d '${db_name}' \
  --init \"\${init_modules}\" \
  --test-tags \"\${test_tags}\" \
  --without-demo \
  --http-interface=127.0.0.1 \
  --stop-after-init \
  --log-level=warn \
  --log-handler=odoo.tests:INFO \
  --log-handler=odoo.addons.helpdesk_mgmt.tests:INFO \
  --log-handler=odoo.addons.base_name_search_improved.tests:INFO 2>&1 | tee /tmp/odoo-image-tests.log
if ! grep -Eq \"odoo[.]tests[.]result: 0 failed, 0 error[(]s[)] of [1-9][0-9]* tests when loading database '${db_name}'[[:space:]]*$\" /tmp/odoo-image-tests.log; then
  echo 'Expected a successful, nonempty upstream Odoo image test run' >&2
  exit 1
fi
if [[ -f /opt/launchplane/addons/helpdesk_mgmt/__manifest__.py ]] && \
  ! grep -Eq 'odoo[.]addons[.]helpdesk_mgmt[.]tests[.]test_helpdesk_portal: Starting ' /tmp/odoo-image-tests.log; then
  echo 'Expected the upstream Helpdesk portal tests to run' >&2
  exit 1
fi
if [[ -f /opt/launchplane/addons/base_name_search_improved/__manifest__.py ]] && \
  ! grep -Eq 'odoo[.]addons[.]base_name_search_improved[.]tests[.]test_name_search: Starting ' /tmp/odoo-image-tests.log; then
  echo 'Expected the upstream Improved Name Search tests to run' >&2
  exit 1
fi
if [[ -f /opt/launchplane/addons/document_page_approval/__manifest__.py ]]; then
  approval_state=\$(PGPASSWORD=\"\${ODOO_DB_PASSWORD}\" psql -h ${postgres_container} -U ${db_user} -d ${db_name} -Atc \
    \"select state from ir_module_module where name = 'document_page_approval'\")
  if [[ \"\${approval_state}\" != uninstalled ]]; then
    echo 'Expected Document Page Approval to stay uninstalled during normal initialization' >&2
    exit 1
  fi
  odoo-bin \
    -d '${db_name}' \
    --init document_page_approval \
    --test-tags /document_page_approval \
    --without-demo \
    --http-interface=127.0.0.1 \
    --stop-after-init \
    --log-level=warn \
    --log-handler=odoo.tests:INFO \
    --log-handler=odoo.addons.document_page_approval.tests:INFO 2>&1 | tee /tmp/odoo-approval-tests.log
  if ! grep -Eq 'odoo[.]addons[.]document_page_approval[.]tests[.]test_document_page_approval: Starting ' /tmp/odoo-approval-tests.log || \
    ! grep -Eq 'odoo[.]tests[.]result: 0 failed, 0 error[(]s[)] of [1-9][0-9]* tests' /tmp/odoo-approval-tests.log; then
    echo 'Expected the upstream Document Page Approval tests to run and pass' >&2
    exit 1
  fi
fi
if [[ -f /opt/launchplane/addons/auditlog/__manifest__.py ]]; then
  odoo-bin \
    -d '${audit_db_name}' \
    --init website,auditlog,base_automation \
    --test-tags /auditlog:TestAuditlogFull.test_LogCreation,/website:WithContext.test_05_homepage_not_slash_url \
    --without-demo \
    --http-interface=127.0.0.1 \
    --stop-after-init \
    --log-level=warn \
    --log-handler=odoo.tests:INFO 2>&1 | tee /tmp/odoo-auditlog-tests.log
  if ! grep -Eq \"odoo[.]tests[.]result: 0 failed, 0 error[(]s[)] of 2 tests when loading database '${audit_db_name}'[[:space:]]*$\" /tmp/odoo-auditlog-tests.log; then
    echo 'Expected the Audit Log and website homepage tests to pass' >&2
    exit 1
  fi
  odoo-bin shell -d '${audit_db_name}' --db_host='${postgres_container}' --db_user='${db_user}' \
    --addons-path=\"\${ODOO_ADDONS_PATH}\" --data-dir=\"\${ODOO_DATA_DIR}\" --no-http --log-level=warn
fi
" < "${fixture_dir}/auditlog/website.py"

COPYFILE_DISABLE=1 tar -C "${repo_dir}" -cf - scripts/fixtures/product_sequence/first_install.py tests/fixtures/preferences_onchange.py scripts/fixtures/project_key \
	| docker run --rm -i --network "${network_name}" \
	-e PGHOST="${postgres_container}" -e PGUSER="${db_user}" -e ODOO_DB_PASSWORD="${db_password}" \
	--entrypoint /bin/bash "${image_reference}" -ec '
db_name="$1"
fixture_root="$(mktemp -d)"
tar -xf - -C "${fixture_root}"
run_fixture() {
  odoo-bin shell -d "${db_name}" --addons-path="${ODOO_ADDONS_PATH}" --no-http --log-level=warn < "${fixture_root}/$1"
}
if grep -Eq "^version_info = \(20," /odoo/odoo/release.py; then
  run_fixture tests/fixtures/preferences_onchange.py
fi
if [[ -f /opt/launchplane/addons/product_sequence/__manifest__.py ]]; then
  run_fixture scripts/fixtures/product_sequence/first_install.py
fi
if [[ -f /opt/launchplane/addons/project_key/__manifest__.py ]]; then
  db_name="${db_name}_project"
  odoo-bin -d "${db_name}" --init project --without-demo --no-http --stop-after-init --log-level=warn
  run_fixture scripts/fixtures/project_key/before_install.py
  odoo-bin -d "${db_name}" --init project_key,project_timeline --without-demo --no-http --stop-after-init --log-level=warn
  run_fixture scripts/fixtures/project_key/after_install.py
fi
' _ "${db_name}"

for module in base launchplane_runtime_health; do
	module_state="$(docker exec "${postgres_container}" psql -U "${db_user}" -d "${db_name}" -Atc "select state from ir_module_module where name = '${module}';")"
	if [[ "${module_state}" != "installed" ]]; then
		echo "Expected Odoo ${module} module to be installed, got: ${module_state}" >&2
		exit 1
	fi
done
for module in ${community_modules}; do
	module_state="$(docker exec "${postgres_container}" psql -U "${db_user}" -d "${db_name}" -Atc "select state from ir_module_module where name = '${module}';")"
	if [[ -n "${module_state}" && "${module_state}" != "installed" ]]; then
		echo "Expected the image's ${module} to install, got: ${module_state}" >&2
		exit 1
	fi
done

audit_module_state="$(docker exec "${postgres_container}" psql -U "${db_user}" -d "${db_name}" -Atc "select state from ir_module_module where name = 'auditlog';")"
if [[ -n "${audit_module_state}" && "${audit_module_state}" != "uninstalled" ]]; then
	echo "Expected Audit Log to stay uninstalled during normal initialization, got: ${audit_module_state}" >&2
	exit 1
fi

# Authenticate a non-server data command through the same image wrapper.
docker run --rm \
	--network "${network_name}" \
	-e PGHOST="${postgres_container}" \
	-e PGPORT=5432 \
	-e PGUSER="${db_user}" \
	-e ODOO_DB_PASSWORD="${db_password}" \
	--entrypoint /bin/bash \
	"${image_reference}" -lc "
set -euo pipefail
odoo-bin db dump '${db_name}' /tmp/smoke.dump --format dump
test -s /tmp/smoke.dump
"

# Keep an authenticated script-runner shell alive for process-list evidence.
docker run -d \
	--name "${shell_container}" \
	--network "${network_name}" \
	-e PGHOST="${postgres_container}" \
	-e PGPORT=5432 \
	-e PGUSER="${db_user}" \
	-e ODOO_DB_PASSWORD="${db_password}" \
	--entrypoint /bin/bash \
	"${image_reference}" -lc "
set -euo pipefail
printf '%s\n' \
  'env.cr.execute(\"SELECT 1\")' \
  'assert env.cr.fetchone() == (1,)' \
  'print(\"authenticated shell ready\", flush=True)' \
  'import time; time.sleep(120)' \
  | odoo-bin shell -d '${db_name}' --no-http --log-level=error
" >/dev/null

shell_ready=false
for _ in {1..60}; do
	if docker logs "${shell_container}" 2>&1 | grep -Fq 'authenticated shell ready'; then
		shell_ready=true
		break
	fi
	sleep 1
done
if [[ "${shell_ready}" != "true" ]]; then
	docker logs "${shell_container}" >&2 || true
	echo "Authenticated Odoo shell did not become ready" >&2
	exit 1
fi
assert_password_absent_from_processes "${shell_container}"

docker run --rm -i --network none --entrypoint /venv/bin/python "${image_reference}" - <"${fixture_dir}/release_commit.py"

identity_without_commit='"schema_version":1,"product":"odoo-smoke","context":"smoke","instance":"testing","artifact_id":"artifact-smoke"'
release_commit="0123456789abcdef0123456789abcdef01234567"

start_odoo() {
	docker rm -f "${odoo_container}" >/dev/null 2>&1 || true
	docker run -d \
		--name "${odoo_container}" \
		--network "${network_name}" \
		-e ODOO_DB_HOST="${postgres_container}" \
		-e ODOO_DB_PORT=5432 \
		-e ODOO_DB_NAME="${health_db_name}" \
		-e ODOO_DB_USER="${db_user}" \
		-e ODOO_DB_PASSWORD="${db_password}" \
		-e ODOO_MASTER_PASSWORD="safe-master" \
		-e ODOO_ADMIN_PASSWORD="safe-admin" \
		-e PLATFORM_INSTANCE="$1" \
		-e LAUNCHPLANE_RUNTIME_IDENTITY_JSON="$2" \
		"${image_reference}" \
		odoo-bin --http-interface=0.0.0.0 --max-cron-threads=0 --log-level=warn >/dev/null

	for _ in {1..90}; do
		if http_get /web/health >/dev/null 2>&1; then
			return
		fi
		sleep 2
	done
	docker logs "${odoo_container}" >&2 || true
	echo "Odoo did not become ready" >&2
	exit 1
}

http_get() {
	docker run --rm \
		--network "${network_name}" \
		curlimages/curl:8.16.0 \
		-fsS "http://${odoo_container}:8069$1"
}

assert_health() {
	http_get /launchplane/health | python3 -c '
import json
import sys

payload = json.load(sys.stdin)
assert payload["status"] == "pass", payload
runtime_identity = payload["runtime_identity"]
assert runtime_identity["product"] == "odoo-smoke", payload
assert runtime_identity["artifact_id"] == "artifact-smoke", payload
'
}

assert_release_commit_errors() {
	local logs count
	logs="$(docker logs "${odoo_container}" 2>&1)"
	count="$(grep -Ec 'ERROR .*No release commit' <<<"${logs}" || true)"
	if [[ "${count}" != "$1" ]]; then
		echo "${logs}" >&2
		echo "Expected $1 missing release commit errors, got ${count}" >&2
		exit 1
	fi
}

start_odoo testing "{${identity_without_commit},\"source_git_ref\":\"${release_commit}\"}"
assert_password_absent_from_processes "${odoo_container}"
assert_health
assert_release_commit_errors 0

start_odoo local "{${identity_without_commit}}"
assert_health
assert_release_commit_errors 0

start_odoo testing "{${identity_without_commit}}"
assert_health
assert_release_commit_errors 1

echo "database-backed smoke checks passed: ${image_reference}"
