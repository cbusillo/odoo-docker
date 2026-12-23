import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = yaml.safe_load((ROOT / ".github/workflows/build.yml").read_text())
VARIANTS = json.loads((ROOT / "image-variants.json").read_text())
DEPENDENCY_REFRESH = "2025-01-01T12:34:56Z"


DATABASES = {"db": "trivy.db", "java-db": "trivy-java.db"}


def database_digest(repository: str) -> str:
    return "sha256:" + hashlib.sha256(repository.encode()).hexdigest()


def fake_tool(name: str, arguments: list[str]) -> int:
    if name == "sha256sum":
        for path in arguments or ["-"]:
            content = sys.stdin.buffer.read() if path == "-" else Path(path).read_bytes()
            print(f"{hashlib.sha256(content).hexdigest()}  {path}")
        return 0
    if name == "date":
        now = os.environ["FAKE_NOW"]
        expression = arguments[arguments.index("-d") + 1] if "-d" in arguments else now
        timestamp = expression.removesuffix("24 hours ago").rstrip()
        resolved = datetime.fromisoformat(timestamp or now)
        if expression.endswith("24 hours ago"):
            resolved -= timedelta(days=1)
        print(resolved.strftime(arguments[-1].removeprefix("+")))
        return 0
    if name == "git":
        if arguments[0] == "show":
            revision, _, path = arguments[1].partition(":")
            if path == "dependency-refresh.txt":
                pin = os.environ.get("FAKE_MERGED_REFRESH") if revision == os.environ["GITHUB_SHA"] else None
                print(pin or (Path(os.environ["GITHUB_WORKSPACE"]) / path).read_text().strip())
            elif path == "scripts/configure-ubuntu-apt-sources.sh":
                print((ROOT / path).read_text())
            else:
                print(f"  TRIVY_IMAGE: {os.environ['FAKE_BASE_IMAGE']}")
            return 0
        if arguments[0] in {"fetch", "cat-file"}:
            return 0
        if arguments[0] == "grep":
            _, _, needle, _, _, path = arguments
            baseline_source = Path(os.environ["BASELINE_ROOT"]) / path
            return int(re.search(needle, baseline_source.read_text(), re.MULTILINE) is None)
        if arguments[0] == "diff":
            return 1
        raise ValueError(f"Unexpected Git command: {arguments}")
    if name == "curl":
        down = os.environ.get("FAKE_DOWN_MIRROR")
        return 7 if down and any(argument.startswith(down) for argument in arguments) else 0
    if name == "docker" and arguments[:3] == ["buildx", "imagetools", "inspect"]:
        print(database_digest(arguments[3].rsplit(":", 1)[0]))
        return 0
    if name != "docker" or arguments[0] != "run":
        raise ValueError(f"Unexpected command: {name} {arguments}")
    if any(argument.startswith("ubuntu:") for argument in arguments):
        with Path(os.environ["FAKE_DOCKER_TRACE"]).open("a") as stream:
            mirror = next((argument.removeprefix("UBUNTU_MIRROR=") for argument in arguments if argument.startswith("UBUNTU_MIRROR=")), None)
            stream.write(json.dumps({"packages": "resolved", "mirror": mirror}) + "\n")
        print("postgresql-client-19=19.0\npostgresql-client-common=1.0\nlibpq5=19.0")
        return 0
    image = next(argument for argument in arguments if argument.startswith("aquasec/trivy:"))
    volumes = [arguments[index + 1] for index, argument in enumerate(arguments) if argument == "--volume"]
    trace = Path(os.environ["FAKE_DOCKER_TRACE"])
    if "--version" in arguments:
        print(json.dumps({"Version": image.split(":", 1)[1].split("@", 1)[0]}))
        return 0
    database = next((kind for kind in DATABASES if f"--download-{kind}-only" in arguments), None)
    if database is not None:
        pinned = arguments[arguments.index(f"--{database}-repository") + 1]
        repository, _, digest = pinned.partition("@")
        if digest != database_digest(repository):
            raise ValueError(f"Unexpected database reference: {pinned}")
        cache = Path(
            next(volume.removesuffix(":/root/.cache/trivy") for volume in volumes if volume.endswith(":/root/.cache/trivy"))
        )
        (cache / database).mkdir(parents=True, exist_ok=True)
        (cache / database / DATABASES[database]).write_bytes(f"{image}/{database}".encode())
        event = {"download": image, "database": database}
    else:
        output = Path(next(volume.removesuffix(":/output") for volume in volumes if volume.endswith(":/output")))
        report = json.loads(os.environ["FAKE_SCAN_REPORT"])
        (output / "trivy.json").write_text(json.dumps(report))
        event = {"scan": arguments[-1], "scanner": image}
    with trace.open("a") as stream:
        stream.write(json.dumps(event) + "\n")
    return 0


def report(*, vulnerable: bool) -> dict[str, object]:
    findings = []
    if vulnerable:
        findings.append({"VulnerabilityID": "CVE-2000-1234", "PkgName": "example", "InstalledVersion": "1", "Severity": "HIGH"})
    return {
        "Metadata": {"OS": {"Family": "ubuntu", "Name": "24.04"}},
        "Results": [{"Target": "fixture", "Class": "os-pkgs", "Type": "ubuntu", "Vulnerabilities": findings}],
    }


class VerificationHealthTest(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.workspace = self.root / "workspace"
        (self.workspace / "scripts").mkdir(parents=True)
        for name in ("scan-image-dependencies.sh", "image-dependency-health.py"):
            shutil.copy2(ROOT / "scripts" / name, self.workspace / "scripts" / name)
        self.baseline = self.root / "baseline"
        (self.baseline / "scripts").mkdir(parents=True)
        shutil.copy2(ROOT / "scripts/image-dependency-health.py", self.baseline / "scripts/image-dependency-health.py")
        self.baseline_workflow = self.baseline / ".github/workflows/build.yml"
        self.baseline_workflow.parent.mkdir(parents=True)
        self.baseline_workflow.write_text("scanner:\n  skip_java_database: true\n")
        shutil.copy2(ROOT / "Dockerfile", self.workspace / "Dockerfile")
        (self.workspace / "dependency-refresh.txt").write_text(f"{DEPENDENCY_REFRESH}\n")
        for name in ("curl", "docker", "git", "date", "sha256sum"):
            path = self.bin / name
            path.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} {shlex.quote(__file__)} --fake-tool {name} "$@"\n')
            path.chmod(0o755)
        (self.bin / "python3").symlink_to(sys.executable)
        self.runner = self.root / "runner"
        self.runner.mkdir()
        self.output = self.root / "outputs"
        self.output.write_text("")
        self.image = WORKFLOW["env"]["TRIVY_IMAGE"]
        self.environment = dict(
            os.environ,
            PATH=f"{self.bin}:{os.environ['PATH']}",
            GITHUB_WORKSPACE=str(self.workspace),
            GITHUB_REF="refs/pull/1/merge",
            GITHUB_SHA="3" * 40,
            RUNNER_TEMP=str(self.runner),
            GITHUB_OUTPUT=str(self.output),
            TRIVY_IMAGE=self.image,
            BASELINE_COMMIT="1" * 40,
            BASELINE_ROOT=str(self.baseline),
            SOURCE_COMMIT="2" * 40,
            DEPENDENCY_HEALTH_REPOSITORY="example/images",
            FAKE_BASE_IMAGE=self.image,
            FAKE_DOCKER_TRACE=str(self.root / "docker.jsonl"),
            FAKE_NOW="2025-02-01T01:23:45Z",
            FAKE_SCAN_REPORT=json.dumps(report(vulnerable=False)),
        )

    def step(self, job: str, identifier: str) -> str:
        script = next(step["run"] for step in WORKFLOW["jobs"][job]["steps"] if step.get("id") == identifier)
        return script.replace("${{ needs.resolve_source.outputs.variants }}", json.dumps(VARIANTS))

    def run_script(self, script: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", "-euo", "pipefail", "-c", script], cwd=self.workspace, env=self.environment, capture_output=True, text=True
        )

    def resolve(self, *, different_scanner: bool = False) -> dict[str, str]:
        if different_scanner:
            self.environment["FAKE_BASE_IMAGE"] = self.image.split("@", 1)[0] + "@sha256:" + "0" * 64
        result = self.run_script(self.step("resolve_inputs", "inputs"))
        self.assertEqual(result.returncode, 0, result.stderr)
        outputs = dict(line.split("=", 1) for line in self.output.read_text().splitlines())
        self.environment.update(
            SCANNER_PARITY="false",
            BASE_TRIVY_IMAGE=outputs["trivy_image"],
            BASE_TRIVY_CACHE_DIR=str(self.runner / "restored"),
            CANDIDATE_CONFIGURATION_SHA256=outputs.get("candidate_scan_configuration_sha256", ""),
            IMAGE_REFERENCE="fixture-image:immutable",
            SCAN_SCOPE="image:fixture:linux/amd64",
            HEALTH_ROOT=str(self.runner / "health"),
        )
        Path(self.environment["BASE_TRIVY_CACHE_DIR"]).mkdir()
        subprocess.run(
            [
                "tar",
                "-C",
                self.environment["BASE_TRIVY_CACHE_DIR"],
                "--strip-components=1",
                "-xzf",
                str(self.runner / "dependency-health-inputs/trivy-cache.tar.gz"),
            ],
            check=True,
            capture_output=True,
        )
        return outputs

    def events(self) -> list[dict[str, str]]:
        return [json.loads(line) for line in Path(self.environment["FAKE_DOCKER_TRACE"]).read_text().splitlines()]

    def assert_downloads(self, *images: str) -> None:
        downloads = [(event["download"], event["database"]) for event in self.events() if "download" in event]
        self.assertCountEqual(downloads, [(image, database) for image in images for database in DATABASES])

    def snapshot(self, *, vulnerable: bool) -> None:
        root = Path(self.environment["HEALTH_ROOT"]) / "candidate"
        root.mkdir(parents=True, exist_ok=True)
        (root / "trivy.json").write_text(json.dumps(report(vulnerable=vulnerable)))
        profile = json.loads((self.runner / "dependency-health-inputs/comparison-inputs.json").read_text())
        provenance = {
            "repository": self.environment["DEPENDENCY_HEALTH_REPOSITORY"],
            "source_commit": self.environment["SOURCE_COMMIT"],
            "baseline_commit": self.environment["BASELINE_COMMIT"],
            "producer": "trivy",
            "producer_version": profile["scanner"]["version"],
            "advisory_source": "trivy-db",
            "advisory_revision": profile["scanner"]["databases_sha256"],
            "scan_scope": self.environment["SCAN_SCOPE"],
            "scan_configuration_sha256": hashlib.sha256(
                (self.runner / "dependency-health-inputs/comparison-inputs.json").read_bytes()
            ).hexdigest(),
        }
        (root / "provenance.json").write_text(json.dumps(provenance))
        subprocess.run(
            [
                sys.executable,
                str(self.workspace / "scripts/image-dependency-health.py"),
                "snapshot",
                "--trivy-json",
                str(root / "trivy.json"),
                "--provenance",
                str(root / "provenance.json"),
                "--output",
                str(root / "snapshot.json"),
            ],
            check=True,
            capture_output=True,
        )

    def test_same_image_reuses_resolved_database_and_scans_candidate_once(self) -> None:
        outputs = self.resolve()
        profiles = self.runner / "dependency-health-inputs"
        inputs = json.loads((profiles / "comparison-inputs.json").read_text())
        candidate = json.loads((profiles / "candidate-inputs.json").read_text())
        self.assertIsNone(inputs["scanner"]["java_database_sha256"])
        self.assertEqual(candidate["scanner"]["java_database_sha256"], outputs["trivy_java_db_sha256"])
        self.assertEqual(inputs["python_versions"], {variant["series"]: variant["python_version"] for variant in VARIANTS})
        result = self.run_script(self.step("verify", "candidate_absolute"))
        self.assertEqual(result.returncode, 0, result.stderr)
        events = self.events()
        self.assert_downloads(self.image)
        self.assertEqual([event["scan"] for event in events if "scan" in event], [self.environment["IMAGE_REFERENCE"]])

    def test_java_baseline_and_candidate_use_the_same_resolved_profile(self) -> None:
        shutil.copy2(ROOT / ".github/workflows/build.yml", self.baseline_workflow)
        outputs = self.resolve()
        profiles = self.runner / "dependency-health-inputs"
        baseline = json.loads((profiles / "comparison-inputs.json").read_text())["scanner"]
        candidate = json.loads((profiles / "candidate-inputs.json").read_text())["scanner"]
        self.assertEqual(baseline, candidate)
        self.assertEqual(baseline["java_database_sha256"], outputs["trivy_java_db_sha256"])

    def test_down_mirror_moves_the_whole_build_to_the_next_mirror(self) -> None:
        def chosen() -> str:
            self.output.write_text("")
            result = self.run_script(self.step("resolve_inputs", "inputs"))
            self.assertEqual(result.returncode, 0, result.stderr)
            mirror = dict(line.split("=", 1) for line in self.output.read_text().splitlines())["ubuntu_mirror"]
            self.assertEqual([event["mirror"] for event in self.events() if "packages" in event][-1], mirror)
            return mirror

        preferred = chosen()
        self.environment["FAKE_DOWN_MIRROR"] = preferred
        fallback = chosen()
        self.assertTrue(fallback.startswith("https://"))
        self.assertNotEqual(fallback, preferred)

    def test_dependency_dates_follow_the_pin_across_runner_dates(self) -> None:
        first = self.resolve()
        self.environment["FAKE_NOW"] = "2025-02-02T23:45:01Z"
        self.output.write_text("")
        result = self.run_script(self.step("resolve_inputs", "inputs"))
        self.assertEqual(result.returncode, 0, result.stderr)
        second = dict(line.split("=", 1) for line in self.output.read_text().splitlines())
        self.assertEqual(first["apt_refresh_epoch"], second["apt_refresh_epoch"])
        self.assertEqual(first["resolver_cutoff"], second["resolver_cutoff"])
        self.assertEqual(second["apt_refresh_epoch"], "20250101T123456Z")
        self.assertEqual(second["resolver_cutoff"], "2024-12-31T12:00:00Z")

    def test_default_branch_publication_resolves_current_dependencies(self) -> None:
        self.environment.update(GITHUB_REF="refs/heads/main", BASELINE_COMMIT="")
        outputs = self.resolve()
        self.assertEqual(outputs["apt_refresh_epoch"], "20250201T012345Z")
        self.assertEqual(outputs["resolver_cutoff"], "2024-12-31T12:00:00Z")

    def test_pull_request_uses_the_effective_merged_pin(self) -> None:
        self.environment["FAKE_MERGED_REFRESH"] = "2025-01-02T00:00:00Z"
        outputs = self.resolve()
        self.assertEqual(outputs["apt_refresh_epoch"], "20250102T000000Z")

    def test_refresh_signal_requires_a_blocking_scan_evaluation(self) -> None:
        self.environment.update(GITHUB_REF="refs/heads/main", BASELINE_COMMIT="")
        outputs = self.resolve()
        self.environment.update(DEPENDENCY_REFRESH=outputs["dependency_refresh"], GITHUB_RUN_ATTEMPT="1")
        evaluation = Path(self.environment["HEALTH_ROOT"]) / "absolute.json"
        evaluation.parent.mkdir()
        for status, expected in (("fail", True), ("pass", False)):
            with self.subTest(status=status):
                evaluation.write_text(json.dumps({"status": status}))
                self.output.write_text("")
                result = self.run_script(self.step("verify", "dependency_refresh_request"))
                self.assertEqual(result.returncode, 0, result.stderr)
                signal = self.output.read_text().strip()
                self.assertEqual(bool(signal), expected)
                if expected:
                    self.assertIn(outputs["dependency_refresh"].replace("-", "").replace(":", ""), signal)

    def test_blocked_published_scan_preserves_the_dependency_refresh_signal(self) -> None:
        self.environment.update(GITHUB_REF="refs/heads/main", BASELINE_COMMIT="")
        outputs = self.resolve()
        evidence_root = self.runner / "published"
        platform_root = evidence_root / "amd64"
        platform_root.mkdir(parents=True)
        (platform_root / "trivy.json").write_text(json.dumps(report(vulnerable=True)))
        image = "ghcr.io/example/images"
        digest = "sha256:" + "a" * 64
        self.environment.update(
            DEPENDENCY_REFRESH=outputs["dependency_refresh"],
            EVIDENCE_ROOT=str(evidence_root),
            GITHUB_RUN_ATTEMPT="1",
            IMAGE_ROOT=image,
            MANIFEST_DIGEST=digest,
            ODOO_SOURCE_REV="b" * 40,
            SCAN_CONFIGURATION="",
            SCAN_OUTCOME="failure",
            VERIFY_IMAGE=f"{image}@{digest}",
        )
        enforce = self.step("verify", "published_absolute").replace("${{ matrix.target }}", "runtime")
        self.assertNotEqual(self.run_script(enforce).returncode, 0)
        evaluation = Path(self.environment["HEALTH_ROOT"]) / "absolute.json"
        self.assertEqual(json.loads(evaluation.read_text())["status"], "fail")
        self.output.write_text("")
        result = self.run_script(self.step("verify", "dependency_refresh_request"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(outputs["dependency_refresh"].replace("-", "").replace(":", ""), self.output.read_text())

    def test_python_change_requires_absolute_gate(self) -> None:
        self.environment.update(
            BASELINE_ROOT=str(self.baseline),
            ODOO_SERIES=VARIANTS[0]["series"],
            PYTHON_VERSION=VARIANTS[0]["python_version"],
        )
        for name in ("Dockerfile", ".github/workflows/build.yml", "scripts/scan-image-dependencies.sh"):
            for checkout in (self.baseline, self.workspace):
                target = checkout / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT / name, target)
        versions = [dict(variant) for variant in VARIANTS]
        configuration = self.baseline / "image-variants.json"
        configuration.write_text(json.dumps(versions))
        script = self.step("verify", "resolver_parity")
        passed = self.run_script(script)
        self.assertEqual(passed.returncode, 0, passed.stderr)
        outputs = dict(line.split("=", 1) for line in self.output.read_text().splitlines())
        self.assertEqual(outputs["comparison"], "true")
        major, minor, patch = versions[0]["python_version"].split(".")
        versions[0]["python_version"] = f"{major}.{minor}.{int(patch) + 1}"
        configuration.write_text(json.dumps(versions))
        self.output.write_text("")
        changed = self.run_script(script)
        self.assertEqual(changed.returncode, 0, changed.stderr)
        outputs = dict(line.split("=", 1) for line in self.output.read_text().splitlines())
        self.assertEqual(outputs["comparison"], "false")

    def test_changed_scanner_uses_its_own_bound_database_and_same_image(self) -> None:
        self.resolve(different_scanner=True)
        result = self.run_script(self.step("verify", "candidate_absolute"))
        self.assertEqual(result.returncode, 0, result.stderr)
        events = self.events()
        self.assert_downloads(self.environment["FAKE_BASE_IMAGE"], self.image)
        self.assertEqual(
            [event for event in events if "scan" in event], [{"scan": self.environment["IMAGE_REFERENCE"], "scanner": self.image}]
        )

    def test_matching_tooling_enforces_absolute_without_rescanning(self) -> None:
        self.resolve()
        self.environment["SCANNER_PARITY"] = "true"
        self.snapshot(vulnerable=False)
        passed = self.run_script(self.step("verify", "candidate_absolute"))
        self.assertEqual(passed.returncode, 0, passed.stderr)
        self.snapshot(vulnerable=True)
        result = self.run_script(self.step("verify", "candidate_absolute"))
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(any("scan" in event for event in self.events()))

    def test_head_evaluator_rejects_while_base_evaluator_passes(self) -> None:
        self.resolve()
        self.snapshot(vulnerable=False)
        self.environment.update(SCANNER_AVAILABLE="true", BASELINE_ROOT=str(self.baseline))
        base = self.run_script(self.step("verify", "trusted_absolute"))
        self.assertEqual(base.returncode, 0, base.stderr)
        self.environment["FAKE_SCAN_REPORT"] = json.dumps(report(vulnerable=True))
        head = self.run_script(self.step("verify", "candidate_absolute"))
        self.assertNotEqual(head.returncode, 0)

    def test_base_evaluator_rejects_while_head_evaluator_passes(self) -> None:
        self.resolve()
        self.snapshot(vulnerable=True)
        self.environment.update(SCANNER_AVAILABLE="true", BASELINE_ROOT=str(self.baseline))
        base = self.run_script(self.step("verify", "trusted_absolute"))
        self.assertNotEqual(base.returncode, 0)
        head = self.run_script(self.step("verify", "candidate_absolute"))
        self.assertEqual(head.returncode, 0, head.stderr)

    def test_changed_profile_fails_before_scan(self) -> None:
        self.resolve()
        (self.runner / "dependency-health-inputs/candidate-inputs.json").write_text("{}")
        result = self.run_script(self.step("verify", "candidate_absolute"))
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(any("scan" in event for event in self.events()))

    def test_changed_database_fails_before_scan(self) -> None:
        self.resolve()
        cache = Path(self.environment["BASE_TRIVY_CACHE_DIR"])
        for directory, filename in DATABASES.items():
            with self.subTest(database=directory):
                database = cache / directory / filename
                original = database.read_bytes()
                database.write_bytes(b"changed")
                result = self.run_script(self.step("verify", "candidate_absolute"))
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(any("scan" in event for event in self.events()))
                database.write_bytes(original)

    def test_changed_second_database_fails_before_scan(self) -> None:
        self.resolve(different_scanner=True)
        (self.runner / "trivy-candidate-cache/db/trivy.db").write_bytes(b"changed")
        subprocess.run(
            [
                "tar",
                "-C",
                str(self.runner),
                "-czf",
                str(self.runner / "dependency-health-inputs/candidate-trivy-cache.tar.gz"),
                "trivy-candidate-cache",
            ],
            check=True,
            capture_output=True,
        )
        result = self.run_script(self.step("verify", "candidate_absolute"))
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(any("scan" in event for event in self.events()))

    def test_ordinary_pr_cannot_skip_head_evaluator(self) -> None:
        self.environment["TRAIN_CANDIDATE"] = "false"
        self.resolve(different_scanner=True)
        result = self.run_script(self.step("verify", "candidate_absolute"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_downloads(self.environment["FAKE_BASE_IMAGE"], self.image)
        self.assertEqual(
            [event for event in self.events() if "scan" in event],
            [{"scan": self.environment["IMAGE_REFERENCE"], "scanner": self.image}],
        )
        self.environment["FAKE_SCAN_REPORT"] = json.dumps(report(vulnerable=True))
        self.assertNotEqual(self.run_script(self.step("verify", "candidate_absolute")).returncode, 0)


    def test_invalid_scanner_fails_before_resolving_packages(self) -> None:
        for key in ("FAKE_BASE_IMAGE", "TRIVY_IMAGE"):
            with self.subTest(scanner=key):
                original = self.environment[key]
                self.environment[key] = "not-an-immutable-scanner"
                result = self.run_script(self.step("resolve_inputs", "inputs"))
                self.environment[key] = original
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(Path(self.environment["FAKE_DOCKER_TRACE"]).exists())


if __name__ == "__main__":
    if sys.argv[1:2] == ["--fake-tool"]:
        raise SystemExit(fake_tool(sys.argv[2], sys.argv[3:]))
    unittest.main()
