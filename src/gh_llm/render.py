import json
import re
import shlex
from datetime import UTC
from typing import TYPE_CHECKING, cast

from gh_llm.commands.options import format_timeline_window_marker, format_timestamp_utc, parse_timeline_window
from gh_llm.invocation import display_command, display_command_with
from gh_llm.merge_render import render_merge_actions
from gh_llm.pager import DEFAULT_PAGE_SIZE
from gh_llm.previews import TIMELINE_PREVIEW_CHARS, description_excerpt, inline_excerpt
from gh_llm.stack_render import render_stack_mergeability

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from gh_llm.models import CheckItem, CheckResults, PullRequestMeta, TimelineContext, TimelineEvent, TimelinePage


DETAILS_BLOCK_RE = re.compile(r"(?is)<details\b[^>]*>(.*?)</details>")
SUMMARY_RE = re.compile(r"(?is)<summary\b[^>]*>(.*?)</summary>")


def render_header(context: TimelineContext) -> list[str]:
    return [*render_frontmatter(context), "", *render_description(context)]


def render_overview_header(meta: PullRequestMeta, fetched_at: str) -> list[str]:
    status = f"{meta.state} · draft" if meta.is_draft else meta.state
    labels = f" · {', '.join(meta.labels)}" if meta.labels else ""
    lines = [f"# {meta.title}", f"{meta.url} · {status} · @{meta.author}{labels}"]
    if meta.kind == "pr":
        branch = meta.head_ref_name or "?"
        if meta.head_ref_repo and meta.head_ref_repo != f"{meta.ref.owner}/{meta.ref.name}":
            branch = f"{meta.head_ref_repo}:{branch}"
        if meta.head_ref_deleted:
            branch += " [deleted]"
        noun = "file" if meta.changed_files == 1 else "files"
        files = f" · {meta.changed_files} {noun}" if meta.changed_files is not None else ""
        lines.append(f"{meta.base_ref_name or '?'} ← {branch}{files} · head {meta.head_ref_oid or 'UNKNOWN'}")
    lines.append(f"updated_at: {meta.updated_at} · fetched_at: {fetched_at}")
    return lines


def render_frontmatter(context: TimelineContext) -> list[str]:
    is_issue = context.kind == "issue"
    key = "issue" if is_issue else "pr"
    lines = [
        "---",
        f"{key}: {context.number}",
        f"repo: {context.owner}/{context.name}",
        f"title: {json.dumps(context.title, ensure_ascii=False)}",
        f"url: {context.url}",
        f"author: {context.author}",
        f"state: {context.state}",
        f"labels: {json.dumps(list(context.labels), ensure_ascii=False)}",
        *([] if is_issue else [f"draft: {str(context.is_draft).lower()}"]),
        f"updated_at: {context.updated_at}",
        f"fetched_at: {context.fetched_at}",
    ]
    if context.timeline_loaded:
        lines.extend(
            [
                f"timeline_events: {context.total_count}",
                *(
                    [f"timeline_events_unfiltered: {context.timeline_unfiltered_count}"]
                    if context.timeline_filtered
                    else []
                ),
                *([f"timeline_after: {context.timeline_after}"] if context.timeline_after else []),
                *([f"timeline_before: {context.timeline_before}"] if context.timeline_before else []),
                *(
                    [f"auto_collapse_authors: {json.dumps(list(context.auto_collapse_authors), ensure_ascii=False)}"]
                    if context.auto_collapse_authors
                    else []
                ),
                f"page_size: {context.page_size}",
                f"total_pages: {context.total_pages}",
            ]
        )
    if context.kind == "pr":
        if context.is_merged and context.state != "MERGED":
            lines.append("is_merged: true")
        if context.head_ref_repo:
            lines.append(f"head_ref_repo: {context.head_ref_repo}")
        if context.head_ref_name:
            lines.append(f"head_ref_name: {context.head_ref_name}")
        if context.head_ref_oid:
            lines.append(f"head_ref_oid: {context.head_ref_oid}")
        if context.head_ref_deleted is not None:
            lines.append(f"head_ref_deleted: {str(context.head_ref_deleted).lower()}")
        if context.base_ref_name:
            lines.append(f"base_ref_name: {context.base_ref_name}")
        if context.stack:
            stack = context.stack
            lines.extend(
                [
                    f"stack: {stack.number}",
                    f"stack_position: {stack.position}",
                    f"stack_size: {stack.size}",
                    f"stack_base_ref_name: {stack.base_ref_name}",
                ]
            )
        elif not context.stack_supported:
            lines.append("stack_supported: false")
    lines.append("---")
    return lines


def render_diff_actions(context: TimelineContext) -> list[str]:
    if context.kind == "issue":
        return []
    repo = f"{context.owner}/{context.name}"
    lines = [f"Δ PR diff: `gh pr diff {context.number} --repo {repo}`"]
    if context.stack:
        lines.append(
            f"Diff scope: this PR only (`{context.base_ref_name}` → `{context.head_ref_name}`); "
            f"stack target: `{context.stack.base_ref_name}`. Review line numbers belong to this PR's diff."
        )
    return lines


def render_description(context: TimelineContext, *, preview: bool = False) -> list[str]:
    description = context.body.strip() or "(no description)"
    repo = f"{context.owner}/{context.name}"
    continuation = []
    description, partial = description_excerpt(description, context.title) if preview else (description, False)
    if partial:
        command = display_command_with(f"{context.kind} view {context.number} --repo {repo} --show description")
        continuation = [f"Full description · `{command}`"]
    is_issue = context.kind == "issue"
    noun_title = "Issue" if is_issue else "PR"
    description_tag = "description"
    description_title = "## Description"
    edit_cmd = (
        f"gh issue edit {context.number} --repo {repo} --body '<issue_description_markdown>'"
        if is_issue
        else f"gh pr edit {context.number} --repo {repo} --body '<pr_description_markdown>'"
    )
    body_placeholder = (
        "⌨ issue_body: '<issue_description_markdown>'" if is_issue else "⌨ pr_body: '<pr_description_markdown>'"
    )
    return [
        description_title,
        *([f"Reactions: {context.pr_reactions_summary}"] if context.pr_reactions_summary else []),
        *(
            [
                body_placeholder,
                f"⏎ Edit {noun_title} description via gh: `{edit_cmd}`",
            ]
            if context.can_edit_pr_body
            else []
        ),
        f"<{description_tag}>",
        *description.splitlines(),
        f"</{description_tag}>",
        *continuation,
    ]


type ThreadPositions = dict[str, tuple[int, int]]


def render_history(
    context: TimelineContext,
    first_page: TimelinePage,
    last_page: TimelinePage | None,
    fetch_page: Callable[[int], TimelinePage],
) -> list[str]:
    seen: ThreadPositions = {}
    lines = ["## Timeline", "", *render_page(1, context, first_page, seen)]
    if last_page is None:
        return lines
    pages = [(context.total_pages, last_page)]
    if context.total_pages > 2 and context.total_count % context.page_size:
        previous = context.total_pages - 1
        pages.insert(0, (previous, fetch_page(previous)))
    gap = render_hidden_gap(context, range(2, pages[0][0]))
    if gap:
        lines.extend(["", *gap])
    for number, page in pages:
        lines.extend(["", *render_page(number, context, page, seen)])
    return lines


def render_page(
    page_number: int, context: TimelineContext, page: TimelinePage, seen: ThreadPositions | None = None
) -> list[str]:
    if seen is None:
        seen = {}
    lines = [f"### Page {page_number}/{context.total_pages}"]
    if not page.items:
        lines.append("(no events on this page)")
        return lines

    for index, item in zip(
        _page_indexes(page_number=page_number, context=context, page=page), page.items, strict=False
    ):
        lines.extend(_render_item(index=index, event=item, context=context, command_group=context.kind, seen=seen))
    return lines


def render_recent(context: TimelineContext, page: TimelinePage) -> list[str]:
    """Bound the first read while keeping source IDs and a route to the full history."""
    lines = [f"## Recent activity (last {len(page.items)} of {page.total_count})"]
    collapsed = {author.casefold() for author in context.auto_collapse_authors}
    for event in page.items:
        label = f"{format_timestamp_utc(event.timestamp)} {event.kind} @{event.actor_login or event.actor}"
        if event.auto_collapse_kind or event.kind == "push/commit":
            label += f" {event.source_id}"
        if event.last_edited_at:
            label += f" edited {format_timestamp_utc(event.last_edited_at)}"
        if event.auto_collapse_kind and (event.actor_login or "").casefold() in collapsed:
            text = "[collapsed]"
        else:
            source = event.summary
            if source.lstrip().startswith("<!--") and event.full_text:
                source = event.full_text
            text, clipped = inline_excerpt(source, TIMELINE_PREVIEW_CHARS)
            if clipped:
                text += "…"
            if event.kind.startswith("review/") and text == f"review state: {event.kind[7:]}":
                text = ""
        lines.append(f"- {label}" + (f" · {text}" if text else ""))
    if page.total_count:
        command = display_command_with(
            f"{context.kind} view {context.number} --repo {context.owner}/{context.name} --show timeline"
        )
        lines.append(f"History · `{command}{_timeline_expand_flags(context)}`")
    return lines


def render_pr_actions(context: TimelineContext, *, include_diff: bool = True, include_manage: bool = True) -> list[str]:
    repo = f"{context.owner}/{context.name}"
    lines = ["## Actions"]
    if include_diff:
        lines.extend(render_diff_actions(context))
    if include_manage:
        close_or_reopen_lines: list[str] = []
        if context.state == "OPEN":
            close_or_reopen_lines.append(f"⏎ Close PR via gh: `gh pr close {context.number} --repo {repo}`")
        elif context.state == "CLOSED" and not context.is_merged:
            close_or_reopen_lines.append(f"⏎ Reopen PR via gh: `gh pr reopen {context.number} --repo {repo}`")

        branch_lines: list[str] = []
        if context.state in {"CLOSED", "MERGED"}:
            if (
                context.head_ref_deleted is True
                and context.head_ref_repo
                and context.head_ref_name
                and context.head_ref_oid
            ):
                branch_lines.append(
                    "⏎ Restore head branch via gh: "
                    f"`gh api repos/{context.head_ref_repo}/git/refs -X POST -f ref='refs/heads/{context.head_ref_name}' -f sha={context.head_ref_oid}`"
                )
            elif context.head_ref_deleted is False and context.head_ref_name and context.head_ref_repo:
                branch_lines.append(
                    f"⏎ Delete head branch via gh: `gh api -X DELETE repos/{context.head_ref_repo}/git/refs/heads/{context.head_ref_name}`"
                )

        lines.extend(
            [
                "⌨ comment_body: '<comment_body>'",
                f"⏎ Comment via gh: `gh pr comment {context.number} --repo {repo} --body '<comment_body>'`",
                *close_or_reopen_lines,
                "⌨ labels_csv: '<label1>,<label2>'",
                f"⏎ Add labels via gh: `gh pr edit {context.number} --repo {repo} --add-label '<label1>,<label2>'`",
                f"⏎ Remove labels via gh: `gh pr edit {context.number} --repo {repo} --remove-label '<label1>,<label2>'`",
                "⌨ reviewers_csv: '<reviewer1>,<reviewer2>'",
                f"⏎ Request review via gh: `gh pr edit {context.number} --repo {repo} --add-reviewer '<reviewer1>,<reviewer2>'`",
                "⌨ assignees_csv: '<assignee1>,<assignee2>'",
                f"⏎ Assign via gh: `gh pr edit {context.number} --repo {repo} --add-assignee '<assignee1>,<assignee2>'`",
                *branch_lines,
            ]
        )
    return lines


def render_issue_actions(context: TimelineContext) -> list[str]:
    repo = f"{context.owner}/{context.name}"
    close_or_reopen_lines: list[str] = []
    if context.state == "OPEN":
        close_or_reopen_lines.append(f"⏎ Close issue via gh: `gh issue close {context.number} --repo {repo}`")
    elif context.state == "CLOSED":
        close_or_reopen_lines.append(f"⏎ Reopen issue via gh: `gh issue reopen {context.number} --repo {repo}`")
    return [
        "## Actions",
        "⌨ comment_body: '<comment_body>'",
        f"⏎ Comment via gh: `gh issue comment {context.number} --repo {repo} --body '<comment_body>'`",
        *close_or_reopen_lines,
        "⌨ labels_csv: '<label1>,<label2>'",
        f"⏎ Add labels via gh: `gh issue edit {context.number} --repo {repo} --add-label '<label1>,<label2>'`",
        f"⏎ Remove labels via gh: `gh issue edit {context.number} --repo {repo} --remove-label '<label1>,<label2>'`",
        "⌨ assignees_csv: '<assignee1>,<assignee2>'",
        f"⏎ Assign via gh: `gh issue edit {context.number} --repo {repo} --add-assignee '<assignee1>,<assignee2>'`",
    ]


def render_checks_section(
    *,
    context: TimelineContext,
    checks: CheckResults,
    show_all: bool,
    is_open: bool,
    head_shown: bool = False,
) -> list[str]:
    repo = f"{context.owner}/{context.name}"
    if not is_open and not show_all:
        return [
            "## Checks",
            f"Closed PR: checks are hidden by default. ⏎ run `{display_command_with(f'pr checks --pr {context.number} --repo {repo} --all')}`",
            "",
        ]

    items = checks.items
    visible = items if show_all else [item for item in items if not item.passed]
    hidden_count = max(0, len(items) - len(visible))
    lines = ["## Checks"]
    if checks.head_oid and not head_shown:
        lines.append(f"Head snapshot: {checks.head_oid}")
    if not is_open:
        lines.append("Historical head checks; current branch requirements are not evaluated.")
    if checks.required_base_ref:
        lines.append(f"Required checks target: `{checks.required_base_ref}` (stack base)")
        if not checks.requirements_known:
            lines.append(
                "Required check configuration is partially unavailable; missing required checks may not be listed."
            )
    if any(item.workflow for item in items):
        lines.append("Showing the latest reported run of each workflow/event for this head.")
    if not visible:
        if items:
            lines.append(f"{len(items)} passed.")
        else:
            lines.append("(no checks found)")
    else:
        for idx, item in enumerate(visible, start=1):
            lines.append(f"{idx}. [{item.status}] {item.name} ({item.kind})")
            details = []
            if item.required is not None:
                details.append("required" if item.required else "optional")
            if item.workflow:
                details.append(f"workflow: {item.workflow}")
            if item.app_id is not None:
                details.append(f"app: {item.app_id}")
            if details:
                lines.append("   " + ", ".join(details))
            if item.run_id is not None:
                if item.job_id is not None:
                    lines.append(f"   ⏎ logs: `gh run view {item.run_id} --job {item.job_id} --log --repo {repo}`")
                else:
                    lines.append(f"   ⏎ logs: `gh run view {item.run_id} --log --repo {repo}`")
            elif item.details_url:
                lines.append(f"   ⏎ details: `{item.details_url}`")
    if show_all:
        lines.append(
            f"⏎ show only non-passed: `{display_command_with(f'pr checks --pr {context.number} --repo {repo}')}`"
        )
    elif hidden_count > 0 and visible:
        lines.append(
            f"{hidden_count} passed checks hidden. ⏎ show all: `{display_command_with(f'pr checks --pr {context.number} --repo {repo} --all')}`"
        )
    return lines


def render_mergeability_section(
    *,
    context: TimelineContext,
    checks: Sequence[CheckItem],
    requirements_known: bool | None = None,
    include_actions: bool = True,
) -> list[str]:
    if context.stack:
        return render_stack_mergeability(
            context, checks, requirements_known=requirements_known, include_actions=include_actions
        )
    if not context.stack_supported:
        return [
            "## Mergeability",
            "Status: Unknown; native stack metadata is unavailable.",
            "Merge scope cannot be determined; refresh the PR once native stack metadata is available.",
            "",
        ]
    lines = ["## Mergeability"]
    repo = f"{context.owner}/{context.name}"
    if context.is_merged or context.state == "MERGED":
        lines.append("Status: Already merged")
        details: list[str] = []
        merge_state = (context.merge_state_status or "").upper()
        mergeable = (context.mergeable or "").upper()
        review_decision = (context.review_decision or "").upper()
        if merge_state:
            details.append(f"merge_state: {merge_state}")
        if mergeable:
            details.append(f"mergeable: {mergeable}")
        if review_decision:
            details.append(f"review_decision: {review_decision}")
        if details:
            lines.append("Details: " + ", ".join(details))
        lines.append("")
        return lines

    if context.state == "CLOSED":
        return [*lines, "Status: Closed without merging"]
    merge_state = (context.merge_state_status or "UNKNOWN").upper()
    mergeable = (context.mergeable or "UNKNOWN").upper()
    review_decision = (context.review_decision or "").upper()

    blockers: list[str] = []
    if context.is_draft or merge_state == "DRAFT":
        blockers.append("Draft pull request.")
    if merge_state in {"BLOCKED", "BEHIND"}:
        blockers.append(f"GitHub reports {merge_state}.")
    has_merge_conflict = merge_state == "DIRTY" or mergeable == "CONFLICTING"
    if has_merge_conflict:
        blockers.append("Merge conflicts detected.")

    required = [item.name for item in checks if item.required is True and not item.passed]
    if required:
        blockers.append("Required checks not passed: " + ", ".join(required[:6]) + ("…" if len(required) > 6 else ""))
    unknown = (
        context.state != "OPEN"
        or mergeable != "MERGEABLE"
        or merge_state not in {"CLEAN", "HAS_HOOKS", "UNSTABLE"}
        or bool(
            context.requires_status_checks and (not checks or any(not c.passed and c.required is None for c in checks))
        )
    )

    if review_decision == "CHANGES_REQUESTED":
        blockers.append("Changes requested by reviewers.")
    elif review_decision == "REVIEW_REQUIRED":
        blockers.append("Required approvals not met.")

    if context.requires_approving_reviews and context.required_approving_review_count is not None:
        approved = context.approved_review_count if context.approved_review_count is not None else 0
        minimum = context.required_approving_review_count
        if approved < minimum:
            blockers.append(f"Approvals not enough: {approved}/{minimum}.")

    if context.requires_code_owner_reviews and review_decision in {"REVIEW_REQUIRED", "CHANGES_REQUESTED", ""}:
        blockers.append("Code owner review may be required but not satisfied.")

    if blockers:
        lines.append("Status: Merging is blocked")
        for idx, reason in enumerate(blockers, start=1):
            lines.append(f"{idx}. {reason}")
        if has_merge_conflict and context.conflict_files:
            lines.append("Conflicted files:")
            max_show = 20
            for path in context.conflict_files[:max_show]:
                lines.append(f"- `{path}`")
            if len(context.conflict_files) > max_show:
                lines.append(f"- ... {len(context.conflict_files) - max_show} more files")
        elif has_merge_conflict:
            lines.append(f"⏎ `{display_command_with(f'pr conflict-files --pr {context.number} --repo {repo}')}`")
    elif unknown:
        lines.append("Status: Merge readiness is unknown")
    else:
        lines.append("Status: No blockers reported")

    if include_actions and not blockers and not unknown:
        lines.extend(render_merge_actions(context))

    details: list[str] = []
    if merge_state:
        details.append(f"merge_state: {merge_state}")
    if mergeable:
        details.append(f"mergeable: {mergeable}")
    if review_decision:
        details.append(f"review_decision: {review_decision}")
    if context.required_approving_review_count is not None:
        approved = context.approved_review_count if context.approved_review_count is not None else 0
        details.append(f"approvals: {approved}/{context.required_approving_review_count}")
    if details:
        lines.append("Details: " + ", ".join(details))
    return lines


def render_hidden_gap(context: TimelineContext, hidden_pages: Sequence[int]) -> list[str]:
    if not hidden_pages:
        return []
    repo = f"{context.owner}/{context.name}"
    selector_name = "issue" if context.kind == "issue" else "pr"
    timeline_expand_flags = _timeline_expand_flags(context)
    if context.page_size != DEFAULT_PAGE_SIZE:
        timeline_expand_flags += f" --page-size {context.page_size}"
    hidden_label = (
        f"Hidden timeline page: {hidden_pages[0]}"
        if len(hidden_pages) == 1
        else f"Hidden timeline pages: {hidden_pages[0]}..{hidden_pages[-1]}"
    )
    command = display_command_with(
        f"{context.kind} timeline-expand {hidden_pages[0]} --{selector_name} {context.number} --repo {repo}{timeline_expand_flags}"
    )
    return ["---", hidden_label, f"Next · `{command}`", "---"]


def _review_summary(event: TimelineEvent, index: int, seen: ThreadPositions) -> str:
    """Share only visible conversations within this invocation, never across reads."""
    if not event.review_parts:
        return event.summary
    parts = []
    for part in event.review_parts:
        if part.thread_id and part.thread_id in seen:
            previous, position = seen[part.thread_id]
            parts.append(f"- Thread[{part.position}] ↳ event {previous}, thread {position} above")
        else:
            if part.thread_id:
                seen[part.thread_id] = (index, part.position)
            parts.append(part.text)
    return "\n".join(parts)


def _render_item(
    index: int, event: TimelineEvent, context: TimelineContext, command_group: str, seen: ThreadPositions
) -> list[str]:
    timestamp = event.timestamp.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")
    selector_name = "issue" if command_group == "issue" else "pr"
    filter_flags = _timeline_filter_flags(context)
    details_expand_cmd = display_command_with(
        f"{command_group} details-expand {index} --{selector_name} {context.number} --repo {context.owner}/{context.name}{filter_flags}"
    )
    details_action = f"⏎ run `{details_expand_cmd}`"
    lines = [f"{index}. [{timestamp}] {event.kind} by @{event.actor}"]
    timeline_window = parse_timeline_window(after=context.timeline_after, before=context.timeline_before)
    if event.last_edited_at is not None:
        edited_window_marker = format_timeline_window_marker(event.last_edited_at, timeline_window)
        lines.append(f"   Edited: {format_timestamp_utc(event.last_edited_at)}{edited_window_marker}")
    if timeline_window.after is not None:
        thread_edits = [
            edited_at
            for edited_at in event.thread_comment_edit_timestamps
            if edited_at > timeline_window.after
            and (timeline_window.before is None or edited_at < timeline_window.before)
        ]
        if thread_edits:
            lines.append(
                f"   Thread comments edited in selected window: {len(thread_edits)}; "
                f"latest: {format_timestamp_utc(max(thread_edits))}"
            )
    auto_collapse_summary = _auto_collapse_summary(event=event, context=context)
    if auto_collapse_summary is not None:
        repo = f"{context.owner}/{context.name}"
        if event.auto_collapse_kind == "comment":
            lines.append("   Comment:")
            lines.extend(_indented_tag_block("comment", auto_collapse_summary, indent="   "))
            if event.reactions_summary:
                lines.append(f"   Reactions: {event.reactions_summary}")
            lines.append(
                f"   ⏎ run `{display_command_with(f'{command_group} comment-expand {event.source_id} --{selector_name} {context.number} --repo {repo}')}` for full comment"
            )
            return lines
        if event.auto_collapse_kind == "review":
            lines.extend(_indent_block(auto_collapse_summary))
            lines.append(
                f"   ⏎ run `{display_command_with(f'pr review-expand {event.source_id} --pr {context.number} --repo {repo}')}` for full review"
            )
            return lines
    display_summary = _review_summary(event, index, seen).replace(
        "(details body collapsed)",
        f"(details body collapsed; {details_action})",
    )
    if event.auto_collapse_kind and not event.is_truncated and not event.editable_comment_id:
        lines[0] += f" {event.source_id}"
    if event.kind == "comment":
        lines.extend(f"   > {line}" for line in display_summary.splitlines())
        if event.reactions_summary:
            lines.append(f"   Reactions: {event.reactions_summary}")
        if event.editable_comment_id:
            edit_cmd = display_command_with(
                f"{command_group} comment-edit {event.editable_comment_id} --body '<comment_body>' --{selector_name} {context.number} --repo {context.owner}/{context.name}"
            )
            lines.append(f"   ◌ comment_id: {event.editable_comment_id}")
            lines.append("   ⌨ comment_body: '<comment_body>'")
            lines.append(f"   ⏎ Edit comment via {display_command()}: `{edit_cmd}`")
    else:
        lines.extend(_indent_block(display_summary))
    if event.resolved_hidden_count > 0:
        repo = f"{context.owner}/{context.name}"
        lines.append(
            f"   {event.resolved_hidden_count} resolved review comments are collapsed; "
            f"⏎ run `{display_command_with(f'pr review-expand {event.source_id} --pr {context.number} --repo {repo}')}`"
        )
    if event.kind.startswith("review/"):
        detail_text = (event.full_text or event.summary or "").lower()
        if "diff hunk clipped" in detail_text:
            lines.append(
                f"   ⏎ run `{display_command_with(f'pr review-expand {event.source_id} --pr {context.number} --repo {context.owner}/{context.name} --diff-hunk-lines 0')}` for full diff hunk context"
            )
        elif event.is_truncated:
            lines.append(
                f"   ⏎ run `{display_command_with(f'pr review-expand {event.source_id} --pr {context.number} --repo {context.owner}/{context.name}')}` for full review"
            )
    if event.is_truncated:
        if event.kind == "comment":
            lines.append(
                f"   ⏎ run `{display_command_with(f'{command_group} comment-expand {event.source_id} --{selector_name} {context.number} --repo {context.owner}/{context.name}')}` for full comment"
            )
    if event.kind == "push/commit":
        lines.append(
            f"   Δ commit diff: `gh api repos/{context.owner}/{context.name}/commits/{event.source_id} -H 'Accept: application/vnd.github.v3.diff'`"
        )
    return lines


def _auto_collapse_summary(*, event: TimelineEvent, context: TimelineContext) -> str | None:
    if not context.auto_collapse_authors or event.auto_collapse_kind not in {"comment", "review"}:
        return None
    actor_login = event.actor_login or ""
    if not actor_login:
        return None
    selected = {author.casefold() for author in context.auto_collapse_authors}
    if actor_login.casefold() not in selected:
        return None

    body_text = event.full_text if event.full_text is not None else event.summary
    line_count, char_count = _text_stats(body_text)
    id_label = "review_id" if event.auto_collapse_kind == "review" else "node_id"
    return "\n".join(
        [
            f"(auto-collapsed {event.auto_collapse_kind} from @{event.actor})",
            f"author: @{event.actor}",
            f"{id_label}: {event.source_id}",
            f"body: {line_count} lines, {char_count} chars",
        ]
    )


def _text_stats(text: str) -> tuple[int, int]:
    if not text:
        return 0, 0
    return len(text.splitlines()), len(text)


def _page_indexes(page_number: int, context: TimelineContext, page: TimelinePage) -> tuple[int, ...]:
    if page.absolute_indexes:
        return page.absolute_indexes
    start_index = _page_start_index(page_number=page_number, context=context, page=page)
    return tuple(range(start_index, start_index + len(page.items)))


def _page_start_index(page_number: int, context: TimelineContext, page: TimelinePage) -> int:
    if page_number == context.total_pages and context.total_count % context.page_size != 0:
        return max(1, context.total_count - len(page.items) + 1)
    return (page_number - 1) * context.page_size + 1


def _timeline_filter_flags(context: TimelineContext) -> str:
    parts: list[str] = []
    if context.timeline_after:
        parts.extend(["--after", context.timeline_after])
    if context.timeline_before:
        parts.extend(["--before", context.timeline_before])
    return (" " + " ".join(parts)) if parts else ""


def _timeline_expand_flags(context: TimelineContext) -> str:
    parts: list[str] = []
    if context.timeline_after:
        parts.extend(["--after", context.timeline_after])
    if context.timeline_before:
        parts.extend(["--before", context.timeline_before])
    for author in context.auto_collapse_authors:
        parts.extend(["--auto-collapse-author", shlex.quote(author)])
    return (" " + " ".join(parts)) if parts else ""


def render_event_detail(index: int, event: TimelineEvent) -> list[str]:
    timestamp = event.timestamp.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        f"## Timeline Event {index}",
        f"- Type: {event.kind}",
        f"- Actor: @{event.actor}",
        f"- Time: {timestamp}",
        f"- Source ID: {event.source_id}",
        *([f"- Edited: {format_timestamp_utc(event.last_edited_at)}"] if event.last_edited_at is not None else []),
        "",
    ]
    detail = event.full_text or event.summary
    if event.kind == "comment":
        lines.extend(["<comment>", *detail.splitlines(), "</comment>"])
        if event.reactions_summary:
            lines.append(f"Reactions: {event.reactions_summary}")
    else:
        lines.extend(detail.splitlines() or [event.summary])
    return lines


def render_event_detail_blocks(index: int, event: TimelineEvent) -> list[str]:
    detail = event.full_text or event.summary
    blocks = _extract_details_blocks(detail)
    lines = [
        f"## Details Blocks for Event {index}",
        *([f"- Edited: {format_timestamp_utc(event.last_edited_at)}"] if event.last_edited_at is not None else []),
    ]
    if not blocks:
        lines.append("(no <details> blocks found)")
        return lines
    for position, (summary, body) in enumerate(blocks, start=1):
        lines.append(f"{position}.")
        lines.append("   <details>")
        lines.append(f"   <summary>{summary}</summary>")
        for raw in body.splitlines() or ["(empty)"]:
            lines.append(f"   {raw}")
        lines.append("   </details>")
    return lines


def render_comment_node_detail(comment_id: str, node: dict[str, object]) -> list[str]:
    typename = str(node.get("__typename") or "")
    actor = _render_actor(node.get("author"))
    created_at = str(node.get("createdAt") or "")
    last_edited_at = str(node.get("lastEditedAt") or "")
    body = str(node.get("body") or "")
    lines = [
        f"## Comment {comment_id}",
        f"- Type: {typename}",
        f"- Actor: @{actor}",
        f"- Time: {created_at}",
        *([f"- Edited: {last_edited_at}"] if last_edited_at else []),
        "",
    ]
    lines.extend(["<comment>", *(body.splitlines() or [""]), "</comment>"])
    reactions = _render_reactions(node.get("reactionGroups"))
    if reactions:
        lines.append(f"Reactions: {reactions}")
    if typename == "PullRequestReviewComment":
        path = str(node.get("path") or "(unknown path)")
        line = node.get("line")
        original_line = node.get("originalLine")
        review_obj = node.get("pullRequestReview")
        review_id = ""
        if isinstance(review_obj, dict):
            review = cast("dict[str, object]", review_obj)
            review_id = str(review.get("id") or "")
        lines.append(f"path: {path}")
        if line is not None:
            lines.append(f"line: {line}")
        if original_line is not None:
            lines.append(f"original_line: {original_line}")
        if review_id:
            lines.append(f"review_id: {review_id}")
        diff_hunk = str(node.get("diffHunk") or "").strip()
        if diff_hunk:
            lines.extend(["Diff Hunk:", "```diff", *diff_hunk.splitlines(), "```"])
    return lines


def _render_actor(value: object) -> str:
    if isinstance(value, dict):
        author = cast("dict[str, object]", value)
        login = str(author.get("login") or "unknown")
        name = author.get("name")
        if isinstance(name, str):
            normalized = name.strip()
            if normalized and normalized != login:
                return f"{login} ({normalized})"
        return login
    return "unknown"


def _render_reactions(value: object) -> str | None:
    if not isinstance(value, list):
        return None
    icon_map = {
        "THUMBS_UP": "👍",
        "THUMBS_DOWN": "👎",
        "LAUGH": "😄",
        "HOORAY": "🎉",
        "CONFUSED": "😕",
        "HEART": "❤️",
        "ROCKET": "🚀",
        "EYES": "👀",
    }
    parts: list[str] = []
    reactions = cast("list[object]", value)
    for item in reactions:
        if not isinstance(item, dict):
            continue
        reaction = cast("dict[str, object]", item)
        users = reaction.get("users")
        if isinstance(users, dict):
            users_dict = cast("dict[str, object]", users)
            total = users_dict.get("totalCount")
        else:
            total = 0
        if not isinstance(total, int) or total <= 0:
            continue
        content = str(reaction.get("content") or "")
        emoji = icon_map.get(content, content.lower())
        parts.append(f"{emoji} x{total}")
    return ", ".join(parts) if parts else None


def _indent_block(text: str) -> list[str]:
    content_lines = text.splitlines() or [text]
    return [f"   {line}" for line in content_lines]


def _indented_tag_block(tag: str, content: str, indent: str = "") -> list[str]:
    out = [f"{indent}<{tag}>"]
    out.extend(f"{indent}{line}" for line in content.splitlines())
    out.append(f"{indent}</{tag}>")
    return out


def _extract_details_blocks(text: str) -> list[tuple[str, str]]:
    blocks: list[tuple[str, str]] = []
    for match in DETAILS_BLOCK_RE.finditer(text or ""):
        inner = (match.group(1) or "").strip()
        summary_match = SUMMARY_RE.search(inner)
        summary = "details"
        if summary_match is not None:
            summary = " ".join((summary_match.group(1) or "").split()) or "details"
            body = SUMMARY_RE.sub("", inner).strip()
        else:
            body = inner
        blocks.append((summary, body))
    return blocks
