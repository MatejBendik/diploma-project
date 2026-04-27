from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path

from .normalize_files import discover_student_files
from .utils import detect_candidate_project_roots, serialize_list


def build_dataset_manifest(root: Path, student_ids: tuple[str, ...]) -> list[dict[str, object]]:
    return discover_student_files(root, student_ids)


def build_student_week_availability(
    root: Path,
    manifest_rows: list[dict[str, object]],
    student_ids: tuple[str, ...],
) -> list[dict[str, object]]:
    grouped: dict[tuple[str, int], list[dict[str, object]]] = defaultdict(list)
    for row in manifest_rows:
        week = row.get("week")
        if isinstance(week, int):
            grouped[(str(row["student_id"]), week)].append(row)

    availability_rows: list[dict[str, object]] = []
    for student_id in student_ids:
        artifact_root = root / "anonymized_repos" / student_id / "artifacts"
        repo_roots = detect_candidate_project_roots(artifact_root)
        for week in range(1, 13):
            week_rows = grouped.get((student_id, week), [])
            role_counts = Counter(str(row["normalized_role"]) for row in week_rows)
            summary_paths = [str(row["original_path"]) for row in week_rows if row["normalized_role"] == "summary"]
            communication_paths = [
                str(row["original_path"]) for row in week_rows if row["normalized_role"] == "communication"
            ]
            supplementary_paths = [
                str(row["original_path"]) for row in week_rows if row["normalized_role"] == "supplementary"
            ]
            image_paths = [str(row["original_path"]) for row in week_rows if row["normalized_role"] == "image"]
            availability_rows.append(
                {
                    "student_id": student_id,
                    "week": week,
                    "week_present": "yes" if week_rows else "no",
                    "summary_file_count": role_counts.get("summary", 0),
                    "communication_file_count": role_counts.get("communication", 0),
                    "supplementary_file_count": role_counts.get("supplementary", 0),
                    "image_file_count": role_counts.get("image", 0),
                    "other_file_count": role_counts.get("other", 0),
                    "primary_summary_paths": serialize_list(summary_paths),
                    "primary_communication_paths": serialize_list(communication_paths),
                    "supplementary_paths": serialize_list(supplementary_paths),
                    "image_paths": serialize_list(image_paths),
                    "artifact_root": artifact_root.relative_to(root).as_posix() if artifact_root.exists() else "",
                    "possible_repo_roots": serialize_list(path.relative_to(root).as_posix() for path in repo_roots),
                }
            )
    return availability_rows


def build_discovery_summary(
    manifest_rows: list[dict[str, object]],
    availability_rows: list[dict[str, object]],
    student_ids: tuple[str, ...],
    self_report_rows: list[dict[str, object]] | None = None,
    peer_eval_rows: list[dict[str, object]] | None = None,
    lang: str = "en",
) -> str:
    files_by_student = Counter(str(row["student_id"]) for row in manifest_rows)
    role_counts = Counter(str(row["normalized_role"]) for row in manifest_rows)
    weeks_present = {
        student_id: sum(1 for row in availability_rows if row["student_id"] == student_id and row["week_present"] == "yes")
        for student_id in student_ids
    }
    self_report_found = 0
    if self_report_rows:
        self_report_found = sum(1 for row in self_report_rows if row.get("self_report_found") == "yes")
    peer_counts = {}
    if peer_eval_rows:
        peer_counts = {str(row["student_id"]): int(row.get("number_of_peer_reviews") or 0) for row in peer_eval_rows}

    if lang == "sk":
        lines = [
            "Strucny discovery summary pre celu anonymizovanu kohortu",
            f"- Pocet analyzovanych studentov: {len(student_ids)}",
            f"- Analyzovani studenti: {', '.join(student_ids)}",
            f"- Riadky v manifeste: {len(manifest_rows)}",
            (
                "- Pocty podla roly: "
                f"sumare={role_counts.get('summary', 0)}, "
                f"komunikacie={role_counts.get('communication', 0)}, "
                f"doplnky={role_counts.get('supplementary', 0)}, "
                f"artifakty={role_counts.get('artifact', 0)}, "
                f"repo_meta={role_counts.get('repo-meta', 0)}, "
                f"obrazky={role_counts.get('image', 0)}"
            ),
        ]
    else:
        lines = [
            "Discovery summary for the full anonymized cohort",
            f"- Number of analyzed students: {len(student_ids)}",
            f"- Students analyzed: {', '.join(student_ids)}",
            f"- Manifest rows: {len(manifest_rows)}",
            f"- Role counts: summaries={role_counts.get('summary', 0)}, communications={role_counts.get('communication', 0)}, supplementary={role_counts.get('supplementary', 0)}, artifacts={role_counts.get('artifact', 0)}, repo-meta={role_counts.get('repo-meta', 0)}, images={role_counts.get('image', 0)}",
        ]
    for student_id in student_ids:
        peer_label = ""
        if peer_counts:
            peer_label = (
                f", peer review={peer_counts.get(student_id, 0)}"
                if lang == "en"
                else f", peer_review={peer_counts.get(student_id, 0)}"
            )
        if lang == "sk":
            lines.append(
                f"- {student_id}: subory={files_by_student.get(student_id, 0)}, pritomne_tyzdne={weeks_present.get(student_id, 0)}/12{peer_label}"
            )
        else:
            lines.append(
                f"- {student_id}: files={files_by_student.get(student_id, 0)}, weeks present={weeks_present.get(student_id, 0)}/12{peer_label}"
            )
    if self_report_rows is not None:
        if lang == "sk":
            lines.append(f"- Zhody so self-report CSV: {self_report_found}/{len(student_ids)}")
        else:
            lines.append(f"- Self-report matches: {self_report_found}/{len(student_ids)}")
    return "\n".join(lines)
