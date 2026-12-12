import re
import sys
from datetime import UTC, datetime
from difflib import get_close_matches
from pathlib import Path
from typing import TYPE_CHECKING, Any, NoReturn

from gh_llm.models import DEFAULT_TIMELINE_EXPANSION, PullRequestRef, TimelineExpansion, TimelineWindow

if TYPE_CHECKING:
    from collections.abc import Callable


def add_body_input_arguments(
    parser: Any,
    *,
    required: bool,
    body_help: str,
    file_help: str,
    default: str | None = None,
) -> None:
    group = parser.add_mutually_exclusive_group(required=required)
    body_kwargs: dict[str, object] = {"help": body_help}
    if default is not None:
        body_kwargs["default"] = default
    group.add_argument("--body", **body_kwargs)
    group.add_argument(
        "-F",
        "--body-file",
        help=file_help,
    )


def add_timeline_window_arguments(parser: Any) -> None:
    parser.add_argument(
        "--after",
        help="include timeline events and comment edits strictly after this ISO 8601 / RFC3339 timestamp",
    )
    parser.add_argument(
        "--before",
        help="only include timeline events strictly before this ISO 8601 / RFC3339 timestamp",
    )


def _selections(flag: str, raw_values: list[str], choices: list[str], aliases: dict[str, str]) -> set[str]:
    selected: set[str] = set()
    for raw in raw_values:
        for part in raw.split(","):
            token = part.strip().lower()
            if not token:
                continue
            name = aliases.get(token, token)
            if name in {"*", "all"}:
                selected.update(choices)
            elif name in choices:
                selected.add(name)
            else:
                raise_unknown_option_value(
                    flag=flag, token=token, valid_values=[*choices, "all"], alias_values=list(aliases)
                )
    return selected


def parse_expansion(args: Any) -> TimelineExpansion:
    choices = ["minimized", "details"]
    aliases = {"detail": "details"}
    limit = None
    if args.command == "pr":
        choices.insert(0, "resolved")
        aliases.update(dict.fromkeys(("resolve", "resolved_comments", "resolved-comments"), "resolved"))
        limit = DEFAULT_TIMELINE_EXPANSION.diff_hunk_lines if args.diff_hunk_lines is None else args.diff_hunk_lines
    selected = _selections("expand", args.expand, choices, aliases)
    return TimelineExpansion(
        resolved="resolved" in selected,
        minimized="minimized" in selected,
        details="details" in selected,
        diff_hunk_lines=limit if limit and limit > 0 else None,
    )


def show_sections(args: Any, *, overview: bool) -> set[str]:
    pr = args.command == "pr"
    if not args.show:
        sections = {"meta", "description"}
        if pr:
            sections.update(("checks", "mergeability", "stack"))
        if not overview:
            sections.add("timeline")
        elif pr:
            sections.add("threads")
        return sections

    choices = ["meta", "description", "timeline"]
    aliases = {"desc": "description"}
    if pr:
        choices.extend(("threads", "checks", "actions", "mergeability", "stack"))
        aliases["merge"] = "mergeability"
    else:
        choices.append("actions")
    selected = _selections("show", args.show, [*choices, "summary"], aliases)
    if "summary" in selected:
        selected.remove("summary")
        selected.update(("meta", "description"))
    return selected


def use_overview(args: Any, window: TimelineWindow) -> bool:
    """An explicit history option selects the full timeline renderer."""
    return not (
        args.show
        or (args.expand and not getattr(args, "expand_path", None))
        or window.active
        or args.page_size is not None
        or getattr(args, "diff_hunk_lines", None) is not None
    )


def add_auto_collapse_author_argument(parser: Any) -> None:
    parser.add_argument(
        "--auto-collapse-author",
        action="append",
        default=[],
        metavar="LOGIN",
        help="auto-collapse timeline comments/reviews from GitHub login(s), comma-separated or repeatable",
    )


def parse_auto_collapse_authors(*, raw_values: list[str]) -> tuple[str, ...]:
    authors: list[str] = []
    seen: set[str] = set()
    for raw in raw_values:
        for part in raw.split(","):
            token = part.strip().lstrip("@").strip()
            if not token:
                continue
            normalized = token.casefold()
            if normalized in seen:
                continue
            seen.add(normalized)
            authors.append(token)
    return tuple(authors)


def parse_timeline_window(*, after: str | None, before: str | None) -> TimelineWindow:
    after_value = _parse_timestamp(raw=after, flag="--after")
    before_value = _parse_timestamp(raw=before, flag="--before")
    if after_value is not None and before_value is not None and after_value >= before_value:
        raise RuntimeError("invalid time range: `--after` must be earlier than `--before`")
    return TimelineWindow(
        after=after_value,
        before=before_value,
        after_text=(format_timestamp_utc(after_value) if after_value is not None else None),
        before_text=(format_timestamp_utc(before_value) if before_value is not None else None),
    )


def format_timestamp_utc(value: datetime) -> str:
    utc_value = value.astimezone(UTC)
    timespec = "microseconds" if utc_value.microsecond else "seconds"
    return utc_value.isoformat(timespec=timespec).replace("+00:00", "Z")


def format_timeline_window_marker(timestamp: datetime | None, timeline_window: TimelineWindow | None) -> str:
    if timestamp is None or timeline_window is None or not timeline_window.active:
        return ""
    if timeline_window.after is not None and timestamp <= timeline_window.after:
        return " [before selected window]"
    if timeline_window.before is not None and timestamp >= timeline_window.before:
        return " [after selected window]"
    return " [within selected window]"


def current_timestamp_utc() -> str:
    return format_timestamp_utc(datetime.now(UTC).replace(microsecond=0))


def read_text_from_path_or_stdin(path: str) -> str:
    if path == "-":
        return sys.stdin.read()
    return Path(path).read_text(encoding="utf-8")


def resolve_file_or_inline_text(
    args: Any,
    *,
    text_attr: str,
    file_attr: str,
    default: str = "",
) -> str:
    file_path = getattr(args, file_attr, None)
    if file_path is not None:
        return read_text_from_path_or_stdin(str(file_path))
    text = getattr(args, text_attr, None)
    if text is None:
        return default
    return str(text)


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


def resolve_subject[T](
    *,
    selector: str | None,
    repo: str | None,
    selector_flag: str,
    resolver: Callable[[str | None, str | None], T],
) -> T:
    _validate_selector_for_repo(selector=selector, repo=repo, selector_flag=selector_flag)
    return resolver(selector, repo)


def maybe_resolve_subject[T](
    *,
    selector: str | None,
    repo: str | None,
    selector_flag: str,
    resolver: Callable[[str | None, str | None], T],
) -> T | None:
    _validate_selector_for_repo(selector=selector, repo=repo, selector_flag=selector_flag)
    if selector is None:
        return None
    return resolver(selector, repo)


def _validate_selector_for_repo(*, selector: str | None, repo: str | None, selector_flag: str) -> None:
    if repo is not None and selector is None:
        raise RuntimeError(f"`{selector_flag}` is required when `--repo` is provided")


def raise_unknown_option_value(
    *,
    flag: str,
    token: str,
    valid_values: list[str],
    alias_values: list[str] | None = None,
) -> NoReturn:
    candidates = list(valid_values)
    if alias_values:
        candidates.extend(alias_values)
    suggestion = get_close_matches(token, candidates, n=1, cutoff=0.6)
    suggest_text = f" Did you mean '{suggestion[0]}'?" if suggestion else ""
    valid_text = ", ".join(valid_values)
    raise RuntimeError(f"unknown {flag} option: {token}. Valid values: {valid_text}.{suggest_text}")


def _parse_timestamp(*, raw: str | None, flag: str) -> datetime | None:
    if raw is None:
        return None
    normalized = raw.strip()
    if not normalized:
        raise RuntimeError(f"{flag} requires a timestamp value")
    if normalized.endswith(("Z", "z")):
        normalized = normalized[:-1] + "+00:00"
    try:
        value = datetime.fromisoformat(normalized)
    except ValueError as error:
        raise RuntimeError(f"invalid {flag} timestamp: {raw}") from error
    if value.tzinfo is None or value.utcoffset() is None:
        raise RuntimeError(f"invalid {flag} timestamp: {raw}")
    return value.astimezone(UTC)
