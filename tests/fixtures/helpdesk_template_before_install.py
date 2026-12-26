from odoo import Command

env = globals()["env"]

module = env["ir.module.module"].search([("name", "=", "helpdesk_mgmt_template")])
assert module.state == "uninstalled"
tickets = env["helpdesk.ticket"].with_context(tracking_disable=True)
categories = env["helpdesk.ticket.category"]
assert not tickets._fields["description"].compute
assert "template_description" not in categories._fields

scanner, printer = categories.create([{"name": "Scanner"}, {"name": "Printer"}])
team = env["helpdesk.ticket.team"].create({"name": "Support", "category_ids": [Command.set((scanner | printer).ids)]})
with_category, without_category = tickets.create(
    [
        {
            "name": "Template smoke: categorized",
            "description": "<p>The <strong>scanner</strong> jams.</p>",
            "category_id": printer.id,
            "team_id": team.id,
        },
        {
            "name": "Template smoke: uncategorized",
            "description": "<p>Customer requested a callback.</p>",
            "team_id": team.id,
        },
    ]
)
description = with_category.description
with_category.category_id = scanner
assert with_category.description == description
assert without_category.description
env.cr.commit()
