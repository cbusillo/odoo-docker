env = globals()["env"]
Project = env["project.project"].with_context(active_test=False, tracking_disable=True)
Task = env["project.task"].with_context(active_test=False, tracking_disable=True)

archived_project = Project.search([("name", "=", "Archived Project")])
existing_task = Task.search([("name", "=", "Existing archived task")])
moved_task = Task.search([("name", "=", "Task to move")])
addon_names = ["project_key", "project_timeline", "web_timeline"]
installed = env["ir.module.module"].search(
    [("name", "in", addon_names), ("state", "=", "installed")]
)
assert set(installed.mapped("name")) == set(addon_names), installed.mapped("name")
assert archived_project and not archived_project.active
assert existing_task and not existing_task.active

archived_project.action_unarchive()
new_task = Task.create({"name": "New task", "project_id": archived_project.id})
moved_task.project_id = archived_project

assert archived_project.key and archived_project.task_key_sequence_id
tasks = existing_task | new_task | moved_task
assert tasks.project_id == archived_project
keys = tasks.mapped("key")
assert all(key and key.startswith(f"{archived_project.key}-") for key in keys), keys
assert len(set(keys)) == len(tasks) == 3, keys
