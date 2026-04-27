from __future__ import annotations

from pathlib import Path

from .analyze_artifacts import analyze_artifacts
from .build_reports import build_cross_case_report, build_readme_analysis, build_student_case_profiles
from .code_churn import build_communication_code_link_estimates, build_weekly_code_churn
from .extract_summaries import extract_summary_table
from .join_csvs import build_peer_eval_summary, build_self_report_join
from .localization import CSV_SCHEMAS, LANGUAGES, localize_rows
from .load_data import build_dataset_manifest, build_discovery_summary, build_student_week_availability
from .segment_communication import build_communication_episodes, build_student_communication_profiles
from .utils import discover_student_ids, write_csv, write_text


def main() -> None:
    project_root = Path(__file__).resolve().parent
    data_root = project_root.parent
    outputs = project_root / "outputs"
    outputs.mkdir(parents=True, exist_ok=True)

    student_ids = discover_student_ids(data_root)
    manifest_rows = build_dataset_manifest(data_root, student_ids)
    availability_rows = build_student_week_availability(data_root, manifest_rows, student_ids)
    summary_rows = extract_summary_table(data_root, manifest_rows)
    episode_rows = build_communication_episodes(data_root, manifest_rows)
    communication_profiles = build_student_communication_profiles(episode_rows)
    repo_metric_rows, project_stack_rows = analyze_artifacts(data_root, student_ids)
    weekly_code_churn_rows = build_weekly_code_churn(data_root, student_ids)
    communication_code_link_rows = build_communication_code_link_estimates(episode_rows, weekly_code_churn_rows)
    self_report_rows = build_self_report_join(data_root, student_ids)
    peer_eval_rows = build_peer_eval_summary(data_root, student_ids)

    csv_data = {
        "dataset_manifest.csv": manifest_rows,
        "student_week_availability.csv": availability_rows,
        "weekly_summary_table.csv": summary_rows,
        "communication_episodes.csv": episode_rows,
        "student_communication_profiles.csv": communication_profiles,
        "repo_metrics.csv": repo_metric_rows,
        "project_stack_summary.csv": project_stack_rows,
        "weekly_code_churn.csv": weekly_code_churn_rows,
        "communication_code_link_estimates.csv": communication_code_link_rows,
        "self_report_join.csv": self_report_rows,
        "peer_eval_summary.csv": peer_eval_rows,
    }

    for lang in LANGUAGES:
        lang_outputs = outputs / lang
        lang_outputs.mkdir(parents=True, exist_ok=True)

        for filename, fieldnames in CSV_SCHEMAS.items():
            localized_fieldnames, localized_rows = localize_rows(csv_data[filename], fieldnames, lang)
            write_csv(lang_outputs / filename, localized_rows, localized_fieldnames)

        write_text(
            lang_outputs / "student_case_profiles.md",
            build_student_case_profiles(
                summary_rows,
                episode_rows,
                communication_profiles,
                project_stack_rows,
                self_report_rows,
                peer_eval_rows,
                student_ids,
                lang=lang,
            ),
        )
        write_text(
            lang_outputs / "cross_case_report.md",
            build_cross_case_report(
                summary_rows,
                episode_rows,
                communication_profiles,
                project_stack_rows,
                self_report_rows,
                peer_eval_rows,
                student_ids,
                lang=lang,
            ),
        )
        write_text(
            lang_outputs / "README_ANALYSIS.md",
            build_readme_analysis(summary_rows, repo_metric_rows, self_report_rows, student_ids, lang=lang),
        )
        write_text(
            lang_outputs / "discovery_summary.txt",
            build_discovery_summary(
                manifest_rows,
                availability_rows,
                student_ids,
                self_report_rows=self_report_rows,
                peer_eval_rows=peer_eval_rows,
                lang=lang,
            ),
        )

    write_text(
        project_root / "README_ANALYSIS.md",
        build_readme_analysis(summary_rows, repo_metric_rows, self_report_rows, student_ids, lang="sk"),
    )

    discovery_summary = build_discovery_summary(
        manifest_rows,
        availability_rows,
        student_ids,
        self_report_rows=self_report_rows,
        peer_eval_rows=peer_eval_rows,
        lang="sk",
    )
    print(discovery_summary)


if __name__ == "__main__":
    main()
