# gh-llm

Read GitHub PRs, issues and review conversations from a terminal or coding agent. Start with a short overview, then follow an ID or permalink to the original evidence.

<p align="center">
  <a href="https://python.org/" target="_blank"><img alt="PyPI - Python Version" src="https://img.shields.io/pypi/pyversions/gh-llm?logo=python&style=flat-square"></a>
  <a href="https://pypi.org/project/gh-llm/" target="_blank"><img src="https://img.shields.io/pypi/v/gh-llm?style=flat-square" alt="pypi"></a>
  <a href="https://pypi.org/project/gh-llm/" target="_blank"><img alt="PyPI - Downloads" src="https://img.shields.io/pypi/dm/gh-llm?style=flat-square"></a>
  <a href="LICENSE"><img alt="LICENSE" src="https://img.shields.io/github/license/ShigureLab/gh-llm?style=flat-square"></a>
  <br/>
  <a href="https://github.com/astral-sh/uv"><img alt="uv" src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json&style=flat-square"></a>
  <a href="https://github.com/astral-sh/ruff"><img alt="ruff" src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json&style=flat-square"></a>
  <a href="https://gitmoji.dev"><img alt="Gitmoji" src="https://img.shields.io/badge/gitmoji-%20😜%20😍-FFDD67?style=flat-square"></a>
</p>

## Try v0.2

This development branch changes the default reading view. Run it from this checkout while installed packages and extensions may still be on v0.1.

```bash
uv run --locked gh-llm pr view 77938 --repo PaddlePaddle/Paddle
uv run --locked gh-llm pr view 77938 --repo PaddlePaddle/Paddle --show threads --json
uv run --locked gh-llm read 'https://github.com/PaddlePaddle/Paddle/pull/80088#discussion_r4897518788'
```

The CLI keeps no session state. Each overview identifies its subject, fetch time, recent activity and available context. PRs include the head SHA and all unresolved review thread IDs, including outdated locations. Open PRs also show checks and merge readiness. Use `--show timeline` for paged history, `--show summary` for metadata and the full description, or `--show all` for every section including action templates.

See the [reading evaluation](evals/README.md) to compare two revisions on the same questions.

## Requirements

- Python `3.14+`
- `gh` installed and authenticated (`gh auth status`)

## Install

### As CLI (recommended)

```bash
uv tool install gh-llm
gh-llm --help
```

### As gh extension

```bash
gh extension install ShigureLab/gh-llm
gh llm --help
```

The extension entrypoint forwards to local repository path via `uv run --project <extension_repo_path> gh-llm ...`.
`gh llm ...` and `gh-llm ...` are equivalent command surfaces.

## Install Skills

This repository ships two skills under `skills/`:

- [github-conversation](skills/github-conversation/SKILL.md) — Read PRs, issues, discussions, and review threads, handle feedback, publish PRs, and merge stacks with `gh-llm`. Use the entire skill directory with the matching CLI version.
- [github-attribution](skills/github-attribution/SKILL.md) — Attribute coding-agent participation on GitHub commits, PR descriptions, and comments across Antigravity, Claude Code, Codex, Copilot, Cursor, OpenCode, and other agents.

For the default branch, install one or both with the skills CLI:

```bash
npx skills add https://github.com/ShigureLab/gh-llm --skill github-conversation
npx skills add https://github.com/ShigureLab/gh-llm --skill github-attribution
```

Because skills load on demand, adding a one-line reminder to your global agent instructions (such as `~/.codex/AGENTS.md`, `~/.claude/CLAUDE.md`, or `~/.gemini/AGENTS.md`) ensures attribution is not skipped during long sessions:

```markdown
Before any `git commit` or GitHub PR, issue, comment, or review write, always apply the `github-attribution` skill.
```

## Quick Start

### Read by ID or link

Pass one GitHub URL or one or more node IDs. Separate IDs with spaces or commas. IDs keep their first-seen order. Shared discussions appear in full only once. If any lookup fails, the command prints no partial results. No repository checkout is needed.

```bash
gh-llm read PRRT_kwDOA-qtos7DOGdl
gh-llm read PRR_xxx PRR_yyy
gh-llm read PRR_xxx --threads 6-16
gh-llm read 'https://github.com/PaddlePaddle/Paddle/pull/80088#discussion_r4897518788'
gh-llm read 'https://github.com/ShigureLab/gh-llm/issues/44#issuecomment-4233372686'
```

| Input                                                            | Result                                                               |
| ---------------------------------------------------------------- | -------------------------------------------------------------------- |
| `PRRT_` thread or `PRRC_` comment, `#discussion_r…`, `/files#r…` | Complete conversation in order, original diff and current resolution |
| `PRR_` or `#pullrequestreview-…`                                 | Review body and its conversations, including threads it replied to   |
| `IC_` or `#issuecomment-…`                                       | One issue or PR comment with attribution and edit time               |
| Bare github.com issue or PR URL                                  | Same overview as `view`                                              |

By default a review includes resolved conversations. Use `--threads N` or `--threads N-M` to select only unresolved conversations within each review. Numbering starts at 1 in PR thread order and includes both endpoints.

Full reads show source Markdown, including minimized content with a label. Follow the ID before quoting a suggestion or deciding whether a finding was addressed. To limit the diff excerpt, use `--diff-hunk-lines` on the timeline.

### PR Reading

```bash
# Inspect a PR and its most recent eight selected events
gh-llm pr view 77938 --repo PaddlePaddle/Paddle
gh llm pr view 77938 --repo PaddlePaddle/Paddle

# Locate unresolved discussions across the whole PR
gh-llm pr view 77938 --repo PaddlePaddle/Paddle --show threads
gh-llm pr view 77938 --repo PaddlePaddle/Paddle --show threads --json --expand resolved

# Keep all unresolved IDs and read every reply on one known file
gh-llm pr view 80088 --repo PaddlePaddle/Paddle --show threads --expand-path python/paddle/nn/functional/norm.py

# Read full history in pages or refresh since a previous fetched_at
gh-llm pr view 77938 --repo PaddlePaddle/Paddle --show timeline,checks
gh-llm pr timeline-expand 2 --pr 77938 --repo PaddlePaddle/Paddle
gh-llm pr view 77938 --repo PaddlePaddle/Paddle --show meta,timeline --after 2026-04-08T02:41:17Z

# Auto-expand folded content in default/timeline view
gh-llm pr view 77900 --repo PaddlePaddle/Paddle --expand resolved,minimized
gh-llm pr timeline-expand 2 --pr 77900 --repo PaddlePaddle/Paddle --expand all

# Auto-collapse noisy comment/review authors in timeline output
gh-llm pr view 77900 --repo PaddlePaddle/Paddle --auto-collapse-author PaddlePaddle-bot
gh-llm pr timeline-expand 2 --pr 77900 --repo PaddlePaddle/Paddle --auto-collapse-author PaddlePaddle-bot,other-bot

# Checks
gh-llm pr checks --pr 77900 --repo PaddlePaddle/Paddle
gh-llm pr checks --pr 77900 --repo PaddlePaddle/Paddle --all

# Native GitHub stacks (no gh-stack installation needed)
gh-llm pr view 825 --repo yutto-dev/yutto --show stack
gh-llm pr view 825 --repo yutto-dev/yutto --show stack,checks,mergeability

# Detect conflicted files on demand (for conflicted PRs)
gh-llm pr conflict-files --pr 77971 --repo PaddlePaddle/Paddle
```

Native stacks appear in the default PR overview with bottom-to-top ordering, the current layer, the target branch, and each member's draft, review, merge, and CI state. `--show meta` includes membership without loading the other members; `--show stack` loads their summaries without fetching their timelines or detailed checks.

Checks are paginated and tied to the PR head. Workflow names and run links distinguish same-named jobs; the display keeps the latest reported run per workflow and event. For stacks, required checks come from the stack target's classic branch protection and rulesets, with missing contexts shown as `EXPECTED`. Required checks pinned to an app must match that app; optional failures alone do not block a stack merge. If branch rules are inaccessible, the output reports that required-check coverage is incomplete. `pr checks --all` also shows historical head checks for closed and merged PRs.

Stack mergeability describes unmerged layers from the bottom through the selected PR and their blockers. Request `--show mergeability,actions` for head-pinned merge templates when no blockers are reported. GitHub makes the final readiness decision. Diff and `review-start` remain scoped to the selected PR and its direct base; cumulative stack diffs are not included. Base branch changes appear in the timeline. Historical stack join/leave events are not reconstructed: the API does not reliably expose their historical stack IDs.

### Merging PRs and Native Stacks

`pr merge` uses GitHub's [asynchronous merge API](https://docs.github.com/en/rest/pulls/pulls?apiVersion=2026-03-10#merge-a-pull-request-asynchronously) for both ordinary and stacked PRs. It requires neither a browser nor the `gh-stack` extension. For a stack, selecting a PR also merges its open downstack PRs into the stack target; upper layers are excluded. The command prints this scope before submitting one request to GitHub.

```bash
# Use the head SHA from `pr view` to guard against changes since inspection
gh-llm pr merge <pr_number> --repo yutto-dev/yutto --squash --head <head_sha>

# Customize a direct merge's commit message
gh-llm pr merge <pr_number> --repo yutto-dev/yutto --merge \
  --subject 'Feature title' --body-file merge-message.md

# Request the merge queue explicitly; its configuration determines the merge method
gh-llm pr merge <pr_number> --repo yutto-dev/yutto --merge-action merge_queue

# Return immediately and retain the request UUID for a later status check
gh-llm pr merge <pr_number> --repo yutto-dev/yutto --squash --timeout 0
gh-llm pr merge-status <uuid> --pr <pr_number> --repo yutto-dev/yutto --timeout 60
```

By default, `pr merge` follows the target branch's merge queue configuration and polls for up to 60 seconds. `--merge-action direct_merge` requests a direct merge; rules are enforced unless you explicitly pass `--bypass-rules` and have the necessary permission. `--merge`, `--squash`, and `--rebase` select the direct merge method. Omitted commit titles, messages, and methods use GitHub's defaults. `--body-file -` reads a message from standard input. Without `--head`, the freshly fetched PR head is sent as the expected SHA.

Output distinguishes `pending`, `merged`, `enqueued`, and `failed`. Exit codes are **0** for merged or enqueued, **1** for failure, and **2** for a request still pending after the polling timeout. `enqueued` means only that the PR entered the merge queue; inspect the PR to confirm its eventual merge. The request UUID and a `merge-status` command are printed before polling, so interrupted waits can be resumed without another write. An existing pending request is followed with its original options, which are shown in the output. Merge writes are never automatically retried after a network error. GitHub retains request results for 24 hours after their last update; if a result has expired, inspect the PR's current state.

### PR Body Scaffold

Generate a PR body from the repo's template (or a default scaffold) with required sections pre-filled:

```bash
# Load the repo PR template (when present), append required sections, and write a body file
# The command also prints a ready-to-run `gh pr create --body-file ...` command.
gh-llm pr body-template --repo ShigureLab/watchfs --title 'feat: add watcher summary'

gh-llm pr body-template \
  --repo ShigureLab/watchfs \
  --requirements 'Motivation,Validation,Related Issues' \
  --output /tmp/pr_body.md
```

If the repo has no PR template, `gh-llm` falls back to a simple editable scaffold.
The [publishing reference](skills/github-conversation/references/publishing.md) covers this workflow.

### Issue Reading

Issue overviews include the report and recent activity. Use the timeline for earlier events.

```bash
gh-llm issue view 77924 --repo PaddlePaddle/Paddle
gh-llm issue view 77924 --repo PaddlePaddle/Paddle --after 2026-04-08T02:41:17Z
gh-llm issue timeline-expand 2 --issue 77924 --repo PaddlePaddle/Paddle
gh-llm issue timeline-expand 2 --issue 77924 --repo PaddlePaddle/Paddle --after 2026-04-08T02:41:17Z
gh-llm issue view 77924 --repo PaddlePaddle/Paddle --auto-collapse-author PaddlePaddle-bot
gh-llm read IC_xxx
gh-llm issue view 77924 --repo PaddlePaddle/Paddle --expand minimized,details
gh-llm issue view 77924 --repo PaddlePaddle/Paddle --show meta,description
```

### Choose the scope

Both `pr view` and `issue view` accept repeated or comma-separated `--show` values. Use `meta`, `description`, `summary` (both), `timeline`, `actions` or `all`. A PR also supports `threads`, `checks`, `mergeability` and `stack`. Explicit section reads skip the timeline unless selected. The versioned `--json` response requires `--show threads` alone. It covers the entire PR.

A page size, time window, diff hunk limit or explicit expansion without `--show` opens paged history. It shows the first and last pages and includes the preceding page for a short tail. Follow the printed command to continue. Pass `--actions` on `timeline-expand` for inline edit and reply templates. On `view`, add `actions` to the chosen sections.

For refreshes, use the previous `fetched_at` with `--after`. Older posts reappear when their last edit or a reply falls inside the window. `--before` alone uses original timestamps. Both bounds are exclusive. The CLI returns current content and preserves the selected timeline's event numbering. When a discussion appears in several reviews, later references in the same output point to its first visible appearance.

Use `--expand minimized,details` to open folded content. PRs also support `resolved`. Use `all` to expand all supported categories. `--auto-collapse-author LOGIN` folds selected authors' contributions in overviews, indexes and timelines. Logins are case-insensitive, may start with `@` and support repeated flags and comma-separated lists.

### Comment / Thread Actions

Edit comments, reply to review threads, and resolve/unresolve threads directly from the CLI:

```bash
# Edit comment
gh-llm pr comment-edit IC_xxx --body '<new_body>' --pr 77900 --repo PaddlePaddle/Paddle
gh-llm pr comment-edit IC_xxx --body-file edit.md --pr 77900 --repo PaddlePaddle/Paddle
gh-llm issue comment-edit IC_xxx --body '<new_body>' --issue 77924 --repo PaddlePaddle/Paddle
gh-llm issue comment-edit IC_xxx --body-file edit.md --issue 77924 --repo PaddlePaddle/Paddle

# Reply / resolve / unresolve review thread
gh-llm pr thread-reply PRRT_xxx --body '<reply>' --pr 77900 --repo PaddlePaddle/Paddle
gh-llm pr thread-reply PRRT_xxx --body-file reply.md --pr 77900 --repo PaddlePaddle/Paddle
cat reply.md | gh-llm pr thread-reply PRRT_xxx --body-file - --pr 77900 --repo PaddlePaddle/Paddle
gh-llm pr thread-resolve PRRT_xxx --pr 77900 --repo PaddlePaddle/Paddle
gh-llm pr thread-unresolve PRRT_xxx --pr 77900 --repo PaddlePaddle/Paddle
```

### Environment Diagnosis

Verify your setup — `doctor` checks `gh` auth, connectivity, and proxy configuration:

```bash
gh-llm doctor
gh llm doctor
```

`doctor` prints the current entrypoint, resolved executable paths, `gh` / `gh-llm` versions,
active-host `gh auth status`, a REST probe, a minimal GraphQL probe, and proxy-related environment variables.
If `gh auth status` is noisy but both API probes succeed, `doctor` reports that auth check as a warning instead
of failing the whole diagnosis.

When `gh-llm` hits transport errors such as GraphQL `EOF` / timeout failures, the CLI now reports the
retry count and suggests concrete follow-up probes such as `gh api user`,
`gh api graphql -f query='query{viewer{login}}'`, and `gh-llm doctor`.

## PR Review Workflow

A complete code review in four steps — start from diff hunks, add inline comments or suggestions, then submit:

### 1) Start from diff hunks

```bash
gh-llm pr review-start --pr 77938 --repo PaddlePaddle/Paddle

# Large PRs: load the next changed-file page
gh-llm pr review-start --pr 78255 --repo PaddlePaddle/Paddle --page 2 --page-size 5

# Jump to an absolute changed-file range directly
gh-llm pr review-start --pr 78255 --repo PaddlePaddle/Paddle --files 6-12

# Add extra unchanged context around each hunk
gh-llm pr review-start --pr 77938 --repo PaddlePaddle/Paddle --context-lines 3

# Focus one changed file directly
gh-llm pr review-start --pr 78255 --repo PaddlePaddle/Paddle --path 'paddle/phi/api/include/compat/ATen/core/TensorBody.h'

# Show only selected hunks inside that file
gh-llm pr review-start --pr 78255 --repo PaddlePaddle/Paddle --path 'TensorBody.h' --hunks 2-3

# Reuse a pinned head snapshot when loading another page
gh-llm pr review-start --pr 78255 --repo PaddlePaddle/Paddle --page 2 --page-size 5 --head <head_sha>
```

The diff includes numbered lines, commentable LEFT/RIGHT ranges, and nearby review conversations. Add `--actions` to `review-start` for pinned review-comment templates.
Generated follow-up commands reuse `--head <head_sha>` automatically so pagination and inline review commands stay on the same PR snapshot; stale snapshots are rejected with a refresh hint.
Use `--context-lines <n>` when the GitHub patch hunk is too tight and you need a small amount of extra unchanged code around it.

### 2) Add inline comment

```bash
gh-llm pr review-comment \
  --path 'paddle/phi/api/include/compat/torch/library.h' \
  --line 106 \
  --side RIGHT \
  --body 'Please add a regression test for duplicate keyword arguments.' \
  --pr 77938 --repo PaddlePaddle/Paddle

gh-llm pr review-comment \
  --path 'paddle/phi/api/include/compat/torch/library.h' \
  --line 106 \
  --side RIGHT \
  --body-file review-comment.md \
  --pr 77938 --repo PaddlePaddle/Paddle
```

### 3) Add inline suggestion

When the replacement is known and verified, prefer an applicable suggestion over describing the code change in prose. Put the explanation and a fenced `suggestion` block in one complete Markdown body, then send it with `review-comment`. The body is sent as written.

````bash
cat <<'EOF' > /tmp/review-comment.md
Use the new API to handle this case.

```suggestion
new_api_call()
```
EOF

gh-llm pr review-comment \
  --path 'path/to/file' \
  --line 123 \
  --side RIGHT \
  --body-file /tmp/review-comment.md \
  --pr 77938 --repo PaddlePaddle/Paddle
````

For a replacement spanning multiple original lines, add `--start-line <first_line>` and use `--line <last_line>` for the continuous range. Include the full replacement for that range in the suggestion block. Reuse `--head <head_sha>` from `review-start` to reject stale review locations. A successful suggestion comment reports `status: commented` and returns the thread/comment IDs.

Read the full thread before replying to an existing suggestion.

```bash
gh-llm read "$thread"
gh-llm pr thread-reply "$thread" --body-file reply.md --pr "$pr" --repo "$repo"
```

State whether the suggestion was adopted, adapted, or declined, with the relevant commit or validation. Wait for `status: replied` before treating the reply as sent.

### 4) Submit review

```bash
gh-llm pr review-submit \
  --event COMMENT \
  --body 'Overall feedback...' \
  --pr 77938 --repo PaddlePaddle/Paddle

gh-llm pr review-submit \
  --event REQUEST_CHANGES \
  --body-file review.md \
  --pr 77938 --repo PaddlePaddle/Paddle
```

Pick the strongest explicit review outcome the evidence supports:

- `APPROVE`: ready to merge from your side
- `REQUEST_CHANGES`: blocking issues remain
- `COMMENT`: non-blocking notes or intermediate status only

`pr comment-edit`, `issue comment-edit`, `thread-reply`, `review-comment`, and `review-submit` all support `--body-file -` to read multi-line text from standard input.

## Multiline body safety

GitHub stores body text exactly as sent. If you pass literal escape sequences such as `\n\n` inside `--body`, those backslashes may be stored literally and show up in the final review/comment.

Use `--body` for short one-line text. Use `--body-file` for quotes, multiple paragraphs, bullet lists, and code fences:

```bash
cat <<'EOF' > /tmp/review.md
> Reviewer point

Fixed in `python/demo.py:42`.
Validation: `pytest test/demo_test.py -q`
EOF

gh-llm pr thread-reply PRRT_xxx --body-file /tmp/review.md --pr 77938 --repo PaddlePaddle/Paddle
gh-llm pr review-submit --event COMMENT --body-file /tmp/review.md --pr 77938 --repo PaddlePaddle/Paddle
gh pr comment 77938 --repo PaddlePaddle/Paddle --body-file /tmp/review.md
```

Submit behavior:

- If you already have a pending review on this PR, `review-submit` submits that pending review.
- Otherwise, it creates and submits a new review.

This supports the normal flow where one review contains multiple inline comments.

## Render conventions

- The default overview bounds the description and recent excerpts. Use `--show description` to read the full Markdown or `--show meta` to get metadata as YAML-style frontmatter.
- An explicit `--show meta,timeline` includes the checkpoint, page size, event count and any time bounds. Filtered reads add the unfiltered selected count.
- In thread inventories, `L` and `R` identify diff sides. `[original]` marks an old line and `[outdated]` marks an outdated location. Resolution is independent of those flags.
- Use stable GitHub IDs for a subsequent read. Event indices and page positions can change as a timeline evolves.

## Development

```bash
uv run ruff check
uv run ty check --error-on-warning src/gh_llm tests evals
uv run pytest -q
uv run python -m evals --strict
just eval --baseline main --legacy
```

The last command compares costs with the original commands on `main`, including `o200k_base` tokens. See the [evaluation guide](evals/README.md) for transcripts and comparisons with other refs.

## License

MIT
