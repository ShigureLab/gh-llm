# Antigravity

## Identity

- **Agent name**: `Antigravity`
- **Commit trailer**: `Co-authored-by: Antigravity <antigravity@google.com>`

## Footers

PR description:

```markdown
<div align="right">
    <sup>This PR is co-authored with Antigravity (<model>)</sup>
</div>
```

Comment or inline review reply (use `assisted by` for human-led comments with agent-assisted material; use `replied by` when Antigravity directly drafts or posts the reply):

```markdown
<div align="right">
    <sup>This comment is assisted by Antigravity (<model>)</sup>
</div>
```

## Resolve current-turn model

Before publishing, extract the last non-empty `model` value from `MODEL` records in the current turn of the session transcript (retaining the reasoning tier when present). Output only the model identifier—never print transcript contents:

```sh
if [ -n "$ANTIGRAVITY_CONVERSATION_ID" ]; then
  for app in antigravity-cli antigravity; do
    log_file="$HOME/.gemini/$app/brain/$ANTIGRAVITY_CONVERSATION_ID/.system_generated/logs/transcript.jsonl"
    [ -r "$log_file" ] || continue
    jq -nr 'reduce inputs as $s (null;
      if $s.type == "USER_INPUT" then null
      elif $s.source == "MODEL" and ($s.model | type == "string" and length > 0) then $s.model
      else . end) // empty' "$log_file"
    break
  done
fi
```

## Fallback and constraints

- If the command produces no output or returns `auto`, keep `Antigravity` and omit the model and parentheses (for example, `This PR is co-authored with Antigravity`).
- Do not guess, copy an example model name, or reuse a model from a previous turn.
- Use local `gh` / `gh-llm` for GitHub operations unless the user explicitly asks otherwise.
