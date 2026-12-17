# Publishing on GitHub

## Prepare the message

Verify the destination, current account, authorization and required attribution. Keep read-only work local. Use one reply for one intent and quote only the relevant passage when the target is ambiguous. Back technical claims with a path and line, commit, reproduction or check link. Distinguish what is fixed, partial, unverified or intentionally unchanged. State the next step for open points.

Use `--body` for simple one-line text. For Markdown, quotes, lists, code fences or multiple paragraphs, use `--body-file` with a file or `-` for stdin. Literal backslash escapes in shell strings can appear unchanged on GitHub. Preserve newlines with a quoted heredoc.

```bash
cat > reply.md <<'EOF'
> What happens for an empty batch?

The new guard returns zero. The empty-batch regression test passes.
EOF
```

Tailor the evidence and add any required signature before sending. Choose only the intended destination.

```bash
gh-llm pr thread-reply "$thread" --body-file reply.md --pr "$pr" --repo "$repo"
gh pr comment "$pr" --repo "$repo" --body-file reply.md
gh issue comment "$issue" --repo "$repo" --body-file reply.md
gh-llm issue comment-edit "$comment" --body-file reply.md --issue "$issue" --repo "$repo"
gh-llm pr comment-edit "$comment" --body-file reply.md --pr "$pr" --repo "$repo"
```

Use `gh` for simple label, assignee, reviewer, close or reopen operations. Inspect the returned status, ID or URL. For thread replies expect `status: replied` and the reply comment ID. If the result is uncertain, reread the destination before retrying.

## PRs and issues

For unfamiliar repositories, use `gh-llm repo preflight --repo "$repo"` to find contribution guidance, default branch, templates, permissions and code owners. For a PR, `gh-llm pr body-template --repo "$repo" --output body.md` prepares an editable scaffold. Add `--requirements 'Motivation,Validation,Related Issues'` when those headings are required. Fill in the body and verify attribution before an authorized `gh pr create --body-file body.md`.

For an issue, include the expected and actual behavior, minimal reproduction, environment and relevant logs or links. Ask for material missing details. Link duplicates to the canonical issue and keep its status update current.

For long walkthroughs, before-and-after visual comparisons, benchmarks, interactive HTML reports, evolving implementation plans or curated reference links, prefer [PR or issue artifacts](artifacts.md) over long PR/issue bodies or repeated comments. Keep the concise summary and artifact link in the description or conversation, and redact secrets, local paths, internal URLs and PII before publishing.

## Reactions

When authorized and acknowledgment adds value, react to the specific item. Use `THUMBS_UP` for agreement, `HEART` for thanks, `HOORAY` for a milestone and `EYES` for active investigation. Skip your own messages and existing reactions. On automatic follow-ups with no new evidence, decision, request or change of status, make no public update. Use text for answers, disagreements and verified closure. Formal approval or change requests require a review.

Check the original comment, review or PR node ID. A `PRRT_` identifies the conversation. Choose the specific `PRRC_`, `PRR_`, `IC_` or PR node to react to. Capability alone grants no permission.

```bash
gh api graphql -f subjectId="$id" -f query='
query($subjectId: ID!) {
  node(id: $subjectId) {
    __typename
    ... on Reactable {
      viewerCanReact
      reactionGroups { content viewerHasReacted }
    }
  }
}'
```

If the chosen reaction is absent and authorized, verify the returned reaction ID and content.

```bash
gh api graphql -f subjectId="$id" -f content="$reaction" -f query='
mutation($subjectId: ID!, $content: ReactionContent!) {
  addReaction(input: {subjectId: $subjectId, content: $content}) {
    reaction { id content }
  }
}'
```

## Attachments

Keep previews local. For an authorized upload, use the destination repository when writable, then an existing writable fork, then an eligible repository owned by the current account. Verify the fork relationship even for renamed forks. Check `gh api "repos/$upload_repo" --jq .permissions.push`. The audience must be authorized to see the image and able to read the upload. A public discussion needs a public image.

```bash
repo_id=$(gh api "repos/$upload_repo" --jq '.id') &&
  url=$(gh api --method POST https://uploads.github.com/user-attachments/assets \
    --input "$image" -H 'Content-Type: application/octet-stream' \
    -f repository_id="$repo_id" -f name="${image##*/}" -f content_type=image/png --jq '.url') &&
  printf '\n![Review diagram](%s)\n' "$url" >> reply.md
```

Match the MIME type to the file. Reuse the URL on retries. Redact sensitive tabs, URLs, credentials, local paths and user data from images before uploading. For multi-screenshot comparisons, demo recordings or structured reports on a PR or issue, prefer [artifacts](artifacts.md) with `--attach`. Publish to the original discussion and verify [attachment visibility](https://docs.github.com/en/get-started/writing-on-github/working-with-advanced-formatting/attaching-files) after posting.
