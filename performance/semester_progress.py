"""Structured progress events for the cloud worker's private journal."""
import json
import os
from pathlib import Path
import re
import time

from .core import utc

DOCKER_STEP = re.compile(rb'^#[0-9]{1,6} (DONE|CACHED|ERROR|CANCELED)\b')


def load_phases(protocol, task):
    if task == 'soak':
        return [{'name': 'soak', 'rate': 1, 'seconds': protocol['soak_seconds']}]
    return [{'name': 'warmup', 'rate': 1, 'seconds': protocol['warmup_seconds']}, *(
        {'name': f'load_{rate}', 'rate': rate, 'seconds': protocol['stage_seconds']}
        for rate in protocol['rates']
    )]


def load_seconds(protocol, phases):
    return sum(phase['seconds'] + protocol['drain_seconds'] for phase in phases)


def readiness_phases(protocol):
    return [{'name': f'load_{rate}', 'rate': rate, 'seconds': protocol['stage_seconds']}
            for rate in protocol['rates']]


class Progress:
    def __init__(self, path, protocol, functional, automatic=False, readiness=False):
        self.path = path
        self.sequence = 0
        self.diagnostics = 0
        self.task = None
        self.attempt = None
        self.phase = 'preflight'
        self.steps = [(None, 'preflight'), (None, 'collecting')]
        self.timed = {}
        if not path:
            return
        tasks = ['preflight']
        if not functional:
            tasks.extend(f'stages-{index + 1}' for index in range(protocol['repetitions']))
            tasks.append('soak')
        for task in tasks:
            stages = ['configuration', 'build', 'startup', 'readiness']
            if task == 'preflight' and automatic:
                if readiness:
                    stages.append('functional')
                stages.append('idle')
                self.timed[task, 'idle'] = protocol['idle_seconds']
                if readiness:
                    stages.extend(['generator', 'load', 'recovery', 'recovery_check', 'database_probe'])
                    self.timed[task, 'load'] = load_seconds(protocol, readiness_phases(protocol))
                    self.timed[task, 'recovery'] = protocol['recovery_seconds']
            elif task == 'preflight':
                stages.append('functional')
            else:
                active = 'soak' if task == 'soak' else 'load'
                stages.extend(['idle', 'generator', active])
                self.timed[task, 'idle'] = protocol['idle_seconds']
                self.timed[task, active] = load_seconds(protocol, load_phases(protocol, task))
                if task == 'soak':
                    stages.extend(['recovery', 'recovery_check'])
                    self.timed[task, 'recovery'] = protocol['recovery_seconds']
            self.steps[-1:-1] = [(task, step) for step in (*stages, 'cleanup')]
        from .semester_config import digest
        self.emit('plan', protocol=digest({'progress': 2 if automatic else 1, 'protocol': protocol}),
                  planned_seconds=sum(self.timed.values()))

    @classmethod
    def from_env(cls, protocol, functional, automatic=False, readiness=False):
        path = os.getenv('PSI_SEMESTER_PROGRESS')
        return cls(Path(path) if path else None, protocol, functional, automatic, readiness)

    def emit(self, kind, **fields):
        if self.path:
            sequence = self.sequence + 1
            data = {'seq': sequence, 'at': utc(), 'kind': kind, **fields}
            with self.path.open('a', encoding='utf-8') as journal:
                journal.write(json.dumps(data, separators=(',', ':')) + '\n')
            self.sequence = sequence

    def stage(self, phase):
        self.phase = phase
        if self.path:
            key = self.task, phase
            index = self.steps.index(key)
            step = index + 1
            percent = 99 if phase == 'collecting' else 100 * step // (len(self.steps) + 1)
            self.emit('stage', phase=phase, task=self.task, attempt=self.attempt,
                      percent=percent,
                      next_percent=100 * (step + 1) // (len(self.steps) + 1),
                      duration_seconds=self.timed.get(key),
                      planned_before=sum(self.timed.get(item, 0) for item in self.steps[:index]))

    def diagnostic(self, code, value=None):
        if self.path and self.diagnostics < 500:
            self.emit('diagnostic', phase=self.phase, task=self.task, attempt=self.attempt,
                      code=code, value=value)
            self.diagnostics += 1

    def trial(self, status, failure_stage=None):
        phase = failure_stage if failure_stage in {'configuration', 'build', 'startup', 'readiness'} else self.phase
        self.emit('trial', phase=phase, task=self.task,
                  attempt=self.attempt, status=status)

    def build_line(self, line):
        match = DOCKER_STEP.match(line)
        if match:
            self.diagnostic('build_' + match[1].decode().lower())

    def service_log(self, text):
        # Ship counts of recognized problems. Submitted services control all their log text.
        markers = {'service_refused': 'connection refused', 'service_timeout': 'timed out',
                   'service_traceback': 'traceback (most recent call last)'}
        lines = text.lower().splitlines()
        for code, marker in markers.items():
            count = sum(marker in line for line in lines)
            if count:
                self.diagnostic(code, count)


def generator_started(metrics, offset, phase):
    """Find k6's first scenario marker without scanning the whole metrics file."""
    if not metrics.is_file():
        return offset, False
    with metrics.open('rb') as handle:
        handle.seek(offset)
        chunk = handle.read(64 * 1024)
    newline = chunk.rfind(b'\n')
    if newline < 0:
        return offset, False
    for line in chunk[:newline].splitlines():
        if b'phase_start_epoch' not in line:
            continue
        row = json.loads(line)
        if (row.get('type') == 'Point' and row.get('metric') == 'phase_start_epoch'
                and row['data'].get('tags', {}).get('scenario') == phase):
            return offset + newline + 1, True
    return offset + newline + 1, False
