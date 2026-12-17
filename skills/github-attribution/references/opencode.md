# OpenCode

## Identity

- **Agent name**: `OpenCode`
- **Commit trailer**: `Co-authored-by: OpenCode <noreply@opencode.ai>`

## Footers

PR description:

```markdown
<div align="right">
    <sup>This PR is co-authored with OpenCode (<model>)</sup>
</div>
```

Comment or inline review reply (use `assisted by` for human-led comments with agent-assisted material; use `replied by` when OpenCode directly drafts or posts the reply):

```markdown
<div align="right">
    <sup>This comment is assisted by OpenCode (<model>)</sup>
</div>
```

## Resolve current-turn model

Before publishing, verify the active model for the current turn (retaining provider or reasoning effort when relevant) from the current session context, `-m` CLI flag, or effective `~/.config/opencode/opencode.json` configuration. Extract only the model identifier—never print session logs.

## Fallback and constraints

- If the active model cannot be confirmed or resolves only to an automatic router, keep `OpenCode` and omit the model and parentheses (for example, `This PR is co-authored with OpenCode`).
- Do not guess, copy an example model name, or reuse a model from a previous turn.
- Use local `gh` / `gh-llm` for GitHub operations unless the user explicitly asks otherwise.
