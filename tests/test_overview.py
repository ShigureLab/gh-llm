import re
import shlex
import subprocess

import pytest

from evals.replay import Replay, comment
from evals.tasks import AFTER, HEAD, ISSUE, PR, PR_URL, REPO
from gh_llm import cli, pager
from gh_llm.previews import description_excerpt, visible_lines


@pytest.mark.parametrize("target", [PR, f"pr view {PR_URL}"])
def test_direct_metadata_in_one_call(
    target: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replay = Replay("closed")
    replay.pr["labels"] = [{"name": "tested"}]
    monkeypatch.setattr(subprocess, "run", replay)
    assert cli.run([*target.split(), "--show", "summary"]) == 0
    out = capsys.readouterr().out
    assert "tested" in out and "head_ref_deleted: true" in out and HEAD in out
    assert replay.calls == ["gh api graphql"]


@pytest.mark.parametrize("selector", [[], ["20"], ["fix/offset", "--repo", REPO]])
def test_implicit_or_branch_selector_still_resolves_via_gh(
    selector: list[str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replay = Replay("small")
    monkeypatch.setattr(subprocess, "run", replay)
    assert cli.run(["pr", "view", *selector, "--show", "meta"]) == 0
    assert replay.calls == ["gh pr view", "gh api graphql"]
    assert HEAD in capsys.readouterr().out


@pytest.mark.parametrize("command", [PR, ISSUE])
def test_overview_is_bounded_and_keeps_full_source_reachable(
    command: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replay = Replay("long-issue")
    subject = replay.pr if command == PR else replay.issue
    subject["body"] = "<!-- huge\n" + "boilerplate " * 800 + "\n-->\nVisible goal\n" + "x" * 850 + "\nEnd."
    replay.events[-1]["body"] = "<!-- " + "bot-state" * 1300 + " -->\nLatest reply"
    monkeypatch.setattr(subprocess, "run", replay)
    assert cli.run(command.split()) == 0
    output = capsys.readouterr().out
    assert "Visible goal" in output and "Latest reply" in output and "IC_031" in output
    assert "boilerplate" not in output and "bot-state" not in output and "End." not in output
    assert "last 8 of 31" in output and "audited event 23" not in output and "audited event 24" in output
    assert "gh api user" not in replay.calls
    assert not any(token in output for token in ("## Actions", " edit ", " close ", " merge ", "thread-reply"))
    hint = next(line for line in output.splitlines() if "Full description" in line)
    assert cli.run(shlex.split(hint.split("`")[1])[1:]) == 0
    raw = capsys.readouterr().out
    assert subject["body"] in raw and "Latest reply" not in raw


def test_markdown_template_comments_do_not_remove_code() -> None:
    assert visible_lines("~~~html\n<!-- test -->\n~~~\n<!-- template -->\nBody") == [
        "~~~html",
        "<!-- test -->",
        "~~~",
        "Body",
    ]
    assert description_excerpt("# title\n\nGoal", "title") == ("Goal", True)
    assert description_excerpt("Goal", "title") == ("Goal", False)


@pytest.mark.parametrize("fence", ["```", "~~~~"])
def test_clipped_code_cannot_swallow_overview(fence: str) -> None:
    for example in ("x" * 800, "line\n" * 15, "line\n" * 10):
        body = f"{fence}python\n{example}\n{fence}\nmore"
        preview, partial = description_excerpt(body, "title")
        assert partial and preview.endswith(f"\n{fence}\n…")
        assert preview.count(fence) == 2
    body = f"{fence}python\nexample"
    assert description_excerpt(body, "title") == (f"{body}\n{fence}", True)


@pytest.mark.parametrize("command", [PR, ISSUE])
@pytest.mark.parametrize("flags", [[], ["--show", "meta,timeline"]])
def test_checkpoint_precedes_the_first_request(
    command: str, flags: list[str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replay = Replay("small")
    monkeypatch.setattr(subprocess, "run", replay)
    monkeypatch.setattr(pager, "current_timestamp_utc", lambda: "earlier" if not replay.calls else "later")
    assert cli.run([*command.split(), *flags]) == 0
    assert "fetched_at: earlier" in capsys.readouterr().out


def test_known_ids_are_discoverable_without_an_expansion(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replay = Replay("history")
    monkeypatch.setattr(subprocess, "run", replay)
    assert cli.run(shlex.split(PR)) == 0
    text = capsys.readouterr().out
    assert text.count(HEAD) == 1
    assert "12 unresolved / 15 total" in text and "defer performance work" in text
    assert "## Timeline" not in text and "Thread[1]" not in text
    assert all(text.count(f"PRRT_{i:03}") == 1 for i in range(1, 13))
    assert "PRRT_013" not in text and "tested on ARM" not in text
    assert cli.run([*PR.split(), "--show", "all"]) == 0
    all_text = capsys.readouterr().out
    for section in ("## Review threads", "## Actions", "## Checks", "## Description", "## Timeline"):
        assert section in all_text


def test_recent_minimized_text_and_collapsed_author_do_not_leak(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replay = Replay("minimized")
    replay.events.append({**comment(2, "only a bot should see this"), "author": {"login": "BOT"}})
    monkeypatch.setattr(subprocess, "run", replay)
    assert cli.run([*ISSUE.split(), "--auto-collapse-author", "@bot"]) == 0
    text = capsys.readouterr().out
    assert "only a bot" not in text and "private draft" not in text
    assert "IC_001" in text and "IC_002" in text and "outdated" in text and "[collapsed]" in text
    assert "--show timeline --auto-collapse-author bot" in text


def test_explicit_timeline_preserves_custom_pagination_and_collapsing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replay = Replay("long-issue")
    monkeypatch.setattr(subprocess, "run", replay)
    assert cli.run([*ISSUE.split(), "--show", "timeline", "--page-size", "3", "--auto-collapse-author", "bot"]) == 0
    text = capsys.readouterr().out
    assert text.count("issue timeline-expand") == 1
    assert "Hidden timeline pages: 2..9" in text
    hint = next(line for line in text.splitlines() if "issue timeline-expand" in line)
    assert "--page-size 3" in hint and "--auto-collapse-author bot" in hint
    assert cli.run(shlex.split(hint.split("`")[1])[1:]) == 0
    page = capsys.readouterr().out
    assert "### Page 2/11" in page and "audited event 04" in page and "IC_006" in page
    assert "audited event 07" not in page


@pytest.mark.parametrize("flags", [[], ["--after", AFTER], ["--page-size", "2"]])
def test_multi_review_conversation_only_once_per_read(
    flags: list[str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replay = Replay("follow")
    replay.events.append(
        {**replay.events[-1], "id": "PRR_002", "submittedAt": "2026-08-09T11:56:00Z", "body": "second review"}
    )
    replay.threads[0]["comments"][2]["pullRequestReview"] = {"id": "PRR_002"}
    monkeypatch.setattr(subprocess, "run", replay)
    assert cli.run([*PR.split(), "--show", "timeline", *flags]) == 0
    text = capsys.readouterr().out
    assert "PRR_002" in text and "PRR_001" in text
    assert text.count("fixed in 63bd") == text.count("Check boundary 001") == 1
    assert text.count("PRRT_001") == 1 and "event 2, thread 1 above" in text
    assert "thread-reply" not in text
    assert cli.run(["pr", "timeline-expand", "2", "--page-size", "2", "--repo", REPO, "--pr", "20"]) == 0
    expanded = capsys.readouterr().out
    assert "fixed in 63bd" in expanded and "thread 1 above" not in expanded


def test_hidden_review_cannot_hide_another_reviews_context(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replay = Replay("follow")
    replay.events.append({**replay.events[-1], "id": "PRR_002", "author": {"login": "carol"}, "body": "second review"})
    replay.threads[0]["comments"][2]["pullRequestReview"] = {"id": "PRR_002"}
    monkeypatch.setattr(subprocess, "run", replay)
    assert cli.run([*PR.split(), "--show", "timeline", "--auto-collapse-author", "bob"]) == 0
    text = capsys.readouterr().out
    assert "PRRT_001" in text and "fixed in 63bd" in text and "thread 1 above" not in text


@pytest.mark.parametrize(
    ("changes", "status"),
    [
        ({"mergeable": "UNKNOWN"}, "unknown"),
        ({"mergeStateStatus": None}, "unknown"),
        ({"mergeStateStatus": "BLOCKED"}, "blocked"),
        ({"mergeStateStatus": "BEHIND"}, "blocked"),
        ({"isDraft": True}, "blocked"),
        ({"state": "CLOSED"}, "Closed without merging"),
    ],
)
def test_never_offer_merge_when_uncertain_or_blocked(
    changes: dict[str, object], status: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replay = Replay("small")
    replay.pr.update(changes)
    monkeypatch.setattr(subprocess, "run", replay)
    assert cli.run([*PR.split(), "--show", "actions,mergeability"]) == 0
    text = capsys.readouterr().out
    assert status in text and "No blockers reported" not in text
    assert not re.search(r"\bgh(-| )llm pr merge\b", text)


def test_review_start_actions_are_opt_in(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(subprocess, "run", Replay("diff"))
    args = ["pr", "review-start", "--pr", "20", "--repo", REPO, "--path", "src/lib.py"]
    assert cli.run(args) == 0
    view = capsys.readouterr().out
    assert "review-comment" not in view and HEAD in view and "RIGHT" in view
    assert cli.run([*args, "--actions"]) == 0
    actions = capsys.readouterr().out
    assert "review-comment" in actions and f"--head {HEAD}" in actions
