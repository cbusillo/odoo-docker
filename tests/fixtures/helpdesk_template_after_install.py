env = globals()["env"]

tickets = env["helpdesk.ticket"].with_context(tracking_disable=True)
existing = tickets.search([("name", "=", "Template smoke: categorized")]).ensure_one()
printer = (existing.team_id.category_ids - existing.category_id).ensure_one()
printer.template_description = "<p>What is the printer displaying?</p>"
description = existing.description
existing.category_id = printer
assert existing.description == description

new = tickets.create({"name": "Template smoke: created with prompts", "category_id": printer.id})
assert new.description == printer.template_description
env.cr.commit()
