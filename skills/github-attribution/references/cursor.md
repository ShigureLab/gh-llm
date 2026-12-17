# Cursor

## Identity

- **Agent name**: `Cursor`
- **Commit trailer**: `Co-authored-by: Cursor <cursoragent@cursor.com>`

## Footers

PR description:

```markdown
<div align="right">
    <sup>This PR is co-authored with Cursor (<model>)</sup>
</div>
```

Comment or inline review reply (use `assisted by` for human-led comments with agent-assisted material; use `replied by` when Cursor directly drafts or posts the reply):

```markdown
<div align="right">
    <sup>This comment is assisted by Cursor (<model>)</sup>
</div>
```

## Resolve current-turn model

Use the concrete model selected for the current Cursor chat turn (including thinking or reasoning tier when applicable).

## Fallback and constraints

- If Cursor is running in `Auto` routing mode or the concrete model for the current turn cannot be confirmed, keep `Cursor` and omit the model and parentheses (for example, `This PR is co-authored with Cursor`).
- Do not guess, copy an example model name, or reuse a model from a previous turn.
- Use local `gh` / `gh-llm` for GitHub operations unless the user explicitly asks otherwise.
