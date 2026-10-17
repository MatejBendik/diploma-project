from __future__ import annotations

import tempfile
import unittest
import shutil
import os
import sys
from pathlib import Path

from analysis.technical_artifact_analysis import (
    _docker_row_to_execution_row,
    _run_runtime_smoke,
    analyze_technical_artifacts,
    build_container_execution_specs,
    discover_technical_project_units,
    security_finding_rows,
    technical_execution_backend,
)


class TechnicalArtifactAnalysisTests(unittest.TestCase):
    def test_detects_node_project_and_ignores_node_modules(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifacts = root / "anonymized_repos" / "abcde" / "artifacts"
            app = artifacts / "frontend"
            vendored = app / "node_modules" / "left-pad"
            app.mkdir(parents=True)
            vendored.mkdir(parents=True)
            (app / "package.json").write_text(
                '{"scripts":{"build":"vite build","test":"vitest","lint":"eslint ."},"dependencies":{"react":"latest"}}',
                encoding="utf-8",
            )
            (app / "package-lock.json").write_text("{}", encoding="utf-8")
            (vendored / "package.json").write_text('{"name":"left-pad"}', encoding="utf-8")

            units = discover_technical_project_units(root, ["abcde"])

        self.assertEqual(len(units), 1)
        self.assertEqual(units[0].ecosystem, "node")
        self.assertEqual(units[0].package_manager, "npm")
        self.assertEqual(units[0].has_build_config, "yes")
        self.assertEqual(units[0].has_test_config, "yes")
        self.assertEqual(units[0].has_lint_config, "yes")

    def test_detects_dockerfile_and_compose_markers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app = root / "anonymized_repos" / "abcde" / "artifacts" / "backend"
            app.mkdir(parents=True)
            (app / "requirements.txt").write_text("Django>=5\n", encoding="utf-8")
            (app / "Dockerfile").write_text("FROM python:3.12-slim\n", encoding="utf-8")
            (app / "docker-compose.yml").write_text("services:\n  app:\n    build: .\n", encoding="utf-8")

            units = discover_technical_project_units(root, ["abcde"])

        self.assertEqual(len(units), 1)
        self.assertEqual(units[0].dockerfile_present, "yes")
        self.assertEqual(units[0].docker_compose_present, "yes")
        self.assertEqual(units[0].dockerfile_paths, ("Dockerfile",))
        self.assertEqual(units[0].docker_compose_paths, ("docker-compose.yml",))

    def test_detects_python_project_and_static_summary_without_execution(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app = root / "anonymized_repos" / "abcde" / "artifacts"
            app.mkdir(parents=True)
            (app / "requirements.txt").write_text("Django>=5\n", encoding="utf-8")
            (app / "manage.py").write_text("print('ok')\n", encoding="utf-8")
            (app / "tests.py").write_text("def test_example():\n    assert True\n", encoding="utf-8")

            old_docker = os.environ.pop("PSI_TECH_DOCKER", None)
            unit_rows, execution_rows, _docker_rows, _matrix_rows, quality_rows, distribution_rows, security_rows, summary_rows, _report = analyze_technical_artifacts(
                root,
                ["abcde"],
                run_execution=False,
            )
            if old_docker is not None:
                os.environ["PSI_TECH_DOCKER"] = old_docker

        self.assertEqual(unit_rows[0]["ecosystem"], "python")
        self.assertEqual(unit_rows[0]["execution_attempted"], "no")
        self.assertEqual(execution_rows[0]["failure_category"], "execution_disabled")
        self.assertEqual(quality_rows[0]["test_file_count"], 1)
        self.assertTrue(any(row["metric_type"] == "file_loc" for row in distribution_rows))
        self.assertEqual(security_rows, [])
        self.assertEqual(summary_rows[0]["detected_unit_count"], 1)

    def test_python_container_specs_include_compileall_without_manage_py(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app = root / "anonymized_repos" / "abcde" / "artifacts"
            app.mkdir(parents=True)
            (app / "requirements.txt").write_text("requests>=2\n", encoding="utf-8")
            (app / "app.py").write_text("print('ok')\n", encoding="utf-8")

            unit = discover_technical_project_units(root, ["abcde"])[0]
            specs = build_container_execution_specs(unit, app)

        self.assertIn(("install", "python -m pip install -r requirements.txt"), [(spec.step, spec.shell_command) for spec in specs])
        self.assertIn(("build", "python -m compileall -q ."), [(spec.step, spec.shell_command) for spec in specs])

    def test_docker_row_maps_to_execution_row_shape(self) -> None:
        row = {
            "student_id": "abcde",
            "unit_id": "abcde-01-root",
            "project_root": "anonymized_repos/abcde/artifacts",
            "ecosystem": "node",
            "strategy": "container_matrix",
            "environment": "node20",
            "image": "node:20-bookworm",
            "step": "build",
            "command": "docker run ...",
            "status": "success",
            "exit_code": 0,
            "duration_seconds": 1.2,
            "failure_category": "none",
            "stdout_tail": "ok",
            "stderr_tail": "",
        }

        mapped = _docker_row_to_execution_row(row)

        self.assertNotIn("environment", mapped)
        self.assertEqual(mapped["step"], "build")
        self.assertEqual(mapped["status"], "success")

    def test_execution_backend_env_switch(self) -> None:
        old_backend = os.environ.get("PSI_TECH_EXECUTION_BACKEND")
        old_execution = os.environ.get("PSI_TECH_EXECUTION")
        try:
            os.environ["PSI_TECH_EXECUTION_BACKEND"] = "docker"
            os.environ.pop("PSI_TECH_EXECUTION", None)
            self.assertEqual(technical_execution_backend(), "docker")
            os.environ["PSI_TECH_EXECUTION"] = "0"
            self.assertEqual(technical_execution_backend(), "none")
        finally:
            if old_backend is None:
                os.environ.pop("PSI_TECH_EXECUTION_BACKEND", None)
            else:
                os.environ["PSI_TECH_EXECUTION_BACKEND"] = old_backend
            if old_execution is None:
                os.environ.pop("PSI_TECH_EXECUTION", None)
            else:
                os.environ["PSI_TECH_EXECUTION"] = old_execution

    def test_security_scan_redacts_secret_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifacts = root / "anonymized_repos" / "abcde" / "artifacts"
            artifacts.mkdir(parents=True)
            (artifacts / "package.json").write_text('{"scripts":{}}', encoding="utf-8")
            (artifacts / ".env").write_text("PASSWORD=super-secret-value\n", encoding="utf-8")
            (artifacts / "config.ts").write_text('const password = "super-secret-value";\n', encoding="utf-8")

            units = discover_technical_project_units(root, ["abcde"])
            rows = security_finding_rows(units, root)

        evidence = " ".join(str(row["redacted_evidence"]) for row in rows)
        self.assertIn("<redacted>", evidence)
        self.assertNotIn("super-secret-value", evidence)
        self.assertTrue(any(row["finding_type"] == "dotenv_present" for row in rows))

    @unittest.skipIf(shutil.which("npm") is None, "npm is not available")
    def test_node_execution_records_successful_build(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app = root / "anonymized_repos" / "abcde" / "artifacts" / "frontend"
            app.mkdir(parents=True)
            (app / "package.json").write_text(
                '{"scripts":{"build":"node -e \\"process.exit(0)\\""}}',
                encoding="utf-8",
            )

            old_docker = os.environ.pop("PSI_TECH_DOCKER", None)
            _unit_rows, execution_rows, _docker_rows, _matrix_rows, _quality_rows, _distribution_rows, _security_rows, _summary_rows, _report = analyze_technical_artifacts(
                root,
                ["abcde"],
                run_execution=True,
            )
            if old_docker is not None:
                os.environ["PSI_TECH_DOCKER"] = old_docker

        build_rows = [row for row in execution_rows if row["step"] == "build"]
        self.assertEqual(len(build_rows), 1)
        self.assertEqual(build_rows[0]["status"], "success")

    def test_runtime_smoke_long_running_process_is_success_and_cleanup_safe(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = _run_runtime_smoke(
                (sys.executable, "-c", "import time; print('ready', flush=True); time.sleep(30)"),
                Path(tmp),
                timeout_seconds=1,
            )

        self.assertEqual(result["status"], "success")
        self.assertEqual(result["failure_category"], "none")
        self.assertIn("ready", result["stdout_tail"])


if __name__ == "__main__":
    unittest.main()
