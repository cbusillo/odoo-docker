#!/bin/sh
set -eu

for attempt in $(seq 60); do
    if pg_isready -h db -U odoo -d postgres >/dev/null; then
        log=/tmp/i18n-delta-tests.log
        if ! odoo --db_host=db --db_user=odoo --db_password=fixture \
            --database=i18n_delta_smoke --data-dir=/tmp/i18n_delta_smoke \
            --addons-path="${ODOO_ADDONS_PATH},/probe" \
            --without-demo --stop-after-init -i i18n_delta_tests --test-tags /i18n_delta_tests > "$log" 2>&1; then
            tail -n 100 "$log"
            exit 1
        fi
        tail -n 30 "$log"
        grep -Eq 'odoo[.]tests[.]stats: i18n_delta_tests: [1-9][0-9]* tests' "$log"
        exit
    fi
    sleep 1
done
echo "PostgreSQL did not become ready after ${attempt} checks" >&2
exit 1
