

def _deployed_commit() -> str | None:
    import json
    import os
    import re

    commit = os.environ.get("ODOO_RELEASE_COMMIT")
    if not commit:
        try:
            commit = json.loads(os.environ.get("LAUNCHPLANE_RUNTIME_IDENTITY_JSON", ""))["source_git_ref"]
        except (KeyError, TypeError, ValueError, RecursionError):
            return None
    if isinstance(commit, str) and re.fullmatch("[0-9a-fA-F]{40}", commit):
        return commit
    return None


deployed_commit = _deployed_commit()
if deployed_commit:
    # noinspection PyUnresolvedReferences
    version = f"{version}-{deployed_commit[:12]}"  # noqa: F821
