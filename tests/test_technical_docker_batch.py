from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from analysis.merge_technical_docker_batches import merge_batches
from analysis.run_technical_docker_batch import (
    completed_students,
    empty_rows,
    read_checkpoint_metadata,
    read_checkpoint_rows,
    remove_student_rows,
    write_json_atomic,
    write_outputs,
)


class TechnicalDockerBatchTests(unittest.TestCase):
    def test_checkpoint_round_trip_and_student_row_removal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            rows = empty_rows()
            rows["technical_project_units.csv"] = [
                {"student_id": "aaaaa", "unit_id": "aaaaa:root"},
                {"student_id": "bbbbb", "unit_id": "bbbbb:root"},
            ]
            write_outputs(output_dir, rows)

            loaded = read_checkpoint_rows(output_dir)
            self.assertEqual(len(loaded["technical_project_units.csv"]), 2)
            remove_student_rows(loaded, "aaaaa")
            self.assertEqual(
                [row["student_id"] for row in loaded["technical_project_units.csv"]],
                ["bbbbb"],
            )

    def test_completed_students_excludes_error_entries(self) -> None:
        metadata = {
            "students": [
                {"student_id": "aaaaa", "status": "completed"},
                {"student_id": "bbbbb", "status": "error"},
                {"student_id": "ccccc"},
            ]
        }
        self.assertEqual(completed_students(metadata), {"aaaaa", "ccccc"})

    def test_metadata_is_written_and_read_atomically(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            payload = {"students": [{"student_id": "aaaaa", "status": "completed"}]}
            write_json_atomic(output_dir / "docker_batch_metadata.json", payload)

            self.assertEqual(read_checkpoint_metadata(output_dir), payload)
            self.assertEqual(
                json.loads((output_dir / "docker_batch_metadata.json").read_text(encoding="utf-8")),
                payload,
            )

    def test_disjoint_batches_are_merged(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs = [root / "a", root / "b"]
            for input_dir, student_id in zip(inputs, ("aaaaa", "bbbbb"), strict=True):
                rows = empty_rows()
                rows["technical_artifact_summary.csv"] = [{"student_id": student_id}]
                write_outputs(input_dir, rows)
                write_json_atomic(
                    input_dir / "docker_batch_metadata.json",
                    {
                        "students": [
                            {
                                "student_id": student_id,
                                "status": "completed",
                                "duration_seconds": 1.5,
                            }
                        ]
                    },
                )

            rows, metadata = merge_batches(inputs)
            self.assertEqual(len(rows["technical_artifact_summary.csv"]), 2)
            self.assertEqual(metadata["completed_student_count"], 2)
            self.assertEqual(metadata["cumulative_student_duration_seconds"], 3.0)


if __name__ == "__main__":
    unittest.main()
