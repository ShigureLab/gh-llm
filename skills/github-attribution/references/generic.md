# Other Coding Agents

Use this fallback template for Windsurf, Aider, GitHub Copilot Coding Agent, or any other coding agent that does not have a dedicated reference file in this directory.

## Identity

- **Agent name**: `<Agent>` (the plain tool name; never use an `@`-mention)
- **Commit trailer**: `Co-authored-by: <Agent> <<agent-email>>` (use the agent's official co-author address if defined)

## Footers

PR description:

```markdown
<div align="right">
    <sup>This PR is co-authored with <Agent> (<model>)</sup>
</div>
```

Comment or inline review reply (use `assisted by` for human-led comments with agent-assisted material; use `replied by` when the agent directly drafts or posts the reply):

```markdown
<div align="right">
    <sup>This comment is assisted by <Agent> (<model>)</sup>
</div>
```

## Resolve current-turn model

Verify the active model for the current turn from the runtime's own metadata, CLI flag, environment variable, or config file, retaining reasoning or thinking effort when recorded. Never print raw session transcripts.

## Fallback and constraints

- If the active model cannot be confirmed or resolves only to `auto`, keep `<Agent>` and omit the model and parentheses (for example, `This PR is co-authored with <Agent>`).
- Do not guess, copy an example model name, or reuse a model from a previous turn.
- Use local `gh` / `gh-llm` for GitHub operations unless the user explicitly asks otherwise.
