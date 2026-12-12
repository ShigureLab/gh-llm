"""Read GitHub objects by ID or permalink without scanning the timeline."""

import re
from itertools import batched
from typing import TYPE_CHECKING, Any

from gh_llm import github_api as api
from gh_llm.connections import collect_nodes
from gh_llm.models import PullRequestRef
from gh_llm.threads import THREAD_FIELDS, Location, fetch_thread_nodes

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator

    from gh_llm.connections import Node
    from gh_llm.threads import ThreadIndex

_SUBJECT = "pullRequest{number headRefOid repository{nameWithOwner}}"
_BODY = "url createdAt lastEditedAt author{login} body isMinimized minimizedReason reactionGroups{content users{totalCount}}"
_THREAD = THREAD_FIELDS + _SUBJECT + " comments(first:100){" + api.REVIEW_COMMENTS + "}"
_REVIEW = (
    _SUBJECT
    + _BODY
    + """
  state submittedAt
  comments(first:100,after:$after){
    totalCount pageInfo{hasNextPage endCursor} nodes{replyTo{id} COMMENT_FIELDS}
  }
""".replace("COMMENT_FIELDS", api.REVIEW_COMMENT_FIELDS)
)
_LINK = re.compile(
    r"https://github\.com/([A-Za-z0-9-]+)/([A-Za-z0-9_.-]+)/(pull|issues)/([1-9][0-9]*)"
    r"(/files|/changes)?/?(?:#(discussion_r|r|pullrequestreview-|issuecomment-)([1-9][0-9]*))?"
)
_KINDS = {
    "IC": ("IssueComment", _BODY),
    "PRR": ("PullRequestReview", _REVIEW),
    "PRRC": ("PullRequestReviewComment", _SUBJECT + " replyTo{id}" + api.REVIEW_COMMENT_FIELDS),
    "PRRT": ("PullRequestReviewThread", _THREAD),
}


def register_read_parser(subparsers: Any, run: Callable[[list[str]], int]) -> None:
    parser = subparsers.add_parser("read", help="read threads, reviews or comments by ID, or open a GitHub link")
    parser.add_argument("target", nargs="+", help="PRRT_…, PRR_…, PRRC_… or IC_… IDs, or one GitHub URL")
    parser.add_argument(
        "--threads", metavar="N-M", help="read only this 1-based range of unresolved threads per review"
    )
    parser.set_defaults(handler=lambda args: cmd_read(args.target, run, args.threads))


def _thread_range(raw: str) -> slice:
    match = re.fullmatch(r"([1-9]\d*)(?:(?:-|\.\.)([1-9]\d*))?", raw.strip())
    if not match:
        raise RuntimeError("expected --threads N or N-M with positive thread numbers")
    start, end = sorted((int(match[1]), int(match[2] or match[1])))
    return slice(start - 1, end)


def cmd_read(targets: list[str], run: Callable[[list[str]], int], threads: str | None) -> int:
    selection = _thread_range(threads) if threads is not None else None
    expected = None
    if len(targets) == 1 and (match := _LINK.fullmatch(targets[0])):
        owner, repo, kind, number, tab, anchor, database_id = match.groups()
        if repo in {".", ".."} or (kind == "issues" and (tab or anchor not in {None, "issuecomment-"})):
            raise RuntimeError("invalid GitHub permalink")
        if selection is not None and anchor != "pullrequestreview-":
            raise RuntimeError("--threads requires a review ID or review link")
        if not anchor:
            if tab:
                raise RuntimeError("a file link needs a review comment anchor")
            return run(["pr" if kind == "pull" else "issue", "view", targets[0]])
        if anchor == "r" and not tab:
            raise RuntimeError("unsupported comment anchor")
        prefix, endpoint = {
            "issuecomment-": ("IC", "issues/comments"),
            "pullrequestreview-": ("PRR", f"pulls/{number}/reviews"),
            "discussion_r": ("PRRC", "pulls/comments"),
            "r": ("PRRC", "pulls/comments"),
        }[anchor]
        record = api._run_command_json(["gh", "api", f"repos/{owner}/{repo}/{endpoint}/{database_id}"])
        actual = _LINK.fullmatch(str(record.get("html_url") or ""))
        if (
            not actual
            or tuple(s.casefold() for s in actual.groups()[:4]) != (owner.casefold(), repo.casefold(), kind, number)
            or actual.groups()[-2:] != ("discussion_r" if anchor == "r" else anchor, database_id)
        ):
            raise RuntimeError("comment does not belong to this GitHub permalink")
        expected = PullRequestRef(owner, repo, int(number))
        target = str(record.get("node_id") or "")
        if not target.startswith(prefix + "_"):
            raise RuntimeError("permalink returned an unexpected object type")
        ids = [target]
    else:
        ids = list(dict.fromkeys(part.strip() for arg in targets for part in arg.split(",")))
    for target in ids:
        prefix, _, suffix = target.partition("_")
        if prefix not in _KINDS or not re.fullmatch(r"[A-Za-z0-9_-]+", suffix):
            raise RuntimeError("expected PRRT_, PRR_, PRRC_ or IC_ IDs or one supported GitHub URL")
        if selection is not None and prefix != "PRR":
            raise RuntimeError("--threads requires a review ID or review link")
    # Finish the whole read before emitting anything, even if the last ID fails.
    print("\n\n".join(_read_objects(ids, expected, selection)))
    return 0


def _read_objects(ids: list[str], expected: PullRequestRef | None, selection: slice | None) -> Iterator[str]:
    nodes = list(_read_nodes(ids))
    heads: dict[PullRequestRef, str] = {}
    loaded: dict[str, tuple[Node, list[Node]]] = {}
    # A later explicit thread can satisfy an earlier review or reply in the same batch.
    for node in nodes:
        if node["__typename"] == "PullRequestReviewThread":
            _, head = _subject(node)
            loaded[str(node["id"])] = node, api.complete_thread_comments(node, expected_head=head)

    anchors: dict[PullRequestRef, dict[str, Node]] = {}
    seen: set[str] = set()
    previous = None
    for node in nodes:
        kind = node["__typename"]
        if kind == "IssueComment":
            previous = None
            yield "\n".join([str(node["url"]), *_message(node)])
            continue
        ref, head = _subject(node, expected)
        if heads.setdefault(ref, head) != head:
            raise RuntimeError("PR changed while reading conversations, retry the read")
        lines: list[str] = []
        if kind == "PullRequestReviewThread":
            keys = [str(node["id"])]
        else:
            if kind == "PullRequestReview":
                lines.extend(_message(node, anchor=True))
                comments = _review_comments(node, ref, head)
            else:
                comments = [node]
            if comments and ref not in anchors:
                anchors[ref] = _thread_anchors(ref, head)
            keys = _conversations(ref, head, comments, anchors.get(ref, {}), selection, loaded)
        for key in keys:
            if key not in seen:
                lines.extend(_thread_lines(*loaded[key]))
                seen.add(key)
            elif kind == "PullRequestReview":
                lines.append(f"↳ {key} above")
        if lines:
            if ref != previous:
                lines.insert(0, _header(ref, head))
            previous = ref
            yield "\n".join(lines)


def _subject(node: Node, expected: PullRequestRef | None = None) -> tuple[PullRequestRef, str]:
    pr = api._as_dict(node.get("pullRequest"), context="pullRequest")
    repo = api._as_dict(pr.get("repository"), context="repository")
    owner, name = api._parse_repo_full_name(str(repo.get("nameWithOwner") or ""))
    ref = PullRequestRef(owner, name, api._as_int(pr.get("number"), context="PR number"))
    if expected and (
        expected.number != ref.number
        or expected.owner.casefold() != owner.casefold()
        or expected.name.casefold() != name.casefold()
    ):
        raise RuntimeError("review does not belong to this pull request")
    head = pr.get("headRefOid")
    if not isinstance(head, str) or not head:
        raise RuntimeError("missing PR head")
    return ref, head


def _header(ref: PullRequestRef, head: str) -> str:
    return f"https://github.com/{ref.owner}/{ref.name}/pull/{ref.number} head {head}"


def _root_id(comment: Node) -> str:
    root = api._as_dict_optional(comment.get("replyTo")) or comment
    return str(root["id"])


def _review_comments(review: Node, ref: PullRequestRef, head: str) -> list[Node]:
    review_id = str(review["id"])

    def fetch(after: str | None) -> Node:
        page = review if not after else api.read_node(review_id, "PullRequestReview", _REVIEW, after=after)
        if _subject(page, ref)[1] != head:
            raise RuntimeError("PR changed while reading the review, retry the read")
        return api._as_dict(page.get("comments"), context="review comments")

    return collect_nodes(fetch, name="review comments")


def _thread_anchors(ref: PullRequestRef, head: str) -> dict[str, Node]:
    """Comments identify their root, so index the PR's threads by root in GitHub order."""
    fields = THREAD_FIELDS + " root:comments(first:1){totalCount nodes{id}}"
    _, rows = fetch_thread_nodes(ref, fields, expected_head=head)
    anchors = {}
    for row in rows:
        root = api._as_dict(row.get("root"), context="thread root")
        for item in api._as_list(root.get("nodes")):
            key = api._as_dict(item, context="thread comment").get("id")
            if not isinstance(key, str) or not key:
                raise RuntimeError("missing review comment ID")
            if key in anchors:
                raise RuntimeError("ambiguous review comment location")
            anchors[key] = row
    return anchors


def _conversations(
    ref: PullRequestRef,
    head: str,
    comments: list[Node],
    anchors: dict[str, Node],
    selection: slice | None,
    loaded: dict[str, tuple[Node, list[Node]]],
) -> list[str]:
    known = {str(comment["id"]): comment for comment in comments}
    by_root: dict[str, set[str]] = {}
    for key, comment in known.items():
        by_root.setdefault(_root_id(comment), set()).add(key)
    matches = [(root, row) for root, row in anchors.items() if root in by_root]
    if len(matches) != len(by_root):
        raise RuntimeError("could not locate every requested conversation on this pull request")
    if any(not isinstance(row.get("isResolved"), bool) for _, row in matches):
        raise RuntimeError("missing review thread resolution")
    if selection is not None:
        matches = [(root, row) for root, row in matches if not row["isResolved"]][selection]
        if not matches:
            raise RuntimeError("no unresolved conversations matched --threads")

    # One-message threads already have a complete body in the review.
    for root, row in matches:
        anchor = api._as_dict(row["root"], context="thread root")
        if anchor.get("totalCount") == 1 and root in known:
            loaded.setdefault(str(row["id"]), (row, [known[root]]))
    keys = [str(row["id"]) for _, row in matches]
    loaded.update(load_threads(ref, head, (key for key in keys if key not in loaded)))
    for root, row in matches:
        thread, messages = loaded[str(row["id"])]
        if thread.get("isResolved") != row["isResolved"] or not messages or messages[0]["id"] != root:
            raise RuntimeError("conversation changed during the read")
        if not by_root[root].issubset(str(c["id"]) for c in messages):
            raise RuntimeError("a requested comment is missing from its conversation")
    return keys


def load_threads(ref: PullRequestRef, head: str, ids: Iterable[str]) -> dict[str, tuple[Node, list[Node]]]:
    """Fetch only the conversations whose full messages we still need."""
    result = {}
    for thread in _read_nodes(ids):
        if _subject(thread, ref)[1] != head:
            raise RuntimeError("PR changed while reading conversations, retry the read")
        result[str(thread["id"])] = thread, api.complete_thread_comments(thread, expected_head=head)
    return result


def expand_thread_paths(
    ref: PullRequestRef,
    index: ThreadIndex,
    paths: list[str],
    *,
    show_minimized: bool,
    show_details: bool,
    collapse_authors: tuple[str, ...],
) -> dict[str, list[str]]:
    """Replace matching previews with the discussion, without changing the index's scope."""
    selected = {row.id: row for row in index.threads if row.location.path in paths}
    loaded = load_threads(ref, index.head, selected)
    expanded = {}
    for key, row in selected.items():
        thread, messages = loaded[key]
        if (
            thread.get("isResolved") is not row.resolved
            or Location.parse(thread) != row.location
            or len(messages) != row.comments
            or (row.root and row.root.id != messages[0]["id"])
            or (row.latest and row.latest.id != messages[-1]["id"])
        ):
            raise RuntimeError("discussion changed during path expansion, retry the read")
        expanded[key] = _thread_lines(
            thread,
            messages,
            show_minimized=show_minimized,
            show_details=show_details,
            collapse_authors=collapse_authors,
        )
    return expanded


def _read_nodes(ids: Iterable[str]) -> Iterator[Node]:
    """Fetch up to 100 objects per request and verify their types and order."""
    for group in batched(ids, 100, strict=False):
        kinds = [_KINDS[key.partition("_")[0]] for key in group]
        if len(group) == 1:
            yield api.read_node(group[0], *kinds[0])
            continue
        variables: dict[str, str | int] = {f"t{i}": key for i, key in enumerate(group)}
        params = ",".join(f"${key}:ID!" for key in variables)
        keys = ",".join(f"${key}" for key in variables)
        fields = " ".join(f"... on {kind}{{{body}}}" for kind, body in dict.fromkeys(kinds))
        cursor = ",$after:String" if "after:$after" in fields else ""
        query = f"query({params}{cursor}){{nodes(ids:[{keys}]){{id __typename {fields}}}}}"
        payload = api._run_graphql_payload(query, variables)
        data = api._as_dict(payload.get("data"), context="data")
        rows = api._as_list(data.get("nodes"))
        if payload.get("errors") or len(rows) != len(group):
            raise RuntimeError("incomplete GitHub node response")
        for key, (kind, _), row in zip(group, kinds, rows, strict=True):
            node = api._as_dict_optional(row)
            if not node or node.get("id") != key or node.get("__typename") != kind:
                raise RuntimeError(f"{kind} {key} not found or incomplete")
            yield node


def _message(node: Node, *, anchor: bool = False) -> tuple[str, str]:
    author = api._get_login(node.get("author"))
    timestamp = node.get("submittedAt") or node.get("createdAt")
    label = f"{node['id']} @{author} {timestamp}"
    if anchor:
        fragment = str(node.get("url") or "").partition("#")[2]
        if fragment:
            label += f" #{fragment}"
    if node.get("state"):
        label += f" {node['state']}"
    if node.get("lastEditedAt"):
        label += f" edited {node['lastEditedAt']}"
    if node.get("isMinimized"):
        label += f" [minimized {node.get('minimizedReason') or ''}]"
    if reactions := api._format_reactions(node.get("reactionGroups")):
        label += f" {reactions}"
    return label, str(node.get("body") or "")


def _thread_lines(
    thread: Node,
    comments: list[Node],
    *,
    show_minimized: bool = True,
    show_details: bool = True,
    collapse_authors: tuple[str, ...] = (),
) -> list[str]:
    if not isinstance(thread.get("isResolved"), bool):
        raise RuntimeError("missing review thread resolution")
    status = "resolved" if thread["isResolved"] else "unresolved"
    lines = [f"## {thread['id']} {status} {Location.parse(thread)} ({len(comments)})"]
    if comments and (diff := comments[0].get("diffHunk")):
        lines.extend(["~~~diff", str(diff), "~~~"])
    last_review = None
    collapsed = {author.casefold() for author in collapse_authors}
    for comment in comments:
        review = api._as_dict_optional(comment.get("pullRequestReview"))
        if review and review.get("id") != last_review:
            last_review = review.get("id")
            lines.append(f"review {last_review}")
        label, body = _message(comment, anchor=True)
        author = api._get_login(comment.get("author")).casefold()
        if (comment.get("isMinimized") and not show_minimized) or author in collapsed:
            body = "[collapsed]"
        elif not show_details:
            body = api._collapse_details_blocks(body)
        lines.extend([label, body])
    return lines
