env = globals()["env"]

modules = env["ir.module.module"].search(
    [("name", "in", ["project_key", "project_timeline", "web_timeline"])]
)
assert len(modules) == 3 and set(modules.mapped("state")) == {"uninstalled"}, (
    modules.mapped("state")
)

Project = env["project.project"].with_context(tracking_disable=True)
Task = env["project.task"].with_context(tracking_disable=True)

archived_project = Project.create({"name": "Archived Project"})
source_project = Project.create({"name": "Source Project"})
Task.create(
    [
        {"name": "Existing archived task", "project_id": archived_project.id},
        {"name": "Task to move", "project_id": source_project.id},
    ]
)
archived_project.action_archive()
env.cr.commit()
