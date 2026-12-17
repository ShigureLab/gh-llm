# Codex (OpenAI Codex CLI)

## Identity

- **Agent name**: `Codex` (do not write `@codex` in PR bodies or comments, to avoid pinging unrelated accounts or accidentally triggering external bots)
- **Commit trailer**: `Co-authored-by: Codex <noreply@openai.com>`

## Footers

PR description:

```markdown
<div align="right">
    <sup>This PR is co-authored with Codex (<model>)</sup>
</div>
```

Comment or inline review reply (use `assisted by` for human-led comments with agent-assisted material; use `replied by` when Codex directly drafts or posts the reply):

```markdown
<div align="right">
    <sup>This comment is assisted by Codex (<model>)</sup>
</div>
```

## Resolve current-turn model

Before publishing, verify the active model and reasoning effort for the current turn:

1. Use `$CODEX_THREAD_ID` to locate the active session log under `$HOME/.codex/sessions/`.
2. Inspect the current turn's `turn_context` event and extract only `payload.model` and `payload.effort`. Never print raw conversation content.
3. Combine the model identifier with the reasoning effort when `payload.effort` is non-empty.

## Fallback and constraints

- If the session log is unavailable, the model cannot be verified, or it resolves only to `auto`, keep `Codex` and omit the model and parentheses (for example, `This PR is co-authored with Codex`).
- Do not guess, copy an example model name, or reuse a model from a previous turn.
- Unless the user explicitly requests it, do not use the Codex GitHub connector—use local `gh` / `gh-llm` for all GitHub operations.
