from lxml import etree
from odoo import Command
from odoo.tests import TransactionCase, tagged
from odoo.tools import file_open
from odoo.tools.translate import PoFileReader


@tagged("post_install", "-at_install")
class TestImageTranslationDeltas(TransactionCase):
    def test_language_load_translates_stock_view_and_web_payload(self) -> None:
        languages = self.env["res.lang"].with_context(active_test=False)
        hindi = languages.search([("code", "=", "hi_IN")]).ensure_one()
        urdu = languages.create({"name": "Urdu / اردو", "code": "ur", "iso_code": "ur", "direction": "rtl"})
        self.env["base.language.install"].create({"lang_ids": [Command.set((hindi | urdu).ids)]}).lang_install()

        view_source = "Additional Info"
        code_source = "Select Packages to Move"
        for language in hindi | urdu:
            with self.subTest(language=language.code):
                with file_open(f"stock/i18n_extra/{language.iso_code}.po", "rb") as catalog:
                    entries = {entry["src"]: entry["value"] for entry in PoFileReader(catalog)}
                self.assertNotEqual(entries[view_source], view_source)
                self.assertNotEqual(entries[code_source], code_source)

                view = self.env.ref("stock.view_picking_form").with_context(lang=language.code)
                arch = etree.fromstring(view.arch_db.encode())
                self.assertIn(entries[view_source], arch.xpath("//page/@string"))

                modules, locale = self.env["ir.http"]._get_translations_for_webclient(["stock"], language.code)
                messages = {message["id"]: message["string"] for message in modules["stock"]["messages"]}
                self.assertEqual(messages[code_source], entries[code_source])
                self.assertEqual(locale["direction"], "rtl" if language == urdu else "ltr")
