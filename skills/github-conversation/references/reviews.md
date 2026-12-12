# Reviews and follow-ups

Use `$repo` for OWNER/REPO and `$pr` for the PR number. Confirm the review and publication scope before making a write. A pending inline comment is already a GitHub write.

## Read the change

For a full review, establish the goal, the diff against this layer's base and relevant earlier decisions. Check existing findings before opening a new one. For a follow-up, read the entire original thread and the corresponding code at the current head. Use `pr view --show meta,timeline` to find top-level reviews and `pr view --show threads` to inventory unresolved inline findings.

`review-start` reads the diff. Take `$head` from the first snapshot.

```bash
gh-llm pr review-start --pr "$pr" --repo "$repo"
gh-llm pr review-start --pr "$pr" --repo "$repo" --files 6-12 --head "$head"
gh-llm pr review-start --pr "$pr" --repo "$repo" --path "$path" --hunks 2-4 --context-lines 3 --head "$head"
```

Use the numbered LEFT or RIGHT labels and the reported commentable spans. On stale coordinates, inspect the new diff and recompute the range. Use `--actions` to display pinned comment templates.

## Protect existing drafts

A thread visible to the signed-in account can belong to its own unpublished review. Before adding inline feedback, submitting a review or acting on a possible draft, check the active account and pending reviews.

```bash
gh api user --jq .login
gh api --paginate "repos/$repo/pulls/$pr/reviews?per_page=100" \
  --jq '.[] | select(.state == "PENDING") | [.user.login, .id] | @tsv'
```

If there is a pending review, inspect its comments with the numeric REST ID.

```bash
gh api --paginate "repos/$repo/pulls/$pr/reviews/$review_id/comments?per_page=100" \
  --jq '.[] | {id, path, body}'
```

`review-submit` publishes the current account's pending review, including existing comments, or creates a review when none exists. If any draft falls outside the requested work, leave it intact and keep new feedback local. A request to address feedback permits working on the fix. It does not itself authorize submitting someone’s draft, replying publicly or resolving threads.

## Submit one review round

When authorized, use one pending review for related inline findings and one final summary. Include location, impact, evidence and expected correction. Separate blockers from optional improvements. Use `thread-reply` for existing discussions and `review-comment` for new findings.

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

Confirm `status: commented` and record the thread and comment IDs. Recheck the head and pending comments before submission. If either has changed unexpectedly, inspect the changes first. Choose `APPROVE` for a verified ready change, `REQUEST_CHANGES` for blocking issues or `COMMENT` for non-blocking or interim feedback. State the conclusion and its evidence in the summary.

```bash
gh-llm pr review-submit --pr "$pr" --repo "$repo" --event "$event" --body-file summary.md
```

Verify `status: submitted`, the review ID and its state. If a write is uncertain, reread the review and threads before retrying.

## Follow up as the reviewer

Revisit your earlier findings before opening another round. Run `gh-llm read "$thread"` using the `PRRT_` ID. Check the current code and a relevant test or reproduction against the original concern. Green CI, an outdated anchor or an author's claim alone cannot establish closure.

For your own verified finding, when authorized to reply and resolve, confirm the fix or accepted explanation in the original thread with evidence. Skip any already completed step. Leave partial, unverified or disputed work open and explain the remaining concern. Keep other reviewers' threads intact.

```bash
gh-llm pr thread-reply "$thread" --pr "$pr" --repo "$repo" --body-file confirmation.md
```

After `status: replied` or an existing confirmation, resolve that same thread if still open.

```bash
gh-llm pr thread-resolve "$thread" --pr "$pr" --repo "$repo"
gh-llm read "$thread"
```

Check `status: resolved` and verify both the reply and the resolution on reread. Report permission failures or incomplete work accurately. A top-level review has no resolvable thread. Link to the original review when following up. Closing threads leaves a prior `REQUEST_CHANGES` verdict in place. Revisit that verdict separately when authorized.

## Address feedback as the author

1. Inventory inline findings and top-level reviews, then read each relevant discussion before editing. For a stack, fix the owning layer and check dependent layers after rebasing.
2. Verify each concern against the code. Test adopted changes. Credit a substantially adopted suggestion with a verified `Co-authored-by: Name <email>` trailer.
3. Report each outcome with evidence. Cite the commit and validation for an adoption, explain the difference for an adaptation, or give the reason and next step for a declined or partial change.
4. When authorized to publish, reply in the original thread. A replacement for that same range belongs in the reply. A different range needs a separate inline finding. Verify `status: replied` and the reply ID. Resolve only completed work within scope, verify the result and leave disputed points open. Group any requested round-up so the reviewer can recheck efficiently.
