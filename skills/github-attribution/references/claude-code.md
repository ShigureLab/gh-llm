# Claude Code

## Identity

- **Agent name**: `Claude Code`
- **Commit trailer**: `Co-authored-by: Claude <noreply@anthropic.com>` (preserve existing co-authors and avoid duplicating the trailer if Claude Code already appends one automatically)

## Footers

PR description:

```markdown
<div align="right">
    <sup>This PR is co-authored with Claude Code (<model>)</sup>
</div>
```

Comment or inline review reply (use `assisted by` for human-led comments with agent-assisted material; use `replied by` when Claude Code directly drafts or posts the reply):

```markdown
<div align="right">
    <sup>This comment is assisted by Claude Code (<model>)</sup>
</div>
```

## Resolve current-turn model

Before publishing, verify the active model ID and any configured thinking or effort tier for the current turn from the active runtime context, `--model` flag, `ANTHROPIC_MODEL` environment variable, or effective `~/.claude/settings.json` configuration. Include both verified values in `<model>`. Never print session logs.

## Fallback and constraints

- If the active model cannot be confirmed or resolves only to an automatic router, keep `Claude Code` and omit the model and parentheses (for example, `This PR is co-authored with Claude Code`).
- Do not guess, copy an example model name, or reuse a model from a previous turn.
- Use local `gh` / `gh-llm` for GitHub operations unless the user explicitly asks otherwise.
