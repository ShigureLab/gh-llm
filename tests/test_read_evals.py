from dataclasses import replace

import pytest

from evals.__main__ import comparison_summary
from evals.replay import Replay
from evals.runner import Result, compare, measure, validate
from evals.tasks import PR, TASKS, Task


def test_task_names_are_unique() -> None:
    names = [task.name for task in TASKS]
    assert len(names) == len(set(names))


@pytest.mark.parametrize("task", TASKS, ids=lambda t: t.name)
def test_replay_measures_the_entire_route(task: Task) -> None:
    actual, trace = measure(task)
    assert not actual.errors, (actual.errors, trace[:1500])
    assert actual.turns == len(task.commands)
    assert actual.gh_calls > 0
    assert actual.utf8 == len(trace.encode())


def test_alternate_route_is_part_of_the_question() -> None:
    task = Task(
        "renamed",
        "Who opened it?",
        "small",
        (f"{PR} --show meta",),
        ("alice",),
        legacy_commands=(f"{PR} --show summary",),
    )
    _, current = measure(task)
    _, legacy = measure(task, legacy=True)
    assert current.startswith(f"gh-llm {PR} --show meta\n")
    assert legacy.startswith(f"gh-llm {PR} --show summary\n")


def test_replay_respects_requested_sizes_and_cursor_variables() -> None:
    replay = Replay("many")
    query = """query { repository { pullRequest(number: 20) {
        reviewThreads (after: $cursor, first: $count) {
            nodes { id comments(first: 2) { nodes { id } } }
            pageInfo { endCursor }
        }
    } } }"""
    first = replay.graphql(query, {"count": "2"})["data"]["repository"]["pullRequest"]["reviewThreads"]
    assert len(first["nodes"]) == 2
    assert len(first["nodes"][0]["comments"]["nodes"]) == 2
    params = {"count": "1", "cursor": first["pageInfo"]["endCursor"]}
    following = replay.graphql(query, params)["data"]["repository"]["pullRequest"]["reviewThreads"]
    assert [node["id"] for node in following["nodes"]] == [replay.threads[2]["id"]]


def test_replay_honors_aliased_and_batched_comment_pages() -> None:
    replay = Replay("many")
    query = """query { repository { pullRequest(number: 20) {
        reviewThreads(first:1) { nodes { tail:comments(last:2) { nodes { id } } } }
    } } }"""
    threads = replay.graphql(query, {})["data"]["repository"]["pullRequest"]["reviewThreads"]
    assert threads["nodes"][0]["tail"]["nodes"] == replay.threads[0]["comments"][-2:]
    query = """query { nodes(ids:[$second, $first]) {
        ... on PullRequestReviewThread { id comments(first:$size) { nodes { id } } }
    } }"""
    params = {"first": replay.threads[0]["id"], "second": replay.threads[1]["id"], "size": "1"}
    nodes = replay.graphql(query, params)["data"]["nodes"]
    assert [node["id"] for node in nodes] == [params["second"], params["first"]]
    assert len(nodes[1]["comments"]["nodes"]) == 1


def test_evidence_uses_responses_and_cost_includes_commands() -> None:
    task = Task("test", "Read something", "small", (f"{PR} --show meta",), ("--show meta",))
    result, trace = measure(task, count_tokens=len)
    assert result.errors == ["missing --show meta"]
    assert result.tokens == len(trace)
    assert result.utf8 == len(trace.encode())


def test_no_cheap_credit_for_dropped_evidence_or_more_round_trips() -> None:
    ref = Result([], 1, 2, 100, 30)
    assert compare(replace(ref, errors=["lost body"], tokens=1), ref, strict=False)
    assert compare(replace(ref, turns=2, tokens=1), ref, strict=False)
    assert compare(replace(ref, gh_calls=3, tokens=1), ref, strict=False)
    assert compare(replace(ref, tokens=31), ref, strict=False)
    incomplete = replace(ref, errors=["truncated"])
    assert compare(incomplete, incomplete, strict=True)
    assert not compare(ref, incomplete, strict=True)
    task = Task("test", "test", "small", (), ("good",), ("bad",), ("unique",))
    assert len(validate(task, "bad unique unique")) == 3


def test_repaired_tasks_do_not_distort_aggregate_savings() -> None:
    ref = Result([], 1, 2, 100, 30)
    old = {"ok": ref, "broken": replace(ref, errors=["lost reply"])}
    new = {"ok": replace(ref, tokens=15), "broken": replace(ref, tokens=9999)}
    summary = "\n".join(comparison_summary(new, old))
    assert "Newly complete: 1" in summary and "-50.0%" in summary and "9999" not in summary


def test_report_also_shows_the_typical_task_and_handles_free_reads() -> None:
    ref = Result([], 1, 0, 100, 100)
    old = {"large": replace(ref, tokens=1000), "one": ref, "two": ref}
    new = dict.fromkeys(old, ref)
    summary = "\n".join(comparison_summary(new, old))
    assert "-75.0%  median  +0.0%  lower on 1/3" in summary and "n/a" in summary


def test_replay_rejects_mutations_and_unknown_processes() -> None:
    replay = Replay("small")
    with pytest.raises(AssertionError, match="only read"):
        replay(["gh", "api", "graphql", "-f", "query=mutation{anything}"])
    with pytest.raises(AssertionError, match="unexpected command"):
        replay(["gh", "pr", "comment"])
