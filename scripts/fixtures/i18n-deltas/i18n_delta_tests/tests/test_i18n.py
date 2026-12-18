import odoo
from odoo import Command
from odoo.tests import TransactionCase, tagged
from odoo.tools import file_open
from odoo.tools.translate import JAVASCRIPT_TRANSLATION_COMMENT, PoFileReader, xml_translate


@tagged("post_install", "-at_install")
class TestImageTranslationDeltas(TransactionCase):
    def test_language_load_translates_stock_view_and_web_payload(self) -> None:
        languages = self.env["res.lang"].with_context(active_test=False)
        hindi = languages.search([("code", "=", "hi_IN")]).ensure_one()
        urdu = languages.create({"name": "Urdu / اردو", "code": "ur", "iso_code": "ur", "direction": "rtl"})
        self.env["base.language.install"].create({"lang_ids": [Command.set((hindi | urdu).ids)]}).lang_install()

        for language in hindi | urdu:
            with self.subTest(language=language.code):
                self._check_stock_catalog(language)

    def _check_stock_catalog(self, language: "odoo.model.res_lang") -> None:
        view_name = "view_picking_form"
        with file_open(f"stock/i18n_extra/{language.iso_code}.po", "rb") as catalog:
            entries = list(PoFileReader(catalog))

        view_id = self.env.ref(f"stock.{view_name}").id
        view = self.env["ir.ui.view"].browse(view_id).with_context(lang=language.code)
        view_terms = {row["value"] for row in entries if row.get("imd_name") == view_name and row["type"] == "model_terms"}
        actual_terms: set[str] = set()
        xml_translate(actual_terms.add, view.arch_db)
        self.assertTrue(view_terms)
        self.assertLessEqual(view_terms, actual_terms)

        modules, locale = self.env["ir.http"]._get_translations_for_webclient(["stock"], language.code)
        messages = {message["id"]: message["string"] for message in modules["stock"]["messages"]}
        code_terms = {row["src"]: row["value"] for row in entries if JAVASCRIPT_TRANSLATION_COMMENT in row["comments"]}
        self.assertTrue(code_terms)
        self.assertEqual({source: messages.get(source) for source in code_terms}, code_terms)
        self.assertEqual(locale["direction"], language.direction)
