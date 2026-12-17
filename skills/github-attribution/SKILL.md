---
name: github-attribution
description: Attribute coding-agent participation on GitHub commits, PR descriptions, issue or PR comments, and inline review replies with verified agent and model identity.
metadata:
   primary-tools:
      - gh
      - gh-llm
---

# GitHub Attribution

Distinguish coding-agent participation from human work on GitHub. Attribute only the commits, pull requests, and comments that the agent actually helped author or post. Leave purely human-authored GitHub actions unattributed.

## Ground rules

- Follow repository or community attribution policies first. In communities that prohibit agent-drafted replies in issue or review discussions, let the human write the reply and attach agent output only in explicitly permitted cases.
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

Identify the active coding-agent runtime and read its matching reference to obtain the `Co-authored-by:` identity and verify the current-turn model (including reasoning or thinking effort when recorded). Extract only the model identifier—never print or publish raw session logs.

- [Antigravity](references/antigravity.md) — `Antigravity <antigravity@google.com>` and `transcript.jsonl` lookup via `ANTIGRAVITY_CONVERSATION_ID`.
- [Claude Code](references/claude-code.md) — `Claude <noreply@anthropic.com>` and active session/config model checks.
- [Codex](references/codex.md) — `Codex <noreply@openai.com>`, `turn_context` lookup via `CODEX_THREAD_ID`, and avoiding the Codex GitHub connector.
- [Copilot](references/copilot.md) — `Copilot <223556219+Copilot@users.noreply.github.com>` and active model verification.
- [Cursor](references/cursor.md) — `Cursor <cursoragent@cursor.com>` and `Auto`-mode fallback.
- [OpenCode](references/opencode.md) — `OpenCode <noreply@opencode.ai>` and active provider/model verification.
- [Other agents](references/generic.md) — Template for Windsurf, Aider, and other coding agents.

## Pre-publish check

Before running `git commit`, `gh pr create`, `gh pr edit`, `gh issue comment`, `gh pr comment`, or `gh-llm` write commands:

1. Confirm the agent actually participated in this operation.
2. Confirm the model identifier comes from the current turn, or omit `(<model>)` cleanly.
3. Confirm existing co-authors are preserved and no duplicate trailer or footer is added.
4. Confirm no raw transcript excerpts, local absolute paths, or secrets were included.
