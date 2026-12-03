"""Validation for analysis inputs and the result projection sent across VMs."""
from copy import deepcopy
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from ..performance.semester_config import load_adapter
from ..performance.semester_report import LABELS, MINIMUM, SUPPLEMENTARY, compliance

SHA = re.compile(r'[a-f0-9]{40}(?:[a-f0-9]{24})?\Z')
SEGMENT = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_.-]*\Z')
Phase = Literal['source', 'preflight', 'configuration', 'build', 'startup', 'readiness', 'functional',
                'idle', 'generator', 'load', 'soak', 'recovery', 'recovery_check', 'database_probe', 'cleanup', 'collecting']
Stat = Annotated[float, Field(allow_inf_nan=False)]
Task = Annotated[str, Field(pattern=r'^(preflight|stages-[1-9][0-9]?|soak)$')]


def project_url(url, host, group=''):
    try:
        parsed = urlsplit(url.strip())
        segments = parsed.path.strip('/').removesuffix('.git').split('/')
        approved = group.split('/') if group else []
        valid = (parsed.scheme == 'https' and parsed.netloc.lower() == host
                 and not parsed.query and not parsed.fragment
                 and len(segments) >= 2
                 and '-' not in segments
                 and len(segments) > len(approved) and segments[:len(approved)] == approved
                 and all(SEGMENT.fullmatch(part) and not part.endswith('.') for part in segments))
    except ValueError:
        valid = False
    if not valid:
        raise ValueError('Vlož HTTPS odkaz na koreň projektu zo schválenej skupiny GitLabu.')
    path = '/'.join(segments)
    return f'https://{host}/{path}.git', path


def encode_adapter(settings, adapter):
    return settings.adapter_cipher.encrypt(json.dumps(adapter, ensure_ascii=False).encode()).decode()


def decode_adapter(settings, encrypted):
    return json.loads(settings.adapter_cipher.decrypt(encrypted.encode()))


def adapter_for_form(adapter):
    result = deepcopy(adapter)
    result['login']['users'] = []
    return result


def validate_adapter(adapter, discovery, scratch):
    data = json.dumps(adapter, allow_nan=False)
    if len(data.encode()) > 64 * 1024:
        raise ValueError('Adaptér môže mať najviac 64 KiB.')
    with TemporaryDirectory(dir=scratch) as directory:
        path = Path(directory) / 'adapter.json'
        path.write_text(data)
        adapter = load_adapter(path)
    validate_discovered_files(adapter, discovery)
    return adapter


def validate_discovered_files(adapter, discovery):
    available = set(discovery['compose_files'])
    compose = adapter['compose']
    if not set(compose['files']) <= available:
        raise ValueError('Vyber Compose súbory z pripraveného commitu.')
    examples = compose.get('env_files', [{'example': '.env.example', 'target': '.env'}])
    if any(item['example'] not in discovery['env_examples'] for item in examples):
        raise ValueError('Vyber ukážkový .env súbor z pripraveného commitu.')


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)


class Claim(Strict):
    free_bytes: int = Field(ge=0, le=2**63 - 1)


class JournalEvent(Strict):
    seq: int = Field(strict=True, ge=1, le=10_000)
    at: AwareDatetime


class AnalysisPlan(JournalEvent):
    kind: Literal['plan']
    protocol: str = Field(pattern=r'^[a-f0-9]{64}$')
    planned_seconds: float = Field(ge=0, le=18_000)


class StepEvent(JournalEvent):
    phase: Phase
    task: Task | None
    attempt: int | None = Field(ge=1, le=2)


class StageEvent(StepEvent):
    kind: Literal['stage']
    percent: int = Field(ge=0, le=99)
    next_percent: int = Field(ge=0, le=100)
    duration_seconds: float | None = Field(gt=0, le=18_000)
    planned_before: float = Field(ge=0, le=18_000)


class TrialEvent(StepEvent):
    kind: Literal['trial']
    status: Literal['completed', 'failed', 'invalid', 'unsupported', 'blocked', 'interrupted']


class DiagnosticEvent(StepEvent):
    kind: Literal['diagnostic']
    code: Literal['build_done', 'build_cached', 'build_error', 'build_canceled', 'build_timeout',
                  'build_exit', 'service_refused', 'service_timeout', 'service_traceback',
                  'service_oom', 'service_exit', 'k6_exit', 'k6_setup_http_429', 'k6_setup_timeouts',
                  'k6_http_429', 'k6_http_5xx', 'k6_timeouts']
    value: int | None = Field(strict=True, ge=-255, le=100_000_000)


Event = Annotated[AnalysisPlan | StageEvent | TrialEvent | DiagnosticEvent, Field(discriminator='kind')]


class Heartbeat(Claim):
    phase: Phase | None = None
    events: list[Event] = Field(default_factory=list, max_length=40)


class Criterion(Strict):
    status: Literal['passed', 'failed', 'not_verified', 'invalid']
    reason: str = Field(max_length=500)
    evidence: list[str] = Field(default_factory=list, max_length=12)


class Measurement(Strict):
    phase: str = Field(max_length=60)
    status: str = Field(max_length=24)
    requested_rps: Stat | None = None
    successful_rps: Stat | None = None
    achieved_rps: Stat | None = None
    duration_seconds: Stat | None = None
    latency_median_ms: Stat | None = None
    latency_p95_ms: Stat | None = None
    successes: int | None = None
    http_429: int | None = None
    http_5xx: int | None = None
    content_errors: int | None = None
    other_http_errors: int | None = None
    timeouts: int | None = None
    requests: int | None = None
    errors: int | None = None
    error_rate: Stat | None = None
    dropped_iterations: int | None = None
    http_received_bytes: int | None = None
    http_sent_bytes: int | None = None
    quality_reasons: list[str] = Field(default_factory=list, max_length=30)


class Resource(Strict):
    phase: str = Field(max_length=60)
    role: str = Field(max_length=160)
    cpu_percent_mean: Stat | None = None
    cpu_percent_max: Stat | None = None
    cpu_seconds_delta: Stat | None = None
    working_set_bytes_mean: Stat | None = None
    working_set_bytes_max: Stat | None = None
    rx_bytes_delta: Stat | None = None
    tx_bytes_delta: Stat | None = None
    sample_count: int | None = None
    telemetry_errors: int | None = None


class Trial(Strict):
    task: str = Field(max_length=32)
    attempt: int = Field(ge=1, le=10)
    elapsed_seconds: Stat
    build_seconds: Stat | None = None
    startup_seconds: Stat | None = None
    measurement_seconds: Stat | None = None
    status: str = Field(max_length=24)
    failure_stage: str | None = Field(default=None, max_length=32)
    load_target: str | None = Field(default=None, max_length=100)
    load_issue: str | None = Field(default=None, max_length=180)
    phases: list[Measurement] = Field(max_length=24)
    resources: list[Resource] = Field(max_length=400)


class Environment(Strict):
    python: str | None = None
    platform: str | None = None
    architecture: str | None = None
    docker_version: str | None = None
    compose_version: str | None = None
    cgroup_version: str | None = None
    docker_cpus: int | None = None
    docker_memory_bytes: int | None = None


class Result(Strict):
    schema_version: Literal[1]
    commit: str = Field(pattern=r'^[a-f0-9]{40}(?:[a-f0-9]{24})?$')
    analyzer_version: str = Field(min_length=1, max_length=128)
    fingerprint: str = Field(min_length=1, max_length=128)
    outcome: Literal['prepared', 'completed', 'failed', 'unsupported', 'invalid', 'blocked']
    quick: bool
    processing_seconds: Stat
    criteria: dict[str, Criterion]
    trials: list[Trial] = Field(max_length=16)
    environment: Environment

    def for_storage(self, fixture):
        if self.criteria.keys() != (MINIMUM | SUPPLEMENTARY).keys():
            raise ValueError('Karta nemá úplnú sadu kritérií analyzátora.')
        card = self.model_dump(mode='json')
        card['compliance'] = compliance(card['criteria'], not fixture and not self.quick)
        for key, title in (MINIMUM | SUPPLEMENTARY).items():
            item = card['criteria'][key]
            item['label'] = title
            item['status_label'] = LABELS[item['status']]
        return card


class WorkerFailure(Strict):
    code: Literal['source', 'interrupted', 'runner', 'timeout', 'disk']
