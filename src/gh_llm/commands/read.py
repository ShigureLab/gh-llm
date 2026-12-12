"""Resolve one GitHub object and render its source without scanning the timeline."""

import re
from itertools import batched
from typing import TYPE_CHECKING, Any

from gh_llm import github_api as api
from gh_llm.connections import collect_nodes
from gh_llm.models import PullRequestRef
from gh_llm.threads import THREAD_FIELDS, Location, fetch_thread_nodes

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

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
    "IC": "IssueComment",
    "PRR": "PullRequestReview",
    "PRRC": "PullRequestReviewComment",
    "PRRT": "PullRequestReviewThread",
}


def register_read_parser(subparsers: Any, run: Callable[[list[str]], int]) -> None:
    parser = subparsers.add_parser("read", help="read one thread, review, comment or GitHub permalink")
    parser.add_argument("target", help="PRRT_…, PRR_…, PRRC_…, IC_… or a GitHub PR, issue or comment URL")
    parser.set_defaults(handler=lambda args: cmd_read(args.target, run))


def cmd_read(target: str, run: Callable[[list[str]], int]) -> int:
    expected = None
    if match := _LINK.fullmatch(target):
        owner, repo, kind, number, tab, anchor, database_id = match.groups()
        if repo in {".", ".."} or (kind == "issues" and (tab or anchor not in {None, "issuecomment-"})):
            raise RuntimeError("invalid GitHub permalink")
        if not anchor:
            if tab:
                raise RuntimeError("a file link needs a review comment anchor")
            return run(["pr" if kind == "pull" else "issue", "view", target])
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

    if not re.fullmatch(r"(?:IC|PRRC|PRR|PRRT)_[A-Za-z0-9_-]+", target):
        raise RuntimeError("expected a PRRT_, PRR_, PRRC_ or IC_ ID or a supported GitHub URL")
    kind = _KINDS[target.split("_", 1)[0]]
    if kind == "IssueComment":
        node = api.read_node(target, kind, _BODY)
        lines = [str(node["url"]), *_message(node)]
    elif kind == "PullRequestReviewThread":
        node = api.read_node(target, kind, _THREAD)
        ref, head = _subject(node)
        lines = [_header(ref, head), *_thread_lines(node, api.complete_thread_comments(node, expected_head=head))]
    elif kind == "PullRequestReviewComment":
        node = api.read_node(target, kind, _SUBJECT + " replyTo{id}" + api.REVIEW_COMMENT_FIELDS)
        ref, head = _subject(node, expected)
        threads = _conversations(ref, head, [node])
        lines = [_header(ref, head), *threads]
    else:
        lines = _read_review(target, expected)
    print("\n".join(lines))
    return 0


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


def _read_review(review_id: str, expected: PullRequestRef | None) -> list[str]:
    review = api.read_node(review_id, "PullRequestReview", _REVIEW)
    ref, head = _subject(review, expected)

    def fetch(after: str | None) -> Node:
        page = review if not after else api.read_node(review_id, "PullRequestReview", _REVIEW, after=after)
        if _subject(page, ref)[1] != head:
            raise RuntimeError("PR changed while reading the review, retry the read")
        return api._as_dict(page.get("comments"), context="review comments")

    comments = collect_nodes(fetch, name="review comments")
    lines = [_header(ref, head), *_message(review, anchor=True)]
    if comments:
        lines += _conversations(ref, head, comments)
    return lines


def _conversations(ref: PullRequestRef, head: str, comments: list[Node]) -> list[str]:
    # A review comment exposes its root but no direct link to its review thread.
    roots = {_root_id(comment) for comment in comments}
    known = {str(comment["id"]): comment for comment in comments}
    fields = THREAD_FIELDS + " root:comments(first:1){totalCount nodes{id}}"
    _, rows = fetch_thread_nodes(ref, fields, expected_head=head)
    matches: dict[str, Node] = {}
    singletons: dict[str, Node] = {}
    for row in rows:
        root = api._as_dict(row.get("root"), context="thread root")
        for item in api._as_list(root.get("nodes")):
            root_id = str(api._as_dict(item, context="thread comment").get("id"))
            if root_id in roots:
                if root_id in matches:
                    raise RuntimeError("ambiguous review comment location")
                matches[root_id] = row
                # The review already supplied the full body of a one-message conversation.
                if root.get("totalCount") == 1 and root_id in known:
                    singletons[root_id] = known[root_id]
    if matches.keys() != roots:
        raise RuntimeError("could not locate every requested conversation on this pull request")
    ids = (str(row["id"]) for root, row in matches.items() if root not in singletons)
    expanded = load_threads(ref, head, ids)
    lines: list[str] = []
    found: set[str] = set()
    for root, thread in matches.items():
        if root in singletons:
            messages = [singletons[root]]
        else:
            thread, messages = expanded[str(thread["id"])]
        if not messages or messages[0]["id"] != root:
            raise RuntimeError("conversation root changed during the read")
        found.update(str(c["id"]) for c in messages)
        lines.extend(_thread_lines(thread, messages))
    if not found.issuperset(known):
        raise RuntimeError("a requested comment is missing from its conversation")
    return lines


def load_threads(ref: PullRequestRef, head: str, ids: Iterable[str]) -> dict[str, tuple[Node, list[Node]]]:
    """Fetch only the conversations whose full messages we still need."""
    result = {}
    for group in batched(ids, 100, strict=False):
        for thread in _thread_batch(group):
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


def _thread_batch(ids: tuple[str, ...]) -> list[Node]:
    if len(ids) == 1:
        return [api.read_node(ids[0], "PullRequestReviewThread", _THREAD)]
    variables: dict[str, str | int] = {f"t{i}": tid for i, tid in enumerate(ids)}
    params = ",".join(f"$t{i}:ID!" for i in range(len(ids)))
    keys = ",".join(f"$t{i}" for i in range(len(ids)))
    query = f"query({params}){{nodes(ids:[{keys}]){{... on PullRequestReviewThread{{{_THREAD}}}}}}}"
    payload = api._run_graphql_payload(query, variables)
    data = api._as_dict(payload.get("data"), context="data")
    nodes = [api._as_dict(row, context="thread") for row in api._as_list(data.get("nodes"))]
    if payload.get("errors") or tuple(row.get("id") for row in nodes) != ids:
        raise RuntimeError("missing or mismatched review threads")
    return nodes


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
            body, _ = api._collapse_details_blocks(body)
        lines.extend([label, body])
    return lines
