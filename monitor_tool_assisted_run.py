from __future__ import annotations

import argparse
import shutil
import subprocess
import time
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Guard long-running tool-assisted validation workers.")
    parser.add_argument("--sessions", nargs="+", required=True)
    parser.add_argument("--log", required=True)
    parser.add_argument("--interval", type=int, default=300)
    parser.add_argument("--min-free-gib", type=float, default=12)
    parser.add_argument("--docker-failure-limit", type=int, default=3)
    return parser.parse_args()


def command_ok(command: list[str], timeout: int = 30) -> bool:
    try:
        return subprocess.run(
            command,
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
        ).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def append_log(path: Path, message: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n")


def interrupt_sessions(sessions: list[str], log_path: Path) -> None:
    active = [session for session in sessions if command_ok(["tmux", "has-session", "-t", session], 5)]
    for session in active:
        subprocess.run(
            ["tmux", "send-keys", "-t", session, "C-c"],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        append_log(log_path, f"sent_interrupt session={session}")


def main() -> None:
    args = parse_args()
    log_path = Path(args.log).resolve()
    disk_path = Path("/System/Volumes/Data")
    minimum_bytes = int(max(1, args.min_free_gib) * 1024**3)
    docker_failures = 0
    append_log(log_path, f"guard_started sessions={','.join(args.sessions)} min_free_gib={args.min_free_gib}")

    while True:
        active = [
            session for session in args.sessions if command_ok(["tmux", "has-session", "-t", session], 5)
        ]
        if not active:
            append_log(log_path, "guard_finished no_active_workers")
            return

        free_bytes = shutil.disk_usage(disk_path).free
        docker_ok = command_ok(["docker", "info"], 30)
        docker_failures = 0 if docker_ok else docker_failures + 1
        append_log(
            log_path,
            f"healthy={free_bytes >= minimum_bytes and docker_failures < args.docker_failure_limit} "
            f"active={','.join(active)} free_gib={free_bytes / 1024**3:.1f} "
            f"docker_ok={docker_ok} consecutive_docker_failures={docker_failures}",
        )

        if free_bytes < minimum_bytes:
            append_log(log_path, "critical reason=low_disk interrupting_workers")
            interrupt_sessions(active, log_path)
            raise SystemExit(2)
        if docker_failures >= args.docker_failure_limit:
            append_log(log_path, "critical reason=docker_unavailable interrupting_workers")
            interrupt_sessions(active, log_path)
            raise SystemExit(3)
        time.sleep(max(30, args.interval))


if __name__ == "__main__":
    main()
