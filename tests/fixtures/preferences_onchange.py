from odoo import Command, fields
from odoo.service.model import call_kw

env = globals()["env"]
admin = env.ref("base.user_admin")
user = env["res.users"].create(
    {
        "name": "Preferences smoke",
        "login": "preferences-smoke",
        "group_ids": [Command.set([env.ref("base.group_user").id])],
    }
)
identifier = "preferences-smoke-session"
now = fields.Datetime.now()
device_ips = {user: "192.0.2.1", admin: "192.0.2.2"}
for owner, ip_address in device_ips.items():
    env["res.device.log"].create(
        {
            "session_identifier": identifier,
            "user_id": owner.id,
            "ip_address": ip_address,
            "user_agent": "Preferences smoke",
            "first_activity": now,
            "last_activity": now,
        }
    )

env.invalidate_all()
language = env.ref("base.lang_fr")
language.active = True
changes = {"lang": language.code, "tz": "America/New_York", "phone": "+1 202 555 0100"}
fields_spec = {name: {} for name in changes}
fields_spec["session_ids"] = {"fields": {"display_name": {}, "device_type": {}, "last_activity": {}, "is_current": {}}}

for actor in (user, admin):
    for field_name, value in changes.items():
        env.invalidate_all()
        call_kw(env["res.users"].with_user(actor), "onchange", [[user.id], {field_name: value}, [field_name], fields_spec], {})

for owner, ip_address in device_ips.items():
    session = owner.session_ids.filtered_domain([("session_identifier", "=", identifier)]).ensure_one()
    onchange_session = session.new({"user_id": owner.new(origin=owner).id}, origin=session)
    assert session.ip_address == ip_address
    assert onchange_session.ip_address == ip_address

missing_device_session = env["res.session"].new({"session_identifier": identifier, "user_id": env.ref("base.user_root").id})
assert not missing_device_session.device_ids
assert not any(missing_device_session[name] for name in ("ip_address", "user_agent", "country", "city", "first_activity"))
assert missing_device_session.display_name
