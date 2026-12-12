"""Scale the read tasks across page boundaries, body sizes and review densities."""

from typing import TYPE_CHECKING

from .replay import Replay, comment, thread, timestamp
from .tasks import AFTER, ISSUE, PR, PR_URL, TARGET, Task

if TYPE_CHECKING:
    from collections.abc import Iterator


type Example = tuple[Task, Replay]


def around(*boundaries: int) -> set[int]:
    """Probe both sides of each boundary as well as the exact size."""
    return {n + delta for n in boundaries for delta in (-1, 0, 1)}


# Keep test inputs independent of the CLI revision being measured.
TIMELINE_SIZES = sorted({0, 1, *around(8, 16, 24), 32, 33, 65, *around(100, 200), 301})
THREAD_COUNTS = sorted({1, 2, *around(8, 10), 15, 50, *around(100), 200, 201, 350})
MESSAGE_COUNTS = sorted({1, 2, 8, *around(10), 35, *around(100, 200, 300)})


def make_review(count: int, sparse: bool) -> Replay:
    replay = Replay("diff", viewer="outsider")
    replay.threads = [thread(i, "many") for i in range(1, count + 1)]
    for i, item in enumerate(replay.threads, 1):
        item["isResolved"] = sparse and i not in {1, (count + 1) // 2, count}
    return replay


def examples() -> Iterator[Example]:
    """Run as a third-party reader. Every task gets its own mutable replay."""
    for kind, view in (("pr", PR), ("issue", ISSUE)):
        for n in TIMELINE_SIZES:
            for refresh in (False, True):
                data = Replay("small", viewer="outsider")
                data.events = [comment(i, f"entry-{i:03}") for i in range(1, n + 1)]
                if refresh:
                    if n:
                        data.events[0]["lastEditedAt"] = "2026-08-09T00:00:00Z"
                        data.events[-1]["lastEditedAt"] = "2026-08-09T01:00:00Z"
                    task = Task(
                        f"updates-{kind}-{n}",
                        "Which old posts changed?",
                        data.scene,
                        (f"{view} --show meta,timeline --after {AFTER}",),
                        ("alice",),
                        tuple(f"entry-{i:03}" for i in range(2, n)),
                        tuple(f"entry-{i:03}" for i in sorted({1, n}) if n),
                    )
                else:
                    task = Task(
                        f"overview-{kind}-{n}",
                        "Identify the author and latest post.",
                        data.scene,
                        (view,),
                        ("alice", f"entry-{n:03}") if n else ("alice",),
                    )
                yield task, data

        for size in (0, 1, 9, 700, 701, 1500, 30_000):
            data = Replay("small", viewer="outsider")
            subject = data.pr if kind == "pr" else data.issue
            subject["body"] = "Goal\n" + "x" * size + "\nend-of-report."
            yield (
                Task(
                    f"summary-{kind}-{size}",
                    "Read the report through the last line.",
                    data.scene,
                    (f"{view} --show summary",),
                    ("Goal", "end-of-report.", "alice"),
                ),
                data,
            )

    for n in THREAD_COUNTS:
        for mode in ("dense", "sparse") if n > 3 else ("dense",):
            data = make_review(n, mode == "sparse")
            active = tuple(row["id"] for row in data.threads if not row["isResolved"])
            hidden = tuple(row["id"] for row in data.threads if row["isResolved"])
            path = data.threads[0]["path"]
            key = f"{mode}-{n}"
            timeline = (f"{PR} --show timeline --page-size 100 --diff-hunk-lines 1",)
            inventory = Task(
                f"inventory-{key}",
                "List all unresolved IDs.",
                data.scene,
                (f"{PR} --show threads",),
                active,
                hidden,
                legacy_commands=timeline,
            )
            yield inventory, data
            combined = Task(
                f"combined-{key}",
                "Find the goal and all unresolved IDs.",
                data.scene,
                (PR,),
                ("Bound the offset", *active),
                hidden,
            )
            yield combined, make_review(n, mode == "sparse")
            locate = Task(
                f"locate-{key}",
                f"List unresolved IDs and read the verification and final reply on {path}.",
                data.scene,
                (f"{PR} --show threads --expand-path {path}",),
                (path, "tested on ARM", "fixed in 63bd", *active),
                hidden,
                legacy_commands=timeline,
            )
            yield locate, make_review(n, mode == "sparse")
            if mode == "dense":
                review = Task(
                    f"review-{n}",
                    "Read one review and all of its discussions.",
                    data.scene,
                    ("read PRR_001",),
                    ("round 001", "fixed in 63bd", *active),
                    legacy_commands=(f"pr review-expand PRR_001 {TARGET}",),
                )
                yield review, make_review(n, False)

    for n in MESSAGE_COUNTS:
        data = Replay("diff", viewer="outsider")
        conversation = data.threads[0]
        root = conversation["comments"][0]
        messages = tuple(f"message-{i:03}" for i in range(1, n + 1))
        replies = []
        for offset, body in enumerate(messages):
            db_id = root["databaseId"] + offset
            replies.append(
                dict(
                    root,
                    id=f"PRRC_{db_id}",
                    databaseId=db_id,
                    url=f"{PR_URL}#discussion_r{db_id}",
                    body=body,
                    createdAt=timestamp(offset + 1),
                )
            )
        conversation["comments"] = replies
        thread_id = conversation["id"]
        task = Task(
            f"full-{n}",
            "Read every message exactly once.",
            data.scene,
            (f"read {thread_id}",),
            (thread_id,),
            once=messages,
            legacy_commands=(f"pr thread-expand {thread_id} {TARGET}",),
        )
        yield task, data
