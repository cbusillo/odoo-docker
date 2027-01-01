import json
import subprocess
import sys

FIRST = "a1" * 20
SECOND = "b2" * 20


def version_with(**variables: str) -> str:
    return subprocess.check_output(
        [sys.executable, "-c", "from odoo import release; print(release.version)"],
        env={"PYTHONPATH": "/odoo", **variables},
        text=True,
    ).strip()


def identity(commit: str) -> str:
    return json.dumps({"source_git_ref": commit})


plain = version_with()
assert "-" not in plain, plain
cases = [
    ({"ODOO_RELEASE_COMMIT": FIRST}, f"{plain}-{FIRST[:12]}"),
    ({"LAUNCHPLANE_RUNTIME_IDENTITY_JSON": identity(SECOND)}, f"{plain}-{SECOND[:12]}"),
    ({"ODOO_RELEASE_COMMIT": FIRST, "LAUNCHPLANE_RUNTIME_IDENTITY_JSON": identity(SECOND)}, f"{plain}-{FIRST[:12]}"),
    ({"ODOO_RELEASE_COMMIT": "main", "LAUNCHPLANE_RUNTIME_IDENTITY_JSON": identity(SECOND)}, plain),
    ({"LAUNCHPLANE_RUNTIME_IDENTITY_JSON": "{broken"}, plain),
    ({"LAUNCHPLANE_RUNTIME_IDENTITY_JSON": identity(SECOND[:39])}, plain),
    ({"ODOO_RELEASE_COMMIT": "", "LAUNCHPLANE_RUNTIME_IDENTITY_JSON": identity(SECOND)}, f"{plain}-{SECOND[:12]}"),
]
for variables, expected in cases:
    actual = version_with(**variables)
    assert actual == expected, (variables, actual, expected)
