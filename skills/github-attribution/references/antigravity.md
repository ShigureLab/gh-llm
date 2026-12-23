# Antigravity

## Identity

- **Agent name**: `Antigravity`
- **Commit trailer**: `Co-authored-by: Antigravity <antigravity@google.com>`

## Footers

If the current turn reports `model=gemini-4-neon-xhigh`, keep the entire ID. The `-xhigh` suffix already records the reasoning tier.

```markdown
<div align="right">
    <sup>This PR is co-authored with Antigravity (gemini-4-neon-xhigh)</sup>
</div>
```

Comment or inline review reply (use `assisted by` for human-led comments with agent-assisted material; use `replied by` when Antigravity directly drafts or posts the reply):

```markdown
<div align="right">
    <sup>This comment is assisted by Antigravity (gemini-4-neon-xhigh)</sup>
</div>
```

## Resolve current-turn model

Before publishing, run this lookup for the active conversation. It reads the last non-empty `model` from `MODEL` records since the latest `USER_INPUT`. Never print transcript contents.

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

- If the conversation ID or transcript is unavailable, or the command returns nothing or `auto`, check whether the runtime explicitly identifies the current turn's model and tier. Use `This PR is co-authored with Antigravity` only if the model still cannot be verified.
- Do not guess, copy an example model name, or reuse a model from a previous turn.
- Use local `gh` / `gh-llm` for GitHub operations unless the user explicitly asks otherwise.
