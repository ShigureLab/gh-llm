from typing import Any

import pytest

from evals.replay import Replay, comment
from gh_llm import github_api
from gh_llm.commands.options import parse_timeline_window
from gh_llm.pager import TimelinePager


@pytest.mark.parametrize("kind", ["pr", "issue"])
def test_selected_count_is_fixed_across_bounded_pages(monkeypatch: pytest.MonkeyPatch, kind: str) -> None:
    replay = Replay("overlap")
    monkeypatch.setattr(github_api.subprocess, "run", replay)
    client = github_api.GitHubClient()
    meta = (
        client.resolve_pull_request("20", "demo/reader") if kind == "pr" else client.resolve_issue("7", "demo/reader")
    )
    pager = TimelinePager(client)
    context, first, last = pager.build_initial(meta, page_size=3)
    assert (context.total_count, context.total_pages) == (8, 3)
    assert last is not None
    middle = pager.fetch_page(meta, context, 2)
    assert middle.total_count == 8
    assert [i for page in (first, middle, last) for i in page.absolute_indexes] == list(range(1, 9))
    assert [item.source_id for page in (first, middle, last) for item in page.items] == [
        f"IC_{i:03}" for i in range(1, 9)
    ]


@pytest.mark.parametrize("kind", ["pr", "issue"])
def test_details_reuse_first_page_and_preserve_filtered_indexes(monkeypatch: pytest.MonkeyPatch, kind: str) -> None:
    replay = Replay("overlap")
    monkeypatch.setattr(github_api.subprocess, "run", replay)
    client = github_api.GitHubClient()
    resolver = client.resolve_pull_request if kind == "pr" else client.resolve_issue
    meta = resolver("20" if kind == "pr" else "7", "demo/reader")
    pager = TimelinePager(client)
    window = parse_timeline_window(after=None, before=None)
    replay.calls.clear()
    assert pager.read_event(meta, index=1, page_size=3, timeline_window=window).source_id == "IC_001"
    assert len(replay.calls) == 1
    assert pager.read_event(meta, index=8, page_size=3, timeline_window=window).source_id == "IC_008"
    with pytest.raises(RuntimeError, match="invalid event index"):
        pager.read_event(meta, index=9, page_size=3, timeline_window=window)
    window = parse_timeline_window(after="2026-08-01T00:00:04Z", before=None)
    assert pager.read_event(meta, index=8, page_size=2, timeline_window=window).source_id == "IC_008"
    with pytest.raises(RuntimeError, match="outside the selected time window"):
        pager.read_event(meta, index=1, page_size=2, timeline_window=window)


def test_incremental_batches_do_not_depend_on_display_page_size(monkeypatch: pytest.MonkeyPatch) -> None:
    replay = Replay("long-issue")
    replay.events = [comment(i, f"entry {i}") for i in range(1, 206)]
    replay.events[0]["lastEditedAt"] = "2026-08-02T00:00:00Z"
    monkeypatch.setattr(github_api.subprocess, "run", replay)
    client = github_api.GitHubClient()
    meta = client.resolve_issue("7", "demo/reader")
    pager = TimelinePager(client)
    window = parse_timeline_window(after="2026-08-01T00:03:15Z", before=None)
    replay.calls.clear()
    context, first, last = pager.build_initial(meta, page_size=4, timeline_window=window)
    assert (context.timeline_unfiltered_count, context.total_count) == (205, 11)
    assert first.absolute_indexes == (1, 196, 197, 198)
    assert pager.fetch_page(meta, context, 2).absolute_indexes == (199, 200, 201, 202)
    assert last and last.absolute_indexes == (203, 204, 205)
    assert len(replay.calls) == 3


def test_server_indexes_survive_non_monotonic_commit_times(monkeypatch: pytest.MonkeyPatch) -> None:
    replay = Replay("small")
    replay.events.append(
        {
            "__typename": "PullRequestCommit",
            "commit": {
                "oid": "old",
                "committedDate": "2026-07-02T00:00:00Z",
                "message": "picked an older commit",
                "authors": {"nodes": []},
            },
        }
    )
    monkeypatch.setattr(github_api.subprocess, "run", replay)
    client = github_api.GitHubClient()
    meta = client.resolve_pull_request("20", "demo/reader")
    pager = TimelinePager(client)
    _, first, _ = pager.build_initial(meta, page_size=2)
    assert [item.source_id for item in first.items] == ["IC_001", "old"]
    _, filtered, _ = pager.build_initial(
        meta,
        page_size=1,
        timeline_window=parse_timeline_window(after="2026-07-31T00:00:00Z", before=None),
    )
    assert filtered.items[0].source_id == "IC_001"
    assert filtered.absolute_indexes == (1,)


def test_reject_changed_timeline_during_initial_load(monkeypatch: pytest.MonkeyPatch) -> None:
    replay = Replay("long-issue")
    original = replay.graphql

    def changing(query: str, params: dict[str, str]) -> dict[str, Any]:
        if "timelineItems(last:" in query:
            replay.events.append(comment(32, "new comment"))
        return original(query, params)

    monkeypatch.setattr(replay, "graphql", changing)
    monkeypatch.setattr(github_api.subprocess, "run", replay)
    client = github_api.GitHubClient()
    meta = client.resolve_issue("7", "demo/reader")
    with pytest.raises(RuntimeError, match="timeline changed"):
        TimelinePager(client).build_initial(meta, page_size=8)
