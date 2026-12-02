env = globals()["env"]
site = env["website"].create({"name": "Layout fixture"})
before = "<t><main>Original layout</main></t>"
after = "<t><main>Updated layout</main></t>"
view = env["ir.ui.view"].create(
    {"name": "Fixture layout", "key": "fixture.layout", "type": "qweb", "website_id": site.id, "arch_db": before}
)
assets = env["website.assets"].with_context(website_id=site.id)
stylesheet = "/website/static/src/scss/options/user_values.scss"
bundle = "web.assets_frontend"
assets.make_scss_customization(stylesheet, {"font-size-base": "1rem"})
rule = env["auditlog.rule"].create(
    {
        "name": "Fixture view writes",
        "model_id": env["ir.model"]._get(view._name).id,
        "log_type": "full",
        "log_create": False,
        "log_unlink": False,
        "log_export_data": False,
    }
)
rule.set_to_confirmed()

domain = "https://layout.example.invalid"
site.domain = domain
editor = env.ref("base.user_admin")
view.with_user(editor).with_context(active_test=False).arch_db = after
assets.reset_asset(stylesheet, bundle)
assets.make_scss_customization(stylesheet, {"font-size-base": "1.1rem"})
assert site.domain == domain, site.domain


def assert_audited_layout(previous: str, current: str, count: int) -> None:
    with env.registry.cursor() as audit_cursor:
        logs = env(cr=audit_cursor)["auditlog.log"].search(
            [("model_model", "=", view._name), ("res_id", "=", view.id), ("method", "=", "write")],
            order="id",
        )
        assert len(logs) == count, f"Expected {count} committed view audits for {current}, got {len(logs)}"
        log = logs[-1]
        line = log.line_ids.filtered(lambda item: item.field_name == "arch_db").ensure_one()
        assert log.user_id.id == editor.id
        assert (line.old_value_text, line.new_value_text) == (previous, current)


env.cr.commit()
with env.registry.cursor() as cursor:
    cursor.execute("SELECT domain FROM website WHERE id = %s", [site.id])
    assert cursor.fetchone() == (domain,)
    assert env(cr=cursor)["website"].browse(site.id).domain == domain
assert_audited_layout(before, after, 1)

for expected_count, (commit_change, outcome) in enumerate(((False, "rollback"), (True, "commit")), start=2):
    automation = env["base.automation"].create(
        {"name": f"Fixture automation {outcome}", "model_id": env["ir.model"]._get(view._name).id, "trigger": "on_create_or_write"}
    )
    if commit_change:
        env.cr.commit()
    else:
        env.cr.rollback()

    next_layout = f"<t><main>Layout after automation {outcome}</main></t>"
    with env.registry.cursor() as cursor:
        request = env(cr=cursor)
        assert bool(request["base.automation"].browse(automation.id).exists()) == commit_change
        request[view._name].browse(view.id).with_user(editor.id).with_context(active_test=False).arch_db = next_layout
    assert_audited_layout(after, next_layout, expected_count)
    after = next_layout
