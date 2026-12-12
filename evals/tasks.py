"""Questions, inputs and ground truth, independent of the implementation under test."""

from dataclasses import dataclass

REPO = "demo/reader"
PR_NUMBER = 20
ISSUE_NUMBER = 7
URL = f"https://github.com/{REPO}"
PR_URL = f"{URL}/pull/{PR_NUMBER}"
ISSUE_URL = f"{URL}/issues/{ISSUE_NUMBER}"
HEAD = "db0a83dc92746e4eb6d2fa783c7c2c303365830f"
NOW = "2026-08-10T12:00:00Z"
AFTER = "2026-08-08T00:00:00Z"
PR = f"pr view {PR_NUMBER} --repo {REPO}"
ISSUE = f"issue view {ISSUE_NUMBER} --repo {REPO}"
TARGET = f"--pr {PR_NUMBER} --repo {REPO}"


@dataclass(frozen=True)
class Task:
    name: str
    question: str
    scene: str
    commands: tuple[str, ...]
    required: tuple[str, ...]
    forbidden: tuple[str, ...] = ()
    once: tuple[str, ...] = ()
    exit_code: int = 0
    legacy_commands: tuple[str, ...] = ()


TASKS = (
    Task(
        "pr-meta",
        "What is the current branch, head and state?",
        "small",
        (f"{PR} --show meta",),
        ("OPEN", HEAD, "fix/offset", "main", NOW),
        ("Bound the offset",),
    ),
    Task(
        "pr-summary",
        "What problem does this patch solve and on which head?",
        "small",
        (f"{PR} --show summary",),
        ("Clamp offsets", HEAD, "Bound the offset", "alice"),
        ("release note",),
    ),
    Task(
        "pr-first-read",
        "Understand this small PR, latest request and check outcome.",
        "small",
        (PR,),
        ("Clamp offsets", "Bound the offset", HEAD, "please add a release note", "bob", "passed", NOW),
    ),
    Task(
        "closed",
        "Find the result and the last discussion of a merged PR.",
        "closed",
        (PR,),
        ("MERGED", "please add a release note", HEAD),
        ("Merging is allowed",),
    ),
    Task(
        "checks",
        "Which jobs failed or are pending, and which are required?",
        "ci",
        (f"pr checks {TARGET}",),
        (
            HEAD,
            r"FAILURE\] linux",
            r"linux[^\n]*\n +required",
            r"IN_PROGRESS(?:/NONE)?\] docs",
            r"docs[^\n]*\n +optional",
            "997",
        ),
        ("All checks passed", "green-job-"),
    ),
    Task(
        "conflict",
        "Can this PR merge? Locate the conflict signal.",
        "conflict",
        (f"{PR} --show mergeability",),
        ("DIRTY", "CONFLICTING", "blocked"),
        ("Merging is allowed",),
    ),
    Task(
        "unknown",
        "Report uncertainty if GitHub has not computed mergeability.",
        "unknown",
        (f"{PR} --show mergeability",),
        ("UNKNOWN",),
        ("Merging is allowed", "gh-llm pr merge "),
    ),
    Task(
        "stack",
        "Identify the target, order, current layer and downstack draft.",
        "stack",
        (f"{PR} --show stack",),
        (r"layer 2/3", "main", r"#10 \[DRAFT\]", rf"#{PR_NUMBER} .*current", "#30", "REVIEW_REQUIRED", HEAD),
    ),
    Task(
        "diff",
        "Find the changed RIGHT line and avoid duplicating an existing review.",
        "diff",
        (f"pr review-start {TARGET} --path src/lib.py",),
        (HEAD, "src/lib.py", r"R\s*0*42\b.*return clamp", "PRRT_001", "Check boundary 001", "RIGHT"),
    ),
    Task(
        "pr-pages",
        "Read eight visible events exactly once despite a larger connection total.",
        "overlap",
        (f"{PR} --show timeline",),
        ("audited event 01", "audited event 08"),
        once=tuple(f"audited event {i:02}" for i in range(1, 9)),
    ),
    Task(
        "issue-pages",
        "Read all issue events once, including the tail.",
        "overlap",
        (f"{ISSUE} --show timeline",),
        ("audited event 01", "audited event 08"),
        once=tuple(f"audited event {i:02}" for i in range(1, 9)),
    ),
    Task(
        "history",
        "List every unresolved thread ID across the PR, including stale anchors.",
        "history",
        (f"{PR} --show threads",),
        (*(f"PRRT_{i:03}" for i in range(1, 13)), "src/unit_006.py", "outdated", "fixed in 63bd"),
        ("PRRT_013", "PRRT_014", "PRRT_015"),
        legacy_commands=(f"{PR} --show timeline --page-size 100 --diff-hunk-lines 1",),
    ),
    Task(
        "thread-pages",
        "Find the three open threads across 105 conversations.",
        "many",
        (f"{PR} --show threads",),
        ("PRRT_001", "PRRT_100", "PRRT_105", "src/unit_105.py"),
        ("PRRT_002", "PRRT_101"),
        legacy_commands=(f"{PR} --show timeline --diff-hunk-lines 1",),
    ),
    Task(
        "zero-threads",
        "Confirm explicitly that no review threads are unresolved.",
        "small",
        (f"{PR} --show threads",),
        (r"\b0 unresolved\b",),
        legacy_commands=(f"{PR} --show timeline",),
    ),
    Task(
        "thread",
        "Read the complete argument and reply at a known thread ID.",
        "history",
        ("read PRRT_001",),
        ("PRRT_001", "src/unit_001.py", "Check boundary 001", "tested on ARM", "fixed in 63bd", "outdated"),
        ("Check boundary 002",),
        ("fixed in 63bd",),
        legacy_commands=(f"pr thread-expand PRRT_001 {TARGET}",),
    ),
    Task(
        "deep-thread",
        "Recover every message, including reply 101 after the first page.",
        "deep",
        ("read PRRT_001",),
        ("PRRT_001", "Check boundary 001", "verified final patch"),
        once=tuple(f"message-{i:03}" for i in range(1, 102)),
        legacy_commands=(f"pr thread-expand PRRT_001 {TARGET}",),
    ),
    Task(
        "review",
        "Read one known review with its associated conversation.",
        "history",
        ("read PRR_006",),
        ("round 006", "PRRT_006", "Check boundary 006", "src/unit_006.py"),
        ("Check boundary 007",),
        legacy_commands=(f"pr review-expand PRR_006 {TARGET}",),
    ),
    Task(
        "thread-link",
        "Read the conversation containing discussion_r901, including the final reply.",
        "diff",
        (f"read {PR_URL}#discussion_r901",),
        ("Check boundary 001", "tested on ARM", "fixed in 63bd", "src/lib.py", "PRRT_001"),
        legacy_commands=(f"{PR} --show timeline",),
    ),
    Task(
        "issue-comment",
        "Read the full body and attribution of a known issue comment.",
        "edited",
        ("read IC_001",),
        ("IC_001", "bob", "复现步骤已更新", "python -m demo"),
        ("unrelated old note",),
        legacy_commands=("issue comment-expand IC_001",),
    ),
    Task(
        "issue-summary",
        "Get only the report and author of the issue.",
        "small",
        (f"{ISSUE} --show summary",),
        ("Boundary crash", "alice", "crash with an empty batch", "OPEN"),
        ("please add a release note",),
    ),
    Task(
        "issue-first-read",
        "Read the latest human reply and keep a pointer to collapsed bot output.",
        "noisy",
        (f"{ISSUE} --auto-collapse-author report-bot",),
        ("crash with an empty batch", "report-bot", "IC_002", "已定位到空输入", NOW),
        ("BOT-LOG-LINE",),
    ),
    Task(
        "issue-details",
        "Extract the reproducer hidden in a details block.",
        "details",
        (f"{ISSUE} --show timeline --expand details",),
        ("Reproducer", "python demo.py --empty", "bob"),
    ),
    Task(
        "issue-edit",
        "Find the edit to an old comment after the checkpoint.",
        "edited",
        (f"{ISSUE} --show timeline --after {AFTER}",),
        ("复现步骤已更新", "2026-08-09T09:00:00Z", "python -m demo"),
        ("unrelated old note", "exact cutoff"),
    ),
    Task(
        "pr-follow-up",
        "Find a new reply to an old review and retain the original claim.",
        "follow",
        (f"{PR} --show timeline --after {AFTER}",),
        ("PRRT_001", "Check boundary 001", "fixed in 63bd", "before selected window", "within selected window"),
        ("unrelated old note",),
        ("fixed in 63bd",),
    ),
    Task(
        "no-change",
        "Check whether anything arrived since the last refresh.",
        "small",
        (f"{PR} --show meta,timeline --after {AFTER}",),
        (r"timeline_events: 0\b", AFTER, NOW, HEAD),
        ("please add a release note",),
    ),
    Task(
        "stale-head",
        "Refuse obsolete review coordinates and show which revision to refresh.",
        "diff",
        (f"pr review-start {TARGET} --head badcafe",),
        ("stale review snapshot", "badcafe", HEAD),
        ("return clamp",),
        exit_code=1,
    ),
    Task(
        "busy-first-read",
        "Get the author goal, latest decision and a pointer to every open conversation on first read.",
        "history",
        (PR,),
        ("Bound the offset", HEAD, "defer performance work", *(f"PRRT_{i:03}" for i in range(1, 13))),
        ("PRRT_013", "PRRT_014", "PRRT_015"),
    ),
    Task(
        "minimized",
        "Find a pointer to the hidden comment without exposing its body.",
        "minimized",
        (f"{ISSUE} --show timeline",),
        ("IC_001", "bob", "(?i)outdated"),
        ("private draft",),
    ),
    Task(
        "before",
        "Read the earlier discussion strictly before a known event.",
        "long-issue",
        (f"{ISSUE} --show timeline --before 2026-08-01T00:00:04Z",),
        ("audited event 01", "audited event 03"),
        ("audited event 04", "audited event 31"),
    ),
    Task(
        "middle-page",
        "Continue the issue at page 2 after inspecting its first and last pages.",
        "long-issue",
        (f"{ISSUE} --show timeline", f"issue timeline-expand 2 --issue {ISSUE_NUMBER} --repo {REPO}"),
        ("audited event 01", "audited event 12", "audited event 31"),
        once=("audited event 12",),
    ),
)
