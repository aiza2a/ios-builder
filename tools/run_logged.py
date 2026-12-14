#!/usr/bin/env python3
"""Run a command, save full output to a log file, and stream key progress live."""

from __future__ import annotations

import argparse
import os
import queue
import re
import subprocess
import sys
import threading
import time
from typing import Iterable

PROGRESS_RE = re.compile(
    r"=== |Regression scope:|Test destination:|Testing started|"
    r"Test Suite '.*' (started|passed|failed)|"
    r"Test Case '.*' failed|"
    r"Executed \d+ tests|"
    r"\*\* TEST (SUCCEEDED|FAILED) \*\*|"
    r"\*\* BUILD (SUCCEEDED|FAILED) \*\*|"
    r"\*\* ARCHIVE (SUCCEEDED|FAILED) \*\*|"
    r"^\s*\d+\s+passed;\s+\d+\s+failed|"
    r"regression failure:|"
    r":\d+:\d*:\s*(error|fatal error):|"
    r"Fatal error:|error: -\[|"
    r"^##\[(error|warning)\]"
)


def should_echo_line(line: str) -> bool:
    """Return True for milestone, suite, or failure lines worth streaming live."""
    stripped = line.rstrip("\r\n")
    if not stripped:
        return False
    return PROGRESS_RE.search(stripped) is not None


def format_elapsed(seconds: float) -> str:
    total = max(0, int(seconds))
    mins, secs = divmod(total, 60)
    return f"{mins}m{secs:02d}s"


def stream_command(
    command: list[str],
    log_path: str,
    heartbeat_seconds: float = 45.0,
    use_shell: bool = False,
) -> int:
    """Execute command, write full output to log_path, and emit filtered progress."""
    parent = os.path.dirname(os.path.abspath(log_path))
    if parent:
        os.makedirs(parent, exist_ok=True)

    start_monotonic = time.monotonic()
    last_echo_monotonic = start_monotonic
    line_count = 0

    popen_cmd: str | list[str]
    if use_shell:
        popen_cmd = " ".join(command)
    else:
        popen_cmd = command

    proc = subprocess.Popen(
        popen_cmd,
        shell=use_shell,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        bufsize=1,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    assert proc.stdout is not None
    q: queue.Queue[str | None] = queue.Queue()

    def reader() -> None:
        assert proc.stdout is not None
        try:
            for line in proc.stdout:
                q.put(line)
        finally:
            q.put(None)

    thread = threading.Thread(target=reader, daemon=True)
    thread.start()

    with open(log_path, "w", encoding="utf-8", buffering=1) as log_file:
        while True:
            try:
                item = q.get(timeout=min(5.0, max(0.2, heartbeat_seconds)))
            except queue.Empty:
                now = time.monotonic()
                if heartbeat_seconds > 0 and now - last_echo_monotonic >= heartbeat_seconds:
                    ts = time.strftime("%H:%M:%S")
                    elapsed = format_elapsed(now - start_monotonic)
                    print(
                        f"[{ts}] ... still running ({elapsed} elapsed, {line_count} log lines)",
                        flush=True,
                    )
                    last_echo_monotonic = now
                if proc.poll() is not None and not thread.is_alive():
                    break
                continue

            if item is None:
                break

            log_file.write(item)
            line_count += 1
            if should_echo_line(item):
                ts = time.strftime("%H:%M:%S")
                print(f"[{ts}] {item.rstrip()}", flush=True)
                last_echo_monotonic = time.monotonic()

    thread.join(timeout=5.0)
    return proc.wait()


def parse_args(argv: Iterable[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run command with full log + live progress.")
    parser.add_argument("--log", required=True, help="Path to write full unbuffered log")
    parser.add_argument("--shell", action="store_true", help="Run command through shell")
    parser.add_argument(
        "--heartbeat",
        type=float,
        default=45.0,
        help="Seconds of silence before printing a heartbeat line",
    )
    parser.add_argument("command", nargs=argparse.REMAINDER, help="Command to execute")
    ns = parser.parse_args(list(argv))
    if ns.command and ns.command[0] == "--":
        ns.command = ns.command[1:]
    if not ns.command:
        parser.error("A command to run is required.")
    return ns


def main(argv: Iterable[str] | None = None) -> int:
    ns = parse_args(sys.argv[1:] if argv is None else argv)
    return stream_command(
        ns.command,
        log_path=ns.log,
        heartbeat_seconds=ns.heartbeat,
        use_shell=ns.shell,
    )


if __name__ == "__main__":
    raise SystemExit(main())
