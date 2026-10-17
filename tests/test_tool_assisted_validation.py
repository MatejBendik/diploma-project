from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from analysis.merge_tool_assisted_validations import merge_shards
from analysis.run_tool_assisted_validation import partition_units
from analysis.tool_assisted_validation import (
    ValidationConfig,
    ValidationUnit,
    cnb_build_command,
    dotnet_publish_command,
    parse_zap_alerts,
    probe_http,
    risk_counts,
    select_dotnet_project,
    validate_unit,
)


class ToolAssistedValidationTests(unittest.TestCase):
    def test_weighted_shards_are_disjoint_complete_and_balanced(self) -> None:
        units = [
            ValidationUnit("abcde", f"unit-java-{index}", Path("."), "repo", "java-maven")
            for index in range(4)
        ] + [
            ValidationUnit("abcde", f"unit-node-{index}", Path("."), "repo", "node")
            for index in range(8)
        ]

        first, loads = partition_units(units, 2, 1)
        second, _ = partition_units(units, 2, 2)

        first_ids = {unit.unit_id for unit in first}
        second_ids = {unit.unit_id for unit in second}
        self.assertFalse(first_ids & second_ids)
        self.assertEqual(first_ids | second_ids, {unit.unit_id for unit in units})
        self.assertLessEqual(abs(loads[0] - loads[1]), 5)

    def test_merge_shards_rejects_duplicate_units(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("a", "b"):
                checkpoint_dir = root / name / "checkpoints"
                checkpoint_dir.mkdir(parents=True)
                (checkpoint_dir / "same.json").write_text(
                    json.dumps(
                        {
                            "status": "completed",
                            "unit_id": "same",
                            "summary": {"unit_id": "same"},
                            "steps": [],
                            "alerts": [],
                        }
                    ),
                    encoding="utf-8",
                )

            with self.assertRaises(ValueError):
                merge_shards([root / "a", root / "b"])

    def test_cnb_command_uses_paketo_and_exports_reports(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = ValidationConfig(output_dir=root)
            unit = ValidationUnit("abcde", "abcde-01-root", root, "repo", "node")
            command = cnb_build_command(unit, root, "psi-validation/test:cnb", config, root / "reports", root / "cache")

        self.assertEqual(command[:2], ["pack", "build"])
        self.assertIn("paketobuildpacks/builder-jammy-base:latest", command)
        self.assertIn("paketo-buildpacks/nodejs", command)
        self.assertIn("--sbom-output-dir", command)
        self.assertIn("--report-output-dir", command)

    def test_cnb_command_selects_buildpack_from_detected_ecosystem(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = ValidationConfig(output_dir=root)
            expected = {
                "node": "paketo-buildpacks/nodejs",
                "python": "paketo-buildpacks/python",
                "java-maven": "paketo-buildpacks/java",
            }
            for ecosystem, buildpack in expected.items():
                unit = ValidationUnit("abcde", f"abcde-{ecosystem}", root, "repo", ecosystem)
                command = cnb_build_command(
                    unit, root, "psi-validation/test:cnb", config, root / "reports", root / "cache"
                )
                self.assertEqual(command[command.index("--buildpack") + 1], buildpack)

    def test_dotnet_publish_uses_archive_without_docker_socket(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / "Web.csproj"
            project.write_text('<Project Sdk="Microsoft.NET.Sdk.Web" />', encoding="utf-8")
            config = ValidationConfig(output_dir=root)
            command = dotnet_publish_command(root, project, "psi-validation/web", "dotnet", root / "out", root / "nuget", config)

        rendered = " ".join(command)
        self.assertIn("/t:PublishContainer", rendered)
        self.assertIn("ContainerArchiveOutputPath=/output/image.tar.gz", rendered)
        self.assertNotIn("docker.sock", rendered)

    def test_select_dotnet_project_prefers_web_and_ignores_tests(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "App.Tests.csproj").write_text('<Project Sdk="Microsoft.NET.Sdk" />', encoding="utf-8")
            web = root / "Web.csproj"
            web.write_text('<Project Sdk="Microsoft.NET.Sdk.Web" />', encoding="utf-8")
            selected = select_dotnet_project(root)

        self.assertEqual(selected, web)

    def test_parse_zap_alerts_exports_aggregated_metadata_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "report.json"
            report.write_text(
                json.dumps(
                    {
                        "site": [
                            {
                                "alerts": [
                                    {
                                        "pluginid": "10020",
                                        "alert": "Missing Header",
                                        "riskcode": "2",
                                        "riskdesc": "Medium (High)",
                                        "confidence": "3",
                                        "instances": [{"uri": "http://private/path"}],
                                        "cweid": "1021",
                                        "wascid": "15",
                                    }
                                ]
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            unit = ValidationUnit("abcde", "abcde-01-root", Path(tmp), "repo", "node")
            alerts = parse_zap_alerts(report, unit)

        self.assertEqual(alerts[0]["plugin_id"], "10020")
        self.assertEqual(alerts[0]["instance_count"], 1)
        self.assertNotIn("uri", alerts[0])

    def test_risk_counts_do_not_confuse_confidence_with_risk(self) -> None:
        alerts = [
            {"risk_code": "2", "risk_description": "Medium (High)"},
            {"risk_code": "1", "risk_description": "Low (Medium)"},
            {"risk_code": "3", "risk_description": "High (Low)"},
        ]

        self.assertEqual(risk_counts(alerts), (1, 1, 1))

    def test_http_probe_accepts_any_real_http_status(self) -> None:
        def fake_runner(command, timeout, cwd):
            port = int(str(command[-1]).split(":")[-1].rstrip("/"))
            code = "404" if port == 3000 else "000"
            return {
                "status": "success" if code != "000" else "failed",
                "exit_code": 0 if code != "000" else 7,
                "duration_seconds": 0.01,
                "stdout": code,
                "stderr": "",
                "stdout_tail": code,
                "stderr_tail": "",
            }

        port, status, results, commands = probe_http(
            "app", "network", [3000], "curl:test", wait_seconds=1, runner=fake_runner
        )

        self.assertEqual((port, status), (3000, 404))
        self.assertEqual(len(results), 1)
        self.assertEqual(len(commands), 1)

    def test_unsupported_ecosystem_is_recorded_without_commands(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            unit = ValidationUnit("abcde", "abcde-01-root", root, "repo", "docker-compose")
            summary, steps, alerts = validate_unit(unit, ValidationConfig(output_dir=root), "network")

        self.assertEqual(summary["eligible"], "no")
        self.assertEqual(summary["strategy"], "unsupported")
        self.assertEqual(steps, [])
        self.assertEqual(alerts, [])


if __name__ == "__main__":
    unittest.main()
