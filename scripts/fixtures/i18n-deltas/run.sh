#!/bin/sh
set -eu

for attempt in $(seq 60); do
    if pg_isready -h db -U odoo -d postgres >/dev/null; then
        exec odoo --db_host=db --db_user=odoo --db_password=fixture \
            --database=i18n_delta_smoke --data-dir=/tmp/i18n_delta_smoke \
            --addons-path="${ODOO_ADDONS_PATH},/probe" \
            --without-demo --stop-after-init -i i18n_delta_tests --test-tags /i18n_delta_tests
    fi
    sleep 1
done
echo "PostgreSQL did not become ready" >&2
exit 1
