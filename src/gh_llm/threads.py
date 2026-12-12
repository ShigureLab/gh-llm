"""Independent, paginated review-thread inventory for PR inspection."""

import re
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING

from gh_llm import github_api as api, pager
from gh_llm.connections import collect_nodes
from gh_llm.invocation import display_command_with
from gh_llm.models import PullRequestRef

if TYPE_CHECKING:
    from gh_llm.connections import Node


THREAD_FIELDS = """
  id isResolved isOutdated path subjectType diffSide startDiffSide
  line startLine originalLine originalStartLine
"""
_PREVIEW_FIELDS = "id url author{login} body createdAt lastEditedAt isMinimized minimizedReason"
INDEX_FIELDS = (
    THREAD_FIELDS
    + f"""
  root:comments(first:1){{totalCount nodes{{{_PREVIEW_FIELDS}}}}}
  latest:comments(last:1){{nodes{{{_PREVIEW_FIELDS}}}}}
"""
)
_THREADS_QUERY = """
query($owner:String!,$name:String!,$number:Int!,$after:String){
  repository(owner:$owner,name:$name){
    pullRequest(number:$number){
      number headRefOid updatedAt
      reviewThreads(first:100,after:$after){
        totalCount pageInfo{hasNextPage endCursor}
        nodes{FIELDS}
      }
    }
  }
}
"""
_REPO = r"([\w.-]+)/([\w.-]+)"
_PR_URL = re.compile(rf"https://github\.com/{_REPO}/pull/([1-9][0-9]*)/?")


def explicit_ref(selector: str | None, repo: str | None) -> PullRequestRef | None:
    """A fully qualified selector needs no checkout or separate metadata query."""
    if match := _PR_URL.fullmatch(selector or ""):
        owner, name, number = match.groups()
        if repo and f"{owner}/{name}".casefold() != repo.casefold():
            raise RuntimeError("PR URL does not match --repo")
        return PullRequestRef(owner, name, int(number))
    if repo and selector and re.fullmatch(r"[1-9][0-9]*", selector):
        match = re.fullmatch(_REPO, repo)
        if not match:
            raise RuntimeError("expected --repo OWNER/REPO")
        return PullRequestRef(*match.groups(), int(selector))
    return None


def fetch_thread_nodes(ref: PullRequestRef, fields: str, *, expected_head: str | None = None) -> tuple[str, list[Node]]:
    """Fetch only the requested fields and pin pagination to the same PR revision."""
    head = expected_head
    updated_at = None

    def fetch(after: str | None) -> Node:
        nonlocal head, updated_at
        variables: dict[str, str | int] = {"owner": ref.owner, "name": ref.name, "number": ref.number}
        if after:
            variables["after"] = after
        payload = api._run_graphql_payload(_THREADS_QUERY.replace("FIELDS", fields), variables)
        if payload.get("errors"):
            raise RuntimeError("incomplete review thread response")
        data = api._as_dict(payload.get("data"), context="data")
        repo = api._as_dict(data.get("repository"), context="repository")
        pr = api._as_dict(repo.get("pullRequest"), context="pullRequest")
        oid = api._as_optional_str(pr.get("headRefOid"))
        if pr.get("number") != ref.number or not oid:
            raise RuntimeError("missing or mismatched PR identity in review threads")
        if (head and head != oid) or (updated_at and updated_at != pr.get("updatedAt")):
            raise RuntimeError("PR changed while reading review threads, retry the read")
        head = oid
        updated_at = pr.get("updatedAt")
        return api._as_dict(pr.get("reviewThreads"), context="reviewThreads")

    rows = collect_nodes(fetch, name="review threads")
    assert head
    return head, rows


@dataclass(frozen=True)
class Location:
    path: str
    side: str | None
    start_side: str | None
    line: int | None
    start_line: int | None
    original_line: int | None
    original_start_line: int | None
    file_level: bool
    outdated: bool

    @classmethod
    def parse(cls, node: Node) -> Location:
        path = api._as_optional_str(node.get("path"))
        outdated = node.get("isOutdated")
        if not path or not isinstance(outdated, bool):
            raise RuntimeError("incomplete review thread location")
        return cls(
            path,
            api._as_optional_str(node.get("diffSide")),
            api._as_optional_str(node.get("startDiffSide")),
            api._as_optional_int(node.get("line")),
            api._as_optional_int(node.get("startLine")),
            api._as_optional_int(node.get("originalLine")),
            api._as_optional_int(node.get("originalStartLine")),
            node.get("subjectType") == "FILE",
            outdated,
        )

    def __str__(self) -> str:
        where = self.path
        if self.file_level:
            where += " [file]"
        elif self.line or self.original_line:
            start = self.start_line if self.line else self.original_start_line
            side = self.side or "?"
            start_side = self.start_side or side
            distinct = start != (self.line or self.original_line) or start_side != side
            span = f"{start_side[0]}{start}-" if start and distinct else ""
            where += f":{span}{side[0]}{self.line or self.original_line}"
            if not self.line:
                where += " [original]"
        if self.outdated:
            where += " [outdated]"
        return where


@dataclass(frozen=True)
class Preview:
    id: str
    url: str
    author: str
    created_at: str
    edited_at: str | None
    text: str
    truncated: bool
    hidden: str | None

    def __str__(self) -> str:
        edited = f" edited {self.edited_at}" if self.edited_at else ""
        body = f"[{self.hidden}]" if self.hidden else self.text + ("…" if self.truncated else "")
        return f"@{self.author} {self.created_at}{edited} {body}"


@dataclass(frozen=True)
class ThreadRow:
    id: str
    resolved: bool
    location: Location
    comments: int
    root: Preview | None
    latest: Preview | None

    @property
    def last_post(self) -> str:
        last = self.latest or self.root
        return last.created_at if last else ""


@dataclass(frozen=True)
class ThreadIndex:
    repo: str
    number: int
    head: str
    fetched_at: str
    total: int
    unresolved: int
    threads: tuple[ThreadRow, ...]

    def to_dict(self) -> Node:
        return {"schema": "gh-llm.threads.v1", **asdict(self)}

    def render(self, *, standalone: bool) -> list[str]:
        lines = []
        if standalone:
            lines.append(f"{self.repo}#{self.number} head {self.head} fetched_at {self.fetched_at}")
        lines.append(
            f"## Review threads ({self.unresolved} unresolved / {self.total} total, {len(self.threads)} shown)"
        )
        for row in self.threads:
            status = " [resolved]" if row.resolved else ""
            lines.append(f"- {row.id}{status} {row.location} ({row.comments})")
            if row.root:
                lines.append(f"  {row.root}")
            if row.latest:
                lines.append(f"  ↳ {row.latest}")
        if self.threads:
            lines.append(display_command_with("read <PRRT_id>"))
        return lines


def fetch_thread_index(
    ref: PullRequestRef,
    *,
    expected_head: str | None = None,
    show_resolved: bool = False,
    show_minimized: bool = False,
    show_details: bool = False,
    collapse_authors: tuple[str, ...] = (),
) -> ThreadIndex:
    fetched_at = pager.current_timestamp_utc()
    head, nodes = fetch_thread_nodes(ref, INDEX_FIELDS, expected_head=expected_head)
    collapsed = {author.casefold() for author in collapse_authors}

    def preview(connection: Node) -> Preview:
        comments = api._as_list(connection.get("nodes"))
        if len(comments) != 1:
            raise RuntimeError("incomplete review thread preview")
        comment = api._as_dict(comments[0], context="review comment")
        if not all(comment.get(field) for field in ("id", "url", "createdAt")):
            raise RuntimeError("missing review comment identity")
        author = api._get_login(comment.get("author"))
        hidden = None
        if comment.get("isMinimized") and not show_minimized:
            hidden = f"minimized {comment.get('minimizedReason') or ''}".strip()
        elif author.casefold() in collapsed:
            hidden = "collapsed"
        text = "" if hidden else str(comment.get("body") or "")
        if not show_details:
            text, _ = api._collapse_details_blocks(text)
        text = " ".join(text.split())
        text = re.sub(r"^!\[([^\]]*)\]\([^)]+\)\s*", r"[\1] ", text)
        return Preview(
            str(comment["id"]),
            str(comment["url"]),
            author,
            str(comment["createdAt"]),
            api._as_optional_str(comment.get("lastEditedAt")),
            text[:110],
            len(text) > 110,
            hidden,
        )

    rows: list[ThreadRow] = []
    unresolved = 0
    for node in nodes:
        resolved = node.get("isResolved")
        if not isinstance(resolved, bool):
            raise RuntimeError("missing review thread resolution")
        if resolved and not show_resolved:
            continue
        if not resolved:
            unresolved += 1
        root = api._as_dict(node.get("root"), context="thread root")
        count = api._as_int(root.get("totalCount"), context="thread comment count")
        if count < 0:
            raise RuntimeError("invalid thread comment count")
        first = preview(root) if count else None
        last = preview(api._as_dict(node.get("latest"), context="last reply")) if count > 1 else None
        rows.append(ThreadRow(str(node["id"]), resolved, Location.parse(node), count, first, last))
    rows.sort(key=lambda row: row.last_post, reverse=True)
    return ThreadIndex(f"{ref.owner}/{ref.name}", ref.number, head, fetched_at, len(nodes), unresolved, tuple(rows))
