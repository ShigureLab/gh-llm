import subprocess
from typing import Any

import pytest

from evals.replay import Replay
from evals.tasks import HEAD, ISSUE_URL, PR_URL, REPO, URL
from gh_llm import cli


def test_sources_keep_the_same_full_conversation(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replay = Replay("diff")
    body = "First line\n\n" + ("Exact line\n" * 250) + "\n```suggestion\nreturn x\n```"
    replay.threads[0]["comments"][0].update(body=body, lastEditedAt="2026-08-09T00:00:00Z")
    monkeypatch.setattr(subprocess, "run", replay)
    assert cli.run(["read", "PRRT_001"]) == 0
    assert replay.calls == ["gh api graphql"]
    reference = capsys.readouterr().out
    assert body in reference and reference.count("return clamp") == 1
    assert "edited 2026-08-09T00:00:00Z" in reference and HEAD in reference
    assert reference.index("PRRC_901") < reference.index("PRRC_902") < reference.index("PRRC_903")
    assert "thread-reply" not in reference
    for target in ("PRRC_901", "PRRC_902", f"{PR_URL}#discussion_r903", f"{PR_URL}/files#r902"):
        assert cli.run(["read", target]) == 0
        assert capsys.readouterr().out == reference


def test_keeps_full_context_when_a_review_only_replied(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replay = Replay("history")
    replay.threads[0]["comments"][1]["pullRequestReview"] = {"id": "PRR_002"}
    monkeypatch.setattr(subprocess, "run", replay)
    assert cli.run(["read", f"{PR_URL}#pullrequestreview-2"]) == 0
    text = capsys.readouterr().out
    assert "#pullrequestreview-2" in text
    assert text.count("PRRT_001") == text.count("PRRT_002") == 1
    assert "PRRT_003" not in text
    assert "fixed in 63bd" in text and "Check boundary 001" in text


def test_review_batches_and_paginates_both_roots_and_review_comments(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replay = Replay("many")
    monkeypatch.setattr(subprocess, "run", replay)
    assert cli.run(["read", "PRR_001"]) == 0
    text = capsys.readouterr().out
    assert text.count("## PRRT_") == 105
    assert text.count("Check boundary 105") == text.count("Check boundary 001") == 1
    # Two review pages and two anchor pages. Only the first conversation has replies.
    assert len(replay.calls) == 2 + 2 + 1


@pytest.mark.parametrize("target", ["PRR_006", "PRRC_5401"])
def test_single_message_conversation_reuses_the_body_without_losing_context(
    target: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replay = Replay("history")
    item = replay.threads[5]["comments"][0]
    item.update(isMinimized=True, minimizedReason="OUTDATED", lastEditedAt="2026-08-09T00:00:00Z")
    monkeypatch.setattr(subprocess, "run", replay)
    assert cli.run(["read", target]) == 0
    out = capsys.readouterr().out
    assert len(replay.calls) == 2
    assert "PRRT_006 unresolved src/unit_006.py:R42" in out and "PRRC_5401 @bob" in out
    assert "edited 2026-08-09T00:00:00Z" in out and "[minimized OUTDATED]" in out
    assert out.count("Check boundary 006") == 1 and "return clamp" in out


def test_review_with_only_text_needs_one_call(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replay = Replay("diff")
    replay.threads.clear()
    monkeypatch.setattr(subprocess, "run", replay)
    assert cli.run(["read", "PRR_001"]) == 0
    assert len(replay.calls) == 1
    assert "round 001" in capsys.readouterr().out


@pytest.mark.parametrize(
    "args",
    [
        ["read", "PRRT_001"],
        ["read", "PRRC_1001"],
        ["read", "PRR_001"],
        ["pr", "thread-expand", "PRRT_001", "--pr", "20", "--repo", REPO],
        ["pr", "view", "20", "--repo", REPO, "--show", "timeline"],
    ],
)
def test_deep_conversation_never_loses_the_tail(
    args: list[str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(subprocess, "run", Replay("deep"))
    assert cli.run(args) == 0
    output = capsys.readouterr().out
    assert output.count("verified final patch") == 1


def test_issue_comment_permalink_shows_edit_once(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(subprocess, "run", Replay("edited"))
    url = f"{ISSUE_URL}#issuecomment-1"
    assert cli.run(["read", url]) == 0
    text = capsys.readouterr().out
    assert "IC_001" in text and "edited 2026-08-09" in text and "复现步骤已更新" in text
    assert text.count(url) == 1 and "unrelated old note" not in text


@pytest.mark.parametrize("target", [PR_URL, ISSUE_URL])
def test_bare_url_uses_normal_view(
    target: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(subprocess, "run", Replay("small"))
    assert cli.run(["read", target]) == 0
    assert "please add a release note" in capsys.readouterr().out


@pytest.mark.parametrize(
    "target",
    [
        "https://example.org/demo/reader/pull/20#discussion_r901",
        f"{ISSUE_URL}#discussion_r901",
        f"{PR_URL}#other",
        f"{PR_URL}#issuecomment-",
        f"{PR_URL}/files",
        f"{PR_URL}#r123",
        "https://github.com/demo/../issues/7#issuecomment-1",
        "PRRT_",
        "IC_001 extra",
    ],
)
def test_ambiguous_targets_are_rejected_before_query(
    target: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replay = Replay("diff")
    monkeypatch.setattr(subprocess, "run", replay)
    assert cli.run(["read", target]) == 1
    assert not replay.calls
    result = capsys.readouterr()
    assert not result.out and "unexpected error" not in result.err


@pytest.mark.parametrize("target", [f"{URL}/pull/21#discussion_r901", f"{URL}/issues/8#issuecomment-1", "PRRT_002"])
def test_missing_or_mismatched_object_never_falls_back_to_a_view(
    target: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replay = Replay("diff")
    monkeypatch.setattr(subprocess, "run", replay)
    assert cli.run(["read", target]) == 1
    assert len(replay.calls) == 1
    result = capsys.readouterr()
    assert not result.out and "unexpected error" not in result.err


def test_drift_between_reply_pages_has_no_partial_output(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    class Changed(Replay):
        def node(self, node_id: str, after: str = "") -> dict[str, Any] | None:
            if after:
                self.pr["headRefOid"] = "other"
            return super().node(node_id, after)

    monkeypatch.setattr(subprocess, "run", Changed("deep"))
    assert cli.run(["read", "PRRT_001"]) == 1
    result = capsys.readouterr()
    assert not result.out and "changed" in result.err
