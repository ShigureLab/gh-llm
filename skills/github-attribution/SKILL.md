---
name: github-attribution
description: ALWAYS load and apply before running git commit (including --amend), gh pr create, gh pr edit, gh pr comment, gh issue comment, or any gh-llm write, review, or reply command—even when another commit or PR workflow skill is already active. Adds verified Co-authored-by commit trailers and right-aligned GitHub HTML attribution footers with the active agent and model identity.
metadata:
   primary-tools:
      - git
      - gh
      - gh-llm
---

# GitHub Attribution

Apply this skill as a cross-cutting pre-publish gate on every `git commit` (including `--amend`) and every GitHub write (`gh` or `gh-llm`) that the agent participated in—even when another commit, review, or PR workflow skill is already driving the task. Leave purely human-authored commits, PRs, and comments unattributed.

## Ground rules

- Follow repository or community attribution policies first. In communities that prohibit agent-drafted replies in issue or review discussions, let the human write the reply and attach agent output only in explicitly permitted cases.
- Apply to local `git commit` as well as remote GitHub operations; do not skip attribution just because `gh` is not invoked.
- Prefer local `gh` / `gh-llm` over remote GitHub connectors unless the user explicitly asks otherwise, so every commit, PR description, and comment can be verified before publishing.
- Verify the active model for the current turn before inserting it. Never guess, copy an example string, or carry over a model from an earlier turn.
- If the active model cannot be confirmed or resolves only to a generic router such as `auto`, keep the agent name and omit the model and parentheses (for example, `This PR is co-authored with Codex`).
- Never use `@`-mentions as agent names (write `Codex`, not `@codex`) so footers do not notify unrelated accounts or trigger external bots.
- Never duplicate an existing `Co-authored-by:` trailer or attribution footer. When editing an existing PR description or comment, update the existing footer in place.

## Attribution formats

| Surface                                                           | Attribution                                                                                                               |
| ----------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| Commit                                                            | Append `Co-authored-by: <Agent> <<email>>` after a blank line at the end of the commit message. Keep existing co-authors. |
| PR description                                                    | Append `<div align="right"><sup>This PR is co-authored with <Agent> (<model>)</sup></div>` at the end of the body.        |
| Comment or review reply (human-led, agent-assisted material)      | Append `<div align="right"><sup>This comment is assisted by <Agent> (<model>)</sup></div>` at the end of the body.        |
| Comment or review reply (drafted or posted directly by the agent) | Append `<div align="right"><sup>This comment is replied by <Agent> (<model>)</sup></div>` at the end of the body.         |

Place the HTML footer at the end of the Markdown body after a blank line. This applies to issue comments, PR comments, top-level review summaries, and inline review replies.

```markdown
<div align="right">
    <sup>This PR is co-authored with <Agent> (<model>)</sup>
</div>
```

```markdown
<div align="right">
    <sup>This comment is assisted by <Agent> (<model>)</sup>
</div>
```

```markdown
<div align="right">
    <sup>This comment is replied by <Agent> (<model>)</sup>
</div>
```

## Resolve agent and model

For `git commit`, append the matching `Co-authored-by:` trailer directly from the table below—no extra file read is required. For PR descriptions, comments, and review replies, read the matching reference to verify the current-turn model (including reasoning or thinking effort when recorded). Extract only the model identifier—never print or publish raw session logs.

| Agent        | Commit trailer                                                         | Model lookup reference                                 |
| ------------ | ---------------------------------------------------------------------- | ------------------------------------------------------ |
| Antigravity  | `Co-authored-by: Antigravity <antigravity@google.com>`                 | [references/antigravity.md](references/antigravity.md) |
| Claude Code  | `Co-authored-by: Claude <noreply@anthropic.com>`                       | [references/claude-code.md](references/claude-code.md) |
| Codex        | `Co-authored-by: Codex <noreply@openai.com>`                           | [references/codex.md](references/codex.md)             |
| Copilot      | `Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>` | [references/copilot.md](references/copilot.md)         |
| Cursor       | `Co-authored-by: Cursor <cursoragent@cursor.com>`                      | [references/cursor.md](references/cursor.md)           |
| OpenCode     | `Co-authored-by: OpenCode <noreply@opencode.ai>`                       | [references/opencode.md](references/opencode.md)       |
| Other agents | `Co-authored-by: <Agent> <<agent-email>>`                              | [references/generic.md](references/generic.md)         |

## Pre-publish check

Before running `git commit`, `git commit --amend`, `gh pr create`, `gh pr edit`, `gh issue comment`, `gh pr comment`, or `gh-llm` write commands:

1. Confirm the agent actually participated in this operation.
2. For commits, verify the matching `Co-authored-by:` trailer is present at the end of the message.
3. For PRs, comments, and reviews, confirm the model identifier comes from the current turn, or omit `(<model>)` cleanly.
4. Confirm existing co-authors are preserved and no duplicate trailer or footer is added.
5. Confirm no raw transcript excerpts, local absolute paths, or secrets were included.
