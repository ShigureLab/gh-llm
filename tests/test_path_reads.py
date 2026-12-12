import subprocess
from typing import Any

import pytest

from evals.replay import Replay
from evals.sweep import make_review
from evals.tasks import PR
from gh_llm import cli

ARGS = [*PR.split(), "--show", "threads"]
PATH = ["--expand-path", "src/unit_001.py"]


@pytest.mark.parametrize("command", [ARGS, PR.split()])
def test_expand_exact_paths_while_preserving_every_id(
    command: list[str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replay = Replay("history")
    monkeypatch.setattr(subprocess, "run", replay)
    assert cli.run([*command, *PATH, *PATH, "--expand-path", "src/unit_002.py"]) == 0
    text = capsys.readouterr().out
    assert all(text.count(f"PRRT_{i:03}") == 1 for i in range(1, 13))
    assert text.count("Check boundary 001") == text.count("fixed in 63bd") == text.count("tested on ARM") == 1
    assert text.count("### PRRT_") == 2 and "PRRT_013" not in text
    assert text.count("~~~diff") == 2 and "PRRC_902 @alice" in text
    if command == ARGS:
        assert replay.calls == ["gh api graphql"] * 2


def test_no_extra_request_for_an_unmatched_filter(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replay = Replay("history")
    monkeypatch.setattr(subprocess, "run", replay)
    args = [*ARGS, "--expand-path", "unit_001.py", "--expand-path", "src/unit_013.py"]
    assert cli.run(args) == 0
    out = capsys.readouterr().out
    assert out.count("No shown threads on") == 2 and "tested on ARM" not in out
    assert len(replay.calls) == 1
    assert cli.run([*args, "--expand", "resolved"]) == 0
    out = capsys.readouterr().out
    assert out.count("No shown threads on") == 1 and "PRRT_013 resolved" in out


@pytest.mark.parametrize("options", [["--show", "meta"], ["--show", "threads", "--json"]])
def test_path_scope_errors_do_not_query_github(
    options: list[str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replay = Replay("history")
    monkeypatch.setattr(subprocess, "run", replay)
    assert cli.run([*PR.split(), *options, *PATH]) == 1
    result = capsys.readouterr()
    assert not result.out and "--expand-path" in result.err and not replay.calls


def test_explicit_path_respects_visibility_options(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replay = Replay("history")
    messages = replay.threads[0]["comments"]
    messages[0].update(isMinimized=True, minimizedReason="OUTDATED")
    messages[-1]["body"] = "<details><summary>Result</summary>passed ARM tests</details>"
    monkeypatch.setattr(subprocess, "run", replay)
    assert cli.run([*ARGS, *PATH, "--auto-collapse-author", "@Alice"]) == 0
    out = capsys.readouterr().out
    assert "minimized OUTDATED" in out and "details body collapsed" in out
    assert not any(s in out for s in ("Check boundary 001", "tested on ARM", "passed ARM tests"))
    assert cli.run([*ARGS, *PATH, "--expand", "details,minimized"]) == 0
    out = capsys.readouterr().out
    assert "Check boundary 001" in out and "tested on ARM" in out and "passed ARM tests" in out


@pytest.mark.parametrize("change", ["head", "count", "location", "status", "identity"])
def test_expansion_rejects_changed_data_without_partial_output(
    change: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    class Changed(Replay):
        def node(self, node_id: str, after: str = "") -> dict[str, Any] | None:
            thread = self.threads[0]
            match change:
                case "head":
                    self.pr["headRefOid"] = "other"
                case "count":
                    thread["comments"].pop()
                case "location":
                    thread["path"] = "src/new.py"
                case "status":
                    thread["isResolved"] = True
                case "identity":
                    thread["comments"][-1]["id"] = "PRRC_new"
            return super().node(node_id, after)

    monkeypatch.setattr(subprocess, "run", Changed("history"))
    assert cli.run([*ARGS, *PATH]) == 1
    result = capsys.readouterr()
    assert not result.out and "changed" in result.err


def test_many_threads_on_one_path_and_a_deep_discussion(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replay = make_review(105, False)
    replay.threads[0] = Replay("deep").threads[0]
    for thread in replay.threads:
        thread["path"] = "src/unit_001.py"
    monkeypatch.setattr(subprocess, "run", replay)
    assert cli.run([*ARGS, *PATH]) == 0
    output = capsys.readouterr().out
    assert output.count("### PRRT_") == 105 and output.count("verified final patch") == 1
    # Two index pages, two selected batches, one continuation.
    assert len(replay.calls) == 5
