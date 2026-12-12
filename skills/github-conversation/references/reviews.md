# Reviews and follow-ups

Use `$repo` for OWNER/REPO and `$pr` for the PR number. Confirm the review and publication scope before making a write. A pending inline comment is already a GitHub write.

## Read the change

For a full review, establish the goal, changed code and relevant earlier decisions. For a specific finding, read its original thread and the corresponding code first. Check existing findings before opening a new one.

```bash
gh-llm pr review-start --pr "$pr" --repo "$repo"
gh-llm pr review-start --pr "$pr" --repo "$repo" --files 6-12 --head "$head"
gh-llm pr review-start --pr "$pr" --repo "$repo" --path "$path" --hunks 2-4 --context-lines 3 --head "$head"
```

Take `$head` from the inspected snapshot. Use the numbered LEFT or RIGHT labels and the reported commentable spans. Stack coordinates belong to the selected layer's own diff. On stale coordinates, inspect the new diff and recompute the range. Use `--actions` to display pinned comment templates.

## Submit one review round

Check whether a pending review already contains work. Keep unrelated drafts intact. Use one pending review for related inline findings and one final summary. Include the affected location, impact, evidence and expected correction. Distinguish correctness or regression blockers from optional improvements.

For a verified replacement, explain the issue and include exactly one fenced suggestion in the complete Markdown body. Preserve any unchanged lines in the selected range. Use prose for a question or an uncertain fix.

````bash
cat > review.md <<'EOF'
Handle the empty batch before computing the offset.

```suggestion
return clamp(offset) if batch else 0
```
EOF
````

Apply required attribution before posting. Use `--start-line "$first"` for a continuous range on the same side ending at `$line`.

```bash
gh-llm pr review-comment --pr "$pr" --repo "$repo" --head "$head" \
  --path "$path" --side RIGHT --line "$line" --body-file review.md
```

Confirm `status: commented` and record thread and comment IDs. Recheck the current head and pending review before submitting. Choose `APPROVE` for a verified ready change, `REQUEST_CHANGES` for remaining blockers or `COMMENT` for feedback without a formal verdict. State the conclusion in the summary.

```bash
gh-llm pr review-submit --pr "$pr" --repo "$repo" --event "$event" --body-file summary.md
```

## Verify a fix

Read `gh-llm read "$thread"`. Compare the original claim against the current code, relevant test or reproduction. A green check, outdated location or claim of a fix alone cannot establish closure.

For your own verified finding, when authorized to reply and resolve, confirm the fix or accepted explanation in the original thread with evidence. Skip any already completed step. Leave partial, unverified or disputed work open and explain the remaining concern. Keep other reviewers' threads intact.

```bash
gh-llm pr thread-reply "$thread" --pr "$pr" --repo "$repo" --body-file confirmation.md
```

After `status: replied` or an existing confirmation, resolve that same thread if still open.

```bash
gh-llm pr thread-resolve "$thread" --pr "$pr" --repo "$repo"
gh-llm read "$thread"
```

Verify `status: resolved` and the resulting reply and flag. After a timeout or uncertain write, refresh before retrying. Report permission failures accurately. A finding in a top-level review has no resolvable thread. Link to that review when following up. Revisit any earlier formal request for changes separately when its blockers clear.

As author, address each relevant point. Report adoption with a commit and validation, adaptation with the differences, or a declined suggestion with the reason. Reply on the original thread and resolve only completed work within scope. Credit a substantially adopted code suggestion with a verified `Co-authored-by: Name <email>` trailer. Group any requested round-up so the reviewer can recheck efficiently.
