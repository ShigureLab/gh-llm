# Copilot (GitHub Copilot)

## Identity

- **Agent name**: `Copilot`
- **Commit trailer**: `Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>`

## Footers

PR description:

```markdown
<div align="right">
    <sup>This PR is co-authored with Copilot (<model>)</sup>
</div>
```

Comment or inline review reply (use `assisted by` for human-led comments with agent-assisted material; use `replied by` when Copilot directly drafts or posts the reply):

```markdown
<div align="right">
    <sup>This comment is assisted by Copilot (<model>)</sup>
</div>
```

## Resolve current-turn model

Before publishing, verify the active model selected for the current Copilot CLI or IDE chat turn (including reasoning or thinking effort when applicable) from the active runtime context, CLI flag, or effective Copilot configuration. Extract only the model identifier—never print session logs.

## Fallback and constraints

- If the active model cannot be confirmed or resolves only to an automatic router such as `auto`, keep `Copilot` and omit the model and parentheses (for example, `This PR is co-authored with Copilot`).
- Do not guess, copy an example model name, or reuse a model from a previous turn.
- Use local `gh` / `gh-llm` for GitHub operations unless the user explicitly asks otherwise.
