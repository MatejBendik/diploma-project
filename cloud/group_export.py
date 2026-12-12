"""One row per Artifacts project, using the same result selection as the roster."""
import csv
from io import StringIO

from sqlalchemy import select

from .db import Run


COLUMNS = ('student_name', 'gitlab_id', 'group_id', 'group_name', 'path', 'web_url',
           'history_pending', 'activity_state', 'activity_phase', 'activity_run_id', 'preparation_issue',
           'run_id', 'profile', 'commit', 'outcome', 'created_at', 'started_at', 'finished_at')


def flatten(value, prefix=''):
    if isinstance(value, dict):
        for key, child in value.items():
            yield from flatten(child, f'{prefix}.{key}' if prefix else key)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from flatten(child, f'{prefix}[{index}]')
    else:
        yield prefix, value


def csv_cell(value):
    # Quoting alone does not prevent spreadsheet formulas in project-controlled text.
    if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')):
        return "'" + value
    return value


def group_csv(db, group, projects):
    ids = [p['latest_result']['id'] for p in projects if p['latest_result']]
    runs = {run.id: run for run in db.scalars(select(Run).where(Run.id.in_(ids)))}
    rows = []
    fields = set()
    for project in projects:
        activity = project['activity'] or {}
        row = {key: project[key] for key in ('student_name', 'gitlab_id', 'path', 'web_url', 'history_pending')}
        row.update(group_id=group['id'], group_name=group['name'], activity_state=activity.get('state'),
                   activity_phase=activity.get('phase'), activity_run_id=activity.get('run_id'),
                   preparation_issue=activity.get('issue'))
        if project['latest_result']:
            run = runs[project['latest_result']['id']]
            row.update(dict(flatten(run.result)))
            row.update(run_id=run.id, profile=run.profile, commit=run.commit, outcome=run.outcome)
            for key in ('created_at', 'started_at', 'finished_at'):
                timestamp = getattr(run, key)
                row[key] = timestamp.isoformat() if timestamp else None
        fields.update(row)
        rows.append(row)

    output = StringIO(newline='')
    writer = csv.DictWriter(output, fieldnames=[*COLUMNS, *sorted(fields.difference(COLUMNS))])
    writer.writeheader()
    for row in rows:
        writer.writerow({key: csv_cell(value) for key, value in row.items()})
    return output.getvalue()
