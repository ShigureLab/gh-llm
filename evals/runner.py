"""Exercise the actual CLI and score a whole reading session, including follow-ups."""

import io
import os
import re
import shlex
import sys
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass
from typing import TYPE_CHECKING
from unittest.mock import patch

from .replay import Replay
from .tasks import NOW, Task

if TYPE_CHECKING:
    from collections.abc import Callable


@dataclass(frozen=True)
class Result:
    errors: list[str]
    turns: int
    gh_calls: int
    utf8: int
    tokens: int | None


def validate(task: Task, output: str) -> list[str]:
    errors = [f"missing {pattern}" for pattern in task.required if not re.search(pattern, output)]
    errors += [f"unexpected {pattern}" for pattern in task.forbidden if re.search(pattern, output)]
    for pattern in task.once:
        count = len(re.findall(pattern, output))
        if count != 1:
            errors.append(f"{pattern} occurred {count} times")
    return errors


def measure(
    task: Task,
    *,
    legacy: bool = False,
    replay: Replay | None = None,
    count_tokens: Callable[[str], int] | None = None,
) -> tuple[Result, str]:
    from gh_llm import cli, pager

    commands = task.legacy_commands if legacy and task.legacy_commands else task.commands
    if replay is None:
        replay = Replay(task.scene)
    errors = []
    outputs = []
    parts = []
    with (
        patch("subprocess.run", replay),
        patch.object(pager, "current_timestamp_utc", return_value=NOW),
        patch.dict(os.environ, {"GH_LLM_DISPLAY_CMD": "gh-llm"}),
        patch.object(sys, "argv", ["gh-llm"]),
    ):
        for i, command in enumerate(commands):
            stdout, stderr = io.StringIO(), io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                try:
                    code = cli.run(shlex.split(command))
                except SystemExit as exc:
                    code = exc.code
            expected = task.exit_code if i == len(commands) - 1 else 0
            if code != expected:
                errors.append(f"step {i + 1} exited {code}, expected {expected}")
            if "unexpected error:" in stderr.getvalue():
                errors.append("unexpected CLI failure")
            outputs.append(stdout.getvalue() if expected == 0 else stderr.getvalue())
            parts.extend([f"gh-llm {command}\n", stdout.getvalue(), stderr.getvalue()])
    errors.extend(validate(task, "\n".join(outputs)))
    trace = "".join(parts)
    return Result(
        errors,
        len(commands),
        len(replay.calls),
        len(trace.encode()),
        sum(count_tokens(s) for s in parts) if count_tokens else None,
    ), trace


METRICS = ("turns", "gh_calls", "utf8", "tokens")


def compare(current: Result, baseline: Result, *, strict: bool) -> list[str]:
    if current.errors:
        if strict or current.errors != baseline.errors:
            return current.errors
        return []
    if baseline.errors:
        # An incomplete transcript isn't a valid cost target.
        return []
    if current.tokens is not None and baseline.tokens is None:
        raise ValueError("baseline is missing token counts")
    return [
        f"{key} {getattr(baseline, key)} → {getattr(current, key)}"
        for key in METRICS
        if getattr(current, key) is not None and getattr(current, key) > getattr(baseline, key)
    ]
