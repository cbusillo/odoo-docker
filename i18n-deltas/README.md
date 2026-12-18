# Staff translation deltas for Odoo 20

These machine drafts fill selected gaps in transfers, scanning, purchase,
Knowledge, Discuss and Preferences. Each folder uses the owning module's name.
The image build validates the catalogs, then puts each PO under that module's
`i18n_extra/` so Odoo can load stored translations and serve code translations
under the same module. Hindi uses `hi.po` for `hi_IN`. Spanish (Latin America)
uses `es_419.po` only where both the regional catalog and the `es` fallback had
no translation. The tenant manages language registration and activation.

Start additions from the module's exported POT at the source revision being
built. Keep the module comments, source references, placeholders and markup.
Use the CM staff glossary and the wording reviewed in CM #1319 and #1322.
Keep ambiguous warehouse wording in English by leaving the entry out. Keep
part numbers, barcodes, location codes and names intact. Have native-speaking
staff confirm text in the relevant workflow before requesting approval to send
it to Odoo or OCA Weblate.

## Retire an entry

1. Check the owning module's upstream PO at the Odoo or OCA revision going
   into the replacement image. Confirm it supplies the matching source and
   references for the locale, including the Spanish fallback when applicable.
2. Delete the matching PO entry here. Delete the PO if its last entry is gone.
3. Build and deploy the replacement through the normal preview and release
   path. Start fresh Odoo workers for code translations. On the preview, use
   **Update Terms** with overwrite for the affected languages after checking for
   tenant-customized terms. Verify the replacement stored text as well as the
   code text. Check any remaining stored value on a `noupdate` record
   separately, since deleting a PO entry does not clear the database value.
4. Keep Urdu's tenant language record and saved preferences until upstream
   supports the same locale or the tenant has migrated the preferences.

## Verify

The runtime image build checks every PO with
`scripts/install-i18n-deltas.py`. For a host-only check, run
`uv run --no-project --with polib python scripts/install-i18n-deltas.py i18n-deltas`.

For the database smoke on the built image, use the catalog's
[heavy-run entrypoint](https://github.com/cbusillo/codex-skills/blob/main/skills/supervisor/references/heavy-runs.md).
Use the PostgreSQL image from `scripts/smoke-db-init.sh` for the `db` service
with `POSTGRES_USER=odoo` and `POSTGRES_PASSWORD=fixture`. Copy
`scripts/fixtures/i18n-deltas` to `/probe` in the job container and run
`sh /probe/run.sh` using the built runtime image. The smoke uses a disposable
database and checks the stock picking form, stock's JavaScript payload, and the
direction provided to the web client. It creates the Urdu language in the
test transaction. The CM preview walk covers the rendered layout, the actual
scanner flow, and the readability of part numbers and barcodes.
