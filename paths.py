"""Shared paths. Explicit CLI paths are relative to the working directory."""
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_DATA_ROOT = PROJECT_ROOT.parent
OUTPUT_ROOT = PROJECT_ROOT / "outputs"
RESULTS_ROOT = PROJECT_ROOT / "results"
WORK_ROOT = PROJECT_ROOT / ".work"


def data_root(value=None) -> Path:
    return Path(value).expanduser().resolve() if value is not None else DEFAULT_DATA_ROOT


def add_data_root(parser):
    parser.add_argument("--data-root", type=Path, default=DEFAULT_DATA_ROOT,
                        help="Directory containing anonymized_repos and the two input CSVs.")
