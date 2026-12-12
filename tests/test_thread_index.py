import json
import subprocess
from typing import Any

import pytest

from evals.replay import Replay
from evals.tasks import HEAD, REPO
from gh_llm import cli
from gh_llm.commands.options import explicit_ref
from gh_llm.connections import collect_nodes
from gh_llm.models import PullRequestRef
from gh_llm.threads import fetch_thread_index

ARGS = ["pr", "view", "20", "--repo", REPO, "--show", "threads"]
REF = PullRequestRef("demo", "reader", 20)


def test_index_pagination_and_standalone_selector(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replay = Replay("many")
    monkeypatch.setattr(subprocess, "run", replay)
    assert cli.run(["pr", "view", f"https://github.com/{REPO}/pull/20", "--show", "threads", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["schema"] == "gh-llm.threads.v1"
    assert data["repo"] == REPO and data["number"] == 20 and data["head"] == HEAD
    assert data["total"] == 105 and data["unresolved"] == 3
    assert [r["id"] for r in data["threads"]] == ["PRRT_105", "PRRT_100", "PRRT_001"]
    assert data["threads"][-1]["latest"]["id"] == "PRRC_903"
    assert replay.calls == ["gh api graphql"] * 2


def test_visible_coverage_and_composed_sections(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replay = Replay("history")
    monkeypatch.setattr(subprocess, "run", replay)
    assert cli.run([*ARGS, "--show", "meta"]) == 0
    text = capsys.readouterr().out
    assert text.count(HEAD) == 1
    assert "12 unresolved / 15 total, 12 shown" in text
    assert text.count("PRRT_001") == 1 and "PRRT_013" not in text
    assert "[original] [outdated]" in text
    assert "fixed in 63bd" in text
    assert "tested on ARM" not in text
    assert "## Timeline" not in text
    assert cli.run([*ARGS, "--expand", "resolved"]) == 0
    text = capsys.readouterr().out
    assert "12 unresolved / 15 total, 15 shown" in text and "PRRT_013 [resolved]" in text


def test_empty_and_resolved_only_are_distinct(monkeypatch: pytest.MonkeyPatch) -> None:
    replay = Replay("small")
    monkeypatch.setattr(subprocess, "run", replay)
    assert fetch_thread_index(REF).total == 0
    replay.threads = Replay("diff").threads
    replay.threads[0]["isResolved"] = True
    index = fetch_thread_index(REF)
    assert index.total == 1 and index.unresolved == 0 and index.threads == ()


def test_no_hidden_text_in_index_json(monkeypatch: pytest.MonkeyPatch) -> None:
    replay = Replay("diff")
    messages = replay.threads[0]["comments"]
    messages[0].update(isMinimized=True, minimizedReason="OUTDATED")
    messages[-1]["author"]["login"] = "REPORT-BOT"
    monkeypatch.setattr(subprocess, "run", replay)
    index = fetch_thread_index(REF, collapse_authors=("report-bot",))
    text = json.dumps(index.to_dict())
    assert "Check boundary" not in text and "fixed in" not in text
    assert "minimized OUTDATED" in text and "collapsed" in text
    index = fetch_thread_index(REF, show_minimized=True)
    assert "Check boundary" in json.dumps(index.to_dict())


def test_file_and_range_anchors_and_compact_badges(monkeypatch: pytest.MonkeyPatch) -> None:
    replay = Replay("history")
    replay.threads[0].update(subjectType="FILE", originalLine=None)
    replay.threads[2].update(startDiffSide="LEFT", startLine=40)
    message = replay.threads[2]["comments"][0]
    message["body"] = "![P2](https://example.org/badge) " + "长" * 200
    replay.threads[3]["comments"][0]["body"] = "<details><summary>More</summary>hidden content</details>"
    monkeypatch.setattr(subprocess, "run", replay)
    index = fetch_thread_index(REF)
    text = "\n".join(index.render(standalone=True))
    assert "src/unit_001.py [file]" in text and "src/unit_003.py:L40-R42" in text
    assert "[P2] 长" in text and "…" in text and "badge" not in text
    assert "More" in text and "hidden content" not in text
    assert "hidden content" in json.dumps(fetch_thread_index(REF, show_details=True).to_dict())


@pytest.mark.parametrize("flags", [["--show", "timeline", "--json"], ["--after", "2026-01-01T00:00:00Z"]])
def test_ambiguous_scope_rejected_before_query(
    flags: list[str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replay = Replay("small")
    monkeypatch.setattr(subprocess, "run", replay)
    assert cli.run([*ARGS, *flags]) == 1
    result = capsys.readouterr()
    assert result.err and not result.out and not replay.calls


def test_selector_validation() -> None:
    assert explicit_ref("20", REPO) == REF
    assert explicit_ref(f"https://github.com/{REPO}/pull/20", REPO.upper()) == REF
    assert explicit_ref("fix/offset", REPO) is None
    assert explicit_ref("20", None) is None
    with pytest.raises(RuntimeError, match="match --repo"):
        explicit_ref(f"https://github.com/{REPO}/pull/20", "other/repo")


@pytest.mark.parametrize("change", ["id", "total", "cursor", "pageInfo", "count", "row"])
def test_pagination_fails_closed(change: str) -> None:
    first: dict[str, Any] = {
        "nodes": [{"id": "1"}],
        "totalCount": 3,
        "pageInfo": {"hasNextPage": True, "endCursor": "c1"},
    }
    last: dict[str, Any] = {"nodes": [{"id": "2"}, {"id": "3"}], "totalCount": 3, "pageInfo": {"hasNextPage": False}}
    match change:
        case "id":
            last["nodes"][1]["id"] = "1"
        case "total":
            last["totalCount"] = 4
        case "cursor":
            last.update(nodes=[{"id": "2"}], pageInfo=first["pageInfo"])
        case "pageInfo":
            del last["pageInfo"]
        case "count":
            last["nodes"].pop()
        case "row":
            last["nodes"] = [None, {"id": "3"}]
    with pytest.raises(RuntimeError, match="threads"):
        collect_nodes(lambda after: last if after else first, name="threads")


@pytest.mark.parametrize("change", ["headRefOid", "updatedAt"])
def test_no_partial_index_on_refresh(
    change: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    class Moved(Replay):
        def graphql(self, query: str, params: dict[str, str]) -> dict[str, Any]:
            if "after" in params:
                self.pr[change] = "new"
            return super().graphql(query, params)

    monkeypatch.setattr(subprocess, "run", Moved("many"))
    assert cli.run(ARGS) == 1
    result = capsys.readouterr()
    assert not result.out and "PR changed" in result.err
